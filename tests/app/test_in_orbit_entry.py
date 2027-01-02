"""In orbit's own page, /in-orbit (D-153; UX rule N8): the page as the server writes it, on the sample data.

Its figures are the same counts Growth since 1957 states, worked out with plain pandas in tests/app/test_explore_landing.py
(test_each_numbers_row_states_what_is_up_now); here: that the page shows them, its links, its words for search engines, what
it leaves out when data is missing, and that it reads in full without its globe. The globe in a browser, and that the page
fits each screen: tests/e2e/test_in_orbit_entry.py. That its two groups are the menu's: tests/app/test_menu_by_topic.py.
"""
import html
import json
import re

import pytest

from _support import REPO_ROOT

TILES = {"fleets": "/fleets", "stations": "/sat_visualisation?stations=1", "close-passes": "/in-orbit/close-passes"}
NUMBERS = {"growth": "/in-orbit/growth", "junk": "/in-orbit/junk", "countries": "/in-orbit/countries", "missions": "/in-orbit/missions",
           "orbits": "/in-orbit/orbits", "constellations": "/in-orbit/constellations", "systems": "/in-orbit/systems"}


@pytest.fixture
def data(app_module):
    from app.core.state import get_app_data
    return get_app_data()["data"]


def load(client):
    answer = client.get("/in-orbit")
    assert answer.status_code == 200 and answer.mimetype == "text/html"
    text = answer.get_data(as_text=True)
    return text, text.split("<main ", 1)[1].split("</main>", 1)[0], answer


