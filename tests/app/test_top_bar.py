"""The minimalist top bar (D-121): its one definition, what its search finds besides satellites, the update time, the
footer's links, and that every address the old menus linked to still answers and is one click from a label or the
footer.

The old menus (look refresh, 12 Dec 2026, to 2.23.0) linked, on the sample data: Tracker; Fleets (each fleet's page,
Space stations, All fleets, All constellations, All satellite systems); Events (All events, Coming down soon,
Re-entered objects, Close passes, Upcoming launches, and Orbit changes behind its flag); Tools (Passes over me); Explore (the summary, six
views, Launches, Space junk, Re-entries in numbers); Data (Sources, Data definitions); Site info (About, FAQ, the
changelog, Report a problem). OLD_MENU is that list as it was, written out here rather than read from the app, so a
page dropped from the app fails here.
"""
import json
import re

import pytest
from plotly.utils import PlotlyJSONEncoder

DOCS = "https://pseud-acc.github.io/SatTrack/"
CHANGELOG = "https://github.com/pseud-acc/SatTrack/blob/main/CHANGELOG.md"
ISSUES = "https://github.com/pseud-acc/SatTrack/issues"
OLD_MENU = ["/sat_visualisation", "/fleets", "/explore/constellations", "/explore/systems", "/events",
            "/events/reentries/soon", "/events/reentries/history", "/events/close-passes", "/events/launches", "/passes",
            "/explore",
            "/explore/countries", "/explore/missions", "/explore/orbits", "/explore/launches", "/explore/junk",
            "/events/reentries", "/sources", "/about", "/faq", DOCS, CHANGELOG, ISSUES]
# the page each old Dash address shows (app/callbacks/callback_navbar.py page_for): never the home page
PAGE = {"/sat_visualisation": "tracker", "/passes": "passes", "/events": "events", "/events/launches": "events",
        "/sources": "sources",
        "/about": "about", "/faq": "faq"}


def hrefs_in(tree):
    return set(re.findall(r'"href": "([^"]+)"', json.dumps(tree, cls=PlotlyJSONEncoder)))


def hrefs_in_html(text):
    return set(re.findall(r'href="([^"]+)"', text))


# ---- the definition -----------------------------------------------------------------------------------------------------

def test_five_labels_in_the_owners_order():
    from app.layouts.layout_navbar import bar_model
    assert [(s["label"], s["href"]) for s in bar_model()] == [
        ("Tracker", "/sat_visualisation"), ("Fleets", "/fleets"), ("Events", "/events"), ("History", "/explore"),
        ("Data", "/sources")]


def test_each_labels_section_is_what_its_pages_light():
    from app.callbacks.callback_navbar import section_for
    from app.layouts.layout_navbar import bar_model
    for s in bar_model():
        if s["href"] != "/fleets":   # the Fleets pages are the server's, which mark the label themselves
            assert section_for(s["href"]) == s["section"], s


@pytest.mark.parametrize("value, full, short", [
    ("22/12/2026, 15:18:29", "Data updated 22 Dec 2026, 15:18 UTC", "Updated 22 Dec, 15:18 UTC"),
    ("05/01/2027, 03:04:05", "Data updated 5 Jan 2027, 03:04 UTC", "Updated 5 Jan, 03:04 UTC"),
    ("not a time", "Data updated not a time", "Updated not a time"),
])
def test_the_update_time_full_and_short(value, full, short):
    from app.layouts.layout_navbar import freshness_parts
    assert freshness_parts(value) == (full, short)


def test_both_bars_show_the_update_time_with_one_reading_for_screen_readers(client):
    from app.core.state import get_app_data
    from app.layouts.layout_navbar import create_navbar, freshness_parts
    full, short = freshness_parts(get_app_data()["data"]["tle_metadata"])
    text = client.get("/fleets").get_data(as_text=True)
    assert f'<span class="visually-hidden">{full}</span>' in text
    assert text.count(full) == 3   # title, the screen readers' text and the wide screens' text
    dash = json.dumps(create_navbar(), cls=PlotlyJSONEncoder)
    assert dash.count(full) == 3 and short.split(" ", 1)[1] in dash


def test_the_footer_has_the_site_links_on_every_kind_of_page(client):
    from app.layouts.layout_navbar import FOOTER_LINKS
    assert [label for _, label, _, _ in FOOTER_LINKS] == ["Sources", "FAQ", "About", "Data definitions", "Changelog",
                                                          "Report a problem"]
    layout = json.loads(client.get("/_dash-layout").data)
    for i, _, href, _ in FOOTER_LINKS:
        assert f'"id": "{i}"' in json.dumps(layout) and href in hrefs_in(layout)
    for path in ("/fleets", "/satellite/25544" if client.get("/satellite/25544").status_code == 200 else "/fleets/gps"):
        text = client.get(path).get_data(as_text=True)
        for i, _, href, new_tab in FOOTER_LINKS:
            assert re.search(rf'<a id="{i}" href="{re.escape(href)}"' + (' target="_blank"' if new_tab else ">"), text)


# ---- the search's fleets and pages --------------------------------------------------------------------------------------

