"""The home page: the front-page refresh (owner's pick B · Balanced, split hero L1, 17 Dec 2026; D-103) and "The
story in numbers" (owner's pick W1, 20 Dec 2026), through the router callback, on the sample data.

Home pick B of the minimalist redesign (D-121, 24 Dec 2026): the hero with the search and one button, then one row of
four linked figures (Now, Next: coming down, Next: close passes, History) in place of the story cards.

Scope: the hero's figures are the sample's own, worked out here with plain pandas; the search box and one button (the
old Jump to links are the search's first suggestions: tests/app/test_top_bar.py) and the globe's host; the row's
figures, worked out here from the sample's files (history_summary, objects, the forecasts through test_explore_forecasts.py's pandas fixtures, the close
passes) and each "left out when the data can't give it" case; the credits and the conjunction caution. The globe's
drawing and the cards' layout are checked in a browser (tests/e2e/test_home.py).
"""
import json
import re
from datetime import datetime, timedelta

import pytest

from _support import forecast_time
from app.core import home_now
from tests.app.test_explore_forecasts import latest, soon   # noqa: F401  (fixtures: pandas over the forecasts)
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
    # two buttons, the tracker first ("See today's events" back as on the live site: owner, 24 Dec 2026)
    buttons = [n for n in walk(by_id(home, "home-hero")) if "btn" in (n.get("props", {}).get("className") or "").split()]
    assert [b["props"]["id"] for b in buttons] == ["get-started-button", "home-events"]
    assert "btn-primary" in buttons[0]["props"]["className"] and "btn-outline-light" in buttons[1]["props"]["className"]
    assert by_id(home, "home-events")["props"]["href"] == "/events"


def test_without_close_passes_the_row_has_no_close_pass_figure(callbacks, without_close_passes):
    assert "home-fig-close" not in ids(page(callbacks, "/"))


def test_the_search_box_is_the_top_bars_box_with_its_own_ids(callbacks):
    """assets/13_topsearch.js fills #home-search as it fills the top bar's box, from the same search list."""
    box = by_id(page(callbacks, "/"), "home-search")
    assert box["props"]["data-src"] == "/data/search.json"
    assert "st-topsearch" in box["props"]["className"].split()
    js = (__import__("_support").REPO_ROOT / "assets" / "13_topsearch.js").read_text(encoding="utf-8")
    assert '["top-search", "home-search"]' in js and 'input.id = pre + "-input"' in js


def test_quick_links_are_only_objects_and_groups_the_sample_holds(callbacks, objects):
    """The Jump to row, back as on the live site (owner, 24 Dec 2026: "Retain the 'Jump to' options")."""
    chips = by_id(page(callbacks, "/"), "home-quick")
    assert text(by_id(chips, "home-quick-label")) == "Jump to"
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
                   "Constellation groups: CelesTrak (Dr T.S. Kelso)", "AGPL-3.0"):
        assert credit in words, credit
    assert links(pop) == ["/sources"]
    assert "Updated" not in prose(home) or "Updated" not in prose(by_id(home, "home-story"))


def test_the_top_bars_search_is_hidden_on_the_home_page_only():
    """One search box on the home page (owner, 24 Dec 2026); every other page keeps the top bar's (tests/e2e checks
    both in the browser)."""
    from _support import REPO_ROOT
    css = (REPO_ROOT / "assets" / "04_shell.css").read_text(encoding="utf-8")
    assert "body:has(#home-search) #top-search { display: none !important; }" in css


def test_no_bar_chart_and_no_plotly_figure_on_the_home_page(callbacks):
    home = page(callbacks, "/")
    assert not [n for n in walk(home) if n.get("type") in ("Graph", "DataTable")]


# ---- "The story in numbers": History, Now and Next (owner's pick W1, 20 Dec 2026) ----------------------------------
# Every expected figure is worked out here from the sample's files with plain pandas and json (tests/app_data), never
# with the app's helpers; then each "left out when the data can't give it" case.

MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def sample_doc(name):
    import gzip
    from _support import APP_DATA_DIR
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))


