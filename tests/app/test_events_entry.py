"""The Events page at /events (D-112; Events pick B of the minimalist redesign, D-121: one list of rows), through the
router callback, on the sample data.

Scope: the breadcrumb, title and subtitle; one row per kind of event in the old menu's order (icon, name, one line, the
figure; the whole row is the link), the cards' other links on the "Also" line; every figure and sentence
worked out here from the sample's files with plain pandas and json (reentry_summary, the forecasts through
test_explore_forecasts.py's pandas fixtures, close_passes, recent_manoeuvres), never with the app's helpers; each card
left out when its page isn't drawn or its data isn't held; the plain sentence when no card can be drawn; the sources
line; the route, the menu's "All events" item, the lit menu and the sitemap. Layout and sizes: tests/e2e/test_events_entry.py.
"""
import gzip
import json
import math
from datetime import datetime, timedelta

import pandas as pd
import pytest

from _support import APP_DATA_DIR, forecast_time
from app.core import events_entry, home_now
from tests.app.test_explore_forecasts import latest, soon   # noqa: F401  (fixtures: pandas over the forecasts)
from tests.app.test_pages import by_id, links, page, prose, text, walk

MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def sample_doc(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))


def recent_doc():
    return json.loads(gzip.decompress((APP_DATA_DIR / "history" / "recent_manoeuvres.json.gz").read_bytes()))


def ids(tree):
    return {n.get("props", {}).get("id") for n in walk(tree)} - {None}


def cards(tree):
    """The rows' ids, as events-card-<key> (each row is the link events-card-<key>-go)."""
    return [n["props"]["id"][:-3] for n in walk(tree) if (n.get("props", {}).get("className") or "").startswith("st-ev-row ")]


def row(tree, key):
    return by_id(tree, f"events-card-{key}-go")


def figure(r):
    """(the figure, its unit) of a row."""
    block = next(n for n in walk(r) if n.get("props", {}).get("className") == "st-ev-rfig")
    return text(block["props"]["children"][0]), text(block["props"]["children"][1])


def line(r):
    return " ".join(prose(next(n for n in walk(r) if n.get("props", {}).get("className") == "st-ev-rline")).split())


def also(tree):
    """{href: words} of the links on the "Also" line under the rows."""
    block = by_id(tree, "events-passes-line")
    return {n["props"]["href"]: text(n) for n in walk(block) if isinstance(n.get("props", {}).get("href"), str)}


def expected_when(t, at):
    days = (t.date() - at.date()).days
    if days == 0:
        return t.strftime("%H:%M UTC")
    if 0 < days < 7:
        return t.strftime("%a %H:%M UTC")
    return f"{t.day} {MON[t.month - 1]}, {t.strftime('%H:%M')} UTC"


@pytest.fixture(scope="module")
def history():
    """GCAT's re-entries per year from reentry_summary, with pandas."""
    df = pd.DataFrame(sample_doc("reentry_summary")["records"])
    return df.groupby("descent_year")["object_count"].sum()


@pytest.fixture(scope="module")
def passes():
    doc = sample_doc("close_passes")
    at = forecast_time()
    df = pd.DataFrame(doc["records"])
    df["t"] = pd.to_datetime(df["closest_utc"].str[:19])
    ahead = df[df["t"] >= at]
    end = datetime.strptime(doc["window_start"][:19], "%Y-%m-%dT%H:%M:%S") + timedelta(hours=doc["window_hours"])
    return {"ahead": ahead, "end": end, "hours": doc["window_hours"], "km": doc["threshold_km"]}


@pytest.fixture
def orbit_on(monkeypatch):
    """The Orbit changes pages drawn (SATTRACK_ORBIT_CHANGES=1) with the sample's recent-manoeuvres file held."""
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "orbit_change_summary", home_now.orbit_change_summary(recent_doc()))
    monkeypatch.setitem(data, "explore_html", {**data["explore_html"], "orbit-changes": "<div></div>",
                                               "orbit-history": "<div></div>"})
    return data


# ---- the page --------------------------------------------------------------------------------------------------

