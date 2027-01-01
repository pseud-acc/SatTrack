"""The top bar (D-121; by topic since D-147): what its search finds besides satellites, the update time, the footer's
links, the labels' lists on both kinds of page, and that every address the menus of 2.54 linked to (at its new address)
still answers and is at most two presses from the bar. The labels, their order and their lists:
tests/app/test_menu_by_topic.py. The old addresses' redirects: tests/app/test_addresses.py.

The menus of 2.54 linked, on the sample data: Tracker; What satellites do; Fleets (Space stations, the largest fleets, All
fleets); Events (Upcoming launches, Coming down soon, Re-entered objects, Close passes, All events, and Orbit changes
behind its flag); History (the summary, its views, Launches, Space junk, Re-entries in numbers); Tools (Passes over me,
Radio satellites); Data (Datasets, Data dictionary, Sources); and the footer's site info. MENU is that list at today's
addresses, written out here rather than read from the app, so a page dropped from the app fails here. The Events page
is the one page retired (D-147).
"""
import json
import re

import pytest
from plotly.utils import PlotlyJSONEncoder

DOCS = "https://pseud-acc.github.io/SatTrack/"
CHANGELOG = "https://github.com/pseud-acc/SatTrack/blob/main/CHANGELOG.md"
ISSUES = "https://github.com/pseud-acc/SatTrack/issues"
MENU = ["/sat_visualisation", "/what-satellites-do", "/fleets", "/in-orbit/constellations", "/in-orbit/systems",
        "/re-entries", "/re-entries/soon", "/re-entries/past", "/in-orbit/close-passes", "/launches", "/launches/upcoming", "/passes", "/radio", "/alerts",
        "/in-orbit",
        "/in-orbit/countries", "/in-orbit/missions", "/in-orbit/orbits", "/launches/left-in-orbit", "/in-orbit/junk",
        "/re-entries/numbers", "/data", "/sources", "/about", "/faq", "/privacy", DOCS, CHANGELOG, ISSUES]
# the page each Dash address shows (app/callbacks/callback_navbar.py page_for): never the home page
PAGE = {"/sat_visualisation": "tracker", "/passes": "passes", "/launches/upcoming": "events",
        "/sources": "sources",
        "/about": "about", "/faq": "faq", "/privacy": "privacy"}
SERVER = ("/fleets", "/what-satellites-do", "/radio", "/alerts", "/data", "/launches", "/re-entries")   # written by the server, not the router


def hrefs_in(tree):
    return set(re.findall(r'"href": "([^"]+)"', json.dumps(tree, cls=PlotlyJSONEncoder)))


def hrefs_in_html(text):
    return set(re.findall(r'href="([^"]+)"', text))


# ---- the labels' lists on both kinds of page ---------------------------------------------------------------------------

LISTED = ("nav-passes", "nav-launches", "nav-orbit", "nav-reentries", "nav-why", "nav-data")


def test_more_is_a_button_and_a_list_on_both_kinds_of_page(client):
    from app.layouts.layout_navbar import create_navbar
    text = client.get("/fleets").get_data(as_text=True)
    assert re.search(r'<button type="button" class="nav-link st-nav-etc" id="nav-etc" aria-expanded="false" '
                     r'aria-controls="nav-etc-menu" data-st-menu="nav-etc-menu">', text)
    assert re.search(r'<div class="st-nav-pop" id="nav-etc-menu" hidden><a href="/what-satellites-do" class="st-nav-pop-item" '
                     r'id="nav-etc-why">What satellites do</a><a href="/radio" class="st-nav-pop-item" id="nav-etc-radio">Radio satellites</a>'
                     r'<a href="/alerts" class="st-nav-pop-item" id="nav-etc-alerts">Alerts</a>'
                     r'<a href="/data" class="st-nav-pop-item st-nav-pop-phone" id="nav-etc-data">Data</a></div>', text)
    dash = json.dumps(create_navbar(), cls=PlotlyJSONEncoder)
    assert '"aria-controls": "nav-etc-menu"' in dash and '"id": "nav-etc-why"' in dash and '"id": "nav-etc-data"' in dash