@pytest.fixture(scope="module")
def lifecycle():
    """The History card's figures from history_summary, with pandas: every object, the payloads (type P), the objects
    whose orbit ended by coming down, Starlink's share of the payloads and the first launch year."""
    import pandas as pd
    df = pd.DataFrame(sample_doc("history_summary")["records"])
    pay = df[df["sat_type_class"] == "P"]
    star = sum(c["object_count"] for cs in pay["constellation_object_counts"] for c in cs
               if c["celestrak_constellation_name"] == "Starlink")
    return {"catalogued": int(df["object_count"].sum()), "payloads": int(pay["object_count"].sum()),
            "came_down": int(df.loc[df["orbit_end_kind"] == "came_down_to_earth", "object_count"].sum()),
            "starlink": star / int(pay["object_count"].sum()), "first_year": int(df["first_launch_date"].min()[:4])}


@pytest.fixture(scope="module")
def close_passes():
    """The sample's close passes still to come at the frozen clock, and the end of its screened window."""
    doc = sample_doc("close_passes")
    at = forecast_time()
    when = lambda s: datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
    ahead = [r for r in doc["records"] if when(r["closest_utc"]) >= at]
    end = when(doc["window_start"]) + timedelta(hours=doc["window_hours"])
    return {"ahead": ahead, "threshold_km": doc["threshold_km"], "end": end}


def card(callbacks, key):
    return by_id(page(callbacks, "/"), f"home-story-{key}")


def card_parts(c):
    """(tense, figure, label, line or None, the figure's link, the foot link's words, the foot link) of one card."""
    head = next(n for n in walk(c) if "st-fp-shead" in (n.get("props", {}).get("className") or ""))
    tense = next(n for n in walk(c) if (n.get("props", {}).get("className") or "") == "st-fp-tense")
    say = next((n for n in walk(c) if (n.get("props", {}).get("className") or "") == "st-fp-say"), None)
    go = by_id(c, f"{c['props']['id']}-go")
    big, label = head["props"]["children"]
    return (prose(tense).split()[0], text(big), text(label), " ".join(prose(say).split()) if say else None,
            head["props"]["href"], prose(go).replace(" →", ""), go["props"]["href"])


def test_three_story_cards_in_time_order_and_nothing_else_below_but_the_credits(callbacks):
    """Owner's pick home1 A (24 Dec 2026): History, Now, Next, each a picture, one figure, one line and one link at the
    foot; no small figures and no big buttons in the cards."""
    home = page(callbacks, "/")
    section = by_id(home, "home-story")
    cards = [n["props"]["id"] for n in walk(section) if n.get("type") == "Article"]
    assert cards == ["home-story-history", "home-story-now", "home-story-next"]
    assert [n["props"]["id"] for n in home["props"]["children"]] == ["home-hero", "home-story", "home-sources"]
    assert text(next(n for n in walk(section) if n.get("type") == "H2")) == "The story in numbers"
    for cid in cards:
        c = by_id(section, cid)
        anchors = [n["props"]["id"] for n in walk(c) if n.get("type") in ("A", "Link")]
        assert anchors == [f"{cid}-figure", f"{cid}-go"], anchors          # the figure, and one link at the foot
        classes = " ".join(n.get("props", {}).get("className") or "" for n in walk(c))
        assert "btn" not in classes.split() and "st-fp-row" not in classes.split()
        assert any(f"st-fp-art-{a}" in classes for a in ("launch", "orbit", "reentry", "passes"))   # its picture
    assert "home-figures" not in ids(home) and "home-fig-now" not in ids(home)


def test_history_reads_the_lifecycle_summary(callbacks, lifecycle):
    share = lifecycle["came_down"] / lifecycle["catalogued"]
    assert 0.45 <= share <= 0.55, "the sample's share is about half: the line says so"
    assert card_parts(card(callbacks, "history")) == (
        "History", f"{lifecycle['catalogued']:,}", "objects catalogued since Sputnik 1",
        "Half of them have already come back down.", "/explore", "Explore the history", "/explore")


