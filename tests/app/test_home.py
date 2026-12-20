"""The home page: the front-page refresh (owner's pick B · Balanced, split hero L1, 17 Dec 2026; D-103), through the
router callback, on the sample data.

Scope: the hero's figures are the sample's own, worked out here with plain pandas; the quick links, the search box and
the globe's host; "Right now" shows a card only for an Events feature the app can show (the Re-entries card's figures
from the sample's own forecasts and history, worked out with pandas in test_explore_forecasts.py's fixtures; the Close
passes card only with its dataset AND its page, its figures counted here from the document itself); the four doors;
the audience bands; the credits and the conjunction caution. The globe's drawing is checked in a browser
(tests/e2e/test_home.py).
"""
import json
import re
from datetime import datetime, timedelta

import pytest

from _support import forecast_time
from app.core import home_now
from tests.app.test_explore_forecasts import latest, soon   # noqa: F401  (fixtures: pandas over the forecasts)
from tests.app.test_explore_reentries import records
from tests.app.test_pages import by_id, links, page, prose, text, walk


@pytest.fixture(scope="module")
def working(objects):
    return objects[(objects["object_type"] == "PAYLOAD") & (objects["operational_status"] == "Active")]


@pytest.fixture(scope="module")
def objects():
    from _support import objects_sample
    return objects_sample()


def ids(tree):
    return {n.get("props", {}).get("id") for n in walk(tree)} - {None}


def test_hero_is_the_tagline_the_samples_own_numbers_and_the_two_ways_in(callbacks, objects, working):
    home = page(callbacks, "/")
    assert text(by_id(home, "home-title")) == "See what’s up there, and what it’s doing."
    assert prose(by_id(home, "home-lede")) == (
        f"{len(objects):,} objects in Earth orbit, {len(working):,} of them working satellites, followed live on one "
        "globe.")
    # the promises, quietly, under the buttons; "Open source" opens the licence (About), as the open-source rule needs
    promise = by_id(home, "home-promise")
    assert prose(promise) == "Free · Open source · Every figure sourced" and links(promise) == ["/about"]
    assert by_id(home, "get-started-button")["props"]["href"] == "/sat_visualisation"
    # the sample has Close passes (dataset and page), so "today's events" opens it
    assert by_id(home, "home-events")["props"]["href"] == "/events/close-passes"


def test_without_close_passes_todays_events_is_reentries(callbacks, without_close_passes):
    """Without the Close passes page, "today's events" is the Events menu's first page: Re-entries."""
    assert by_id(page(callbacks, "/"), "home-events")["props"]["href"] == "/events/reentries"


def test_the_search_box_is_the_top_bars_box_with_its_own_ids(callbacks):
    """assets/13_topsearch.js fills #home-search as it fills the top bar's box, from the same search list."""
    box = by_id(page(callbacks, "/"), "home-search")
    assert box["props"]["data-src"] == "/data/search.json"
    assert "st-topsearch" in box["props"]["className"].split()
    js = (__import__("_support").REPO_ROOT / "assets" / "13_topsearch.js").read_text(encoding="utf-8")
    assert '["top-search", "home-search"]' in js and 'input.id = pre + "-input"' in js


def test_quick_links_are_only_objects_and_groups_the_sample_holds(callbacks, objects):
    chips = by_id(page(callbacks, "/"), "home-quick")
    hrefs = [h for h in links(chips)]
    present = set(objects["satcat_id"])
    expect = [f"/sat_visualisation#v=1&sat={i}" for i in (25544, 20580, 48274) if i in present]
    working = objects[(objects["object_type"] == "PAYLOAD") & (objects["operational_status"] == "Active")]
    if "Starlink" in set(working["satellite_constellation_name"].dropna()):
        expect.append("/sat_visualisation?constellation=Starlink")
    assert hrefs == expect and expect


