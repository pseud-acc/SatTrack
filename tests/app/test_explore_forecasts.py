"""Re-entry forecasts in Explore › Re-entries (roadmap 7.5, D-077): app/core/explore_forecasts.py.

Data: tests/app_data/reentry_predictions.json.gz, 53 real Space-Track TIP messages of 14 objects (5 Dec 2026), with the
forecast pages' clock frozen at the file's generated_at (tests/app/conftest.py). Expected results are worked out here
with plain pandas and the sgp4 library, never with the view's helpers:

- which objects are open, due, confirmed down or gone, from each object's latest message;
- the figures and wording on the overview, the Coming down soon page and an object's page;
- Space-Track's caution (verbatim) and the credit on every page that shows a forecast;
- the longitude read as degrees east from 0 to 360; the path against sgp4 run directly on the object's element set
  (tests/app_data/reentry_forecast_elements.json), which also passes close to Space-Track's own 10 km point;
- no forecasts: "No forecasts right now"; no dataset: the Re-entries view, card and home row as before (D-075);
- the satellite page's section, the home page's row and the Explore card's line.
"""
import gzip
import json
import math
import re
from datetime import datetime, timedelta

import pandas as pd
import pytest

from _support import APP_DATA_DIR, forecast_time, sgp4_teme_object
from tests.app.test_pages import by_id, links, page, prose, text, walk

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
BASE = "/explore/fragment/reentries/"
CAUTION = ("In the TIP class, LAT / LON values show the location above which an object is predicted to arrive at 10km "
           "altitude during its descent, not the predicted Earth impact location.")   # Space-Track's sentence (D-064)
CREDIT = "Re-entry forecasts: USSPACECOM via Space-Track.org (TIP messages)"


def document():
    return json.loads(gzip.decompress((APP_DATA_DIR / "reentry_predictions.json.gz").read_bytes()))


def elements():
    return json.loads((APP_DATA_DIR / "reentry_forecast_elements.json").read_text(encoding="utf-8"))["records"]


def stamp(t):
    return f"{t.day} {MONTHS[t.month - 1]}, {t:%H:%M}"


def window(minutes):
    return f"±{round(minutes / 60)} h" if minutes >= 120 else f"±{minutes} min"


def place(lat, lon_east):
    lon = lon_east - 360 if lon_east >= 180 else lon_east
    return f"{abs(lat):.1f}° {'S' if lat < 0 else 'N'}, {abs(lon):.1f}° {'W' if lon < 0 else 'E'}"


def visible(markup):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup))


def fragment(client, part, status=200):
    r = client.get(BASE + part)
    assert r.status_code == status, part
    return r.get_data(as_text=True)


@pytest.fixture(scope="module")
def latest():
    """One row per object: its latest message (Space-Track's newest by message time), with the state the pages should
    give it at the frozen time, worked out with pandas."""
    at = forecast_time()
    df = pd.DataFrame(document()["records"])
    for c in ("message_epoch", "predicted_decay_epoch"):
        df[c] = pd.to_datetime(df[c])
    last = df.sort_values(["message_epoch", "tip_message_id"]).groupby("satcat_id").tail(1).set_index("satcat_id")
    assert (last["flag_latest_message"] == 1).all()                 # the dataset's own flag says the same
    last["messages"] = df.groupby("satcat_id").size()
    confirmed = last["message_epoch"] > last["predicted_decay_epoch"]
    passed = at > last["predicted_decay_epoch"] + pd.to_timedelta(last["decay_window_minutes"], unit="m")
    tracked = last["object_name"].notna()
    last["state"] = "open"
    last.loc[passed & tracked, "state"] = "due"
    last.loc[passed & ~tracked, "state"] = "gone"
    last.loc[confirmed, "state"] = "down"
    last["shown_name"] = last["object_name"].fillna("Object " + last.index.astype(str).to_series(index=last.index))
    return last


@pytest.fixture(scope="module")
def soon(latest):
    """Objects with a forecast still open, soonest first. One past its window is not open (late, below)."""
    return latest[latest["state"] == "open"].sort_values("predicted_decay_epoch")


@pytest.fixture(scope="module")
def late(latest):
    """Objects past their window with no final message, still tracked, newest first."""
    return latest[latest["state"] == "due"].sort_values("predicted_decay_epoch", ascending=False)


