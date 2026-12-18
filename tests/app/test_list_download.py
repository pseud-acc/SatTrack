"""The list download (roadmap 5.5, D-063): POST /download/objects.csv, through the Flask server, on the sample.

Scope: the rows are exactly the objects the filters select (ids worked out here with plain pandas over the sample's
objects dataset, for specs the page's own filter callback builds); the columns are the data contract's field names
(read here from the two JSON Schemas); every cell is the dataset's own value (read here with gzip + json); the notes
carry the download time, the as-of dates, the filters in words, the citations, the licence and the conjunction
caution; pandas reads the file with comment="#"; a hostile name or filter value can't become a spreadsheet formula
(OWASP's CSV injection rules, checked by splitting the file the way a spreadsheet does); the response is streamed,
gzip when the browser accepts it, and named with the date; a request that isn't a filter spec is refused.
Nothing here is computed with the app's helpers except the code under test.
"""
import csv
import gzip
import io
import json
from datetime import datetime, timezone

import pandas as pd
import pytest

from _support import ALL_ORBITS, APP_DATA_DIR, REPO_ROOT, STATUS_KEEPS, objects_sample

from app.core import list_download

URL = "/download/objects.csv"
NOW = datetime(2026, 11, 29, 14, 32, 5, tzinfo=timezone.utc)
TYPES, STATUS, ORBIT = "type-filter-checkbox.value", "status-filter-checkbox.value", "orbit-filter-checkbox.value"
EVERY_TYPE = ["PAYLOAD", "ROCKET BODY", "DEBRIS"]
TRIGGERS = ("=", "+", "-", "@", "\t", "\r")


@pytest.fixture(autouse=True)
def fixed_download_time(monkeypatch):
    monkeypatch.setattr(list_download, "_now", lambda: NOW)


@pytest.fixture(scope="module")
def objects():
    return objects_sample()


@pytest.fixture(scope="module")
def details():
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))
    return {r["satcat_id"]: r for r in doc["records"]}


def contract_fields(dataset):
    schema = json.loads((REPO_ROOT / "app" / "contracts" / f"{dataset}.schema.json").read_text(encoding="utf-8"))
    return list(schema["$defs"]["record"]["properties"])


def post(client, spec, **headers):
    return client.post(URL, data={"spec": json.dumps(spec)}, headers=headers)


def parse(body):
    """(notes, header, rows) from the file's bytes with the standard csv module: the lines beginning with # (without
    the "# "), the header row, and one dict of text cells per data row."""
    assert body.startswith(b"\xef\xbb\xbf"), "no UTF-8 byte-order mark"
    lines = body.decode("utf-8-sig").split("\r\n")
    notes = [line[2:] for line in lines if line.startswith("#")]
    data = [line for line in lines if not line.startswith("#")]
    assert lines[:len(notes)] == ["# " + n for n in notes], "the notes must all come before the header row"
    reader = csv.reader(io.StringIO("\r\n".join(data)))
    header = next(reader)
    return notes, header, [dict(zip(header, row, strict=True)) for row in reader]


def expected_ids(objects, status="Active", orbit=tuple(ALL_ORBITS), types=("PAYLOAD",), owner=()):
    """satcat_ids the filters select, with plain pandas: the panel's rules (Inactive also covers a missing status).
    No SGP4: the download holds every selected object, placeable or not."""
    st = objects["operational_status"]
    keeps = STATUS_KEEPS[status]
    keep = st.isin(keeps) | (st.isna() & ("Inactive" in keeps))
    keep &= objects["object_type"].isin(list(types)) & objects["orbit_class"].isin(list(orbit))
    if owner:
        keep &= objects["owner_country"].isin(list(owner))
    return sorted(int(i) for i in objects.loc[keep, "satcat_id"])


def most_common_owner(objects):
    active = objects[(objects.object_type == "PAYLOAD") & (objects.operational_status == "Active")]
    return active["owner_country"].value_counts().index[0]