def test_the_globe_host_carries_its_own_dataset_and_same_origin_files(callbacks):
    """The home globe draws from its own dataset (the tracker's opening objects in LEO and the geosynchronous belt,
    D-103 note, 20 Dec 2026: tests/app/test_home_globe_data.py checks what it holds), on its versioned URL; it has an
    accessible label and no visible caption; every file it loads is the app's own, and the tracker's objects dataset
    is not one of them."""
    from app.core.state import get_app_data
    home = page(callbacks, "/")
    host = by_id(home, "home-globe")
    assert host["props"]["href"] == "/sat_visualisation"
    assert "Live globe" in host["props"]["aria-label"]
    assert "home-globe-note" not in ids(home)
    visual = next(n for n in walk(home) if "st-fp-visual" in (n.get("props", {}).get("className") or ""))
    texts = [n for n in walk(visual) if n.get("type") == "P" and not n["props"].get("hidden")]
    assert texts == [], "no visible caption on the globe"
    config = json.loads(host["props"]["data-config"])
    version = get_app_data()["data"]["dataset_versions"]["home_globe"]
    assert re.fullmatch(r"[0-9a-f]{16}", version)
    assert config["data"] == f"/data/home_globe.json?v={version}"
    assert "objects.json" not in json.dumps(config)
    assert not {"spec", "filterSpec", "specRules"} & set(config), "the server chose the satellites already"
    for key in ("module", "worker", "cesium", "satellite", "sky", "lights"):
        assert config[key].startswith("/static/"), key
    assert config["module"].startswith("/static/viewer/home_globe.js?v=")
    assert config["worker"].startswith("/static/viewer/home_worker.js?v=")
    assert config["lights"] == "/static/lights/black-marble-2016-home.png"


def test_right_now_has_the_reentries_card_with_the_samples_own_figures(callbacks, soon):
    card = by_id(page(callbacks, "/"), "home-now-reentries")
    words = prose(card)
    assert f"{len(soon):,} objects forecast to come down soon" in words
    assert f"{len(records('reentries_recent')):,} objects came down in the last 12 months." in words
    assert "Re-entries · 15 Nov 2026" in words                     # the element sets' date (last_data_update.csv)
    assert links(card) == ["/events/reentries/soon"]
    assert "GCAT (J. McDowell, planet4589.org), CC BY 4.0" in words


def test_no_close_passes_card_door_or_words_without_the_feature(callbacks, without_close_passes):
    """Without the close_passes dataset and the Close passes page, nothing on the home page mentions them or
    links to them (no made-up figures, no dead links)."""
    home = page(callbacks, "/")
    assert "home-now-close-passes" not in ids(home)
    assert not [h for h in links(home) if "close-passes" in h]
    assert "close" not in prose(by_id(home, "home-lede")).lower()
    assert "close passes" not in prose(by_id(home, "home-ways")).lower()


def test_four_doors_match_the_menu(callbacks):
    doors = by_id(page(callbacks, "/"), "home-ways")
    assert text(doors["props"]["children"][0]) == "Four ways in"
    assert [links(by_id(doors, f"home-door-{k}"))[0] for k in ("tracker", "events", "explore", "tools")] == [
        "/sat_visualisation", "/events/close-passes", "/explore", "/passes"]


def test_credits_carry_every_publisher_and_the_conjunction_caution(callbacks):
    words = prose(by_id(page(callbacks, "/"), "home-sources"))
    assert "USSPACECOM via Space-Track.org" in words
    assert "Public element sets must not be used for conjunction assessment." in words
    assert "GCAT (J. McDowell, planet4589.org), CC BY 4.0" in words
    assert "Constellation groups: CelesTrak (Dr T.S. Kelso)" in words
    assert "AGPL-3.0" in words


def test_no_bar_chart_and_no_plotly_figure_on_the_home_page(callbacks):
    home = page(callbacks, "/")
    assert not [n for n in walk(home) if n.get("type") in ("Graph", "DataTable")]


# ---- the Close passes card: lit by the dataset and its page (PR #185 / #186) --------------------------------------

def close_doc(at):
    """A close_passes document as the pipeline writes it (app/contracts/close_passes.schema.json on #186): three
    passes still to come and one already past."""
    def rec(minutes, a, b):
        return {"closest_utc": (at + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ"), "miss_km": 0.4,
                "relative_speed_km_s": 10.2, "a": {"satcat_id": 1, "object_type": a}, "b": {"satcat_id": 2, "object_type": b}}
    return {"dataset": "close_passes", "schema": 1, "generated_at": "2026-12-05T06:00:00Z", "window_hours": 24,
            "threshold_km": 1.0, "records": [rec(-30, "PAYLOAD", "PAYLOAD"), rec(10, "PAYLOAD", "PAYLOAD"),
                                             rec(60, "PAYLOAD", "DEBRIS"), rec(90, "ROCKET BODY", "DEBRIS")]}


@pytest.fixture
def without_close_passes(monkeypatch):
    """The sample now has the close_passes dataset and its page (#185); these tests take both away."""
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "close_pass_summary", None)
    monkeypatch.setitem(data, "explore_html", {k: v for k, v in data["explore_html"].items() if k != "close-passes"})