def test_now_reads_the_objects_dataset_and_leads_to_fleets(callbacks, objects):
    tense, figure, label, say, href, go, go_href = card_parts(card(callbacks, "now"))
    assert (tense, figure, label, href) == ("Now", f"{len(objects):,}", "objects in orbit right now", "/sat_visualisation")
    assert (go, go_href) == ("See who owns them", "/fleets")       # owner's pick home1-nowlink: fleets
    assert say is None or re.fullmatch(r"(1 in \d+ of them is a Starlink|(More than half|Half) of them are Starlinks)\.",
                                       say[0].upper() + say[1:]), say


def expected_when(t, at):
    days = (t.date() - at.date()).days
    if days == 0:
        return t.strftime("%H:%M UTC")
    if 0 < days < 7:
        return t.strftime("%a %H:%M UTC")
    return f"{t.day} {MON[t.month - 1]}, {t.strftime('%H:%M')} UTC"


def expected_countdown(t, at):
    """The countdown's rules, written out: under an hour in minutes (1 to 59), under 48 hours in hours (1 to 47), else
    in days (at least 2), each rounded to the nearest unit."""
    minutes = (t - at).total_seconds() / 60
    if minutes < 60:
        return f"in {min(59, max(1, int(minutes + 0.5)))} min"
    if minutes < 48 * 60:
        return f"in {min(47, int(minutes / 60 + 0.5))} h"
    return f"in {max(2, int(minutes / 1440 + 0.5))} days"


def test_next_counts_the_forecasts_and_its_line_the_close_passes_of_the_next_day(callbacks, soon):
    """Owner's pick home1-next: one figure, the forecasts; the line names the close passes due in the next 24 hours."""
    at = forecast_time()
    doc = sample_doc("close_passes")
    when = lambda v: datetime.strptime(v[:19], "%Y-%m-%dT%H:%M:%S")
    pairs = sum(1 for r in doc["records"] if at <= when(r["closest_utc"]) < at + timedelta(hours=24))
    line = (f"{pairs:,} pair{' will' if pairs == 1 else 's will'} pass within 1 km of each other in the next 24 hours."
            if pairs else None)   # none: no line, never "0 pairs" (owner, 24 Dec 2026)
    assert card_parts(card(callbacks, "next")) == (
        "Next", f"{len(soon)}", "objects forecast to come down soon", line,
        "/events/reentries/soon", "See all events", "/events")


def test_without_history_summary_the_history_card_is_left_out(callbacks, monkeypatch):
    from app.core.state import get_app_data
    monkeypatch.setitem(get_app_data()["data"], "lifecycle_figures", None)
    home = page(callbacks, "/")
    assert [n["props"]["id"] for n in walk(by_id(home, "home-story")) if n.get("type") == "Article"] == [
        "home-story-now", "home-story-next"]
    cards = next(n for n in walk(home) if "st-hs-cards" in (n.get("props", {}).get("className") or ""))
    assert cards["props"]["className"] == "st-hs-cards st-hs-n2"


def test_the_stamp_names_only_the_publishers_of_the_cards_shown():
    history = {"sources": ["GCAT"]}
    now_bare = home_now.now_card({"home_figures": {"tracked": 3}, "summary": {}})
    assert now_bare["sources"] == ["Space-Track"]                     # no working count, no Starlink sentence
    assert home_now.sources([now_bare]) == ["Space-Track"]
    assert home_now.sources([history]) == ["GCAT"]
    assert home_now.sources([{"sources": ["CelesTrak", "GCAT"]}, now_bare]) == ["Space-Track", "GCAT", "CelesTrak"]
    assert home_now.sources([]) == []


def test_the_story_leaves_out_what_the_data_cant_give():
    s = home_now.home_story({"home_figures": {"tracked": 5}, "explore_html": {},
                             "lifecycle_figures": {"catalogued": 9, "came_down": None, "first_year": None}}, AT)
    assert [(c["key"], c["say"], c["go"], c["go_href"]) for c in s] == [
        ("history", None, "Explore the history", "/explore"), ("now", None, "See who owns them", "/fleets")]
    assert home_now.home_story({"explore_html": {}}, AT) == []


