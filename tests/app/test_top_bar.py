"""The minimalist top bar (D-121): its one definition, what its search finds besides satellites, the update time, the
footer's links, and that every address the old menus linked to still answers and is one click from a label or the
footer.

The old menus (look refresh, 12 Dec 2026, to 2.23.0) linked, on the sample data: Tracker; Fleets (each fleet's page,
Space stations, All fleets, All constellations, All satellite systems); Events (All events, Coming down soon,
Re-entered objects, Close passes, Upcoming launches, and Orbit changes behind its flag); Tools (Passes over me, the
Tools menu again since 24 Dec 2026); Explore (the summary, six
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
            "/explore/reentries", "/sources", "/about", "/faq", "/privacy", DOCS, CHANGELOG, ISSUES]
# the page each old Dash address shows (app/callbacks/callback_navbar.py page_for): never the home page
PAGE = {"/sat_visualisation": "tracker", "/passes": "passes", "/events": "events", "/events/launches": "events",
        "/sources": "sources",
        "/about": "about", "/faq": "faq", "/privacy": "privacy"}


def hrefs_in(tree):
    return set(re.findall(r'"href": "([^"]+)"', json.dumps(tree, cls=PlotlyJSONEncoder)))


def hrefs_in_html(text):
    return set(re.findall(r'href="([^"]+)"', text))


# ---- the definition -----------------------------------------------------------------------------------------------------

def test_the_labels_and_the_tools_menu_in_the_owners_order():
    """What satellites do after Tracker (owner, 30 Dec 2026; D-144). Tools before Data, the bar's one menu (owner, 24 Dec 2026: "It should go back to tools > passes")."""
    from app.layouts.layout_navbar import bar_model
    model = bar_model()
    assert [(s["label"], s.get("href")) for s in model] == [
        ("Tracker", "/sat_visualisation"), ("What satellites do", "/what-satellites-do"), ("Fleets", "/fleets"), ("Events", "/events"),
        ("History", "/explore"), ("Tools", None), ("Data", "/data"), ("More", None)]
    tools = model[5]
    assert tools["menu"] == "nav-tools-menu" and tools["items"] == [
        {"id": "nav-tools-passes", "label": "Passes over me", "href": "/passes"},
        {"id": "nav-tools-radio", "label": "Radio satellites", "href": "/radio"}]   # D-128


def test_the_tools_menu_is_a_button_and_a_list_on_both_kinds_of_page(client):
    from app.layouts.layout_navbar import create_navbar
    text = client.get("/fleets").get_data(as_text=True)
    assert re.search(r'<button type="button" class="nav-link st-nav-tools" id="nav-tools" aria-expanded="false" '
                     r'aria-controls="nav-tools-menu" data-st-menu="nav-tools-menu">', text)
    assert re.search(r'<div class="st-nav-pop" id="nav-tools-menu" hidden><a href="/passes" class="st-nav-pop-item" '
                     r'id="nav-tools-passes">Passes over me</a><a href="/radio" class="st-nav-pop-item" '
                     r'id="nav-tools-radio">Radio satellites</a></div>', text)
    dash = json.dumps(create_navbar(), cls=PlotlyJSONEncoder)
    assert '"aria-controls": "nav-tools-menu"' in dash and '"id": "nav-tools-passes"' in dash


def test_more_holds_tools_and_data_and_stands_in_for_them_on_a_phone(client):
    """Six tabs on a phone (D-144): each label is drawn at one kind of width, and More lists every tool, then Data."""
    from app.layouts.layout_navbar import bar_model, bar_html, create_navbar
    more = bar_model()[-1]
    assert [(i["id"], i["href"]) for i in more["items"]] == [("nav-etc-passes", "/passes"), ("nav-etc-radio", "/radio"), ("nav-etc-data", "/data")]
    for text in (client.get("/fleets").get_data(as_text=True), json.dumps(create_navbar(), cls=PlotlyJSONEncoder)):
        assert text.count("st-nav-narrow") == 1 and text.count("st-nav-wide") == 2
    assert re.search(r'st-nav-etc active" id="nav-etc"', bar_html("nav-data")) and not re.search(r'st-nav-etc active', bar_html("nav-fleets"))


