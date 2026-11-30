"""E2E: the globe's time bar (roadmap 3.15 and 3.5's time controls; D-065; static/viewer/timebar.js).

- The bar is there by default: LIVE and the UTC time, on the second, in a strip of its own under the globe.
- Every control has an effect (pause, play, speeds, the slider by keyboard, back to live, UTC / local), and every
  control in the bar is listed with the test that checks it (no dead controls).
- Positions: the dots drawn after moving the time match the Python sgp4 library at the time shown (50 m).
- Everything that reads the time keeps up: the orbit line stays on its satellite while time runs fast, the element
  set's age is its age at the time shown, the card's height and speed and the ground track are sgp4's at the time
  shown, share links carry no time, Follow is released above 100x.
- The keep-up guard: a play speed the worker cannot keep up with is lowered to one it can, and says so.
- Layout: no sideways scroll; the bar keeps clear of the details card, the zoom buttons, the status box, the page
  footer and the full-screen drawer, on a laptop and a phone; satellite hover never reaches the bar.
- Measurements for the decision record (speeds on the full-size catalogue; screenshots when SATTRACK_SHOT_DIR is set).
"""
import calendar
import math
import os
import re
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_selection import geodetic, phone, python_state
from test_viewer import check_security, open_viewer, python_positions, report, sample_records, wait_until

CLOCK = re.compile(r"^LIVE · \d{1,2} [A-Z][a-z]{2} \d{4} \d\d:\d\d:\d\d UTC$")
STATE = "window.sattrackViewer.timeState()"


def settled(page):
    wait_until(page, f"() => {STATE}.settled")
    page.wait_for_timeout(150)
    wait_until(page, f"() => {STATE}.settled")
    return page.evaluate(STATE)


def select_one(page, fly=False, leo=False):
    """Select a shown sample object (a low orbit one when asked for) and return its SATCAT number."""
    shown = page.evaluate("window.sattrackViewer.shownIds()")
    if leo:
        low = {r["satcat_id"] for r in sample_records()["records"] if r["mean_motion"] > 14 and r["eccentricity"] < 0.01}
        shown = [s for s in shown if s in low]
    sid = shown[0]
    assert page.evaluate(f"window.sattrackViewer.selectSatcat({sid}, {{fly: {str(fly).lower()}}})")
    return sid


def test_the_bar_is_there_by_default_with_live_utc_time_in_its_own_strip(page, viewer_url):
    open_viewer(page, viewer_url)
    bar = page.locator("#sattrack-timebar")
    expect(bar).to_be_visible()
    text = page.evaluate("window.sattrackViewer.timebar.text")
    assert CLOCK.match(text), text
    shown = page.evaluate("Date.parse(document.querySelector('.sattrack-timebar-clock').dateTime)")
    assert abs(shown - time.time() * 1000) < 3000
    seen = set()
    for _ in range(12):   # it ticks: at least three different seconds in 3 s
        seen.add(bar.locator(".sattrack-timebar-clock").inner_text())
        page.wait_for_timeout(250)
    assert len(seen) >= 3
    assert bar.get_attribute("data-state") == "live"
    st = page.evaluate(STATE)
    assert st["live"] and st["playing"] and st["rate"] == 1 and abs(st["offsetMs"]) < 1500
    expect(page.locator("#sattrack-time-now")).to_be_hidden()        # nothing to go back to while live
    # the bar carries the time, so the status line holds the count alone
    status = page.locator(".sattrack-viewer-status").inner_text()
    assert "UTC" not in status and re.fullmatch(r"[\d,]+ objects shown", status), status
    # along the bottom of the globe, directly above the credits, and the canvas ends above it
    b, c, g = bar.bounding_box(), page.locator(".sattrack-viewer-credits").bounding_box(), page.locator("#globe").bounding_box()
    canvas = page.locator("#globe canvas").first.bounding_box()
    assert abs(b["y"] + b["height"] - c["y"]) <= 1 and abs(b["width"] - g["width"]) <= 1
    assert abs(canvas["y"] + canvas["height"] - b["y"]) <= 1
    assert b["height"] <= 44                                         # one slim line on a laptop
    # the drawing buffer follows the smaller canvas (no stretched globe)
    ratio = page.evaluate("""() => { const c = document.querySelector('#globe canvas');
        return [c.width / c.clientWidth, c.height / c.clientHeight]; }""")
    assert abs(ratio[0] - ratio[1]) < 0.02, ratio
    check_security(page)
    assert page.errors == []


