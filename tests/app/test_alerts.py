"""Alerts (D-149): the news addresses' calendar and feed text, what is offered, and what is ticked. The passes' calendar is
made in the browser: tests/e2e/test_alerts.py."""
import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.core import alerts as A

ATOM = "{http://www.w3.org/2005/Atom}"
AT = datetime(2026, 12, 30, 12)


def data_of():
    from app.core.state import get_app_data
    return get_app_data()["data"]


def held(**kinds):
    return {"alerts": {"made": AT, **kinds}}


def news_of(title="A, B; C\\D", start=date(2026, 12, 29), ident="result/2026-001", **more):
    return A.item(ident, title, "Body.", "/launches/2026-001", datetime(2026, 12, 29, 6), start, **more)


def unfolded(text):
    return text.replace("\r\n ", "").split("\r\n")


def page(client, query=""):
    body = client.get("/alerts" + query).get_data(as_text=True)
    ticked = re.findall(r'<input type="checkbox" id="al-(\w+)" checked>', body)
    return body, ticked, json.loads(html.unescape(re.search(r'data-config="([^"]*)"', body)[1]))


# ---- the files --------------------------------------------------------------------------------------------------------------
def test_a_calendar_follows_the_standard():
    text = A.ics([("result", "")], held(result=[news_of("é" * 60 + ", B; C\\D")]), AT)
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n") and "\n" not in text.replace("\r\n", "")
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    lines = unfolded(text)
    assert "SUMMARY:" + "é" * 60 + "\\, B\\; C\\\\D" in lines
    assert "DTSTART;VALUE=DATE:20261229" in lines and "DTEND;VALUE=DATE:20261230" in lines   # the end day is the day after
    assert "DTSTAMP:20261229T060000Z" in lines and "TRANSP:TRANSPARENT" in lines   # from the data, so an unchanged file stays unchanged


def test_a_feed_follows_the_standard_newest_first():
    old = {**news_of("Old", ident="result/1"), "at": datetime(2026, 12, 1)}
    feed = ET.fromstring(A.atom([("result", "")], held(result=[old, news_of("<b> & \x07new")]), AT))
    assert [e.find(ATOM + "title").text for e in feed.findall(ATOM + "entry")] == ["<b> & new", "Old"]
    assert feed.find(ATOM + "updated").text == "2026-12-30T12:00:00Z"   # the data's own time
    ids = [e.find(ATOM + "id").text for e in feed.findall(ATOM + "entry")]
    assert len(set(ids)) == 2 and all(i.startswith("tag:sattrackapp.com,2026:alerts/") for i in ids)


@pytest.mark.parametrize("kind, start", [("ics", "BEGIN:VCALENDAR"), ("xml", "<?xml")])
def test_every_offered_news_alert_has_a_working_address(client, kind, start):
    data = data_of()
    have, (choices, first) = A.offered(data), A.options(data, A.offered(data))
    picked = [(k, first[k] if A.ALERTS[k][4].endswith("-") else "") for k in have if A.ALERTS[k][4]]
    assert {"launch", "fell", "fleet"} <= {k for k, _ in picked}
    r = client.get(f"/alerts/{A.address(picked)}.{kind}")
    assert r.status_code == 200 and r.get_data(as_text=True).startswith(start)
    assert client.get(f"/alerts/{A.address(picked)}.{kind}", headers={"If-None-Match": r.headers["ETag"]}).status_code == 304


@pytest.mark.parametrize("names", ["nothing", "launches+nothing", "fleet-", "fleet-no-such-fleet", "Launches", "launches+", "+".join(["launches"] * 25)])
def test_an_unknown_address_is_not_found(client, names):
    assert client.get(f"/alerts/{names}.ics").status_code == 404


def test_a_subscription_outlives_missing_data():
    picked = A.parse("orbit-changes-starlink+launches+fleet-starlink", {})
    assert picked == [("launch", ""), ("fleet", "starlink"), ("moves", "starlink")]
    assert "BEGIN:VEVENT" not in A.ics(picked, {}, AT) and "<entry>" not in A.atom(picked, {}, AT)


# ---- the news --------------------------------------------------------------------------------------------------------------------
def test_a_launch_that_moves_is_told_again_and_stays_one_event():
    data = data_of()
    launches = data["launches"]
    from app.core.launches import TIMED
    r = next(r for r in launches.upcoming(launches.fetched_at) if r["precision"] in TIMED and r["net"] > launches.fetched_at + timedelta(days=1))
    later = {**r, "net": r["net"] + timedelta(hours=3)}
    say = lambda rec, at, feed: A.launch_items(SimpleNamespace(upcoming=lambda _: [rec], fetched_at=launches.fetched_at, records=[rec]), at, feed)   # noqa: E731
    before, day = r["net"] - timedelta(days=1), timedelta(minutes=1)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(A, "shown", lambda *a: [r])
        assert say(r, before - day, True) == [] and len(say(r, before + day, True)) == 1   # the day before, and not sooner
        one, two = say(r, before - day, False)[0], say(later, before - day, False)[0]
    assert one["event"] == two["event"] and one["id"] != two["id"] and one["alarm"] == 1440