def test_each_list_is_a_link_a_chevron_and_a_list_on_both_kinds_of_page(client):
    from app.layouts.layout_navbar import bar_model, create_navbar
    text = client.get("/fleets").get_data(as_text=True)
    dash = json.dumps(create_navbar(), cls=PlotlyJSONEncoder)
    model = {s["id"]: s for s in bar_model()}
    assert "preview" not in model["nav-viz"]   # Tracker is a link alone
    for i in LISTED:
        assert re.search(rf'<button type="button" class="st-nav-more" id="{i}-more" aria-expanded="false" '
                         rf'aria-controls="{i}-menu" data-st-menu="{i}-menu" aria-label="More in [\w -]+">', text), i
        assert f'<div class="st-nav-pop st-nav-pop-pv" id="{i}-menu" hidden>' in text
        for item in model[i]["items"]:
            assert f'id="{item["id"]}"' in text and f'"id": "{item["id"]}"' in dash, item
        assert f'"data-st-menu": "{i}-menu"' in dash, i
    # Launches, In orbit and Re-entries end with an "All ..." entry, set apart, that opens the label's own page: the other lists are the whole of their label
    assert re.findall(r'class="st-nav-pop-item st-nav-pop-all" id="([a-z-]+)"', text) == ["nav-launches-pv-all", "nav-orbit-pv-all", "nav-reentries-pv-all", "nav-data-pv-sources"]


def test_every_entry_of_every_list_answers(client):
    from app.layouts.layout_navbar import bar_model
    for s in bar_model():
        for x in s.get("items", []):
            assert client.get(x["href"]).status_code in (200, 302), x   # /data/dictionary opens its first dataset
            assert len(x["label"]) <= 28, x


def test_a_broken_list_still_leaves_its_all_entry_or_nothing(monkeypatch):
    import app.layouts.layout_navbar as nav

    def broken():
        raise RuntimeError("no data")
    monkeypatch.setitem(nav.PREVIEWS, "nav-orbit", (broken, "All in orbit"))
    monkeypatch.setitem(nav.PREVIEWS, "nav-launches", (broken, None))
    assert nav.preview_items("nav-orbit", "/in-orbit") == [{"id": "nav-orbit-pv-all", "label": "All in orbit", "href": "/in-orbit"}]
    assert nav.preview_items("nav-launches", "/launches") == []   # the label alone: still a link to its page
    assert "preview" not in next(s for s in nav.bar_model() if s["id"] == "nav-launches")


def test_each_labels_section_is_what_its_pages_light():
    from app.callbacks.callback_navbar import section_for
    from app.layouts.layout_navbar import bar_model
    for s in bar_model():
        if s.get("href") and s["href"] not in SERVER:   # server-written pages mark the label themselves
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
    day, clock = short.split(" ", 1)[1].split(", ")
    assert dash.count(full) == 3 and f'"{day}"' in dash and f'", {clock}"' in dash   # a tablet shows the day alone (04_shell.css)
    assert f'{day}<span class="st-fresh-clock">, {clock}</span>' in text


def test_the_footer_has_the_site_links_on_every_kind_of_page(client):
    from app.layouts.layout_navbar import FOOTER_LINKS
    assert [label for _, label, _, _ in FOOTER_LINKS] == ["Sources", "FAQ", "Who it’s for", "Alerts", "About", "Privacy", "Data definitions", "Changelog",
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


def test_search_offers_space_stations_first_always(monkeypatch):
    """Owner, 24 Dec 2026: "Space stations is far too hidden". First among the fleets, with or without working ones
    (the ISS is always up), found by "iss" and "station"."""
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "fleet_stations", {"working": 0, "inactive": 0, "href": "/sat_visualisation?stations=1"})
    assert extras()["fleets"][0] == {"name": "Space stations", "href": "/sat_visualisation?stations=1",
                                     "words": "iss tiangong station stations crewed", "meta": "On the globe"}
    monkeypatch.setitem(data, "fleet_stations", {"working": 2, "inactive": 1, "href": "/sat_visualisation?stations=1"})
    assert extras()["fleets"][0]["meta"] == "On the globe · 2 working"


