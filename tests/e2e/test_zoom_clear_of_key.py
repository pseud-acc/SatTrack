"""E2E: the map tools keep clear of the colour key and the other panels, in headless Chromium on the sample.

History: the zoom buttons sat on the globe's left edge and the key covered them when coloured by system (owner, 5 Dec
2026). Since D-079 (owner, 6 Dec 2026: "as little as possible" on the map) the tools (+, -, Reset view, Full screen)
sit at the end of the view tabs' row; on touch screens + and - are left out, as pinching zooms. Since the look refresh
(D-090) that row is one small panel floating in the globe's top right corner, so the tools are on the map, in that
corner, kept clear of everything else drawn there.

- For every colouring (?colour=<v> links), on a laptop (1366 x 900 and x 768), on 390 and 360 px phones and in full
  screen, the tools are in the tabs' row, in the globe's top right corner, clear of the key, the tool rail and the time
  bar, and nothing is drawn over them.
- On a laptop + zooms where it now sits; on a phone there is no + or -, and Reset view and Full screen are
  finger-sized (40 x 40 px, owner 13 Dec 2026).
- On a phone the folded selection pill sits beside the key, not over it (owner, 6 Dec 2026, coloured by operator).
- In full screen on a phone the time bar and credits keep clear of the screen's rounded corners (owner, 6 Dec 2026).
"""
import pytest
from playwright.sync_api import expect

from tests.e2e.test_panel_tabs import phone
from tests.e2e.test_timebar import boxes_overlap
from tests.e2e.test_viewer import wait_until

COLOURS = ["status", "type", "orbit", "owner", "operator", "constellation", "system"]


def open_coloured(pg, url, colour):
    pg.goto(url + f"/sat_visualisation?colour={colour}", wait_until="domcontentloaded")
    wait_until(pg, "() => !!(window.sattrackViewer && (window.sattrackViewer.ready || window.sattrackViewer.error))")
    assert pg.evaluate("window.sattrackViewer.error") is None
    wait_until(pg, f"() => window.sattrackViewer.legend && window.sattrackViewer.legend.mode === '{colour}'")
    expect(pg.locator("#sattrack-key")).to_be_visible()
    pg.wait_for_timeout(200)


def assert_tools_clear(pg, touch=False):
    tools = pg.locator(".sattrack-tabtools")
    assert pg.evaluate("document.querySelector('.sattrack-tabtools').closest('#sat-viz-tabs') !== null")   # in the tabs' row
    box, globe = tools.bounding_box(), pg.locator("#globe").bounding_box()
    # in the globe's top right corner (the floating view switch, look refresh)
    assert box["y"] <= globe["y"] + 70 and box["x"] + box["width"] >= globe["x"] + globe["width"] - 30, (box, globe)
    for other in ("#sattrack-key", "#tool-rail", "#sattrack-timebar"):
        assert not boxes_overlap(box, pg.locator(other).bounding_box()), other
    shown = ["#sattrack-reset-view", "#sattrack-fullscreen"] + ([] if touch else ["#sattrack-zoom-in", "#sattrack-zoom-out"])
    for sel in shown:   # nothing else is drawn over a tool: the topmost element at its centre is the tool
        b = pg.locator(sel).bounding_box()
        top = pg.evaluate("([x, y]) => { const e = document.elementFromPoint(x, y); return (e.closest('button') || e).id; }",
                          [b["x"] + b["width"] / 2, b["y"] + b["height"] / 2])
        assert top == sel[1:], (sel, top)
        if touch:
            assert b["width"] >= 40 and b["height"] >= 40, sel               # finger-sized: 40 x 40 (owner, 13 Dec 2026)
    if touch:   # pinch zooms on a phone (owner, 6 Dec 2026: "intuitive to pinch on a phone")
        expect(pg.locator("#sattrack-zoom-in")).to_be_hidden()
        expect(pg.locator("#sattrack-zoom-out")).to_be_hidden()


def zoom_in_works(pg):
    before = pg.evaluate("window.sattrackViewer.cameraHeight()")
    pg.locator("#sattrack-zoom-in").click()
    wait_until(pg, f"() => window.sattrackViewer.cameraHeight() < {before} * 0.9")


