"""Satellite radio (D-126, D-128): /radio, /radio/signals.json, the Radio section of a satellite's page, the menu entry
and the sitemap, on the sample's SatNOGS and AMSAT records (tests/app_data/README.md).

Expected values are read from the sample files here with plain Python, or written out by hand from the records, never with
the app's helpers. The ISS, SO-50 and RS-44 have radio records in the sample but no object, so the tests of the rules that
need them give the store stand-in objects. What the page's script does is in tests/e2e/test_radio.py.
"""
import copy
import gzip
import html
import json
import re
from datetime import timedelta

import pytest

from _support import APP_DATA_DIR, radio_time

ISS, SO50, RS44, QO100, SKIF, TEVEL, PARUS, GOES = 25544, 27607, 44909, 43700, 54153, 63215, 68456, 41866
NAMES = ("transmitters", "amateur_reports", "amateur_names")


def doc(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))


@pytest.fixture
def docs():
    return {n: doc(n) for n in NAMES}


@pytest.fixture(scope="module")
def objects():
    """The sample's objects plus stand-ins for the three radio satellites it lacks (only their id and name matter here)."""
    records = doc("objects")["records"]
    like = next(r for r in records if r["orbit_class"] == "LEO" and r["object_type"] == "PAYLOAD")
    return records + [{**like, "satcat_id": i, "object_name": n} for i, n in
                      ((ISS, "ISS (ZARYA)"), (SO50, "SAUDISAT 1C"), (RS44, "BREEZE-KM R/B"))]


@pytest.fixture
def store(docs, objects):
    from app.core import radio
    return radio.load(docs, objects)


def tracked_signals():
    """{satcat_id: its records with a downlink} for the objects in the sample."""
    ids, out = {r["satcat_id"] for r in doc("objects")["records"]}, {}
    for r in doc("transmitters")["records"]:
        if r["satcat_id"] in ids and r["satnogs_downlink_low_hz"] is not None:
            out.setdefault(r["satcat_id"], []).append(r)
    return out


def amateur_ids():
    return {i for i, rows in tracked_signals().items() if any(r["signal_group"] == "amateur" for r in rows)}