def test_the_close_passes_line_counts_only_the_next_24_hours_and_reads_in_the_singular():
    cp = {"threshold_km": 1.0, "window_end": AT + timedelta(hours=30), "window_hours": 36.0,
          "passes": [(AT - timedelta(hours=1), 0.2), (AT + timedelta(hours=2), 0.4), (AT + timedelta(hours=25), 0.8)]}
    data = {"explore_html": {"close-passes": "x"}, "close_pass_summary": cp}
    assert home_now.pairs_next_day(data, AT) == 1
    assert home_now.pairs_next_day({"explore_html": {}, "close_pass_summary": cp}, AT) is None
    assert home_now.pairs_next_day({"explore_html": {"close-passes": "x"}}, AT) is None


def test_the_next_line_reads_one_pair_in_the_singular_and_none_as_no_line(monkeypatch):
    soon = [{"name": "X", "last": {"due": AT + timedelta(hours=3)}}]
    forecasts = type("F", (), {"soon": lambda self, at: soon})()
    for passes, say in (([(AT + timedelta(hours=2), 0.4)], ["1", " pair will pass within 1 km of each other in the next 24 hours."]),
                        ([(AT + timedelta(hours=2), 0.4)] * 2, ["2", " pairs will pass within 1 km of each other in the next 24 hours."]),
                        ([(AT + timedelta(hours=30), 0.4)], None)):
        cp = {"threshold_km": 1.0, "window_end": AT + timedelta(hours=36), "window_hours": 36.0, "passes": passes}
        data = {"explore_html": {"close-passes": "x", "reentries": "x"}, "close_pass_summary": cp, "forecasts": forecasts}
        got = home_now.home_story(data, AT)[-1]["say"]
        assert (got if got is None else [p[0] if isinstance(p, tuple) else p for p in got]) == say, passes


def test_lifecycle_figures_from_a_missing_or_empty_dataset():
    assert home_now.lifecycle_figures(None) is None and home_now.lifecycle_figures([]) is None


def test_lifecycle_figures_leave_out_what_the_rows_cant_give():
    rows = [{"sat_type_class": "R", "orbit_end_kind": "in_orbit", "object_count": 7, "first_launch_date": None}]
    f = home_now.lifecycle_figures(rows)
    assert f == {"catalogued": 7, "payloads": None, "came_down": None, "starlink_share": None, "first_year": None}
    c = home_now.history_card({"lifecycle_figures": f, "explore_html": {"reentries": "x"}})
    assert c["when"] is None and c["say"] is None and c["small"] == []   # no year, sentence or small figure made up
    assert c["figure"] == "7"


def test_history_leaves_out_the_reentry_link_without_the_reentries_page(lifecycle):
    f = {"catalogued": 10, "payloads": 4, "came_down": 5, "starlink_share": None, "first_year": 1957}
    hrefs = [s["href"] for s in home_now.history_card({"lifecycle_figures": f, "explore_html": {}})["small"]]
    assert hrefs == ["/explore/launches"]


@pytest.mark.parametrize("share,words", [(None, None), (0, None), (0.6, "more than half"), (0.5, "half"),
                                         (0.45, "half"), (1 / 3, "1 in 3"), (0.077, "1 in 13"), (0.05, "1 in 20"),
                                         (0.04, None)])
def test_one_in(share, words):
    assert home_now.one_in(share) == words


def forecast(sid, name, due, issued, window=60):
    return {"satcat_id": sid, "tip_message_id": sid, "message_epoch": issued.isoformat(),
            "predicted_decay_epoch": due.isoformat(), "decay_window_minutes": window, "object_name": name,
            "object_type": "DEBRIS", "flag_latest_message": 1}


