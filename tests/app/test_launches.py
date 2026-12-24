"""Upcoming launches (D-118; owner's picks 23 Dec 2026: source=B Launch Library 2, horizon=30+later, layout=B,
payload=show): the Events page's Coming up strip and Events > Upcoming launches (/events/launches), through the router
callback, on the sample (Launch Library 2's upcoming list of 23 Dec 2026, 17:33 UTC, 99 launches not yet flown; the
launches' clock frozen 20 minutes after it, tests/app/conftest.py).

Expected values are worked out here from the sample file with plain json and datetime, never with app/core/launches.py:
which launches are still to come and in the next 30 days, the day groups, how exactly each time is shown (LL2's
net_precision), unknown payloads, the Later groups, the credit with its fetch time, the out-of-date and missing-data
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


NAMES = {"Q1": "First quarter", "Q2": "Second quarter", "Q3": "Third quarter", "Q4": "Fourth quarter",
         "H1": "First half", "H2": "Second half", "FY": "Fiscal year"}


def row_when(r):
    """A Later row's date and time, worked out here: only what its heading doesn't say (owner, 23 Dec 2026)."""
    net, p = t(r["ll2_net"]), r["ll2_net_precision"]
    day = f"{net:%a} {net.day} {net:%b}"
    if p == "M":
        return "Day not set"
    if p in NAMES:
        return "Month not set"
    return day + " · " + {"SEC": f"{net:%H:%M} UTC", "MIN": f"{net:%H:%M} UTC", "HR": f"about {net:%H:%M} UTC",
                          "DAY": "time not set"}[p]


def plural(n):
    return f"{n} launch" if n == 1 else f"{n} launches"


def rows(tree):
    return [n for n in walk(tree) if "st-ev-lrow" in (n.get("props", {}).get("className") or "").split()]


def row_parts(row):
    when, what, status = row["props"]["children"]
    return {"time": prose(when), "what": [prose(c) for c in what["props"]["children"]], "status": prose(status)}


# ---- the sample ---------------------------------------------------------------------------------------------------

def test_the_sample_is_the_23_dec_list_with_every_kind_of_date(expected):
    precisions = {r["ll2_net_precision"] for r in expected["all"]}
    assert {"SEC", "MIN", "HR", "DAY", "M"} <= precisions and precisions & {"Q1", "Q2", "Q3", "Q4", "H1", "H2", "FY"}
    assert expected["fetched"] == datetime(2026, 12, 23, 17, 33, 11)
    assert len(expected["soon"]) >= 4 and expected["later"]
    assert any(r["flag_payload_announced"] == 0 for r in expected["soon"])


# ---- the Coming up strip on /events --------------------------------------------------------------------------------

def test_the_strip_sits_above_the_cards_with_the_30_day_figure(callbacks, expected):
    p = page(callbacks, "/events")
    kids = [c["props"].get("id") for c in p["props"]["children"] if isinstance(c, dict)]
    assert kids.index("events-launches") < kids.index("events-cards")   # full width above the three cards (layout B)
    n = len(expected["soon"]) + len(expected["months"])
    confirmed = sum(r["flag_date_confirmed"] for r in expected["soon"] + expected["months"])
    fig = by_id(p, "events-launches-figure")
    assert prose(fig) == f"{n} launches in the next 30 days · {confirmed} dates confirmed"
    assert fig["props"]["href"] == "/events/launches"
    assert "Coming up" in prose(by_id(p, "events-launches"))
    assert prose(by_id(p, "events-lede")) == (
        "What is going up, what is coming down, what is passing close, and which satellites changed orbit.")


def test_the_strip_shows_the_next_four_launches_as_exactly_as_ll2_knows_them(callbacks, expected):
    p = page(callbacks, "/events")
    at = expected["at"]
    for i, r in enumerate(expected["soon"][:4]):
        cell = by_id(p, f"events-launch-{i}")
        when, rocket, what = [prose(c) for c in cell["props"]["children"]]
        net = t(r["ll2_net"])
        days = (net.date() - at.date()).days
        day = "Today" if days == 0 else "Tomorrow" if days == 1 else f"{net:%a} {net.day} {net:%b}"
        clock = {"SEC": f"{net:%H:%M} UTC", "MIN": f"{net:%H:%M} UTC", "HR": f"about {net:%H:%M} UTC",
                 "DAY": "time not set"}[r["ll2_net_precision"]]
        assert when == f"{day}, {clock}"
        assert rocket == r["ll2_rocket_full_name"]
        mission = r["ll2_mission_name"] if r["flag_payload_announced"] else "Payload not announced"
        assert what == f"{mission} · {r['ll2_location_name']}"
        assert cell["props"]["href"] == "/events/launches"
    assert "events-launch-4" not in {n.get("props", {}).get("id") for n in walk(p)}
    go = by_id(p, "events-launches-go")
    assert prose(go) == "See all upcoming launches" and go["props"]["href"] == "/events/launches"


def test_the_events_credits_name_launch_library_2_with_the_fetch_time(callbacks):
    credit = prose(by_id(page(callbacks, "/events"), "events-credits"))
    assert "Upcoming launches: Launch Library 2 (The Space Devs), as of 23 Dec 2026, 17:33 UTC" in credit


def strip_ids(callbacks):
    return {n.get("props", {}).get("id") for n in walk(page(callbacks, "/events"))}


def test_without_the_dataset_there_is_no_strip_and_no_credit(callbacks, monkeypatch):
    from app.core.state import get_app_data
    monkeypatch.setitem(get_app_data()["data"], "launches", None)
    p = page(callbacks, "/events")
    assert "events-launches" not in strip_ids(callbacks)
    assert "Launch Library 2" not in prose(by_id(p, "events-sources"))
    assert prose(by_id(p, "events-lede")) == (
        "What is coming down, what is passing close, and which satellites changed orbit.")


def test_a_list_older_than_48_hours_is_not_shown(callbacks, monkeypatch, expected):
    monkeypatch.setattr(launch_list, "datetime", frozen_datetime(expected["fetched"] + timedelta(hours=48, minutes=1)))
    assert "events-launches" not in strip_ids(callbacks)
    p = page(callbacks, "/events/launches")
    assert prose(by_id(p, "launches-none")) == (
        "The launch schedule is out of date: it was last fetched on 23 Dec 2026, 17:33 UTC, so it isn't shown.")
    assert not rows(p)
    monkeypatch.setattr(launch_list, "datetime", frozen_datetime(expected["fetched"] + timedelta(hours=47)))
    assert "events-launches" in strip_ids(callbacks)


def test_the_as_of_line_turns_amber_after_12_hours(callbacks, monkeypatch, expected):
    """The page always says when the schedule was fetched; past 12 hours (two missed 6-hourly fetches) the line is
    amber and says for how long, and the strip shows it too; at 48 hours the list goes (test above)."""
    p = page(callbacks, "/events/launches")
    line = by_id(p, "launches-asof")
    assert prose(line) == "Schedule as of 23 Dec 2026, 17:33 UTC" and "st-ev-lasof-late" not in line["props"]["className"]
    assert "events-launches-asof" not in strip_ids(callbacks)
    monkeypatch.setattr(launch_list, "datetime", frozen_datetime(expected["fetched"] + timedelta(hours=12)))
    assert "st-ev-lasof-late" not in by_id(page(callbacks, "/events/launches"), "launches-asof")["props"]["className"]
    monkeypatch.setattr(launch_list, "datetime", frozen_datetime(expected["fetched"] + timedelta(hours=14, minutes=5)))
    line = by_id(page(callbacks, "/events/launches"), "launches-asof")
    assert "st-ev-lasof-late" in line["props"]["className"]
    assert prose(line) == "Schedule as of 23 Dec 2026, 17:33 UTC, not updated for 14 hours"
    assert prose(by_id(page(callbacks, "/events"), "events-launches-asof")) == prose(line)


# ---- Events > Upcoming launches -----------------------------------------------------------------------------------

def test_the_page_has_its_breadcrumb_title_and_lede(callbacks):
    p = page(callbacks, "/events/launches")
    assert p["props"]["id"] == "page-events-launches"
    crumbs = by_id(p, "launches-crumbs")
    assert prose(crumbs) == "Events / Upcoming launches" and links(crumbs) == ["/events"]
    assert text(by_id(p, "launches-title")) == "Upcoming launches"
    assert page(callbacks, "/events/launches/")["props"]["id"] == "page-events-launches"


def test_the_next_30_days_are_listed_by_day_soonest_first(callbacks, expected):
    section = by_id(page(callbacks, "/events/launches"), "launches-next")
    at = expected["at"]
    heads = [prose(n) for n in walk(section) if n.get("type") == "H3"]
    want = []
    for r in expected["soon"]:
        net = t(r["ll2_net"])
        days = (net.date() - at.date()).days
        label = f"{net:%a} {net.day} {net:%b}"
        label = f"Today, {label}" if days == 0 else f"Tomorrow, {label}" if days == 1 else label
        if not want or want[-1] != label:
            want.append(label)
    for m in sorted({(t(r["ll2_net"]).year, t(r["ll2_net"]).month) for r in expected["months"]}):
        want.append(f"{MONTHS[m[1] - 1]}, day not set")
    assert heads == want
    got = [row_parts(r) for r in rows(section)]
    assert len(got) == len(expected["soon"]) + len(expected["months"])
    for g, r in zip(got, expected["soon"] + expected["months"]):
        net = t(r["ll2_net"])
        # the day heading carries the date, so the row shows the time only (owner, 23 Dec 2026: no duplication)
        assert g["time"] == {"SEC": f"{net:%H:%M} UTC", "MIN": f"{net:%H:%M} UTC", "HR": f"about {net:%H:%M} UTC",
                             "DAY": "Time not set", "M": "Day not set"}[r["ll2_net_precision"]]
        assert g["status"] == {"Go": "Confirmed", "TBC": "Expected", "TBD": "Not confirmed",
                               "Hold": "On hold"}.get(r["ll2_status_code"], r["ll2_status_name"])
        assert g["what"][0].startswith(r["ll2_rocket_full_name"])
        assert g["what"][1] == (r["ll2_mission_name"] if r["flag_payload_announced"] else "Payload not announced")
        assert g["what"][2].startswith(r["ll2_location_name"])


def test_a_launch_that_has_passed_its_hour_is_gone(callbacks, expected):
    """The sample's Electron of 05:16 UTC on 23 Dec flew (LL2: Success), so the pipeline dropped it; a launch timed
    before the clock less an hour isn't listed either."""
    at = expected["at"]
    names = {r["ll2_launch_id"] for r in sample()["records"] if ends(r) <= at}
    shown_ids = {r["ll2_launch_id"] for r in expected["all"]}
    assert not names & shown_ids
    assert len(rows(page(callbacks, "/events/launches"))) == len(expected["all"])


