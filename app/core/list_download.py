"""The list download (roadmap 5.5, D-063): the objects the current filters select, as a CSV for analysts and
journalists. POST /download/objects.csv with the page's filter spec in the form field `spec`.

The file
- Rows: exactly the objects the filter spec selects on the objects dataset, the number the panel's count shows, in
  SATCAT order. Objects SGP4 cannot place are included (the file holds catalogue data, not positions).
- Columns: the data contract's own field names (docs/app-data-contract.md), every field of `objects` and then every
  field of `object_detail`, written out below. No display labels and no renaming.
- Notes: lines beginning with `#` above the header row carry the download time (UTC), the as-of dates, the filters in
  words, the citations and licences, and the conjunction caution. `pandas.read_csv(path, comment="#")` skips them.
- Cells: numbers as they are in the dataset (never rounded); text always in double quotes; a list joined with "; ";
  a gap is an empty cell.
- CSV injection (OWASP): a text cell beginning with = + - @ (after any spaces), tab or carriage return gets a single
  quote in front, every text cell is quoted and quotes are doubled, so a spreadsheet shows the text and never runs it.
  The same quote goes in after a semicolon inside a cell (Excel splits there in semicolon locales), and the notes get
  the same treatment for each cell a spreadsheet would split them into.
- UTF-8 with a byte-order mark: without it Excel reads the file in the Windows code page and garbles names such as
  "Société Européenne Des Satellites" (131 objects' owner on 28 Nov 2026). pandas and Python's "utf-8-sig" skip it.

Memory and time (D-063). Each object's CSV row is rendered once at start-up and kept in zlib-compressed blocks of
BLOCK_ROWS rows (about 3 MB per worker for the full catalogue; 21 MB if left uncompressed), so a download only
decompresses the blocks it needs and joins their rows: no per-request parsing of object_detail and no DataFrame.
The response is streamed block by block, gzip-compressed on the way when the browser accepts it, so a request holds
under 2 MB and, behind gunicorn's threads (Procfile), a slow download occupies one thread, not a worker.
"""
from __future__ import annotations

import json
import math
import re
import zlib
from datetime import datetime, timezone

import numpy as np
from flask import Response, abort, request

from app.core import filter_spec
from app.core.sources import CAUTION, DATA_SOURCES, DOCS, SITE

ROUTE = "/download/objects.csv"

# Every field of the objects dataset, in the contract's order (app/contracts/objects.schema.json), but
# operator_group_name and span_m: object_detail carries the same values (D-061), and the file gives each once, in
# object_detail's place, as before objects had them (schema 4, D-073; schema 5, D-084); and but
# estimated_standard_magnitude, used only to rank passes and not shown to users for now (owner, 7 Dec 2026: "Rank
# only, for now", D-084). On an older objects file the newer fields' cells are empty.
NOT_DOWNLOADED = ("estimated_standard_magnitude",)
OBJECT_FIELDS = (
    "satcat_id", "object_id", "object_name", "object_type", "epoch", "mean_motion", "eccentricity", "inclination",
    "ra_of_asc_node", "arg_of_pericenter", "mean_anomaly", "bstar", "mean_motion_dot", "mean_motion_ddot",
    "rev_at_epoch", "element_set_no", "ephemeris_type", "classification_type", "orbital_period",
    "operational_status", "orbit_class", "flag_highly_elliptical", "owner_country", "launch_year", "mission_category_labels",
    "ownership_class_labels", "launch_vehicle_brand", "site_location_country", "satellite_constellation_name",
    "primary_satellite_system_name", "satellite_system_names", "flag_space_station",
    "length_m", "diameter_m", "shape",
)
# Every field of the object_detail dataset but its key, in the contract's order (app/contracts/object_detail.schema.json)
DETAIL_FIELDS = (
    "jcat", "jcat_link_method", "object_type_source", "operational_status_source", "flag_still_operating",
    "flag_still_transmitting", "end_operation_date", "end_operation_date_precision", "end_transmission_date",
    "end_transmission_date_precision", "end_of_life_code", "flag_orbit_conflict", "owner_country_codes",
    "owner_country_source", "owner_org_codes", "owner_org_names", "operator_name", "operator_group_name",
    "manufacturer_org_codes", "manufacturer_org_names", "launch_agency_org_codes", "launch_agency_org_names",
    "launch_datetime", "launch_datetime_precision", "launch_details_source", "flag_catalog_match_uncertain",
    "site_code", "site_name", "site_latitude", "site_longitude", "launch_vehicle_type", "launch_vehicle_family",
    "flight_id", "satellite_program", "satellite_program_family", "constellation_plane", "mission_details_source",
    "apoapsis", "periapsis", "rcs_size", "mass_kg", "flag_mass_estimated", "dry_mass_kg", "span_m",
    "gcat_updated_at",
)
COLUMNS = OBJECT_FIELDS + DETAIL_FIELDS