def test_pause_play_speeds_and_back_to_live(page, viewer_url):
    open_viewer(page, viewer_url)
    bar = page.locator("#sattrack-timebar")
    play, now = page.locator("#sattrack-time-play"), page.locator("#sattrack-time-now")
    expect(page.locator("#sattrack-time-rate-1")).to_have_attribute("aria-pressed", "true")
    play.click()                                     # pause
    expect(play).to_have_text("Play")
    expect(bar).to_have_attribute("data-state", "paused")
    expect(bar.locator(".sattrack-timebar-state")).to_have_text("PAUSED")
    t0 = page.evaluate(STATE)["ms"]
    page.wait_for_timeout(1500)
    st = page.evaluate(STATE)
    assert st["ms"] == t0 and st["playing"] is False and st["live"] is False
    expect(bar.locator(".sattrack-timebar-offset")).to_contain_text("behind now · estimated")
    expect(bar.locator("[role=status]")).to_contain_text("Paused")
    play.click()                                     # play again: behind now, so not live
    expect(play).to_have_text("Pause")
    expect(bar.locator(".sattrack-timebar-state")).to_have_text("NOT LIVE")
    expect(now).to_be_visible()
    page.locator("#sattrack-time-rate-100").click()
    expect(page.locator("#sattrack-time-rate-100")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#sattrack-time-rate-1")).to_have_attribute("aria-pressed", "false")
    a = page.evaluate(f"[{STATE}.ms, performance.now()]")
    page.wait_for_timeout(2000)
    b = page.evaluate(f"[{STATE}.ms, performance.now()]")
    speed = (b[0] - a[0]) / (b[1] - a[1])
    assert 80 <= speed <= 120, speed
    expect(bar.locator(".sattrack-timebar-offset")).to_contain_text("ahead of now · estimated · 100×")
    assert "replay" not in bar.inner_text().lower()
    now.click()
    expect(bar).to_have_attribute("data-state", "live")
    expect(now).to_be_hidden()
    st = settled(page)
    assert st["live"] and st["rate"] == 1 and st["playing"] and abs(st["offsetMs"]) < 2000
    expect(page.locator("#sattrack-time-rate-1")).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("document.activeElement.id") == "sattrack-time-play"   # focus isn't lost with the hidden button
    check_security(page)
    assert page.errors == []


def test_the_slider_works_by_keyboard_and_the_dots_match_python_sgp4_at_the_time_shown(page, viewer_url):
    """Parity for a moved clock: paused six hours ahead and a day behind (set through the slider, after a nudge by
    keyboard), the positions the dots are drawn at are those of the Python sgp4 library at the time the bar shows."""
    open_viewer(page, viewer_url)
    slider = page.locator("#sattrack-time-scrub")
    page.locator("#sattrack-time-play").click()      # pause, so the time shown stands still
    slider.focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    st = settled(page)
    assert 100_000 <= st["offsetMs"] <= 125_000 and not st["live"]       # two minutes ahead (less the pause)
    assert slider.get_attribute("aria-valuetext") == "2 min ahead of now, estimated positions"
    slider.fill("360")
    st = settled(page)
    assert abs(st["offsetMs"] - 360 * 60000) < 5000
    expect(page.locator(".sattrack-timebar-offset")).to_contain_text("6 h 0 min ahead of now")
    for hours in (6, -24):
        if hours < 0:
            slider.fill(str(hours * 60))
            st = settled(page)
            assert abs(st["offsetMs"] - hours * 3600e3) < 5000
        when = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(st["ms"] / 1000)) + f".{int(st['ms'] % 1000):03d}Z"
        drawn = {r[0]: r[1:] for r in page.evaluate("window.sattrackViewer.drawnPositions()")}
        py, _ = python_positions(sample_records()["records"], when)
        assert len(drawn) > 50
        diffs = sorted((math.dist(drawn[sid], py[sid]), sid) for sid in drawn)
        report(f"\ntime bar parity, drawn dots at {when} ({hours:+d} h): {len(diffs)} objects, max {diffs[-1][0] * 1000:.2f} m")
        assert diffs[-1][0] <= 0.050
    slider.fill("0")                                  # the middle is "now": back to live
    wait_until(page, f"() => {STATE}.live")
    assert page.errors == []


def test_pausing_after_fast_play_shows_exact_positions(page, viewer_url):
    """At 1000x the worker's samples are minutes apart and the dots are interpolated between them (some km off, under
    a pixel). Paused, they must be exact again: the samples are fetched afresh a second apart."""
    open_viewer(page, viewer_url)
    page.locator("#sattrack-time-rate-1000").click()
    wait_until(page, "() => window.sattrackViewer.step >= 60")
    page.wait_for_timeout(1500)
    page.locator("#sattrack-time-play").click()
    st = settled(page)
    assert not st["playing"] and st["offsetMs"] > 600_000 and page.evaluate("window.sattrackViewer.step") <= 2
    when = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(st["ms"] / 1000)) + f".{int(st['ms'] % 1000):03d}Z"
    drawn = {r[0]: r[1:] for r in page.evaluate("window.sattrackViewer.drawnPositions()")}
    py, _ = python_positions(sample_records()["records"], when)
    worst = max(math.dist(drawn[sid], py[sid]) for sid in drawn)
    report(f"time bar parity, paused after 1000x at {when}: {len(drawn)} objects, max {worst * 1000:.2f} m")
    assert len(drawn) > 50 and worst <= 0.050
    assert page.errors == []


def test_playing_stops_at_the_end_of_the_range(page, viewer_url):
    open_viewer(page, viewer_url)
    page.locator("#sattrack-time-scrub").fill("1439")
    page.locator("#sattrack-time-rate-1000").click()
    wait_until(page, f"() => !{STATE}.playing", timeout_s=30)
    st = page.evaluate(STATE)
    assert abs(st["offsetMs"] - 86400e3) < 5000
    expect(page.locator("#sattrack-timebar")).to_have_attribute("data-state", "paused")
    expect(page.locator(".sattrack-timebar-offset")).to_contain_text("1 day ahead of now")
    page.locator("#sattrack-time-play").click()       # Play at the end starts again from now
    wait_until(page, f"() => {STATE}.live")
    assert page.errors == []