def said(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def links(main, ids):
    return {key: href for key, href in re.findall(r'id="io-([a-z-]+)" href="([^"]+)"', main) if key in ids}


def test_the_page_says_what_is_here_in_its_title_description_and_one_heading(client):
    page, main, _ = load(client)
    title = html.unescape(re.search(r"<title>(.*?)</title>", page).group(1))
    description = html.unescape(re.search(r'<meta name="description" content="([^"]*)"', page).group(1))
    assert title.endswith("· SatTrack") and 20 <= len(title) <= 72 and 60 <= len(description) <= 190
    assert all(w in description for w in ("live globe", "fleets", "space stations", "close passes", "orbit changes", "since 1957"))
    assert re.findall(r"<h1[^>]*>(.*?)</h1>", page) == ["In orbit"]
    assert re.findall(r"<h2[^>]*>(.*?)</h2>", main) == ["Explore", "The numbers"]
    assert '<link rel="canonical" href="https://www.sattrackapp.com/in-orbit">' in page
    assert "_dash-" not in page and "Loading" not in main and 'name="robots"' not in page
    assert re.findall(r'id="(nav-[a-z]+)" aria-current=page', page) == ["nav-orbit"]


def test_the_headline_counts_what_is_up_and_says_how_much_of_it_works(client, data):
    _, main, _ = load(client)
    f = data["in_orbit"]
    line = said(re.search(r'<p id="io-say">(.*?)</p>', main)[1])
    assert line.startswith(f"{f['in_orbit']:,} objects are circling Earth.") and line.endswith("are working satellites; the rest is junk.")


@pytest.mark.parametrize("working, whole, words", [(50, 100, "About half are"), (52, 100, "Just over half are"), (33, 100, "About a third are"), (61, 100, "61% are"), (75, 100, "About three quarters are")])
def test_the_share_is_in_words_and_follows_the_figures(working, whole, words):
    from app.core.in_orbit_entry import _sentence
    assert _sentence(working, whole) == f"{words} working satellites; the rest is junk."


def test_every_tile_and_row_leads_to_its_page_with_its_figure_and_icon(client, data):
    _, main, _ = load(client)
    assert links(main, TILES) == TILES and links(main, NUMBERS) == NUMBERS
    for href in (*TILES.values(), *NUMBERS.values(), "/launches/left-in-orbit", "/re-entries/numbers"):
        assert f'href="{html.escape(href)}"' in main and client.get(href).status_code == 200, href
    for key in NUMBERS:
        row = re.search(rf'<a id="io-{key}".*?</a>', main)[0]
        figure, unit = data["in_orbit"]["rows"][key]
        assert said(row).endswith(f"{figure} {unit}") and row.count("<svg") == 1, key
    assert main.count('class="x-lico') == len(TILES) + len(NUMBERS)
    for key in TILES:
        assert said(re.search(rf'id="io-{key}".*?</a>', main)[0].split("</strong>")[1])


def test_the_key_names_the_four_kinds_beside_the_globe_in_words(client):
    """Owner, 2 Jan 2027: a vertical list beside the globe. Names only: the globe draws objects with a public orbit, so the
    catalogue's counts would not be the dots'. It follows the globe and comes before Explore when read aloud."""
    _, main, _ = load(client)
    key = re.search(r'<ul class="x-io-key"[^>]*aria-label="([^"]+)">(.*?)</ul>', main)
    assert key[1] and [said(li) for li in re.findall(r"<li>(.*?)</li>", key[2])] == ["Working", "Inactive", "Rocket stages", "Debris"]
    assert re.findall(r'class="x-sw x-([wird])" data-kind="([wird])"', key[2]) == [(k, k) for k in "wird"]
    assert main.index("<h1") < main.index("x-io-gl") < main.index('id="io-key"') < main.index('id="io-track"') < main.index("Explore")
    assert re.search(r'<canvas class="x-io-gl" role="img" aria-label="[^"]+"', main)


def test_it_draws_the_front_pages_globe_and_asks_for_it_early(client):
    page, main, answer = load(client)
    config = json.loads(html.unescape(re.search(r'data-config="([^"]*)"', page)[1]))
    from app.core.viewer import profile_globe_config
    assert config == json.loads(json.dumps(profile_globe_config())) and config["data"].startswith("/data/home_globe.json?v=")
    script = re.search(r'<script type="module" src="(/static/viewer/in_orbit\.js\?v=[0-9a-f]{12})"', page)[1]
    assert client.get(script).status_code == 200
    asked = answer.headers["Link"]
    assert script in asked and config["data"] in asked and config["ice"] in asked and "x-is-off" not in page
    source = (REPO_ROOT / "static/viewer/in_orbit.js").read_text(encoding="utf-8")
    assert "scroll" not in re.sub(r"//.*", "", source)   # owner: a globe never moves because the page scrolls


def test_without_the_globe_the_page_still_reads_in_full(client, monkeypatch):
    from app.core import viewer
    with_globe = said(load(client)[1])
    monkeypatch.setattr(viewer, "viewer_state", lambda: {"available": False, "manifest": None})
    page, main, answer = load(client)
    assert "x-is-off" in page and "in_orbit.js" not in page and "Link" not in answer.headers
    assert said(main).split("In orbit", 1)[1] == with_globe.split("In orbit", 1)[1]


def test_what_the_data_lacks_is_left_out_of_the_page_and_the_menu(client, data, monkeypatch):
    """No fleets, no close passes, no yearly history (so no growth chart) and no re-entries: no tile, row or menu entry leads there."""
    monkeypatch.setitem(data, "fleet_pages", None)
    monkeypatch.setitem(data, "explore_html", {k: v for k, v in data["explore_html"].items() if k not in ("close-passes", "reentries")})
    monkeypatch.setitem(data, "in_orbit", {"in_orbit": 10, "working": 4, "history": False, "rows": {"junk": ["6", "pieces up"]}})
    page, main, _ = load(client)
    assert list(links(main, TILES)) == ["stations"] and list(links(main, NUMBERS)) == [k for k in NUMBERS if k != "growth"]
    assert "10 objects are circling Earth. 40% are working satellites" in said(main)
    assert said(re.search(r'<a id="io-junk".*?</a>', main)[0]) == "Space junk 6 pieces up"
    assert said(re.search(r'<a id="io-orbits".*?</a>', main)[0]) == "Orbits"   # a page whose figure can't be counted keeps its row
    assert "Re-entries in numbers" not in main and "What launches left in orbit" in main
    for key in ("fleets", "close-passes", "growth"):
        assert f'id="nav-orbit-pv-{key}"' not in page
    assert client.get("/sitemap.xml").get_data(as_text=True).count("/in-orbit/growth") == 0


def test_orbit_changes_and_orbit_history_join_when_their_pages_are_drawn(client, data, monkeypatch):
    assert "io-orbit-changes" not in load(client)[1]
    monkeypatch.setitem(data, "explore_html", {**data["explore_html"], "orbit-changes": "x", "orbit-history": "x"})
    main = load(client)[1]
    assert re.findall(r'<a class="x-io-tile" id="io-([a-z-]+)" href="([^"]+)"', main)[2:] == [
        ("close-passes", "/in-orbit/close-passes"), ("orbit-changes", "/in-orbit/orbit-changes"), ("orbit-history", "/in-orbit/orbit-history")]


def test_growth_has_its_own_address_title_sitemap_and_search_entries(client):
    from app.layouts.layout_navbar import _page_entries
    page = client.get("/in-orbit/growth").get_data(as_text=True)
    title = html.unescape(re.search(r"<title>(.*?)</title>", page)[1])
    assert "1957" in title and title != "In orbit"
    assert '<link rel="canonical" href="https://www.sattrackapp.com/in-orbit/growth">' in page
    assert "<loc>https://www.sattrackapp.com/in-orbit/growth</loc>" in client.get("/sitemap.xml").get_data(as_text=True)
    assert "https://www.sattrackapp.com/in-orbit/growth" in client.get("/llms.txt").get_data(as_text=True)
    found = {e["href"]: e["name"] for e in _page_entries()}
    assert found["/in-orbit"] == "In orbit" and found["/in-orbit/growth"] == "In orbit: Growth since 1957"


def test_what_led_to_the_chart_still_does(client):
    """The front page's history card and the teachers' link led to the chart when it was on /in-orbit."""
    from app.core import home_stories, who_its_for
    for module in (home_stories, who_its_for):
        source = (REPO_ROOT / "app/core" / f"{module.__name__.rsplit('.', 1)[1]}.py").read_text(encoding="utf-8")
        assert '"/in-orbit/growth"' in source and '"/in-orbit"' not in source
    assert "/in-orbit/growth" in client.get("/for").get_data(as_text=True)


def test_the_page_credits_its_sources(client):
    text = said(load(client)[1])
    for credit in ("GCAT (J. McDowell, planet4589.org), CC BY 4.0", "CelesTrak (Dr T.S. Kelso)", "USSPACECOM via Space-Track.org"):
        assert credit in text


def test_names_from_the_data_are_escaped(client, data, monkeypatch):
    hostile = '<img src=x onerror=alert(1)>'
    monkeypatch.setitem(data, "in_orbit", {**data["in_orbit"], "rows": {**data["in_orbit"]["rows"], "missions": ["79%", hostile]}})
    main = load(client)[1]
    assert hostile not in main and html.escape(hostile) in main
