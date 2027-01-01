"""E2E: the globe's time bar (roadmap 3.15 and 3.5's time controls; D-065; static/viewer/timebar.js).

- The bar is there by default: LIVE and the UTC time, on the second, in a strip of its own under the globe.
- Every control has an effect (skip a day back and forward, pause, play, the speeds, the tape by drag and by keyboard,
  the clock that opens and folds the tape, back to live, UTC / local), and every control in the bar is listed with
  the test that checks it (no dead controls). D-070: the player row with skips and the tape (owner, 1 Dec 2026).
- Positions: the dots drawn after moving the time match the Python sgp4 library at the time shown (50 m).
- Everything that reads the time keeps up: the orbit line stays on its satellite while time runs fast, the element
  set's age is its age at the time shown, the card's height and speed and the ground track are sgp4's at the time
  shown, share links carry no time, Follow is released above 100x.
- The keep-up guard: a play speed the worker cannot keep up with is lowered to one it can, and says so.
- Layout: the player row is one line on phones at 360-412 px, at normal and 115% text, live and not live; no
  sideways scroll; the bar keeps clear of the details card, the zoom buttons, the status box, the page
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
from test_viewer import check_security, open_viewer, python_positions, report, sample_records, settle, wait_until
from test_journeys import open_pane
from alone import until

CLOCK = re.compile(r"^LIVE · \d{1,2} [A-Z][a-z]{2} \d{4} \d\d:\d\d:\d\d UTC$")
STATE = "window.sattrackViewer.timeState()"



def tabs_top(pg):
    """Where the phone's five tabs begin (D-121): the screen's bottom edge for the tracker's sheets."""
    return pg.evaluate("document.querySelector('.st-topbar .st-nav').getBoundingClientRect().top")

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
    status = page.locator(".sattrack-viewer-status").text_content()   # hidden unless it has a warning (D-079)
    assert "UTC" not in status and re.fullmatch(r"[\d,]+ objects shown", status), status
    # floating along the bottom of the globe, centred, at most 620 px wide, clear of the credits (look refresh, D-090);
    # the canvas runs under it to the bottom edge and the bar takes the pointer
    b, g = bar.bounding_box(), page.locator("#globe").bounding_box()
    assert abs((b["x"] + b["width"] / 2) - (g["x"] + g["width"] / 2)) <= 1 and b["width"] <= 620.5
    assert 0 < (g["y"] + g["height"]) - (b["y"] + b["height"]) <= 24
    assert bar_floats_over_the_canvas(page)
    assert b["height"] <= 44                                         # one slim line on a laptop
    # the drawing buffer follows the smaller canvas (no stretched globe)
    ratio = page.evaluate("""() => { const c = document.querySelector('#globe canvas');
        return [c.width / c.clientWidth, c.height / c.clientHeight]; }""")
    assert abs(ratio[0] - ratio[1]) < 0.02, ratio
    check_security(page)
    assert page.errors == []


def chip_open(page, tap=False):
    """Open the time chip (tracker pick B, D-121): closed it shows pause, LIVE and the time; tapping the time opens the
    tape with a day back and forward, the date and the speed."""
    if not page.evaluate("document.getElementById('sattrack-timebar').classList.contains('is-expanded')"):
        clock = page.locator("#sattrack-time-clock")
        clock.tap() if tap else clock.click()
    expect(page.locator("#sattrack-time-back")).to_be_visible()


def open_row(page, row):
    """Open a row of the bar if it is folded: "speed" (the fast-forward button) or "tape" (the clock)."""
    folded = row == "speed" and not page.evaluate(
        "document.getElementById('sattrack-timebar').classList.contains('is-expanded')")
    if folded:
        chip_open(page)   # the time opens the chip with its tape; the tape is folded again below, so only the speeds show
    btn = page.locator("#sattrack-time-speed" if row == "speed" else "#sattrack-time-clock")
    if btn.get_attribute("aria-expanded") != "true":
        btn.click()
    expect(btn).to_have_attribute("aria-expanded", "true")
    if folded:
        page.locator("#sattrack-time-clock").click()
        expect(page.locator("#sattrack-time-clock")).to_have_attribute("aria-expanded", "false")


def rate(page, r):
    open_row(page, "speed")
    page.locator(f"#sattrack-time-rate-{r}").click()


def seen_rate(page, least, most, first_ms):
    """How fast the clock runs, against the page's own. It moves once a frame, so over a short stretch one late frame on
    a busy machine reads as a slow clock (7.99 against 8, 1 Jan 2027). A reading outside the limits is taken again over a
    longer stretch from the same start, where a late frame fades and a wrong speed doesn't."""
    sample = f"[{STATE}.ms, performance.now()]"
    a = page.evaluate(sample)
    page.wait_for_timeout(first_ms)
    seen = []

    def met():
        b = page.evaluate(sample)
        seen.append((b[0] - a[0]) / (b[1] - a[1]))
        return least <= seen[-1] <= most
    until(page, met)
    return seen[-1]