LIST_SEPARATOR = "; "
NEWLINE = "\r\n"            # RFC 4180
BOM = b"\xef\xbb\xbf"
FORMULA_TRIGGERS = ("=", "+", "-", "@")
MAX_FORM_BYTES = 64_000     # the page's spec is a few hundred bytes; a body above this is refused unread
BUILD_ROWS = 4_000          # rows rendered at a time at start-up (a multiple of BLOCK_ROWS)
BLOCK_ROWS = 500            # rows per compressed block, and per chunk of the response (about 320 kB of CSV)

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
# a control character or a double quote anywhere, or = + - @ at the start (after spaces) or after a semicolon
_NEEDS_CARE = re.compile(r'[\x00-\x1f\x7f"]|^ *[=+\-@]|;\s*[=+\-@]')
_AFTER_SEMICOLON = re.compile(r"(;\s*)([=+\-@])")
_NOTE_CELL_START = re.compile(r"([,;\t])(\s*)([=+\-@])")


def _now():
    """The download's time (UTC). A function so the tests can fix it."""
    return datetime.now(timezone.utc)


# ---- cells --------------------------------------------------------------------------------------------------------

def text_cell(value: str) -> str:
    """One text cell, safe to open in a spreadsheet (OWASP, CSV injection): control characters become spaces (so a
    row is always one line), a leading = + - @ gets a single quote in front, the cell is wrapped in double quotes and
    its own double quotes are doubled. A cell that began with a tab or carriage return begins with a space after the
    first step, and the check looks past leading spaces, so it is covered too. The same quote goes in after a
    semicolon: where Excel separates on semicolons (locales with a decimal comma) it splits a comma-separated line
    there, quoted or not, and the text after it would start a cell."""
    if not _NEEDS_CARE.search(value):   # nearly every cell: nothing to guard, so only the quotes
        return '"' + value + '"'
    value = _CONTROL.sub(" ", value)
    if value.lstrip(" ").startswith(FORMULA_TRIGGERS):
        value = "'" + value
    value = _AFTER_SEMICOLON.sub(r"\1'\2", value)
    return '"' + value.replace('"', '""') + '"'


