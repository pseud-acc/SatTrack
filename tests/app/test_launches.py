"""Upcoming launches (D-118; owner's picks 23 Dec 2026: source=B Launch Library 2, horizon=30+later, layout=B,
payload=show): the Events page's Coming up strip and Events > Upcoming launches (/events/launches), through the router
callback, on the sample (Launch Library 2's upcoming list of 23 Dec 2026, 17:33 UTC, 99 launches not yet flown; the
launches' clock frozen 20 minutes after it, tests/app/conftest.py).

Expected values are worked out here from the sample file with plain json and datetime, never with app/core/launches.py:
which launches are still to come and in the next 30 days, how exactly each time is shown (LL2's net_precision), unknown
payloads, the order of the list and its headings, how firm each date is, the credit with its fetch time, the out-of-date and
missing-data pages, the route, the menu item, the lit menu, the sitemap and the Sources entry. The words module's rules on made-up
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


def heading_of(r):
    """The heading a launch comes under, worked out here: its month, or the longer period LL2 gives."""
    net, p = t(r["ll2_net"]), r["ll2_net_precision"]
    span = {"Q1": (1, 3), "Q2": (4, 6), "Q3": (7, 9), "Q4": (10, 12), "H1": (1, 6), "H2": (7, 12)}.get(p)
    if span:
        return f"{MONTHS[span[0] - 1]} to {MONTHS[span[1] - 1]} {net.year}"
    return f"Some time in {net.year}" if p == "FY" else f"{MONTHS[net.month - 1]} {net.year}"


def classed(tree, name):
    return [n for n in walk(tree) if name in (n.get("props", {}).get("className") or "").split()]


def rows(tree):
    """Every launch on the page, in order: one block each, its row and its details."""
    return classed(tree, "st-ln-item")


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

def test_the_page_has_its_breadcrumb_and_title(callbacks, monkeypatch):
    """The heading is what the page says first; the page's name is in the breadcrumb. Without past launches it is the heading."""
    from app.core.state import get_app_data
    p = page(callbacks, "/events/launches")
    assert p["props"]["id"] == "page-events-launches"
    crumbs = by_id(p, "launches-crumbs")
    assert prose(crumbs) == "Events / Launches" and links(crumbs) == ["/events"]
    assert text(by_id(p, "launches-title")).startswith("A rocket sets off for orbit about every ")
    assert page(callbacks, "/events/launches/")["props"]["id"] == "page-events-launches"
    monkeypatch.setitem(get_app_data()["data"], "launch_records", None)
    assert text(by_id(page(callbacks, "/events/launches"), "launches-title")) == "Upcoming launches"


def test_every_launch_is_listed_once_soonest_first_under_its_month(callbacks, expected):
    """By the end of the time each is known to, so within a month a launch with a day comes before one without."""
    section = by_id(page(callbacks, "/events/launches"), "launches-next")
    listed = rows(section)
    by = {r["ll2_launch_id"]: r for r in expected["all"]}
    ids = [n["props"]["data-launch"] for n in listed]
    assert sorted(ids) == sorted(by)
    assert [ends(by[i]) for i in ids] == sorted(ends(by[i]) for i in ids)
    blocks = next(n for n in walk(section) if n.get("props", {}).get("id") == "launch-rows")["props"]["children"]
    heading = None
    for block in blocks:
        name = block["props"].get("className") or ""
        if "st-ln-mo" in name:
            assert prose(block) != heading   # one heading for each run of launches
            heading = prose(block)
        elif "st-ln-item" in name:
            assert heading == heading_of(by[block["props"]["data-launch"]])
    assert len([b for b in blocks if "is-more" in (b["props"].get("className") or "") and "st-ln-item" in b["props"]["className"]]) == len(ids) - 10
    assert text(by_id(section, "launch-all")) == f"Show all {len(ids)}"