# ---- rows -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("values, expect", [
    ({}, dict()),
    ({ORBIT: ["GSO"]}, dict(orbit=["GSO"])),
    ({TYPES: EVERY_TYPE, STATUS: "All"}, dict(status="All", types=EVERY_TYPE)),
    ({TYPES: ["DEBRIS"], STATUS: "Inactive"}, dict(status="Inactive", types=["DEBRIS"])),
    ({TYPES: ["ROCKET BODY", "DEBRIS"], STATUS: "All", ORBIT: ["LEO"]},
     dict(status="All", types=["ROCKET BODY", "DEBRIS"], orbit=["LEO"])),
], ids=["start", "GSO", "every type", "debris only", "junk in LEO"])
def test_rows_are_exactly_the_objects_the_filters_select(client, callbacks, objects, values, expect):
    response = post(client, callbacks.spec_for(values))
    assert response.status_code == 200
    notes, _, rows = parse(response.data)
    want = expected_ids(objects, **expect)
    assert len(want) > 0
    assert [int(r["satcat_id"]) for r in rows] == want          # the same objects, in SATCAT order, none twice
    assert f"Rows: {len(want)} of {len(objects)} tracked objects" in notes


def test_rows_follow_a_dropdown_filter(client, callbacks, objects):
    owner = most_common_owner(objects)
    response = post(client, callbacks.spec_for({"owner-filter-multi-dropdown.value": [owner]}))
    _, _, rows = parse(response.data)
    want = expected_ids(objects, owner=[owner])
    assert 0 < len(want) < len(expected_ids(objects))
    assert [int(r["satcat_id"]) for r in rows] == want
    assert {r["owner_country"] for r in rows} == {owner}


def test_the_download_holds_objects_the_list_cannot_place(client, callbacks, objects, t_ref):
    """The file is catalogue data: an object SGP4 can't place now is still in it (the list leaves it out). With every
    type and status the file has every object of the three offered types."""
    response = post(client, callbacks.spec_for({TYPES: EVERY_TYPE, STATUS: "All"}))
    _, _, rows = parse(response.data)
    assert len(rows) == int(objects["object_type"].isin(EVERY_TYPE).sum())


def test_a_filter_matching_nothing_gives_the_notes_and_the_header_only(client):
    spec = {"version": 1, "clauses": [{"field": "satcat_id", "op": "eq", "value": 999999999}]}
    notes, header, rows = parse(post(client, spec).data)
    assert rows == [] and header[0] == "satcat_id" and any(n.startswith("Rows: 0 of ") for n in notes)


# ---- columns and cells ----------------------------------------------------------------------------------------------

def test_columns_are_the_contracts_field_names(client, callbacks):
    """Every field of `objects`, then every field of `object_detail` but its key, in the contracts' order; a field both
    carry (operator_group_name, D-073; span_m, D-084) once, in object_detail's place. The estimated brightness is left
    out: it ranks passes and is not shown to users for now (owner, 7 Dec 2026: "Rank only, for now", D-084)."""
    _, header, _ = parse(post(client, callbacks.spec_for({})).data)
    detail = [f for f in contract_fields("object_detail") if f != "satcat_id"]
    not_downloaded = {"estimated_standard_magnitude"}
    assert header == [f for f in contract_fields("objects") if f not in detail and f not in not_downloaded] + detail
    assert len(header) == len(set(header))
    assert "estimated_standard_magnitude" not in header
    for field in ("length_m", "diameter_m", "span_m", "shape"):
        assert field in header
    for field in ("operator_group_name", "operator_name", "owner_org_names", "launch_datetime", "site_name",
                  "gcat_updated_at", "epoch", "mean_motion"):
        assert field in header


def expected_cell(value):
    """The text a cell should hold for a dataset value, written out independently: a gap is empty, a list is joined
    with "; ", OWASP's quote in front of a leading = + - @."""
    if value is None or value == []:
        return ""
    if isinstance(value, list):
        value = "; ".join(value)
    if isinstance(value, str):
        return "'" + value if value.startswith(TRIGGERS) else value
    return value   # a number: compared as a number