def test_utc_and_local_time(browser, viewer_url):
    context = browser.new_context(viewport={"width": 1366, "height": 900}, timezone_id="Asia/Kolkata")
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    page = context.new_page()
    try:
        open_viewer(page, viewer_url)
        zone = page.locator("#sattrack-time-zone")
        expect(zone).to_have_text("UTC")              # UTC unless the visitor asks for local time
        utc = page.evaluate("Date.parse(document.querySelector('.sattrack-timebar-clock').dateTime)")
        zone.click()
        expect(zone).to_have_text("UTC+5:30")
        text = page.locator(".sattrack-timebar-clock").inner_text()
        assert text.split(" ")[3][:5] in {time.strftime("%H:%M", time.gmtime(utc / 1000 + 5.5 * 3600 + extra))
                                          for extra in (0, 60)}
        page.reload(wait_until="domcontentloaded")    # the browser remembers the choice
        wait_until(page, "() => !!(window.sattrackViewer && window.sattrackViewer.ready)")
        expect(page.locator("#sattrack-time-zone")).to_have_text("UTC+5:30")
        page.locator("#sattrack-time-zone").click()
        expect(page.locator("#sattrack-time-zone")).to_have_text("UTC")
    finally:
        context.close()


def test_reduced_motion_offers_no_fast_speeds(browser, viewer_url):
    context = browser.new_context(viewport={"width": 1366, "height": 900}, reduced_motion="reduce")
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    page = context.new_page()
    try:
        open_viewer(page, viewer_url)
        assert page.evaluate("window.sattrackViewer.timebar.rates") == [1, 10]
        assert page.locator("#sattrack-time-rate-100").count() == 0
        page.locator("#sattrack-time-rate-10").click()
        wait_until(page, f"() => {STATE}.rate === 10")
    finally:
        context.close()


# Every control in the bar and the test that checks it does something (no dead controls in production)
BAR_CONTROLS = {
    "sattrack-time-zone": "test_utc_and_local_time",
    "sattrack-time-play": "test_pause_play_speeds_and_back_to_live",
    "sattrack-time-rate-1": "test_pause_play_speeds_and_back_to_live",
    "sattrack-time-rate-10": "test_every_bar_control_has_an_effect_check",
    "sattrack-time-rate-100": "test_pause_play_speeds_and_back_to_live",
    "sattrack-time-rate-1000": "test_playing_stops_at_the_end_of_the_range",
    "sattrack-time-scrub": "test_the_slider_works_by_keyboard_and_the_dots_match_python_sgp4_at_the_time_shown",
    "sattrack-time-now": "test_pause_play_speeds_and_back_to_live",
    "sattrack-time-more": "test_on_a_phone_the_bar_keeps_clear_of_everything_else",
}


def test_every_bar_control_has_an_effect_check(page, base_url):
    """Run as production does (base_url): every button and input in the time bar, shown or not yet shown, is listed
    above with the test that checks it, so a new control can't ship unchecked."""
    open_viewer(page, base_url)
    page.locator("#sattrack-time-rate-10").click()
    wait_until(page, f"() => {STATE}.rate === 10")
    a = page.evaluate(f"[{STATE}.ms, performance.now()]")
    page.wait_for_timeout(1500)
    b = page.evaluate(f"[{STATE}.ms, performance.now()]")
    assert 8 <= (b[0] - a[0]) / (b[1] - a[1]) <= 12
    ids = set(page.evaluate("[...document.querySelectorAll('#sattrack-timebar button, #sattrack-timebar input')].map(e => e.id)"))
    assert ids == set(BAR_CONTROLS)
    assert all(name in globals() for name in BAR_CONTROLS.values())
    # reachable in order by keyboard: Tab from the first control walks the visible ones
    page.locator("#sattrack-time-zone").focus()
    order = []
    for _ in range(7):
        page.keyboard.press("Tab")
        order.append(page.evaluate("document.activeElement.id"))
    assert order == ["sattrack-time-play", "sattrack-time-rate-1", "sattrack-time-rate-10", "sattrack-time-rate-100",
                     "sattrack-time-rate-1000", "sattrack-time-scrub", "sattrack-time-now"]
    # a visible focus ring on each
    outline = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
    assert outline != "none"


# ---- everything that reads the time ---------------------------------------------------------------------------------