def next_data(forecasts=None, passes=None, drawn=("reentries", "close-passes")):
    from app.core.explore_forecasts import Forecasts
    return {"forecasts": Forecasts({"records": forecasts}) if forecasts is not None else None,
            "close_pass_summary": home_now.close_pass_summary(passes) if passes is not None else None,
            "explore_html": {k: "x" for k in drawn}}


AT = datetime(2026, 12, 5, 12, 0)


def test_next_down_is_the_first_forecast_still_in_the_future():
    rows = [forecast(1, "PAST", AT - timedelta(minutes=10), AT - timedelta(days=1), window=120),   # window still open
            forecast(2, "LATER", AT + timedelta(days=2, hours=3), AT - timedelta(days=1)),
            forecast(3, "SOONER", AT + timedelta(hours=5), AT - timedelta(days=1))]
    c = home_now.next_card(next_data(rows), AT)
    assert c["figure"] == "3"
    # PAST is due (its time has passed), LATER more than a day away: one is due within the next 24 hours
    assert c["say"] == [("1", True), " of them is due in the next 24 hours."]
    assert c["small"] == [{"icon": "clock", "figure": "in 5 h", "at": "17:00 UTC", "words": "next down:",
                           "name": "SOONER", "stack": True, "href": "/events/reentries/soon"}]   # no close passes: no pair rows


@pytest.mark.parametrize("delta,words", [
    (timedelta(0), "in 1 min"), (timedelta(seconds=20), "in 1 min"), (timedelta(minutes=40), "in 40 min"),
    (timedelta(minutes=59, seconds=10), "in 59 min"), (timedelta(minutes=59, seconds=40), "in 59 min"),
    (timedelta(hours=1), "in 1 h"), (timedelta(hours=5, minutes=29), "in 5 h"), (timedelta(hours=5, minutes=31), "in 6 h"),
    (timedelta(hours=47, minutes=50), "in 47 h"), (timedelta(hours=48), "in 2 days"), (timedelta(days=3, hours=13), "in 4 days"),
    (timedelta(seconds=-1), None)])
def test_countdown_rounds_inside_its_band_and_never_counts_down_to_the_past(delta, words):
    assert home_now.countdown(AT + delta, AT) == words
    if words:
        assert words == expected_countdown(AT + delta, AT)


def test_no_forecast_ahead_leaves_next_down_out():
    rows = [forecast(1, "DUE", AT - timedelta(hours=3), AT - timedelta(days=1))]   # passed and still tracked: due
    c = home_now.next_card(next_data(rows), AT)
    assert c["figure"] == "1" and c["label"] == "object forecast to come down soon" and c["small"] == []
    assert c["say"] == [("None", True), " of them is due in the next 24 hours."]