def test_later_is_grouped_by_month_then_quarter_half_and_year(callbacks, expected):
    section = by_id(page(callbacks, "/events/launches"), "launches-later")
    heads = [prose(n) for n in walk(section) if n.get("type") == "H3"]
    months, periods = {}, {}
    names = {"Q1": "First quarter", "Q2": "Second quarter", "Q3": "Third quarter", "Q4": "Fourth quarter",
             "H1": "First half", "H2": "Second half", "FY": "Fiscal year"}
    for r in expected["later"]:
        net, p = t(r["ll2_net"]), r["ll2_net_precision"]
        if p in names:
            periods.setdefault((ends(r), p, net.year), 0)
            periods[(ends(r), p, net.year)] += 1
        else:
            months[(net.year, net.month)] = months.get((net.year, net.month), 0) + 1
    want = [f"{MONTHS[m - 1]} {y} {plural(n)}" for (y, m), n in sorted(months.items())]
    want += [f"{names[p]} {y} {plural(n)}" for (_, p, y), n in sorted(periods.items())]
    assert heads == want
    assert len(rows(section)) == len(expected["later"])
    # every row carries its own date (owner, 23 Dec 2026: "launch has time but not date"), never a bare time
    # (rows come in group order, so compare as a multiset)
    assert sorted(row_parts(x)["time"] for x in rows(section)) == sorted(row_when(r) for r in expected["later"])
    # no row repeats its heading's words: no month name in full, no year, no quarter or half
    for group in (n for n in walk(section) if (n.get("props", {}).get("className") or "") == "st-ev-lgroup"):
        heading = prose(next(n for n in walk(group) if n.get("type") == "H3"))
        for x in rows(group):
            when = row_parts(x)["time"]
            assert not any(w in when for w in heading.split()[:2] if len(w) > 3 and not w.isdigit()), (heading, when)
            assert not any(str(y) in when for y in range(2026, 2040)), (heading, when)


