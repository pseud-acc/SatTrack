"""E2E: the time bar PROTOTYPE (design spike for roadmap 3.15 and 3.5's time controls; static/viewer/timebar.js).

The bar exists only when the page is opened with ?timebar=clock, ?timebar=rates or ?timebar=full.
- Without it the page is as before: no bar, the file isn't even downloaded.
- clock: LIVE and the UTC time, on the second, and no controls.
- full: every control has an effect (pause, play, speeds, the slider by keyboard, back to live, UTC / local), the
  dots drawn after moving the time match the Python sgp4 library at that time (parity, 50 m), and playing stops at
  the end of the range.
- Phones: no sideways scroll; the bar keeps clear of the details card, the zoom buttons and the full-screen drawer.
- Measurements for the spike's report (speeds on the full-size catalogue; screenshots when SATTRACK_SHOT_DIR is set).
"""
import math
import os
import re
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_selection import phone
from test_viewer import check_security, python_positions, report, sample_records, wait_until

CLOCK = re.compile(r"^LIVE · \d{1,2} [A-Z][a-z]{2} \d{4} \d\d:\d\d:\d\d UTC$")
STATE = "window.sattrackViewer.timeState()"


def open_bar(page, url, mode, extra=""):
    query = f"?timebar={mode}" if mode else ""
    page.goto(f"{url}/sat_visualisation{query}{extra}", wait_until="domcontentloaded")
    wait_until(page, "() => !!(window.sattrackViewer && (window.sattrackViewer.ready || window.sattrackViewer.error))")
    assert page.evaluate("window.sattrackViewer.error") is None


def settled(page):
    wait_until(page, f"() => {STATE}.settled")
    page.wait_for_timeout(150)
    wait_until(page, f"() => {STATE}.settled")
    return page.evaluate(STATE)


def test_without_the_parameter_there_is_no_bar_and_its_file_is_not_fetched(page, viewer_url):
    requested = []
    page.on("request", lambda r: requested.append(r.url))
    open_bar(page, viewer_url, None)
    assert page.locator("#sattrack-timebar").count() == 0
    assert not [u for u in requested if "timebar" in u]
    assert " UTC" in page.locator(".sattrack-viewer-status").inner_text()   # the status line keeps its time
    assert page.evaluate(STATE)["live"] is True
    assert page.errors == []


def test_clock_mode_shows_live_utc_time_on_the_second_and_no_controls(page, viewer_url):
    open_bar(page, viewer_url, "clock")
    bar = page.locator("#sattrack-timebar")
    expect(bar).to_be_visible()
    assert bar.locator("button, input").count() == 0
    text = page.evaluate("window.sattrackViewer.timebar.text")
    assert CLOCK.match(text), text
    shown = page.evaluate("Date.parse(document.querySelector('.sattrack-timebar-clock').dateTime)")
    assert abs(shown - time.time() * 1000) < 3000
    seen = set()
    for _ in range(12):   # it ticks: at least two different seconds in 3 s
        seen.add(bar.locator(".sattrack-timebar-clock").inner_text())
        page.wait_for_timeout(250)
    assert len(seen) >= 3
    assert bar.get_attribute("data-state") == "live"
    # the bar carries the time, so the status line doesn't repeat it
    assert "UTC" not in page.locator(".sattrack-viewer-status").inner_text()
    # along the bottom of the globe, directly above the credits
    b, c, g = bar.bounding_box(), page.locator(".sattrack-viewer-credits").bounding_box(), page.locator("#globe").bounding_box()
    assert abs(b["y"] + b["height"] - c["y"]) <= 1 and abs(b["width"] - g["width"]) <= 1
    check_security(page)
    assert page.errors == []