@pytest.fixture(scope="module")
def downs(latest):
    """Objects confirmed down in the last 2 days, newest first."""
    since = forecast_time() - timedelta(days=2)
    d = latest[(latest["state"] == "down") & (latest["predicted_decay_epoch"] >= since)]
    return d.sort_values("predicted_decay_epoch", ascending=False)


@pytest.fixture()
def forecasts():
    from app.core.explore_forecasts import Forecasts
    return Forecasts(document(), elements())


# ---- the sample and the rules ------------------------------------------------------------------------------------

def test_the_sample_covers_every_state(latest, soon, late, downs):
    assert set(latest["state"]) == {"open", "due", "down", "gone"}
    assert len(soon) == 6 and len(late) == 2 and len(downs) == 3
    assert len(latest[latest["state"] == "down"]) > len(downs)       # one came down more than 2 days ago
    assert soon["flag_high_interest"].sum() >= 1 and (soon["object_type"] == "ROCKET BODY").any()


def test_states_follow_each_objects_latest_message(forecasts, latest):
    at = forecast_time()
    names = {"wide": "open", "narrow": "open"}
    for sid, row in latest.iterrows():
        o = forecasts.get(sid)
        state = forecasts.state(o, at)
        assert names.get(state, state) == row["state"], sid
        assert o["name"] == row["shown_name"] and len(o["msgs"]) == row["messages"], sid
        assert o["last"]["due"] == row["predicted_decay_epoch"].to_pydatetime(), sid
    assert [o["id"] for o in forecasts.soon(at)] == list(latest[latest["state"] == "open"]
                                                         .sort_values("predicted_decay_epoch").index)


def test_a_window_under_45_minutes_is_narrow_and_one_passed_is_due():
    """No real forecast of 5 Dec was that close, so two written here: the rule, at three times."""
    from app.core.explore_forecasts import Forecasts
    message = {"tip_message_id": 1, "satcat_id": 7, "object_name": "TEST", "object_type": "DEBRIS",
               "message_epoch": "2026-12-05T10:00:00", "predicted_decay_epoch": "2026-12-05T12:00:00",
               "decay_window_minutes": 30, "predicted_latitude": 1.0, "predicted_longitude": 2.0, "tip_inclination": 51.6,
               "decay_direction": "ascending", "next_report_hours": 0, "flag_high_interest": 0, "flag_latest_message": 1}
    f = Forecasts({"records": [message, {**message, "tip_message_id": 2, "satcat_id": 8, "decay_window_minutes": 46}]})
    assert f.state(f.get(7), datetime(2026, 12, 5, 11, 0)) == "narrow"
    assert f.state(f.get(8), datetime(2026, 12, 5, 11, 0)) == "wide"
    assert f.state(f.get(7), datetime(2026, 12, 5, 12, 30)) == "narrow"      # still inside the window
    assert f.state(f.get(7), datetime(2026, 12, 5, 12, 31)) == "due"
    gone = Forecasts({"records": [{**message, "object_name": None, "object_type": None}]})
    assert gone.state(gone.get(7), datetime(2026, 12, 5, 12, 31)) == "gone"
    assert gone.soon(datetime(2026, 12, 5, 12, 31)) == []


@pytest.mark.parametrize("east,expected", [(0.0, 0.0), (60.5, 60.5), (179.9, 179.9), (180.0, -180.0), (351.8, -8.2),
                                           (270.0, -90.0)])
def test_longitude_is_degrees_east_from_0_to_360(east, expected):
    """D-077: Space-Track's LON runs east from 0 to 360 (settled against the objects' own ground tracks)."""
    from app.core.explore_forecasts import east_west, f_place
    assert east_west(east) == pytest.approx(expected)
    assert f_place(10.0, east) == place(10.0, east)


# ---- the pages ---------------------------------------------------------------------------------------------------

