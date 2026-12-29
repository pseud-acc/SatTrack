"""Unit tests: the List tab's own rules (app/core/list_view.py, roadmap 2.4, D-105), called directly.

The browser (assets/14_list.js) applies the same rules to the grid; tests/e2e/test_list_grid.py checks that a file
downloaded "As filtered" holds exactly the rows the grid shows. Here: the search, the three column filters, the
list state's validation, the filters in words, and the launch day from GCAT's launch_datetime. Expected rows are
written out by hand.
"""
import math

import pandas as pd
import pytest

from app.core import list_view

ROWS = [
    # id, name, type, status, orbit, alt, owner, cons, op, launch, lat, lon, shape
    (25544, "ISS (ZARYA)", "Payload", "Active", "LEO", 418, "Multinational (ISS partners)", None, "NASA/Roscosmos", "1998-11-20", 51.32, -12.41, None),
    (59102, "STARLINK-31094", "Payload", "Active", "LEO", 478, "United States", "Starlink", "SpaceX", "2024-03-10", -33.87, 151.21, None),
    (56208, "ONEWEB-0612", "Payload", "Active", "LEO", 1198, "United Kingdom", "OneWeb", "OneWeb Ltd", "2023-03-09", 72.05, -179.62, None),
    (28163, "MOLNIYA 1-93", "Payload", "Inactive", "MEO", 20480, "Russia", None, None, "2004", 63.1, 61.7, "Highly elliptical"),
    (31141, "FENGYUN 1C DEB", "Debris", None, "LEO", 846, "China", None, None, None, -5.9, 179.88, None),
    (61720, "INTELSAT 33E DEB", "Debris", None, "GEO", None, "United States", None, "Intelsat SA", "2016-08", math.nan, math.nan, None),
]
COLS = ["id", "name", "type", "status", "orbit", "alt", "owner", "cons", "op", "launch", "lat", "lon", "shape"]


@pytest.fixture
def frame():
    f = pd.DataFrame(ROWS, columns=COLS)
    f["alt"] = f["alt"].astype(object).where(f["alt"].notna(), None)
    for c in ("status", "cons", "op", "launch", "shape"):
        f[c] = f[c].astype(object).where(f[c].notna(), None)
    return f


def ids(frame, **state):
    return list(list_view.apply_state(frame, {"search": "", "filters": {}, **state})["id"])


@pytest.mark.parametrize("q, want", [
    ("", [25544, 59102, 56208, 28163, 31141, 61720]),
    ("  starlink ", [59102]),            # trimmed, any case: the name and the constellation
    ("2554", [25544]),                   # part of the NORAD id
    ("united", [59102, 56208, 61720]),   # the owner
    ("oneweb", [56208]),
    ("spacex", [59102]),                 # the operator (owner, 18 Dec 2026)
    ("intelsat sa", [61720]),            # the operator only: not in the name ("INTELSAT 33E DEB" has no " sa")
    ("zzz", []),
])
def test_search(frame, q, want):
    assert ids(frame, search=q) == want


def test_contains_is_case_free_and_a_gap_never_matches(frame):
    assert ids(frame, filters={"owner": {"filterType": "contains", "text": "UNITED "}}) == [59102, 56208, 61720]
    assert ids(frame, filters={"cons": {"filterType": "contains", "text": "link"}}) == [59102]
    assert ids(frame, filters={"cons": {"filterType": "contains", "text": "   "}}) == [r[0] for r in ROWS]   # blank: off


def test_any_of_picks_values_and_null_is_a_value(frame):
    assert ids(frame, filters={"orbit": {"filterType": "anyOf", "values": ["MEO", "GEO"]}}) == [28163, 61720]
    assert ids(frame, filters={"status": {"filterType": "anyOf", "values": [None]}}) == [31141, 61720]
    assert ids(frame, filters={"shape": {"filterType": "anyOf", "values": []}}) == [r[0] for r in ROWS]   # none: off


def test_ranges_include_both_ends_and_skip_gaps(frame):
    assert ids(frame, filters={"alt": {"filterType": "range", "from": 478, "to": 1198}}) == [59102, 56208, 31141]
    assert ids(frame, filters={"alt": {"filterType": "range", "from": 20000, "to": None}}) == [28163]   # the GEO gap fails
    assert ids(frame, filters={"lon": {"filterType": "range", "from": None, "to": -12.41}}) == [25544, 56208]
    # Launch date filters on the year, whatever the precision
    assert ids(frame, filters={"launch": {"filterType": "range", "from": 2004, "to": 2016}}) == [28163, 61720]


