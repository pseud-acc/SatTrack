"""The open JSON API under /data/v1 (decision D-122): latest files, dated copies, their indexes and schemas. No key.

Addresses (each dataset by its own envelope name, q2 = A; no mapping table):

    /data/v1/index.json                              every dataset: latest run, schema, count, credits, links
    /data/v1/<dataset>/latest.json                   the same bytes /data/<dataset>.json serves, from memory
    /data/v1/<dataset>/index.json                    the dataset's copies of the last 31 days, newest first, and
                                                     the addresses of the older months' lists
    /data/v1/<dataset>/index/<YYYY-MM>.json          the dataset's copies of an older month
    /data/v1/<dataset>/runs/<YYYY-MM-DDTHHMMZ>.json  one run's copy
    /data/v1/<dataset>/daily/<YYYY-MM-DD>.json       the UTC day's first run
    /data/v1/<dataset>/monthly/<YYYY-MM>.json        the month's first day copy
    /data/v1/<dataset>/schema/<n>.json               the dataset's contract (app/contracts) for its current schema

Every copy is kept for good (owner, 24 Dec 2026: "Yes - drop the 7 day rule"; D-122 amendment). Which copies exist
comes from the `data_copies_index` dataset, which the publish step writes after the copies and before the pointer
(infra/state/sattrack_state.py), held in memory with the other datasets: the last 31 days' copies, and one
`data_copies_month` file per older month, named by S3 version and SHA-256. A month file is read only when an older
copy is asked for, checked against its SHA-256 and kept for the next request (MONTHS_KEPT per worker), so what a
worker holds stays the same size however many years of copies there are. A dated copy is read
from the private bucket on request (`app/copies/v1/<store>/<dataset>/<stamp>.json.<br|gz>`; SATTRACK_APP_DATA_DIR's
`copies/v1/...` locally) and streamed in 64 KB chunks, never held whole. S3 is asked for the exact object the index
names: `If-Match` on the ETag it recorded, and the stored SHA-256 (ChecksumMode) compared with the index's before a
byte is sent. Any mismatch or read error is a 503, never other data.

- Encoding as /data/<name>.json (app/core/data_files.py): Brotli, else gzip, else decompressed from the gzip copy.
- Dated copies never change: `Cache-Control: public, max-age=31536000, immutable`, ETag = SHA-256. latest: no-cache.
- A "before v1" day copy has no run address (its citation never named one): only daily/ and monthly/ serve it.
- At most DOWNLOAD_CAP bodies are sent at once per worker (SATTRACK_API_DOWNLOADS, default 3 of its 8 threads); beyond
  that, 503 with Retry-After, so the site's own pages always have threads (D-122 section 9).
"""
from __future__ import annotations

import base64
import codecs
import gzip
import json
import os
import re
import threading
import zlib
from collections import OrderedDict
from pathlib import Path

INDEX = "data_copies_index"
PREFIX = "app/copies/v1/"
API_PATH = "/data/v1"
SITE = "https://www.sattrackapp.com"
CONTRACTS_DIR = Path(__file__).resolve().parents[1] / "contracts"
HIDDEN = {"search", "home_globe", "launch_records", "reentry_list", "reentry_big", INDEX}   # the app's own derived files and the index itself: not datasets of the API
STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{4}Z$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MONTH = re.compile(r"^\d{4}-\d{2}$")
NAME = re.compile(r"^[a-z][a-z_0-9]*$")
CHUNK = 1 << 16
MONTHS_KEPT = 4    # month files held per worker (a few hundred KB each)
RECENT_DAYS = 31   # the index lists this many days of copies (infra/state/sattrack_state.py RECENT_DAYS)
IMMUTABLE = "public, max-age=31536000, immutable"
PUBLIC_FIELDS = ("dataset", "kind", "stamp", "date", "address", "before_v1", "schema", "count",
                 "br_bytes", "br_sha256", "gz_bytes", "gz_sha256")


def _cap() -> int:
    try:
        return max(1, int(os.environ.get("SATTRACK_API_DOWNLOADS", "3")))
    except ValueError:
        return 3


class Unavailable(RuntimeError):
    """A dated copy could not be read as the index names it (reported by type only)."""


_state = {"index": (None, None, {}), "months": OrderedDict(), "heads": {}, "client": None,
          "slots": threading.BoundedSemaphore(_cap())}
_lock = threading.Lock()


def reset() -> None:
    """Forget the parsed index, headers, client and download slots (tests)."""
    _state.update(index=(None, None, {}), months=OrderedDict(), heads={}, client=None,
                  slots=threading.BoundedSemaphore(_cap()))