def test_the_orbit_line_stays_on_its_satellite_while_time_runs_fast(page, viewer_url):
    """The orbit is drawn in the Earth-fixed frame of one moment; the Earth turns under it. With redraws held off, a
    low orbit satellite played at 1000x for a few seconds (the Earth turns several degrees: hundreds of km at that
    height) stays on its line, because the line is turned with the Earth on every frame. Then, with redraws back on,
    the line is drawn again as the satellite moves along."""
    open_viewer(page, viewer_url)
    select_one(page, leo=True)
    page.locator("#sattrack-select-orbit").click()
    wait_until(page, "() => (window.sattrackViewer.selectionLines || []).some(l => l.kind === 'orbit' && l.points > 100)")
    assert page.evaluate("window.sattrackViewer.orbitGap()") < 5
    page.evaluate("window.sattrackViewer.holdLineRedraw = true")
    t0 = page.evaluate(STATE)["ms"]
    page.locator("#sattrack-time-rate-1000").click()
    gaps = []
    for _ in range(12):
        page.wait_for_timeout(250)
        gaps.append(page.evaluate("window.sattrackViewer.orbitGap()"))
    page.locator("#sattrack-time-play").click()
    moved_s = (page.evaluate(STATE)["ms"] - t0) / 1000
    turned_km = 7.292115855e-5 * moved_s * 6800       # how far the Earth's turn would have carried the line
    report(f"\norbit line: {moved_s:.0f} s of time played, Earth turned {turned_km:.0f} km at this height; "
           f"dot to line at most {max(gaps):.1f} km")
    assert moved_s > 600 and turned_km > 300
    assert max(gaps) < 50, gaps                       # the dot itself is interpolated: some km off at this speed (D-065)
    page.evaluate("window.sattrackViewer.holdLineRedraw = false")
    draws = page.evaluate("window.sattrackViewer.lineDraws")
    page.locator("#sattrack-time-play").click()
    wait_until(page, f"() => window.sattrackViewer.lineDraws >= {draws + 3}", timeout_s=30)
    assert page.evaluate("window.sattrackViewer.orbitGap()") < 30
    assert page.errors == []


def test_the_element_sets_age_is_its_age_at_the_time_shown(page, viewer_url):
    open_viewer(page, viewer_url)
    sid = select_one(page)
    record = next(r for r in sample_records()["records"] if r["satcat_id"] == sid)
    epoch = calendar.timegm(time.strptime(record["epoch"][:19], "%Y-%m-%dT%H:%M:%S"))

    def shown_age(pattern):
        text = source.text_content()   # the section may be folded
        found = re.search(pattern, text)
        assert found, text
        return float(found.group(1).replace(",", ""))

    wait_until(page, "() => !!document.querySelector('#sattrack-select-sec-orbit')")   # the card is built after the record arrives
    page.evaluate("document.querySelector('#sattrack-select-sec-orbit').open = true")
    source = page.locator("#sattrack-select-sec-orbit .sattrack-select-source")
    live_age = (time.time() - epoch) / 86400
    assert abs(shown_age(r"\(([\d,.]+) days old\)") - live_age) <= 0.06
    page.locator("#sattrack-time-play").click()
    page.locator("#sattrack-time-scrub").fill("1440")
    settled(page)
    age = (page.evaluate(STATE)["ms"] / 1000 - epoch) / 86400
    assert abs(age - live_age - 1) < 0.01
    wait_until(page, "() => document.querySelector('#sattrack-select-sec-orbit .sattrack-select-source')"
                     ".textContent.includes('at the time shown')")
    assert abs(shown_age(r"\(([\d,.]+) days old at the time shown\)") - age) <= 0.06
    assert page.errors == []