def test_filings_wait_until_they_are_news():
    record = {"fcc_applicant_name": "Acme Space, LLC", "fcc_file_number": "SAT-LOA-1", "fcc_latest_decided_date": "2026-12-20", "fcc_latest_outcome": "Granted"}
    new = A.filings({"generated_at": "2026-12-30T00:00:00Z", "records": [record]})
    assert new["filings"] and new["fcc"][0]["title"] == "The FCC decided a request by Acme Space, LLC: granted" and new["companies"] == {"acme-space-llc": "Acme Space, LLC"}
    assert not A.filings({"generated_at": "2026-12-30T00:00:00Z", "records": [{**record, "fcc_latest_decided_date": "2026-01-21"}]})["filings"]
    assert A.filings(None) == {"fcc": [], "companies": {}, "filings": False}
    # the FCC's filing system is days ahead of its published lists: its dates count, and an action there is never called a decision
    icfs = {"icfs_applicant_name": "Acme Space, LLC", "fcc_file_number": "SAT-LOA-2", "icfs_date_filed": "2026-12-15T09:00:00", "icfs_state": "Closed",
            "icfs_last_action": "GRA", "icfs_last_action_date": "2026-12-21", "icfs_application_description": "See narrative."}
    told = A.filings({"generated_at": "2026-12-30T00:00:00Z", "records": [icfs]})
    assert told["filings"] and [x["title"] for x in told["fcc"]] == ["The FCC acted on a request by Acme Space, LLC", "Acme Space, LLC filed a request with the FCC"]
    assert told["fcc"][0]["body"] == "File SAT-LOA-2, last acted on 21 Dec 2026. The FCC’s system lists it as “Closed”. Source: US Federal Communications Commission."
    assert told["fcc"][1]["href"] == "/data/fcc_filings?q=SAT-LOA-2#fv-results" and "GRA" not in str(told) and "narrative" not in str(told)


def test_a_radio_alert_names_a_satellite_that_was_heard_and_comes_over():
    sat = lambda i, orbit, heard: SimpleNamespace(id=i, record={"orbit_class": orbit}, heard_at=heard)   # noqa: E731
    assert [s.id for s in A.listenable(SimpleNamespace(amateur=[sat(1, "GEO", AT), sat(2, "LEO", AT), sat(3, "LEO", None)]))] == [2]
    assert [s.id for s in A.listenable(SimpleNamespace(amateur=[sat(1, "GEO", AT), sat(3, "LEO", None)]))] == [3]   # no reports today
    assert A.listenable(None) == []


# ---- the page --------------------------------------------------------------------------------------------------------------------------
def test_each_visitors_alerts_are_ticked(client):
    for kind in A.kinds(A.offered(data_of())):
        _, ticked, config = page(client, f"?for={kind}")
        assert ticked == config["suggest"][kind] == [k for k in A.TYPES[kind][2] if k in config["order"]], kind   # the likeliest first, and nothing else is ticked
    assert page(client)[1] == [] and page(client, "?for=nobody")[1] == []


def test_an_address_keeps_its_ticks_and_choices(client):
    body, ticked, _ = page(client, "?for=skywatchers&tick=launch,bright,own,nothing&fleet=no-such-fleet")
    assert sorted(ticked) == ["bright", "launch"]
    assert "no-such-fleet" not in body
    other = A.options(data_of(), ["fleet"])[0]["fleet"][-1][0]
    assert f'<option value="{other}" selected>' in page(client, f"?tick=fleet&fleet={other}")[0]
    assert page(client, "?for=skywatchers&tick=")[1] == []   # every tick taken off stays off


def test_an_alert_without_its_data_is_not_offered(client, monkeypatch):
    data = {**data_of(), "launches": None, "alerts": {}}
    have = A.offered(data)
    assert not {"launch", "result", "close", "moves", "fcc"} & set(have) and "bright" in have
    text = A.render(data, {})
    assert 'id="al-launch"' not in text and "FCC" not in text and "launches" not in re.search(r'gd-lead">([^<]*)', text)[1]


def test_nothing_promises_what_is_not_built(client):
    text = page(client)[0].split("<main")[1].split("</main>")[0]
    assert not re.search(r"push|notification|by email|coming soon|disabled|wikipedia", text, re.I)


@pytest.mark.parametrize("guide", A.TYPES)
def test_each_guide_leads_to_its_alerts(client, guide):
    body = client.get("/for" if guide == "journalists" else f"/for/{guide}").get_data(as_text=True)
    assert (f'href="/alerts?for={guide}&amp;from=guide"' in body) == (guide in A.kinds(A.offered(data_of())))