def passes_doc(minutes_and_miss, start=AT - timedelta(hours=6), hours=24, km=1.0):
    return {"window_start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "window_hours": hours, "threshold_km": km,
            "records": [{"closest_utc": (AT + timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ"), "miss_km": miss}
                        for m, miss in minutes_and_miss]}


def test_without_forecasts_next_leads_with_the_close_passes_still_to_come():
    doc = passes_doc([(-30, 0.1), (10, 0.42), (60, None), (90, 2.5)])
    c = home_now.next_card(next_data([], doc), AT)
    # 18 hours of the 24-hour window are left: "in the next 18 hours" holds for each pass counted
    assert c["figure"] == "3" and c["label"] == "pairs pass within 1 km of each other in the next 18 hours"
    assert c["href"] == "/events/close-passes" and c["go"] == "See all events" and c["go_href"] == "/events"
    # the pairs are the big figure, so they get no row of their own
    assert c["small"] == [{"icon": "cross", "figure": "420 m", "words": "closest pass still to come",
                           "href": "/events/close-passes"}]


def test_with_forecasts_the_pairs_still_to_come_are_a_row():
    rows = [forecast(3, "SOONER", AT + timedelta(hours=30), AT - timedelta(days=1))]
    c = home_now.next_card(next_data(rows, passes_doc([(-30, 0.1), (10, 0.42), (90, 2.5)])), AT)
    assert [s["icon"] for s in c["small"]] == ["clock", "cross", "cross"]
    assert c["small"][0]["figure"] == "in 30 h" and c["small"][0]["at"] == "Sun 18:00 UTC"
    assert c["small"][2] == {"icon": "cross", "figure": "2", "words": "pairs within 1 km, next 18 h",
                             "href": "/events/close-passes"}
    assert c["say"] == [("None", True), " of them is due in the next 24 hours."]
    # one pair, and a window that can't be read: no hours given
    doc = passes_doc([(10, 0.42)])
    doc["window_start"] = "bad"
    assert home_now.next_card(next_data(rows, doc), AT)["small"][2]["words"] == "pair within 1 km"


def test_one_pass_reads_in_the_singular_and_an_unreadable_window_is_not_given_in_hours():
    doc = passes_doc([(10, 1.2)])
    doc["window_start"] = "bad"
    c = home_now.next_card(next_data([], doc), AT)
    assert c["label"] == "pair passes within 1 km of each other in SatTrack's latest screen"
    assert c["small"][0]["figure"] == "1.2 km"


def test_next_is_left_out_when_neither_has_anything_ahead():
    assert home_now.next_card(next_data([], passes_doc([(-5, 0.3)])), AT) is None
    assert home_now.next_card(next_data(None, None), AT) is None


def test_next_leaves_out_what_has_no_page():
    rows = [forecast(3, "SOONER", AT + timedelta(hours=5), AT - timedelta(days=1))]
    assert home_now.next_card(next_data(rows, passes_doc([(10, 0.4)]), drawn=()), AT) is None
    c = home_now.next_card(next_data(rows, passes_doc([(10, 0.4)]), drawn=("reentries",)), AT)
    assert "pass" not in str(c["say"]) and [s["icon"] for s in c["small"]] == ["clock"]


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


def test_now_is_left_out_without_objects_and_its_sentence_without_starlink():
    assert home_now.now_card({"home_figures": home_now.home_figures([])}) is None
    f = home_now.home_figures([{"object_type": "PAYLOAD"}, {"object_type": "DEBRIS"}])
    c = home_now.now_card({"home_figures": f, "summary": {"totals": {}}})
    assert c["figure"] == "2" and c["say"] is None
    assert c["small"] == [{"icon": "debris", "figure": "1", "words": "pieces of debris", "href": "/explore/junk"}]


# ---- Now's orbit changes: the recent-manoeuvres file AND the Orbit changes page (SATTRACK_ORBIT_CHANGES, PR #196);
# counted here from the committed sample file (tests/app_data/history)

def recent_doc():
    import gzip
    from _support import APP_DATA_DIR
    return json.loads(gzip.decompress((APP_DATA_DIR / "history" / "recent_manoeuvres.json.gz").read_bytes()))


def test_now_counts_the_orbit_changes_of_the_last_7_days(callbacks, monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    doc = recent_doc()
    monkeypatch.setitem(data, "orbit_change_summary", home_now.orbit_change_summary(doc))
    monkeypatch.setitem(data, "explore_html", {**data["explore_html"], "orbit-changes": "<div></div>"})
    made = datetime.strptime(doc["generated_at"], "%Y-%m-%dT%H:%M:%SZ")
    week = [r for r in doc["records"]
            if made - timedelta(days=7) <= datetime.strptime(r["window_end"], "%Y-%m-%dT%H:%M:%SZ") <= made]
    assert week, "the sample needs a manoeuvre in its last 7 days"
    # the old Now card's count (still the Events page's figure); the home row leaves it to Events
    assert home_now.now_card(data)["small"][-1] == {"icon": "move", "figure": f"{len(week):,}",
                                                    "words": "orbit changes this week", "href": "/events/orbit-changes"}
    assert not [h for h in links(page(callbacks, "/")) if "orbit-changes" in h]


def test_no_orbit_changes_without_the_page_or_the_file(callbacks, monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "orbit_change_summary", home_now.orbit_change_summary(recent_doc()))
    monkeypatch.setitem(data, "explore_html", {k: v for k, v in data["explore_html"].items() if k != "orbit-changes"})
    home = page(callbacks, "/")
    assert not [h for h in links(home) if "orbit-changes" in h]
    monkeypatch.setitem(data, "orbit_change_summary", None)
    monkeypatch.setitem(data, "explore_html", {**data["explore_html"], "orbit-changes": "<div></div>"})
    assert not [h for h in links(page(callbacks, "/")) if "orbit-changes" in h]


def test_orbit_change_summary_ignores_unreadable_documents_and_rows():
    assert home_now.orbit_change_summary(None) is None
    assert home_now.orbit_change_summary({"records": [], "generated_at": "bad"}) is None
    s = home_now.orbit_change_summary({"generated_at": "2026-11-30T23:59:59Z",
                                       "records": [{"window_end": "bad", "satcat_id": 1}, "x",
                                                   {"window_end": "2026-11-29T00:00:00Z", "satcat_id": 2}]})
    assert s["events"] == [(datetime(2026, 11, 29), 2)] and s["run"] == "30 Nov 2026"


@pytest.fixture
def without_close_passes(monkeypatch):
    """The sample has the close_passes dataset and its page (#185); these tests take both away."""
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "close_pass_summary", None)
    monkeypatch.setitem(data, "explore_html", {k: v for k, v in data["explore_html"].items() if k != "close-passes"})


def test_no_close_pass_figure_link_or_words_without_the_feature(callbacks, without_close_passes):
    home = page(callbacks, "/")
    assert not [h for h in links(home) if "close-passes" in h]
    assert "close" not in prose(by_id(home, "home-lede")).lower()
    assert "pass" not in prose(by_id(home, "home-story")).lower()


def test_no_story_section_without_any_card(callbacks, monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    for key in ("lifecycle_figures", "home_figures", "forecasts", "close_pass_summary"):
        monkeypatch.setitem(data, key, None)
    assert "home-story" not in ids(page(callbacks, "/"))


# ---- the globe's points (owner's feedback, 17 Dec 2026) ----------------------------------------------------------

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


# ---- where the story cards' links land (moved from tests/e2e, 23 Dec 2026) -----------------------------------------

# Every link in the cards (figure, small figure, button) and the page's heading where it lands on the sample. The router
# draws the home page for an unknown address and the Explore summary for an unknown /explore/ or /events/ one, so the
# heading proves the link reaches its own page. The browser checks that each control is visible and can be clicked
# (tests/e2e/test_home.py test_every_home_control_leads_somewhere); the tracker's link opens the tracker there too.
LANDS = {"/explore": "Everything put in orbit since 1957", "/explore/launches": "Launch sites and vehicles",
         "/explore/constellations": "Satellite constellations", "/explore/junk": "Space junk",
         "/events/reentries/history": "Re-entered objects", "/events/reentries/soon": "forecasts",
         "/events/close-passes": "Close passes", "/events": "Events"}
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
    story = by_id(page(callbacks, "/"), "home-story")
    hrefs = links(story)
    assert hrefs and "/sat_visualisation" in hrefs and "/fleets" in hrefs, hrefs
    for href in sorted(set(hrefs) - {"/sat_visualisation", "/fleets"}):
        assert href in LANDS, f"{href}: add where it lands to LANDS"
        assert LANDS[href] in landing_heading(client, callbacks, href), href
    fleets = client.get("/fleets")   # a server-written page, not the router's
    assert fleets.status_code == 200 and "<h1 class=\"x-ptitle\">Fleets</h1>" in fleets.get_data(as_text=True)


def test_each_card_has_its_small_icon_in_the_tag(callbacks):
    for key in ("history", "now", "next"):
        tag = next(n for n in walk(card(callbacks, key)) if (n.get("props", {}).get("className") or "") == "st-fp-tense")
        first = tag["props"]["children"][0]
        assert first["props"]["className"] == f"st-fp-tic st-fp-tic-{key}" and first["props"]["aria-hidden"] == "true"