def test_the_cards_values_ground_track_and_share_link_at_a_moved_time(page, viewer_url):
    """Six hours ahead (paused), the card's height and speed are the Python sgp4 library's at the time shown, the
    ground track passes under the satellite's sub-point then (the Earth has turned 90 degrees since now, so a track
    left at "now" would be far off), and the share link and the page address carry no time (D-065)."""
    open_viewer(page, viewer_url)
    sid = select_one(page, leo=True)
    rec = next(r for r in sample_records()["records"] if r["satcat_id"] == sid)
    page.locator("#sattrack-select-ground").click()
    wait_until(page, "() => (window.sattrackViewer.selectionLines || []).some(l => l.kind === 'ground')")
    hash_live = page.evaluate("location.hash")
    page.locator("#sattrack-time-play").click()
    page.locator("#sattrack-time-scrub").fill("360")
    st = settled(page)
    when = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(st["ms"] // 1000)) + f".{int(st['ms'] % 1000):03d}Z"
    want = python_state(rec, when)
    # the card refreshes its live values once a second: wait for the values of the time shown
    wait_until(page, f"""() => {{ const L = window.sattrackViewer.selection.live;
        return L && Math.abs(L.heightKm - {want['heightKm']}) < 0.1; }}""")
    got = page.evaluate("window.sattrackViewer.selection.live")
    assert abs(got["speedKms"] - want["speedKms"]) < 1e-3
    expect(page.locator(".sattrack-select-peek-live, #sattrack-select .sattrack-select-facts").first).to_contain_text(
        f"{round(want['heightKm']):,}")
    wait_until(page, "() => window.sattrackViewer.groundPoints().length > 30")

    def nearest_deg(points):
        lat0, lon0 = math.radians(want["lat"]), math.radians(want["lon"])
        best = 180.0
        for k in range(0, len(points) - 2, 3):
            lat, lon, _ = geodetic(*points[k:k + 3])
            lat, lon = math.radians(lat), math.radians(lon)
            c = math.sin(lat0) * math.sin(lat) + math.cos(lat0) * math.cos(lat) * math.cos(lon - lon0)
            best = min(best, math.degrees(math.acos(max(-1.0, min(1.0, c)))))
        return best

    # redrawn for the time shown: within a sample spacing of the sub-point (~2 degrees for a low orbit)
    wait_until(page, f"() => Math.abs(window.sattrackViewer.timeState().ms - {st['ms']}) < 1")
    page.wait_for_timeout(1500)
    assert nearest_deg(page.evaluate("window.sattrackViewer.groundPoints()")) < 2.5
    assert page.evaluate("location.hash") == hash_live == f"#v=1&sat={sid}"
    page.locator("#sattrack-select-link").click()
    wait_until(page, "() => window.sattrackViewer.copied && window.sattrackViewer.copied.key === 'link'")
    assert page.evaluate("window.sattrackViewer.copied.text") == f"https://www.sattrackapp.com/sat_visualisation#v=1&sat={sid}"
    assert page.errors == []


def test_follow_is_released_above_100x_and_says_so(page, viewer_url):
    open_viewer(page, viewer_url)
    select_one(page)
    follow = page.locator("#sattrack-select-follow")
    follow.click()
    assert page.evaluate("window.sattrackViewer.selection.toggles.follow") is True
    page.locator("#sattrack-time-rate-100").click()                   # up to 100x Follow stays on
    wait_until(page, f"() => {STATE}.rate === 100")
    assert page.evaluate("window.sattrackViewer.selection.toggles.follow") is True
    expect(follow).to_be_enabled()
    page.locator("#sattrack-time-rate-1000").click()
    wait_until(page, "() => window.sattrackViewer.selection.toggles.follow === false")
    expect(follow).to_be_disabled()
    expect(follow).to_have_attribute("aria-pressed", "false")
    expect(page.locator(".sattrack-viewer-hint")).to_contain_text("Follow is off above 100×")
    expect(page.locator("#sattrack-timebar [role=status]")).to_contain_text("Follow switched off")
    page.locator("#sattrack-time-rate-10").click()                    # slower again: Follow is offered again
    expect(follow).to_be_enabled()
    expect(page.locator(".sattrack-viewer-hint")).not_to_contain_text("Follow")
    follow.click()
    assert page.evaluate("window.sattrackViewer.selection.toggles.follow") is True
    assert page.errors == []


# ---- the keep-up guard ---------------------------------------------------------------------------------------------

def starved_share(page, seconds):
    page.evaluate("() => { const S = window.sattrackViewer; S.frameMs.length = 0; S.starvedFrames = 0; }")
    page.wait_for_timeout(seconds * 1000)
    m = page.evaluate("window.sattrackViewer.metrics()")
    return m["starvedFrames"] / max(1, m["frames"]), m["frames"]


def test_a_speed_the_worker_cannot_keep_is_lowered_and_says_so(page, viewer_url):
    """Every worker pass is made to take 250 ms longer (a slow device). 1000x would need a pass inside 300 ms (what
    the longest sample spacing, 300 s, lasts at that speed) with half of it to spare, so the dots would hold and
    jump; the viewer plays at 500x instead, says so in the status box and the bar, and the dots keep moving. When
    passes are fast again, the speed asked for comes back."""
    open_viewer(page, viewer_url)
    page.evaluate("window.sattrackViewer.slowWorker(250)")
    page.wait_for_timeout(6500)                       # the pass time the viewer knows is the last five passes'
    page.locator("#sattrack-time-rate-1000").click()
    wait_until(page, "() => !!window.sattrackViewer.speedLimited")
    st = page.evaluate(STATE)
    assert st["wanted"] == 1000 and st["rate"] in (200, 500), st
    expect(page.locator("#sattrack-time-rate-1000")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".sattrack-viewer-hint")).to_contain_text(f"Playing at {st['rate']}×, not 1000×")
    expect(page.locator(".sattrack-timebar-offset")).to_contain_text(f"{st['rate']}× (slowed from 1000×)")
    expect(page.locator("#sattrack-timebar [role=status]")).to_contain_text("fastest this device can keep smooth")
    page.wait_for_timeout(2500)                       # past the change itself
    share, frames = starved_share(page, 5)
    st = page.evaluate(STATE)
    report(f"\nkeep-up guard, worker passes +250 ms: asked 1000×, playing {st['rate']}×, "
           f"{share:.0%} of {frames} frames drawn past the newest sample")
    assert st["rate"] in (200, 500) and share <= 0.10
    a = page.evaluate(f"[{STATE}.ms, performance.now()]")
    page.wait_for_timeout(2000)
    b = page.evaluate(f"[{STATE}.ms, performance.now()]")
    assert 0.8 * st["rate"] <= (b[0] - a[0]) / (b[1] - a[1]) <= 1.2 * st["rate"]
    page.evaluate("window.sattrackViewer.slowWorker(0)")
    wait_until(page, f"() => {STATE}.rate === 1000", timeout_s=40)
    expect(page.locator(".sattrack-viewer-hint")).not_to_contain_text("not 1000×")
    assert page.evaluate("window.sattrackViewer.speedLimited") is None
    assert page.errors == []


# ---- layout ---------------------------------------------------------------------------------------------------------

def boxes_overlap(a, b):
    return not (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
                or a["y"] + a["height"] <= b["y"] + 0.5 or b["y"] + b["height"] <= a["y"] + 0.5)


def no_sideways_scroll(pg):
    return pg.evaluate("document.scrollingElement.scrollWidth <= window.innerWidth")