def test_the_overview_is_re_entries_in_numbers_with_a_link_to_each_events_page(client, soon):
    """Look refresh (owner, 12 Dec 2026: Explore is aggregates, Events is dated records): /events/reentries is
    "Re-entries in numbers", and under its opening lines two link cards lead to the two Events pages, each with its
    count: the open forecasts (counted here with pandas) and the last 12 months' re-entries (the sample's dataset)."""
    from tests.app.test_explore_reentries import records
    html = fragment(client, "overview")
    words = visible(html)
    assert "Re-entries in numbers" in words
    cards = dict(re.findall(r'<a class="x-rx-golink" id="(rx-go-[a-z]+)" href="([^"]+)"', html))
    assert cards == {"rx-go-soon": "/events/reentries/soon", "rx-go-list": "/events/reentries/history"}
    assert f"{len(soon)} forecast{'' if len(soon) == 1 else 's'} open, from Space-Track" in words
    assert f"{len(records('reentries_recent')):,} in the last 12 months, on a globe and in a list" in words


def test_no_bar_chart_and_no_dead_buttons_on_the_forecast_pages(client, soon):
    """Every button on the pages selects an object the page holds (assets/09_explore.js fxPick; tried in the browser
    in tests/e2e/test_explore_forecasts.py), and every link leads to a page of this section, the globe or the
    object's own page."""
    html = fragment(client, "soon")
    picks = set(re.findall(r'data-fx-pick="(\d+)"', html))
    assert picks == {str(i) for i in soon.index}
    assert picks <= set(re.findall(r'data-fx-obj="(\d+)"', html))
    assert len(re.findall(r"<button\b", html)) == len(soon) == html.count('<button type="button" class="x-fx-row"')
    for part in ["overview", "soon"] + [f"soon/{i}" for i in soon.index]:
        for tag, href in re.findall(r'(<a\b[^>]*\bhref="([^"#][^"]*)"[^>]*>)', fragment(client, part)):   # links, not pictures
            if part == "overview" and href.startswith("https://"):
                # Re-entries in numbers is an Explore page: its questions and answers cite their published sources,
                # opened in a new tab
                assert 'target="_blank"' in tag and "noopener" in tag, tag
                continue
            # /events: the crumbs' Events link (D-115); /data/...: the page's "Get this data" button
            assert re.fullmatch(r"/data/[a-z_]+(\?[\w=&;%.,+-]+)?|/explore|/events|/events/reentries(/soon(/\d+)?|/history)?|/satellite/\d+|/sat_visualisation(#v=1&amp;sat=\d+|\?[\w=&;%.,+-]+)|/faq|/explore/[a-z-]+", href), (part, href)


def test_an_objects_page_gives_its_latest_forecast_and_every_message(client, latest):
    at = forecast_time()
    doc = pd.DataFrame(document()["records"])
    for sid, row in latest.iterrows():
        html = fragment(client, f"soon/{sid}")
        words = visible(html)
        when = stamp(row["predicted_decay_epoch"])
        big = re.search(r'id="fx-big">([^<]+)<', html).group(1)
        if row["state"] == "down":
            assert big == f"Came down {when} UTC" and "Came down" in visible(html.split('id="fx-name"')[1].split("</h1>")[0])
        elif row["state"] in ("due", "gone"):
            assert big == "Due: window passed"
            assert ("Due · awaiting confirmation" if row["state"] == "due" else "No longer tracked") in words
        else:
            assert big == f"{when} UTC, {window(row['decay_window_minutes'])}"
        assert f"SATCAT {sid}" in words and f"{row['messages']} message{'' if row['messages'] == 1 else 's'} from Space-Track" in words
        mine = doc[doc["satcat_id"] == sid]
        body = html.split('id="fx-messages"')[1].split("</tbody>")[0]
        assert body.count("<tr>") - 1 == len(mine)                       # one row per message (and the header's)
        for _, m in mine.iterrows():
            assert stamp(datetime.fromisoformat(m["message_epoch"])) in body
            assert place(m["predicted_latitude"], m["predicted_longitude"]) in body
            assert m["decay_direction"] in body                          # Space-Track's field, as given
        assert "Direction is Space-Track's field; the map does not use it" in words
        # the way to the globe and the object's page only while Space-Track still tracks it
        assert ('id="fx-open-globe"' in html) == ('id="fx-open-page"' in html) == bool(pd.notna(row["object_name"])), sid
        assert f"Space-Track: “{CAUTION}”" in words and CREDIT in words
    assert at == forecast_time()