@pytest.fixture
def with_close_passes(monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    at = forecast_time()
    monkeypatch.setitem(data, "close_pass_summary", home_now.close_pass_summary(close_doc(at)))
    monkeypatch.setitem(data, "explore_html", {**data["explore_html"], "close-passes": "<div></div>"})
    return close_doc(at)


def test_the_close_passes_card_counts_the_passes_still_to_come_by_pair(callbacks, with_close_passes):
    at = forecast_time()
    ahead = [r for r in with_close_passes["records"]
             if datetime.strptime(r["closest_utc"], "%Y-%m-%dT%H:%M:%SZ") >= at]
    sats = [sum(x["object_type"] == "PAYLOAD" for x in (r["a"], r["b"])) for r in ahead]
    home = page(callbacks, "/")
    words = prose(by_id(home, "home-now-close-passes"))
    assert f"Close passes · 5 Dec 2026 {len(ahead)} passes under 1 km still to come" in words
    assert (f"{sats.count(2)} satellite × satellite, {sats.count(1)} with debris or a rocket body, "
            f"{sats.count(0)} debris × debris, in the next 24 hours") in words
    assert "600 m to 3 km" in words and "not a collision prediction" in words
    assert links(by_id(home, "home-now-close-passes")) == ["/events/close-passes"]
    assert by_id(home, "home-events")["props"]["href"] == "/events/close-passes"
    assert "debris" in prose(by_id(home, "home-now"))              # the colour key for the pair types


def test_no_close_passes_card_with_the_dataset_but_without_its_page(callbacks, monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "close_pass_summary", home_now.close_pass_summary(close_doc(forecast_time())))
    monkeypatch.setitem(data, "explore_html", {k: v for k, v in data["explore_html"].items() if k != "close-passes"})
    assert "home-now-close-passes" not in ids(page(callbacks, "/"))


@pytest.mark.parametrize("a,b,kind", [("PAYLOAD", "PAYLOAD", "sat-sat"), ("PAYLOAD", "DEBRIS", "sat-debris"),
                                      ("ROCKET BODY", "PAYLOAD", "sat-debris"), ("DEBRIS", "ROCKET BODY", "debris-debris"),
                                      (None, "DEBRIS", "debris-debris")])
def test_pair_kind(a, b, kind):
    assert home_now.pair_kind(a, b) == kind


@pytest.mark.parametrize("value,day", [("15/11/2026, 12:49:39", "15 Nov 2026"), ("2026-12-05T06:00:00Z", "5 Dec 2026"),
                                       (datetime(2027, 1, 2), "2 Jan 2027"), ("nonsense", None), (None, None)])
def test_day(value, day):
    assert home_now.day(value) == day


def test_close_pass_summary_ignores_unreadable_documents_and_rows():
    assert home_now.close_pass_summary(None) is None
    assert home_now.close_pass_summary({"records": "x"}) is None
    s = home_now.close_pass_summary({"records": [{"closest_utc": "bad"}, {"closest_utc": "2026-12-05T01:00:00+01:00",
                                                                         "a": None, "b": {}}]})
    assert s["passes"] == [(datetime(2026, 12, 5, 0, 0), "debris-debris")] and s["threshold_km"] is None


def test_no_right_now_section_without_any_card(callbacks, monkeypatch, without_close_passes):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "reentry_recent_count", None)
    home = page(callbacks, "/")
    assert "home-now" not in ids(home)


# ---- the globe's points and the kind tiles (owner's feedback, 17 Dec 2026) -----------------------------------------

def objects_records():
    import gzip
    from _support import APP_DATA_DIR
    return json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))["records"]


def test_the_globe_config_carries_the_sky_and_no_point_list(callbacks):
    """Every working satellite the spec selects is drawn alike (owner, 18 Dec 2026): no list of larger points."""
    config = json.loads(by_id(page(callbacks, "/"), "home-globe")["props"]["data-config"])
    assert "notable" not in config and "sample" not in config
    assert config["sky"] == "/static/sky/" and config["lights"].startswith("/static/lights/")


