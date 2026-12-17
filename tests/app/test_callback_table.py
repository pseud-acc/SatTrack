"""Callback tests: the List tab (update_tbl in app/callbacks/callback_table.py, roadmap 2.4, D-105), through
/_dash-update-component, starting from the page's own sidebar values.

Scope: the grid's rows hold exactly the expected objects of every type the filters ask for (owner, 27 Nov 2026), from
the objects dataset, sorted by name, with the documented row fields (a Type, a Constellation and a Launch date
included) and positions in range; the export sheet gets the spec, the time the objects were placed at and the
panel's count; the credits line names the sources and the time; the rows are sent only while the tab is open, and
opening it again with unchanged filters sends nothing (D-052). Expected rows come from plain pandas over the
sample's datasets and the sgp4 library, never from the app's helpers.
"""
import gzip
import json

import pytest

from _support import APP_DATA_DIR, expected_object_ids, objects_sample

OUT = "satellite-list"
ROWS, SHOWN = "satellite-list.rowData", "list-shown-spec.data"
SPEC, TIME, WHOLE, FOOT = ("list-download-spec.value", "list-download-time.value", "list-whole.value",
                           "list-foot.children")
TAB = {"sat-viz-tabs.active_tab": "tbl-viz"}
TYPES, STATUS = "type-filter-checkbox.value", "status-filter-checkbox.value"
ROW_FIELDS = ["id", "name", "type", "status", "orbit", "alt", "owner", "cons", "launch", "lat", "lon", "shape"]
TYPE_NAMES = {"PAYLOAD": "Payload", "ROCKET BODY": "Rocket body", "DEBRIS": "Debris"}


@pytest.fixture(scope="module")
def objects():
    return objects_sample()


@pytest.fixture(scope="module")
def launches():
    """satcat_id -> GCAT's launch_datetime and its precision, read straight from the sample's object_detail."""
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))
    return {r["satcat_id"]: (r.get("launch_datetime"), r.get("launch_datetime_precision")) for r in doc["records"]}


def text(children):
    """The plain text of a Dash children value (strings and component dicts)."""
    if isinstance(children, str):
        return children
    if isinstance(children, list):
        return "".join(text(c) for c in children)
    if isinstance(children, dict):
        return text(children.get("props", {}).get("children", ""))
    return ""


def test_the_export_sheet_gets_the_spec_time_and_whole_count(callbacks, objects, t_ref):
    """D-105: the sheet's form carries the spec the rows were built for, the time they were placed at (the file
    places them at the same time) and the panel's count for "Whole list" (D-063: every type, any status, no SGP4)."""
    values = {TYPES: ["PAYLOAD", "ROCKET BODY", "DEBRIS"], STATUS: "All"}
    status, out = callbacks.call(OUT, TYPES, **{**TAB, **values})
    assert status == 200
    assert json.loads(out[SPEC]) == out[SHOWN]["spec"] == callbacks.spec_for(values)
    assert out[TIME] == t_ref.strftime("%Y-%m-%dT%H:%M:%SZ")
    want = int(objects["object_type"].isin(["PAYLOAD", "ROCKET BODY", "DEBRIS"]).sum())
    assert out[WHOLE] == str(want)


def test_the_credits_line_names_the_sources_and_the_time(callbacks, t_ref):
    status, out = callbacks.call(OUT, "orbit-filter-checkbox.value", **TAB)
    assert status == 200
    line = text(out[FOOT])
    assert "USSPACECOM via Space-Track.org" in line and "GCAT (J. McDowell, planet4589.org), CC-BY" in line
    assert "Constellation groups: CelesTrak (Dr T.S. Kelso)" in line      # the Constellation column's source
    assert f"Positions at {t_ref.strftime('%H:%M:%S')} UTC" in line and "Not for conjunction assessment" in line


def test_nothing_selected_sends_no_rows_and_no_spec(callbacks):
    """No type switched on: the spec is null, the list is empty and the sheet has nothing to export."""
    status, out = callbacks.call(OUT, TYPES, **{**TAB, TYPES: []})
    assert status == 200 and out[SHOWN] == {"spec": None}
    assert out[ROWS] == [] and out[SPEC] == "" and out[WHOLE] == "0"