def test_an_object_without_a_forecast_and_an_address_that_is_not_one(client):
    assert "No forecast for this object" in fragment(client, "soon/1")
    for part in ("nonsense", "soon/abc", "soon/1/2"):
        fragment(client, part, status=404)


def test_history_is_the_re_entered_objects_page_under_the_events_tabs(client):
    """Events > Re-entered objects (owner's picks C3 + D1 + P4, 13 Dec 2026): the two Events pages as two tabs and a
    link to Re-entries in numbers; then the heading, the intro and the About panel straight after it; then the globe's
    box with the self-hosted Cesium's address and the records the browser draws from, one per re-entry of the last 12
    months (the sample's dataset), newest first, with GCAT's place where it has one."""
    from tests.app.test_explore_reentries import records
    html = fragment(client, "history")
    tabs = re.findall(r'<a href="([^"]+)"( class="x-fx-on" aria-current="page")?>([^<]+)</a>', html.split("</nav>")[0].split("<nav", 1)[1])
    assert [(href, label, bool(on)) for href, on, label in tabs] == [
        ("/events/reentries/soon", "Coming down soon", False), ("/events/reentries/history", "Re-entered objects", True)]
    assert '<a href="/events">Events</a> <span>/</span> Re-entries' in html   # the crumbs open the Events page (D-115)
    assert 'id="x-fx-to-numbers" href="/explore/reentries"' in html or 'class="x-fx-numlink" id="fx-to-numbers" href="/explore/reentries"' in html
    body = html.split("</nav>", 1)[1]
    assert body.index("Re-entered objects</h1>") < body.index("x-rx-evlede") < body.index('id="rx-about"') < body.index('id="rx-ev2"')
    assert re.search(r'<details class="x-rx-about" id="rx-about">', body)          # folded: no "open"
    assert re.search(r'id="rx-ev2" data-cesium="[^"]*"', body)
    data = json.loads(re.search(r'<script type="application/json" id="rx-ev-data">(.*?)</script>', body, re.S).group(1)
                      .replace("<\\/", "</"))
    recent = pd.DataFrame(records("reentries_recent"))
    assert len(data["recs"]) == len(recent)
    cols = data["cols"]
    rows = [dict(zip(cols, r)) for r in data["recs"]]
    assert [r["date"][:10] for r in rows] == sorted((d[:10] for d in recent["descent_date"]), reverse=True)
    placed = recent.dropna(subset=["descent_longitude", "descent_latitude"])
    assert sum(r["lon"] is not None and r["lat"] is not None for r in rows) == len(placed)
    assert {r["satcat"] for r in rows if r["lon"] is not None} <= set(placed["satcat_id"]) | set(placed.get("satcat", []))


def test_each_address_fetches_its_part(callbacks, soon):
    for path, cid, part in (("/explore/reentries", "page-explore-reentries", "overview"),   # under History (D-123)
                            ("/events/reentries/soon", "page-explore-reentries-soon", "soon"),
                            ("/events/reentries/history", "page-explore-reentries-history", "history"),
                            (f"/events/reentries/soon/{soon.index[0]}", "page-explore-reentries-forecast", f"soon/{soon.index[0]}")):
        assert by_id(page(callbacks, path), cid)["props"]["data-st-fragment"] == BASE + part


# ---- the path: SatTrack's own calculation ------------------------------------------------------------------------

def ground_point(record, when):
    """Latitude and east longitude under an object, from sgp4 run directly on its element set: TEME turned by GMST
    (IAU 1982), the latitude made geodetic on the WGS 84 ellipsoid at the surface."""
    r = sgp4_teme_object(record, when)
    if r is None:
        return None
    x, y, z = (float(v) for v in r)
    jd = when.toordinal() + 1721424.5 + (when.hour + when.minute / 60 + when.second / 3600) / 24
    t = (jd - 2451545.0) / 36525
    gmst = (67310.54841 + (876600 * 3600 + 8640184.812866) * t + 0.093104 * t * t - 6.2e-6 * t ** 3) % 86400 / 240
    lon = (math.degrees(math.atan2(y, x)) - gmst + 180) % 360 - 180
    lat = math.degrees(math.atan(z / math.hypot(x, y) / (1 - 0.00669437999014)))
    return lat, lon