def test_each_row_says_when_how_firm_what_and_where(callbacks, expected):
    by = {r["ll2_launch_id"]: r for r in expected["all"]}
    p = page(callbacks, "/events/launches")
    for i, block in enumerate(rows(p)):
        r = by[block["props"]["data-launch"]]
        net, known = t(r["ll2_net"]), r["ll2_net_precision"]
        button, details = block["props"]["children"]
        words, more = prose(button), prose(details)
        when = "No day yet" if known not in DAY_PRECISIONS else f"{net.day} {net:%b} " + (
            "No time yet" if known == "DAY" else f"{'about ' if known == 'HR' else ''}{net:%H:%M} UTC")
        firm = ({"Go": "Confirmed", "TBC": "Likely", "Hold": "On hold"}.get(r["ll2_status_code"], "Not confirmed") if known in DAY_PRECISIONS
                else "Month only" if known == "M" else {"Q": "Three-month period", "H": "Half-year only"}.get(known[0], "Year only"))
        assert words.startswith(f"{when} {firm} {r['ll2_rocket_full_name']}"), words
        assert (r["ll2_mission_name"] if r["flag_payload_announced"] else "Payload not announced") in words and r["ll2_location_name"] in words
        assert button["props"]["aria-expanded"] == ("true" if i == 0 else "false") and bool(details["props"].get("hidden")) == (i > 0)
        timed = known in ("SEC", "MIN", "HR")   # a countdown and a calendar entry only where there is a time
        assert len([n for n in classed(details, "st-ln-cd") if n["props"].get("data-net")]) == int(timed) == len(classed(details, "st-la-go"))
        assert "On board" in more and "The date" in more
        assert ("No day has been named yet." in more) == (known not in DAY_PRECISIONS)
        assert ("isn’t confirmed" in more) == (known in DAY_PRECISIONS and r["ll2_status_code"] == "TBD")


def test_a_launch_that_has_passed_its_hour_is_gone(callbacks, expected):
    """The sample's Electron of 05:16 UTC on 23 Dec flew (LL2: Success), so the pipeline dropped it; a launch timed
    before the clock less an hour isn't listed either."""
    names = {r["ll2_launch_id"] for r in sample()["records"] if ends(r) <= expected["at"]}
    assert not names & {n["props"]["data-launch"] for n in rows(page(callbacks, "/events/launches"))}


def test_the_filters_list_every_purpose_and_rocket_with_its_count(callbacks):
    p = page(callbacks, "/events/launches")
    for ident, field, everything in (("launch-purpose", "data-purpose", "Any purpose"), ("launch-rocket", "data-group", "Any rocket")):
        held = [n["props"][field] for n in rows(p)]
        options = {o["props"]["value"]: o["props"]["children"] for o in by_id(p, ident)["props"]["children"]}
        assert options.pop("") == f"{everything} ({len(held)})"
        assert options == {v: f"{v} ({held.count(v)})" for v in set(held)}
    assert "Falcon 9" in {n["props"]["data-group"] for n in rows(p)}   # LL2 calls it "Falcon 9 Block 5"


def test_every_launch_says_what_its_line_is_or_why_there_is_none(callbacks):
    from app.core.state import get_app_data
    held = get_app_data()["data"]["launches"]
    for r in held.records:
        first, rest = launch_list.path_words(r)
        assert (first in ("No path drawn.", "Not on the globe.")) == (r["estimate"] is None), (first, rest)
        assert rest.endswith(".") and "None" not in first + rest


def test_the_page_credits_its_sources(callbacks):
    p = page(callbacks, "/events/launches")
    assert prose(by_id(p, "launches-credit")).startswith("Upcoming launches: Launch Library 2 (The Space Devs), as of 23 Dec 2026, 17:33 UTC. "
                                                         "Past launches: GCAT (J. McDowell, planet4589.org), CC BY 4.0, to ")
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


def test_one_launch_with_only_its_month_reads_well(callbacks, monkeypatch):
    from app.core.state import get_app_data
    only = launch_list.Launches({"records": [{**rec("2027-06-30T00:00:00", "M"), "fetched_at": "2026-12-23T17:33:11"}]})
    monkeypatch.setitem(get_app_data()["data"], "launches", only)
    p = page(callbacks, "/events/launches")
    assert prose(by_id(p, "launch-count")) == "1 launch is planned." and len(rows(p)) == 1
    assert "Next up is" not in prose(by_id(p, "launches-lede"))   # nobody has named its day
    assert not [n for n in walk(p) if n.get("props", {}).get("id") == "launch-all"]


def test_a_schedule_with_nothing_planned_says_so(callbacks, monkeypatch):
    from app.core.state import get_app_data
    gone = launch_list.Launches({"records": [{**rec("2026-01-01T00:00:00"), "fetched_at": "2026-12-23T17:33:11"}]})
    monkeypatch.setitem(get_app_data()["data"], "launches", gone)
    assert prose(by_id(page(callbacks, "/events/launches"), "launches-none")) == "No launch is planned in our schedule right now."


