"""The menu by topic (D-147; the owner's pick of 31 Dec 2026, "menu A"): the seven labels in their order, no list longer
than six but In orbit's two groups (D-153), every page of the site at most two presses from the bar, on a phone too, and
the label each page lights. The In orbit page's own rows: tests/app/test_in_orbit_entry.py. Whether the bar fits its screen is a browser's question: tests/e2e/test_top_bar.py."""
import json
import re

import pytest
from plotly.utils import PlotlyJSONEncoder

LABELS = [("Tracker", "/tracker"), ("Passes", "/passes"), ("Launches", "/launches"), ("In orbit", "/in-orbit"),
          ("Re-entries", "/re-entries"), ("What satellites do", "/what-satellites-do"), ("Data", "/data")]
LISTS = {"Passes": ["Passes over me", "Radio satellites"],
         "Launches": ["Coming up", "Every launch", "Rockets and failures", "Left in orbit", "All launches"],
         "In orbit": ["Fleets", "Space stations", "Close passes",   # Orbit changes and Orbit history: behind their flag
                      "Growth since 1957", "Space junk", "Countries", "Missions and operators", "Orbits", "Constellations", "Satellite systems", "All in orbit"],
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
    assert got["Tracker"][0] == "Full tracker" and got["Tracker"][-1] == "What to watch"   # the rest: tests/app/test_tracker_entry.py
    for label, want in LISTS.items():
        assert got[label] == want, label
    from app.core.satellite_uses import items
    assert got["What satellites do"] == [title for _, title, _ in items()]


def test_no_list_but_in_orbits_has_more_than_six_entries(monkeypatch):
    """Owner, 31 Dec 2026: no list under a label longer than six; 2 Jan 2027: In orbit's holds every place under it, in
    two groups (D-153), and Tracker's has two steps, each of them short (D-154). With every optional page there, too."""
    from app.core.state import get_app_data
    drawn = get_app_data()["data"]["explore_html"]
    monkeypatch.setitem(drawn, "orbit-changes", "x")
    monkeypatch.setitem(drawn, "orbit-history", "x")
    lists = {s["label"]: s.get("items", []) for s in model() if s["label"] != "Tracker"}
    assert [i["label"] for i in lists["In orbit"]][:6] == ["Fleets", "Space stations", "Close passes", "Orbit changes", "Orbit history", "Growth since 1957"]
    for label, items in lists.items():
        assert len(items) <= (13 if label == "In orbit" else 6), (label, [i["label"] for i in items])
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


def test_in_orbits_list_is_the_pages_own_two_groups_on_both_kinds_of_page(client):
    """One definition (app/core/in_orbit_entry.py groups): the page's two groups, the list on the server's pages and the
    list on the Dash pages hold the same places in the same order, each group named, the page itself last."""
    from app.core.in_orbit_entry import groups
    from app.layouts.layout_navbar import create_navbar
    want = [(name, [(label, href) for _, label, href in places]) for _, name, places in groups()]
    assert [name for name, _ in want] == ["Explore", "The numbers"]
    page = client.get("/in-orbit").get_data(as_text=True)
    menu = page[page.index('id="nav-orbit-menu"'):page.index('id="nav-reentries"')]
    entry = r'<a href="([^"]+)" class="st-nav-pop-item" id="nav-orbit-pv-[a-z-]+">([^<]+)</a>'
    assert [(name, [(label, href) for href, label in re.findall(entry, body)]) for name, body in
            re.findall(r'<div role="group" aria-label="([^"]+)"><p aria-hidden="true">[^<]+</p>(.*?)</div>', menu)] == want
    assert re.findall(r'<a href="([^"]+)" class="st-nav-pop-item st-nav-pop-all"', menu) == ["/in-orbit"] and menu.rindex("All in orbit") > menu.rindex("Satellite systems")
    main = page.split("<main ", 1)[1]
    assert re.findall(r'<a [^>]*?id="io-[a-z-]+"[^>]*>', main)   # the page's own links, in the same order
    shown = [re.search(r'href="([^"]+)"', a)[1] for a in re.findall(r'<a [^>]*?id="io-(?!track)[a-z-]+"[^>]*>', main)]
    assert shown == [href for _, places in want for _, href in places]

    def walk(node):
        if isinstance(node, dict):
            props = node.get("props", {})
            if props.get("role") == "group" and "st-nav-sub" not in props.get("className", ""):   # Tracker's second step is its own test
                yield props["aria-label"], [(c["props"]["children"], c["props"]["href"]) for c in props["children"] if "href" in c["props"]]
            for v in node.values():
                yield from walk(v)
        elif isinstance(node, list):
            for v in node:
                yield from walk(v)
    assert list(walk(json.loads(json.dumps(create_navbar(), cls=PlotlyJSONEncoder)))) == want


def test_every_tab_with_a_list_has_its_own_page_in_it():
    """On a phone the tab opens the list, not the page (owner, 2 Jan 2027, D-153), so the page must be an entry: the last
    one, except Passes', whose page is the first of its two."""
    for s in model():
        if s.get("items") and s["label"] in ("Tracker", "Passes", "Launches", "In orbit", "Re-entries"):
            assert s["items"][0 if s["label"] == "Passes" else -1]["href"] == s["href"], s["label"]


def test_more_lists_what_folds_into_it_and_radio(client):
    """Below 1024 px What satellites do gives way to More, and on a phone Data does too (assets/04_shell.css); Radio
    satellites is there as well, as before phones had lists. No tab of its own for What satellites do (owner, 31 Dec 2026)."""
    from app.layouts.layout_navbar import bar_html, create_navbar
    more = model()[-1]
    assert [(i["label"], i["href"], i.get("phone", False)) for i in more["items"]] == [
        ("What satellites do", "/what-satellites-do", False), ("Radio satellites", "/radio", False), ("Data", "/data", True)]
    server = client.get("/fleets").get_data(as_text=True)
    for text in (server, json.dumps(create_navbar(), cls=PlotlyJSONEncoder)):
        assert [text.count(c) for c in ("st-nav-narrow", "st-nav-wide", "st-nav-mid", "st-nav-pop-phone")] == [1, 1, 1, 1]
    assert re.findall(r'<div class="nav-item[^"]*(st-nav-wide|st-nav-mid)"><a href="([^"]+)"', server) == [("st-nav-wide", "/what-satellites-do"), ("st-nav-mid", "/data")]
    assert 'class="st-nav-pop-item st-nav-pop-phone" id="nav-etc-data"' in server
    # More is lit where it stands in for the page's label: for What satellites do below 1024 px, for Data on a phone only
    state = lambda current: re.search(r'class="nav-link st-nav-etc([^"]*)" id="nav-etc"', bar_html(current))[1]
    assert [state(i) for i in ("nav-why", "nav-data", "nav-orbit", None)] == [" active", " st-on-phone", "", ""]


@pytest.mark.parametrize("path, label", [
    ("/fleets", "nav-orbit"), ("/fleets/starlink", "nav-orbit"), ("/radio", "nav-passes"), ("/what-satellites-do", "nav-why"), ("/data", "nav-data")])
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
    if path in ("/launches", "/re-entries", "/in-orbit"):   # a subject's own page: a row for each of its pages
        return hrefs_in(client.get(path).get_data(as_text=True).split("<main ", 1)[1].split("</main>", 1)[0])
    if path == "/":
        return set(re.findall(r'"href": "([^"#]+)', json.dumps(client.get("/_dash-layout").get_json()) + json.dumps(__import__("run_app").display_page("/"), cls=PlotlyJSONEncoder)))
    if path in ("/what-satellites-do", "/data", "/for", "/fleets", "/radio"):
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
    """Five tabs and More. A tab opens its list (D-153): two presses for everything in it, the tab's own page included.
    Two for all but the pages under What satellites do and Data, which are behind More (three)."""
    from app.layouts.layout_navbar import FOOTER_LINKS, FOLDED
    tabs = [s for s in model() if s.get("href") and s["section"] not in FOLDED]
    one = {s["href"] for s in tabs if not s.get("items")} | {href for _, _, href, _ in FOOTER_LINKS} | {"/"}
    more = {i["href"] for i in model()[-1]["items"]}
    two = one | more | {i["href"] for s in tabs for i in s.get("items", [])}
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
    text = client.get("/passes").get_data(as_text=True)
    nav = text.split('<nav aria-label="Pages">', 1)[1].split("</nav>", 1)[0]
    for label, href in LABELS:
        if href != "/passes":
            assert f'<a href="{href}">{label}</a>' in nav, label
    assert "<span>Passes</span>" in nav and '<a href="/in-orbit/growth">Growth since 1957</a>' in nav and '<a href="/fleets">Fleets</a>' in nav and "/events" not in nav and "/explore" not in nav


# ---- the retired Events page, crumbs and the sitemap ---------------------------------------------------------------------

def test_the_events_page_is_gone_from_every_list(client):
    from app.core.page_intro import PAGES
    assert "/events" not in PAGES and "/explore" not in PAGES
    for path in ("/sitemap.xml", "/llms.txt"):
        text = client.get(path).get_data(as_text=True)
        assert "/events" not in text and "/explore" not in text, path
    for new in ("/launches", "/re-entries", "/in-orbit", "/in-orbit/growth", "/in-orbit/close-passes", "/launches/left-in-orbit", "/re-entries/numbers", "/fleets"):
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
