"""The menu by topic (D-147; the owner's pick of 31 Dec 2026, "menu A"): the seven labels in their order, no list longer
than six, every page of the site at most two presses from the bar, the In orbit page's rows for what joined it, and the
label each page lights. Whether the bar fits its screen is a browser's question: tests/e2e/test_top_bar.py."""
import json
import re

import pytest
from plotly.utils import PlotlyJSONEncoder

LABELS = [("Tracker", "/sat_visualisation"), ("Passes", "/passes"), ("Launches", "/launches"), ("In orbit", "/in-orbit"),
          ("Re-entries", "/re-entries"), ("What satellites do", "/what-satellites-do"), ("Data", "/data")]
LISTS = {"Passes": ["Passes over me", "Radio satellites", "Alerts"],
         "Launches": ["Coming up", "Every launch", "Rockets and failures", "Left in orbit", "All launches"],
         "In orbit": ["Fleets", "Space stations", "Close passes", "Space junk", "All in orbit"],   # Orbit changes: behind its flag
         "Re-entries": ["Coming down soon", "Re-entered objects", "In numbers", "All re-entries"],
         "Data": ["Datasets", "Data dictionary", "Sources"]}


def model():
    from app.layouts.layout_navbar import bar_model
    return bar_model()


def hrefs_in(text):
    return set(re.findall(r'href="([^"#]+)', text))


def test_seven_labels_in_the_owners_order_then_more():
    assert [(s["label"], s.get("href")) for s in model()] == LABELS + [("More", None)]


def test_each_labels_list_is_its_own_pages():
    got = {s["label"]: [i["label"] for i in s.get("items", [])] for s in model()}
    assert got["Tracker"] == []
    for label, want in LISTS.items():
        assert got[label] == want, label
    from app.core.satellite_uses import items
    assert got["What satellites do"] == [title for _, title, _ in items()]


def test_no_list_has_more_than_six_entries(monkeypatch):
    """Owner, 31 Dec 2026: no list under a label longer than six. With every optional page there, too."""
    from app.core.state import get_app_data
    drawn = get_app_data()["data"]["explore_html"]
    monkeypatch.setitem(drawn, "orbit-changes", "x")
    monkeypatch.setitem(drawn, "orbit-history", "x")
    lists = {s["label"]: s.get("items", []) for s in model()}
    assert [i["label"] for i in lists["In orbit"]] == ["Fleets", "Space stations", "Close passes", "Orbit changes", "Space junk", "All in orbit"]
    for label, items in lists.items():
        assert len(items) <= 6, (label, [i["label"] for i in items])
        ids = [i["id"] for i in items]
        assert len(ids) == len(set(ids))


def test_launches_and_re_entries_list_their_subjects_tabs():
    """One definition (app/core/topic_tabs.py): the list in the bar and the row of tabs on the pages can't differ."""
    from app.core.topic_tabs import SUBJECTS
    lists = {s["id"]: [(i["label"], i["href"]) for i in s.get("items", [])] for s in model()}
    assert lists["nav-launches"] == [(label, href) for _, label, href in SUBJECTS["launches"][1]] + [("All launches", "/launches")]
    assert lists["nav-reentries"] == [(label, href) for _, label, href in SUBJECTS["reentries"][1]] + [("All re-entries", "/re-entries")]
    # each label opens its subject's own page, never a tab (UX rule N8; tests/app/test_launches_entry.py, test_reentries_entry.py)
    assert not {"/launches", "/re-entries"} & {href for subject in ("launches", "reentries") for _, _, href in SUBJECTS[subject][1]}