@pytest.mark.parametrize("values, expect", [
    ({}, dict()),
    ({"orbit-filter-checkbox.value": ["GSO"]}, dict(orbit=["GSO"])),
    ({TYPES: ["PAYLOAD", "ROCKET BODY", "DEBRIS"], STATUS: "All"},
     dict(status="All", types=["PAYLOAD", "ROCKET BODY", "DEBRIS"])),
    ({TYPES: ["DEBRIS"], STATUS: "Inactive"}, dict(status="Inactive", types=["DEBRIS"])),
], ids=["start", "GSO", "every type", "debris only"])
def test_rows_and_fields(callbacks, objects, t_ref, values, expect):
    status, out = callbacks.call(OUT, next(iter(values), "orbit-filter-checkbox.value"), **{**TAB, **values})
    assert status == 200
    rows = out[ROWS]
    assert all(sorted(r) == sorted(ROW_FIELDS) for r in rows)
    expected = expected_object_ids(objects, t_ref, **expect)
    assert len(expected) > 0
    assert {r["id"] for r in rows} == expected and len(rows) == len(expected)
    by_id = objects.set_index("satcat_id")
    assert all(r["type"] == TYPE_NAMES[by_id.loc[r["id"], "object_type"]] for r in rows)
    assert all(r["orbit"] == by_id.loc[r["id"], "orbit_class"] for r in rows)
    # Shape only when it applies (D-067): eccentricity 0.50 or more, GCAT's MEO/HEO boundary
    assert all(r["shape"] == ("Highly elliptical" if by_id.loc[r["id"], "eccentricity"] >= 0.50 else None)
               for r in rows)
    names = [r["name"] for r in rows]
    assert names == sorted(names)


def test_every_type_lists_rocket_bodies_and_debris(callbacks, objects, t_ref):
    status, out = callbacks.call(OUT, TYPES, **{**TAB, TYPES: ["PAYLOAD", "ROCKET BODY", "DEBRIS"], STATUS: "All"})
    assert status == 200
    counts = {}
    for r in out[ROWS]:
        counts[r["type"]] = counts.get(r["type"], 0) + 1
    for kind, name in TYPE_NAMES.items():
        want = len(expected_object_ids(objects, t_ref, status="All", types=[kind]))
        assert want > 0 and counts.get(name, 0) == want, kind


def test_a_row_shows_the_objects_own_fields_and_a_position_in_range(callbacks, objects, launches):
    status, out = callbacks.call(OUT, TYPES, **{**TAB, TYPES: ["PAYLOAD", "ROCKET BODY", "DEBRIS"], STATUS: "All"})
    assert status == 200
    by_id = objects.set_index("satcat_id")
    with_cons = 0
    for r in out[ROWS]:
        rec = by_id.loc[r["id"]]
        name = rec["object_name"]
        assert r["name"] == name or (name == "TBA - TO BE ASSIGNED" and r["name"].startswith("Not yet named ("))
        assert r["status"] == rec["operational_status"] or (r["status"] is None and rec["operational_status"] is None)
        assert r["owner"] == rec["owner_country"] or (r["owner"] is None and rec["owner_country"] is None)
        cons = rec["satellite_constellation_name"]
        assert r["cons"] == (cons if isinstance(cons, str) else None)
        with_cons += r["cons"] is not None
        when, precision = launches.get(r["id"], (None, None))
        cut = {"year": 4, "month": 7}.get((precision or "").rstrip("?"), 10)
        assert r["launch"] == (when[:cut] if when else None)
        assert isinstance(r["alt"], int) and r["alt"] > 100
        assert -90 <= r["lat"] <= 90 and -180 <= r["lon"] <= 180            # #41: longitudes stay within ±180°
        assert round(r["lat"], 2) == r["lat"] and round(r["lon"], 2) == r["lon"]
    assert with_cons > 0   # the sample has constellation members, so the column is exercised


@pytest.mark.parametrize("tab", ["globe", "flat"])
def test_other_tabs_do_not_run_it(callbacks, tab):
    status, _ = callbacks.call(OUT, "orbit-filter-checkbox.value", **{"sat-viz-tabs.active_tab": tab})
    assert status == 204


def test_reopening_with_the_same_filters_sends_nothing(callbacks):
    """Owner, 27 Nov 2026: every tab switch rebuilt the list. The spec it was built for is kept; opening the tab again
    with that spec is a no-op, and a changed spec sends new rows (the grid keeps its own search and filters)."""
    status, out = callbacks.call(OUT, "sat-viz-tabs.active_tab", **TAB)
    assert status == 200 and out[SHOWN]["spec"]
    status, _ = callbacks.call(OUT, "sat-viz-tabs.active_tab",
                               **{**TAB, SHOWN: out[SHOWN], "filter-spec.data": out[SHOWN]["spec"]})
    assert status == 204
    status, again = callbacks.call(OUT, "orbit-filter-checkbox.value",
                                   **{**TAB, SHOWN: out[SHOWN], "orbit-filter-checkbox.value": ["GSO"]})
    assert status == 200 and again[SHOWN] != out[SHOWN] and len(again[ROWS]) < len(out[ROWS])