def canvas_ends_above_the_bar(pg):
    boxes = pg.evaluate("""() => { const r = (s) => document.querySelector(s).getBoundingClientRect();
        return {canvas: r('#globe canvas').bottom, bar: r('.sattrack-timebar').top}; }""")
    return abs(boxes["canvas"] - boxes["bar"]) <= 1.5


FOLDED_ROW = """() => {
    const main = document.querySelector('.sattrack-timebar-main');
    const shown = [...main.children].filter(e => e.getClientRects().length);
    const rows = shown.map(e => e.getBoundingClientRect());
    const tallest = Math.max(...rows.map(r => r.height));
    return {names: shown.map(e => e.className), main: main.getBoundingClientRect().height, tallest,
            top: Math.min(...rows.map(r => r.top)), bottom: Math.max(...rows.map(r => r.bottom))};
}"""


@pytest.mark.parametrize("width,text_scale", [(360, 1.0), (390, 1.0), (412, 1.15)])
def test_on_a_phone_the_folded_bar_is_one_line(browser, viewer_url, width, text_scale):
    """Owner, 30 Nov: on a 412 px phone with its text size raised, "Time controls" wrapped onto a second line under
    the live badge, clock and zone. Folded, the four sit on one line at the touch size: 360 and 390 px at normal
    text, 412 px with text at 115% (the owner's phone; CSS zoom stands in for Android's font-size setting)."""
    context = browser.new_context(viewport={"width": width, "height": 800}, has_touch=True, is_mobile=True)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    pg = context.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    try:
        open_viewer(pg, viewer_url)
        expect(pg.locator("#sattrack-time-more")).to_be_visible()
        if text_scale != 1.0:
            pg.add_style_tag(content=f".sattrack-timebar {{ zoom: {text_scale}; }}")
            pg.wait_for_timeout(200)
        row = pg.evaluate(FOLDED_ROW)
        assert any("sattrack-timebar-more" in n for n in row["names"]) and len(row["names"]) == 4, row["names"]
        assert row["bottom"] - row["top"] <= row["tallest"] + 1, row          # one line, not two
        assert row["main"] <= row["tallest"] + 1, row
        assert pg.locator("#sattrack-time-more").bounding_box()["height"] >= 32 * text_scale   # still a finger target
        assert no_sideways_scroll(pg)
        assert pg.errors == []
    finally:
        context.close()


def test_on_a_phone_the_bar_keeps_clear_of_everything_else(browser, viewer_url):
    context, pg = phone(browser)
    try:
        open_viewer(pg, viewer_url)
        bar, more = pg.locator("#sattrack-timebar"), pg.locator("#sattrack-time-more")
        expect(pg.locator("#sattrack-time-play")).to_be_hidden()          # folded: one line
        assert no_sideways_scroll(pg)
        folded = bar.bounding_box()
        assert folded["height"] <= 50 and folded["x"] >= 0 and folded["x"] + folded["width"] <= 390
        assert canvas_ends_above_the_bar(pg)
        height = pg.evaluate("window.sattrackViewer.cameraHeight()")
        more.tap()
        expect(more).to_have_attribute("aria-expanded", "true")
        expect(pg.locator("#sattrack-time-play")).to_be_visible()
        expect(pg.locator("#sattrack-time-scrub")).to_be_visible()
        assert no_sideways_scroll(pg)
        pg.wait_for_timeout(400)
        assert canvas_ends_above_the_bar(pg)                               # the canvas made room for the open controls
        assert abs(pg.evaluate("window.sattrackViewer.cameraHeight()") - height) < 1   # and the camera stayed put
        for sel in ("#sattrack-time-play", "#sattrack-time-rate-1000", "#sattrack-time-scrub", "#sattrack-time-zone"):
            b = pg.locator(sel).bounding_box()
            assert b["x"] >= 0 and b["x"] + b["width"] <= 390, sel
            assert b["height"] >= 32, sel                                  # a finger-sized target
        pg.locator("#sattrack-time-play").tap()                           # a tap pauses; then the offset line shows
        wait_until(pg, f"() => !{STATE}.playing")
        assert no_sideways_scroll(pg)
        for open_ in (True, False):
            if not open_:
                more.tap()
                expect(pg.locator("#sattrack-time-play")).to_be_hidden()
            pg.wait_for_timeout(300)
            box = bar.bounding_box()
            assert canvas_ends_above_the_bar(pg)
            assert not boxes_overlap(box, pg.locator(".sattrack-viewer-zoom").bounding_box())
            assert not boxes_overlap(box, pg.locator(".sattrack-viewer-panel").bounding_box())
            assert not boxes_overlap(box, pg.locator("#app-footer").bounding_box())
            # the details card (peek, then expanded) and the minimised pill sit on top of the bar, not over it
            select_one(pg)
            card = pg.locator("#sattrack-select")
            expect(card).to_be_visible()
            pg.wait_for_timeout(200)
            assert not boxes_overlap(bar.bounding_box(), card.bounding_box())
            card.locator(".sattrack-select-expand").tap()
            pg.wait_for_timeout(300)
            assert not boxes_overlap(bar.bounding_box(), card.bounding_box())
            card.locator(".sattrack-select-minimise").tap()
            pill = pg.locator("#sattrack-select-pill")
            expect(pill).to_be_visible()
            assert not boxes_overlap(bar.bounding_box(), pill.bounding_box())
            pg.evaluate("window.sattrackViewer.clearSelection()")
        # the zoom buttons still work on the smaller canvas
        before = pg.evaluate("window.sattrackViewer.cameraHeight()")
        pg.locator("#sattrack-zoom-in").tap()
        wait_until(pg, f"() => window.sattrackViewer.cameraHeight() < {before} * 0.9")
        # full screen: the bar stays at the bottom of the screen, the canvas above it, the filter drawer above both
        pg.locator("#sattrack-fullscreen").tap()
        pg.locator("#sattrack-filters-drawer").tap()
        expect(pg.locator("#type-filter-checkbox")).to_be_visible()
        pg.wait_for_timeout(500)
        box, drawer = bar.bounding_box(), pg.locator(".st-panel-col").bounding_box()
        assert not boxes_overlap(box, drawer)
        assert canvas_ends_above_the_bar(pg)
        assert box["y"] + box["height"] <= 844 + 1 and no_sideways_scroll(pg)
        assert pg.errors == []
    finally:
        context.close()