def test_every_cell_is_the_datasets_own_value(client, callbacks, objects, details):
    _, header, rows = parse(post(client, callbacks.spec_for({TYPES: EVERY_TYPE, STATUS: "All"})).data)
    records = {r["satcat_id"]: r for r in objects.astype(object).where(objects.notna(), None).to_dict("records")}
    object_fields = contract_fields("objects")
    checked = with_detail = 0
    for row in rows:
        satcat_id = int(row["satcat_id"])
        rec, det = records[satcat_id], details.get(satcat_id, {})
        with_detail += bool(det)
        for field in header:
            want = expected_cell(rec[field] if field in object_fields else det.get(field))
            got = row[field]
            if isinstance(want, str):
                assert got == want, (satcat_id, field)
            else:
                assert got != "" and float(got) == float(want), (satcat_id, field)   # exact: never rounded
            checked += 1
    assert checked == len(rows) * len(header) and len(rows) > 300
    assert 0 < with_detail <= len(rows)   # 4 sample objects have no detail record: their detail cells are empty


def test_a_size_gcat_gives_as_zero_is_blank(client, callbacks):
    """GCAT gives 0 m when it has no size (most debris); the download shows it as unknown, a blank cell, never "0"
    (owner, 7 Dec 2026: "Show as unknown", D-084). The sample has sized objects and debris without a size."""
    _, header, rows = parse(post(client, callbacks.spec_for({TYPES: EVERY_TYPE, STATUS: "All"})).data)
    sizes = ("length_m", "diameter_m", "span_m")
    assert all(float(row[f]) > 0 for row in rows for f in sizes if row[f] != "")
    debris = [row for row in rows if row["object_type"] == "DEBRIS"]
    assert debris and any(all(row[f] == "" for f in sizes) for row in debris)
    assert any(row["length_m"] != "" for row in rows)


def test_text_is_always_quoted_and_numbers_never(client, callbacks):
    """A quoted cell can't be split by a spreadsheet that separates on semicolons, and a # inside it isn't a comment
    to pandas; a bare cell is a number or empty."""
    body = post(client, callbacks.spec_for({})).data.decode("utf-8-sig")
    data = [line for line in body.split("\r\n") if line and not line.startswith("#")][1:]
    assert data
    for line in data:
        assert len(list(csv.reader([line]))[0]) == len(list_download.COLUMNS)
        for c in _bare_cells(line):
            assert c == "" or isinstance(float(c), float), line   # float() raises on anything but a number


def _bare_cells(line):
    """The unquoted cells of one CSV line (a small scanner, independent of the csv module's unquoting)."""
    out, cell, quoted, was_quoted = [], "", False, False
    for ch in line:
        if ch == '"':
            quoted, was_quoted = not quoted, True
        elif ch == "," and not quoted:
            if not was_quoted:
                out.append(cell)
            cell, was_quoted = "", False
        else:
            cell += ch
    if not was_quoted:
        out.append(cell)
    return out


# ---- notes ----------------------------------------------------------------------------------------------------------

def test_notes_carry_the_time_the_dates_the_sources_and_the_caution(client, callbacks, details):
    notes, _, _ = parse(post(client, callbacks.spec_for({})).data)
    text = "\n".join(notes)
    assert "Downloaded: 2026-11-29 14:32:05 UTC" in notes
    # as-of dates, read here from the sample's own files
    meta = pd.read_csv(APP_DATA_DIR / "last_data_update.csv")
    downloaded = datetime.strptime(meta.loc[meta["Source"] == "SpaceTrack_GP", "Last Update"].iloc[0],
                                   "%d/%m/%Y, %H:%M:%S")
    assert f"Orbital elements as of: {downloaded:%Y-%m-%d %H:%M:%S} UTC" in text
    gcat = max(d["gcat_updated_at"] for d in details.values() if d["gcat_updated_at"])
    assert f"Details as of: {gcat.replace('T', ' ')} UTC (GCAT" in text
    envelope = json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))
    published = datetime.fromisoformat(envelope["generated_at"]).astimezone(timezone.utc)
    assert f"Published by SatTrack: {published:%Y-%m-%d %H:%M:%S} UTC ({envelope['run_id']})" in notes
    # citations and licences (CLAUDE.md), and the caution, word for word
    assert "USSPACECOM via Space-Track.org (https://www.space-track.org/)" in text
    assert "GCAT (J. McDowell, planet4589.org) (https://planet4589.org/space/gcat/)" in text and "CC BY 4.0" in text
    assert "CelesTrak (Dr T.S. Kelso) (https://celestrak.org/)" in text
    assert "Caution: Public element sets must not be used for conjunction (collision) assessment." in notes
    assert "https://pseud-acc.github.io/SatTrack/" in text and "https://www.sattrackapp.com" in text
    # what the orbit fields hold (D-067): the five classes by period, and the 1/0 shape flag
    assert ("orbit_class: LEO, MEO, GSO (geosynchronous), GEO (geostationary) or VHEO (very high Earth orbit), by "
            "orbital period with GCAT's (J. McDowell) edges. flag_highly_elliptical: 1 when the eccentricity is 0.50 or "
            "more (GCAT), in any class.") in notes


