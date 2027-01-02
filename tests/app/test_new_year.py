"""Every page with yearly figures, in the first days of a year (2 January 2027: "0 working satellites, −343 this year").

The yearly files' year ends stop at the year of the latest launch. Until a launch is listed, an object that comes down gives
the new year a row with no year end beside it, and a page that takes that year as its last reads every count as 0. The whole
site is loaded here from the sample twice, as published on 2 January: once with nothing yet in the new year, once with one
satellite come down. That one row must change nothing but its own fleet's figures, and no page may lose its counts."""
import datetime as dt
import gzip
import json
import re

import pytest

from _support import APP_DATA_DIR

FELL = (("constellation", "Starlink"), ("current_operator", "SpaceX"), ("launch_operator", "SpaceX"))


def january(came_down):
    """(the app's data as published on 2 January after the sample's last year, that last year)."""
    from app.core import state
    satcat, metadata, datasets = state.read_app_csvs_from_dir(str(APP_DATA_DIR))
    docs = {name: json.loads(gzip.decompress(datasets[name]["gzip"]["body"])) for name in ("history_yearly", "fleet_yearly", "fleet_daily")}
    last = max(r["year"] for r in docs["history_yearly"]["records"] if r["measure"] == "in_orbit_end_of_year")
    new = last + 1
    for doc in docs.values():
        doc["generated_at"] = f"{new}-01-02T03:27:57+00:00"
        doc["records"] = [r for r in doc["records"] if (r.get("year") or int(r["date"][:4])) <= last]
    latest = {}   # the sample's two fleet files are from different runs: the last year end is made the daily file's latest day
    for r in sorted(docs["fleet_daily"]["records"], key=lambda r: r["date"]):
        latest[(r["fleet_kind"], r["fleet_name"])] = r
    for r in docs["fleet_yearly"]["records"]:
        if r["year"] == last and (now := latest.get((r["fleet_kind"], r["fleet_name"]))):
            r.update(in_orbit_end_of_year=now["in_orbit"], working_end_of_year=now["working"])
    if came_down:
        docs["history_yearly"]["records"] += [
            {"measure": "came_down", "breakdown": b, "group_name": g, "object_kind": "payload", "year": new, "object_count": 1}
            for b, g in (("all", "all"), ("constellation", "Starlink"), ("operator_group", "SpaceX"))]
        for kind, name in FELL:
            docs["fleet_yearly"]["records"].append({"fleet_kind": kind, "fleet_name": name, "year": new, "entered_orbit": 0, "came_down": 1,
                                                    "in_orbit_end_of_year": 0, "working_end_of_year": 0})
            was = latest[(kind, name)]
            docs["fleet_daily"]["records"].append({**was, "date": f"{new}-01-01", "came_down_total": was["came_down_total"] + 1,
                                                   "in_orbit": was["in_orbit"] - 1, "working": was["working"] - 1})
    for name, doc in docs.items():
        datasets[name] = state._dataset_entry(name, {"gzip": gzip.compress(json.dumps(doc).encode("utf-8"), 1)})
    return state.initialise_app_data((satcat, metadata, datasets)), last


@pytest.fixture(scope="module")
def both(app_module):
    (calm, last), (fell, _) = january(False), january(True)
    return calm, fell, last


def test_the_in_orbit_pages_keep_their_counts(both):
    """Countries, Operators and missions, Orbits, Junk, Constellations, Systems and the way in."""
    calm, fell, last = both
    pages = {name: page for name, page in calm["data"]["explore_html"].items() if page and not name.startswith("reentries")}
    assert {"summary", "countries", "missions", "orbits", "junk", "constellations", "systems"} <= set(pages)
    for name, page in pages.items():
        assert fell["data"]["explore_html"][name] == page, name
        words = re.sub(r"<[^>]+>", " ", page)
        assert not re.search(r"\bgained -|grew to 0 |, to 0\b", words), name
    for name in ("countries", "missions", "orbits", "junk", "constellations", "systems"):   # each still has its charts by year
        assert str(last) in pages[name] and "-ot" in pages[name], name


def test_every_fleet_keeps_its_count(both):
    calm, fell, last = (x["data"]["fleet_pages"] if isinstance(x, dict) else x for x in both)
    moved = {("constellation", "Starlink"), ("operator", "SpaceX")}
    checked = 0
    for f in [*calm.fleets, *calm.operators]:
        g = fell.get(f.slug)
        if not f.has_history or not f.daily or f.change is None:   # None: the sample's yearly file is older than its first launch
            continue
        assert f.years[-1] == g.years[-1] == last + 1 and f.working == f.daily["w"][-1] and f.change == 0, f.slug
        less = int((f.kind, f.name) in moved)
        assert (g.working, g.change) == (f.working - less, -less), f.slug
        checked += f.working > 0
    assert checked > 10
    ranked = lambda store: [f.name for f in store.index_operators()]
    assert ranked(calm) == ranked(fell)
    found = lambda store: re.search(r"([\d,]+) of them have at least one working", re.sub(r"<[^>]+>", "", store.render_operator_list())).group(1)
    assert found(calm) == found(fell) != "0"


def test_the_front_pages_are_the_same(both, client, monkeypatch):
    from app.core import state
    seen = []
    for data in both[:2]:
        monkeypatch.setattr(state, "_app_data_cache", data)
        pages = [client.get(path).get_data(as_text=True) for path in ("/", "/in-orbit", "/launches")]
        seen.append([re.sub(r"(?s)<(script|style)\b.*?</\1>|<[^>]+>", " ", page) for page in pages])   # what is read, not each copy's file addresses
    assert seen[0] == seen[1]


def test_launches_says_which_year_its_count_is_for(both):
    from app.layouts import layout_launches
    rec = both[0]["data"]["launch_records"]
    why = lambda at: layout_launches._tabs(rec, [], [], at)[0][2][0]
    year = rec.newest.year
    assert "so far this year" in why(dt.datetime(year, 12, 30))
    assert f"** in {year}." in why(dt.datetime(year + 1, 1, 2)) and "this year" not in why(dt.datetime(year + 1, 1, 2))