def test_the_hero_figures_are_bold(callbacks):
    """Owner, 18 Dec 2026: the figures stand out, each with its noun."""
    lede = by_id(page(callbacks, "/"), "home-lede")
    bold = [text(n) for n in walk(lede) if isinstance(n, dict) and n.get("type") == "Strong"]
    assert len(bold) == 3 and bold[0].endswith(" objects") and bold[2] == "working satellites", bold
    assert all(re.search(r"\d", b) for b in bold[:2]), bold


def test_the_kind_tiles_open_the_tracker_filtered_to_the_data_groups(callbacks, objects):
    """Owner, 17 Dec 2026 (in place of "Browse all satellites"): picture tiles from the app's own groups. Worked out
    here with pandas: CelesTrak's space stations (flag_space_station), the largest CelesTrak constellation, and GCAT
    mission categories; each count is the working payloads the tracker opens on for the tile's link."""
    from urllib.parse import parse_qsl, urlsplit
    from app.core.state import get_app_data
    w = objects[(objects["object_type"] == "PAYLOAD") & (objects["operational_status"] == "Active")]
    home = page(callbacks, "/")
    tiles = {t["key"]: t for t in get_app_data()["data"]["home_tiles"]}
    # a tile only when the data has its group: the sample has no working space station (no ISS)
    assert ("stations" in tiles) == bool((w["flag_space_station"] == 1).any())
    assert {"constellation", "navigation"} <= set(tiles), tiles.keys()
    for key, t in tiles.items():
        assert by_id(home, f"home-tile-{key}")["props"]["href"] == t["href"]
        query = urlsplit(t["href"]).query
        if key == "stations":
            assert query == "stations=1" and t["working"] == int((w["flag_space_station"] == 1).sum())
        elif key == "constellation":
            sizes = w["satellite_constellation_name"].dropna().value_counts()
            assert t["title"] == sizes.index[0] and t["working"] == int(sizes.iloc[0])
        else:
            labels = {v for k, v in parse_qsl(query) if k == "purpose"}
            assert labels and t["working"] == int(w["mission_category_labels"].map(
                lambda ls: ls is not None and bool(set(ls) & labels)).sum())
        assert t["working"] > 0
    assert "home-browse" not in ids(home)



# ---- the Orbit changes card and the "Follow events" words (owner, 18 Dec 2026; PR #196) ------------------------------
# The card needs the recent-manoeuvres file AND the Orbit changes page (drawn only with SATTRACK_ORBIT_CHANGES=1); its
# figures are counted here from the committed sample file (tests/app_data/history).

def recent_doc():
    import gzip
    from _support import APP_DATA_DIR
    return json.loads(gzip.decompress((APP_DATA_DIR / "history" / "recent_manoeuvres.json.gz").read_bytes()))


@pytest.fixture
def with_orbit_changes(monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "orbit_change_summary", home_now.orbit_change_summary(recent_doc()))
    monkeypatch.setitem(data, "explore_html", {**data["explore_html"], "orbit-changes": "<div></div>"})
    return recent_doc()


def test_the_orbit_changes_card_counts_the_last_7_days(callbacks, with_orbit_changes):
    made = datetime.strptime(with_orbit_changes["generated_at"], "%Y-%m-%dT%H:%M:%SZ")
    week = [r for r in with_orbit_changes["records"]
            if made - timedelta(days=7) <= datetime.strptime(r["window_end"], "%Y-%m-%dT%H:%M:%SZ") <= made]
    assert week, "the sample needs a manoeuvre in its last 7 days"
    home = page(callbacks, "/")
    card = by_id(home, "home-now-orbit-changes")
    words = prose(card)
    assert f"{made.day} {['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][made.month - 1]} {made.year}" in words
    assert f"{len(week)} likely manoeuvres in the last 7 days" in words
    n = len({r["satcat_id"] for r in week})
    assert f"By {n} satellite{'s' if n != 1 else ''}:" in words
    assert "Space-Track" in words and "D-092" in words
    assert links(card) == ["/events/orbit-changes"]
    assert any("st-fp-pic-trail" in (x.get("props", {}).get("className") or "") for x in walk(card))   # the M2 trail
    assert not any(x.get("type") == "Graph" for x in walk(card))
    assert "orbit changes" in prose(by_id(home, "home-door-events")).lower()