def test_pause_play_speeds_and_back_to_live(page, viewer_url):
    open_viewer(page, viewer_url)
    bar = page.locator("#sattrack-timebar")
    play, now = page.locator("#sattrack-time-play"), page.locator("#sattrack-time-now")
    speed = page.locator("#sattrack-time-speed")
    expect(page.locator("#sattrack-timebar-speeds")).to_be_hidden()          # folded until asked
    expect(speed).to_contain_text("1×")
    open_row(page, "speed")
    expect(page.locator("#sattrack-time-rate-1")).to_have_attribute("aria-pressed", "true")
    play.click()                                     # pause
    expect(play).to_have_attribute("aria-label", "Play")
    expect(bar).to_have_attribute("data-state", "paused")
    expect(bar.locator(".sattrack-timebar-state")).to_have_text("PAUSED")
    t0 = page.evaluate(STATE)["ms"]
    page.wait_for_timeout(1500)
    st = page.evaluate(STATE)
    assert st["ms"] == t0 and st["playing"] is False and st["live"] is False
    expect(bar.locator(".sattrack-timebar-offset")).to_contain_text("behind now · estimated")
    expect(bar.locator("[role=status]")).to_contain_text("Paused")
    play.click()                                     # play again: behind now, so not live
    expect(play).to_have_attribute("aria-label", "Pause")
    expect(bar.locator(".sattrack-timebar-state")).to_have_text("NOT LIVE")
    expect(now).to_be_visible()
    page.locator("#sattrack-time-rate-100").click()
    expect(page.locator("#sattrack-time-rate-100")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#sattrack-time-rate-1")).to_have_attribute("aria-pressed", "false")
    expect(speed).to_contain_text("100×")                                     # the button shows the speed
    rate_seen = seen_rate(page, 80, 120, 2000)
    assert 80 <= rate_seen <= 120, rate_seen
    expect(bar.locator(".sattrack-timebar-offset")).to_have_text(re.compile(r"ahead of now · estimated$"))   # the speed: on its button only
    assert "replay" not in bar.inner_text().lower()
    speed.click()                                    # the speeds fold away again
    expect(speed).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#sattrack-timebar-speeds")).to_be_hidden()
    now.click()
    expect(bar).to_have_attribute("data-state", "live")
    expect(now).to_be_hidden()
    st = settled(page)
    assert st["live"] and st["rate"] == 1 and st["playing"] and abs(st["offsetMs"]) < 2000
    expect(speed).to_contain_text("1×")
    assert page.evaluate("document.activeElement.id") == "sattrack-time-play"   # focus isn't lost with the hidden button
    check_security(page)
    assert page.errors == []


def test_the_skip_buttons_move_a_day_open_the_tape_and_stop_at_the_ends(page, viewer_url):
    """Owner, 30 Nov-1 Dec 2026: skip buttons either side of play move a day from the time shown ("same time
    tomorrow"), stop at a day either side of now, with the tape open, so you see where you landed. Back within ten
    minutes of now is live again. Tracker pick B (D-121): the chip starts closed (pause, LIVE, the time); tapping the
    time opens the tape and the skip buttons, folding it closes the chip again."""
    open_viewer(page, viewer_url)
    back, fwd = page.locator("#sattrack-time-back"), page.locator("#sattrack-time-forward")
    clock, tape_row = page.locator("#sattrack-time-clock"), page.locator("#sattrack-timebar-tape-row")
    expect(tape_row).to_be_hidden()
    expect(clock).to_have_attribute("aria-expanded", "false")
    for gone in ("#sattrack-time-back", "#sattrack-time-forward", "#sattrack-time-speed"):
        expect(page.locator(gone)).to_be_hidden()                               # the closed chip
    clock.click()
    expect(tape_row).to_be_visible()
    back.click()
    expect(tape_row).to_be_visible()
    expect(clock).to_have_attribute("aria-expanded", "true")
    st = settled(page)
    assert abs(st["offsetMs"] + 86400e3) < 5000 and not st["live"] and st["playing"]
    expect(page.locator(".sattrack-timebar-offset")).to_contain_text("1 day behind now · estimated")
    expect(page.locator("#sattrack-timebar [role=status]")).to_contain_text("Back one day")
    expect(back).to_be_disabled()                                               # a day back is the end of the range
    expect(fwd).to_be_enabled()
    back.click(force=True)                                                      # a disabled button does nothing
    page.wait_for_timeout(300)
    assert abs(page.evaluate(STATE)["offsetMs"] + 86400e3) < 5000
    fwd.click()                                                                 # a day forward from a day back: now
    wait_until(page, f"() => {STATE}.live")
    expect(page.locator("#sattrack-timebar")).to_have_attribute("data-state", "live")
    expect(tape_row).to_be_visible()                                            # only the clock folds the tape
    page.locator("#sattrack-time-play").click()                                 # paused 30 min ahead (by keys), then forward
    page.locator("#sattrack-time-tape").focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    fwd.click()                                                                 # 1 day 30 min would pass the end: kept at a day
    st = settled(page)
    assert abs(st["offsetMs"] - 86400e3) < 5000, st
    expect(fwd).to_be_disabled()
    back.click()                                                                # same time yesterday from there: now, live
    wait_until(page, f"() => {STATE}.live")
    clock.click()                                                               # the clock folds the tape
    expect(tape_row).to_be_hidden()
    expect(clock).to_have_attribute("aria-expanded", "false")
    expect(back).to_be_hidden()                                                 # and closes the chip
    assert page.errors == []


def test_the_tape_moves_the_time_by_drag_and_by_keyboard_and_the_dots_match_python_sgp4(page, viewer_url):
    """Parity for a moved clock: paused six hours ahead (set by keys on the tape) and a day behind (the skip), the
    dots are drawn at the Python sgp4 library's positions for the time the bar shows. Dragging the tape 240 px to the
    right shows two hours earlier (1 hour = 120 px), snapped to 5 minutes."""
    open_viewer(page, viewer_url)
    open_row(page, "tape")
    tape = page.locator("#sattrack-time-tape")
    page.locator("#sattrack-time-play").click()      # pause, so the time shown stands still
    wait_until(page, f"() => !{STATE}.playing")
    paused = settled(page)
    tape.focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    st = settled(page)
    # 30 minutes ahead of the paused time, to a few milliseconds (each Date <-> Cesium JulianDate conversion can round
    # by a millisecond; seen: 2 ms). Measured from the paused time itself, not from the wall clock: the live time shown
    # stands a little off the wall clock, by how the main thread's pauses fall against Cesium's clock ticks (-0.25 to
    # -0.45 s on a laptop; at least +1.3 s on a slow CI runner, PR #164, 14 Dec 2026), so a fixed allowance either way
    # fails on some machine.
    assert abs(st["ms"] - paused["ms"] - 1_800_000) <= 5 and not st["live"]
    # and it stood still meanwhile: the offset from now has only shrunk, by the wall time these steps took (< 20 s)
    assert paused["offsetMs"] + 1_780_000 <= st["offsetMs"] <= paused["offsetMs"] + 1_800_005
    assert tape.get_attribute("aria-valuetext").startswith("30 min ahead of now, ")
    assert tape.get_attribute("aria-valuenow") == "30"
    for _ in range(5):
        page.keyboard.press("PageUp")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    st = settled(page)
    assert abs(st["offsetMs"] - 6 * 3600e3) < 20_000
    expect(page.locator(".sattrack-timebar-offset")).to_contain_text("ahead of now")
    for hours in (6, -24):
        if hours < 0:
            page.locator("#sattrack-time-back").click()                         # +6 h -> -18 h
            page.locator("#sattrack-time-back").click()                         # -> kept at -24 h
            st = settled(page)
            assert abs(st["offsetMs"] - hours * 3600e3) < 20_000
        when = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(st["ms"] / 1000)) + f".{int(st['ms'] % 1000):03d}Z"
        drawn = {r[0]: r[1:] for r in page.evaluate("window.sattrackViewer.drawnPositions()")}
        py, _ = python_positions(sample_records()["records"], when)
        assert len(drawn) > 50
        diffs = sorted((math.dist(drawn[sid], py[sid]), sid) for sid in drawn)
        report(f"\ntime bar parity, drawn dots at {when} ({hours:+d} h): {len(diffs)} objects, max {diffs[-1][0] * 1000:.2f} m")
        assert diffs[-1][0] <= 0.050
    page.locator("#sattrack-time-now").click()
    wait_until(page, f"() => {STATE}.live")
    page.locator("#sattrack-time-play").click()      # paused at now, then drag the tape 240 px to the right
    box = tape.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    start = page.evaluate(STATE)["ms"]
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 120, y, steps=4)
    page.mouse.move(x + 240, y, steps=4)
    page.mouse.up()
    st = settled(page)
    assert abs(st["ms"] - (start - 2 * 3600e3)) < 5 * 60e3, (st["ms"] - start) / 60e3   # two hours earlier
    assert abs(st["offsetMs"] / 60e3 - round(st["offsetMs"] / 300e3) * 5) < 1          # snapped to 5 minutes
    expect(page.locator(".sattrack-timebar-offset")).to_contain_text("behind now")
    # a short drag back to within ten minutes of now is live again
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x - 120, y, steps=4)
    page.mouse.move(x - 236, y, steps=4)
    page.mouse.up()
    wait_until(page, f"() => {STATE}.live")
    assert page.errors == []