def test_pause_play_speeds_and_back_to_live(page, viewer_url):
    open_bar(page, viewer_url, "full")
    bar = page.locator("#sattrack-timebar")
    play, now = page.locator("#sattrack-time-play"), page.locator("#sattrack-time-now")
    expect(now).to_be_hidden()                       # nothing to go back to while live
    expect(page.locator("#sattrack-time-rate-1")).to_have_attribute("aria-pressed", "true")
    play.click()                                     # pause
    expect(play).to_have_text("Play")
    expect(bar).to_have_attribute("data-state", "paused")
    expect(bar.locator(".sattrack-timebar-state")).to_have_text("PAUSED")
    t0 = page.evaluate(STATE)["ms"]
    page.wait_for_timeout(1500)
    st = page.evaluate(STATE)
    assert st["ms"] == t0 and st["playing"] is False and st["live"] is False
    expect(bar.locator(".sattrack-timebar-offset")).to_contain_text("behind now")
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
    expect(bar.locator(".sattrack-timebar-offset")).to_contain_text("ahead of now · 100×")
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
    """Parity for a moved clock: paused six hours ahead (set through the slider, then nudged by keyboard), the
    positions the dots are drawn at are those of the Python sgp4 library at the time the bar shows."""
    open_bar(page, viewer_url, "full")
    slider = page.locator("#sattrack-time-scrub")
    page.locator("#sattrack-time-play").click()      # pause, so the time shown stands still
    slider.focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    st = settled(page)
    assert 100_000 <= st["offsetMs"] <= 125_000 and not st["live"]       # two minutes ahead (less the pause)
    assert slider.get_attribute("aria-valuetext") == "2 min ahead of now"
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


def test_playing_stops_at_the_end_of_the_range(page, viewer_url):
    open_bar(page, viewer_url, "full")
    page.locator("#sattrack-time-scrub").fill("1439")
    page.locator("#sattrack-time-rate-1000").click()
    wait_until(page, f"() => !{STATE}.playing", timeout_s=20)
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
        open_bar(page, viewer_url, "rates")
        assert page.locator("#sattrack-time-scrub").count() == 0          # rates: no slider
        zone = page.locator("#sattrack-time-zone")
        expect(zone).to_have_text("UTC")
        utc = page.evaluate("Date.parse(document.querySelector('.sattrack-timebar-clock').dateTime)")
        zone.click()
        expect(zone).to_have_text("UTC+5:30")
        text = page.locator(".sattrack-timebar-clock").inner_text()
        local = time.gmtime(utc / 1000 + 5.5 * 3600)
        assert text.split(" ")[3][:5] in {time.strftime("%H:%M", local), time.strftime("%H:%M", time.gmtime(utc / 1000 + 5.5 * 3600 + 60))}
        zone.click()
        expect(zone).to_have_text("UTC")
    finally:
        context.close()


def test_reduced_motion_offers_no_fast_speeds(browser, viewer_url):
    context = browser.new_context(viewport={"width": 1366, "height": 900}, reduced_motion="reduce")
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    page = context.new_page()
    try:
        open_bar(page, viewer_url, "full")
        assert page.evaluate("window.sattrackViewer.timebar.rates") == [1, 10]
        assert page.locator("#sattrack-time-rate-100").count() == 0
    finally:
        context.close()


# Every control in the bar and the test that checks it does something (no dead controls)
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


def test_every_bar_control_has_an_effect_check(page, viewer_url):
    open_bar(page, viewer_url, "full")
    page.locator("#sattrack-time-rate-10").click()
    wait_until(page, f"() => {STATE}.rate === 10")
    ids = set(page.evaluate("[...document.querySelectorAll('#sattrack-timebar button, #sattrack-timebar input')].map(e => e.id)"))
    assert ids == set(BAR_CONTROLS)
    assert all(name in globals() for name in BAR_CONTROLS.values())
    # reachable in order by keyboard: Tab from the first control walks the visible ones
    page.locator("#sattrack-time-zone").focus()
    order = []
    for _ in range(8):
        page.keyboard.press("Tab")
        order.append(page.evaluate("document.activeElement.id"))
    assert order[:7] == ["sattrack-time-play", "sattrack-time-rate-1", "sattrack-time-rate-10", "sattrack-time-rate-100",
                         "sattrack-time-rate-1000", "sattrack-time-scrub", "sattrack-time-now"]


def boxes_overlap(a, b):
    return not (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
                or a["y"] + a["height"] <= b["y"] + 0.5 or b["y"] + b["height"] <= a["y"] + 0.5)