def test_the_credits_are_the_sources_pages_own_wording(callbacks):
    """One wording for both: each credit and the caution in the file's notes is on the Sources page."""
    from test_pages import page, text
    shown = text(page(callbacks, "/sources"))
    for _, who, _, what in list_download.DATA_SOURCES:
        assert who in shown and what in shown
    assert list_download.CAUTION in shown


def test_notes_say_the_filters_in_words(client, callbacks, objects):
    owner = most_common_owner(objects)
    spec = callbacks.spec_for({TYPES: ["PAYLOAD", "DEBRIS"], STATUS: "Inactive", ORBIT: ["LEO", "GEO"],
                               "owner-filter-multi-dropdown.value": [owner, "Unknown"],
                               "purpose-filter-multi-dropdown.value": ["Navigation"],
                               "launchyear-filter-slider.value": [1990, 2020]})
    notes, _, _ = parse(post(client, spec).data)
    start = notes.index("Filters applied (every line must hold):")
    said = [n.strip() for n in notes[start + 1:start + 1 + len(spec["clauses"])]]
    assert sorted(said) == sorted([
        "Object type (object_type) is one of: PAYLOAD; DEBRIS",
        "Status (operational_status) is one of: Inactive; Unknown (no value)",
        "Orbit (orbit_class) is one of: LEO; GEO",
        "Launch year (launch_year) from 1990 to 2020",
        f"Owner (owner_country) is one of: {owner}; Unknown (no value)",
        "Purpose (mission_category_labels) includes any of: Navigation",
    ])


def test_every_operator_has_words():
    spec = {"version": 1, "clauses": [
        {"field": "satcat_id", "op": "eq", "value": 25544},
        {"field": "object_name", "op": "is_missing", "value": True},
        {"field": "owner_country", "op": "is_missing", "value": False},
        {"field": "orbit_class", "op": "not_in", "value": ["GEO", None]},
        {"field": "launch_year", "op": "between", "value": {"min": 2000, "max": 2010, "include_missing": True}},
        {"field": "satellite_system_names", "op": "contains_any", "value": ["GPS", None]}]}
    assert list_download.describe_filters(spec) == [
        "SATCAT number (satcat_id) is 25544",
        "Satellite name (object_name) is Unknown (no value)",
        "Owner (owner_country) has a value",
        "Orbit (orbit_class) is none of: GEO; Unknown (no value)",
        "Launch year (launch_year) from 2000 to 2010 or Unknown (no value)",
        "Satellite systems (satellite_system_names) includes any of: GPS; Unknown (no value)"]
    assert list_download.describe_filters({"version": 1, "clauses": []}) == ["none: every tracked object"]


# ---- pandas ---------------------------------------------------------------------------------------------------------

def test_pandas_reads_it_with_the_comment_character(client, callbacks, objects):
    body = post(client, callbacks.spec_for({TYPES: EVERY_TYPE, STATUS: "All"})).data
    df = pd.read_csv(io.BytesIO(body), comment="#", float_precision="round_trip")
    want = objects[objects["object_type"].isin(EVERY_TYPE)].sort_values("satcat_id").reset_index(drop=True)
    assert list(df.columns) == list(list_download.COLUMNS)
    assert df["satcat_id"].tolist() == want["satcat_id"].tolist()
    assert pd.api.types.is_integer_dtype(df["satcat_id"]) and pd.api.types.is_float_dtype(df["mean_motion"])
    assert df["mean_motion"].tolist() == want["mean_motion"].tolist()
    assert df["bstar"].tolist() == want["bstar"].tolist()            # negative numbers stay numbers
    assert (df["bstar"] < 0).any()
    names = want["object_name"].where(want["object_name"].notna(), None).tolist()
    assert df["object_name"].where(df["object_name"].notna(), None).tolist() == names
    # a list cell splits back into the dataset's list
    got = df["mission_category_labels"].fillna("").map(lambda v: v.split("; ") if v else []).tolist()
    assert got == [list(v) for v in want["mission_category_labels"]]