def text_of(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def section(client, sid):
    page = client.get(f"/satellite/{sid}").get_data(as_text=True)
    hit = re.search(r'<details class="x-panel x-sat-sec rd-sat" id="sat-sec-radio">.*?</div></details>', page, re.S)
    return hit.group(0) if hit else None


# ---- the page ---------------------------------------------------------------------------------------------------------

def test_the_list_is_written_by_the_server_with_every_tracked_amateur_satellite(client):
    """It reads without a script: each row is a link with the satellite's frequency."""
    response = client.get("/radio")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    rows = re.findall(r'<a class="rd-row" href="/satellite/(\d+)#sat-sec-radio" data-sat="(\d+)"', page)
    assert {int(a) for a, _ in rows} == amateur_ids() and len(rows) == len(amateur_ids())
    assert all(a == b for a, b in rows)
    assert f"<b>{len(rows)} satellites</b> with an amateur signal." in page
    assert '<link rel="canonical" href="https://www.sattrackapp.com/radio"' in page
    for credit in ("SatNOGS DB", "CC BY-SA 4.0", "AMSAT", "CC BY 4.0", "USSPACECOM via Space-Track.org"):
        assert credit in page


def test_the_controls_wait_for_the_script(client):
    """No control that does nothing: the tabs and the filter bar are hidden until static/pages/radio.js has loaded."""
    page = client.get("/radio").get_data(as_text=True)
    assert re.search(r'id="rd-bar" hidden>', page) and re.search(r'id="rd-tools"[^>]* hidden>', page)
    assert "/static/pages/radio.js" in page


def test_the_most_recently_heard_come_first_in_their_groups(store):
    groups = store.groups(radio_time())
    assert [(key, [s.id for s in sats]) for key, _, sats in groups][:1] == [("recent", [RS44, SO50, QO100])]
    by_key = {key: [s.id for s in sats] for key, _, sats in groups}
    assert by_key["month"] == [ISS]                                   # heard four days before the others
    assert set(by_key["rest"]) == amateur_ids() - {QO100}
    # two days later the first group's satellites are in the second
    later = {key: [s.id for s in sats] for key, _, sats in store.groups(radio_time() + timedelta(days=3))}
    assert "recent" not in later and later["month"] == [RS44, SO50, QO100, ISS]


def test_the_etag_answers_304_and_the_file_holds_every_signal(client):
    first = client.get("/radio/signals.json")
    body = json.loads(first.data)
    want = tracked_signals()
    got = {s["id"]: s for s in body["satellites"]}
    assert set(got) == set(want)                                      # the ISS's records have no object here: left out
    assert {i: len(s["s"]) for i, s in got.items()} == {i: len(rows) for i, rows in want.items()}
    for i, rows in want.items():
        assert sorted(g["d"] for g in got[i]["s"]) == sorted(r["satnogs_downlink_low_hz"] for r in rows)
        groups = [g["a"] for g in got[i]["s"]]
        assert groups == sorted(groups, reverse=True), i              # amateur signals first
    assert any("SatNOGS" in a and "CC BY-SA 4.0" in a for a in body["attribution"])
    assert client.get("/radio/signals.json", headers={"If-None-Match": first.headers["ETag"]}).status_code == 304


def test_no_callsign_or_locator_is_published(client):
    """AMSAT's reports are counts and times only (D-126)."""
    assert not re.search(r"callsign|grid_square|locator", json.dumps(doc("amateur_reports")), re.I)
    assert not re.search(r"callsign|grid.?square|locator", client.get("/radio").get_data(as_text=True), re.I)


def test_the_orbit_is_named_as_on_the_rest_of_the_site(client):
    names = {"LEO": "Low Earth orbit", "MEO": "Medium Earth orbit", "GSO": "Geosynchronous orbit",
             "GEO": "Geostationary orbit", "VHEO": "Very high Earth orbit"}
    records = {r["satcat_id"]: r for r in doc("objects")["records"]}
    got = {s["id"]: s["b"] for s in json.loads(client.get("/radio/signals.json").data)["satellites"]}
    for i, name in got.items():
        shape = ", highly elliptical" if records[i]["flag_highly_elliptical"] == 1 else ""
        assert name == names[records[i]["orbit_class"]] + shape, i
    assert got[QO100] == "Geostationary orbit"


# ---- the rules ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("sid, kind, low, up", [
    (ISS, "voice", 437800000, 145990000),      # the cross-band repeater, not its crew channel or its pictures
    (SO50, "voice", 436795000, 145850000),
    (RS44, "linear", 435610000, 145935000),
    (QO100, "linear", 10489850000, 2400350000),   # the widest of its transponders
    (TEVEL, "voice", 436400000, 145970000),
    (SKIF, "beacon", 435566000, None),         # two beacons: the one edited last
])
def test_the_signal_a_satellite_leads_with(store, sid, kind, low, up):
    lead = store.satellites[sid].lead()
    assert (lead["k"], lead["d"], lead["u"]) == (kind, low, up)


def test_the_name_operators_use_leads_and_the_catalogue_name_follows(store):
    sat = store.satellites[SO50]
    assert (sat.name, sat.catalog) == ("SO-50", "SAUDISAT 1C")
    assert store.satellites[ISS].name == "ISS"


def test_reports_are_added_up_over_a_satellites_listings(store):
    rows = [r for r in doc("amateur_reports")["records"] if r["satcat_id"] == ISS]
    assert len(rows) > 3
    sat = store.satellites[ISS]
    assert sat.heard == sum(r["heard_report_count"] + r["crew_active_report_count"] for r in rows)
    assert sat.not_heard == sum(r["not_heard_report_count"] for r in rows)
    assert sat.heard_at.isoformat() == max(r["latest_heard_time"] for r in rows if r["latest_heard_time"])


def test_a_flag_means_the_iaru_did_not_agree_the_frequency(store):
    said = {g["f"] for g in store.satellites[RS44].amateur}
    assert said == {"Not coordinated with the IARU"}
    assert {g["f"] for g in store.satellites[SO50].amateur} == {None}


def test_a_declined_frequency_says_so_and_an_unflagged_one_says_nothing(docs, objects):
    from app.core import radio
    for r in docs["transmitters"]["records"]:
        if r["satcat_id"] == SKIF:
            r["satnogs_iaru_coordination"] = "IARU Declined"
    assert {g["f"] for g in radio.load(docs, objects).satellites[SKIF].amateur} == {"Declined by the IARU"}


# ---- the satellite page's section -----------------------------------------------------------------------------------------

def test_the_section_is_closed_and_says_what_is_inside(client):
    box = section(client, QO100)
    assert "<details" in box and " open" not in box.split(">", 1)[0]
    summary = text_of(box.split("</summary>")[0])
    n = len(tracked_signals()[QO100])
    assert summary == f"Radio Listen on 10489.850 to 10489.995 MHz. Last heard 21 Nov 2026 Show {n} signals Hide signals"
    assert "447 heard, 0 not heard" in text_of(box) and f"/passes?sat={QO100}&amp;show=all" in box
    assert f'https://db.satnogs.org/satellite/{QO100}"' in box