def test_what_satellites_do_lists_its_uses_and_no_all(client):
    from app.core.satellite_uses import items
    from app.layouts.layout_navbar import preview_items
    entries = preview_items("nav-why", "/what-satellites-do")
    assert [(i["label"], i["href"]) for i in entries] == [(t, h) for _, t, h in items()] and len(entries) <= 6
    assert "st-nav-pop-all" not in re.search(r'id="nav-why-menu".*?</div>', client.get("/fleets").get_data(as_text=True))[0]


# ---- the labels' preview menus (owner, 24 Dec 2026: "Should be similar for other tabs - events should also show preview
# options") ----------------------------------------------------------------------------------------------------------------

def test_fleets_events_history_and_data_have_a_short_preview_ending_with_all():
    """Tracker stays a link and Tools keeps its menu; each other label lists at most six entries, its own page last."""
    from app.layouts.layout_navbar import PREVIEW_MAX, bar_model
    model = {s["id"]: s for s in bar_model()}
    assert "preview" not in model["nav-viz"] and "preview" not in model["nav-tools"]
    for i, last in (("nav-fleets", "All fleets"), ("nav-events", "All events"), ("nav-history", "All of History")):
        s = model[i]
        assert s["preview"] == f"{i}-menu" and s["more"] == f"{i}-more", i
        assert 2 <= len(s["items"]) <= PREVIEW_MAX, (i, s["items"])
        assert s["items"][-1] == {"id": f"{i}-pv-all", "label": last, "href": s["href"]}
        ids = [x["id"] for x in s["items"]]
        assert len(ids) == len(set(ids)) and all(len(x["label"]) <= 28 for x in s["items"]), s["items"]
    # the Data menu is data_links(), its one definition, with nothing added (so no entry appears twice)
    from app.layouts.layout_navbar import data_links
    data = model["nav-data"]
    assert data["preview"] == "nav-data-menu" and data["items"] == data_links()
    labels = [x["label"] for x in data["items"]]
    assert len(labels) == len(set(labels)) and not [x for x in data["items"] if x["id"].endswith("-pv-all")]


def test_the_fleets_preview_is_space_stations_then_the_largest_fleets_by_working_satellites():
    """A rule from the data, never a hand list: the most satellites working now, ties by name."""
    from app.core.state import get_app_data
    from app.layouts.layout_navbar import PREVIEW_FLEETS, preview_items
    items = preview_items("nav-fleets", "/fleets")
    assert items[0]["label"] == "Space stations" and "stations=1" in items[0]["href"]
    store = get_app_data()["data"]["fleet_pages"]
    want = sorted(store.fleets, key=lambda f: (-f.working_now, f.name.lower()))[:PREVIEW_FLEETS]
    assert [(x["label"], x["href"]) for x in items[1:-1]] == [(f.name, f"/fleets/{f.slug}") for f in want]


def test_the_events_preview_lists_the_event_pages_the_data_has(client):
    from app.layouts.layout_navbar import preview_items
    items = preview_items("nav-events", "/events")
    labels = [x["label"] for x in items]
    assert labels[-1] == "All events" and "Upcoming launches" in labels and "Close passes" in labels
    for x in items:
        assert client.get(x["href"]).status_code == 200, x


def test_the_history_and_data_previews_open_pages_that_answer(client):
    from app.layouts.layout_navbar import preview_items
    history = preview_items("nav-history", "/explore")
    assert not {"Re-entries", "Constellations", "Satellite systems"} & {x["label"] for x in history}
    for x in history:
        assert client.get(x["href"]).status_code == 200, x
    data = preview_items("nav-data", "/data")
    assert [x["label"] for x in data] == ["Datasets", "Data dictionary", "Sources"]   # data_links() alone, no "All"
    for x in data:
        assert client.get(x["href"]).status_code in (200, 302), x   # /data/dictionary opens its first dataset