def test_the_tapes_marks_are_clock_times_in_the_zone_shown(browser, viewer_url):
    """Owner, 1 Dec 2026: the tape is marked in clock times ("22:00", the date at midnight), in UTC or local time. In
    India (UTC+5:30) the local whole hours sit half an hour off the UTC ones. Each label sits at its time's distance
    from the pointer (2 px a minute); expected times are worked out here with Python's own clock."""
    context = browser.new_context(viewport={"width": 1366, "height": 900}, timezone_id="Asia/Kolkata")
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    page = context.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    try:
        open_viewer(page, viewer_url)
        page.locator("#sattrack-time-play").click()
        open_row(page, "tape")
        page.wait_for_timeout(300)
        labels = """() => { const n = document.querySelector('.sattrack-timebar-needle').getBoundingClientRect();
            const x = n.left + n.width / 2;
            return [...document.querySelectorAll('.sattrack-timebar-strip b')].map(b => {
                const r = b.getBoundingClientRect(); return [b.textContent, r.left + r.width / 2 - x]; }); }"""
        for zone_shift_h, btn in ((0.0, None), (5.5, "#sattrack-time-zone-local")):
            if btn:
                page.locator(btn).click()
                expect(page.locator(btn)).to_have_attribute("aria-pressed", "true")
                page.wait_for_timeout(200)
            ms = page.evaluate(STATE)["ms"]
            shown = (ms / 1000) + zone_shift_h * 3600                           # seconds, in the zone shown
            got = {}
            for text, px in page.evaluate(labels):          # each hour appears once a day: keep every place
                got.setdefault(text, []).append(px)
            for k in (1, 2, -1):                                                # the whole hours around the time shown
                hour_s = (shown // 3600 + (k if k > 0 else k + 1)) * 3600
                when = time.gmtime(hour_s)
                text = f"{when.tm_mday} {time.strftime('%b', when)}" if when.tm_hour == 0 else f"{when.tm_hour:02d}:00"
                assert text in got, (text, sorted(got)[:5])
                want_px = (hour_s - shown) / 60 * 2
                assert min(abs(px - want_px) for px in got[text]) <= 3, (text, got[text], want_px)
        expect(page.locator("#sattrack-time-clock")).to_contain_text("UTC+5:30")
        assert page.errors == []
    finally:
        context.close()


def test_playing_stops_at_the_end_of_the_range(page, viewer_url):
    open_viewer(page, viewer_url)
    page.locator("#sattrack-time-play").click()
    chip_open(page)
    page.locator("#sattrack-time-forward").click()   # a day ahead: the end of the range
    page.locator("#sattrack-time-tape").focus()
    page.keyboard.press("PageDown")                  # an hour before the end
    settled(page)
    rate(page, 1000)
    page.locator("#sattrack-time-play").click()        # play the last hour at 1000x: ~4 s
    wait_until(page, f"() => {STATE}.playing")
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
        zone = page.locator("#sattrack-timebar .sattrack-timebar-zone")
        expect(zone).to_have_text("UTC")              # UTC unless the visitor asks for local time
        open_row(page, "tape")
        expect(page.locator("#sattrack-time-zone-utc")).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#sattrack-time-zone-local")).to_contain_text("Local UTC+5:30")
        utc = page.evaluate("Date.parse(document.querySelector('.sattrack-timebar-clock').dateTime)")
        page.locator("#sattrack-time-zone-local").click()
        expect(zone).to_have_text("UTC+5:30")
        expect(page.locator("#sattrack-time-zone-local")).to_have_attribute("aria-pressed", "true")
        text = page.locator(".sattrack-timebar-clock").inner_text()
        assert text[:5] in {time.strftime("%H:%M", time.gmtime(utc / 1000 + 5.5 * 3600 + extra)) for extra in (0, 60)}
        page.reload(wait_until="domcontentloaded")    # the browser remembers the choice
        wait_until(page, "() => !!(window.sattrackViewer && window.sattrackViewer.ready)")
        expect(page.locator("#sattrack-timebar .sattrack-timebar-zone")).to_have_text("UTC+5:30")
        open_row(page, "tape")
        page.locator("#sattrack-time-zone-utc").click()
        expect(page.locator("#sattrack-timebar .sattrack-timebar-zone")).to_have_text("UTC")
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
        rate(page, 10)
        wait_until(page, f"() => {STATE}.rate === 10")
    finally:
        context.close()


# Every control in the bar and the test that checks it does something (no dead controls in production)
BAR_CONTROLS = {
    "sattrack-time-back": "test_the_skip_buttons_move_a_day_open_the_tape_and_stop_at_the_ends",
    "sattrack-time-play": "test_pause_play_speeds_and_back_to_live",
    "sattrack-time-forward": "test_the_skip_buttons_move_a_day_open_the_tape_and_stop_at_the_ends",
    "sattrack-time-clock": "test_the_skip_buttons_move_a_day_open_the_tape_and_stop_at_the_ends",
    "sattrack-time-now": "test_pause_play_speeds_and_back_to_live",
    "sattrack-time-speed": "test_pause_play_speeds_and_back_to_live",
    "sattrack-time-rate-1": "test_pause_play_speeds_and_back_to_live",
    "sattrack-time-rate-10": "test_every_bar_control_has_an_effect_check",
    "sattrack-time-rate-100": "test_pause_play_speeds_and_back_to_live",
    "sattrack-time-rate-1000": "test_playing_stops_at_the_end_of_the_range",
    "sattrack-time-tape": "test_the_tape_moves_the_time_by_drag_and_by_keyboard_and_the_dots_match_python_sgp4",
    "sattrack-time-zone-utc": "test_utc_and_local_time",
    "sattrack-time-zone-local": "test_utc_and_local_time",
}


def test_every_bar_control_has_an_effect_check(page, base_url):
    """Run as production does (base_url): every button, input and slider in the time bar, shown or folded, is listed
    above with the test that checks it, so a new control can't ship unchecked."""
    open_viewer(page, base_url)
    rate(page, 10)
    wait_until(page, f"() => {STATE}.rate === 10")
    rate_seen = seen_rate(page, 8, 12, 1500)
    assert 8 <= rate_seen <= 12, rate_seen
    ids = set(page.evaluate("[...document.querySelectorAll('#sattrack-timebar button, #sattrack-timebar input, "
                            "#sattrack-timebar [role=slider]')].map(e => e.id)"))
    assert ids == set(BAR_CONTROLS)
    assert all(name in globals() for name in BAR_CONTROLS.values())
    # reachable in order by keyboard: Tab from the first control walks the visible ones (both rows open)
    page.locator("#sattrack-time-now").click()
    wait_until(page, f"() => {STATE}.live")
    open_row(page, "speed")
    open_row(page, "tape")
    page.locator("#sattrack-time-back").focus()
    order = []
    for _ in range(11):
        page.keyboard.press("Tab")
        order.append(page.evaluate("document.activeElement.id"))
    assert order == ["sattrack-time-play", "sattrack-time-forward", "sattrack-time-clock", "sattrack-time-speed",
                     "sattrack-time-rate-1", "sattrack-time-rate-10", "sattrack-time-rate-100", "sattrack-time-rate-1000",
                     "sattrack-time-tape", "sattrack-time-zone-utc", "sattrack-time-zone-local"]
    # a visible focus ring on each
    outline = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
    assert outline != "none"
    # every control has a name a screen reader can say
    names = page.evaluate("""[...document.querySelectorAll('#sattrack-timebar button, #sattrack-timebar [role=slider]')]
        .map(e => [e.id, (e.getAttribute('aria-label') || e.textContent).trim()])""")
    assert all(name for _, name in names), names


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
    rate(page, 1000)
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
    chip_open(page)
    page.locator("#sattrack-time-forward").click()   # a day ahead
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
    open_row(page, "tape")
    page.locator("#sattrack-time-tape").focus()
    for _ in range(6):                                # six hours ahead, an hour a key
        page.keyboard.press("PageUp")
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
    if page.locator("#sattrack-select-later").is_hidden():
        page.locator("#sattrack-select-more").click()   # card A: Link is in the card's More list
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
    rate(page, 100)                                                   # up to 100x Follow stays on
    wait_until(page, f"() => {STATE}.rate === 100")
    assert page.evaluate("window.sattrackViewer.selection.toggles.follow") is True
    expect(follow).to_be_enabled()
    rate(page, 1000)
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
    rate(page, 1000)
    wait_until(page, "() => !!window.sattrackViewer.speedLimited")
    st = page.evaluate(STATE)
    assert st["wanted"] == 1000 and st["rate"] in (200, 500), st
    expect(page.locator("#sattrack-time-rate-1000")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".sattrack-viewer-hint")).to_contain_text(f"Playing at {st['rate']}×, not 1000×")
    speed = page.locator("#sattrack-time-speed")                    # the button shows the speed playing, marked as lowered
    expect(speed.locator(".sattrack-timebar-val")).to_have_text(f"{st['rate']}×")
    expect(speed).to_have_class(re.compile(r"\bis-slowed\b"))
    expect(speed).to_have_attribute("title", re.compile(r"Slowed from 1,000×"))
    expect(page.locator(".sattrack-timebar-offset")).not_to_contain_text("×")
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
    expect(page.locator("#sattrack-time-speed")).not_to_have_class(re.compile(r"\bis-slowed\b"))
    expect(page.locator(".sattrack-viewer-hint")).not_to_contain_text("not 1000×")
    assert page.evaluate("window.sattrackViewer.speedLimited") is None
    assert page.errors == []