def test_no_orbit_changes_card_or_words_without_the_page(callbacks, monkeypatch):
    """The file without the page (the flag off): no card, and the Events door doesn't mention orbit changes."""
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "orbit_change_summary", home_now.orbit_change_summary(recent_doc()))
    monkeypatch.setitem(data, "explore_html", {k: v for k, v in data["explore_html"].items() if k != "orbit-changes"})
    home = page(callbacks, "/")
    assert "home-now-orbit-changes" not in ids(home)
    assert "orbit change" not in prose(by_id(home, "home-ways")).lower()
    assert not [h for h in links(home) if "orbit-changes" in h]


def test_no_orbit_changes_card_without_the_file(callbacks, monkeypatch):
    """The page without the file (nothing published yet): the door names orbit changes, but no card is made up."""
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "orbit_change_summary", None)
    monkeypatch.setitem(data, "explore_html", {**data["explore_html"], "orbit-changes": "<div></div>"})
    home = page(callbacks, "/")
    assert "home-now-orbit-changes" not in ids(home)
    assert "orbit changes" in prose(by_id(home, "home-door-events")).lower()


@pytest.mark.parametrize("close,orbit,words", [
    (True, True, "Re-entries, close passes and orbit changes"), (False, True, "Re-entries and orbit changes"),
    (True, False, "Re-entries and close passes"), (False, False, "What has come down from orbit")])
def test_the_follow_events_words(close, orbit, words):
    from app.layouts.layout_home import events_text
    assert events_text(close, orbit).startswith(words)


def test_orbit_change_summary_ignores_unreadable_documents_and_rows():
    assert home_now.orbit_change_summary(None) is None
    assert home_now.orbit_change_summary({"records": [], "generated_at": "bad"}) is None
    s = home_now.orbit_change_summary({"generated_at": "2026-11-30T23:59:59Z",
                                       "records": [{"window_end": "bad", "satcat_id": 1}, "x",
                                                   {"window_end": "2026-11-29T00:00:00Z", "satcat_id": 2}]})
    assert s["events"] == [(datetime(2026, 11, 29), 2)] and s["run"] == "30 Nov 2026"


# ---- loading speed (D-103 note, 19 Dec 2026) ---------------------------------------------------------------------

def _static_imports(name, seen=None):
    """The ./x.js modules a viewer file imports statically, and theirs, in the order met (read from the files)."""
    from _support import REPO_ROOT
    seen = [] if seen is None else seen
    text = (REPO_ROOT / "static" / "viewer" / name).read_text(encoding="utf-8")
    for found in re.findall(r'^import\s[^;]*?from\s+"\./([\w.]+\.js)";', text, flags=re.M | re.S):
        if found not in seen:
            seen.append(found)
            _static_imports(found, seen)
    return seen


def _preloads(headers, rel="modulepreload"):
    links = ", ".join(headers.get_all("Link"))
    return re.findall(r"<([^>]+)>;\s*rel=" + rel + r"\b([^,]*)", links)


def _hinted(headers):
    return [url for url, _ in _preloads(headers)]


def test_the_home_page_hints_the_globes_modules_and_no_other_page_does(client, callbacks):
    """The home page's response asks the browser to fetch the globe's modules while Dash draws the page: the exact
    home_globe.js URL the loader imports, every module it imports statically, and Cesium's index.js. Not the objects
    dataset (it made return visits slower). Dash serves the same page for every route, so the hints go by path."""
    from app.core.viewer import HOME_GLOBE_IMPORTS
    config = json.loads(by_id(page(callbacks, "/"), "home-globe")["props"]["data-config"])
    response = client.get("/")
    assert response.status_code == 200
    urls = _hinted(response.headers)
    assert list(HOME_GLOBE_IMPORTS) == _static_imports("home_globe.js"), "the hint list follows home_globe.js's imports"
    assert urls == ([config["module"]] + [f"/static/viewer/{m}" for m in _static_imports("home_globe.js")]
                    + [config["cesium"] + "index.js"])
    # the home globe's own dataset, on the exact URL the page fetches, in fetch()'s mode (one download), then its
    # worker and the satellite.js modules the worker imports (the fake vendor holds io.js only, so the graph is the
    # three entry modules), then the first frame's pictures: the city lights and the Earth's first imagery (D-103
    # note, 20 Dec 2026); never the tracker's objects dataset
    others = _preloads(response.headers, "preload")
    # low priority, so they don't hold up the page's own code and the headline (measured 20 Dec 2026)
    assert {re.sub(r"\s", "", p) for _, p in others} == {";as=fetch;crossorigin=anonymous;fetchpriority=low"}
    sat, earth = config["satellite"], config["cesium"] + "Assets/Textures/NaturalEarthII/"
    assert [u for u, _ in others] == [config["data"], config["worker"], sat + "dist/io.js", sat + "dist/propagation.js",
                                      sat + "dist/transforms.js", config["lights"], earth + "tilemapresource.xml",
                                      earth + "0/0/0.jpg", earth + "0/1/0.jpg"]
    assert not any("objects.json" in u for u in urls + [u for u, _ in others])
    for url in urls + [config["data"], config["worker"], sat + "dist/io.js", config["lights"], earth + "0/0/0.jpg"]:
        assert client.get(url).status_code == 200, url   # served (of the vendor files, those the fake vendor has)
    for path in ("/sat_visualisation", "/explore", "/passes", "/faq", "/_dash-layout", "/data/objects.json"):
        assert "Link" not in client.get(path).headers, path


