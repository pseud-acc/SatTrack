"""The front page's stories (owner's picks, rounds 3 to 8, 27 Dec 2026; D-129), through the router callback on the sample
data and called directly with made-up data.

Scope: the page's parts (headline, search box, quick links, the promise, the credits and the conjunction caution); which
stories show, in which section and order, and that each is left out when the data can't fill it; each story's figures,
worked out here from the sample's files with plain pandas; its words (short, figures in bold: owner, 27 Dec 2026); that
every link lands on its own page; what the globe is handed and what the browser is told to fetch first. The drawing, the
layout and the labels on the globe are checked in a browser (tests/e2e/test_home.py).
"""
import json
import re
from datetime import datetime, timedelta

import pytest

from _support import APP_DATA_DIR, REPO_ROOT, forecast_time, launches_time
from app.core import home_now, home_stories
from app.core import launches as launch_list
from tests.app.test_explore_forecasts import latest, soon   # noqa: F401  (fixtures: pandas over the forecasts)
from tests.app.test_pages import by_id, links, page, prose, text, walk

AT = datetime(2026, 12, 27, 14, 0)
MON = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


@pytest.fixture(scope="module")
def objects():
    from _support import objects_sample
    return objects_sample()


@pytest.fixture(scope="module")
def working(objects):
    return objects[objects["operational_status"] == "Active"]


def ids(tree):
    return {n.get("props", {}).get("id") for n in walk(tree)} - {None}


def app_data():
    from app.core.state import get_app_data
    return get_app_data()["data"]


def cls(node):
    return (node.get("props", {}).get("className") or "").split()


def shown(home):
    return [n["props"]["data-story"] for n in walk(home) if "st-gs-story" in cls(n)]


def words(story):
    """What a visitor reads under the heading: the text without the stars that mark the bold figures."""
    return story["text"].replace("**", "")


def sample_doc(name):
    import gzip
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))


# ---- the page ---------------------------------------------------------------------------------------------------------
def test_the_page_is_the_headline_the_globes_stories_and_the_credits(callbacks):
    home = page(callbacks, "/")
    assert text(by_id(home, "home-title")) == "See what’s up there, and what it’s doing."
    assert [n["props"]["id"] for n in home["props"]["children"]] == ["home-globe", "home-sources"]
    assert not [n for n in walk(home) if n.get("type") in ("Graph", "DataTable")]
    promise = by_id(home, "home-promise")
    assert prose(promise) == "Free, open source, and every figure sourced. Download any of the data or use the free API."
    assert links(promise) == ["/about", "/data/api"]


def test_the_search_box_is_the_top_bars_box_with_its_own_ids(callbacks):
    """assets/13_topsearch.js fills #home-search as it fills the top bar's box, from the same search list."""
    box = by_id(page(callbacks, "/"), "home-search")
    assert box["props"]["data-src"] == "/data/search.json"
    assert "st-topsearch" in box["props"]["className"].split()
    js = (__import__("_support").REPO_ROOT / "assets" / "13_topsearch.js").read_text(encoding="utf-8")
    assert '["top-search", "home-search"]' in js and 'input.id = pre + "-input"' in js


def test_quick_links_are_only_objects_and_groups_the_sample_holds(callbacks, objects):
    """Four well-known things to try, under the search box."""
    chips = by_id(page(callbacks, "/"), "home-quick")
    assert text(by_id(chips, "home-quick-label")) == "Try"
    hrefs = [h for h in links(chips)]
    present = set(objects["satcat_id"])
    expect = [f"/sat_visualisation#v=1&sat={i}" for i in (25544, 20580, 48274) if i in present]
    working = objects[(objects["object_type"] == "PAYLOAD") & (objects["operational_status"] == "Active")]
    if "Starlink" in set(working["satellite_constellation_name"].dropna()):
        expect.append("/sat_visualisation?constellation=Starlink")
    assert hrefs == expect and expect


