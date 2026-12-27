"""Upcoming launches (D-118; owner's picks 23 Dec 2026: source=B Launch Library 2, horizon=30+later, layout=B,
payload=show): the Events page's Coming up strip and Events > Upcoming launches (/events/launches), through the router
callback, on the sample (Launch Library 2's upcoming list of 23 Dec 2026, 17:33 UTC, 99 launches not yet flown; the
launches' clock frozen 20 minutes after it, tests/app/conftest.py).

Expected values are worked out here from the sample file with plain json and datetime, never with app/core/launches.py:
which launches are still to come and in the next 30 days, how exactly each time is shown (LL2's net_precision), unknown
payloads, the months under After that, the credit with its fetch time, the out-of-date and missing-data
pages, the route, the menu item, the lit menu, the sitemap and the Sources entry. The words module's rules on made-up
records: the unit tests at the end. Layout, sizes and overflow: tests/e2e/test_launches.py.
"""
import gzip
import json
from datetime import datetime, timedelta

import pytest

from _support import APP_DATA_DIR, frozen_datetime, launches_time
from app.core import launches as launch_list
from tests.app.test_pages import by_id, links, page, prose, text, walk

DAY_PRECISIONS = ("SEC", "MIN", "HR", "DAY")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def sample():
    return json.loads(gzip.decompress((APP_DATA_DIR / "launches_upcoming.json.gz").read_bytes()))