# ---- the copies index ---------------------------------------------------------------------------------------------

def _by_dataset(records: list) -> dict:
    by = {}
    for r in records:
        by.setdefault(r["dataset"], []).append(r)
    for rows in by.values():
        rows.sort(key=lambda r: r["stamp"], reverse=True)
    return by


def _parsed_index(datasets: dict):
    """(recent {dataset: rows newest first}, {month: month entry}) from the loaded data_copies_index, parsed once per
    version; ({}, {}) when no index is published yet."""
    entry = (datasets or {}).get(INDEX, {}).get("gzip")
    if not entry:
        return {}, {}
    with _lock:
        sha, by, months = _state["index"]
        if sha != entry["sha256"]:
            doc = json.loads(gzip.decompress(entry["body"]))
            by = _by_dataset(doc.get("records", []))
            months = {m["month"]: m for m in doc.get("months") or []}
            _state["index"] = (entry["sha256"], by, months)
        return by, months


def copies(datasets: dict) -> dict:
    """{dataset: [index record, ...] newest first}: the last 31 days' copies."""
    return _parsed_index(datasets)[0]


def months(datasets: dict) -> dict:
    """{YYYY-MM: month entry} of the older months the index names."""
    return _parsed_index(datasets)[1]


def _read_month(entry: dict) -> bytes:
    """A month file's gzip bytes, exactly the version the index names, checked against its SHA-256. Raises
    Unavailable."""
    import hashlib
    rel = f"index/{entry['month']}.json.gz"
    bucket = os.environ.get("SATTRACK_S3_BUCKET")
    if bucket:
        kw = {"Bucket": bucket, "Key": PREFIX + rel}
        if entry.get("gz_version_id"):
            kw["VersionId"] = entry["gz_version_id"]
        try:
            body = _client().get_object(**kw)["Body"].read()
        except Exception as exc:  # noqa: BLE001 - reported by type only, never the bucket or key
            raise Unavailable(type(exc).__name__) from None
    else:
        data_dir = os.environ.get("SATTRACK_APP_DATA_DIR")
        path = Path(data_dir or "") / "copies" / "v1" / rel
        if not data_dir or not path.is_file():
            raise Unavailable("month list missing")
        body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != entry["gz_sha256"]:
        raise Unavailable("month list does not match the index")
    return body


def month_copies(datasets: dict, month: str):
    """{dataset: rows newest first} of an older month, or None when the index names no file for it. Raises
    Unavailable when the file cannot be read as the index names it."""
    entry = months(datasets).get(month)
    if entry is None:
        return None
    key = entry["gz_sha256"]
    with _lock:
        if key in _state["months"]:
            _state["months"].move_to_end(key)
            return _state["months"][key]
    doc = json.loads(gzip.decompress(_read_month(entry)))
    if doc.get("dataset") != "data_copies_month" or doc.get("month") != month:
        raise Unavailable("not this month's list")
    by = _by_dataset(doc.get("records", []))
    with _lock:
        _state["months"][key] = by
        while len(_state["months"]) > MONTHS_KEPT:
            _state["months"].popitem(last=False)
    return by


def rows_for(datasets: dict, name: str, month: str) -> list:
    """The dataset's copies that may fall in `month`: the older month's list (if the index names one), then the
    recent ones, newest first within each."""
    older = month_copies(datasets, month) or {}
    return older.get(name, []) + copies(datasets).get(name, [])


def find_run(rows: list, stamp: str):
    return next((r for r in rows if r["stamp"] == stamp and not r["before_v1"]), None)


def find_day(rows: list, day: str):
    return next((r for r in rows if r["kind"] == "day" and r["date"] == day), None)


def find_month(rows: list, month: str):
    days = [r for r in rows if r["kind"] == "day" and r["date"].startswith(month + "-")]
    return min(days, key=lambda r: r["date"]) if days else None


def iter_records(gz_body):
    """A dataset's records, one at a time, from its gzip bytes: decompressed and decoded a piece at a time, so a large
    file is never held parsed (or even whole as text)."""
    inflate, decode, parse = zlib.decompressobj(31), codecs.getincrementaldecoder("utf-8")(), json.JSONDecoder()
    buf, pos, started = "", 0, False
    view = memoryview(gz_body)
    for start in range(0, len(view), 1 << 16):
        buf += decode.decode(inflate.decompress(view[start:start + (1 << 16)]))
        if not started:
            found = re.search(r'"records"\s*:\s*\[', buf)
            if not found:
                continue
            started, pos = True, found.end()
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,":
                pos += 1
            if pos >= len(buf):
                break
            if buf[pos] == "]":
                return
            try:
                record, pos = parse.raw_decode(buf, pos)
            except json.JSONDecodeError:   # the record runs on into the next piece
                break
            yield record
        buf, pos = buf[pos:], 0