def test_the_first_suggestions_are_the_old_jump_to_links(monkeypatch):
    """Home pick B: ISS, Hubble and Tiangong when the data holds them (open the tracker with it selected), Starlink's
    fleet page and Space stations."""
    import pandas as pd
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    names = [x["name"] for x in extras()["suggest"]]
    assert names[-2:] == ["Starlink", "Space stations"] and "ISS" not in names   # the sample has no ISS
    df = data["objects_df"]
    extra = pd.DataFrame({c: [None, None, None] for c in df.columns})
    extra["satcat_id"] = [25544, 20580, 48274]
    monkeypatch.setitem(data, "objects_df", pd.concat([df, extra], ignore_index=True))
    got = extras()["suggest"]
    assert [x["name"] for x in got] == ["ISS", "Hubble", "Tiangong", "Starlink", "Space stations"]
    assert got[0] == {"name": "ISS", "id": "25544", "meta": "On the globe"}
    assert got[3]["href"] == "/fleets/starlink"


def test_search_falls_back_to_the_datas_fleets_without_the_store(monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "fleet_pages", None)
    names = {f["name"] for f in extras()["fleets"]}
    assert names >= {f["name"] for g in data["fleets"] for f in g["fleets"]}


def test_search_offers_every_page_and_each_answers(client):
    pages = extras()["pages"]
    hrefs = [p["href"] for p in pages]
    assert set(MENU) - {"/data"} <= set(hrefs)   # every page the menus had (the fleets are in "fleets"; Data is found as its Sources and definitions)
    assert len(hrefs) == len(set(hrefs))
    passes = next(p for p in pages if p["href"] == "/passes")
    assert passes["name"] == "Passes over me" and "tools" in passes["words"]   # its old menu name finds it
    assert not [p for p in pages if p["name"] in ("Events", "History")]   # gone with their labels
    for href in hrefs:
        if href.startswith("/"):
            assert client.get(href).status_code == 200, href


def test_search_extras_never_break_the_bar(monkeypatch):
    import app.layouts.layout_navbar as nav

    def broken():
        raise RuntimeError("no data")
    monkeypatch.setattr(nav, "_fleet_entries", broken)
    assert json.loads(nav.search_extras()) == {"fleets": [], "pages": [], "suggest": []}


def test_the_search_box_carries_its_extras_on_both_kinds_of_page(client):
    import html
    from app.layouts.layout_navbar import search_extras
    want = search_extras()
    text = client.get("/fleets").get_data(as_text=True)
    found = re.search(r'id="top-search"[^>]*data-extra="([^"]*)"', text)
    assert found and html.unescape(found.group(1)) == want
    layout = json.loads(client.get("/_dash-layout").data)
    assert want in json.dumps(layout, ensure_ascii=False) or json.dumps(want) in json.dumps(layout)


# ---- every page the menus of 2.54 had still answers, at most two presses from the bar ---------------------------------

@pytest.mark.parametrize("href", [h for h in MENU if h.startswith("/")])
def test_every_menu_address_answers(client, href):
    """Never a 404: each answers 200 and shows its own page, not the home page the router falls back to."""
    from app.callbacks.callback_navbar import page_for
    response = client.get(href)
    assert response.status_code == 200, href
    if href not in SERVER:
        assert page_for(href) == PAGE.get(href, "explore"), href


def test_every_old_fleet_entry_answers(client):
    from app.core.state import get_app_data
    for g in get_app_data()["data"]["fleets"]:
        for f in g["fleets"]:
            assert client.get(f["href"]).status_code == 200, f


def test_every_menu_address_is_on_a_list_or_on_the_page_a_label_opens(client):
    """What the menus held is in a label's list, on the page a label opens (In orbit: its rows; Launches and
    Re-entries: their tabs) or in the footer. A named fleet's page is on the Fleets page, one press further than
    before (D-147's cost)."""
    from app.core.state import get_app_data
    from app.core.topic_tabs import SUBJECTS
    from app.layouts.layout_navbar import FOOTER_LINKS, bar_model
    reach = {s.get("href") for s in bar_model()} | {href for _, _, href, _ in FOOTER_LINKS}
    reach |= {i["href"] for s in bar_model() for i in s.get("items", [])}
    reach |= {href for _, pages in SUBJECTS.values() for _, _, href in pages}               # Launches, Re-entries
    reach |= hrefs_in_html(client.get("/explore/fragment/summary").get_data(as_text=True))  # In orbit
    missing = [h for h in MENU if h not in reach]
    assert missing == []
    fleets = {f["href"] for g in get_app_data()["data"]["fleets"] for f in g["fleets"]}
    assert fleets and fleets <= hrefs_in_html(client.get("/fleets").get_data(as_text=True))