def test_a_satellite_with_no_amateur_signal_carries_the_caution(client):
    box = section(client, GOES)
    assert "None of them amateur" in box and "listening may be restricted where you live" in box
    assert len(re.findall(r'<li class="rd-sig"', box)) == len(tracked_signals()[GOES])
    assert "All radio satellites" not in box


def test_a_satellite_with_no_recorded_signal_has_no_section(client):
    quiet = next(r["satcat_id"] for r in doc("objects")["records"] if r["satcat_id"] not in tracked_signals())
    assert section(client, quiet) is None


def test_the_iss_shows_the_crew_channel_first_then_folds_the_other_signals(store):
    from app.core import radio
    box = radio.satellite_section(store, ISS)
    rows = [r for r in doc("transmitters")["records"] if r["satcat_id"] == ISS]
    other = sum(r["signal_group"] == "other" for r in rows)
    text = text_of(box)
    assert text.index("To hear the crew, listen on 145.800 MHz") < text.index("Listen, MHz 437.800") < text.index(f"{other} other signals")
    assert "access tone 67.0 Hz" in text and "Transmit, MHz 145.990" in text
    assert len(re.findall(r'<li class="rd-sig"', box)) == len(rows) - 1   # all but the one it leads with


def test_a_match_satnogs_made_after_launch_is_said(docs, objects):
    from app.core import radio
    assert "The match can change" not in radio.satellite_section(radio.load(docs, objects), PARUS)
    for r in docs["transmitters"]["records"]:
        if r["satcat_id"] == PARUS:
            r["satcat_id_source"] = "followed"
    assert "The match can change" in radio.satellite_section(radio.load(docs, objects), PARUS)


def test_text_from_the_sources_is_never_markup(docs, objects):
    """SatNOGS DB is open for anyone to edit: a description or a name with markup is shown as text."""
    from app.core import radio
    bad = '<img src=x onerror=alert(1)>"'
    for r in docs["transmitters"]["records"]:
        if r["satcat_id"] == TEVEL:
            r["satnogs_description"] = r["satnogs_downlink_mode"] = bad
    next(r for r in docs["amateur_names"]["records"] if r["satcat_id"] == TEVEL)["radio_satellite_name"] = bad
    hostile = radio.load(docs, objects)
    for markup in (radio.satellite_section(hostile, TEVEL), radio.render_page(hostile, radio_time(), {})):
        assert "<img" not in markup and "&lt;img" in markup


# ---- without the data -----------------------------------------------------------------------------------------------------

def test_the_page_needs_only_the_signals(docs, objects):
    """AMSAT's files are optional: the names are then the catalogue's and nothing is said to have been heard."""
    from app.core import radio
    alone = radio.load({"transmitters": docs["transmitters"]}, objects)
    assert alone.satellites[SO50].name == "SAUDISAT 1C" and [k for k, _, _ in alone.groups(radio_time())] == ["rest"]
    empty = copy.deepcopy(docs["transmitters"])
    empty["records"] = []
    assert radio.load({"transmitters": empty}, objects) is None and radio.load({}, objects) is None


def test_without_signals_there_is_no_page_menu_entry_section_or_sitemap_line(client, monkeypatch):
    """As production is until the pipeline's first run with the radio datasets."""
    from app.core.state import get_app_data
    assert "<loc>https://www.sattrackapp.com/radio</loc>" in client.get("/sitemap.xml").get_data(as_text=True)
    monkeypatch.setitem(get_app_data()["data"], "radio", None)
    missing = client.get("/radio")
    assert missing.status_code == 404 and "The frequencies aren't available right now" in html.unescape(missing.get_data(as_text=True))
    assert client.get("/radio/signals.json").status_code == 404
    from app.layouts.layout_navbar import bar_html, search_extras   # not a page: the server keeps some for later tests
    assert "nav-tools-radio" not in bar_html() and '"/radio"' not in search_extras()
    assert section(client, QO100) is None
    assert "/radio</loc>" not in client.get("/sitemap.xml").get_data(as_text=True)


def test_search_finds_the_page_by_what_people_call_it():
    from app.layouts.layout_navbar import search_extras
    hit = next(p for p in json.loads(search_extras())["pages"] if p["href"] == "/radio")
    assert hit["name"] == "Radio satellites" and "ham radio" in hit["words"] and "doppler" in hit["words"]