def test_each_page_stays_when_the_others_data_is_missing(callbacks, monkeypatch):
    """Coming up reads the schedule, Rockets and failures the past launches (two pages since D-143)."""
    from app.core.state import get_app_data
    held = get_app_data()["data"]
    listed = held["launches"]
    ids = lambda p: {n["props"]["id"] for n in walk(p) if n.get("props", {}).get("id")}  # noqa: E731
    both = ids(page(callbacks, "/events/launches"))
    assert {"launches-next", "launch-rows", "launch-pane-why", "launch-pane-firm", "launch-go-last", "launch-go-high"} <= both
    rockets = "/events/launches/rockets"
    assert {"launches-reliability", "launches-failures", "launches-lede"} <= ids(page(callbacks, rockets)) and not {"launches-next", "launches-reliability"} <= both
    monkeypatch.setitem(held, "launches", None)
    past = ids(page(callbacks, "/events/launches"))
    assert {"launches-reliability", "launches-failures"} <= ids(page(callbacks, rockets))
    assert "launches-none" in past and not {"launch-rows", "launch-pane-firm", "launch-go-next"} & past
    monkeypatch.setitem(held, "launches", listed)
    monkeypatch.setitem(held, "launch_records", None)
    p = page(callbacks, "/events/launches")
    alone = ids(p)
    assert {"launches-next", "launch-rows", "launch-pane-firm"} <= alone and not {"launch-pane-why", "launch-go-last", "launch-go-high"} & alone
    assert "launches-none" in ids(page(callbacks, rockets)) and not {"launches-reliability", "launches-failures"} & ids(page(callbacks, rockets))
    assert json.loads(by_id(p, "launches-page")["props"]["data-config"])["records"] is None and "See its record" not in prose(p)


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


def test_sources_names_launch_library_2_on_a_card_and_says_it_is_compiled(callbacks):
    """D-118; a card of its own like every source (owner, 27 Dec 2026)."""
    p = page(callbacks, "/sources")
    assert "SatTrack takes its data from the original publishers wherever it can" in prose(p)
    line = by_id(p, "sources-launches")
    assert prose(line).startswith("Upcoming launches Launch Library 2 (The Space Devs) A compiled schedule.")
    assert links(line) == ["https://thespacedevs.com"]


def test_page_for_routes_the_launches_pages_to_events():
    from app.callbacks.callback_navbar import page_for, section_for
    assert page_for("/events/launches") == "events" and page_for("/events/launches/") == "events"
    assert section_for("/events/launches") == "events"
    assert page_for("/events/launches/rockets") == page_for("/events/launches/1958-bet") == "events" and page_for("/events/launchesx") == "explore"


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


def test_a_heading_gives_the_time_as_exactly_as_it_is_known():
    want = {"MIN": "February 2027", "DAY": "February 2027", "M": "February 2027", "Q1": "January to March 2027",
            "H1": "January to June 2027", "FY": "Some time in 2027"}
    ls = launch_list.Launches({"records": [rec("2027-02-08T03:30:00", p, id=p) for p in want]})
    assert {r["id"]: launch_list.period_words(r) for r in ls.records} == want
    assert [r["id"] for r in launch_list.in_order(ls.records)] == ["MIN", "DAY", "M", "Q1", "H1", "FY"]


def one(**kw):
    more = {k: v for k, v in kw.items() if k.startswith("ll2_")}
    return launch_list.Launches({"records": [{**rec(kw.pop("net", "2027-03-02T14:25:00"), kw.get("precision", "MIN"), kw.get("status", "Go"),
                                                    orbit=kw.get("orbit")), **more}]}).records[0]


def test_the_words_for_how_firm_a_date_is_and_its_window():
    window = {"ll2_window_start": "2027-03-02T14:25:00", "ll2_window_end": "2027-03-02T18:25:00"}
    assert launch_list.firm_words(one(**window)) == "The date is confirmed. It can go any time until **18:25**."
    assert launch_list.firm_words(one(**{**window, "ll2_window_end": "2027-03-03T01:00:00"})).endswith("until **01:00** the next day.")
    assert launch_list.firm_words(one(**{**window, "ll2_window_end": "2027-03-02T14:25:00"})).endswith("It goes at **14:25** or waits for another day.")
    assert launch_list.firm_words(one(precision="HR", status="TBC", **window)) == "The date is likely, not certain. The hour is approximate."
    assert launch_list.firm_words(one(precision="DAY", status="Hold", **window)) == "It’s on hold."
    assert launch_list.firm_words(one(precision="M", **window)) == "No day has been named yet."


