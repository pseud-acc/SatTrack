"""What satellites do (D-144): /what-satellites-do, its six use pages, the front page's six links and the rules behind
them. Counts are taken from the sample file here with plain Python, never with the app's helpers. The sample has no space
station and no Landsat or Sentinel, so the rules for those are tested on stand-in objects, and the sample itself shows what
the site does when a use has nothing to show. What the page's script draws is in tests/e2e/test_satellite_uses.py."""
import gzip
import html
import json
import re

import pytest

from _support import APP_DATA_DIR

SYSTEMS = {"GPS", "Galileo", "GLONASS", "Beidou"}


def doc(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))["records"]


@pytest.fixture(scope="module")
def working():
    return [r for r in doc("objects") if r["object_type"] == "PAYLOAD" and r["operational_status"] == "Active"]


def text_of(client, path):
    r = client.get(path)
    return r.status_code, r.get_data(as_text=True)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def stand_in(ident, name, purposes, launched, orbit="LEO", **more):
    record = {"satcat_id": ident, "object_name": name, "object_type": "PAYLOAD", "operational_status": "Active", "mission_category_labels": purposes,
              "satellite_system_names": [], "satellite_constellation_name": None, "ownership_class_labels": ["Civil"], "orbit_class": orbit, "launch_year": int(launched[:4]),
              "epoch": "2026-12-29T00:00:00", "mean_motion": 15.5 if orbit == "LEO" else 1.0027, "eccentricity": 0.001, "inclination": 51.6, "ra_of_asc_node": 0.0,
              "arg_of_pericenter": 0.0, "mean_anomaly": 0.0, **more}
    return record, {"satcat_id": ident, "launch_datetime": launched, "mass_kg": more.get("mass_kg", 1500)}


STATIONS = [stand_in(25544, "ISS (ZARYA)", ["Human spaceflight"], "1998-11-20"), stand_in(48274, "CSS (TIANHE)", ["Human spaceflight"], "2021-04-29")]
LAND = [stand_in(1, "LANDSAT 8", ["Imaging"], "2013-02-11"), stand_in(2, "LANDSAT 9", ["Imaging"], "2021-09-27"), stand_in(3, "SENTINEL 2A", ["Imaging"], "2015-06-23"),
        stand_in(4, "SENTINEL-2C", ["Imaging"], "2024-09-05"), stand_in(5, "SENTINEL-6B", ["Earth observing science"], "2025-11-17")]


def built(pairs):
    from app.core import satellite_uses
    return satellite_uses.build([r for r, _ in pairs], [d for _, d in pairs])


def test_each_use_counts_the_working_satellites_of_its_purpose(app_module, working):
    from app.core.satellite_uses import uses
    d = uses()
    has = lambda *starts: sum(any(p.startswith(starts) for p in r["mission_category_labels"] or ()) for r in working)  # noqa: E731
    assert d["navigation"]["count"] == sum(bool(SYSTEMS & set(r["satellite_system_names"] or ())) for r in working) > 0
    assert d["weather"]["count"] == has("Meteorology") and d["calls"]["count"] == has("Communications")
    assert d["earth"]["count"] == has("Imaging", "Earth observing science") and d["science"]["count"] == has("Astronomy", "Scientific studies")


def test_the_words_and_the_globe_count_the_same_satellites(client):
    """The number in the words is the number of dots lit: both come from one rule."""
    from app.core.satellite_uses import FLAGS, uses
    from app.core.state import get_app_data
    v = get_app_data()["data"]["dataset_versions"]["home_globe"]
    r = client.get(f"/data/home_globe.json?v={v}", headers={"Accept-Encoding": "gzip"})
    columns = json.loads(gzip.decompress(r.data))["columns"]
    for key, flag in FLAGS.items():
        assert sum(columns[flag]) == uses()[key]["count"], key