def test_more_lists_what_folds_into_it_and_radio(client):
    """Below 1024 px What satellites do gives way to More, and on a phone Data does too (assets/04_shell.css); a phone
    has no lists, so Radio satellites and Alerts are there as well. No tab of its own for What satellites do (owner, 31 Dec 2026)."""
    from app.layouts.layout_navbar import bar_html, create_navbar
    more = model()[-1]
    assert [(i["label"], i["href"], i.get("phone", False)) for i in more["items"]] == [
        ("What satellites do", "/what-satellites-do", False), ("Radio satellites", "/radio", False), ("Alerts", "/alerts", False), ("Data", "/data", True)]
    server = client.get("/fleets").get_data(as_text=True)
    for text in (server, json.dumps(create_navbar(), cls=PlotlyJSONEncoder)):
        assert [text.count(c) for c in ("st-nav-narrow", "st-nav-wide", "st-nav-mid", "st-nav-pop-phone")] == [1, 1, 1, 1]
    assert re.findall(r'<div class="nav-item[^"]*(st-nav-wide|st-nav-mid)"><a href="([^"]+)"', server) == [("st-nav-wide", "/what-satellites-do"), ("st-nav-mid", "/data")]
    assert 'class="st-nav-pop-item st-nav-pop-phone" id="nav-etc-data"' in server
    # More is lit where it stands in for the page's label: for What satellites do below 1024 px, for Data on a phone only
    state = lambda current: re.search(r'class="nav-link st-nav-etc([^"]*)" id="nav-etc"', bar_html(current))[1]
    assert [state(i) for i in ("nav-why", "nav-data", "nav-orbit", None)] == [" active", " st-on-phone", "", ""]


@pytest.mark.parametrize("path, label", [
    ("/fleets", "nav-orbit"), ("/fleets/starlink", "nav-orbit"), ("/radio", "nav-passes"), ("/alerts", "nav-passes"), ("/what-satellites-do", "nav-why"), ("/data", "nav-data")])
def test_a_page_the_server_writes_marks_its_label_as_the_open_one(client, path, label):
    text = client.get(path).get_data(as_text=True)
    assert re.findall(r'id="(nav-[a-z]+)" aria-current=page', text) == [label]


@pytest.mark.parametrize("path, section", [
    ("/sat_visualisation", "tracker"), ("/passes", "passes"), ("/launches", "launches"), ("/launches/every", "launches"), ("/launches/rockets", "launches"),
    ("/launches/left-in-orbit", "launches"), ("/launches/1958-bet", "launches"), ("/re-entries", "reentries"), ("/re-entries/past", "reentries"),
    ("/re-entries/numbers", "reentries"), ("/re-entries/25544", "reentries"), ("/in-orbit", "orbit"), ("/in-orbit/junk", "orbit"),
    ("/in-orbit/close-passes", "orbit"), ("/in-orbit/orbit-changes", "orbit"), ("/in-orbit/orbit-history/25544", "orbit"), ("/sources", "data"),
    ("/", "home"), ("/faq", None)])
def test_each_page_lights_its_topic(callbacks, path, section):
    from app.callbacks.callback_navbar import LIT, section_for
    assert section_for(path) == section and section_for(path + "/") == section
    status, got = callbacks.call("nav-home", "url.pathname", **{"url.pathname": path})
    assert status == 200
    assert got == {**{f"{label}.active": lit == section for label, lit in LIT},
                   "nav-etc.className": "nav-link st-nav-etc" + (" st-on-phone" if section == "data" else "")}


def test_the_labels_pages_are_the_ones_the_router_draws():
    from app.callbacks.callback_navbar import events_key, page_for, view_key
    assert [page_for(p) for p in ("/launches", "/launches/every", "/launches/2021-006", "/in-orbit/orbit-changes", "/in-orbit/orbit-history/5")] == ["events"] * 5
    assert [events_key(p) for p in ("/launches", "/launches/every/", "/launches/2021-006", "/in-orbit/orbit-history/5", "/in-orbit", "/launches/left-in-orbit")] == [
        "launches/upcoming", "launches/every", "launches/2021-006", "orbit-history/5", None, None]
    assert [page_for(p) for p in ("/in-orbit", "/in-orbit/countries", "/in-orbit/close-passes", "/re-entries", "/re-entries/7", "/launches/left-in-orbit")] == ["explore"] * 6
    assert [view_key(p) for p in ("/in-orbit", "/in-orbit/countries", "/re-entries", "/re-entries/past", "/re-entries/numbers", "/re-entries/7", "/launches/left-in-orbit")] == [
        None, "countries", "reentries/soon", "reentries/history", "reentries", "reentries/7", "launches"]
    assert page_for("/events") == page_for("/explore") == "home"   # gone: the server redirects them before the router sees them