def t(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S")


def ends(r):
    """When a launch's date has passed, worked out here: an hour after a time, the end of its day, month, quarter, half
    or year."""
    net, p = t(r["ll2_net"]), r["ll2_net_precision"]
    if p in ("SEC", "MIN", "HR"):
        return net + timedelta(hours=1)
    if p == "DAY":
        return datetime(net.year, net.month, net.day) + timedelta(days=1)
    last = {"M": net.month, "Q1": 3, "Q2": 6, "Q3": 9, "Q4": 12, "H1": 6, "H2": 12, "FY": 12}[p]
    return datetime(net.year + last // 12, last % 12 + 1, 1)


@pytest.fixture(scope="module")
def expected():
    at = launches_time()
    doc = sample()
    recs = sorted(doc["records"], key=lambda r: (r["ll2_net"], r["ll2_rocket_full_name"] or "", r["ll2_launch_id"]))
    ahead = [r for r in recs if ends(r) > at]
    end = at + timedelta(days=30)
    soon = [r for r in ahead if r["ll2_net_precision"] in DAY_PRECISIONS and t(r["ll2_net"]) < end]
    months = [r for r in ahead if r["ll2_net_precision"] == "M" and t(r["ll2_net"]).replace(day=1) < end]
    later = [r for r in ahead if r not in soon and r not in months]
    return {"at": at, "all": ahead, "soon": soon, "months": months, "later": later,
            "fetched": t(doc["records"][0]["fetched_at"])}


def row_when(r):
    """A row's date under After that, worked out here."""
    net, p = t(r["ll2_net"]), r["ll2_net_precision"]
    part = {"M": "Day not set", "Q1": f"Jan to Mar {net.year}", "Q2": f"Apr to Jun {net.year}", "Q3": f"Jul to Sep {net.year}",
            "Q4": f"Oct to Dec {net.year}", "H1": f"First half {net.year}", "H2": f"Second half {net.year}", "FY": f"Fiscal year {net.year}"}
    return part.get(p) or f"{net:%a} {net.day} {net:%b}"


def plural(n):
    return f"{n} launch" if n == 1 else f"{n} launches"


def classed(tree, name):
    return [n for n in walk(tree) if name in (n.get("props", {}).get("className") or "").split()]


def rows(tree):
    """Every launch on the page: those shown one at a time, then those under their month."""
    return classed(tree, "st-la-one") + classed(tree, "st-la-row")


# ---- the sample ---------------------------------------------------------------------------------------------------

def test_the_sample_is_the_23_dec_list_with_every_kind_of_date(expected):
    precisions = {r["ll2_net_precision"] for r in expected["all"]}
    assert {"SEC", "MIN", "HR", "DAY", "M"} <= precisions and precisions & {"Q1", "Q2", "Q3", "Q4", "H1", "H2", "FY"}
    assert expected["fetched"] == datetime(2026, 12, 23, 17, 33, 11)
    assert len(expected["soon"]) >= 4 and expected["later"]
    assert any(r["flag_payload_announced"] == 0 for r in expected["soon"])


# ---- the Upcoming launches row on /events (D-121: every kind of event one row, launches first, always shown) --------

def launch_row(callbacks):
    return by_id(page(callbacks, "/events"), "events-card-launch-go")


def row_text(callbacks):
    r = launch_row(callbacks)
    return prose(r["props"]["children"][1]), prose(r["props"]["children"][2]), r["props"]["href"]


def test_the_launches_row_leads_with_the_30_day_figure_and_the_next_launch(callbacks, expected):
    p = page(callbacks, "/events")
    rows = [n["props"]["id"] for n in walk(p) if (n.get("props", {}).get("className") or "").startswith("st-ev-row ")]
    assert rows[0] == "events-card-launch-go"   # first, at the same level as the others
    line, fig, href = row_text(callbacks)
    n = len(expected["soon"]) + len(expected["months"])
    r = expected["soon"][0]
    mission = r["ll2_mission_name"] if r["flag_payload_announced"] else "Payload not announced"
    assert line.startswith("Upcoming launches Next: ") and line.endswith(f", {r['ll2_rocket_full_name']}, {mission}")
    assert fig == f"{n:,} launches in 30 days" and href == "/events/launches"
    assert prose(by_id(p, "events-lede")) == (
        "What is going up, what is coming down, what is passing close, and which satellites changed orbit.")


def test_the_events_credits_name_launch_library_2_with_the_fetch_time(callbacks):
    credit = prose(by_id(page(callbacks, "/events"), "events-credits"))
    assert "Upcoming launches: Launch Library 2 (The Space Devs), as of 23 Dec 2026, 17:33 UTC" in credit


def test_without_the_dataset_the_row_stays_and_says_so(callbacks, monkeypatch):
    from app.core.state import get_app_data
    monkeypatch.setitem(get_app_data()["data"], "launches", None)
    p = page(callbacks, "/events")
    assert row_text(callbacks) == ("Upcoming launches Schedule not available right now", "\u2013 launches in 30 days",
                                   "/events/launches")
    assert "Launch Library 2" not in prose(by_id(p, "events-sources"))
    assert prose(by_id(page(callbacks, "/events/launches"), "launches-none")) == "The launch schedule isn't available right now."


def test_a_list_older_than_48_hours_is_not_shown(callbacks, monkeypatch, expected):
    monkeypatch.setattr(launch_list, "datetime", frozen_datetime(expected["fetched"] + timedelta(hours=48, minutes=1)))
    assert row_text(callbacks)[0] == "Upcoming launches Schedule not shown: last fetched 23 Dec 2026, 17:33 UTC"
    p = page(callbacks, "/events/launches")
    assert prose(by_id(p, "launches-none")) == (
        "The launch schedule is out of date: it was last fetched on 23 Dec 2026, 17:33 UTC, so it isn't shown.")
    assert not rows(p)
    monkeypatch.setattr(launch_list, "datetime", frozen_datetime(expected["fetched"] + timedelta(hours=47)))
    assert row_text(callbacks)[0].startswith("Upcoming launches Next: ")


def test_the_as_of_line_turns_amber_after_12_hours(callbacks, monkeypatch, expected):
    """The page always says when the schedule was fetched; past 12 hours (two missed 6-hourly fetches) the line is
    amber and says for how long, and the Events row says how old its schedule is; at 48 hours the list goes (above)."""
    p = page(callbacks, "/events/launches")
    line = by_id(p, "launches-asof")
    assert prose(line) == "Schedule as of 23 Dec 2026, 17:33 UTC" and "st-ev-lasof-late" not in line["props"]["className"]
    assert "schedule as of" not in row_text(callbacks)[0]
    monkeypatch.setattr(launch_list, "datetime", frozen_datetime(expected["fetched"] + timedelta(hours=12)))
    assert "st-ev-lasof-late" not in by_id(page(callbacks, "/events/launches"), "launches-asof")["props"]["className"]
    monkeypatch.setattr(launch_list, "datetime", frozen_datetime(expected["fetched"] + timedelta(hours=14, minutes=5)))
    line = by_id(page(callbacks, "/events/launches"), "launches-asof")
    assert "st-ev-lasof-late" in line["props"]["className"]
    assert prose(line) == "Schedule as of 23 Dec 2026, 17:33 UTC, not updated for 14 hours"
    assert row_text(callbacks)[0].endswith("(schedule as of 23 Dec 2026, 17:33 UTC)")


# ---- Events > Upcoming launches -----------------------------------------------------------------------------------

def test_the_page_has_its_breadcrumb_and_title(callbacks):
    p = page(callbacks, "/events/launches")
    assert p["props"]["id"] == "page-events-launches"
    crumbs = by_id(p, "launches-crumbs")
    assert prose(crumbs) == "Events /" and links(crumbs) == ["/events"]
    assert text(by_id(p, "launches-title")) == "Upcoming launches"
    assert page(callbacks, "/events/launches/")["props"]["id"] == "page-events-launches"


def test_the_next_30_days_come_one_at_a_time_soonest_first(callbacks, expected):
    section = by_id(page(callbacks, "/events/launches"), "launches-next")
    ones, marks = classed(section, "st-la-one"), classed(section, "st-la-mark")
    ids = [r["ll2_launch_id"] for r in expected["soon"]]
    assert [n["props"]["data-launch"] for n in ones] == ids == [n["props"]["data-launch"] for n in marks]
    assert [("is-on" in n["props"]["className"]) for n in ones] == [True] + [False] * (len(ones) - 1)
    for i, (n, r) in enumerate(zip(ones, expected["soon"])):
        net, p, words = t(r["ll2_net"]), r["ll2_net_precision"], prose(n)
        days = (net.date() - expected["at"].date()).days
        day = "today" if days == 0 else "tomorrow" if days == 1 else f"on {net:%a} {net.day} {net:%B}"
        clock = {"HR": f" at about {net:%H:%M} UTC", "DAY": ", time not set"}.get(p, f" at {net:%H:%M} UTC")
        assert words.startswith(f"{r['ll2_rocket_full_name']} lifts off {day}{clock}")
        assert (r["ll2_mission_name"] if r["flag_payload_announced"] else "Its payload hasn’t been announced.") in words
        assert f"from {r['ll2_location_name']}." in words
        assert ("date is likely" in words) == (r["ll2_status_code"] == "TBC") and ("date isn’t confirmed" in words) == (r["ll2_status_code"] == "TBD")
        assert ("Purpose: " in words) == (r["ll2_mission_type"] != "Unknown")
        timed = p != "DAY"   # a countdown and a calendar entry only where there is a time
        assert len(classed(n, "st-la-count")) == int(timed) and len(classed(n, "st-la-go")) == int(timed)
        assert prose(marks[i]) == f"{net.day} {net:%b} {r['ll2_rocket_full_name']}"


def test_a_launch_that_has_passed_its_hour_is_gone(callbacks, expected):
    """The sample's Electron of 05:16 UTC on 23 Dec flew (LL2: Success), so the pipeline dropped it; a launch timed
    before the clock less an hour isn't listed either. Every other launch is on the page once."""
    names = {r["ll2_launch_id"] for r in sample()["records"] if ends(r) <= expected["at"]}
    on_page = [n["props"]["data-launch"] for n in rows(page(callbacks, "/events/launches"))]
    assert not names & set(on_page)
    assert sorted(on_page) == sorted(r["ll2_launch_id"] for r in expected["all"])


def test_after_that_is_month_by_month_with_the_undated_last(callbacks, expected):
    """Owner, 27 Dec 2026: month by month, no months grouped together. A launch LL2 gives no month is in none."""
    section = by_id(page(callbacks, "/events/launches"), "launches-later")
    months, vague = {}, []
    for r in expected["months"] + expected["later"]:
        net = t(r["ll2_net"])
        if r["ll2_net_precision"] in DAY_PRECISIONS + ("M",):
            months.setdefault((net.year, net.month), []).append(r)
        else:
            vague.append(r)
    want = [(f"{MONTHS[m - 1]} {y}", rs) for (y, m), rs in sorted(months.items())] + [("Month not set yet", vague)]
    got = classed(section, "st-la-month")
    assert [prose(next(n for n in walk(g) if n.get("type") == "Summary")) for g in got] == [f"{h} {plural(len(rs))}" for h, rs in want]
    for g, (_, rs) in zip(got, want):
        rows_, by = classed(g, "st-la-row"), {r["ll2_launch_id"]: r for r in rs}
        assert len(rows_) == len(rs)
        for n in rows_:
            r = by[n["props"]["data-launch"]]
            assert prose(n).startswith(f"{row_when(r)} {r['ll2_rocket_full_name']}") and r["ll2_location_name"] in prose(n)
        ends_ = [ends(by[n["props"]["data-launch"]]) for n in rows_]
        assert g is not got[-1] or ends_ == sorted(ends_)   # the undated: soonest end first
        assert len(classed(g, "st-la-all")) == int(len(rs) > 5) and len(classed(g, "is-extra")) == max(0, len(rs) - 5)


def test_every_launch_says_where_it_is_heading_or_why_no_path_is_drawn(callbacks):
    from app.core.state import get_app_data
    held = get_app_data()["data"]["launches"]
    for r in held.records:
        words = launch_list.orbit_words(r)
        assert ("no path is drawn" in words.lower()) == (r["estimate"] is None), words
        assert words.endswith(".") and "None" not in words


def test_the_page_credits_its_sources(callbacks):
    p = page(callbacks, "/events/launches")
    assert prose(by_id(p, "launches-credit")).startswith("Upcoming launches: Launch Library 2 (The Space Devs), as of 23 Dec 2026, 17:33 UTC.")
    assert "must not be used for conjunction" in prose(by_id(p, "launches-credit"))
    about = prose(by_id(p, "launches-src-pop"))
    for words in ("Times are UTC", "USSPACECOM via Space-Track.org", "GCAT (J. McDowell, planet4589.org), CC BY 4.0"):
        assert words in about
    assert "our estimate" in prose(by_id(p, "launches-note"))
    assert "https://thespacedevs.com/llapi" in links(by_id(p, "launches-sources"))


def test_a_launch_downloads_as_a_calendar_file(client, expected):
    r = next(r for r in expected["soon"] if r["ll2_net_precision"] != "DAY")
    got = client.get(f"/events/launches/{r['ll2_launch_id']}.ics")
    assert got.status_code == 200 and got.mimetype == "text/calendar" and "attachment" in got.headers["Content-Disposition"]
    body = got.get_data(as_text=True)
    assert all(len(line.encode()) <= 75 for line in body.split("\r\n")) and "\n" not in body.replace("\r\n", "")
    lines = body.replace("\r\n ", "").split("\r\n")
    assert f"DTSTART:{t(r['ll2_net']):%Y%m%dT%H%M%SZ}" in lines and "TRIGGER:-PT30M" in lines and f"UID:{r['ll2_launch_id']}@sattrackapp.com" in lines
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-2:] == ["END:VCALENDAR", ""]


def test_no_calendar_file_without_a_time_or_for_an_unknown_launch(client, expected):
    undated = next(r for r in expected["all"] if r["ll2_net_precision"] == "M")
    assert client.get(f"/events/launches/{undated['ll2_launch_id']}.ics").status_code == 404
    assert client.get("/events/launches/nothing.ics").status_code == 404


def test_calendar_text_is_escaped():
    r = launch_list.Launches({"records": [rec("2027-03-02T14:25:00", mission="A, B; C\\D", id="x")]}).records[0]
    assert "SUMMARY:Rocket launch: A\\, B\\; C\\\\D\r\n" in launch_list.calendar(r, AT)


def test_a_month_with_nothing_soon_says_so(callbacks, monkeypatch):
    from app.core.state import get_app_data
    only = launch_list.Launches({"records": [{**rec("2027-06-30T00:00:00", "M"), "fetched_at": "2026-12-23T17:33:11"}]})
    monkeypatch.setitem(get_app_data()["data"], "launches", only)
    p = page(callbacks, "/events/launches")
    assert "No launch has a day set in the next 30 days." in prose(by_id(p, "launches-next"))
    assert len(rows(p)) == 1 and "1 more launch planned." in prose(by_id(p, "launches-later"))


def test_without_the_dataset_the_page_says_so(callbacks, monkeypatch):
    from app.core.state import get_app_data
    monkeypatch.setitem(get_app_data()["data"], "launches", None)
    p = page(callbacks, "/events/launches")
    assert prose(by_id(p, "launches-none")) == "The launch schedule isn't available right now."
    assert "Launch Library 2" in prose(by_id(p, "launches-credit"))


def test_the_page_answers_200(client):
    assert client.get("/events/launches").status_code == 200


# ---- routing, the menu, the sitemap and Sources --------------------------------------------------------------------

def test_the_page_lights_the_events_label(callbacks):
    status, out = callbacks.call("nav-home", "url.pathname", **{"url.pathname": "/events/launches"})
    assert status == 200
    assert out["nav-events.active"] is True and out["nav-history.active"] is False


def test_upcoming_launches_is_one_click_from_events_and_in_search(monkeypatch):
    """Its row on /events, its entry in the Events preview menu and in search: always, data or not (owner, 24 Dec 2026)."""
    import json
    from plotly.utils import PlotlyJSONEncoder
    import app.layouts.layout_events as layout_events
    from app.core.state import get_app_data
    from app.layouts.layout_navbar import preview_items, search_extras
    monkeypatch.setitem(get_app_data()["data"], "launches", None)
    assert {"name": "Upcoming launches", "href": "/events/launches", "words": "launches rockets coming up schedule"} \
        in json.loads(search_extras())["pages"]
    assert preview_items("nav-events", "/events")[0] == {"id": "nav-events-pv-launches", "label": "Upcoming launches",
                                                         "href": "/events/launches"}
    tree = json.dumps(layout_events.create_events_entry_layout(), cls=PlotlyJSONEncoder)
    assert '"id": "events-card-launch-go"' in tree and '"/events/launches"' in tree


def test_the_sitemap_lists_the_page(client):
    assert "<loc>https://www.sattrackapp.com/events/launches</loc>" in client.get("/sitemap.xml").get_data(as_text=True)


def test_sources_keeps_its_promise_and_names_launch_library_2_on_its_own_line(callbacks):
    """Owner's wording option (b), 23 Dec 2026: the promise is unchanged, the compiled schedule on a line of its own."""
    p = page(callbacks, "/sources")
    assert "SatTrack takes its data only from the original publishers" in prose(p)
    line = by_id(p, "sources-launches")
    assert prose(line).startswith("Upcoming launches: Launch Library 2 (The Space Devs), a compiled schedule.")
    assert links(line) == ["https://thespacedevs.com"]


def test_page_for_routes_only_the_launches_page_to_events():
    from app.callbacks.callback_navbar import page_for, section_for
    assert page_for("/events/launches") == "events" and page_for("/events/launches/") == "events"
    assert section_for("/events/launches") == "events"
    assert page_for("/events/launches/x") == "explore"   # no such page: the Explore summary, as any unknown address


# ---- the rules, on made-up records --------------------------------------------------------------------------------

def rec(net, precision="MIN", status="Go", mission="Demo", announced=1, **kw):
    return {"ll2_launch_id": kw.get("id", net), "ll2_net": net, "ll2_net_precision": precision,
            "ll2_status_code": status, "ll2_status_name": kw.get("status_name"), "ll2_rocket_full_name": "Rocket",
            "ll2_mission_name": mission, "flag_payload_announced": announced, "flag_date_confirmed": int(status == "Go"),
            "ll2_location_name": "Site", "ll2_orbit_name": kw.get("orbit"), "fetched_at": "2027-03-01T00:00:00"}


AT = datetime(2027, 3, 1, 12, 0)


def test_each_date_stays_listed_until_its_period_ends():
    doc = {"records": [rec("2027-03-01T10:30:00", "MIN", id="a"),     # 90 minutes ago: gone
                       rec("2027-03-01T11:30:00", "MIN", id="b"),     # 30 minutes ago: still listed
                       rec("2027-03-01T00:00:00", "DAY", id="c"),     # today, no time: listed until midnight
                       rec("2027-02-01T00:00:00", "M", id="d"),       # February: gone
                       rec("2027-01-01T00:00:00", "Q1", id="e")]}     # first quarter: until 1 April
    assert [r["id"] for r in launch_list.Launches(doc).upcoming(AT)] == ["e", "c", "b"]


def test_words_follow_the_precision():
    words = [launch_list.time_words(launch_list.Launches({"records": [rec("2027-03-02T14:25:00", p)]}).records[0])
             for p in ("SEC", "MIN", "HR", "DAY", "M", "Q2", "H2", "FY")]
    assert words == ["14:25 UTC", "14:25 UTC", "about 14:25 UTC", "Time not set", "Day not set", "Second quarter",
                     "Second half", "Fiscal year"]


def test_a_row_gives_its_date_as_exactly_as_it_is_known():
    want = {"MIN": "Mon 8 Feb", "HR": "Mon 8 Feb", "DAY": "Mon 8 Feb", "M": "Day not set", "Q1": "Jan to Mar 2027",
            "H2": "Second half 2027", "FY": "Fiscal year 2027"}
    ls = launch_list.Launches({"records": [rec("2027-02-08T03:30:00", p, id=p) for p in want]})
    assert {r["id"]: launch_list.row_words(r) for r in ls.records} == want
    assert launch_list.count_words(1) == "1 launch" and launch_list.count_words(8) == "8 launches"


def test_the_words_for_how_sure_and_what_for():
    def one(**kw):
        return launch_list.Launches({"records": [{**rec("2027-03-02T00:00:00", **{k: v for k, v in kw.items() if k != "kind"}), "ll2_mission_type": kw.get("kind")}]}).records[0]
    assert launch_list.sure_words(one(status="Hold")) == " The launch is on hold." and launch_list.sure_words(one()) == ""
    assert launch_list.purpose_words(one(kind="Government/Top Secret")) == "Purpose: government or top secret"
    assert launch_list.purpose_words(one(kind="Earth Science")) == "Purpose: Earth science"
    assert launch_list.purpose_words(one(kind="Unknown")) is None and one(orbit="Unknown")["orbit"] is None


def test_a_month_starting_after_30_days_goes_to_later():
    doc = {"records": [rec("2027-03-15T00:00:00", "M", id="mar"), rec("2027-04-01T00:00:00", "M", id="apr"),
                       rec("2027-03-31T11:00:00", "MIN", id="m31"), rec("2027-04-02T00:00:00", "DAY", id="a2")]}
    soon, months, later = launch_list.Launches(doc).split(AT)
    assert [r["id"] for r in soon] == ["m31"] and [r["id"] for r in months] == ["mar"]
    assert [r["id"] for r in later] == ["apr", "a2"]
    assert [(h, [r["id"] for r in rs]) for h, rs in launch_list.month_groups(months + later)] == [
        ("March 2027", ["mar"]), ("April 2027", ["a2", "apr"])]   # a launch with a day before one without


def test_fresh_only_within_48_hours():
    ls = launch_list.Launches({"records": [rec("2027-03-02T00:00:00")]})
    assert ls.fresh(datetime(2027, 3, 3, 0, 0)) and not ls.fresh(datetime(2027, 3, 3, 0, 1))
    assert launch_list.shown(None, AT) is None and launch_list.load(None) is None
    assert launch_list.Launches({"records": []}).fresh(AT) is False