def no_sideways_scroll(pg):
    return pg.evaluate("document.scrollingElement.scrollWidth <= window.innerWidth")


def test_on_a_phone_the_bar_keeps_clear_of_everything_else(browser, viewer_url):
    context, pg = phone(browser)
    try:
        open_bar(pg, viewer_url, "full")
        bar, more = pg.locator("#sattrack-timebar"), pg.locator("#sattrack-time-more")
        expect(pg.locator("#sattrack-time-play")).to_be_hidden()          # folded: one line
        assert no_sideways_scroll(pg)
        folded = bar.bounding_box()
        assert folded["height"] <= 50 and folded["x"] >= 0 and folded["x"] + folded["width"] <= 390
        more.tap()
        expect(more).to_have_attribute("aria-expanded", "true")
        expect(pg.locator("#sattrack-time-play")).to_be_visible()
        expect(pg.locator("#sattrack-time-scrub")).to_be_visible()
        assert no_sideways_scroll(pg)
        for sel in ("#sattrack-time-play", "#sattrack-time-rate-1000", "#sattrack-time-scrub"):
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
            pg.wait_for_timeout(200)
            box = bar.bounding_box()
            zoom = pg.locator(".sattrack-viewer-zoom").bounding_box()
            assert not boxes_overlap(box, zoom)
            assert not boxes_overlap(box, pg.locator(".sattrack-viewer-panel").bounding_box())
            # the details card (peek, then expanded) and the minimised pill sit on top of the bar, not over it
            assert pg.evaluate("window.sattrackViewer.selectSatcat(window.sattrackViewer.shownIds()[0], {fly: false})")
            card = pg.locator("#sattrack-select")
            expect(card).to_be_visible()
            pg.wait_for_timeout(200)
            box = bar.bounding_box()
            assert not boxes_overlap(box, card.bounding_box())
            card.locator(".sattrack-select-expand").tap()
            pg.wait_for_timeout(300)
            assert not boxes_overlap(bar.bounding_box(), card.bounding_box())
            card.locator(".sattrack-select-minimise").tap()
            pill = pg.locator("#sattrack-select-pill")
            expect(pill).to_be_visible()
            assert not boxes_overlap(bar.bounding_box(), pill.bounding_box())
            pg.evaluate("window.sattrackViewer.clearSelection()")
        # full screen: the bar stays at the bottom of the screen and the filter drawer ends above it
        pg.locator("#sattrack-fullscreen").tap()
        pg.locator("#sattrack-filters-drawer").tap()
        expect(pg.locator("#type-filter-checkbox")).to_be_visible()
        pg.wait_for_timeout(400)
        box, drawer = bar.bounding_box(), pg.locator(".st-panel-col").bounding_box()
        assert not boxes_overlap(box, drawer)
        assert box["y"] + box["height"] <= 844 + 1 and no_sideways_scroll(pg)
        assert pg.errors == []
    finally:
        context.close()


def test_on_a_laptop_the_bar_keeps_clear_of_the_side_panel(page, viewer_url):
    open_bar(page, viewer_url, "full")
    assert page.evaluate("window.sattrackViewer.selectSatcat(window.sattrackViewer.shownIds()[0], {fly: false})")
    panel, bar = page.locator("#sattrack-select"), page.locator("#sattrack-timebar")
    expect(panel).to_be_visible()
    page.wait_for_timeout(200)
    assert bar.bounding_box()["height"] <= 44                              # one slim line
    assert not boxes_overlap(bar.bounding_box(), panel.bounding_box())
    assert not boxes_overlap(bar.bounding_box(), page.locator(".sattrack-viewer-zoom").bounding_box())
    assert no_sideways_scroll(page)
    assert page.errors == []