# ---- nothing is left without a way in --------------------------------------------------------------------------------

def site_pages(client):
    """Every page of the site's own list (the sitemap's, less the pages for one satellite, fleet, launch or object)."""
    from app.core.satellite_page import site_paths
    from app.core.topic_tabs import SUBJECTS
    pages = dict.fromkeys(site_paths() + [href for _, pages in SUBJECTS.values() for _, _, href in pages])
    # one dataset's part of the dictionary is one item's page, as one dataset's own page is: chosen on the dictionary
    return [p for p in pages if not p.startswith("/data/dictionary/")]


def on_page(client, path):
    """The addresses a page links to: its tabs and rows."""
    from app.core.topic_tabs import SUBJECTS
    if path in ("/launches", "/re-entries"):   # a subject's own page: a row for each of its pages
        return hrefs_in(client.get(path).get_data(as_text=True).split("<main ", 1)[1].split("</main>", 1)[0])
    if path == "/in-orbit":
        return hrefs_in(client.get("/explore/fragment/summary").get_data(as_text=True))
    if path == "/":
        return set(re.findall(r'"href": "([^"#]+)', json.dumps(client.get("/_dash-layout").get_json()) + json.dumps(__import__("run_app").display_page("/"), cls=PlotlyJSONEncoder)))
    if path in ("/what-satellites-do", "/data", "/for", "/fleets", "/radio", "/alerts"):
        return hrefs_in(client.get(path).get_data(as_text=True).split("</nav>", 1)[1])   # the page under its bar
    return set()


def test_every_page_is_at_most_two_presses_from_the_bar(client):
    """One press: a label, the SatTrack name, a link at the foot of the page, or opening a label's list. Two: an entry
    of that list, or a tab or row of the page the first press opened."""
    from app.layouts.layout_navbar import FOOTER_LINKS
    wide = [s for s in model() if not s.get("phone")]
    one = {s["href"] for s in wide} | {href for _, _, href, _ in FOOTER_LINKS} | {"/"}
    two = one | {i["href"] for s in wide for i in s.get("items", [])}
    for path in sorted(p for p in one if p.startswith("/")):
        two |= on_page(client, path)
    missing = [p for p in site_pages(client) if p not in two]
    assert missing == []


def test_on_a_phone_every_page_is_at_most_three_presses_away(client):
    """No lists on a phone: five tabs and More. Two presses for all but the pages under What satellites do and Data,
    which are behind More (three)."""
    from app.layouts.layout_navbar import FOOTER_LINKS, FOLDED
    tabs = {s["href"] for s in model() if s.get("href") and s["section"] not in FOLDED}
    one = tabs | {href for _, _, href, _ in FOOTER_LINKS} | {"/"}
    more = {i["href"] for i in model()[-1]["items"]}
    two = one | more
    for path in sorted(p for p in one if p.startswith("/")):
        two |= on_page(client, path)
    three = set(two)
    for path in sorted(more):
        three |= on_page(client, path)
    pages = site_pages(client)
    assert [p for p in pages if p not in three] == []
    behind_more = [p for p in pages if p not in two]
    assert behind_more and all(p.startswith(("/data/", "/what-satellites-do/")) for p in behind_more), behind_more