# ---- envelope headers (for the dataset list) ----------------------------------------------------------------------

def envelope_head(gz_body: bytes) -> dict:
    """The fields before `records` of a gzip dataset file, read a chunk at a time (the Full history is 139 MB of
    JSON; its header a few hundred bytes). {} when it can't be read."""
    inflate, text = zlib.decompressobj(16 + zlib.MAX_WBITS), b""
    view = memoryview(gz_body)
    for offset in range(0, len(view), CHUNK):
        text += inflate.decompress(view[offset:offset + CHUNK])
        cut = text.find(b'"records":')
        if cut >= 0:
            try:
                head = json.loads(text[:cut].rstrip().rstrip(b",") + b"}")
                return head if isinstance(head, dict) else {}
            except ValueError:
                return {}
        if len(text) > 1 << 20:
            return {}
    return {}


def heads(datasets: dict) -> dict:
    """{dataset: envelope header} of every API dataset in memory, cached by each file's SHA-256."""
    out = {}
    for name in sorted(set(datasets) - HIDDEN):
        entry = datasets[name].get("gzip")
        if not entry:
            continue
        key = (name, entry["sha256"])
        if key not in _state["heads"]:
            _state["heads"] = {k: v for k, v in _state["heads"].items() if k[0] != name}
            _state["heads"][key] = envelope_head(entry["body"])
        out[name] = _state["heads"][key]
    return out


def api_index(datasets: dict, extra=None) -> dict:
    """The /data/v1/index.json document: every dataset with its latest run and links. `extra`: {name: header} of
    datasets served from elsewhere (recent_manoeuvres, when its pages are on)."""
    found = heads(datasets)
    found.update(extra or {})
    by = copies(datasets)
    out = []
    for name, head in sorted(found.items()):
        rows = by.get(name, [])
        out.append({"dataset": name, "schema": head.get("schema"), "count": head.get("count"),
                    "generated_at": head.get("generated_at"), "run_id": head.get("run_id"),
                    "attribution": head.get("attribution") or [], "caution": head.get("caution"),
                    "citation": head.get("citation"),
                    "latest": f"{SITE}{API_PATH}/{name}/latest.json",
                    "copies": f"{SITE}{API_PATH}/{name}/index.json" if rows else None,
                    "copies_live": len(rows),
                    "schema_url": f"{SITE}{API_PATH}/{name}/schema/{head.get('schema')}.json"
                    if head.get("schema") else None})
    return {"api": "v1", "site": SITE, "datasets": out,
            "addresses": {"latest": f"{API_PATH}/{{dataset}}/latest.json",
                          "runs": f"{API_PATH}/{{dataset}}/runs/{{YYYY-MM-DDTHHMMZ}}.json",
                          "daily": f"{API_PATH}/{{dataset}}/daily/{{YYYY-MM-DD}}.json",
                          "monthly": f"{API_PATH}/{{dataset}}/monthly/{{YYYY-MM}}.json"},
            "recent_days": RECENT_DAYS, "copies_kept": "for good"}


def dataset_index(name: str, rows: list, older=(), month=None) -> dict:
    """A dataset's list of copies: the last RECENT_DAYS days (older: the months with older lists), or one month's."""
    out = {"dataset": name}
    if month:
        out["month"] = month
    out.update({"count": len(rows), "copies": [{k: r.get(k) for k in PUBLIC_FIELDS} for r in rows]})
    if not month:
        out["recent_days"] = RECENT_DAYS
        out["older_months"] = [{"month": m, "index": f"{SITE}{API_PATH}/{name}/index/{m}.json"} for m in sorted(older, reverse=True)]
    return out


# ---- reading a dated copy -----------------------------------------------------------------------------------------

def _client():
    if _state["client"] is None:
        import boto3
        region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "eu-west-1"
        _state["client"] = boto3.client("s3", region_name=region)
    return _state["client"]