# ---- measurements for the spike's report ---------------------------------------------------------------------------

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
    """What each play speed costs with the full-size catalogue: payloads (19,742 shown), then space junk mode
    (32,140). Per speed: the sample spacing the controller picks, the worker's time per pass, the main thread's time
    per drawn frame (D-027: 5 ms), draws per second, the share of frames drawn past the newest sample (the dots held
    still until the worker catches up) and the number of resyncs. Software WebGL, so frame rates are not the laptop's."""
    open_bar(page, budget_url, "full")
    rows = []
    for label, shown in (("payloads", None), ("space junk mode", 30000)):
        if shown:
            page.locator("#sattrack-time-rate-1").click()
            page.get_by_label("Space junk mode").check()
            wait_until(page, f"() => window.sattrackViewer.shownCount > {shown}")
        for rate in (1, 10, 100, 1000):
            page.locator("#sattrack-time-now").click() if page.locator("#sattrack-time-now").is_visible() else None
            page.locator(f"#sattrack-time-rate-{rate}").click()
            page.wait_for_timeout(2500)   # the controller settles on its spacing
            page.evaluate("""() => { const S = window.sattrackViewer;
                for (const k of ['frameMs', 'applyMs', 'workerMs']) S[k].length = 0; S.starvedFrames = 0; S.resyncs = 0; }""")
            page.wait_for_timeout(6000)
            m = page.evaluate("window.sattrackViewer.metrics()")
            starved = m["starvedFrames"] / max(1, m["frames"])
            rows.append(f"| {label} | {rate}× | {m['shown']:,} | {m['step']} s | {m['workerMsPerPass']:.1f} | "
                        f"{m['mainMsPerFrame']:.2f} | {m['frames'] / 6:.1f} | {starved:.0%} | {m['resyncs']} |")
            assert page.evaluate(STATE)["playing"]
            if rate == 1 and "GPU" not in drawn_by:
                assert m["mainMsPerFrame"] <= 5, (label, rate, m)   # D-027, as test_budget_full_catalogue checks it
    report(f"\n### Time bar: play speeds on the full-size catalogue, {drawn_by}: "
           f"{page.evaluate('window.sattrackViewer.webgl')}\n\n"
           "| Shown | Speed | Objects | Sample spacing | Worker ms/pass | Main ms/frame | Draws/s | Frames past newest sample | Resyncs in 6 s |\n"
           "|---|---|---|---|---|---|---|---|---|\n" + "\n".join(rows))
    assert page.errors == []


@pytest.mark.skipif(not os.environ.get("SATTRACK_SHOT_DIR"), reason="screenshots only when SATTRACK_SHOT_DIR is set")
def test_screenshots_for_the_report(browser, viewer_url):
    out = Path(os.environ["SATTRACK_SHOT_DIR"])
    out.mkdir(parents=True, exist_ok=True)

    def shots(pg, size, tap):
        press = (lambda sel: pg.locator(sel).tap()) if tap else (lambda sel: pg.locator(sel).click())
        for mode in ("clock", "rates", "full"):
            open_bar(pg, viewer_url, mode)
            pg.wait_for_timeout(2500)
            pg.screenshot(path=str(out / f"{size}-{mode}-live.png"))
        if tap:
            press("#sattrack-time-more")
            pg.wait_for_timeout(300)
            pg.screenshot(path=str(out / f"{size}-full-controls-open.png"))
        pg.locator("#sattrack-time-scrub").fill("375")
        press("#sattrack-time-rate-100")
        pg.wait_for_timeout(1500)
        pg.screenshot(path=str(out / f"{size}-full-not-live-100x.png"))
        press("#sattrack-time-play")
        pg.evaluate("window.sattrackViewer.selectSatcat(window.sattrackViewer.shownIds()[0], {fly: true})")
        pg.wait_for_timeout(3500)
        pg.screenshot(path=str(out / f"{size}-full-paused-with-selection.png"))
        press("#sattrack-fullscreen")
        pg.wait_for_timeout(800)
        pg.screenshot(path=str(out / f"{size}-full-fullscreen.png"))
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


def test_the_bar_has_its_own_strip_and_ends_any_satellite_hover(page, viewer_url):
    """Owner, 29 Nov 2026: hover text for satellites must never get in the way of the time bar or take priority over
    it. The globe's canvas ends above the bar (nothing is drawn or hoverable beneath it), and moving the pointer from a
    satellite onto the bar removes the hover label and the hover orbit."""
    open_bar(page, viewer_url, "full")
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