def test_the_page_list_before_scripts_follows_the_menu(client):
    """The text menu every page carries for readers without scripts (app/core/page_intro.py menu()) is the bar's."""
    from app.core.page_intro import menu
    groups = menu()
    assert [label for label, _, _ in groups] == [label for label, _ in LABELS] + ["This site"]
    text = client.get("/in-orbit").get_data(as_text=True)
    nav = text.split('<nav aria-label="Pages">', 1)[1].split("</nav>", 1)[0]
    for label, href in LABELS:
        if href != "/in-orbit":
            assert f'<a href="{href}">{label}</a>' in nav, label
    assert "<span>In orbit</span>" in nav and '<a href="/fleets">Fleets</a>' in nav and "/events" not in nav and "/explore" not in nav


# ---- the In orbit page ------------------------------------------------------------------------------------------------

def rows(client):
    text = client.get("/explore/fragment/summary").get_data(as_text=True)
    return text, dict(re.findall(r'<a class="x-lrow" id="explore-view-([a-z]+)" href="([^"]+)"', text))


def test_in_orbit_has_a_row_for_everything_under_the_label(client):
    text, found = rows(client)
    assert found == {"launches": "/launches/left-in-orbit", "fleets": "/fleets", "stations": "/sat_visualisation?stations=1",
                     "countries": "/in-orbit/countries", "missions": "/in-orbit/missions", "orbits": "/in-orbit/orbits",
                     "constellations": "/in-orbit/constellations", "systems": "/in-orbit/systems", "close": "/in-orbit/close-passes",
                     "junk": "/in-orbit/junk", "reentries": "/re-entries/numbers"}
    order = re.findall(r'id="explore-(?:stage-group|view)-([a-z]+)"', text)
    assert order == ["up", "launches", "work", "fleets", "stations", "countries", "missions", "orbits", "constellations", "systems",
                     "now", "close", "left", "junk", "down", "reentries"]
    assert "<!--in-orbit" not in text
    for href in found.values():
        assert client.get(href).status_code == 200, href


def test_the_new_rows_figures_are_the_apps_own(client):
    """Fleets: the Fleets section's counts. Space stations: the tracker's filter's. Close passes: the pairs in the next
    24 hours, counted here from the dataset's summary."""
    from datetime import timedelta
    from app.core import explore_forecasts
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    text, _ = rows(client)
    fact = lambda key: re.sub(r"<[^>]+>", "", re.search(rf'id="explore-view-{key}".*?<span class="x-lfact">(.*?)</span></a>', text)[1])
    store = data["fleet_pages"]
    assert fact("fleets") == f"{len(store.fleets):,} constellations and satellite systems, and {len(store.operators):,} operators, each with a page of its own"
    working = data["fleet_stations"]["working"]
    assert fact("stations") == (f"{working:,} working now, live on the globe" if working else "The ISS, Tiangong and the crews on board, live on the globe")
    at, cp = explore_forecasts.now(), data["close_pass_summary"]
    ahead = sum(1 for t, _ in cp["passes"] if at <= t < at + timedelta(hours=24))
    assert fact("close").startswith(f"{ahead:,} pair") and fact("close").endswith("in the next 24 hours")


def test_orbit_changes_and_orbit_history_get_rows_when_their_pages_are_drawn(client, monkeypatch):
    from app.core import explore_forecasts, explore_landing
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    at = explore_forecasts.now()
    assert "explore-view-changes" not in "".join(explore_landing.live_rows(data, at).values())
    made = at
    with monkeypatch.context() as m:
        m.setitem(data["explore_html"], "orbit-changes", "x")
        m.setitem(data["explore_html"], "orbit-history", "x")
        m.setitem(data, "orbit_change_summary", {"generated_at": made, "events": [(made, 5), (made, 5), (made, 6)]})
        group = explore_landing.live_rows(data, at)[explore_landing.NOW_SLOT]
    assert re.findall(r'id="explore-view-([a-z]+)" href="([^"]+)"', group) == [
        ("close", "/in-orbit/close-passes"), ("changes", "/in-orbit/orbit-changes"), ("history", "/in-orbit/orbit-history")]
    assert "<b>3</b> orbit changes this week" in group


