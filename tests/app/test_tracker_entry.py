"""/tracker, the Tracker's own page, and its two-step list in the bar (D-154): every count against plain pandas through the
query the tracker itself reads, nothing empty, one list on both kinds of page, and a page that reads without its script."""
import gzip
import json
import re
from html import unescape
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest
from plotly.utils import PlotlyJSONEncoder

from _support import APP_DATA_DIR

FIELD = {"constellation": "satellite_constellation_name", "system": "satellite_system_names", "operator": "current_operator_group_name",
         "orbit": "orbit_class", "purpose": "mission_category_labels", "stations": "flag_space_station"}


@pytest.fixture(scope="module")
def objects():
    return pd.DataFrame(json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))["records"])


@pytest.fixture(scope="module")
def steps(app_module):
    from app.layouts.layout_navbar import bar_model
    return bar_model()[0]["steps"]


@pytest.fixture(scope="module")
def page(client):
    return client.get("/tracker").get_data(as_text=True)


def tracker_shows(objects, href):
    """The satellites the tracker shows for an address: payloads that work, unless the address says otherwise."""
    query = parse_qs(urlsplit(href).query)
    found = objects if query.get("types") == ["all"] else objects[objects["object_type"] == "PAYLOAD"]
    status = query.get("status", ["Active"])[0]
    found = found if status == "All" else found[found["operational_status"] == status]
    for key, wanted in query.items():
        if key in FIELD:
            want = {1} if key == "stations" else set(wanted)
            found = found[found[FIELD[key]].map(lambda v: bool(want & (set(v) if isinstance(v, list) else {v})))]
    return found


def entries(steps):
    return [x for _, _, found in steps["groups"] for x in found]


def test_every_count_is_what_the_tracker_shows(objects, steps):
    counted = [x for x in entries(steps) + [steps["first"]] if x["count"]]
    assert len(counted) >= 5
    for x in counted:
        assert x["count"] == len(tracker_shows(objects, x["href"])), x


def test_nothing_in_the_list_is_empty_and_each_satellite_is_in_the_data(objects, steps):
    for key, name, found in steps["groups"]:
        assert found, name
        assert len({x["id"] for x in found}) == len(found)
    for x in entries(steps):
        one = re.search(r"#v=1&sat=(\d+)$", x["href"])
        assert int(one[1]) in set(objects["satcat_id"]) if one else len(tracker_shows(objects, x["href"])), x


def test_space_stations_has_no_count_to_be_read_as_the_number_of_stations(steps):
    """Owner, 2 Jan 2027: a count beside Space stations misleads, because the filter shows the visiting craft too."""
    stations = [x for x in entries(steps) if "stations=1" in x["href"]]
    assert [x["label"] for x in stations] in ([], ["Space stations"]) and not any(x["count"] for x in stations)


def _sat(i, purpose, **more):
    return {"satcat_id": i, "name": f"S{i}", "object_type": "PAYLOAD", "operational_status": "Active", "orbit_class": "LEO", "mission_category_labels": [purpose],
            "satellite_constellation_name": None, "satellite_system_names": [], "current_operator_group_name": None, **more}


def test_the_fleets_follow_the_data_and_a_rule():
    from app.core.tracker_entry import build
    services = {("constellation", "Kuiper"): "internet", ("constellation", "Gone"): "internet", ("constellation", "Inner"): "earth", ("system", "Outer"): "earth",
                ("operator", "Camera Co"): "earth", ("operator", "Radio Co"): "earth", ("constellation", "Odd"): "other"}
    rows = ([_sat(i, "Communications", satellite_constellation_name="Kuiper") for i in range(1, 4)]
            + [_sat(10, "Communications", satellite_constellation_name="Gone", operational_status="Inactive")]
            + [_sat(i, "Imaging (optical)", satellite_constellation_name="Inner", satellite_system_names=["Outer"], primary_satellite_system_name="Outer", current_operator_group_name="Camera Co") for i in range(20, 23)]
            + [_sat(i, "Imaging (optical)", current_operator_group_name="Camera Two") for i in range(30, 32)]
            + [_sat(i, "Meteorology (radio occultation)", current_operator_group_name="Radio Co") for i in range(40, 43)]
            + [_sat(i, "Communications", satellite_constellation_name="Odd") for i in range(50, 53)])
    menu = {key: [(x["label"], x["count"]) for x in found] for key, _, found in build(rows, [], {}, services, lambda name: {"Kuiper": "Amazon Leo"}.get(name, name))["menu"]}
    assert menu["internet"] == [("Amazon Leo", 3)]                    # its everyday name; the one with nothing working is out
    assert menu["land"] == [("Outer", 3), ("All that take pictures", 5)]   # once, as the system; an operator whose satellites do something else is out
    assert menu["messages"] == [("All communications", 6)] and "space" not in menu and "people" not in menu