# ---- layout ---------------------------------------------------------------------------------------------------------

def boxes_overlap(a, b):
    return not (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
                or a["y"] + a["height"] <= b["y"] + 0.5 or b["y"] + b["height"] <= a["y"] + 0.5)


def no_sideways_scroll(pg):
    return pg.evaluate("document.scrollingElement.scrollWidth <= window.innerWidth")


def bar_floats_over_the_canvas(pg):
    """The look refresh's bar (D-090): it floats on the globe, the canvas running under it to the globe's bottom edge;
    it lies wholly on the canvas, and pointing at it points at the bar, never at the globe beneath."""
    return pg.evaluate("""() => { const r = (s) => document.querySelector(s).getBoundingClientRect();
        const c = r('#globe canvas'), g = r('#globe'), b = r('.sattrack-timebar');
        const top = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
        return Math.abs(c.bottom - g.bottom) <= 1.5 && b.left >= c.left - 0.5 && b.right <= c.right + 0.5
            && b.top >= c.top && b.bottom <= c.bottom - 2 && !!(top && top.closest('.sattrack-timebar')); }""")


PLAYER_ROW = """() => {
    const main = document.querySelector('.sattrack-timebar-main');
    const shown = [...main.children].filter(e => e.getClientRects().length && !e.classList.contains('sattrack-timebar-away')
);
    const rows = shown.map(e => e.getBoundingClientRect());
    const tallest = Math.max(...rows.map(r => r.height));
    const bar = document.querySelector('.sattrack-timebar').getBoundingClientRect();
    return {names: shown.map(e => e.id || e.className), tallest,
            top: Math.min(...rows.map(r => r.top)), bottom: Math.max(...rows.map(r => r.bottom)),
            right: Math.max(...rows.map(r => r.right)), barRight: bar.right};
}"""