def test_credits_carry_every_publisher_and_the_conjunction_caution(callbacks):
    """The caution in view, every credit behind the ⓘ (owner, 24 Dec 2026: "visible citation blocks are clunky")."""
    home = page(callbacks, "/")
    caution = by_id(home, "home-caution")
    assert prose(caution).startswith("Public element sets must not be used for conjunction (collision) assessment.")
    button, pop = by_id(home, "home-src-info"), by_id(home, "home-src-pop")
    assert button["type"] == "Button" and button["props"]["aria-controls"] == "home-src-pop"
    assert button["props"]["aria-expanded"] == "false" and button["props"]["aria-label"] == "Sources and credits"
    assert pop["props"]["hidden"] is True
    words = prose(pop)
    for credit in ("USSPACECOM via Space-Track.org", "GCAT (J. McDowell, planet4589.org), CC BY 4.0",
                   "Constellation groups: CelesTrak (Dr T.S. Kelso)", "Upcoming launches: Launch Library 2 (The Space Devs)",
                   "SatNOGS DB, CC BY-SA 4.0", "Natural Earth", "Deep Star Maps 2020", "AGPL-3.0"):
        assert credit in words, credit
    assert links(pop) == ["/sources"]


def test_the_top_bars_search_is_hidden_on_the_home_page_only():
    """One search box on the home page (owner, 24 Dec 2026); every other page keeps the top bar's (tests/e2e checks
    both in the browser)."""
    from _support import REPO_ROOT
    css = (REPO_ROOT / "assets" / "04_shell.css").read_text(encoding="utf-8")
    assert "body:has(#home-search) #top-search { display: none !important; }" in css


# ---- the stories on the page --------------------------------------------------------------------------------------------
def test_the_stories_run_in_their_four_sections_and_each_has_its_button_in_the_row(callbacks):
    home = page(callbacks, "/")
    keys = shown(home)
    order = ["now", "fleets", "launch", "near", "down", "you", "radio", "past"]
    assert keys == [k for k in order if k in keys] and {"now", "fleets", "past", "down"} <= set(keys), keys
    row = [n["props"]["data-story"] for n in walk(home) if "st-gs-pick" in cls(n)]
    assert row == keys, "one button a story, in the same order"
    heads = [text(n) for n in walk(home) if n.get("type") == "H3"]
    tabs = [text(n) for n in walk(home) if "st-gs-tab" in cls(n)]
    assert heads == tabs == [name for key, name in (("now", "Right now"), ("next", "Coming up"), ("you", "Near you"), ("past", "So far"))
                             if any(n["props"].get("data-section") == key for n in walk(home) if "st-gs-story" in cls(n))]
    pressed = [n["props"]["data-story"] for n in walk(home) if "st-gs-pick" in cls(n) and n["props"]["aria-pressed"] == "true"]
    assert pressed == ["now"]


def test_the_first_story_counts_what_is_up_there_and_the_parts_add_up(callbacks, objects, working):
    """Owner, 27 Dec 2026: "a breakdown of working satellites vs. inactive vs. junk", in a sentence, the numbers bold."""
    story = by_id(page(callbacks, "/"), "home-story-now")
    dead = objects[(objects["object_type"] == "PAYLOAD") & (objects["operational_status"] != "Active")]
    rest = len(objects) - len(working) - len(dead)
    assert text(next(n for n in walk(story) if n.get("type") == "H2")) == f"There are {len(objects):,} objects above us right now"
    assert [text(n) for n in walk(story) if n.get("type") == "Strong"] == [f"{n:,}" for n in (len(working), len(dead), rest)]
    assert f"{len(working):,} working satellites. The rest are {len(dead):,} dead ones and {rest:,} pieces of junk" in prose(story)
    assert by_id(story, "home-story-now-go")["props"]["href"] == "/sat_visualisation"


def test_every_story_is_short_and_no_mark_up_shows(callbacks):
    """Owner, 27 Dec 2026: "Dont overload the stories with text"."""
    home = page(callbacks, "/")
    for story in (n for n in walk(home) if "st-gs-story" in cls(n)):
        for p in (n for n in walk(story) if n.get("type") == "P" and "st-gs-name" not in cls(n)):
            assert 5 <= len(prose(p).split()) <= 36, prose(p)
    assert "**" not in json.dumps(home)


LANDS = {"/in-orbit/growth": "Everything put in orbit since 1957", "/re-entries/soon": "Next to fall",
         "/in-orbit/close-passes": "close passes in", "/launches/upcoming": "A rocket sets off for orbit"}
SERVED = ("/fleets", "/radio")   # server-written pages, not the router's
PTITLE = re.compile(r'<h1 class="[^"]*\bx-ptitle\b[^"]*"[^>]*>(.*?)</h1>', re.S)