def test_search_and_filters_combine(frame):
    state = {"search": "deb", "filters": {"orbit": {"filterType": "anyOf", "values": ["LEO"]}}}
    assert ids(frame, **state) == [31141]


@pytest.mark.parametrize("bad", [
    None, [], {"other": 1}, {"search": 5}, {"search": "x" * 101},
    {"filters": {"nope": {"filterType": "contains", "text": "a"}}},
    {"filters": {"owner": {"filterType": "anyOf", "values": ["a"]}}},            # the wrong kind for the column
    {"filters": {"time": {"filterType": "contains", "text": "a"}}},             # not filterable
    {"filters": {"orbit": {"filterType": "anyOf", "values": [1]}}},
    {"filters": {"orbit": {"filterType": "anyOf", "values": ["LEO"] * 51}}},
    {"filters": {"alt": {"filterType": "range", "from": "1"}}},
    {"filters": {"alt": {"filterType": "range", "from": float("inf")}}},
    {"filters": {"alt": {"filterType": "range", "from": True}}},
    {"filters": {"alt": {"filterType": "range", "from": 1, "extra": 2}}},
    {"columns": []}, {"columns": ["name", "name"]}, {"columns": ["nope"]}, {"rows": "some"},
])
def test_invalid_list_states_are_refused(bad):
    with pytest.raises(ValueError):
        list_view.validate_state(bad)


def test_a_valid_state_comes_back_with_its_defaults():
    got = list_view.validate_state({"filters": {"alt": {"filterType": "range", "from": 400, "to": None}}})
    assert got == {"search": "", "filters": {"alt": {"filterType": "range", "from": 400, "to": None}},
                   "columns": None, "rows": "filtered"}


def test_the_filters_in_words():
    state = {"search": " iss ", "filters": {
        "orbit": {"filterType": "anyOf", "values": ["LEO", None]},
        "owner": {"filterType": "contains", "text": "France"},
        "alt": {"filterType": "range", "from": 400, "to": None},
        "launch": {"filterType": "range", "from": 1998, "to": 2020},
        "cons": {"filterType": "contains", "text": " "},                 # blank: not described
    }}
    assert list_view.describe_state(state) == [
        'Search (name, NORAD id, owner, operator or constellation) contains "iss"',
        "Orbit class is one of: LEO; – (none)",
        "Height (km) from 400",
        'Owner contains "France"',
        "Launch date (launch year) from 1998 to 2020",
    ]
    assert list_view.describe_state({"search": "", "filters": {}}) == []


def test_launch_day_follows_gcats_precision():
    details = [{"satcat_id": 1, "launch_datetime": "1998-11-20T06:40:00", "launch_datetime_precision": "second"},
               {"satcat_id": 2, "launch_datetime": "1957-10-04T19:28:34", "launch_datetime_precision": "minute?"},
               {"satcat_id": 3, "launch_datetime": "1961-05-01T00:00:00", "launch_datetime_precision": "month"},
               {"satcat_id": 4, "launch_datetime": "1962-01-01T00:00:00", "launch_datetime_precision": "year?"},
               {"satcat_id": 5, "launch_datetime": None, "launch_datetime_precision": None}]
    got = list(list_view.launch_dates([1, 2, 3, 4, 5, 6], details))
    assert [None if isinstance(v, float) else v for v in got] == [
        "1998-11-20", "1957-10-04", "1961-05", "1962", None, None]
    assert all(isinstance(v, float) and math.isnan(v) for v in list(list_view.launch_dates([1], None)))


def test_operator_names_come_from_object_detail():
    details = [{"satcat_id": 1, "operator_name": "SpaceX"}, {"satcat_id": 2, "operator_name": ""},
               {"satcat_id": 3}]
    got = list(list_view.operator_names([3, 1, 2, 4], details))
    assert [None if isinstance(v, float) else v for v in got] == [None, "SpaceX", None, None]


def test_the_columns_match_the_owners_default_list():
    """Owner, 13 Dec 2026: Name, NORAD id, Type, Status, Orbit class, Height, Owner, Constellation, Launch date shown;
    latitude and longitude offered but hidden; Shape and the position time hidden."""
    assert [list_view.LABELS[k] for k in list_view.DEFAULT_SHOWN] == [
        "Name", "NORAD id", "Type", "Status", "Orbit class", "Height (km)", "Owner", "Constellation", "Launch date"]
    hidden = [k for k in list_view.KEYS if k not in list_view.DEFAULT_SHOWN]
    assert hidden == ["op", "lat", "lon", "shape", "time"]   # Operator: offered and searched, hidden at first