def test_the_globe_fades_in_over_three_tenths_of_a_second_and_starts_without_an_idle_wait():
    """The globe's fade is 0.3 s (was 0.6 s), still none with reduced motion; the loader starts it once the frame with
    its host has painted (two animation frames), with no wait for the load event, an idle moment or a timer."""
    from _support import REPO_ROOT
    css = (REPO_ROOT / "assets" / "06_home.css").read_text(encoding="utf-8")
    rule = re.search(r"^\.st-fp-canvas \{([^}]*)\}", css, flags=re.M).group(1)
    assert re.search(r"transition:\s*opacity\s+\.3s\b", rule), rule
    assert re.search(r"prefers-reduced-motion: reduce\)\s*\{\s*\.st-fp-canvas\s*\{\s*transition:\s*none", css)
    loader = (REPO_ROOT / "assets" / "14_home.js").read_text(encoding="utf-8")
    code = "\n".join(line for line in loader.splitlines() if not line.lstrip().startswith("//"))
    assert "requestIdleCallback" not in code and '"load"' not in code and "setTimeout" not in code
    assert re.search(r"requestAnimationFrame\(function \(\) \{ requestAnimationFrame\(fn\); \}\)", code)


def test_the_globe_is_revealed_once_with_everything_in_and_makes_nothing_in_the_browser():
    """One reveal (owner, 20 Dec 2026: "all at once is still desirable"): home_globe.js shows the globe once, after the
    dots (the worker's first positions), the sky and the city lights; it no longer resamples the lights picture in the
    browser (it ships at 2048 x 1024), and nothing on the home page asks for the tracker's objects dataset."""
    from _support import REPO_ROOT
    viewer = REPO_ROOT / "static" / "viewer"
    code = "\n".join(l for l in (viewer / "home_globe.js").read_text(encoding="utf-8").splitlines()
                     if not l.lstrip().startswith("//"))
    assert code.count('classList.add("is-ready")') == 1
    reveal = code.index('classList.add("is-ready")')
    for step in ("await ready", "await sky", "lightsReady", "tilesLoaded"):
        assert code.index(step) < reveal, step
    for gone in ("resampledLights", "OffscreenCanvas", "convertToBlob", "toBlob(", "readAsDataURL"):
        assert gone not in code, gone
    for name in ("home_globe.js", "home_worker.js"):
        assert "objects.json" not in (viewer / name).read_text(encoding="utf-8"), name
    assert "objects.json" not in (REPO_ROOT / "assets" / "14_home.js").read_text(encoding="utf-8")
    from struct import unpack
    png = (REPO_ROOT / "static" / "lights" / "black-marble-2016-home.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and unpack(">II", png[16:24]) == (2048, 1024)


def test_the_worker_hints_follow_the_vendored_modules_imports(tmp_path):
    """module_graph reads the imports from the files: every module reached, once, in the order met."""
    from app.core.viewer import module_graph
    files = {"dist/a.js": "import { x } from './b.js';\nexport { y } from './sub/c.js';\n",
             "dist/b.js": "export const x = 1;\n", "dist/sub/c.js": "import { x } from '../b.js';\nimport { z } from '../e.js';\nexport const y = x;\n",
             "dist/e.js": "export const z = 2;\n",
             "dist/d.js": "import { y } from './sub/c.js';\n"}
    for rel, body in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(body, encoding="utf-8")
    assert module_graph(tmp_path, ("dist/a.js", "dist/d.js")) == ["dist/a.js", "dist/b.js", "dist/sub/c.js", "dist/e.js",
                                                              "dist/d.js"]