def test_the_named_satellites_are_working_ones_chosen_by_rule(app_module, working):
    from app.core.satellite_uses import uses
    ids = {r["satcat_id"]: r for r in working}
    launched = {d["satcat_id"]: d["launch_datetime"] for d in doc("object_detail")}
    for key, use in uses().items():
        assert len(use["sats"]) <= 5 and len({s["id"] for s in use["sats"]}) == len(use["sats"])
        assert all(s["id"] in ids for s in use["sats"]), key
    newest = max((r for r in working if "GPS" in (r["satellite_system_names"] or ())), key=lambda r: (launched[r["satcat_id"]], r["satcat_id"]))
    assert next(s for s in uses()["navigation"]["sats"] if s["note"] == "The newest GPS")["id"] == newest["satcat_id"]


def test_the_newest_of_each_family_is_named_and_a_missing_family_is_left_out():
    d = built(LAND)
    assert [(s["name"], s["note"]) for s in d["earth"]["sats"]] == [("Landsat 9", "All the world’s land"), ("Sentinel-2C", "Crops and forests"),
                                                                     ("Sentinel-6B", "The height of the sea")]
    from app.core.satellite_uses import back
    assert "Landsat 8 and 9" in " ".join(back(d, "earth"))
    assert "Landsat 8 and 9" not in " ".join(back(built(LAND[1:]), "earth"))   # one alone takes twice as long


def test_the_stations_words_follow_which_are_up_there():
    from app.core import satellite_uses as u
    both, one = built(STATIONS), built(STATIONS[1:])
    assert [s["name"] for s in both["people"]["sats"]] == ["International Space Station", "Tiangong"]
    assert "Two stations take crews" in u.said(both, "people") and "November 2000" in u.said(both, "people")
    assert "Two stations" not in u.said(one, "people") and "International" not in u.said(one, "people") + " ".join(u.back(one, "people"))
    assert "about 16 times a day" in " ".join(u.back(both, "people"))   # 1440 minutes / the trip in its own orbit


@pytest.mark.parametrize("name, plain_name", [
    ("NAVSTAR 43 (USA 132)", "GPS, USA 132"), ("COSMOS 2620 (GLONASS)", "Cosmos 2620"), ("BEIDOU 3M27", "BeiDou 3M27"), ("SENTINEL-2C", "Sentinel-2C"),
    ("METEOSAT-9 (MSG-2)", "Meteosat-9"), ("GOES 19", "GOES 19"), ("STARLINK-40159", "Starlink-40159"), ("ONEWEB-1034", "OneWeb-1034")])
def test_catalogue_names_are_written_as_people_write_them(name, plain_name):
    from app.core.satellite_uses import plain_name as f
    assert f({"satcat_id": 1, "object_name": name}) == plain_name


def test_the_longitude_a_satellite_stays_over():
    """Worked by hand: at the J2000 epoch the Earth has turned 280.46 degrees, so an object at 280.46 sits over Greenwich."""
    from app.core.satellite_uses import over_longitude
    at = {"epoch": "2000-01-01T12:00:00", "ra_of_asc_node": 200.0, "arg_of_pericenter": 80.0}
    assert over_longitude({**at, "mean_anomaly": 0.46061837}) == pytest.approx(0, abs=1e-6)
    assert over_longitude({**at, "mean_anomaly": 285.46061837}) == pytest.approx(-75, abs=1e-6)


def test_the_pages_answer_with_their_own_words(client):
    from app.core.satellite_uses import PAGES, items, uses
    titles, descriptions = set(), set()
    for path in ["/what-satellites-do"] + [h for _, _, h in items()]:
        status, page = text_of(client, path)
        assert status == 200, path
        title = html.unescape(re.search(r"<title>(.*?)</title>", page)[1])
        about = html.unescape(re.search(r'<meta name="description" content="([^"]*)"', page)[1])
        assert 20 <= len(title) <= 72 and 60 <= len(about) <= 190, (path, len(title), len(about))
        titles.add(title), descriptions.add(about)
        assert f'<link rel="canonical" href="https://www.sattrackapp.com{path}"' in page
        assert len(re.findall(r"<h1", page)) == 1 and 'id="nav-why" aria-current=page' in page
        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", page) and "wikipedia" not in page.lower()
    assert len(titles) == len(descriptions) == len(items()) + 1 == 5   # the sample has four of the six
    status, page = text_of(client, "/what-satellites-do/navigation")
    assert f"Meet five of the {uses()['navigation']['count']}" in plain(page) and PAGES["navigation"][5] in plain(page)