def apart(lat1, lon1, lat2, lon2):
    a, b, d = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    return math.degrees(math.acos(max(-1.0, min(1.0, math.sin(a) * math.sin(b) + math.cos(a) * math.cos(b) * math.cos(d)))))


@pytest.mark.parametrize("sid", [48572, 38248])
def test_the_path_is_the_objects_ground_track_and_passes_space_tracks_point(forecasts, latest, sid):
    at = forecast_time()
    o = forecasts.get(sid)
    record = next(r for r in elements() if r["satcat_id"] == sid)
    path = forecasts.path(o, at)
    row = latest.loc[sid]
    due = row["predicted_decay_epoch"].to_pydatetime()
    # the window either side of the forecast time, at most three orbits (less where sgp4 can no longer place it)
    assert path and max(abs(p[0]) for p in path) == min(row["decay_window_minutes"], 3 * record["orbital_period"])
    checked = 0
    for minutes, lon, lat in path[::12]:
        expected = ground_point(record, due + timedelta(minutes=minutes))
        if expected is None:
            continue
        assert apart(lat, lon, *expected) < 0.2, (sid, minutes)
        checked += 1
    assert checked > 10
    tip = (row["predicted_latitude"], (row["predicted_longitude"] + 180) % 360 - 180)   # east from 0 to 360
    assert min(apart(lat, lon, *tip) for _, lon, lat in path) < 1.5
    west = (row["predicted_latitude"], (-row["predicted_longitude"] + 180) % 360 - 180)  # read as west: not on the track
    near = [p for p in path if abs(p[0]) <= 15]
    assert min(apart(lat, lon, *west) for _, lon, lat in near) > 3


def test_no_path_without_an_element_set(client, soon):
    """The sample's objects dataset holds none of the forecast objects, so the app's own pages draw no path and say
    nothing about one; the band and Space-Track's point are still drawn."""
    from app.core.state import get_app_data
    f = get_app_data()["data"]["forecasts"]
    assert all(f.path(o, forecast_time()) == [] for o in f.objects.values())
    html = fragment(client, f"soon/{soon[soon['state'] == 'open'].index[0]}")
    assert "x-fx-path" not in html and "worked out by SatTrack" not in visible(html)
    assert 'class="x-fx-band"' in html and 'class="x-fx-ring"' in html


def test_with_element_sets_the_path_is_drawn_and_labelled(forecasts):
    from app.core.explore_forecasts import render_object
    html = render_object(forecasts, forecasts.get(48572), forecast_time())
    assert 'class="fx-path' in html and "Line: its path, worked out by SatTrack from the orbit." in html


# ---- nothing to show ---------------------------------------------------------------------------------------------

def test_no_forecasts_right_now(client, monkeypatch):
    from app.core.explore_forecasts import Forecasts
    from app.core.state import get_app_data
    doc = {**document(), "count": 0, "records": []}
    monkeypatch.setitem(get_app_data()["data"], "forecasts", Forecasts(doc, []))
    html = fragment(client, "soon")
    assert 'id="fx-none"' in html and "No forecasts right now." in visible(html)
    assert 'href="/events/reentries/history"' in html and "<button" not in html
    # the numbers page's link to the forecasts says there are none open
    assert "0 forecasts open, from Space-Track" in visible(fragment(client, "overview"))
    assert "coming down soon" not in client.get("/explore/fragment/summary").get_data(as_text=True)


def test_without_the_dataset_reentries_is_as_before(client, callbacks, monkeypatch):
    """An export without reentry_predictions (or one that cannot be read): the D-075 view at every address under
    /events/reentries, no forecast fragments, no line on the card or the home page."""
    from app.core.state import get_app_data
    monkeypatch.setitem(get_app_data()["data"], "forecasts", None)
    for part in ("overview", "soon", "history", "soon/38248"):
        fragment(client, part, status=404)
    for path in ("/explore/reentries", "/events/reentries/soon", "/events/reentries/history"):
        assert by_id(page(callbacks, path), "page-explore-reentries")["props"]["data-st-fragment"] == "/explore/fragment/reentries"
    summary = client.get("/explore/fragment/summary").get_data(as_text=True)
    assert "coming down soon" not in summary and "fx-soon" not in summary
    home = page(callbacks, "/")   # the front page: no re-entry story, no link to the forecasts
    assert by_id(home, "home-title") and not [h for h in links(home) if "reentries" in h]