def test_on_a_laptop_the_bar_keeps_clear_of_the_panel_the_footer_and_full_screen(page, viewer_url):
    open_viewer(page, viewer_url)
    select_one(page)
    panel, bar = page.locator("#sattrack-select"), page.locator("#sattrack-timebar")
    expect(panel).to_be_visible()
    page.locator("#sattrack-time-play").click()                            # paused: the longest line the bar shows
    page.locator("#sattrack-time-scrub").fill("-700")
    page.wait_for_timeout(300)
    assert bar.bounding_box()["height"] <= 44                              # still one slim line
    assert not boxes_overlap(bar.bounding_box(), panel.bounding_box())
    assert not boxes_overlap(bar.bounding_box(), page.locator(".sattrack-viewer-zoom").bounding_box())
    footer = page.locator("#app-footer").bounding_box()                    # the page's version footer (D-066)
    globe = page.locator("#globe").bounding_box()
    assert footer["y"] >= globe["y"] + globe["height"]
    assert no_sideways_scroll(page)
    page.locator("#sattrack-fullscreen").click()
    page.wait_for_timeout(700)
    box = bar.bounding_box()
    assert box["y"] + box["height"] <= 900 and box["y"] > 800              # at the bottom of the window
    assert canvas_ends_above_the_bar(page)
    # the footer is behind the full window, not over the bar
    assert page.evaluate("""() => { const r = document.querySelector('#sattrack-timebar').getBoundingClientRect();
        const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return !!e.closest('#sattrack-timebar'); }""")
    page.locator("#sattrack-fullscreen").click()
    page.wait_for_timeout(700)
    assert canvas_ends_above_the_bar(page)
    assert page.errors == []


def test_the_bar_has_its_own_strip_and_ends_any_satellite_hover(page, viewer_url):
    """Owner, 29 Nov 2026: hover text for satellites must never get in the way of the time bar or take priority over
    it. The globe's canvas ends above the bar (nothing is drawn or hoverable beneath it), and moving the pointer from a
    satellite onto the bar removes the hover label and the hover orbit."""
    open_viewer(page, viewer_url)
    settled(page)
    boxes = page.evaluate("""() => {
        const r = (s) => document.querySelector(s).getBoundingClientRect();
        return {canvas: r('#globe canvas'), bar: r('.sattrack-timebar')};
    }""")
    assert boxes["canvas"]["bottom"] <= boxes["bar"]["top"] + 1, boxes
    ids = page.evaluate("window.sattrackViewer.shownIds()")
    canvas = page.locator("#globe canvas").first.bounding_box()
    hovered = None
    for satcat_id in ids[:400]:
        pos = page.evaluate(f"window.sattrackViewer.screenOf({satcat_id})")
        if not pos or not (20 < pos["x"] < canvas["width"] - 240 and 20 < pos["y"] < canvas["height"] - 20):
            continue
        page.mouse.move(canvas["x"] + pos["x"], canvas["y"] + pos["y"])
        page.mouse.move(canvas["x"] + pos["x"] + 1, canvas["y"] + pos["y"])
        try:
            page.wait_for_function("() => !!window.sattrackViewer.label", timeout=1500)
        except Exception:
            continue
        hovered = satcat_id
        break
    assert hovered is not None, "no satellite could be hovered"
    label = page.locator(".sattrack-viewer-label")
    expect(label).to_be_visible()
    assert label.bounding_box()["y"] + label.bounding_box()["height"] <= boxes["bar"]["top"] + 1
    bar = page.locator(".sattrack-timebar").bounding_box()
    page.mouse.move(bar["x"] + bar["width"] / 2, bar["y"] + bar["height"] / 2)
    wait_until(page, "() => window.sattrackViewer.label === null && window.sattrackViewer.hoverOrbit === null")
    expect(label).to_be_hidden()
    page.wait_for_timeout(400)   # nothing comes back while the pointer rests on the bar
    assert page.evaluate("window.sattrackViewer.label") is None
    assert page.errors == []


# ---- measurements for the decision record --------------------------------------------------------------------------