def test_a_use_with_nothing_working_has_no_page_and_no_link(client):
    from app.core.satellite_uses import PAGES, uses
    assert not uses()["people"]["sats"] and not uses()["earth"]["sats"]   # the sample has no station and no Landsat or Sentinel
    for path in ("/what-satellites-do/people-in-space", "/what-satellites-do/watching-the-earth", "/what-satellites-do/nonsense", "/what-satellites-do/a/b"):
        status, page = text_of(client, path)
        assert status == 404 and 'content="noindex' in page and 'href="/what-satellites-do"' in page, path
    for path in ("/", "/what-satellites-do", "/fleets", "/sitemap.xml"):
        assert "people-in-space" not in text_of(client, path)[1], path
    assert PAGES["people"][0] == "people-in-space"


def test_without_data_the_section_steps_aside(client, monkeypatch):
    from app.core.state import get_app_data
    from app.layouts.layout_home import uses_nav
    monkeypatch.setitem(get_app_data()["data"], "uses", {})
    assert text_of(client, "/what-satellites-do")[0] == 404
    assert uses_nav("home-uses", "What are they all for?", "x") is None


def test_every_link_on_the_pages_opens(client):
    from app.core.satellite_uses import items
    for path in ["/what-satellites-do"] + [h for _, _, h in items()]:
        main = re.search(r"<main.*?</main>", text_of(client, path)[1], re.S)[0]
        for href in set(re.findall(r'href="(/[^"]*)"', main)):
            assert client.get(html.unescape(href).split("#")[0]).status_code == 200, (path, href)
        for src in re.findall(r'src="(/static/uses/[^"]*)"', main):
            assert client.get(src).status_code == 200, src


def test_an_every_time_figure_is_not_typed_in(client):
    """The delay table is the speed of light and each satellite's own average height."""
    from app.core.satellite_uses import uses
    page = plain(text_of(client, "/what-satellites-do/calls-and-internet")[1])
    for s in uses()["calls"]["sats"]:
        if s["note"] == "The newest Starlink":
            assert f"{s['name']} {s['height_km']:,} km {2 * s['height_km'] / 299792.458 * 1000:.0f} ms" in page


def test_the_front_page_offers_the_same_six_twice(client):
    """Beside the globe on a computer and in a row on a phone: one list, so they can't differ (assets hide one of them)."""
    from plotly.utils import PlotlyJSONEncoder
    from app.core.satellite_uses import items
    from app.layouts.layout_home import uses_nav
    for ident, short in (("home-uses", True), ("home-uses-row", None)):
        drawn = json.dumps(uses_nav(ident, "What are they all for?", "x", short), cls=PlotlyJSONEncoder)
        assert re.findall(r'"href": "(/what-satellites-do/[^"]+)"', drawn) == [h for _, _, h in items()]
        assert ('"href": "/what-satellites-do"' in drawn) == bool(short)


def test_search_and_the_sitemap_know_the_pages(client):
    from app.core.satellite_uses import items
    from app.layouts.layout_navbar import search_extras
    places = text_of(client, "/sitemap.xml")[1]
    for path in ["/what-satellites-do"] + [h for _, _, h in items()]:
        assert places.count(f"<loc>https://www.sattrackapp.com{path}</loc>") == 1, path
        assert f'"{path}"' in search_extras(), path