def open_copy(row: dict, enc: str):
    """An iterator over the copy's bytes in `enc` ('br' or 'gz'), checked against the index before the first byte is
    returned. Raises Unavailable."""
    rel = f"{row['store']}/{row['dataset']}/{row['stamp']}.json.{enc}"
    sha = row[f"{enc}_sha256"]
    bucket = os.environ.get("SATTRACK_S3_BUCKET")
    if bucket:
        kw = {"Bucket": bucket, "Key": PREFIX + rel, "ChecksumMode": "ENABLED"}
        if row.get(f"{enc}_etag"):
            kw["IfMatch"] = row[f"{enc}_etag"]
        try:
            resp = _client().get_object(**kw)
        except Exception as exc:  # noqa: BLE001 - reported by type only, never the bucket or key
            raise Unavailable(type(exc).__name__) from None
        stored = resp.get("ChecksumSHA256")
        want = base64.b64encode(bytes.fromhex(sha)).decode()
        if stored != want and not (stored is None and row.get(f"{enc}_etag")):
            resp["Body"].close()
            raise Unavailable("stored checksum does not match the index")
        if resp.get("ContentLength") not in (None, row[f"{enc}_bytes"]):
            resp["Body"].close()
            raise Unavailable("size does not match the index")
        return resp["Body"].iter_chunks(CHUNK)
    data_dir = os.environ.get("SATTRACK_APP_DATA_DIR")
    path = Path(data_dir or "") / "copies" / "v1" / rel
    if not data_dir or not path.is_file():
        raise Unavailable("copy missing")
    import hashlib
    h = hashlib.sha256()
    with path.open("rb") as fh:   # a local folder (development, CI): checked whole first, then streamed
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            h.update(chunk)
    if h.hexdigest() != sha:
        raise Unavailable("local copy does not match the index")

    def chunks():
        with path.open("rb") as fh:
            yield from iter(lambda: fh.read(CHUNK), b"")
    return chunks()


def _guarded(chunks, release):
    """Yield the body, then free its download slot: when it is fully sent, or closed early (GeneratorExit)."""
    try:
        yield from chunks
    finally:
        release()


def _slot_holder(slots):
    """A release function for one acquired slot that frees it once, however often it is called."""
    released = threading.Event()

    def release():
        if not released.is_set():
            released.set()
            slots.release()
    return release


def inflate(chunks):
    """Decompress a gzip stream chunk by chunk (identity responses)."""
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    for chunk in chunks:
        out = d.decompress(chunk)
        if out:
            yield out
    tail = d.flush()
    if tail:
        yield tail


# ---- routes -------------------------------------------------------------------------------------------------------

