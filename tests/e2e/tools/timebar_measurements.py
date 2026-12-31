"""Measurements for the time bar's decision record (D-065, D-070): not checks, so not collected with the browser tests.

Moved here from tests/e2e/test_timebar.py on 31 Dec 2026 (D-145), the code unchanged: there they were three test
functions skipped unless an environment variable was set, and counted as tests. This file's name does not match
pytest's test files, so a run of tests/e2e never collects it. To take a measurement, name the file (it still uses the
browser tests' fixtures: the app served on the sample or on the full-size catalogue, the offline browser):

    python -m pytest tests/e2e/tools/timebar_measurements.py -k speeds_on_the_full_size_catalogue -s
    SATTRACK_GPU=1 python -m pytest tests/e2e/tools/timebar_measurements.py -k with_the_gpu -s
    SATTRACK_SHOT_DIR=<folder> python -m pytest tests/e2e/tools/timebar_measurements.py -k screenshots

- Play speeds on the full-size catalogue, drawn by software WebGL (as CI) or by the machine's GPU (SATTRACK_GPU): the
  table goes to pytest's warnings summary (test_viewer.report).
- Screenshots of the bar's states on a laptop and a phone, into SATTRACK_SHOT_DIR.
"""
import os
import sys
from pathlib import Path

import pytest

# the browser tests' own folder first: tests/app has a test_viewer.py too, and this file sits a folder below them
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_selection import phone  # noqa: E402
from test_timebar import STATE, rate, select_one  # noqa: E402
from test_viewer import open_viewer, report, wait_until  # noqa: E402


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