# ---- CSV injection (OWASP) ------------------------------------------------------------------------------------------

HOSTILE = ["=HYPERLINK(\"http://evil.example\",\"click\")", "+1+1", "-2+3", "@SUM(A1:A9)", "\t=1+1", "\r=1+1",
           "  =1+1", "=cmd|' /C calc'!A0", "a,=1+1", "x;=1+1", "SAT #1", "line\nbreak", 'say "hi"']


def hostile_document():
    record = {f: None for f in list_download.OBJECT_FIELDS}
    records = []
    for i, name in enumerate(HOSTILE, start=1):
        records.append({**record, "satcat_id": i, "object_name": name, "object_type": "PAYLOAD", "bstar": -0.5,
                        "mean_motion": 15.5, "mission_category_labels": [name, "=2+2"],
                        "satellite_system_names": []})
    return {"dataset": "objects", "count": len(records), "generated_at": "2026-11-28T01:30:33+00:00",
            "run_id": "run_x", "records": records}


def hostile_file():
    doc = hostile_document()
    details = [{"satcat_id": r["satcat_id"], "operator_name": r["object_name"], "owner_org_names": [r["object_name"]],
                "gcat_updated_at": "2026-11-27T01:30:46"} for r in doc["records"]]
    table = list_download.build_table(doc, details, "27/11/2026, 20:38:08")
    spec = {"version": 1, "clauses": [{"field": "object_name", "op": "in", "value": HOSTILE}]}
    notes = list_download.notes(table, spec, len(doc["records"]), NOW)
    positions = list(range(len(doc["records"])))
    return b"".join(list_download.csv_chunks(table, positions, notes))


def spreadsheet_cells(body, delimiter):
    """Every cell a spreadsheet makes of the file when it separates on `delimiter` (Excel uses the comma, or the
    semicolon in locales whose decimal mark is a comma)."""
    text = body.decode("utf-8-sig")
    return [c for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter) for c in row]


@pytest.mark.parametrize("delimiter", [",", ";", "\t"])
def test_no_cell_can_run_as_a_formula(delimiter):
    """OWASP, CSV injection: no cell begins with = + - @, tab or carriage return, however the spreadsheet splits the
    file. Leading spaces are looked past as well. The only cells allowed to begin with - are numbers."""
    cells = spreadsheet_cells(hostile_file(), delimiter)
    assert len(cells) > 25
    for c in cells:
        stripped = c.lstrip(" ")
        if stripped.startswith(TRIGGERS) or c.startswith(TRIGGERS):
            assert float(c) < 0, f"a spreadsheet would run {c!r}"   # raises on anything but a number


def test_hostile_names_survive_as_text():
    body = hostile_file()
    _, header, rows = parse(body)
    assert len(rows) == len(HOSTILE)                                  # a line break in a name doesn't split its row
    for name, row in zip(HOSTILE, rows, strict=True):
        clean = name.replace("\t", " ").replace("\r", " ").replace("\n", " ")
        want = "'" + clean if clean.lstrip(" ").startswith(("=", "+", "-", "@")) else clean
        want = want.replace(";=", ";'=")                              # after a semicolon too (semicolon locales)
        assert row["object_name"] == want and row["operator_name"] == want
        assert float(row["bstar"]) == -0.5                            # a real negative number is left alone
    # pandas: the # in a name is not a comment, because text is quoted
    df = pd.read_csv(io.BytesIO(body), comment="#")
    assert len(df) == len(HOSTILE) and "SAT #1" in df["object_name"].tolist()