def test_the_page_has_its_breadcrumb_title_and_subtitle(callbacks):
    p = page(callbacks, "/events")
    assert p["props"]["id"] == "page-events"
    crumbs = by_id(p, "events-crumbs")
    assert prose(crumbs) == "SatTrack / Events" and links(crumbs) == ["/"]
    assert text(by_id(p, "events-title")) == "Events"
    # with upcoming launches in the sample the Coming up strip leads, and the subtitle says what is going up too (D-118;
    # without them: tests/app/test_launches.py)
    assert prose(by_id(p, "events-lede")) == (
        "What is going up, what is coming down, what is passing close, and which satellites changed orbit.")
    assert page(callbacks, "/events/")["props"]["id"] == "page-events"   # a trailing slash is the same page


def test_the_sample_shows_re_entries_and_close_passes_in_the_menus_order(callbacks):
    p = page(callbacks, "/events")
    assert cards(p) == ["events-card-launch", "events-card-reentries", "events-card-history",
                        "events-card-close"]   # Orbit changes: its pages are off here
    assert by_id(p, "events-cards")["props"]["className"] == "st-ev-rows"
    assert "events-none" not in ids(p)


def test_each_row_is_one_link_with_its_icon_name_line_and_figure(callbacks, orbit_on):
    p = page(callbacks, "/events")
    assert cards(p) == ["events-card-launch", "events-card-reentries", "events-card-history",
                        "events-card-close", "events-card-orbit"]
    # in three groups under their headings (owner, 24 Dec 2026), each row an H3 under its group's H2
    groups = [n for n in walk(p) if (n.get("props", {}).get("className") or "") == "st-ev-group"]
    assert [text(next(x for x in walk(g) if x.get("type") == "H2")) for g in groups] == [
        "Coming up", "Coming down", "In orbit now"]
    # Coming down soon opens the dated list, not the numbers page (owner, 22 Dec 2026; D-115)
    for key, name, unit, href in (("reentries", "Coming down soon", "forecasts", "/events/reentries/soon"),
                                  ("close", "Close passes", "pairs", "/events/close-passes"),
                                  ("orbit", "Orbit changes", "changes", "/events/orbit-changes")):
        r = row(p, key)
        assert r["type"] == "Link" and r["props"]["href"] == href
        assert r["props"]["className"] == f"st-ev-row st-fp-tense-{key}"
        assert text(next(n for n in walk(r) if n.get("type") == "H3")) == name
        icon = next(n for n in walk(r) if (n.get("props", {}).get("className") or "").startswith("st-fp-tic "))
        assert icon["props"]["className"] == f"st-fp-tic st-fp-tic-{key}"
        assert figure(r)[1] == unit
        assert not [n for n in walk(r) if n.get("type") in ("A", "Link") and n is not r]   # one link: the row


def test_re_entries_reads_the_forecasts_and_gcats_history(callbacks, soon, history):
    from app.core.state import get_app_data
    at = forecast_time()
    p = page(callbacks, "/events")
    r = row(p, "reentries")
    assert figure(r) == (f"{len(soon)}", "forecasts")
    future = soon[soon["predicted_decay_epoch"] >= at]
    first = future.iloc[0]
    when = expected_when(first["predicted_decay_epoch"].to_pydatetime(), at)
    name = first["object_name"].replace("STARLINK-", "Starlink-")   # Space-Track writes names in capitals
    assert line(r) == f"Objects forecast to come down soon. Next down: {name}, around {when}."
    assert [text(n) for n in walk(r) if n.get("type") == "Strong"] == [name]
    # the old card's small figures, from the data, and their pages on the Also line
    year = at.year - 1
    # Space-Track's final messages confirm falls GCAT hasn't listed: counted too, once each (D-138)
    last = pd.DataFrame(sample_doc("reentry_predictions")["records"]).sort_values(["message_epoch", "tip_message_id"]).groupby("satcat_id").tail(1)
    waiting = set(last[last["message_epoch"] > last["predicted_decay_epoch"]]["satcat_id"]) - {r["satcat_id"] for r in sample_doc("reentries_past")["records"]}
    total = int(history.sum()) + len(waiting)
    small = events_entry.reentries_card(get_app_data()["data"], at)["small"]
    assert [(f["figure"], f["words"], f["href"]) for f in small] == [
        (f"{total:,}", f"objects have come back down since {int(history.index.min())}",
         "/events/reentries/history"),   # Re-entered objects (D-115)
        (f"{int(history[year]):,}", f"came down in {year}", "/explore/reentries")]   # in numbers, under History (D-122)
    # Re-entered objects is a row of its own (owner, 24 Dec 2026: equal billing); the numbers page is History's (D-122)
    h = row(p, "history")
    assert h["props"]["href"] == "/events/reentries/history"
    assert figure(h) == (f"{total:,}", f"since {int(history.index.min())}")
    assert "events-card-numbers" not in cards(p)
    assert not {"/events/reentries/history", "/events/reentries", "/explore/reentries"} & set(also(p))