def phone_row_page(browser, viewer_url, width):
    context = browser.new_context(viewport={"width": width, "height": 800}, has_touch=True, is_mobile=True)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    pg = context.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    open_viewer(pg, viewer_url)
    return context, pg


def set_text_scale(pg, text_scale, style=None):
    """115% text on the bar (CSS zoom stands in for Android's font-size setting), or back to normal; returns the style."""
    if style is not None:
        style.evaluate("(e) => e.remove()")
        style = None
    if text_scale != 1.0:
        style = pg.add_style_tag(content=f".sattrack-timebar {{ zoom: {text_scale}; }}")
    return style


def go_not_live(pg):
    chip_open(pg, tap=True)
    pg.locator("#sattrack-time-back").tap()
    expect(pg.locator(".sattrack-timebar-state")).to_have_text("NOT LIVE")


def check_player_row(pg, text_scale):
    row = settle(pg, PLAYER_ROW, timeout_ms=2000)   # the row has stopped moving (was a fixed 200 ms)
    if "sattrack-time-back" not in row["names"]:     # the closed chip (pick B, D-121): pause, LIVE and the time
        assert row["names"][0] == "sattrack-time-play" and "sattrack-time-speed" not in row["names"], row["names"]
        assert row["bottom"] - row["top"] <= row["tallest"] + 1 and row["right"] <= row["barRight"] + 0.5, row
        assert pg.locator("#sattrack-time-play").bounding_box()["height"] >= 32 * text_scale
        assert no_sideways_scroll(pg)
        return
    assert row["names"][:3] == ["sattrack-time-back", "sattrack-time-play", "sattrack-time-forward"], row["names"]
    assert row["names"][-1] == "sattrack-time-speed" and len(row["names"]) == 6, row["names"]
    assert row["bottom"] - row["top"] <= row["tallest"] + 1, row          # one line, not two
    assert row["right"] <= row["barRight"] + 0.5, row                     # nothing cut off at the edge
    for sel in ("#sattrack-time-back", "#sattrack-time-play", "#sattrack-time-forward", "#sattrack-time-speed"):
        assert pg.locator(sel).bounding_box()["height"] >= 32 * text_scale, sel   # still a finger target
    assert no_sideways_scroll(pg)


PHONE_ROW_KNOWN_LIMIT = (360, 1.15, "not live")