@pytest.mark.skipif(not os.environ.get("SATTRACK_MEASURE"), reason="a measurement, not a check: only when SATTRACK_MEASURE is set")
def test_speeds_on_the_full_size_catalogue(page, budget_url):
    measure_speeds(page, budget_url, "software WebGL (as CI)")


@pytest.mark.skipif(not os.environ.get("SATTRACK_GPU"), reason="the laptop's own GPU: only when SATTRACK_GPU is set")
def test_speeds_on_the_full_size_catalogue_with_the_gpu(browser, budget_url):
    """The same measurement drawn by the machine's GPU (ANGLE on D3D11), as the Cesium spike's frame rates were:
    software WebGL draws on the CPU and, drawing every frame at the faster speeds, slows everything else down."""
    b = browser.browser_type.launch(args=["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"])
    try:
        context = b.new_context(viewport={"width": 1366, "height": 900})
        context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
        pg = context.new_page()
        pg.errors = []
        measure_speeds(pg, budget_url, "GPU")
    finally:
        b.close()


def measure_speeds(page, budget_url, drawn_by):
    """What each play speed costs with the full-size catalogue: the default view, then space junk mode. Per speed
    asked for: the speed the keep-up guard plays, the sample spacing, the worker's time per pass, the main thread's
    time per drawn frame (D-027: 5 ms), draws per second, and the share of frames drawn past the newest sample (the
    dots held still until the worker catches up)."""
    open_viewer(page, budget_url)
    rows = []
    for label, shown in (("default view", None), ("space junk mode", 30000)):
        if shown:
            if page.locator("#sattrack-time-now").is_visible():
                page.locator("#sattrack-time-now").click()
            page.get_by_label("Space junk mode").check()
            wait_until(page, f"() => window.sattrackViewer.shownCount > {shown}")
            page.wait_for_timeout(6000)   # the pass time the guard knows is this view's
        for rate in (1, 10, 100, 1000):
            if page.locator("#sattrack-time-now").is_visible():
                page.locator("#sattrack-time-now").click()
            page.locator(f"#sattrack-time-rate-{rate}").click()
            page.wait_for_timeout(4500)   # the controller and the guard settle
            page.evaluate("""() => { const S = window.sattrackViewer;
                for (const k of ['frameMs', 'applyMs', 'workerMs']) S[k].length = 0; S.starvedFrames = 0; S.resyncs = 0; }""")
            page.wait_for_timeout(8000)
            m = page.evaluate("window.sattrackViewer.metrics()")
            st = page.evaluate(STATE)
            starved = m["starvedFrames"] / max(1, m["frames"])
            rows.append(f"| {label} | {rate}× | {st['rate']}× | {m['shown']:,} | {m['step']} s | {m['workerMsPerPass']:.1f} | "
                        f"{m['mainMsPerFrame']:.2f} | {m['frames'] / 8:.1f} | {starved:.0%} | {m['resyncs']} |")
    report(f"\n### Time bar: play speeds on the full-size catalogue, {drawn_by}: "
           f"{page.evaluate('window.sattrackViewer.webgl')}\n\n"
           "| Shown | Asked | Played | Objects | Sample spacing | Worker ms/pass | Main ms/frame | Draws/s | Frames past newest sample | Resyncs in 8 s |\n"
           "|---|---|---|---|---|---|---|---|---|---|\n" + "\n".join(rows))
    assert page.errors == []


@pytest.mark.skipif(not os.environ.get("SATTRACK_SHOT_DIR"), reason="screenshots only when SATTRACK_SHOT_DIR is set")
def test_screenshots(browser, viewer_url):
    out = Path(os.environ["SATTRACK_SHOT_DIR"])
    out.mkdir(parents=True, exist_ok=True)

    def shots(pg, size, tap):
        press = (lambda sel: pg.locator(sel).tap()) if tap else (lambda sel: pg.locator(sel).click())
        open_viewer(pg, viewer_url)
        pg.wait_for_timeout(2500)
        pg.screenshot(path=str(out / f"{size}-live.png"), full_page=True)
        if tap:
            press("#sattrack-time-more")
            pg.wait_for_timeout(600)
            pg.screenshot(path=str(out / f"{size}-controls-open.png"))
        pg.locator("#sattrack-time-scrub").fill("375")
        press("#sattrack-time-rate-100")
        pg.wait_for_timeout(1500)
        pg.screenshot(path=str(out / f"{size}-not-live-100x.png"))
        press("#sattrack-time-play")
        select_one(pg, fly=True, leo=True)
        pg.wait_for_timeout(3500)
        pg.locator("#sattrack-select-orbit").dispatch_event("click")
        pg.wait_for_timeout(1500)
        pg.screenshot(path=str(out / f"{size}-paused-with-selection-and-orbit.png"))
        press("#sattrack-fullscreen")
        pg.wait_for_timeout(1000)
        pg.screenshot(path=str(out / f"{size}-fullscreen.png"))
        pg.locator("#sattrack-timebar").screenshot(path=str(out / f"{size}-bar-only.png"))

    context = browser.new_context(viewport={"width": 1366, "height": 900})
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        shots(context.new_page(), "laptop-1366x900", False)
    finally:
        context.close()
    context, pg = phone(browser)
    try:
        shots(pg, "phone-390x844", True)
    finally:
        context.close()