def test_close_passes_reads_the_screen(callbacks, passes):
    at = forecast_time()
    r = row(page(callbacks, "/events"), "close")
    day = passes["ahead"][passes["ahead"]["t"] < at + timedelta(hours=24)]   # the next 24 hours (owner, 24 Dec 2026)
    n = len(day)
    assert figure(r) == (f"{n:,}", "pairs")
    if not n:   # the sample's passes may all fall later than 24 hours from its clock
        assert line(r) == "Pairs passing within 1 km in the next 24 hours"
        return
    closest = day["miss_km"].min()
    dist = f"{round(closest * 1000):,} m" if closest < 1 else f"{closest:.1f} km"
    assert line(r) == f"Pairs passing within 1 km in the next 24 hours. The closest still to come misses by {dist}."


def test_orbit_changes_reads_the_recent_manoeuvres_of_the_last_7_days(callbacks, orbit_on):
    doc = recent_doc()
    df = pd.DataFrame(doc["records"])
    made = pd.Timestamp(doc["generated_at"][:19])
    week = df[(pd.to_datetime(df["window_end"].str[:19]) >= made - pd.Timedelta(days=7))
              & (pd.to_datetime(df["window_end"].str[:19]) <= made)]
    assert len(week), "the sample needs a manoeuvre in its last 7 days"
    p = page(callbacks, "/events")
    r = row(p, "orbit")
    assert figure(r) == (f"{len(week):,}", "changes")
    assert line(r) == (f"Orbit change{'' if len(week) == 1 else 's'} this week. Satellites that raised, lowered or "
                       "moved their orbit in the last 7 days.")
    sats = week["satcat_id"].nunique()
    assert events_entry.orbit_changes_card(orbit_on)["small"][0]["figure"] == f"{sats:,}"
    assert also(p)["/events/orbit-history"] == "One satellite’s orbit over time"


def test_the_sources_line_credits_space_track_with_the_caution_and_gcat(callbacks):
    src = by_id(page(callbacks, "/events"), "events-sources")
    assert prose(by_id(src, "events-caution")) == (
        "Orbits and re-entry forecasts: USSPACECOM via Space-Track.org. Public element sets must not be used for "
        "conjunction (collision) assessment.")
    assert "Re-entry history: GCAT (J. McDowell, planet4589.org), CC BY 4.0" in prose(src)
    assert links(src) == ["/sources"]


def test_the_page_has_no_chart(callbacks):
    assert not [n for n in walk(page(callbacks, "/events")) if n.get("type") in ("Graph", "DataTable")]


# ---- each card only when it can be drawn ------------------------------------------------------------------------

def test_without_close_passes_one_card_and_no_close_pass_words(callbacks, monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "explore_html", {k: v for k, v in data["explore_html"].items() if k != "close-passes"})
    p = page(callbacks, "/events")
    assert cards(p) == ["events-card-launch", "events-card-reentries", "events-card-history"]
    assert not [h for h in links(p) if "close-passes" in h]
    monkeypatch.setitem(data, "explore_html", {**data["explore_html"], "close-passes": "x"})
    monkeypatch.setitem(data, "close_pass_summary", None)    # the page drawn but its dataset not held: fail closed
    assert cards(page(callbacks, "/events")) == ["events-card-launch", "events-card-reentries", "events-card-history"]