@pytest.mark.parametrize("width", [360, 390, 412])
def test_on_a_phone_the_player_row_is_one_line(browser, viewer_url, width, subtests):
    """The player row (skip back, play, skip forward, the badge, the clock, Speed) sits on one line at the touch size,
    live and not live (NOT LIVE is the widest badge): 360, 390 and 412 px at normal text and with text at 115% (the
    owner's phone is 412 px at ~115%; CSS zoom stands in for Android's font-size setting).

    One load per width (14 Dec 2026; was one per width, text size and state): the text size is a style added after
    load, so live at 100% and 115%, then back to 100%, NOT LIVE, then 115% again; each reported on its own. The known
    D-070 limit (360 px, 115%, not live) stays its own strict xfail below."""
    context, pg = phone_row_page(browser, viewer_url, width)
    try:
        style = None
        for state in ("live", "not live"):
            for text_scale in (1.0, 1.15):
                if (width, text_scale, state) == PHONE_ROW_KNOWN_LIMIT:
                    continue
                with subtests.test(text_scale=text_scale, state=state):
                    if state == "not live" and text_scale == 1.0:
                        style = set_text_scale(pg, 1.0, style)
                        go_not_live(pg)
                    style = set_text_scale(pg, text_scale, style)
                    check_player_row(pg, text_scale)
        assert pg.errors == []
    finally:
        context.close()


@pytest.mark.xfail(strict=True, reason="known limit (D-070): NOT LIVE at 360 px with 115% text needs ~300 px of the ~275 px "
                                       "there is; Speed wraps to a second line. Fix: a shorter badge or a smaller clock on "
                                       "the narrowest phones")
def test_on_a_phone_the_player_row_is_one_line_not_live_at_360_with_115_text(browser, viewer_url):
    """The D-070 case of the test above, on its own load as before (it was its 360-1.15-not live parameter)."""
    width, text_scale, _ = PHONE_ROW_KNOWN_LIMIT
    context, pg = phone_row_page(browser, viewer_url, width)
    try:
        set_text_scale(pg, text_scale)
        go_not_live(pg)
        check_player_row(pg, text_scale)
        assert pg.errors == []
    finally:
        context.close()



@pytest.mark.parametrize("width", [1440, 1366, 1280, 1024, 768])
def test_playing_fast_away_from_live_keeps_speed_in_the_bar_row(browser, viewer_url, width):
    """Owner, 25 Dec 2026: playing at 100× ahead of now, the Speed button had dropped to a line of its own under the
    player row ("12 min ahead of now · estimated · 100×" and Back to live took its room). The speed is now on its button
    only, the row never wraps on bars wider than 720 px (the "x ahead" text takes a second line inside its own space
    when room is short, never cut), and Speed stays on the player row at every laptop and tablet width, the speeds row
    open or folded; checked with a long offset too (23 h ahead)."""
    context = browser.new_context(viewport={"width": width, "height": 900})
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    pg = context.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    try:
        open_viewer(pg, viewer_url)
        chip_open(pg)
        rate(pg, 100)
        wait_until(pg, f"() => {STATE}.offsetMs > 60000", timeout_s=20)   # a minute and more ahead of now, playing
        expect(pg.locator(".sattrack-timebar-state")).to_have_text("NOT LIVE")
        expect(pg.locator("#sattrack-time-now")).to_be_visible()
        expect(pg.locator(".sattrack-timebar-offset")).to_contain_text("ahead of now")
        for speeds_open in (True, False):
            if not speeds_open:
                pg.locator("#sattrack-time-speed").click()
                expect(pg.locator("#sattrack-timebar-speeds")).to_be_hidden()
            pg.wait_for_timeout(300)
            box = pg.evaluate("""() => {
                const main = document.querySelector('.sattrack-timebar-main');
                const shown = [...main.children].filter(e => e.getClientRects().length && !e.classList.contains('sattrack-timebar-away'));
                const off = document.querySelector('.sattrack-timebar-offset');
                const r = shown.map(e => e.getBoundingClientRect());
                const sp = document.getElementById('sattrack-time-speed').getBoundingClientRect();
                const play = document.getElementById('sattrack-time-play').getBoundingClientRect();
                const bar = document.querySelector('.sattrack-timebar').getBoundingClientRect();
                return {tallest: Math.max(...r.map(b => b.height)), top: Math.min(...r.map(b => b.top)),
                        bottom: Math.max(...r.map(b => b.bottom)), right: Math.max(...r.map(b => b.right)),
                        barRight: bar.right, speedMid: (sp.top + sp.bottom) / 2, playTop: play.top, playBottom: play.bottom,
                        offsetCut: off.scrollWidth > off.clientWidth + 1};
            }""")
            assert box["playTop"] <= box["speedMid"] <= box["playBottom"], (width, speeds_open, box)   # Speed on the player row
            assert box["bottom"] - box["top"] <= box["tallest"] + 1, (width, speeds_open, box)   # the player row: one line
            assert not box["offsetCut"], (width, speeds_open, box)                                # "x ahead" never cut
            assert box["right"] <= box["barRight"] + 0.5, (width, speeds_open, box)
        pg.evaluate("window.sattrackViewer.seek(Date.now() + 23 * 3600000 + 59 * 60000)")   # the longest offset words
        expect(pg.locator(".sattrack-timebar-offset")).to_contain_text(" h ")
        pg.wait_for_timeout(300)
        long = pg.evaluate("""() => { const sp = document.getElementById('sattrack-time-speed').getBoundingClientRect();
            const play = document.getElementById('sattrack-time-play').getBoundingClientRect();
            const off = document.querySelector('.sattrack-timebar-offset');
            return {speedMid: (sp.top + sp.bottom) / 2, playTop: play.top, playBottom: play.bottom,
                    cut: off.scrollWidth > off.clientWidth + 1}; }""")
        assert long["playTop"] <= long["speedMid"] <= long["playBottom"] and not long["cut"], (width, long)
        assert no_sideways_scroll(pg)
        assert pg.errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width", [1366, 1280, 1024, 768])