def test_without_fleets_or_the_close_passes_page_their_rows_are_left_out(monkeypatch):
    from app.core import explore_forecasts, explore_landing
    from app.core.state import get_app_data
    held = get_app_data()["data"]
    pages = {k: v for k, v in held["explore_html"].items() if k not in ("close-passes", "orbit-changes", "orbit-history")}
    data = dict(held, fleet_pages=None, close_pass_summary=None, fleet_stations=None, explore_html=pages)
    got = explore_landing.live_rows(data, explore_forecasts.now())
    assert re.findall(r'id="explore-view-([a-z]+)"', got[explore_landing.FLEETS_SLOT]) == ["stations"] and got[explore_landing.NOW_SLOT] == ""


# ---- the retired Events page, crumbs and the sitemap ---------------------------------------------------------------------

def test_the_events_page_is_gone_from_every_list(client):
    from app.core.page_intro import PAGES
    assert "/events" not in PAGES and "/explore" not in PAGES
    for path in ("/sitemap.xml", "/llms.txt"):
        text = client.get(path).get_data(as_text=True)
        assert "/events" not in text and "/explore" not in text, path
    for new in ("/launches", "/re-entries", "/in-orbit", "/in-orbit/close-passes", "/launches/left-in-orbit", "/re-entries/numbers", "/fleets"):
        assert f"<loc>https://www.sattrackapp.com{new}</loc>" in client.get("/sitemap.xml").get_data(as_text=True), new


@pytest.mark.parametrize("fragment, crumb", [
    ("/explore/fragment/countries", '<a href="/in-orbit">In orbit</a> <span>/</span> Countries'),
    ("/explore/fragment/close-passes", '<a href="/in-orbit">In orbit</a> <span>/</span> Close passes'),
    ("/explore/fragment/launches", '<a href="/launches">Launches</a> <span>/</span> Left in orbit'),
    ("/explore/fragment/reentries/soon", '<a href="/re-entries">Re-entries</a> <span>/</span> Coming down soon'),
    ("/explore/fragment/reentries/history", '<a href="/re-entries">Re-entries</a> <span>/</span> Re-entered objects'),
    ("/explore/fragment/reentries/overview", '<a href="/re-entries">Re-entries</a> <span>/</span> In numbers')])
def test_each_page_says_where_it_sits_now(client, fragment, crumb):
    text = client.get(fragment).get_data(as_text=True)
    assert crumb in text and ">Events<" not in text and ">Explore<" not in text


def test_a_fleets_page_leads_back_to_in_orbit(client):
    text = client.get("/fleets/starlink").get_data(as_text=True)
    assert '<a id="fleet-crumb-section" href="/in-orbit">In orbit</a> <span>/</span> <a id="fleet-crumb-index" href="/fleets">Fleets</a>' in text


def test_a_page_without_its_figure_still_has_its_row(monkeypatch):
    """Close passes and Orbit changes are drawn from files the app may not hold a summary of: the row stays, in words."""
    from datetime import datetime
    from app.core import explore_landing
    data = {"explore_html": {"close-passes": "x", "orbit-changes": "x", "orbit-history": "x"}, "fleets": []}
    rows = explore_landing.live_rows(data, datetime(2026, 12, 31, 12, 0))[explore_landing.NOW_SLOT]
    assert re.findall(r'id="explore-view-([a-z]+)" href="([^"]+)"', rows) == [
        ("close", "/in-orbit/close-passes"), ("changes", "/in-orbit/orbit-changes"), ("history", "/in-orbit/orbit-history")]
    assert "Which satellites pass near each other, and how near" in rows and "Satellites that raised, lowered or moved their orbit" in rows
    assert explore_landing.live_rows({"explore_html": {}, "fleets": []}, datetime(2026, 12, 31))[explore_landing.NOW_SLOT] == ""