def test_without_forecasts_no_re_entries_card(callbacks, monkeypatch):
    from app.core.state import get_app_data
    monkeypatch.setitem(get_app_data()["data"], "forecasts", None)
    assert cards(page(callbacks, "/events")) == ["events-card-launch", "events-card-close"]


def test_without_gcats_history_the_re_entries_row_keeps_its_figure_and_drops_the_history_links(callbacks, monkeypatch):
    from app.core.state import get_app_data
    monkeypatch.setitem(get_app_data()["data"], "reentry_totals", None)
    p = page(callbacks, "/events")
    assert figure(row(p, "reentries"))[1] == "forecasts"
    assert set(also(p)) == {"/passes"}
    assert "GCAT" not in prose(by_id(p, "events-sources"))


def test_orbit_changes_needs_its_page_and_its_file(callbacks, monkeypatch):
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "orbit_change_summary", home_now.orbit_change_summary(recent_doc()))
    assert "events-card-orbit" not in cards(page(callbacks, "/events"))     # the flag off: no page, no card
    monkeypatch.setitem(data, "orbit_change_summary", None)
    monkeypatch.setitem(data, "explore_html", {**data["explore_html"], "orbit-changes": "x"})
    assert "events-card-orbit" not in cards(page(callbacks, "/events"))     # the page on, the file not read


def test_with_no_other_event_data_upcoming_launches_still_shows(callbacks, monkeypatch):
    """Owner, 24 Dec 2026: Events never hides a kind of event it always has; with nothing else, launches still lead."""
    from app.core.state import get_app_data
    data = get_app_data()["data"]
    for key in ("forecasts", "close_pass_summary", "orbit_change_summary", "launches"):
        monkeypatch.setitem(data, key, None)
    p = page(callbacks, "/events")
    assert cards(p) == ["events-card-launch"]
    assert prose(row(p, "launch")).startswith("Upcoming launches Schedule not available right now")


# ---- the helpers' edge cases (hand-made inputs) ------------------------------------------------------------------

AT = datetime(2026, 12, 5, 12, 0)


def test_reentry_totals_from_missing_or_unreadable_rows():
    assert events_entry.reentry_totals(None) is None and events_entry.reentry_totals([]) is None
    assert events_entry.reentry_totals([{"descent_year": "x", "object_count": 1}]) is None
    assert events_entry.reentry_totals([{"object_count": 1}]) is None
    t = events_entry.reentry_totals([{"descent_year": 1958, "object_count": 2}, {"descent_year": 1957, "object_count": 1},
                                     {"descent_year": 1958, "object_count": 3}])
    assert t == {"total": 6, "first_year": 1957, "by_year": {1958: 5, 1957: 1}}


def test_no_last_year_tile_when_the_history_has_no_such_year():
    from app.core.explore_forecasts import Forecasts
    data = {"forecasts": Forecasts({"records": []}), "explore_html": {"reentries": "x"},
            "reentry_totals": {"total": 5, "first_year": 1957, "by_year": {1957: 5}}}
    c = events_entry.reentries_card(data, AT)
    assert c["figure"] == "0" and c["label"] == "objects forecast to come down soon" and c["say"] is None
    assert [f["words"] for f in c["small"]] == ["objects have come back down since 1957"]