def test_on_a_laptop_the_player_row_is_one_line_live_and_not(browser, viewer_url, width):
    """Owner, 13 Dec 2026: keep the bar as it is, one line, at most 620 px wide while live and widening to at most
    800 px away from live; checked at every laptop and tablet width (phones: the test above)."""
    context = browser.new_context(viewport={"width": width, "height": 900})
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    pg = context.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    try:
        open_viewer(pg, viewer_url)
        for state, widest in (("live", 620.5), ("not live", 800.5)):
            if state == "not live":
                chip_open(pg)
                pg.locator("#sattrack-time-back").click()
                expect(pg.locator(".sattrack-timebar-state")).to_have_text("NOT LIVE")
            row = settle(pg, PLAYER_ROW, timeout_ms=2000)   # the row has stopped moving (was a fixed 300 ms after the tap)
            assert row["bottom"] - row["top"] <= row["tallest"] + 1, (state, row)   # one line, not two
            assert row["right"] <= row["barRight"] + 0.5, (state, row)              # nothing cut off at the edge
            assert pg.locator("#sattrack-timebar").bounding_box()["width"] <= widest, state
        assert no_sideways_scroll(pg)
        assert pg.errors == []
    finally:
        context.close()

def test_on_a_phone_the_bar_keeps_clear_of_everything_else(browser, viewer_url):
    context, pg = phone(browser)
    try:
        open_viewer(pg, viewer_url)
        bar, clock = pg.locator("#sattrack-timebar"), pg.locator("#sattrack-time-clock")
        expect(pg.locator("#sattrack-time-play")).to_be_visible()          # the player row is always there
        expect(pg.locator("#sattrack-time-tape")).to_be_hidden()           # the rows under it start folded
        expect(pg.locator("#sattrack-time-rate-1000")).to_be_hidden()
        assert no_sideways_scroll(pg)
        folded = bar.bounding_box()
        assert folded["height"] <= 50 and folded["x"] >= 0 and folded["x"] + folded["width"] <= 390
        assert bar_floats_over_the_canvas(pg)
        height = pg.evaluate("window.sattrackViewer.cameraHeight()")
        clock.tap()
        expect(clock).to_have_attribute("aria-expanded", "true")
        pg.locator("#sattrack-time-speed").tap()
        expect(pg.locator("#sattrack-time-tape")).to_be_visible()
        expect(pg.locator("#sattrack-time-rate-1000")).to_be_visible()
        assert no_sideways_scroll(pg)
        pg.wait_for_timeout(400)
        assert bar_floats_over_the_canvas(pg)                               # the open rows float on the canvas too
        assert abs(pg.evaluate("window.sattrackViewer.cameraHeight()") - height) < 1   # and the camera stayed put
        for sel in ("#sattrack-time-back", "#sattrack-time-play", "#sattrack-time-forward", "#sattrack-time-speed",
                    "#sattrack-time-rate-1000", "#sattrack-time-tape", "#sattrack-time-zone-utc", "#sattrack-time-zone-local"):
            b = pg.locator(sel).bounding_box()
            assert b["x"] >= 0 and b["x"] + b["width"] <= 390, sel
            assert b["height"] >= 32, sel                                  # a finger-sized target
        # on a phone UTC / Local has its own line under the tape
        assert pg.locator("#sattrack-time-zone-utc").bounding_box()["y"] >= pg.locator("#sattrack-time-tape").bounding_box()["y"] + 30
        pg.locator("#sattrack-time-play").tap()                           # a tap pauses; then the offset line shows
        wait_until(pg, f"() => !{STATE}.playing")
        expect(pg.locator("#sattrack-time-now")).to_be_visible()
        assert no_sideways_scroll(pg)
        for open_ in (True, False):
            if not open_:
                pg.locator("#sattrack-time-speed").tap()   # fold the speeds first: the speed button goes with the tape
                clock.tap()
                expect(pg.locator("#sattrack-time-tape")).to_be_hidden()
            pg.wait_for_timeout(300)
            box = bar.bounding_box()
            assert bar_floats_over_the_canvas(pg)
            assert not boxes_overlap(box, pg.locator("#app-footer").bounding_box())
            # Look refresh: on a phone the details card (peek, then expanded) is a sheet at the very bottom that lies over
            # the bar, whole and on top (so a tap on the card never reaches the bar); minimised to its pill, the bar is
            # back and the pill keeps clear of it
            select_one(pg)
            card = pg.locator("#sattrack-select")
            expect(card).to_be_visible()
            for expand in (False, True):
                if expand:
                    card.locator(".sattrack-select-expand").tap()
                pg.wait_for_timeout(300)
                c = card.bounding_box()
                assert abs(c["y"] + c["height"] - tabs_top(pg)) <= 1 and c["x"] <= 0.5 and c["width"] >= 389, c
                b = bar.bounding_box()
                if boxes_overlap(b, c):
                    assert pg.evaluate(f"!!document.elementFromPoint({b['x'] + b['width'] / 2}, {max(b['y'], c['y']) + 4}).closest('#sattrack-select')")
            card.locator(".sattrack-select-minimise").tap()
            pill = pg.locator("#sattrack-select-pill")
            expect(pill).to_be_visible()
            assert not boxes_overlap(bar.bounding_box(), pill.bounding_box())
            pg.evaluate("window.sattrackViewer.clearSelection()")
        # full screen (which covers the phone tabs): the bar stays at the bottom of the screen, the canvas above it. Since the look refresh the rail
        # opens the filters as a bottom sheet that lies over the bar while it is open (whole, on top, so a tap meant
        # for the sheet never reaches the bar) and closing it gives the bar back where it was
        pg.locator("#sattrack-fullscreen").tap()
        wait_until(pg, "() => window.sattrackViewer.fullWindow === true")
        pg.wait_for_timeout(500)
        box = bar.bounding_box()
        assert bar_floats_over_the_canvas(pg)
        assert box["y"] + box["height"] <= 844 + 1 and no_sideways_scroll(pg)
        open_pane(pg, "filter", tap=True)
        expect(pg.locator("#type-filter-checkbox")).to_be_visible()
        pg.wait_for_timeout(500)
        sheet = pg.locator(".st-panel-col").bounding_box()
        assert abs(sheet["y"] + sheet["height"] - 844) <= 1 and sheet["y"] <= box["y"], (sheet, box)
        on_top = pg.evaluate(f"!!document.elementFromPoint({box['x'] + box['width'] / 2}, {box['y'] + box['height'] / 2}).closest('.st-panel-col')")
        assert on_top
        pg.locator("#sheet-done").tap()
        expect(pg.locator(".st-panel-col")).to_be_hidden()
        assert bar.bounding_box() == box and no_sideways_scroll(pg)
        assert pg.errors == []
    finally:
        context.close()