def extras():
    from app.layouts.layout_navbar import search_extras
    return json.loads(search_extras())


def test_search_offers_every_fleet_and_operator_page(client):
    from app.core.state import get_app_data
    store = get_app_data()["data"]["fleet_pages"]
    fleets = extras()["fleets"]
    want = {f"/fleets/{f.slug}" for f in store.fleets + store.operators}
    assert want and {f["href"] for f in fleets if f["href"].startswith("/fleets/")} == want
    starlink = next(f for f in fleets if f["name"] == "Starlink")
    assert starlink["href"] == "/fleets/starlink" and starlink["meta"].startswith("Constellation · ")
    workings = [int(f["meta"].split("· ")[-1].split(" ")[0].replace(",", "")) for f in fleets
                if f["href"].startswith("/fleets/")]
    assert workings == sorted(workings, reverse=True)   # largest first
    for f in fleets[:5]:
        assert client.get(f["href"]).status_code == 200


def test_search_offers_space_stations_only_when_the_data_has_some(monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "fleet_stations", {"working": 0, "inactive": 0, "href": "/sat_visualisation?stations=1"})
    assert "Space stations" not in [f["name"] for f in extras()["fleets"]]
    monkeypatch.setitem(data, "fleet_stations", {"working": 2, "inactive": 1, "href": "/sat_visualisation?stations=1"})
    assert extras()["fleets"][-1] == {"name": "Space stations", "href": "/sat_visualisation?stations=1",
                                      "meta": "On the globe · 2 working"}


def test_search_falls_back_to_the_datas_fleets_without_the_store(monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "fleet_pages", None)
    names = {f["name"] for f in extras()["fleets"]}
    assert names >= {f["name"] for g in data["fleets"] for f in g["fleets"]}


def test_search_offers_every_page_and_each_answers(client):
    pages = extras()["pages"]
    hrefs = [p["href"] for p in pages]
    assert set(OLD_MENU) <= set(hrefs)   # every page the old menus had (the fleets are in "fleets")
    assert len(hrefs) == len(set(hrefs))
    passes = next(p for p in pages if p["href"] == "/passes")
    assert passes["name"] == "Passes over you" and "passes over me" in passes["words"]   # its old menu name finds it
    for href in hrefs:
        if href.startswith("/"):
            assert client.get(href).status_code == 200, href


def test_search_extras_never_break_the_bar(monkeypatch):
    import app.layouts.layout_navbar as nav

    def broken():
        raise RuntimeError("no data")
    monkeypatch.setattr(nav, "_fleet_entries", broken)
    assert json.loads(nav.search_extras()) == {"fleets": [], "pages": []}


def test_the_search_box_carries_its_extras_on_both_kinds_of_page(client):
    import html
    from app.layouts.layout_navbar import search_extras
    want = search_extras()
    text = client.get("/fleets").get_data(as_text=True)
    found = re.search(r'id="top-search"[^>]*data-extra="([^"]*)"', text)
    assert found and html.unescape(found.group(1)) == want
    layout = json.loads(client.get("/_dash-layout").data)
    assert want in json.dumps(layout, ensure_ascii=False) or json.dumps(want) in json.dumps(layout)


# ---- every old menu address still answers, one click from a label or the footer ------------------------------------------

@pytest.mark.parametrize("href", [h for h in OLD_MENU if h.startswith("/")])
def test_every_old_menu_address_answers(client, href):
    """Never a 404: each answers 200 (no page moved, so there is nothing to redirect) and shows its own page, not the
    home page the router falls back to."""
    from app.callbacks.callback_navbar import page_for
    response = client.get(href)
    assert response.status_code == 200, href
    if href != "/fleets":
        assert page_for(href) == PAGE.get(href, "explore"), href


def test_every_old_fleet_entry_answers(client):
    from app.core.state import get_app_data
    for g in get_app_data()["data"]["fleets"]:
        for f in g["fleets"]:
            assert client.get(f["href"]).status_code == 200, f


def test_every_old_menu_address_is_one_click_from_a_label_or_the_footer(client):
    """The feature map of the minimalist mocks (round 1, "where every feature goes"): what the menus held is on the page
    a label opens (Events: its cards and the Passes link; History: its page list; Fleets: its rows and links) or in the
    footer."""
    from app.core.state import get_app_data
    from app.layouts.layout_events import create_events_entry_layout
    from app.layouts.layout_navbar import FOOTER_LINKS, bar_model
    reach = {s["href"] for s in bar_model()} | {href for _, _, href, _ in FOOTER_LINKS}
    reach |= hrefs_in(create_events_entry_layout())                                       # Events
    reach |= hrefs_in_html(client.get("/explore/fragment/summary").get_data(as_text=True))  # History
    reach |= hrefs_in_html(client.get("/fleets").get_data(as_text=True))                  # Fleets
    missing = [h for h in OLD_MENU if h not in reach]
    assert missing == []
    fleets = {f["href"] for g in get_app_data()["data"]["fleets"] for f in g["fleets"]}
    assert fleets and fleets <= reach
