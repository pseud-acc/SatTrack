"""Data downloads as URLs, by intent (D-124, accepted 24 Dec 2026: "Yes - should go in as URLs").

One satellite, by its catalogue number in the path:
  /data/v1/objects/{satcat_id}.json | .csv                        cut from the latest copy
  /data/v1/objects/{satcat_id}/runs/{YYYY-MM-DDTHHMMZ}.json | .csv  cut from that run's copy (D-122)
  /data/v1/objects/{satcat_id}/daily/{YYYY-MM-DD}.json | .csv       the day's copy
  /data/v1/objects/{satcat_id}/monthly/{YYYY-MM}.json | .csv        the month's copy
  JSON keeps each dataset's record whole and labelled, {"satcat_id", "objects": {...}, "object_detail": {...} or
  null, ...envelope}, so no field is renamed and the two span_m fields can't collide. The CSV is the catalogue's own
  row for that object (app/core/list_download.py: the same columns and notes as every catalogue CSV).
A named group, by its address:
  /data/v1/fleets/{slug}/satellites.json | .csv and /data/v1/fleets/operator/{slug}/satellites.json | .csv: the fleet
  pages' own lists (app/core/fleet_pages.py, D-120); a former name answers 301 with the current address.
Any other group, as query filters on the catalogue's address:
  /data/v1/objects/latest.csv?satellite_constellation_name=Starlink&operational_status=Active
  /data/v1/objects/latest.json?... (with no filter, latest.json stays D-122's file, byte for byte)
  The filters are the tracker's filterable fields (app/contracts/filter_spec.schema.json) by their own names
  (provisional: the owner did not pick between field names and short aliases). Exact values as the file holds them;
  a name twice means either; different names must all hold; an empty value selects a gap; a list field matches when
  its list holds the value. An unknown name or a value a field can't take answers 400 with a plain message.
  Filters on dated copies are a follow-up (D-124 decision 3; the routes answer 400 saying so).

Memory (D-124 evidence): a group's CSV uses only what the app holds already (the filter table and the list download's
compressed rows). A satellite's JSON reads RecordStore: every objects and object_detail field, values only, in
zlib-compressed blocks of BLOCK records by catalogue number, built at start-up (app/core/state.py) beside the
satellite pages' store. Its size is printed at start-up and measured in the PR. Dated forms stream the dated copies
(objects, then object_detail) from S3 under the download cap, record by record (data_api.iter_records), and keep
only the one record.
"""
from __future__ import annotations

import json
import re
import zlib
from array import array
from bisect import bisect_right

from app.core import data_api, filter_spec, list_download

BLOCK = 64
KINDS = ("runs", "daily", "monthly")
FIND = {"runs": data_api.find_run, "daily": data_api.find_day, "monthly": data_api.find_month}
KEY = {"runs": data_api.STAMP, "daily": data_api.DAY, "monthly": data_api.MONTH}


def contract_fields(dataset: str) -> tuple:
    """A dataset's record fields, in its contract's order (app/contracts/<dataset>.schema.json)."""
    contract = json.loads((data_api.CONTRACTS_DIR / f"{dataset}.schema.json").read_text(encoding="utf-8"))
    record = contract["properties"]["records"].get("items") or {}
    if "$ref" in record:
        record = contract["$defs"][record["$ref"].rsplit("/", 1)[-1]]
    return tuple(record.get("properties", {}))