def test_on_a_laptop_the_bar_keeps_clear_of_the_panel_the_footer_and_full_screen(page, viewer_url):
    open_viewer(page, viewer_url)
    select_one(page)
    panel, bar = page.locator("#sattrack-select"), page.locator("#sattrack-timebar")
    expect(panel).to_be_visible()
    page.locator("#sattrack-time-play").click()                            # paused a day back: the longest line the bar shows
    chip_open(page)
    page.locator("#sattrack-time-back").click()
    page.locator("#sattrack-time-clock").click()                           # fold the tape the skip opened
    expect(page.locator("#sattrack-time-tape")).to_be_hidden()
    page.wait_for_timeout(300)
    assert bar.bounding_box()["height"] <= 44                              # still one slim line, offset and all
    assert not boxes_overlap(bar.bounding_box(), panel.bounding_box())
    assert not boxes_overlap(bar.bounding_box(), page.locator(".sattrack-tabtools").bounding_box())
    footer = page.locator("#app-footer").bounding_box()                    # the page's version footer (D-066)
    globe = page.locator("#globe").bounding_box()
    assert footer["y"] >= globe["y"] + globe["height"]
    assert no_sideways_scroll(page)
    # on a laptop UTC / Local sits beside the tape, on the same line
    page.locator("#sattrack-time-clock").click()
    tape, utc = page.locator("#sattrack-time-tape").bounding_box(), page.locator("#sattrack-time-zone-utc").bounding_box()
    assert utc["x"] >= tape["x"] + tape["width"] and abs((utc["y"] + utc["height"] / 2) - (tape["y"] + tape["height"] / 2)) < 4
    assert not boxes_overlap(bar.bounding_box(), panel.bounding_box())
    page.locator("#sattrack-fullscreen").click()
    page.wait_for_timeout(700)
    box = bar.bounding_box()
    assert box["y"] + box["height"] <= 900 and box["y"] > 750              # at the bottom of the window
    assert bar_floats_over_the_canvas(page)
    # the footer is behind the full window, not over the bar
    assert page.evaluate("""() => { const r = document.querySelector('#sattrack-timebar').getBoundingClientRect();
        const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return !!e.closest('#sattrack-timebar'); }""")
    page.locator("#sattrack-fullscreen").click()
    page.wait_for_timeout(700)
    assert bar_floats_over_the_canvas(page)
    assert page.errors == []


def test_the_bar_has_its_own_strip_and_ends_any_satellite_hover(page, viewer_url):
    """Owner, 29 Nov 2026: hover text for satellites must never get in the way of the time bar or take priority over
    it. Since the look refresh the bar floats on the globe: it takes the pointer (nothing beneath it is hoverable), a
    hover label never covers it, and moving the pointer from a satellite onto the bar removes the hover label and the
    hover orbit."""
    open_viewer(page, viewer_url)
    settled(page)
    boxes = page.evaluate("""() => {
        const r = (s) => document.querySelector(s).getBoundingClientRect();
        return {canvas: r('#globe canvas'), bar: r('.sattrack-timebar')};
    }""")
    assert bar_floats_over_the_canvas(page), boxes
    ids = page.evaluate("window.sattrackViewer.shownIds()")
    canvas = page.locator("#globe canvas").first.bounding_box()
    hovered = None
    for satcat_id in ids[:400]:
        pos = page.evaluate(f"window.sattrackViewer.screenOf({satcat_id})")
        if not pos or not (20 < pos["x"] < canvas["width"] - 240 and 20 < pos["y"] < boxes["bar"]["top"] - canvas["y"] - 60):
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
    assert not boxes_overlap(label.bounding_box(), page.locator(".sattrack-timebar").bounding_box())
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
    from conftest import launch_offline   # offline like the session browser: nothing leaves 127.0.0.1
    b = launch_offline(browser.browser_type, ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"])
    try:
        context = b.new_context(viewport={"width": 1366, "height": 900})
        pg = context.new_page()
        pg.errors = []
        measure_speeds(pg, budget_url, "GPU")
    finally:
        b.close()


pick_rate = rate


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
        for rate in (1, 10, 100, 1000):   # noqa: F402 - the speed asked for, not the helper below
            if page.locator("#sattrack-time-now").is_visible():
                page.locator("#sattrack-time-now").click()
            pick_rate(page, rate)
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
        press("#sattrack-time-clock")
        press("#sattrack-time-speed")
        pg.wait_for_timeout(600)
        pg.screenshot(path=str(out / f"{size}-rows-open.png"))
        press("#sattrack-time-back")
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