def test_a_hostile_filter_value_cannot_run_from_the_notes(client):
    value = "x,=HYPERLINK(\"http://evil.example\");+1,\"=2+2\"\r\n=3+3"
    spec = {"version": 1, "clauses": [{"field": "object_name", "op": "eq", "value": value}]}
    response = post(client, spec)
    assert response.status_code == 200
    for delimiter in (",", ";", "\t"):
        for c in spreadsheet_cells(response.data, delimiter):
            assert not c.lstrip(" ").startswith(TRIGGERS), f"a spreadsheet would run {c!r}"
    notes, header, rows = parse(response.data)                        # still one note per line, then the header
    assert rows == [] and header == list(list_download.COLUMNS)
    assert pd.read_csv(io.BytesIO(response.data), comment="#").empty


# ---- the response ---------------------------------------------------------------------------------------------------

def test_response_is_a_named_streamed_csv(client, callbacks):
    response = post(client, callbacks.spec_for({}))
    assert response.status_code == 200 and response.is_streamed
    assert response.mimetype == "text/csv" and response.mimetype_params.get("charset") == "utf-8"
    assert response.headers["Content-Disposition"] == 'attachment; filename="sattrack-objects-2026-11-29-1432utc.csv"'
    assert response.headers["Cache-Control"] == "no-store"
    assert "Content-Encoding" not in response.headers                 # the test client sends no Accept-Encoding


def test_gzip_when_the_browser_accepts_it(client, callbacks):
    spec = callbacks.spec_for({TYPES: EVERY_TYPE, STATUS: "All"})
    plain = post(client, spec)
    packed = post(client, spec, **{"Accept-Encoding": "gzip, deflate, br"})
    assert packed.headers["Content-Encoding"] == "gzip" and "Accept-Encoding" in packed.headers["Vary"]
    assert gzip.decompress(packed.data) == plain.data
    assert len(packed.data) < len(plain.data) / 3
    refused = post(client, spec, **{"Accept-Encoding": "gzip;q=0, identity"})
    assert "Content-Encoding" not in refused.headers and refused.data == plain.data


@pytest.mark.parametrize("form, status", [
    ({}, 400),
    ({"spec": ""}, 400),
    ({"spec": "not json"}, 400),
    ({"spec": "null"}, 400),
    ({"spec": json.dumps({"version": 1, "clauses": [{"field": "password", "op": "eq", "value": "x"}]})}, 400),
    ({"spec": json.dumps({"version": 2, "clauses": []})}, 400),
    ({"spec": "[" * 5000}, 400),
    ({"spec": "x" * 70_000}, 413),
], ids=["no spec", "empty", "not json", "null", "unknown field", "unknown version", "deep nesting", "too large"])
def test_a_request_that_is_not_a_filter_spec_is_refused(client, form, status):
    assert client.post(URL, data=form).status_code == status


def test_get_is_not_offered(client):
    assert client.get(URL).status_code == 405


# ---- the table built at start-up ------------------------------------------------------------------------------------

def test_without_object_detail_the_detail_columns_are_empty_and_the_notes_say_so():
    doc = hostile_document()
    table = list_download.build_table(doc, None, None)
    assert table["has_details"] is False
    spec = {"version": 1, "clauses": []}
    notes, header, rows = parse(b"".join(list_download.csv_chunks(
        table, list(range(len(doc["records"]))), list_download.notes(table, spec, len(doc["records"]), NOW))))
    assert header == list(list_download.COLUMNS)
    assert all(row[f] == "" for row in rows for f in list_download.DETAIL_FIELDS)
    assert any(n.startswith("Details: not available") for n in notes)
    assert any(n.startswith("Orbital elements as of: 2026-11-28 01:30:33 UTC") for n in notes)   # falls back