def landing_heading(client, callbacks, href):
    """The first page heading (class x-ptitle) at `href`, as the browser shows it: the router's page, or the fragment it
    fetches into the page (data-st-fragment, assets/09_explore.js)."""
    tree = page(callbacks, href)
    host = next((n for n in walk(tree) if "data-st-fragment" in n.get("props", {})), None)
    if host is None:
        heads = [n for n in walk(tree) if "x-ptitle" in (n.get("props", {}).get("className") or "").split()]
        assert heads, f"{href}: no page heading (the home page?)"
        return prose(heads[0]["props"]["children"])
    resp = client.get(host["props"]["data-st-fragment"])
    assert resp.status_code == 200, href
    m = PTITLE.search(resp.get_data(as_text=True))
    assert m, f"{href}: no page heading in {host['props']['data-st-fragment']}"
    return re.sub(r"<[^>]+>", "", m.group(1))


def test_every_story_link_lands_on_its_own_page(client, callbacks):
    home = page(callbacks, "/")
    hrefs = {n["props"]["href"] for n in walk(home) if "st-gs-go" in cls(n)}
    for href in sorted(hrefs - {"/sat_visualisation", "/passes"}):   # those two draw their own pages (tests/e2e)
        if href in SERVED:
            html = client.get(href).get_data(as_text=True)
            assert ('id="page-fleets"' if href == "/fleets" else "x-ptitle") in html, href   # Fleets opens on its finding
        else:
            assert LANDS[href] in landing_heading(client, callbacks, href), href


def test_a_story_the_data_cannot_fill_is_left_out_and_so_is_an_empty_section(callbacks, monkeypatch):
    data = app_data()
    for key in ("home_figures", "home_fleets", "forecasts", "home_closest", "launches", "radio"):
        monkeypatch.setitem(data, key, None)
    monkeypatch.setitem(data, "home_has_iss", False)
    home = page(callbacks, "/")
    assert shown(home) == ["past"]
    assert [text(n) for n in walk(home) if n.get("type") == "H3"] == ["So far"]


def test_a_story_that_breaks_never_takes_the_page_down(monkeypatch, capsys):
    monkeypatch.setattr(home_stories, "STORIES", (home_stories.past_story, lambda d, at: d["missing"]))
    assert [s["key"] for s in home_stories.stories({}, AT)] == ["past"]
    assert "left out" in capsys.readouterr().out


# ---- fleets -------------------------------------------------------------------------------------------------------------
def sat(i, node, motion=13.15, fleet="OneWeb", **kw):
    return {"satcat_id": i, "ra_of_asc_node": node, "mean_motion": motion, "operational_status": "Active",
            "satellite_constellation_name": fleet, **kw}


def test_lanes_part_where_neighbours_are_far_apart_and_join_round_the_circle():
    rows = [sat(i, node) for i, node in enumerate([359, 0.5, 2, 30, 31, 32, 60, 61.5, 63, 120, 121])]
    rows += [sat(90 + k, 31.5, motion=15.2) for k in range(3)]                 # still climbing: in no lane
    got = home_stories.lanes(rows, 5.0)
    assert sorted(map(sorted, got)) == [[0, 1, 2], [3, 4, 5], [6, 7, 8]]       # the pair at 120 is too few for a lane
    assert home_stories.lanes([], 5.0) == []


def test_the_fleets_words_follow_the_pattern_the_data_shows():
    planes = [sat(100 * k + j, 30 * k + j * 0.2) for k in range(12) for j in range(4)]
    gps = [sat(9000 + k, 60 * k, motion=2.0056, fleet=None, satellite_system_names=["GPS"]) for k in range(6)]
    star = [sat(20000 + k, k * 5 % 360, motion=15.2, fleet="Starlink") for k in range(80)]
    one, two, three = home_stories.fleet_figures(planes + gps + star)
    assert (one["name"], one["count"], one["lanes"], len(one["paths"])) == ("OneWeb", 48, 12, 12)
    height = (398600.4418 / (13.15 * 2 * 3.141592653589793 / 86400) ** 2) ** (1 / 3) - 6378.137
    assert home_stories.fleet_words(one) == (f"All of the **48** working OneWeb satellites keep to these **12** lanes, about "
                                             f"**{round(height, -2):,.0f} km** up. Now try another.")
    assert two["name"] == "Starlink" and two["paths"] == [] and "dense shell" in home_stories.fleet_words(two)
    assert three["name"] == "GPS" and len(three["paths"]) == 6 and "20,200 km" in home_stories.fleet_words(three)
    scattered = home_stories.fleet_figures([sat(i, i * 40 % 360) for i in range(9)])[0]   # no lanes any more: none claimed
    assert scattered["lanes"] == 0 and "lanes" not in home_stories.fleet_words(scattered)


