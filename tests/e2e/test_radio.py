"""E2E: the Radio satellites page (D-128), the Radio section of a satellite's page and the tracker card's radio line, in
headless Chromium on the sample's SatNOGS and AMSAT records (tests/app_data/README.md), as production runs them.

- Parity: every next pass, its five tuning moments (Doppler on both frequencies) and which satellites are above the
  place now, against tests/e2e/_passes_reference.py (Python's sgp4 and geometry written out there), never the page.
- Controls: every visible control changes the list the way it says, checked against the sample files read here.
- The reminder file; the place: guessed, changed, kept, and in no request; the closed section and the links that open it;
  no overflow and no browser error at eight widths.

The clock is NOW (21 Nov 2026, 16:00 UTC) in London: _passes_support.Visit.
"""
import functools
import gzip
import json
import re
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

import _passes_reference as reference
from _passes_support import DAY, LONDON, NOW_MS, TIMEOUT, Visit, clock, records
from _support import APP_DATA_DIR

C_KM_S = 299792.458
QO100, TEVEL, GOES = 43700, 63215, 41866
WIDTHS = (1440, 1280, 1024, 768, 412, 390, 360, 320)
READY = "!!(window.sattrackRadio && (window.sattrackRadio.error || window.sattrackRadio.done))"


@functools.lru_cache(maxsize=None)
def signals():
    """{satcat_id: its records with a downlink} for the objects in the sample, read from the files."""
    rows = json.loads(gzip.decompress((APP_DATA_DIR / "transmitters.json.gz").read_bytes()))["records"]
    out = {}
    for r in rows:
        if r["satcat_id"] in records() and r["satnogs_downlink_low_hz"] is not None:
            out.setdefault(r["satcat_id"], []).append(r)
    return out


def having(test):
    return {i for i, rows in signals().items() if any(test(r) for r in rows)}


def amateur(r):
    return r["signal_group"] == "amateur"


@functools.lru_cache(maxsize=None)
def angle_now(satcat_id, ms=NOW_MS):
    return reference.at(records()[satcat_id], *LONDON, ms)["angle"]


@functools.lru_cache(maxsize=None)
def next_pass(satcat_id):
    found = reference.passes(records()[satcat_id], *LONDON, NOW_MS, NOW_MS + DAY, 10)
    return found[0] if found else None


@functools.lru_cache(maxsize=None)
def low_orbit():
    return tuple(i for i in signals() if records()[i]["orbital_period"] < 200)


@pytest.fixture
def visit(browser, base_url):
    made = []

    def make(path="/radio", ready=True, **kwargs):
        v = Visit(browser, base_url, **kwargs)
        made.append(v)
        v.page.goto(base_url + path, wait_until="domcontentloaded")
        if ready:
            settled(v)
        return v
    yield make
    errors = [e for v in made for e in v.errors + v.page.evaluate("window.__csp || []")]
    for v in made:
        v.close()
    assert errors == []


def settled(v):
    v.wait(READY)
    assert v.page.evaluate("window.sattrackRadio.error") is None


def listed(page):
    """The satellites in the list, in order, with everything folded behind "Show more" opened."""
    while page.locator(".rd-morebtn").count():
        page.locator(".rd-morebtn").first.click()
    return [int(i) for i in page.evaluate("[...document.querySelectorAll('#rd-list .rd-row')].map(r => r.dataset.sat)")]


def select(page, satcat_id):
    page.locator(f'#rd-list .rd-row[data-sat="{satcat_id}"]').click()
    expect(page.locator(f'#rd-list .rd-row[data-sat="{satcat_id}"]')).to_have_attribute("aria-current", "true")


# ---- parity ---------------------------------------------------------------------------------------------------------------