def test_start_up_built_one_row_per_object(app_module, objects):
    from app.core.state import get_app_data
    table = get_app_data()["data"]["download"]
    assert table["ids"].tolist() == sorted(int(i) for i in objects["satcat_id"])
    assert table["has_details"] is True
    assert len(table["blocks"]) == -(-len(objects) // list_download.BLOCK_ROWS)


@pytest.mark.parametrize("rows, picks", [
    (1, [[0], []]),
    (7, [[0, 6], [3], list(range(7))]),
    (10, [list(range(10)), [0, 4, 5, 9], [5, 6, 7, 8, 9], [4]]),
    (11, [list(range(11)), [10], [0, 5, 10], list(range(5, 11))]),
], ids=["one row", "a part block", "two full blocks", "a row over"])
def test_rows_come_back_whole_from_any_blocks(monkeypatch, rows, picks):
    """The rows are kept in compressed blocks; whichever rows a filter picks (whole blocks, parts of blocks, the short
    last block), the file holds exactly those rows, each complete, in order."""
    monkeypatch.setattr(list_download, "BLOCK_ROWS", 5)
    monkeypatch.setattr(list_download, "BUILD_ROWS", 10)
    doc = hostile_document()
    doc["records"] = [{**doc["records"][i % len(HOSTILE)], "satcat_id": i + 1} for i in range(rows)]
    table = list_download.build_table(doc, None, None)
    assert len(table["blocks"]) == -(-rows // 5)
    for pick in picks:
        _, _, got = parse(b"".join(list_download.csv_chunks(table, pick, ["note"])))
        assert [int(r["satcat_id"]) for r in got] == [i + 1 for i in pick]
        assert all(len(r) == len(list_download.COLUMNS) for r in got)


# ---- the List tab's export sheet (roadmap 2.4, D-105) ---------------------------------------------------------------
# The sheet posts the list's state (its search, column filters, shown columns, and "As filtered" or "Whole list") and
# the time the list placed its objects at. "As filtered" must hold exactly the list's rows; the list's rows come from
# the List tab's own callback (what the grid shows), the panel's selection from plain pandas.

PREVIEW = "/download/objects-preview"
ALL_TYPES = {TYPES: EVERY_TYPE, STATUS: "All"}


def list_rows(callbacks, values):
    status, out = callbacks.call("list-rows", TYPES, **{"sat-viz-tabs.active_tab": "tbl-viz", **values})
    assert status == 200
    return out["list-rows.data"], out["list-download-time.value"], out["list-download-spec.value"]


def post_list(client, spec_json, state, when, url=URL):
    return client.post(url, data={"spec": spec_json, "list": json.dumps(state), "position_time": when})


def test_as_filtered_with_every_field_holds_the_lists_rows(client, callbacks):
    rows, when, spec = list_rows(callbacks, ALL_TYPES)
    state = {"search": "", "filters": {"orbit": {"filterType": "anyOf", "values": ["GSO", "GEO"]}}, "columns": None,
             "rows": "filtered"}
    want = sorted(r["id"] for r in rows if r["orbit"] in ("GSO", "GEO"))
    assert 0 < len(want) < len(rows)
    response = post_list(client, spec, state, when)
    assert response.status_code == 200
    notes, header, got = parse(response.data)
    assert header == list(list_download.COLUMNS)
    assert [int(r["satcat_id"]) for r in got] == want                   # SATCAT order, the list's rows
    assert f"Rows: {len(want)} of" in "\n".join(notes)
    assert "  List tab: Orbit class is one of: GSO; GEO" in notes


def test_as_filtered_as_shown_holds_the_shown_columns_as_the_list_shows_them(client, callbacks, objects, details):
    rows, when, spec = list_rows(callbacks, ALL_TYPES)
    shown = ["name", "id", "type", "alt", "lat", "lon", "time", "launch", "shape", "cons"]
    state = {"search": "  DEB ", "filters": {}, "columns": shown, "rows": "filtered"}
    want = {r["id"]: r for r in rows if "deb" in r["name"].lower() or "deb" in str(r["id"])
            or "deb" in (r["owner"] or "").lower() or "deb" in (r["op"] or "").lower()
            or "deb" in (r["cons"] or "").lower()}
    assert want
    response = post_list(client, spec, state, when)
    assert response.status_code == 200
    notes, header, got = parse(response.data)
    assert header == ["object_name", "satcat_id", "object_type", "alt_km", "lat_deg", "lon_deg", "position_time_utc",
                      "launch_date", "flag_highly_elliptical", "satellite_constellation_name"]
    assert sorted(int(r["satcat_id"]) for r in got) == sorted(want) == [int(r["satcat_id"]) for r in got]
    by_id = objects.set_index("satcat_id")
    for row in got:
        i = int(row["satcat_id"])
        rec, shown_row = by_id.loc[i], want[i]
        assert row["object_name"] == rec["object_name"] and row["object_type"] == rec["object_type"]   # contract values
        assert int(row["alt_km"]) == shown_row["alt"]                   # as the list shows them, at its time
        assert float(row["lat_deg"]) == shown_row["lat"] and float(row["lon_deg"]) == shown_row["lon"]
        assert row["position_time_utc"] == when
        assert row["launch_date"] == (shown_row["launch"] or "")
        assert row["flag_highly_elliptical"] == str(int(rec["flag_highly_elliptical"]))
    text = "\n".join(notes)
    assert "List tab: Search (name, NORAD id, owner, operator or constellation) contains 'DEB'" in text   # note_line: " to '
    assert "alt_km, lat_deg, lon_deg: computed by SatTrack (SGP4" in text and "launch_date: the day of GCAT" in text
    assert "USSPACECOM via Space-Track.org" in text and list_download.CAUTION in text


def test_whole_list_is_the_panels_selection(client, callbacks, objects):
    _, when, spec = list_rows(callbacks, ALL_TYPES)
    state = {"search": "zzz-nothing", "filters": {"alt": {"filterType": "range", "from": 1, "to": 2}},
             "columns": ["name", "id", "alt"], "rows": "all"}              # the list's own filters don't apply
    want = expected_ids(objects, status="All", types=EVERY_TYPE)
    response = post_list(client, spec, state, when)
    notes, header, got = parse(response.data)
    assert [int(r["satcat_id"]) for r in got] == want                   # SGP4 or not: the panel's count (D-063)
    assert not any(n.strip().startswith("List tab:") for n in notes)
    every = post_list(client, spec, {**state, "columns": None}, when)
    assert every.data.split(b"\r\n")[-5:] == post(client, json.loads(spec)).data.split(b"\r\n")[-5:]


def test_the_preview_is_the_files_first_lines(client, callbacks):
    rows, when, spec = list_rows(callbacks, ALL_TYPES)
    state = {"search": "", "filters": {}, "columns": ["name", "id"], "rows": "filtered"}
    preview = post_list(client, spec, state, when, url=PREVIEW)
    assert preview.status_code == 200 and preview.mimetype == "application/json"
    assert preview.headers["Cache-Control"] == "no-store"
    doc = json.loads(preview.data)
    assert doc["rows"] == len(rows) and doc["columns"] == 2
    assert doc["file_name"] == "sattrack-objects-2026-11-29-1432utc.csv"
    whole = post_list(client, spec, state, when).data.decode("utf-8-sig").split("\r\n")
    assert doc["lines"] == whole[:len(doc["lines"])]
    assert doc["lines"][-4] == "object_name,satcat_id" and len(doc["lines"]) == whole.index("object_name,satcat_id") + 4


@pytest.mark.parametrize("field, value", [
    ("list", "not json"), ("list", json.dumps({"rows": "some"})), ("list", json.dumps({"columns": ["nope"]})),
    ("position_time", "yesterday"), ("position_time", "1900-01-01T00:00:00Z"), ("position_time", "x" * 41),
])
def test_a_bad_list_post_is_refused(client, callbacks, field, value):
    _, when, spec = list_rows(callbacks, {})
    data = {"spec": spec, "list": json.dumps({"rows": "filtered"}), "position_time": when, field: value}
    for url in (URL, PREVIEW):
        assert client.post(url, data=data).status_code == 400


def test_the_preview_refuses_get(client):
    assert client.get(PREVIEW).status_code == 405


def test_a_hostile_search_cannot_run_from_the_notes(client, callbacks):
    _, when, spec = list_rows(callbacks, {})
    state = {"search": "x,=HYPERLINK(1);+1\t@2", "filters": {"owner": {"filterType": "contains", "text": ";=3+3"}},
             "columns": None, "rows": "filtered"}
    response = post_list(client, spec, state, when)
    assert response.status_code == 200
    for delimiter in (",", ";", "\t"):
        for c in spreadsheet_cells(response.data, delimiter):
            assert not c.lstrip(" ").startswith(TRIGGERS), f"a spreadsheet would run {c!r}"
