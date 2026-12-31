"""E2E: on phones the tool sheet (Filter, Colour, Find) opens to a useful height inside the screen you can see.

History: the owner's phone (13 Dec 2026, Android Chrome, full screen) opened the Filter sheet at 15% of the view: only
its head, the count and the chips showed. Since then the sheet is sized from window.visualViewport (assets/11_rail.js,
--st-vvh): 58% of the visible height, or taller if that is what it takes to show its first group whole (Filter: Type),
never taller than the visible screen, its bottom on the visible bottom; More makes it 88%.

For each phone size (412x915, 375x667, 360x800, 360 with 115% text, landscape 740x360), in the page and in
full screen, and for each pane: the sheet's bottom is at or above the visible bottom, its top is on screen, and the
pane's first control is wholly visible (Filter's Type group, Colour's first choice, Find's search box). The visible screen is then made shorter with the sheet open (as when Android's
URL bar comes back) and the sheet follows.

Speed (14 Dec 2026): the page and full screen run on one load per size (the page first, then the visible screen is
given back its height and full screen is tapped), each reported on its own (pytest subtests); each reading waits for
the sheet to stop moving instead of a fixed 350 ms. Since 23 Dec 2026 the sizes test_floating_no_overlap.py also loads
(412x915, 360x800, 360 with 115% text, 740x360: the same page options) run this walk (sheet_walk) on that test's
load, right after its first check, and give the page back as it was; 375x667 loads here. 390x844 went with that
test's 390 load (31 Dec 2026, D-145: it lays out as 412 and 360 do). 320x568, the narrowest supported phone, is new
and is a known limit (KNOWN_LIMIT below, a strict xfail).
"""
import contextlib

import pytest

from tests.e2e.test_viewer import settle, wait_until
from test_journeys import open_pane

# The sizes walked on test_floating_no_overlap.py's load (FLOATING_SIZES there), and the one walked only here
ON_FLOATING_LOAD = [((412, 915), 1), ((360, 800), 1), ((360, 800), 1.15), ((740, 360), 1)]
SIZES = [((375, 667), 1)]
# 320 x 568, the narrowest and shortest supported phone: a known limit, found when the size was first checked (31 Dec
# 2026). The Filter sheet opens 329 px tall (58% of 568) and does not grow to show its first group whole: Object type
# ends 30 px below the screen's bottom edge (at 360 x 568 it is 0.3 px over; 320 x 800, 390 x 568 and 375 x 667 pass).
# Strict, so the fix cannot land unnoticed: take the mark off then, and add the size to ON_FLOATING_LOAD.
KNOWN_LIMIT = pytest.param((320, 568), 1, id="320x568", marks=pytest.mark.xfail(strict=True, reason=(
    "320x568: the Filter sheet does not grow to show its first group (Object type) whole; its last 30 px are cut")))


class Plain:
    """Stands in for pytest's subtests where one failure must fail the test itself (the strict xfail case)."""
    def test(self, **_):
        return contextlib.nullcontext()

FITS = """(tab) => { const s = document.getElementById('tool-drawer'), r = s.getBoundingClientRect(), vv = window.visualViewport;
  const first = document.getElementById({ filter: 'type-filter', colour: 'colour-by-status', find: 'sat-search' }[tab]);
  const f = first.getBoundingClientRect(), bottom = vv.offsetTop + vv.height;
  return { top: r.top, bottom: r.bottom, vvBottom: bottom, height: r.height, vvh: vv.height,
           first: [first.id || first.className, f.top, f.bottom], scrolled: s.scrollTop }; }"""


def check(pg, tab, where):
    # the sheet has stopped moving: two readings 50 ms apart agree (was a fixed 350 ms; the bound is 3 s)
    fit = settle(pg, FITS, timeout_ms=3000, arg=tab)
    assert fit["bottom"] <= fit["vvBottom"] + 1, (where, fit)                 # never below the visible screen
    assert fit["top"] >= 0, (where, fit)
    assert fit["first"][1] >= fit["top"] and fit["first"][2] <= fit["bottom"] + 0.5, (where, fit)   # first group whole
    return fit