def test_the_next_passes_and_tuning_match_python_sgp4(visit):
    """Every low-orbit satellite with a signal: the pass's start and end within 2 s, and the frequencies to listen and
    transmit on at five moments through it within the 1 kHz the page shows. A wrong sign or a missing turn of the Earth
    is off by far more: the shift at 436 MHz is up to 10 kHz."""
    page = visit("/radio#all").page
    shown, shifts = listed(page), 0
    for i in low_orbit():
        assert i in shown
        select(page, i)
        want = next_pass(i)
        got = page.evaluate("(i) => window.sattrackRadio.next[i]", i)
        if want is None:
            assert got is None, i
            continue
        for key in ("rise", "set"):
            assert abs(got[key]["t"] - want[key]["t"]) <= 2000, (i, key)
        assert abs(got["peak"]["el"] - want["peak"]["angle"]) <= 0.05, i
        shown_as = page.locator("#rd-side .rd-main2 dd").all_inner_texts()      # listen, and transmit when amateur
        two_way = len(shown_as) == 2 and shown_as[1] != "Receive only"
        row = next(r for r in signals()[i] if f"{r['satnogs_downlink_low_hz'] / 1e6:.3f}" == shown_as[0].split(" to ")[0]
                   and (amateur(r) and r["satnogs_uplink_low_hz"] is not None) == two_way)
        middle = lambda low, high: (low + high) / 2 if high else low
        moments = [want["rise"]["t"] + (want["set"]["t"] - want["rise"]["t"]) * k / 4 for k in range(5)]
        away = [reference.moving_away(records()[i], *LONDON, t) for t in moments]
        table = {r.locator("th").inner_text(): r.locator("td").all_inner_texts() for r in page.locator(".rd-tune tr").all()}
        sent = middle(row["satnogs_downlink_low_hz"], row["satnogs_downlink_high_hz"]) * (1 + (row["satnogs_downlink_drift_ppb"] or 0) / 1e9)
        slack = 1100 * max(1, sent / 1e9)   # 1 kHz shown, more above 1 GHz where 2 s of a pass moves the shift further
        for told, v in zip(table["Listen"], away):
            assert abs(float(told) * 1e6 - sent * (1 - v / C_KM_S)) <= slack, (i, told, v)
        shifts = max(shifts, max(abs(sent * v / C_KM_S) for v in away))
        if two_way:
            up = middle(row["satnogs_uplink_low_hz"], row["satnogs_uplink_high_hz"])
            for told, v in zip(table["Send"], away):
                assert abs(float(told) * 1e6 - up * (1 + v / C_KM_S)) <= 1100, (i, told, v)
        else:
            assert "Send" not in table
    assert shifts > 5000 and next_pass(TEVEL) is not None   # a real shift was checked, and one with a transmit frequency


def busiest():
    """The middle of a low satellite's next pass when the most satellites with a signal are up."""
    middles = [(p["rise"]["t"] + p["set"]["t"]) / 2 for p in map(next_pass, low_orbit()) if p]
    return max(middles, key=lambda ms: sum(angle_now(i, ms) > 10.1 for i in signals()))


@pytest.mark.parametrize("when", ["now", "busiest"])
def test_above_me_now_is_exactly_what_is_above_ten_degrees(visit, when):
    ms = NOW_MS if when == "now" else busiest()
    v = visit("/radio#all-now", now_ms=ms)
    sure = {i for i in signals() if angle_now(i, ms) > 10.5}
    near = {i for i in signals() if 9.5 <= angle_now(i, ms) <= 10.5}      # the page takes a few seconds to open
    got = set(listed(v.page))
    assert sure <= got <= sure | near and QO100 in got and (when == "now" or len(sure) >= 2)
    count = f"{len(got)} satellite{'' if len(got) == 1 else 's'} above you at"
    expect(v.page.locator("#rd-count")).to_have_text(re.compile(rf"^{count} \d\d:\d\d with a recorded signal\.$"))
    # every one of them is up: none shows a later pass (27 Dec 2026: passes of many hours did)
    for text in v.page.locator("#rd-list .rd-row .rd-c4").all_inner_texts():
        assert re.match(r"(Up now|Always up)", text), text