def test_a_dataset_that_cannot_be_read_is_left_out():
    from app.core.state import _dataset_doc
    good = gzip.compress(json.dumps({"dataset": "reentry_predictions", "records": []}).encode())
    assert _dataset_doc({"gzip": {"body": good}}, "reentry_predictions") == {"dataset": "reentry_predictions", "records": []}
    assert _dataset_doc({"gzip": {"body": good}}, "objects") is None
    assert _dataset_doc({"gzip": {"body": b"not gzip"}}, "reentry_predictions") is None
    assert _dataset_doc(None, "reentry_predictions") is None


# ---- the other pages that mention forecasts ----------------------------------------------------------------------

def test_the_explore_card_and_the_home_row_count_the_forecasts(client, callbacks, soon):
    summary = client.get("/explore/fragment/summary").get_data(as_text=True)
    assert f'<span class="x-fx-soon" id="explore-card-forecasts">{len(soon)} coming down soon</span>' in summary
    assert "<!--fx-soon-->" not in summary
    home = page(callbacks, "/")   # the front page's re-entry story (D-129)
    assert f"{len(soon)} forecasts" in text(by_id(home, "home-pick-down"))
    go = by_id(home, "home-story-down-go")
    assert text(go) == f"See all {len(soon)} re-entry forecasts" and go["props"]["href"] == "/events/reentries/soon"


def test_the_satellite_page_section(forecasts, latest):
    from app.core.explore_forecasts import satellite_section
    at = forecast_time()
    since = at - timedelta(days=2)
    for sid, row in latest.iterrows():
        html = satellite_section(forecasts, sid, at)
        when = stamp(row["predicted_decay_epoch"])
        recent = row["predicted_decay_epoch"] >= since
        if row["state"] == "gone" or (row["state"] == "down" and not recent):
            assert html == "", sid
            continue
        line = re.search(r'id="sat-forecast">([^<]+)<', html).group(1)
        if row["state"] == "down":
            assert line == f"Came down {when} UTC (Space-Track&#x27;s final message)"
        elif row["state"] == "due":
            assert line == "Due: its forecast window has passed; awaiting confirmation"
        else:
            w = row["decay_window_minutes"]
            words = f"give or take {round(w / 60)} hours" if w >= 120 else f"give or take {w} minutes"
            assert line == f"Around {when} UTC, {words}"
        assert f'href="/events/reentries/soon/{sid}"' in html and "USSPACECOM via Space-Track.org, TIP message" in html
    assert satellite_section(forecasts, 25544, at) == "" and satellite_section(None, 38248, at) == ""


def test_a_satellites_own_page_shows_its_forecast(client, monkeypatch):
    """The sample's tracked objects have no forecast, so RISAT 1's real messages are given to one of them here."""
    from app.core.explore_forecasts import Forecasts
    from app.core.state import get_app_data
    from _support import objects_sample_ids
    sid = min(objects_sample_ids())
    plain = client.get(f"/satellite/{sid}").get_data(as_text=True)
    assert 'id="sat-sec-forecast"' not in plain
    doc = document()
    doc["records"] = [{**r, "satcat_id": sid} for r in doc["records"] if r["satcat_id"] == 38248]
    monkeypatch.setitem(get_app_data()["data"], "forecasts", Forecasts(doc, []))
    shown = client.get(f"/satellite/{sid}").get_data(as_text=True)
    last = max(doc["records"], key=lambda r: r["message_epoch"])
    assert 'id="sat-sec-forecast"' in shown
    assert f"Around {stamp(datetime.fromisoformat(last['predicted_decay_epoch']))} UTC" in shown
    assert f'href="/events/reentries/soon/{sid}"' in shown
    assert shown.index('id="sat-headline"') < shown.index('id="sat-sec-forecast"') < shown.index('id="sat-sec-cite"')