def test_the_page_credits_launch_library_2_and_explains_the_status_words(callbacks):
    credit = prose(by_id(page(callbacks, "/events/launches"), "launches-credit"))
    assert credit.startswith("Upcoming launches: Launch Library 2 (The Space Devs), as of 23 Dec 2026, 17:33 UTC.")
    for words in ("“Confirmed” is its status Go", "“Expected” is TBC", "“Not confirmed” is TBD", "Times are UTC"):
        assert words in credit
    assert "https://thespacedevs.com/llapi" in links(by_id(page(callbacks, "/events/launches"), "launches-sources"))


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
    """D-121: the Events menu's entry is gone; the Coming up strip links the page, and without the strip (no launch in
    the next 30 days, or stale data) a plain link on /events does; the search offers it while the dataset is held."""
    import json
    from plotly.utils import PlotlyJSONEncoder
    import app.layouts.layout_events as layout_events
    from app.layouts.layout_navbar import search_extras
    assert {"name": "Upcoming launches", "href": "/events/launches", "words": "launches rockets coming up schedule"} \
        in json.loads(search_extras())["pages"]
    tree = json.dumps(layout_events.create_events_entry_layout(), cls=PlotlyJSONEncoder)
    assert '"/events/launches"' in tree
    monkeypatch.setattr(layout_events, "coming_up", lambda launches, when: None)
    tree = json.dumps(layout_events.create_events_entry_layout(), cls=PlotlyJSONEncoder)
    assert '"id": "events-launches-link"' in tree and '"/events/launches"' in tree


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