def sheet_walk(pg, size, zoom, subtests, restore=False):
    """The sheet's checks on a phone page already open on the tracker (Globe, nothing selected, no sheet open), in the
    page and then in full screen, each reported on its own. restore: close the sheet, give the page its full height
    back and leave full screen afterwards, so the caller's own checks go on from the page as it was."""
    w, h = size
    # through the device emulation, not the window: headless Chrome refuses to resize a window in full screen
    cdp = pg.context.new_cdp_session(pg)
    inner, vvh = pg.evaluate("[window.innerHeight, window.visualViewport.height]")

    def full_height():
        """The sheet closed and the visible screen given back its full height (as the page pass started)."""
        pg.locator("#sheet-done").tap()
        pg.locator("#tool-drawer").wait_for(state="hidden")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": True})
        wait_until(pg, f"() => window.innerHeight === {inner} && window.visualViewport.height === {vvh}")

    for full in (False, True):
        with subtests.test(sheet="full-screen" if full else "page"):
            if full:
                full_height()
                pg.locator("#sattrack-fullscreen").tap()
                wait_until(pg, "() => window.sattrackViewer.fullWindow === true")
            for tab in ("filter", "colour", "find"):
                open_pane(pg, tab, tap=True)
                pg.locator(f"#panel-pane-{tab}").wait_for(state="visible")
                fit = check(pg, tab, (size, zoom, full, tab))
                # about 58% of the visible height where that shows the first group; never a sliver
                assert fit["height"] >= min(0.55 * fit["vvh"], fit["vvh"] - 9) - 1, (tab, fit)
                # close with the sheet's own Close: on a landscape phone the sheet is tall enough for the first group, so it
                # covers the rail's tabs (owner, 13 Dec 2026), and Close is the way out there
                pg.locator("#sheet-done").tap()
                pg.locator("#tool-drawer").wait_for(state="hidden")
            # the visible screen gets shorter with the sheet open (Android's URL bar back): the sheet follows it
            open_pane(pg, "filter", tap=True)
            pg.locator("#panel-pane-filter").wait_for(state="visible")
            cdp.send("Emulation.setDeviceMetricsOverride", {"width": w, "height": h - 56, "deviceScaleFactor": 1, "mobile": True})
            check(pg, "filter", (size, zoom, full, "shorter"))
            # More: taller, still inside
            pg.locator("#drawer-size").tap()
            fit = check(pg, "filter", (size, zoom, full, "more"))
            assert fit["height"] >= min(0.85 * fit["vvh"], fit["vvh"] - 9) - 1, fit
    if restore:
        if pg.locator("#tool-drawer").is_visible():
            full_height()
        else:   # a check above failed with the sheet closed: the height still goes back
            cdp.send("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": True})
            wait_until(pg, f"() => window.innerHeight === {inner} && window.visualViewport.height === {vvh}")
        if pg.evaluate("window.sattrackViewer.fullWindow"):
            pg.locator("#sattrack-fullscreen").tap()
            wait_until(pg, "() => window.sattrackViewer.fullWindow === false")
    cdp.detach()


@pytest.mark.parametrize("size,zoom", [pytest.param(size, zoom, id=f"{size[0]}x{size[1]}" + ("-text115" if zoom != 1 else ""))
                                       for size, zoom in SIZES] + [KNOWN_LIMIT])
def test_the_phone_sheet_opens_inside_the_visible_screen(browser, viewer_url, size, zoom, subtests):
    w, h = size
    if size == KNOWN_LIMIT.values[0]:
        subtests = Plain()
    pg = browser.new_page(viewport={"width": w, "height": h}, is_mobile=True, has_touch=True)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    if zoom != 1:
        pg.add_init_script(f"document.addEventListener('DOMContentLoaded', () => document.documentElement.style.zoom = '{zoom}')")
    pg.goto(viewer_url + "/sat_visualisation", wait_until="domcontentloaded")
    wait_until(pg, "() => !!(window.sattrackViewer && window.sattrackViewer.ready)")
    try:
        sheet_walk(pg, size, zoom, subtests)
        assert errors == [], errors
    finally:
        pg.close()