def test_a_pass_of_many_hours_already_under_way_is_this_pass(visit):
    """27 Dec 2026: a satellite on a very high, stretched orbit that had been up for hours showed its next pass instead.
    The sample has none with a signal, so one of its low satellites is given such an orbit, placed by the reference."""
    base = dict(records()[TEVEL], mean_motion=2.006, eccentricity=0.72, inclination=63.4, arg_of_pericenter=270.0,
                bstar=0.0, mean_motion_dot=0.0, mean_motion_ddot=0.0, orbital_period=1436.07 / 2.0)
    angle = lambda orbit, hours: reference.at(orbit, *LONDON, NOW_MS + hours * 3600000)["angle"]
    orbits = (dict(base, ra_of_asc_node=float(node), mean_anomaly=float(anomaly))
              for node in range(0, 360, 20) for anomaly in range(0, 360, 15))
    # up for the last 2 hours and the next 6 (the page looks 4 hours ahead first), then down
    high = next(o for o in orbits if min(angle(o, h / 2) for h in range(-4, 13)) > 15)
    up = [t for t in range(0, 24 * 60) if angle(high, t / 60) < 10]
    ends = NOW_MS + up[0] * 60000
    fields = ("epoch", "mean_motion", "eccentricity", "inclination", "ra_of_asc_node", "arg_of_pericenter", "mean_anomaly",
              "bstar", "mean_motion_dot", "mean_motion_ddot")
    v = visit(ready=False)

    def high_orbit(route):
        doc = route.fetch().json()
        s = next(s for s in doc["satellites"] if s["id"] == TEVEL)
        s["o"], s["p"] = [high[f] for f in fields], high["orbital_period"]
        route.fulfill(json=doc)
    v.context.route("**/radio/signals.json", high_orbit)
    v.page.goto(v.base + "/radio#now", wait_until="domcontentloaded")
    v.page.reload(wait_until="domcontentloaded")
    settled(v)
    text = v.page.locator(f'#rd-list .rd-row[data-sat="{TEVEL}"] .rd-c4').inner_text()
    told = re.fullmatch(r"Up now\s+until (?:\w{3} )?(\d\d:\d\d)", text)
    assert told and told.group(1) in {clock(ends + k * 60000) for k in (-1, 0, 1)}, text