def test_a_broken_preview_still_leaves_its_all_entry(monkeypatch):
    import app.layouts.layout_navbar as nav

    def broken():
        raise RuntimeError("no data")
    monkeypatch.setitem(nav.PREVIEWS, "nav-fleets", (broken, "All fleets"))
    assert nav.preview_items("nav-fleets", "/fleets") == [{"id": "nav-fleets-pv-all", "label": "All fleets", "href": "/fleets"}]


def test_each_preview_is_a_link_a_chevron_and_a_list_on_both_kinds_of_page(client):
    from app.layouts.layout_navbar import create_navbar
    text = client.get("/fleets").get_data(as_text=True)
    dash = json.dumps(create_navbar(), cls=PlotlyJSONEncoder)
    for i in ("nav-fleets", "nav-events", "nav-history", "nav-data"):
        assert re.search(rf'<button type="button" class="st-nav-more" id="{i}-more" aria-expanded="false" '
                         rf'aria-controls="{i}-menu" data-st-menu="{i}-menu" aria-label="More in \w+">', text), i
        last = "sources" if i == "nav-data" else "all"   # the Data menu ends with Sources (data_links), no "All ..."
        assert f'<div class="st-nav-pop st-nav-pop-pv" id="{i}-menu" hidden>' in text and f'id="{i}-pv-{last}"' in text
        assert f'"data-st-menu": "{i}-menu"' in dash and f'"id": "{i}-pv-{last}"' in dash, i


def test_each_labels_section_is_what_its_pages_light():
    from app.callbacks.callback_navbar import section_for
    from app.layouts.layout_navbar import bar_model
    from app.layouts.layout_navbar import TOOLS
    assert all(section_for(href) == "tools" for _, _, href in TOOLS)
    for s in bar_model():
        if s.get("href") and s["href"] not in ("/what-satellites-do", "/fleets", "/data"):   # server-written pages mark the label themselves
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
    assert [label for _, label, _, _ in FOOTER_LINKS] == ["Sources", "FAQ", "Who it’s for", "About", "Privacy", "Data definitions", "Changelog",
                                                          "Report a problem"]
    layout = json.loads(client.get("/_dash-layout").data)
    for i, _, href, new_tab in FOOTER_LINKS:
        assert f'"id": "{i}"' in json.dumps(layout) and href in hrefs_in(layout)
        # each of the site's own answers; each outside one is https and opens a new tab (from the browser test, D-145)
        if href.startswith("/"):
            assert not new_tab and client.get(href, follow_redirects=True).status_code == 200, href
        else:
            assert new_tab and href.startswith("https://"), href
            assert re.search(rf'\{{[^{{}}]*"id": "{i}"[^{{}}]*\}}', json.dumps(layout)) and '"target": "_blank"' in re.search(
                rf'\{{[^{{}}]*"id": "{i}"[^{{}}]*\}}', json.dumps(layout)).group(0), i   # in the Dash pages' footer too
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
    assert set(OLD_MENU) <= set(hrefs)   # every page the old menus had (the fleets are in "fleets")
    assert len(hrefs) == len(set(hrefs))
    passes = next(p for p in pages if p["href"] == "/passes")
    assert passes["name"] == "Passes over me" and "tools" in passes["words"]   # its old menu name finds it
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
    a label opens (Events: its rows and its Also line; Tools: Passes; History: its page list; Fleets: its rows and links) or in the
    footer."""
    from app.core.state import get_app_data
    from app.layouts.layout_events import create_events_entry_layout
    from app.layouts.layout_navbar import FOOTER_LINKS, bar_model
    reach = {s.get("href") for s in bar_model()} | {href for _, _, href, _ in FOOTER_LINKS}
    reach |= {i["href"] for s in bar_model() for i in s.get("items", [])}                   # Tools
    reach |= hrefs_in(create_events_entry_layout())                                       # Events
    reach |= hrefs_in_html(client.get("/explore/fragment/summary").get_data(as_text=True))  # History
    reach |= hrefs_in_html(client.get("/fleets").get_data(as_text=True))                  # Fleets
    missing = [h for h in OLD_MENU if h not in reach]
    assert missing == []
    fleets = {f["href"] for g in get_app_data()["data"]["fleets"] for f in g["fleets"]}
    assert fleets and fleets <= reach