@pytest.mark.parametrize("colour", COLOURS)
@pytest.mark.parametrize("height", [900, 768])      # 768: the owner's report, the key reached the middle of the globe
def test_on_a_laptop_the_map_tools_sit_in_the_corner_clear_of_the_key(page, viewer_url, colour, height):
    page.set_viewport_size({"width": 1366, "height": height})
    open_coloured(page, viewer_url, colour)
    assert_tools_clear(page)
    zoom_in_works(page)
    # full screen (D-055): the tabs' row stays, the tools with it
    page.locator("#sattrack-fullscreen").click()
    wait_until(page, "() => window.sattrackViewer.fullWindow === true")
    page.wait_for_timeout(500)
    assert_tools_clear(page)
    zoom_in_works(page)
    page.keyboard.press("Escape")
    wait_until(page, "() => window.sattrackViewer.fullWindow === false")
    assert page.errors == []


@pytest.mark.parametrize("colour", COLOURS)
@pytest.mark.parametrize("width", [390, 360])
def test_on_a_phone_the_map_tools_sit_in_the_corner_clear_of_the_key(browser, viewer_url, colour, width):
    context, pg = phone(browser)
    try:
        pg.set_viewport_size({"width": width, "height": 844})
        open_coloured(pg, viewer_url, colour)
        assert_tools_clear(pg, touch=True)
        pg.locator("#sattrack-fullscreen").tap()
        wait_until(pg, "() => window.sattrackViewer.fullWindow === true")
        pg.wait_for_timeout(500)
        assert_tools_clear(pg, touch=True)
        assert pg.errors == []
    finally:
        context.close()


def test_on_a_phone_the_folded_pill_sits_beside_the_key(browser, viewer_url):
    """Owner, 6 Dec 2026: folded to its name, the pill covered the Operator key. It now sits bottom right, beside the
    key (bottom left, at most half the width)."""
    context, pg = phone(browser)
    try:
        open_coloured(pg, viewer_url, "operator")
        sid = pg.evaluate("window.sattrackViewer.shownIds()[0]")
        pg.evaluate(f"window.sattrackViewer.selectSatcat({sid}, {{fly: false}})")
        wait_until(pg, "() => window.sattrackViewer.selection && window.sattrackViewer.selection.live")
        pg.locator("#sattrack-select-minimise").tap()
        pill = pg.locator("#sattrack-select-pill")
        expect(pill).to_be_visible()
        expect(pg.locator("#sattrack-key")).to_be_visible()
        assert not boxes_overlap(pill.bounding_box(), pg.locator("#sattrack-key").bounding_box())
        assert pg.errors == []
    finally:
        context.close()


def test_in_full_screen_on_a_phone_the_bottom_bars_keep_clear_of_the_corners(browser, viewer_url):
    """Owner, 6 Dec 2026: in full screen the time bar "extends past the phone screens rounded edges". Phones don't
    report their corners as a safe area, so on touch screens the credits end at least 16 px above the bottom and the
    player's buttons sit at least 14 px in from each side, still on one line."""
    context, pg = phone(browser)
    try:
        open_coloured(pg, viewer_url, "status")
        pg.locator("#sattrack-fullscreen").tap()
        wait_until(pg, "() => window.sattrackViewer.fullWindow === true")
        pg.wait_for_timeout(500)
        vp = pg.viewport_size
        # Sources stays one tap away in full screen (the (i) in the strip, round 12), and its sheet opens from the bottom
        pg.locator("#sattrack-sources-btn").tap()
        sheet = pg.locator("#sattrack-sources")
        sheet.wait_for(state="visible")
        sb = sheet.bounding_box()
        assert abs(sb["y"] + sb["height"] - vp["height"]) <= 1 and sb["width"] >= vp["width"] - 1, sb
        pg.locator("#sattrack-sources-close").tap()
        sheet.wait_for(state="hidden")
        assert pg.evaluate("window.sattrackViewer.fullWindow") is True                  # closing it left full screen alone
        boxes = pg.evaluate("""() => [...document.querySelectorAll('#sattrack-timebar button')].filter(b => b.offsetParent)
            .map(b => { const r = b.getBoundingClientRect(); return [r.left, r.right, Math.round(r.top)]; })""")
        assert min(b[0] for b in boxes) >= 14 and vp["width"] - max(b[1] for b in boxes) >= 14
        assert len({b[2] for b in boxes}) == 1                                 # one line
        assert pg.errors == []
    finally:
        context.close()