class RecordStore:
    """Every object's objects and object_detail records, compressed in blocks by catalogue number; one block is read
    per lookup. Values only, in the contracts' field order (the names are not repeated 33,000 times)."""

    def __init__(self, objects_doc: dict, detail_records: list | None):
        self.object_fields = contract_fields("objects")
        self.detail_fields = contract_fields("object_detail")
        details = {r["satcat_id"]: r for r in (detail_records or [])}
        records = sorted(objects_doc["records"], key=lambda r: r["satcat_id"])
        self.ids = array("I", (r["satcat_id"] for r in records))
        self.firsts, self.blocks = [], []
        for start in range(0, len(records), BLOCK):
            rows = []
            for r in records[start:start + BLOCK]:
                det = details.get(r["satcat_id"])
                rows.append([[r.get(k) for k in self.object_fields],
                             [det.get(k) for k in self.detail_fields] if det else None])
            self.firsts.append(records[start]["satcat_id"])
            self.blocks.append(zlib.compress(json.dumps(rows, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), 6))

    def __len__(self):
        return len(self.ids)

    def size(self) -> int:
        return sum(len(b) for b in self.blocks) + self.ids.itemsize * len(self.ids)

    def _pair(self, row):
        rec, det = row
        return dict(zip(self.object_fields, rec)), (dict(zip(self.detail_fields, det)) if det else None)

    def get(self, satcat_id: int):
        """(objects record, object_detail record or None), or None when the object isn't tracked."""
        i = bisect_right(self.firsts, satcat_id) - 1
        if i < 0:
            return None
        for row in json.loads(zlib.decompress(self.blocks[i])):
            if row[0][0] == satcat_id:   # satcat_id is each contract's first field
                return self._pair(row)
        return None

    def several(self, wanted):
        """{number: objects record} of the catalogue numbers in `wanted` that are tracked, reading each block once."""
        out = {}
        for i in sorted({bisect_right(self.firsts, w) - 1 for w in wanted} - {-1}):
            for row in json.loads(zlib.decompress(self.blocks[i])):
                if row[0][0] in wanted:
                    out[row[0][0]] = self._pair(row)[0]
        return out

    def many(self, wanted):
        """The pairs for the catalogue numbers in `wanted` (a set), in catalogue order, a block at a time."""
        for block in self.blocks:
            for row in json.loads(zlib.decompress(block)):
                if row[0][0] in wanted:
                    yield self._pair(row)


class BadFilter(ValueError):
    """A filter the address can't take; the message is shown to the caller as it is."""


def spec_from(args) -> dict:
    """The filter spec for a query string (a werkzeug MultiDict), or BadFilter."""
    allowed = filter_spec.fields()
    clauses = []
    for name in args:
        if name not in allowed:
            raise BadFilter(f'"{name[:40]}" is not a filter. Filters: {", ".join(allowed)}.')
        kind = allowed[name]["kind"]
        values = []
        for raw in args.getlist(name):
            if raw == "":
                values.append(None)
            elif kind == "integer":
                if not re.fullmatch(r"-?[0-9]{1,10}", raw):
                    raise BadFilter(f'{name} takes whole numbers; "{raw[:40]}" is not one.')
                values.append(int(raw))
            else:
                values.append(raw)
        values = list(dict.fromkeys(values))
        clauses.append({"field": name, "op": "contains_any" if kind == "string_list" else "in", "value": values})
    spec = {"version": 1, "clauses": clauses}
    try:
        return filter_spec.validate(spec)
    except filter_spec.InvalidSpec:
        bad = []
        for clause in clauses:
            try:
                filter_spec.validate({"version": 1, "clauses": [clause]})
            except filter_spec.InvalidSpec:
                bad.append(clause["field"])
        field = bad[0] if bad else "the filters"
        values = allowed.get(field, {}).get("values")
        hint = f" It takes: {', '.join(map(str, values))}." if values else ""
        raise BadFilter(f"{field} has a value it can't take.{hint}") from None


def _stamp_of(head: dict) -> str:
    gen = (head.get("generated_at") or "").replace("-", "").replace(":", "")
    return f"{gen[:8]}-{gen[9:13]}utc" if len(gen) >= 13 else "latest"


def satellite_doc(satcat_id: int, rec: dict, det: dict | None, head: dict, citation_url: str | None = None,
                  citation: str | None = None) -> dict:
    return {"satcat_id": satcat_id, "objects": rec, "object_detail": det,
            "generated_at": head.get("generated_at"), "attribution": head.get("attribution"),
            "caution": head.get("caution"),
            "citation_url": citation_url or head.get("citation_url"), "citation": citation or head.get("citation")}


def dated_citation(head: dict, kind: str, key: str) -> tuple:
    """The dated copy's own citation, naming the address the satellite was cut from."""
    url = f"{data_api.SITE}{data_api.API_PATH}/objects/{kind}/{key}.json"
    text = head.get("citation") or ""
    if text:
        text = re.sub(r"https://\S+?\.json", url, text, count=1)
    return url, text


def one_record(row: dict, satcat_id: int):
    """(the record for one object, the copy's envelope head) from a dated copy (gzip), decoded record by record and
    dropped as soon as it is found. The compressed copy is held while it is read (2.7 MB for objects)."""
    body = b"".join(data_api.open_copy(row, "gz"))
    head = data_api.envelope_head(body)
    for rec in data_api.iter_records(body):
        if rec.get("satcat_id") == satcat_id:
            return rec, head
    return None, head