# ---- coming up ----------------------------------------------------------------------------------------------------------
def launches(**kw):
    from app.core.launches import Launches
    rec = {"ll2_launch_id": "a", "ll2_net": "2026-12-28T09:44:00", "ll2_net_precision": "MIN", "ll2_status_code": "Go",
           "ll2_rocket_full_name": "Vega-C", "ll2_mission_name": "IRIDE 1", "flag_payload_announced": 1, "flag_date_confirmed": 1,
           "ll2_location_name": "Guiana Space Centre, French Guiana", "ll2_country_name": "French Guiana",
           "ll2_pad_latitude": 5.236, "ll2_pad_longitude": -52.775, "fetched_at": "2026-12-27T12:00:00", **kw}
    return {"launches": Launches({"records": [rec]})}


def test_the_next_launch_says_what_when_and_where_and_marks_the_pad():
    s = home_stories.launch_story(launches(), AT)
    left = launch_list.left_words(datetime(2026, 12, 28, 9, 44) - AT)
    assert s["heading"] == f"The next rocket leaves in {left}" and s["fact"] == f"In {left}"
    assert words(s) == ("Vega-C is due to lift off from Guiana Space Centre in French Guiana at 09:44 UTC on 28 December, carrying "
                        "IRIDE 1. Launches often slip, so check back.")
    assert s["count"] == {"net": "2026-12-28T09:44:00Z", "lead": "The next rocket leaves in ", "about": False, "passed": False}
    assert s["globe"]["site"] == {"lat": 5.236, "lon": -52.775} and s["globe"]["label"] == "Guiana Space Centre"
    assert s["go"] == "See upcoming launches" and s["href"] == "/launches/upcoming"


@pytest.mark.parametrize("change,said", [
    ({"ll2_net_precision": "DAY"}, "Vega-C leaves from Guiana Space Centre in French Guiana, time not set, carrying IRIDE 1."),
    ({"ll2_net": "2026-12-27T20:00:00"}, "at 20:00 UTC today, carrying"),
    ({"ll2_status_code": "TBC", "flag_date_confirmed": 0}, "The date isn’t confirmed yet, so check back."),
    ({"flag_payload_announced": 0}, "on 28 December. Launches")])
def test_the_next_launch_says_only_what_is_known(change, said):
    assert said in words(home_stories.launch_story(launches(**change), AT))


@pytest.mark.parametrize("left,said", [
    (timedelta(days=4, hours=2, minutes=59), "4 days 2 h"), (timedelta(days=1), "1 day 0 h"), (timedelta(hours=3, minutes=12), "3 h 12 min"),
    (timedelta(minutes=12, seconds=34), "12 min 34 s"), (timedelta(seconds=1), "0 min 1 s"), (timedelta(0), ""), (timedelta(hours=-1), "")])
def test_the_time_left_in_words(left, said):
    assert launch_list.left_words(left) == said


def test_the_countdown_never_claims_more_than_is_known():
    def story(**kw):
        return home_stories.launch_story(launches(**kw), AT)
    day = story(ll2_net_precision="DAY")
    assert day["heading"] == "The next rocket is due on 28 December" and day["fact"] == "28 Dec" and "count" not in day   # nothing counts down
    hour = story(ll2_net_precision="HR")
    assert hour["heading"].startswith("The next rocket leaves in about ") and hour["count"]["about"]
    assert launch_list.left_words(timedelta(minutes=12, seconds=34), seconds=False) == "12 min"
    assert story(ll2_status_code="TBC", flag_date_confirmed=0)["heading"].startswith("The next rocket is due in ")
    gone = story(ll2_net=f"{AT - timedelta(minutes=4):%Y-%m-%dT%H:%M:%S}")
    assert gone["heading"] == "Lift-off time has passed" and gone["fact"] == "Time has passed" and gone["count"]["passed"]
    assert "was due to lift off" in gone["after"] and "We don’t yet know if it left." in gone["after"]