def register_api_routes(server):
    """Add the /data/v1 routes (D-122) to the Flask server behind the Dash app."""
    from flask import Response, abort, request
    from werkzeug.http import parse_etags

    from app.core import orbit_history
    from app.core.data_files import choose_encoding, dataset_response
    from app.core.state import get_app_data

    def datasets():
        return get_app_data()["data"].get("datasets", {})

    def manoeuvres_on():
        return orbit_history.enabled()

    def json_response(doc, status=200, headers=None):
        body = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        h = {"Cache-Control": "no-cache", "Access-Control-Allow-Origin": "*", **(headers or {})}
        return Response(body, status=status, mimetype="application/json", headers=h)

    def busy():
        return json_response({"error": "too many downloads at once; try again shortly"}, 503, {"Retry-After": "30"})

    def capped(response):
        """Hold one download slot while the body is sent; release it when the response closes."""
        slots = _state["slots"]
        if not slots.acquire(blocking=False):
            return busy()
        release = _slot_holder(slots)
        response.response = _guarded(response.response, release)
        response.call_on_close(release)   # a body never started (e.g. HEAD) is freed on close
        return response

    def served(name):
        return NAME.match(name) and name not in HIDDEN and (
            name in datasets() or (name == "recent_manoeuvres" and manoeuvres_on()))

    @server.route(API_PATH + "/index.json")
    def api_list():
        extra = {}
        if manoeuvres_on():
            try:
                body = orbit_history.recent_manoeuvres_bytes("gzip")
            except orbit_history.Unavailable:
                body = None
            if body:
                extra["recent_manoeuvres"] = envelope_head(body)
        return json_response(api_index(datasets(), extra))

    @server.route(API_PATH + "/<name>/latest.json")
    def api_latest(name):
        if not served(name):
            abort(404)
        if name == "objects" and request.args:   # D-124: a group by query filters
            from app.core.data_select import filtered_json
            return filtered_json(request.args)
        if name in datasets():
            response = dataset_response(name, request.headers.get("Accept-Encoding"),
                                        request.headers.get("If-None-Match"))
        else:   # recent_manoeuvres, published under app/history/ (D-106)
            enc = choose_encoding(request.headers.get("Accept-Encoding"), {"br": 1, "gzip": 1})
            if enc is None:
                return Response("Not Acceptable\n", status=406, mimetype="text/plain",
                                headers={"Vary": "Accept-Encoding"})
            try:
                body = orbit_history.recent_manoeuvres_bytes("br" if enc == "br" else "gzip")
            except orbit_history.Unavailable:
                return json_response({"error": "unavailable just now"}, 503, {"Retry-After": "60"})
            if body is None:
                abort(404)
            import hashlib
            etag = hashlib.sha256(body).hexdigest() + ("-identity" if enc == "identity" else "")
            headers = {"ETag": f'"{etag}"', "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
            inm = request.headers.get("If-None-Match")
            if inm and parse_etags(inm).contains_weak(etag):
                return Response(status=304, headers=headers)
            if enc != "identity":
                headers["Content-Encoding"] = enc
            response = Response(inflate([body]) if enc == "identity" else body, mimetype="application/json",
                                headers=headers)
        if response is None:
            abort(404)
        response.headers["Access-Control-Allow-Origin"] = "*"
        return capped(response) if response.status_code == 200 else response

    @server.route(API_PATH + "/<name>/index.json")
    def api_dataset_index(name):
        if not served(name):
            abort(404)
        return json_response(dataset_index(name, copies(datasets()).get(name, []), months(datasets())))

    @server.route(API_PATH + "/<name>/index/<month>.json")
    def api_month_index(name, month):
        if not served(name) or not MONTH.match(month):
            abort(404)
        try:
            by = month_copies(datasets(), month)
        except Unavailable:
            return json_response({"error": "this list is unavailable just now"}, 503, {"Retry-After": "60"})
        if not by or not by.get(name):
            abort(404)
        return json_response(dataset_index(name, by[name], month=month))

    @server.route(API_PATH + "/<name>/schema/<int:n>.json")
    def api_schema(name, n):
        path = CONTRACTS_DIR / f"{name}.schema.json"
        if not served(name) or not path.is_file():
            abort(404)
        contract = json.loads(path.read_text(encoding="utf-8"))
        if contract.get("properties", {}).get("schema", {}).get("const") != n:
            abort(404)
        return json_response(contract)

    def send_copy(row):
        enc = choose_encoding(request.headers.get("Accept-Encoding"), {"br": 1, "gzip": 1})
        if enc is None:
            return Response("Not Acceptable\n", status=406, mimetype="text/plain", headers={"Vary": "Accept-Encoding"})
        file_enc = "br" if enc == "br" else "gz"
        etag = row[f"{file_enc}_sha256"] + ("-identity" if enc == "identity" else "")
        headers = {"ETag": f'"{etag}"', "Cache-Control": IMMUTABLE, "Vary": "Accept-Encoding",
                   "Access-Control-Allow-Origin": "*"}
        inm = request.headers.get("If-None-Match")
        if inm and parse_etags(inm).contains_weak(etag):
            return Response(status=304, headers=headers)
        slots = _state["slots"]
        if not slots.acquire(blocking=False):
            return busy()
        try:
            chunks = open_copy(row, file_enc)
        except Unavailable:
            slots.release()
            return json_response({"error": "this copy is unavailable just now"}, 503, {"Retry-After": "60"})
        if enc != "identity":
            headers["Content-Encoding"] = enc
            headers["Content-Length"] = str(row[f"{file_enc}_bytes"])
        release = _slot_holder(slots)
        body = _guarded(inflate(chunks) if enc == "identity" else chunks, release)
        response = Response(body, mimetype="application/json", headers=headers, direct_passthrough=True)
        response.call_on_close(release)
        return response

    def find_or_unavailable(name, month, find, key):
        try:
            return find(rows_for(datasets(), name, month), key), None
        except Unavailable:
            return None, json_response({"error": "this copy is unavailable just now"}, 503, {"Retry-After": "60"})

    @server.route(API_PATH + "/<name>/runs/<stamp>.json")
    def api_run(name, stamp):
        if not served(name) or not STAMP.match(stamp):
            abort(404)
        row, problem = find_or_unavailable(name, stamp[:7], find_run, stamp)
        if problem is not None:
            return problem
        if row is None:
            abort(404)
        return send_copy(row)

    @server.route(API_PATH + "/<name>/daily/<day>.json")
    def api_daily(name, day):
        if not served(name) or not DAY.match(day):
            abort(404)
        row, problem = find_or_unavailable(name, day[:7], find_day, day)
        if problem is not None:
            return problem
        if row is None:
            abort(404)
        return send_copy(row)

    @server.route(API_PATH + "/<name>/monthly/<month>.json")
    def api_monthly(name, month):
        if not served(name) or not MONTH.match(month):
            abort(404)
        row, problem = find_or_unavailable(name, month, find_month, month)
        if problem is not None:
            return problem
        if row is None:
            abort(404)
        return send_copy(row)