def cell(value) -> str:
    """One CSV cell from a dataset value: a gap is empty, a number is written as it is (repr keeps every digit),
    text and lists go through text_cell. Only real numbers are left unquoted, so text can never pass as one."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value) if value == value and abs(value) != float("inf") else ""
    if isinstance(value, (list, tuple)):
        return text_cell(LIST_SEPARATOR.join(str(v) for v in value if v is not None)) if value else ""
    return text_cell(str(value))


def note_line(text: str) -> str:
    """One note line ("# ..."). It must start with a bare # for pandas' comment="#", so it cannot be quoted: instead
    control characters and double quotes are removed, and wherever a spreadsheet would start a new cell (after a
    comma, semicolon or tab) a leading = + - @ gets the single quote."""
    text = _CONTROL.sub(" ", text).replace('"', "'")
    return "# " + _NOTE_CELL_START.sub(r"\1\2'\3", text)


# ---- the rows, rendered once --------------------------------------------------------------------------------------

def _stamp(value) -> str | None:
    """'2026-11-27 20:38:08 UTC' from an ISO date-time (the datasets' form) or the app CSV's 'dd/mm/YYYY, HH:MM:SS';
    None when there is no value; the text itself if it is neither form."""
    if not value or not isinstance(value, str):
        return None
    for parse in (lambda v: datetime.fromisoformat(v), lambda v: datetime.strptime(v, "%d/%m/%Y, %H:%M:%S")):
        try:
            when = parse(value)
        except ValueError:
            continue
        if when.tzinfo is not None:
            when = when.astimezone(timezone.utc)
        return when.strftime("%Y-%m-%d %H:%M:%S UTC")
    return value


def _column(values: list) -> list[str]:
    """One column's cells: cell() for every value, taking the quick way when the whole column is of one kind (which
    the contract makes every column): whole numbers, numbers, text (each distinct value rendered once), or lists
    (each distinct list rendered once). Anything else goes through cell() value by value."""
    kinds = {v.__class__ for v in values if v is not None}
    if kinds <= {int}:
        return ["" if v is None else str(v) for v in values]
    if kinds <= {int, float} and all(v is None or math.isfinite(v) for v in values):
        return ["" if v is None else repr(v) for v in values]
    if kinds == {str}:
        done = {v: text_cell(v) for v in set(values) if v is not None}
        done[None] = ""
        return [done[v] for v in values]
    if kinds == {list} and all(e.__class__ is str for v in values if v for e in v):
        done = {key: cell(list(key)) for key in {tuple(v) for v in values if v is not None}}
        return ["" if v is None else done[tuple(v)] for v in values]
    return [cell(v) for v in values]


def build_table(objects_doc: dict, detail_records: list | None, elements_downloaded: str | None = None) -> dict:
    """Render every object's CSV row, at start-up (app/core/state.py).

    @param objects_doc: the objects dataset (envelope and records)
    @param detail_records: object_detail's records, or None when that dataset is not published: its columns are then
        empty and the notes say so
    @param elements_downloaded: when the element sets were downloaded from Space-Track (the app's "Data updated" time)
    @return: {"ids": satcat_id per row, "blocks": the rows' bytes, BLOCK_ROWS rows per zlib-compressed block (row i
              is line i % BLOCK_ROWS of block i // BLOCK_ROWS), "as_of": the dates the notes quote, "has_details": bool}
    """
    records = objects_doc["records"]
    ids = [rec["satcat_id"] for rec in records]
    details = {r["satcat_id"]: r for r in detail_records or []}
    empty = {}
    detail_rows = [details.get(i, empty) for i in ids]
    stamps = [d["gcat_updated_at"] for d in detail_rows if d.get("gcat_updated_at")]
    gcat = max(stamps) if stamps else None
    # Rendered a column at a time (_column: far quicker than cell by cell), a few blocks' rows at once, so start-up
    # never holds every row as text (two workers start together on a 512 MB dyno)
    blocks = []
    for start in range(0, len(records), BUILD_ROWS):
        some, some_details = records[start:start + BUILD_ROWS], detail_rows[start:start + BUILD_ROWS]
        columns = ([_column([rec.get(f) for rec in some]) for f in OBJECT_FIELDS]
                   + [_column([det.get(f) for det in some_details]) for f in DETAIL_FIELDS])
        rows = [(",".join(cells) + NEWLINE).encode("utf-8") for cells in zip(*columns)]
        blocks += [zlib.compress(b"".join(rows[i:i + BLOCK_ROWS]), 6) for i in range(0, len(rows), BLOCK_ROWS)]
    return {
        "ids": np.asarray(ids, dtype=np.int64),
        "blocks": blocks,
        "has_details": detail_records is not None,
        "as_of": {"elements": _stamp(elements_downloaded), "details": _stamp(gcat),
                  "published": _stamp(objects_doc.get("generated_at")), "run_id": objects_doc.get("run_id")},
    }


def select(table: dict, filter_table, spec: dict | None) -> np.ndarray:
    """Row numbers (in the table) of the objects the spec selects, in the table's order: the same rule as every view
    (filter_spec.apply on the filter table). None selects nothing."""
    if spec is None:
        return np.empty(0, dtype=np.int64)
    ids = filter_table.loc[filter_spec.apply(spec, filter_table), "satcat_id"].to_numpy()
    return np.flatnonzero(np.isin(table["ids"], ids))


# ---- the notes ----------------------------------------------------------------------------------------------------

def _words(value) -> str:
    return "Unknown (no value)" if value is None else str(value)


def describe_filters(spec: dict) -> list[str]:
    """The spec in words, one line per clause: the label people see in the panel, the field it filters, and the
    values. A null in a spec is a missing value (D-032), which the panel calls Unknown."""
    lines = []
    for clause in spec["clauses"]:
        field, op, value = clause["field"], clause["op"], clause["value"]
        name = f"{filter_spec.label(field)} ({field})"
        if op == "eq":
            lines.append(f"{name} is {_words(value)}")
        elif op in ("in", "not_in", "contains_any"):
            verb = {"in": "is one of", "not_in": "is none of", "contains_any": "includes any of"}[op]
            lines.append(f"{name} {verb}: {LIST_SEPARATOR.join(_words(v) for v in value)}")
        elif op == "between":
            also = " or Unknown (no value)" if value.get("include_missing") else ""
            lines.append(f"{name} from {value['min']} to {value['max']}{also}")
        elif op == "is_missing":
            lines.append(f"{name} {'is Unknown (no value)' if value else 'has a value'}")
    return lines or ["none: every tracked object"]


def notes(table: dict, spec: dict, rows: int, now: datetime) -> list[str]:
    """The note lines above the header row, without their "# "."""
    as_of = table["as_of"]
    out = [
        f"SatTrack: the objects matching the tracker's filters. {SITE}",
        f"Downloaded: {now.strftime('%Y-%m-%d %H:%M:%S')} UTC",
        f"Rows: {rows} of {len(table['ids'])} tracked objects",
        "Filters applied (every line must hold):",
        *[f"  {line}" for line in describe_filters(spec)],
        f"Orbital elements as of: {as_of['elements'] or as_of['published'] or 'unknown'} (downloaded from Space-Track; "
        "each row's epoch is the date of its element set)",
        (f"Details as of: {as_of['details'] or 'unknown'} (GCAT; each row's gcat_updated_at)" if table["has_details"]
         else "Details: not available at the time of this download; the columns from jcat onwards are empty"),
        f"Published by SatTrack: {as_of['published'] or 'unknown'}" + (f" ({as_of['run_id']})" if as_of["run_id"] else ""),
        "Sources:",
        *[f"  {title}: {who} ({href}). {text}" for title, who, href, text in DATA_SOURCES],
        f"Caution: {CAUTION}",
        f"Columns: the field names of SatTrack's data contract (objects then object_detail). Definitions: {DOCS}",
        "orbit_class: LEO, MEO, GSO (geosynchronous), GEO (geostationary) or VHEO (very high Earth orbit), by orbital period with GCAT's (J. McDowell) "
        "edges. flag_highly_elliptical: 1 when the eccentricity is 0.50 or more (GCAT), in any class.",
        "A list in one cell is joined with a semicolon and a space. A gap is an empty cell.",
        "Text beginning with = + - or @ has a ' put in front so that a spreadsheet does not run it as a formula.",
        "Lines beginning with # are notes. In pandas: read_csv(path, comment='#')",
    ]
    return out


# ---- the response -------------------------------------------------------------------------------------------------

def csv_chunks(table: dict, positions: np.ndarray, note_lines: list[str]):
    """The file, in chunks of bytes: the byte-order mark, the notes, the header row, then the selected rows."""
    head = [note_line(n) for n in note_lines] + [",".join(COLUMNS)]
    yield BOM + (NEWLINE.join(head) + NEWLINE).encode("utf-8")
    positions = np.asarray(positions, dtype=np.int64)
    numbers, starts = np.unique(positions // BLOCK_ROWS, return_index=True)
    total, end = len(table["ids"]), NEWLINE.encode("ascii")
    for number, wanted in zip(numbers, np.split(positions % BLOCK_ROWS, starts[1:])):
        block = zlib.decompress(table["blocks"][number])
        if len(wanted) == min(BLOCK_ROWS, total - number * BLOCK_ROWS):   # the whole block: as it is
            yield block
        else:   # a row never holds a line break (text_cell), so the block splits into its rows
            lines = block.split(end)
            yield b"".join(lines[i] + end for i in wanted)


def gzip_chunks(chunks):
    """The same chunks as one gzip stream, compressed as they pass."""
    packer = zlib.compressobj(6, zlib.DEFLATED, 31)   # 31: gzip header and trailer
    for chunk in chunks:
        packed = packer.compress(chunk)
        if packed:
            yield packed
    yield packer.flush()


def file_name(now: datetime) -> str:
    return f"sattrack-objects-{now.strftime('%Y-%m-%d')}.csv"


def register_download_route(server, get_app_data):
    """Add POST /download/objects.csv to the Flask server behind the Dash app. A form post, so the page needs no
    script for it and a long spec is not cut off by a URL length limit."""

    @server.route(ROUTE, methods=["GET", "POST"])
    def download_objects():
        if request.method != "POST":   # named here, or Dash's catch-all route would answer a GET with the page shell
            abort(405)
        if (request.content_length or 0) > MAX_FORM_BYTES:
            abort(413)
        try:
            spec = filter_spec.validate(json.loads(request.form.get("spec", "")))
        except (ValueError, RecursionError):   # not JSON, or not a filter spec
            abort(400)
        app_data = get_app_data()
        table = app_data["data"]["download"]
        positions = select(table, app_data["filter"]["table"], spec)
        now = _now()
        chunks = csv_chunks(table, positions, notes(table, spec, len(positions), now))
        headers = {"Content-Disposition": f'attachment; filename="{file_name(now)}"', "Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff", "Vary": "Accept-Encoding"}
        if request.accept_encodings["gzip"] > 0:
            chunks = gzip_chunks(chunks)
            headers["Content-Encoding"] = "gzip"   # also tells flask-compress to leave the body alone
        return Response(chunks, mimetype="text/csv", headers=headers)