def test_without_a_pad_position_the_launch_is_told_with_no_mark_on_the_globe():
    """Files written before the export carried the pad's place (27 Dec 2026) have neither field."""
    for change in ({"ll2_pad_latitude": None}, {"ll2_pad_longitude": None}):
        assert "site" not in home_stories.launch_story(launches(**change), AT)["globe"]
    assert home_stories.launch_story({"launches": None}, AT) is None
    assert home_stories.launch_story(launches(ll2_net="2026-12-27T13:00:00"), AT) is None   # nothing still to come


def test_the_samples_next_launch_is_the_soonest_and_carries_its_pad():
    from app.core.launches import Launches
    doc, at = sample_doc("launches_upcoming"), launches_time()
    first = min((r for r in doc["records"] if r["ll2_net"] >= at.isoformat()), key=lambda r: r["ll2_net"])
    s = home_stories.launch_story({"launches": Launches(doc)}, at)
    assert first["ll2_rocket_full_name"] in s["text"]
    assert s["globe"]["site"] == {"lat": first["ll2_pad_latitude"], "lon": first["ll2_pad_longitude"]} == {"lat": 34.632, "lon": -120.611}


def near(hours, miss, a="PAYLOAD", b="DEBRIS", wide=8.2):
    def one(kind, name):
        return {"satcat_id": 1, "object_name": name, "object_type": kind, "operational_status": "Active" if kind == "PAYLOAD" else "Inactive",
                "height_km": 793.2, "position_ecef_km": [7000, 0, 0], "velocity_ecef_km_s": [0, 7.5, 0]}
    return {"closest_utc": (AT + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ"), "miss_km": miss, "distance_max_p95_km": wide,
            "a": one(a, "IRIDIUM 157" if a == "PAYLOAD" else "COSMOS 2251 DEB"), "b": one(b, "COSMOS 2251 DEB" if b == "DEBRIS" else "CZ-4B R/B")}


def told(records, at=AT):
    return home_stories.near_story({"explore_html": {"close-passes": "x"}, "home_closest": home_stories.closest_ahead({"records": records})}, at)


def test_the_closest_pass_is_the_closest_still_to_come():
    records = [near(-1, 0.01), near(3, 0.4), near(1, 0.5), near(2, 0.034), near(5, 0.9), {"closest_utc": "bad"}, near(6, None)]
    kept = home_stories.closest_ahead({"records": records})
    for h in range(-2, 6):   # at every hour, as a plain search over every pass finds it
        at = AT + timedelta(hours=h, minutes=1)
        ahead = [r for r in records if r.get("miss_km") is not None and AT + timedelta(hours=-1) <= home_now.utc(r["closest_utc"]) and home_now.utc(r["closest_utc"]) >= at]
        got = next((r for t, r in kept if t >= at), None)
        assert got == min(ahead, key=lambda r: r["miss_km"], default=None), h
    s = told(records)
    assert words(s) == ("The working satellite IRIDIUM 157 and a piece of debris from COSMOS 2251 are predicted to pass 34 metres "
                        "apart at 16:00 UTC today. The real gap could be up to 8 km.")
    assert s["globe"]["label"] == "Predicted 34 metres apart" and len(s["globe"]["pass"]) == 2


def test_the_closest_pass_puts_the_debris_second_and_claims_no_spread_it_lacks():
    s = told([near(26, 0.2, a="DEBRIS", b="ROCKET BODY", wide=None)])
    assert words(s) == ("The spent rocket stage CZ-4B R/B and a piece of debris from COSMOS 2251 are predicted to pass 200 metres "
                        "apart at 16:00 UTC tomorrow.")
    assert s["go"] == "See the close passes"
    assert told([near(-1, 0.2)]) is None and home_stories.near_story({"home_closest": [], "explore_html": {}}, AT) is None
    assert home_stories.closest_ahead(None) == [] and home_stories.closest_ahead({"records": "x"}) == []


def test_the_re_entry_story_is_the_first_forecast_still_ahead(callbacks, soon):
    at = forecast_time()
    s = home_stories.down_story(app_data(), at)
    ahead = soon[soon["due"] >= at] if hasattr(soon, "columns") and "due" in soon.columns else None
    if ahead is not None and len(ahead):
        assert s["globe"]["satcat_id"] == int(ahead.sort_values("due").iloc[0]["satcat_id"])
    assert s["fact"] == f"{len(soon)} forecast{'s' if len(soon) != 1 else ''}" and s["heading"].endswith("is due to fall back to Earth")


def forecast(sid, name, due, window=60):
    return {"satcat_id": sid, "tip_message_id": sid, "message_epoch": (AT - timedelta(days=1)).isoformat(),
            "predicted_decay_epoch": due.isoformat(), "decay_window_minutes": window, "object_name": name,
            "object_type": "PAYLOAD", "flag_latest_message": 1}


@pytest.mark.parametrize("window,said", [
    (1320, "±22 hours. That’s about 29 trips round the Earth, so nobody can say where yet."),   # 2 x 1320 / 90
    (40, "±40 minutes."), (0, "on 28 December.")])
def test_the_re_entry_story_says_how_sure_the_forecast_is(window, said):
    from app.core.explore_forecasts import Forecasts
    data = {"forecasts": Forecasts({"records": [forecast(1, "PAST", AT - timedelta(minutes=10), 120),
                                                forecast(2, "STARLINK-31271", AT + timedelta(hours=20), window)]}),
            "explore_html": {"reentries": "x"}}
    s = home_stories.down_story(data, AT)
    assert s["heading"].startswith("Starlink-31271") and words(s).startswith("Expected at about 10:00 UTC on 28 December")
    assert words(s).endswith(said), words(s)
    assert home_stories.down_story({**data, "explore_html": {}}, AT) is None


# ---- near you, so far ---------------------------------------------------------------------------------------------------
def test_near_you_and_so_far():
    you = home_stories.you_story({"home_has_iss": True}, AT)
    assert you["heading"].endswith("?") and you["href"] == "/passes" and you["globe"]["satcat_id"] == 25544
    radio = home_stories.radio_story({"radio": type("R", (), {"amateur": range(337)})()}, AT)
    assert "**337** of them" in radio["text"] and radio["href"] == "/radio"
    past = home_stories.past_story({"lifecycle_figures": {"first_year": 1957, "came_down": 35952}}, AT)
    assert "Another **35,952** have already come down." in past["text"] and past["fact"] == "69 years"
    assert "come down" not in home_stories.past_story({}, AT)["text"]


def test_so_far_counts_what_came_down_as_the_lifecycle_summary_does(callbacks):
    import pandas as pd
    df = pd.DataFrame(sample_doc("history_summary")["records"])
    down = int(df.loc[df["orbit_end_kind"] == "came_down_to_earth", "object_count"].sum())
    assert f"Another {down:,} have already come down." in prose(by_id(page(callbacks, "/"), "home-story-past"))


# ---- the globe's files --------------------------------------------------------------------------------------------------
def test_the_globe_is_handed_its_own_dataset_the_sky_and_every_storys_scene(callbacks):
    home = page(callbacks, "/")
    config = json.loads(by_id(home, "home-globe")["props"]["data-config"])
    version = app_data()["dataset_versions"]["home_globe"]
    assert re.fullmatch(r"[0-9a-f]{16}", version) and config["data"] == f"/data/home_globe.json?v={version}"
    assert "objects.json" not in json.dumps(config) and "cesium" not in config
    for key in ("module", "worker", "satellite", "earth", "ice", "lights", "sky"):
        assert config[key].startswith("/static/"), key
    assert list(config["stories"]) == sorted(shown(home))
    canvas = next(n for n in walk(home) if "st-gs-globe" in cls(n))
    assert canvas["props"]["role"] == "img" and "Live globe" in canvas["props"]["aria-label"]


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


def test_the_home_page_hints_the_globes_files_and_no_other_page_does(client, callbacks):
    """The response asks the browser to fetch the globe's modules, dataset, worker and pictures while Dash draws the page,
    each on the exact URL the page asks for, so nothing is downloaded twice; never the tracker's objects dataset."""
    from app.core.viewer import HOME_GLOBE_IMPORTS
    config = json.loads(by_id(page(callbacks, "/"), "home-globe")["props"]["data-config"])
    headers = client.get("/").headers
    assert list(HOME_GLOBE_IMPORTS) == _static_imports("home_stories.js"), "the hint list follows the file's imports"
    assert [u for u, _ in _preloads(headers)] == [config["module"]] + [f"/static/viewer/{m}" for m in HOME_GLOBE_IMPORTS]
    others = [(u, re.sub(r"\s", "", p)) for u, p in _preloads(headers, "preload")]
    satellite = config["satellite"]
    fetches = [config["data"], config["worker"]] + [f"{satellite}dist/{m}.js" for m in ("io", "propagation")]
    assert others == ([(u, ";as=fetch;crossorigin=anonymous;fetchpriority=low") for u in fetches]
                      + [(u, ";as=image;fetchpriority=low") for u in (config["earth"], config["ice"], config["lights"])])
    for url in [config["module"], config["data"], config["worker"], config["earth"], config["ice"], config["lights"], satellite + "dist/io.js",
                *(f"{config['sky']}{s}/{f}.jpg" for s in ("nasa-1k", "nasa-2k") for f in ("px", "mx", "py", "my", "pz", "mz")),
                config["sky"] + "moon.jpg"]:
        assert client.get(url).status_code == 200, url
    for path in ("/sat_visualisation", "/in-orbit/growth", "/passes", "/faq", "/_dash-layout", "/data/objects.json"):
        assert "Link" not in client.get(path).headers, path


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


# ---- the shared figures (app/core/home_now.py) --------------------------------------------------------------------------
def test_lifecycle_figures_from_a_missing_or_empty_dataset():
    assert home_now.lifecycle_figures(None) is None and home_now.lifecycle_figures([]) is None


@pytest.mark.parametrize("share,words", [(None, None), (0, None), (0.6, "more than half"), (0.5, "half"),
                                         (0.45, "half"), (1 / 3, "1 in 3"), (0.077, "1 in 13"), (0.05, "1 in 20"),
                                         (0.04, None)])
def test_one_in(share, words):
    assert home_now.one_in(share) == words


def test_close_pass_summary_ignores_unreadable_documents_and_rows():
    assert home_now.close_pass_summary(None) is None
    assert home_now.close_pass_summary({"records": "x"}) is None
    s = home_now.close_pass_summary({"records": [{"closest_utc": "bad"}, "x", {"closest_utc": "2026-12-05T01:00:00+01:00",
                                                                              "miss_km": "?"}]})
    assert s == {"passes": [(datetime(2026, 12, 5, 0, 0), None)], "threshold_km": None, "window_end": None,
                 "window_hours": None}
    # the window's length (the Events page's Close passes card, D-112) only when it is a positive number
    assert home_now.close_pass_summary({"records": [], "window_hours": 24})["window_hours"] == 24
    assert home_now.close_pass_summary({"records": [], "window_hours": "24"})["window_hours"] is None
    assert home_now.close_pass_summary({"records": [], "window_hours": 0})["window_hours"] is None


@pytest.mark.parametrize("value,day", [("15/11/2026, 12:49:39", "15 Nov 2026"), ("2026-12-05T06:00:00Z", "5 Dec 2026"),
                                       (datetime(2027, 1, 2), "2 Jan 2027"), ("nonsense", None), (None, None)])
def test_day(value, day):
    assert home_now.day(value) == day


def test_orbit_change_summary_ignores_unreadable_documents_and_rows():
    assert home_now.orbit_change_summary(None) is None
    assert home_now.orbit_change_summary({"records": [], "generated_at": "bad"}) is None
    s = home_now.orbit_change_summary({"generated_at": "2026-11-30T23:59:59Z",
                                       "records": [{"window_end": "bad", "satcat_id": 1}, "x",
                                                   {"window_end": "2026-11-29T00:00:00Z", "satcat_id": 2}]})
    assert s["events"] == [(datetime(2026, 11, 29), 2)] and s["run"] == "30 Nov 2026"


def test_home_figures_count_working_dead_and_starlink_and_leave_out_what_is_not_there():
    rows = [{"object_type": "PAYLOAD", "operational_status": "Active", "satellite_constellation_name": "Starlink"},
            {"object_type": "PAYLOAD", "operational_status": "Inactive"}, {"object_type": "DEBRIS", "operational_status": "Inactive"},
            {"object_type": "UNKNOWN"}]
    assert home_now.home_figures(rows) == {"tracked": 4, "working": 1, "dead": 1, "starlink_share": 0.25}
    assert home_now.home_figures([]) == {"tracked": None, "working": None, "dead": None, "starlink_share": None}
