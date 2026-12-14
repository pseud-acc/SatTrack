"""E2E: on phones the tool sheet (Filter, Colour, Find) opens to a useful height inside the screen you can see.

History: the owner's phone (13 Dec 2026, Android Chrome, full screen) opened the Filter sheet at 15% of the view: only
its head, the count and the chips showed. Since then the sheet is sized from window.visualViewport (assets/11_rail.js,
--st-vvh): 58% of the visible height, or taller if that is what it takes to show its first group whole (Filter: Type),
never taller than the visible screen, its bottom on the visible bottom; More makes it 88%.

For each phone size (412x915, 390x844, 375x667, 360x800, 360 with 115% text, landscape 740x360), in the page and in
full screen, and for each pane: the sheet's bottom is at or above the visible bottom, its top is on screen, and the
pane's first control is wholly visible (Filter's Type group, Colour's first choice, Find's search box). The visible screen is then made shorter with the sheet open (as when Android's
URL bar comes back) and the sheet follows.

Speed (14 Dec 2026): the page and full screen run on one load per size (the page first, then the visible screen is
given back its height and full screen is tapped), each reported on its own (pytest subtests); each reading waits for
the sheet to stop moving instead of a fixed 350 ms.
"""
import pytest

from tests.e2e.test_viewer import settle, wait_until

SIZES = [((412, 915), 1), ((390, 844), 1), ((375, 667), 1), ((360, 800), 1), ((360, 800), 1.15), ((740, 360), 1)]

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


@pytest.mark.parametrize("size,zoom", SIZES, ids=[f"{w}x{h}" + ("-text115" if z != 1 else "") for (w, h), z in SIZES])
def test_the_phone_sheet_opens_inside_the_visible_screen(browser, viewer_url, size, zoom, subtests):
    w, h = size
    pg = browser.new_page(viewport={"width": w, "height": h}, is_mobile=True, has_touch=True)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    if zoom != 1:
        pg.add_init_script(f"document.addEventListener('DOMContentLoaded', () => document.documentElement.style.zoom = '{zoom}')")
    pg.goto(viewer_url + "/sat_visualisation", wait_until="domcontentloaded")
    wait_until(pg, "() => !!(window.sattrackViewer && window.sattrackViewer.ready)")
    # through the device emulation, not the window: headless Chrome refuses to resize a window in full screen
    cdp = pg.context.new_cdp_session(pg)
    inner, vvh = pg.evaluate("[window.innerHeight, window.visualViewport.height]")
    for full in (False, True):
        with subtests.test(mode="full-screen" if full else "page"):
            if full:
                # back to the full visible height with the sheet closed (as the page pass started), then full screen
                pg.locator("#sheet-done").tap()
                pg.locator("#tool-drawer").wait_for(state="hidden")
                cdp.send("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": True})
                wait_until(pg, f"() => window.innerHeight === {inner} && window.visualViewport.height === {vvh}")
                pg.locator("#sattrack-fullscreen").tap()
                wait_until(pg, "() => window.sattrackViewer.fullWindow === true")
            for tab in ("filter", "colour", "find"):
                pg.locator(f"#panel-tab-{tab}").tap()
                pg.locator(f"#panel-pane-{tab}").wait_for(state="visible")
                fit = check(pg, tab, (size, zoom, full, tab))
                # about 58% of the visible height where that shows the first group; never a sliver
                assert fit["height"] >= min(0.55 * fit["vvh"], fit["vvh"] - 9) - 1, (tab, fit)
                # close with the sheet's own Close: on a landscape phone the sheet is tall enough for the first group, so it
                # covers the rail's tabs (owner, 13 Dec 2026), and Close is the way out there
                pg.locator("#sheet-done").tap()
                pg.locator("#tool-drawer").wait_for(state="hidden")
            # the visible screen gets shorter with the sheet open (Android's URL bar back): the sheet follows it
            pg.locator("#panel-tab-filter").tap()
            pg.locator("#panel-pane-filter").wait_for(state="visible")
            cdp.send("Emulation.setDeviceMetricsOverride", {"width": w, "height": h - 56, "deviceScaleFactor": 1, "mobile": True})
            check(pg, "filter", (size, zoom, full, "shorter"))
            # More: taller, still inside
            pg.locator("#drawer-size").tap()
            fit = check(pg, "filter", (size, zoom, full, "more"))
            assert fit["height"] >= min(0.85 * fit["vvh"], fit["vvh"] - 9) - 1, fit
    assert errors == [], errors
    pg.close()