def test_a_satellite_that_never_sets_shows_where_to_point(visit):
    """QO-100 has no pass to draw (owner, 27 Dec 2026: "Why does this radio not have a visual"): its card says why, and
    shows its place in the sky."""
    page = visit().page
    select(page, QO100)
    side, want = page.locator("#rd-side"), reference.at(records()[QO100], *LONDON, NOW_MS)
    expect(side.locator(".rd-orbit")).to_have_text("Geostationary orbit. Circles once a day, in step with the Earth's turning.")
    expect(side.locator("h3")).to_have_text("Always above your horizon")
    expect(side.locator("svg text").last).to_have_text(f"{round(want['angle'])}° up")
    expect(side).to_contain_text("a fixed dish can point at it")
    expect(page.locator(f'#rd-list .rd-row[data-sat="{QO100}"] .rd-c4')).to_have_text("Always up")
    # the dot stands over its compass direction: between the labels either side of the reference's bearing
    dot = float(side.locator("svg circle").get_attribute("cx"))
    marks = {t.inner_html(): float(t.get_attribute("x")) for t in side.locator("svg .rd-dir").all()}
    points = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    before, after = points[int(want["bearing"] // 45)], points[(int(want["bearing"] // 45) + 1) % 8]
    share = (want["bearing"] % 45) / 45
    assert abs(dot - (marks[before] + (marks[after] - marks[before]) * share)) < 1


# ---- the controls -----------------------------------------------------------------------------------------------------------

def band_ids(low, high, test=amateur):
    return having(lambda r: test(r) and low <= r["satnogs_downlink_low_hz"] < high)


def test_every_control_changes_the_list_the_way_it_says(visit):
    v = visit()
    page, everything = v.page, set(signals())
    assert set(listed(page)) == having(amateur)
    used = {"rd-amateur", "rd-all", "rd-find", "rd-kind", "rd-band", "rd-now", "rd-change"}
    seen = page.evaluate("""[...document.querySelectorAll('#rd-bar button, #rd-bar input, #rd-tools input, #rd-tools select,"""
                         """ #rd-tools button')].filter(e => e.offsetParent).map(e => e.id)""")
    assert set(seen) == used                                    # a new control needs a check here

    page.locator("#rd-all").click()
    assert set(listed(page)) == everything and page.url.endswith("#all")
    page.locator("#rd-band").select_option("s")
    assert set(listed(page)) == band_ids(1e9, 1e12, lambda r: True)
    page.locator("#rd-band").select_option("v")
    assert set(listed(page)) == band_ids(144e6, 146e6, lambda r: True)
    page.locator("#rd-band").select_option("")
    page.locator("#rd-amateur").click()
    assert set(listed(page)) == having(amateur) and "#" not in page.url

    kind = page.locator("#rd-kind")
    kind.select_option("two")
    assert set(listed(page)) == having(lambda r: amateur(r) and r["satnogs_uplink_low_hz"])
    kind.select_option("linear")
    assert set(listed(page)) == {QO100}
    kind.select_option("voice")
    assert set(listed(page)) == {TEVEL}
    kind.select_option("")
    page.locator("#rd-now").check()
    assert page.url.endswith("#now") and set(listed(page)) <= {i for i in having(amateur) if angle_now(i) > 9.9}
    page.locator("#rd-now").uncheck()
    assert set(listed(page)) == having(amateur)


def test_search_finds_a_satellite_by_either_name_or_its_number(visit):
    """Five searches on one page, the box emptied between them (31 Dec 2026; was a page load for each)."""
    page = visit().page
    for typed, found in (("qo100", QO100), ("QO-100", QO100), ("hail", QO100), ("43700", QO100), ("tevel", TEVEL)):
        page.locator("#rd-find").fill(typed)
        assert listed(page) == [found], f"searching “{typed}”"
        expect(page.locator("#rd-count")).to_contain_text(f"matching “{typed}”")
        page.locator("#rd-find").fill("")
        assert set(listed(page)) == having(amateur), f"after emptying the box of “{typed}”"


def test_search_says_why_a_match_is_not_in_the_list(visit):
    page = visit().page
    page.locator("#rd-find").fill("goes")
    expect(page.locator("#rd-found")).to_contain_text("1 match outside your filters")
    expect(page.locator("#rd-found .rd-row")).to_contain_text("No amateur signal")
    expect(page.locator("#rd-found .rd-row")).to_have_attribute("href", f"/satellite/{GOES}#sat-sec-radio")
    page.locator("#rd-find").fill("zzz")
    expect(page.locator("#rd-found")).to_contain_text("No satellite with a recorded signal matches “zzz”")


def test_a_signal_that_is_not_amateur_never_says_where_to_transmit(visit):
    page = visit("/radio#all").page
    listed(page)
    select(page, GOES)
    expect(page.locator("#rd-side")).to_contain_text("Not an amateur channel")
    expect(page.locator("#rd-side")).not_to_contain_text("Transmit")


def test_all_their_passes_opens_passes_with_the_listed_satellites(visit):
    v = visit()
    want = {str(i) for i in listed(v.page)}
    link = v.page.locator("#rd-allpasses")
    href = link.get_attribute("href")
    assert set(re.search(r"sat=([\d,]+)", href).group(1).split(",")) == want and href.endswith("&show=all")
    link.click()
    expect(v.page.locator("#p-title")).to_be_visible(timeout=TIMEOUT)
    assert "/passes" in v.page.url


def test_the_reminder_is_a_calendar_file_with_the_frequencies(visit):
    page = visit("/radio").page
    listed(page)
    want = next_pass(TEVEL)
    assert want and want["rise"]["t"] > NOW_MS
    select(page, TEVEL)
    with page.expect_download() as got:
        page.locator("#rd-remind").click()
    raw = open(got.value.path(), "rb").read()
    assert all(len(line) <= 75 for line in raw.split(b"\r\n"))
    text = raw.decode().replace("\r\n ", "")
    stamp = lambda name: datetime.strptime(re.search(rf"{name}:(\d{{8}}T\d{{6}})Z", text).group(1), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc).timestamp() * 1000
    assert abs(stamp("DTSTART") - want["rise"]["t"]) <= 3000 and abs(stamp("DTEND") - want["set"]["t"]) <= 3000
    assert "TEVEL2-6 on 436.400 MHz" in text and f"/satellite/{TEVEL}#sat-sec-radio" in text and "TRIGGER:-PT10M" in text
    assert len(re.findall(r"listen \d+\.\d{3}\\, send \d+\.\d{3} MHz", text)) == 3
    assert "51.5" not in text and "London" not in text      # the visitor's place is not in the file


# ---- the place ----------------------------------------------------------------------------------------------------------------

def test_the_place_is_guessed_changed_and_kept_only_when_asked_and_never_sent(visit):
    v = visit()
    page = v.page
    expect(page.locator("#rd-place")).to_contain_text("Near London (from your time zone)")
    page.locator("#rd-change").click()
    expect(page.locator("#rd-placenote")).to_contain_text("never sent")
    page.locator("#rd-town").fill("Sydney")
    page.locator("#rd-hits button").first.click()
    expect(page.locator("#rd-place")).to_contain_text("For Sydney")
    settled(v)
    assert page.evaluate("localStorage.getItem('sattrack.passes.v1')") is None      # not ticked: this visit only
    page.locator("#rd-change").click()
    page.locator("#rd-keep").check()
    page.locator("#rd-town").fill("Sydney")
    page.locator("#rd-hits button").first.click()
    settled(v)
    page.reload(wait_until="domcontentloaded")
    settled(v)
    expect(page.locator("#rd-place")).to_contain_text("For Sydney")
    for method, url, body in v.requests:
        if url == v.base + "/_did":   # the click count: this action's bare name and nothing more (D-142)
            assert (method, body) == ("POST", "radio_passes_found"), (method, body)
            continue
        assert method == "GET" and not body and not re.search(r"Sydney|-33\.|151\.|51\.5", url), url


# ---- the satellite's page and the tracker's card --------------------------------------------------------------------------------

def test_the_satellite_pages_section_opens_on_request_and_from_a_radio_link(visit):
    v = visit(f"/satellite/{QO100}", ready=False)
    box, body = v.page.locator("#sat-sec-radio"), v.page.locator("#sat-sec-radio .rd-body")
    expect(box).to_be_visible()
    expect(body).to_be_hidden()
    box.locator("summary").first.click()
    expect(body).to_be_visible()
    v.page.goto(v.base + "/radio", wait_until="domcontentloaded")
    settled(v)
    select(v.page, QO100)
    v.page.locator("#rd-side a", has_text="See its page").click()
    expect(v.page.locator("#sat-sec-radio .rd-body")).to_be_visible()


def test_the_trackers_card_links_an_amateur_satellite_to_its_frequencies(warm_page, viewer_url):
    from test_viewer import wait_until
    page = warm_page
    link = page.locator("#sattrack-select a", has_text="Amateur: see frequencies")
    page.goto(viewer_url + f"/sat_visualisation#v=1&sat={QO100}", wait_until="domcontentloaded")
    wait_until(page, "() => !!(window.sattrackViewer && window.sattrackViewer.ready)")
    expect(link).to_have_attribute("href", f"/satellite/{QO100}#sat-sec-radio", timeout=TIMEOUT)


# ---- layout -------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["/radio", "/radio#all-now", f"/satellite/{QO100}#sat-sec-radio"])
def test_nothing_overflows_at_any_width(visit, path):
    v = visit(path, ready=path.startswith("/radio"))
    page = v.page
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 900})
        if path.startswith("/radio"):
            settled(v)
            if not page.locator("#rd-side").is_visible():      # a phone: the card opens under the row
                page.locator("#rd-list .rd-row").first.click()
            expect(page.locator("#rd-side")).to_be_visible()
        wide = page.evaluate("""() => { const w = document.documentElement.clientWidth;
          const bad = [...document.querySelectorAll('main *')].filter(e => e.offsetParent && !e.closest('svg')
            && (e.getBoundingClientRect().right > w + 1 || (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline'
                && e.tagName !== 'SELECT' && e.tagName !== 'INPUT')));
          return [document.documentElement.scrollWidth > w, bad.map(e => e.tagName + '.' + e.className + ' ' + e.textContent.slice(0, 40))]; }""")
        assert wide == [False, []], (path, width, wide)