def test_what_a_launch_is_for():
    assert launch_list.purpose(one(ll2_mission_type="Tourism")) == "Human spaceflight" and launch_list.purpose(one()) == "Not given"
    assert launch_list.purpose(one(ll2_mission_type="Asteroid Mining")) == "Asteroid Mining"   # a kind LL2 adds later keeps its name
    assert launch_list.what_words(one(ll2_mission_type="Government/Top Secret"), None) == "A government mission. Its purpose is **listed as secret**."
    assert launch_list.what_words(one(ll2_mission_type="Earth Science"), None) == "**Demo**. Purpose: watching the Earth."
    assert launch_list.what_words(one(ll2_mission_name="Group TBD?"), None) == "**Group TBD?**"
    assert launch_list.aboard_words(one(ll2_mission_type="Resupply"), None) == "A spacecraft, not a batch of satellites."
    assert launch_list.aboard_words(one(), None) == "Our schedule source doesn’t say how many satellites."
    batch = {"fleet": "Starlink", "usual": 27, "low": 24, "high": 27, "flights": 10, "working": 11124}
    assert launch_list.aboard_words(one(), batch) == "**About 27**, an estimate. The last 10 Starlink flights from here carried 24 to 27."
    assert launch_list.what_words(one(), batch) == "More satellites for **Starlink**, which has **11,124** working today."
    assert one(orbit="Unknown")["orbit"] is None


@pytest.mark.parametrize("fields,said", [
    ({"ll2_orbit_code": "Sub", "orbit": "Suborbital"}, "isn’t meant to reach orbit"),
    ({"ll2_orbit_code": "LO", "orbit": "Lunar Orbit"}, "headed for the Moon"),
    ({"ll2_orbit_code": "MEO", "orbit": "Medium Earth Orbit"}, "medium-height orbit"),
    ({"ll2_mission_type": "Government/Top Secret"}, "hasn’t been made public"),
    ({}, "hasn’t been announced"),
    ({"ll2_orbit_code": "LEO", "orbit": "Low Earth Orbit", "ll2_mission_type": "Human Exploration"}, "where a crewed one will go"),
    ({"ll2_orbit_code": "LEO", "orbit": "Low Earth Orbit"}, "too few similar rockets"),
    ({"ll2_orbit_code": "HEO", "orbit": "Highly Elliptical Orbit"}, "highly elliptical orbit"),
])
def test_why_no_path_is_drawn(fields, said):
    first, why = launch_list.path_words(one(**{"ll2_pad_latitude": 28.5, "ll2_pad_longitude": -80.6, **fields}))
    assert first == "No path drawn." and said in why


def test_a_launch_without_a_known_pad_says_so():
    assert launch_list.path_words(one())[0] == "Not on the globe."


def test_rockets_share_a_name_in_the_filter_only_when_they_are_one_rocket():
    class Held:
        def rocket_of(self, name):
            return {"rank": name[:2]} if name[:2] in ("H3", "St", "Ar", "Vu") else None
    names = ["H3-22", "H3-30", "Starship V2", "Starship V3", "Ariane 6", "Ariane 62 Block 2", "Vulcan", "Nova", "Nova-C"]
    listed = [{"id": x, "rocket": x} for x in names]
    assert list(launch_list.rocket_groups(listed, Held()).values()) == ["H3", "H3", "Starship", "Starship", "Ariane 6", "Ariane 6", "Vulcan", "Nova", "Nova-C"]
    assert launch_list.rocket_groups(listed)["H3-22"] == "H3-22"


def test_a_month_starting_after_30_days_goes_to_later():
    doc = {"records": [rec("2027-03-15T00:00:00", "M", id="mar"), rec("2027-04-01T00:00:00", "M", id="apr"),
                       rec("2027-03-31T11:00:00", "MIN", id="m31"), rec("2027-04-02T00:00:00", "DAY", id="a2")]}
    soon, months, later = launch_list.Launches(doc).split(AT)
    assert [r["id"] for r in soon] == ["m31"] and [r["id"] for r in months] == ["mar"]
    assert [r["id"] for r in later] == ["apr", "a2"]


def test_fresh_only_within_48_hours():
    ls = launch_list.Launches({"records": [rec("2027-03-02T00:00:00")]})
    assert ls.fresh(datetime(2027, 3, 3, 0, 0)) and not ls.fresh(datetime(2027, 3, 3, 0, 1))
    assert launch_list.shown(None, AT) is None and launch_list.load(None) is None
    assert launch_list.Launches({"records": []}).fresh(AT) is False