def passes_doc(minutes_and_miss, hours=24, km=1.0):
    return {"window_start": (AT - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ"), "window_hours": hours,
            "threshold_km": km,
            "records": [{"closest_utc": (AT + timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ"), "miss_km": miss}
                        for m, miss in minutes_and_miss]}


def test_close_passes_in_the_singular_with_a_cut_off_under_a_kilometre():
    data = {"explore_html": {"close-passes": "x"},
            "close_pass_summary": home_now.close_pass_summary(passes_doc([(-30, 0.1), (10, 0.42)], km=0.5))}
    c = events_entry.close_passes_card(data, AT)
    assert c["figure"] == "1" and c["label"] == "pair passing within 500 m in the next 24 hours"
    assert c["say"] == ["The closest still to come misses by ", ("420 m", True), "."]
    assert [f["figure"] for f in c["small"]] == ["24 h", "500 m"]


def test_close_passes_with_none_ahead_and_the_window_over():
    data = {"explore_html": {"close-passes": "x"},
            "close_pass_summary": home_now.close_pass_summary(passes_doc([(-30, 0.1)], hours=1))}
    c = events_entry.close_passes_card(data, AT)
    assert c["figure"] == "0" and c["label"] == "pairs passing within 1 km in the next 24 hours" and c["say"] is None


def test_orbit_changes_without_the_history_tab_has_one_tile():
    s = home_now.orbit_change_summary({"generated_at": "2026-12-05T00:00:00Z", "records": [
        {"window_end": "2026-12-04T00:00:00Z", "satcat_id": 1}, {"window_end": "2026-12-03T00:00:00Z", "satcat_id": 1},
        {"window_end": "2026-11-01T00:00:00Z", "satcat_id": 2}]})
    c = events_entry.orbit_changes_card({"explore_html": {"orbit-changes": "x"}, "orbit_change_summary": s})
    assert c["figure"] == "2" and c["label"] == "orbit changes this week"
    assert c["small"] == [{"icon": "sat", "figure": "1", "words": "satellite moved", "href": "/events/orbit-changes"}]


# ---- routing, the top bar and the sitemap -------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["/events", "/events/"])
def test_events_lights_the_events_label(callbacks, path):
    status, out = callbacks.call("nav-home", "url.pathname", **{"url.pathname": path})
    assert status == 200
    assert out["nav-events.active"] is True and out["nav-history.active"] is False
    assert out["nav-home.active"] is False


def test_passes_lights_tools_not_events(callbacks):
    """Tools > Passes over me (owner, 24 Dec 2026: "It should go back to tools > passes")."""
    status, out = callbacks.call("nav-home", "url.pathname", **{"url.pathname": "/passes"})
    assert out["nav-events.active"] is False and out["nav-tools.className"] == "nav-link st-nav-tools active"


def test_the_events_label_opens_the_events_page(callbacks):
    assert callbacks.initial("nav-events", "href") == "/events"


def test_the_events_page_links_passes_over_me_quietly():
    from app.layouts.layout_events import create_events_entry_layout
    tree = json.loads(json.dumps(create_events_entry_layout(), cls=__import__("plotly").utils.PlotlyJSONEncoder))
    link = next(n for n in walk(tree) if n.get("props", {}).get("id") == "events-passes")
    assert link["props"]["href"] == "/passes" and link["props"]["children"] == "Passes over me"


def test_without_any_events_page_the_label_still_opens_events(monkeypatch):
    """With no Events page in the data the Events page says so plainly and still links Passes, so the label stays."""
    from app.core.state import get_app_data
    from app.layouts.layout_events import create_events_entry_layout
    data = get_app_data()["data"]
    monkeypatch.setitem(data, "explore_html", {k: v for k, v in data["explore_html"].items()
                                               if k not in ("reentries", "close-passes", "orbit-changes")})
    monkeypatch.setitem(data, "launches", None)   # Upcoming launches (D-118) is an Events page too
    tree = json.loads(json.dumps(create_events_entry_layout(), cls=__import__("plotly").utils.PlotlyJSONEncoder))
    assert {"events-passes", "events-card-launch-go"} <= ids(tree)   # Upcoming launches always, its page says why


def test_the_sitemap_lists_the_events_page(client):
    assert "<loc>https://www.sattrackapp.com/events</loc>" in client.get("/sitemap.xml").get_data(as_text=True)


def test_events_page_answers_200(client):
    assert client.get("/events").status_code == 200


def test_re_entries_opens_the_dated_pages_not_the_numbers_page(callbacks):
    """Owner, 22 Dec 2026 ("its odd that clicking on reentries take you to explore"; D-115): the row opens Coming down
    soon; Re-entered objects is a row of its own; Re-entries in numbers is under History (D-122)."""
    p = page(callbacks, "/events")
    assert row(p, "reentries")["props"]["href"] == "/events/reentries/soon"
    assert row(p, "history")["props"]["href"] == "/events/reentries/history"
    assert "/explore/reentries" not in links(p)