def single_csv(app_data: dict, satcat_id: int, now) -> dict:
    spec = {"version": 1, "clauses": [{"field": "satcat_id", "op": "in", "value": [satcat_id]}]}
    return list_download.build_file(app_data, {"spec": json.dumps(spec)}, now)


def dated_csv(rec: dict, det: dict | None, head: dict, satcat_id: int, now) -> dict:
    """The catalogue CSV row for one object from a dated copy (the same columns and notes as every catalogue CSV)."""
    table = list_download.build_table({"records": [rec], "generated_at": head.get("generated_at"),
                                       "run_id": head.get("run_id")}, [det] if det else None)
    spec = {"version": 1, "clauses": [{"field": "satcat_id", "op": "in", "value": [satcat_id]}]}
    import numpy as np
    positions = np.asarray([0])
    return {"notes": list_download.notes(table, spec, 1, now), "header": list(list_download.COLUMNS),
            "body": lambda: list_download._block_rows(table, positions), "rows": 1}


# ---- routes -------------------------------------------------------------------------------------------------------
def register_select_routes(server):
    from flask import Response, abort, redirect, request

    from app.core.state import get_app_data

    def problem(message, status=400):
        body = json.dumps({"error": message}, ensure_ascii=False).encode("utf-8")
        return Response(body, status=status, mimetype="application/json",
                        headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-cache"})

    def json_ok(doc, cache="no-cache"):
        body = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return Response(body, mimetype="application/json",
                        headers={"Access-Control-Allow-Origin": "*", "Cache-Control": cache})

    def csv_response(parts, name, cache="no-store"):
        chunks = list_download.file_chunks(parts)
        headers = {"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": cache,
                   "Access-Control-Allow-Origin": "*", "X-Content-Type-Options": "nosniff"}
        if request.accept_encodings["gzip"] > 0:
            chunks = list_download.gzip_chunks(chunks)
            headers["Content-Encoding"] = "gzip"
            headers["Vary"] = "Accept-Encoding"
        return Response(chunks, mimetype="text/csv", headers=headers)

    def head():
        return data_api.heads(get_app_data()["data"].get("datasets", {})).get("objects") or {}

    def store():
        return get_app_data()["data"].get("records")

    def api_satellite(sid, ext):
        satcat_id = sid
        s = store()
        pair = s.get(satcat_id) if s is not None else None
        if pair is None:
            return problem(f"No tracked object has catalogue number {satcat_id}.", 404)
        h = head()
        if ext == "json":
            return json_ok(satellite_doc(satcat_id, pair[0], pair[1], h))
        now = list_download._now()
        return csv_response(single_csv(get_app_data(), satcat_id, now),
                            f"sattrack-objects-{satcat_id}-{_stamp_of(h)}.csv")

    def api_satellite_dated(sid, kind, key, ext):
        if kind not in KINDS or not KEY[kind].match(key):
            abort(404)
        satcat_id = sid
        datasets = get_app_data()["data"].get("datasets", {})
        month = key[:7]
        try:
            row = FIND[kind](data_api.rows_for(datasets, "objects", month), key)
            drow = FIND[kind](data_api.rows_for(datasets, "object_detail", month), key) if row else None
        except data_api.Unavailable:
            return problem("This copy is unavailable just now.", 503)
        if row is None:
            return problem(f"There is no {kind} copy of the catalogue for {key}.", 404)
        slots = data_api._state["slots"]
        if not slots.acquire(blocking=False):
            return problem("Too many downloads at once; try again shortly.", 503)
        try:
            rec, h = one_record(row, satcat_id)
            det = one_record(drow, satcat_id)[0] if (rec and drow) else None
        except data_api.Unavailable:
            return problem("This copy is unavailable just now.", 503)
        finally:
            slots.release()
        if rec is None:
            return problem(f"The {key} copy has no object with catalogue number {satcat_id}.", 404)
        url, text = (h["citation_url"], h["citation"]) if h.get("citation") else dated_citation(h, kind, key)
        if ext == "json":
            return json_ok(satellite_doc(satcat_id, rec, det, h, url, text), data_api.IMMUTABLE)
        now = list_download._now()
        return csv_response(dated_csv(rec, det, h, satcat_id, now), f"sattrack-objects-{satcat_id}-{key.lower()}.csv",
                            data_api.IMMUTABLE)

    for ext in ("json", "csv"):
        server.add_url_rule(f"{data_api.API_PATH}/objects/<int(min=1):sid>.{ext}", f"api_satellite_{ext}",
                            lambda sid, ext=ext: api_satellite(sid, ext))
        server.add_url_rule(f"{data_api.API_PATH}/objects/<int(min=1):sid>/<kind>/<key>.{ext}",
                            f"api_satellite_dated_{ext}",
                            lambda sid, kind, key, ext=ext: api_satellite_dated(sid, kind, key, ext))

    @server.route(data_api.API_PATH + "/objects/latest.csv")
    def api_catalogue_csv():
        try:
            spec = spec_from(request.args)
        except BadFilter as exc:
            return problem(str(exc))
        now = list_download._now()
        parts = list_download.build_file(get_app_data(), {"spec": json.dumps(spec)}, now)
        sel = "-selection" if spec["clauses"] else ""
        return csv_response(parts, f"sattrack-objects{sel}-{_stamp_of(head())}.csv")

    for kind in KINDS:
        def dated_filter(key, kind=kind):
            return problem("Filters work on the latest copy for now (/data/v1/objects/latest.csv or latest.json). "
                           "A dated copy can be downloaded whole at its .json address.")
        server.add_url_rule(f"{data_api.API_PATH}/objects/{kind}/<key>.csv", f"api_catalogue_{kind}_csv", dated_filter)

    @server.route(data_api.API_PATH + "/fleets/<path:rest>")
    def api_fleet_list(rest):
        m = re.fullmatch(r"(.+)/satellites\.(json|csv)", rest)
        fleets = get_app_data()["data"].get("fleet_pages")
        if not m or fleets is None:
            abort(404)
        from app.core.fleet_pages import SLUG
        slug, ext = m.groups()
        f = fleets.get(slug) if SLUG.fullmatch(slug) else None
        if f is None:
            old = fleets.aliases.get(slug)
            if old is not None and fleets.has_list(old):
                return redirect(f"{data_api.API_PATH}/fleets/{old.slug}/satellites.{ext}", code=301)
            return problem(f'No fleet or operator is called "{slug[:60]}".', 404)
        if not fleets.has_list(f):
            abort(404)
        headers = {"Access-Control-Allow-Origin": "*", "Cache-Control": "no-cache"}
        if ext == "json":
            return Response(fleets.sats_json(f), mimetype="application/json", headers=headers)
        headers["Content-Disposition"] = f'attachment; filename="sattrack-{f.key}-satellites.csv"'
        return Response(fleets.sats_csv(f), mimetype="text/csv", headers=headers)


def filtered_json(args):
    """latest.json with filters: the catalogue's records that match, each object's two records whole, streamed.
    Returns a Flask response; called from data_api's latest.json route when it has a query string."""
    from flask import Response

    from app.core.state import get_app_data
    try:
        spec = spec_from(args)
    except BadFilter as exc:
        return Response(json.dumps({"error": str(exc)}), status=400, mimetype="application/json",
                        headers={"Access-Control-Allow-Origin": "*"})
    app_data = get_app_data()
    ids = app_data["filter"]["table"].loc[filter_spec.apply(spec, app_data["filter"]["table"]), "satcat_id"]
    wanted = set(int(i) for i in ids)
    h = data_api.heads(app_data["data"].get("datasets", {})).get("objects") or {}
    s = app_data["data"]["records"]

    def chunks():
        lead = {"dataset": "objects", "filters": {c["field"]: c["value"] for c in spec["clauses"]},
                "count": len(wanted), "generated_at": h.get("generated_at"), "attribution": h.get("attribution"),
                "caution": h.get("caution"), "citation_url": h.get("citation_url"), "citation": h.get("citation")}
        text = json.dumps(lead, separators=(",", ":"), ensure_ascii=False)
        yield (text[:-1] + ',"records":[').encode("utf-8")
        first = True
        for rec, det in s.many(wanted):
            item = json.dumps({"satcat_id": rec["satcat_id"], "objects": rec, "object_detail": det},
                              separators=(",", ":"), ensure_ascii=False)
            yield (("" if first else ",") + item).encode("utf-8")
            first = False
        yield b"]}"
    return Response(chunks(), mimetype="application/json",
                    headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-cache"})