def test_a_row_never_shows_a_bare_time_and_counts_are_words():
    want = {"MIN": "Mon 8 Feb · 03:30 UTC", "HR": "Mon 8 Feb · about 03:30 UTC", "DAY": "Mon 8 Feb · time not set",
            "M": "Day not set", "Q1": "Month not set", "H2": "Month not set", "FY": "Month not set"}
    ls = launch_list.Launches({"records": [rec("2027-02-08T03:30:00", p, id=p) for p in want]})
    assert {r["id"]: launch_list.row_words(r) for r in ls.records} == want
    assert launch_list.count_words(1) == "1 launch" and launch_list.count_words(8) == "8 launches"


def test_an_unknown_status_shows_ll2s_own_name_and_an_unknown_orbit_none():
    r = launch_list.Launches({"records": [rec("2027-03-02T00:00:00", status="XYZ", status_name="Delayed",
                                              orbit="Unknown")]}).records[0]
    assert launch_list.status_words(r) == "Delayed" and r["orbit"] is None


def test_a_month_starting_after_30_days_goes_to_later():
    doc = {"records": [rec("2027-03-15T00:00:00", "M", id="mar"), rec("2027-04-01T00:00:00", "M", id="apr"),
                       rec("2027-03-31T11:00:00", "MIN", id="m31"), rec("2027-04-02T00:00:00", "DAY", id="a2")]}
    soon, months, later = launch_list.Launches(doc).split(AT)
    assert [r["id"] for r in soon] == ["m31"] and [r["id"] for r in months] == ["mar"]
    assert [r["id"] for r in later] == ["apr", "a2"]
    assert launch_list.later_groups(later) == [("April 2027", later)]


def test_fresh_only_within_48_hours():
    ls = launch_list.Launches({"records": [rec("2027-03-02T00:00:00")]})
    assert ls.fresh(datetime(2027, 3, 3, 0, 0)) and not ls.fresh(datetime(2027, 3, 3, 0, 1))
    assert launch_list.shown(None, AT) is None and launch_list.load(None) is None
    assert launch_list.Launches({"records": []}).fresh(AT) is False