@pytest.mark.parametrize("minutes, value, label", [
    (300, "5 h", "to the next, ±13 h"),
    (20, "20 min", "to the next, ±13 h"),
    (-20, "20 min ago", "since the next was due, ±13 h"),
    (-180, "3 h ago", "since the next was due, ±13 h"),
])
def test_the_next_forecast_figure_reads_right_before_and_after_its_predicted_time(minutes, value, label):
    """'20 mago' on the live site (owner, 19 Dec 2026): stripping "in " out of "20 min ago" ate the "in" of "min"."""
    from app.core.explore_forecasts import f_next, f_next_stat
    at = datetime(2026, 12, 19, 12, 0)
    due = at + timedelta(minutes=minutes)
    assert f_next_stat(due, at, 13 * 60) == (value, label)
    assert "mago" not in f_next(due, at) and "mago" not in f_next_stat(due, at, 13 * 60)[0]
    assert f_next(due, at) == (f"in {value}" if minutes >= 0 else f"was due {value}")


# ---- forecasts whose time has passed (owner, 29 Dec 2026: "fix the overdue forecasts") ---------------------------

def message(sid, due, window=60, name="TEST", at="2026-12-03T06:00:00"):
    return {"tip_message_id": sid, "satcat_id": sid, "object_name": name, "object_type": "PAYLOAD", "message_epoch": at,
            "predicted_decay_epoch": due, "decay_window_minutes": window, "predicted_latitude": 1.0, "predicted_longitude": 2.0,
            "tip_inclination": 51.6, "decay_direction": "ascending", "next_report_hours": 0, "flag_high_interest": 0,
            "flag_latest_message": 1}


def test_the_headline_never_names_a_forecast_whose_time_has_passed():
    """Live on 28 Dec 2026: "35 forecasts; the next was due 9 h ago". The next is the first still ahead; one past its
    predicted time but inside its window could come down any time now, and one past its window is not counted."""
    from app.core.explore_forecasts import Forecasts, render_soon
    at = datetime(2026, 12, 5, 12, 0)
    F = Forecasts({"records": [message(1, "2026-12-04T12:00:00"), message(2, "2026-12-05T03:00:00", 960, "INSIDE"),
                               message(3, "2026-12-05T17:00:00", 120, "AHEAD")]})
    words = visible(render_soon(F, at))
    assert "2 open forecasts; the next in 5 h" in words and "was due" not in words
    assert "Any time now" in words and [o["id"] for o in F.soon(at)] == [2, 3] and [o["id"] for o in F.late(at)] == [1]
    only = Forecasts({"records": [message(2, "2026-12-05T03:00:00", 960, "INSIDE")]})
    assert Forecasts.next_down(only.soon(at), at)["id"] == 2 and Forecasts.next_down([], at) is None


def test_an_overdue_object_says_it_is_still_up_only_when_it_was_tracked_after_its_window():
    from app.core.explore_forecasts import Forecasts, render_soon
    at = datetime(2026, 12, 6, 12, 0)
    due = "2026-12-05T12:00:00"   # +/- 60 min: the window closed at 13:00
    F = Forecasts({"records": [message(1, due, name="SEEN"), message(2, due, name="BEFORE"), message(3, due, name="NONE")]},
                  [{"satcat_id": 1, "epoch": "2026-12-05T20:30:00.000000"}, {"satcat_id": 2, "epoch": "2026-12-05T12:59:00.000000"}])
    html = render_soon(F, at)
    rows = {re.search(r">(SEEN|BEFORE|NONE)<", r)[1]: visible(r) for r in re.findall(r"<tr>.*?</tr>", html) if "/soon/" in r}
    assert "Still in orbit on 5 Dec, 20:30" in rows["SEEN"]
    assert "No word yet" in rows["BEFORE"] and "No word yet" in rows["NONE"]


def test_overdue_objects_are_listed_apart_and_each_opens_its_forecast(client, late):
    html = fragment(client, "soon")
    part = html[html.index('id="fx-late"'):]
    assert re.findall(r'href="/events/reentries/soon/(\d+)"', part) == [str(i) for i in late.index]
    assert f"{len(late)} objects, not counted above" in visible(part)


def test_with_only_overdue_objects_the_page_still_lists_them():
    from app.core.explore_forecasts import Forecasts, render_soon
    html = render_soon(Forecasts({"records": [message(1, "2026-12-04T12:00:00")]}), datetime(2026, 12, 5, 12, 0))
    assert 'id="fx-late"' in html and "No forecasts right now" not in html and 'id="fx-timeline"' not in html