def test_the_page_says_it_all_without_its_script(page, objects):
    main = page.split("<main ", 1)[1].split("</main>")[0]
    assert re.findall(r"<h1>([^<]+)</h1>", page) == ["Follow a satellite, live"]
    assert '<link rel="canonical" href="https://www.sattrackapp.com/tracker">' in page and "aria-current=page" in page
    assert re.search(r'<a class="wd-go te-go" id="te-open" href="/sat_visualisation">Open the full tracker</a>', main)
    for i in re.findall(r'href="/sat_visualisation#v=1&amp;sat=(\d+)" data-craft="\1"', main):
        assert int(i) in set(objects["satcat_id"])
    groups = re.findall(r'href="(/sat_visualisation\?[^"]+)" data-group="(\w+)"[^>]*><span>[^<]+</span>(?:<span class="te-n">([\d,]+)</span>)?', main)
    assert groups and not dict((k, c) for _, k, c in groups).get("stations")
    for href, key, count in groups:
        if count and key != "everything":   # the tracker also holds objects nobody has identified, which the words don't name
            assert int(count.replace(",", "")) == len(tracker_shows(objects, unescape(href))), key
    for word in ("docked", "d-154", "owner", "dead", "defunct", "right now"):   # the last three: words the owner ruled out (D-059)
        assert not re.search(rf"\b{word}\b", re.sub(r"<[^>]+>", " ", "<main " + main).lower()), word


def test_the_words_for_the_country_below_agree_with_the_servers(client):
    """The browser decides what a spacecraft is over from these outlines; the server's rule is the reference."""
    from app.core.place_words import FULL, _countries
    rows = client.get("/tracker/lands.json").get_json()
    assert [name for name, _ in rows] == [FULL.get(name, name) for name, _, _ in _countries()]
    assert all(len(ring) % 2 == 0 and len(ring) >= 6 for _, ring in rows)


def test_one_list_on_both_kinds_of_page(client, steps):
    from app.layouts.layout_navbar import create_navbar
    text, dash = client.get("/fleets").get_data(as_text=True), json.dumps(create_navbar(), cls=PlotlyJSONEncoder)
    menu = text[text.index('id="nav-viz-menu"'):text.index('id="nav-passes"')]
    want = [steps["first"]] + entries(steps) + steps["last"]
    assert [(unescape(h), i) for h, i in re.findall(r'<a href="([^"]+)" class="st-nav-pop-item[^"]*" id="([^"]+)"', menu)] == [(x["href"], x["id"]) for x in want]
    for x in want:
        assert f'"id": "{x["id"]}"' in dash, x
    for key, name, _ in steps["groups"]:
        assert f'id="nav-viz-step-{key}" aria-expanded="false" aria-controls="nav-viz-sub-{key}"' in menu and f'"aria-controls": "nav-viz-sub-{key}"' in dash


def test_the_tracker_keeps_its_address_and_both_are_in_the_sitemap(client):
    assert client.get("/sat_visualisation").status_code == 200
    listed = client.get("/sitemap.xml").get_data(as_text=True)
    for path in ("/tracker", "/sat_visualisation"):
        assert listed.count(f"<loc>https://www.sattrackapp.com{path}</loc>") == 1, path


def test_the_page_opens_on_data_with_none_of_it():
    """A day's data without any of the six, or without fleet_profiles, leaves parts out and never fails."""
    from app.core.tracker_entry import build, render
    d = build([_sat(1, "Communications")], [], None, {})
    assert d["craft"] == [] and [g["key"] for g in d["groups"]] == ["everything"]
    text = render(d, None)
    assert "Open the full tracker" in text and re.search(r'id="te-follow" href="/sat_visualisation\?status=All&amp;types=all">Open these in the tracker<', text)
    assert "Open the full tracker" in render({"menu": [], "craft": [], "groups": [], "working": 0}, None)
