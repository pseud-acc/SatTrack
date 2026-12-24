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

Speed (14 Dec 2026, owner: cheaper, never by losing coverage): one fresh ?colour= load per size, each size starting
from a different colouring, then the other six chosen in the page's Colour pane as a visitor does (that switch was not
checked before); each colouring is reported on its own (pytest subtests). The 390 px phone's checks run on
test_floating_no_overlap.py's colour-key load at 390 x 844, which already walks every colouring there. On a laptop +
is clicked once in the page and once in full screen per height (23 Dec 2026; it was clicked for every colouring, each
followed by a Reset view flight): what the colouring changes is the key, and that nothing covers + is checked for every
colouring by assert_tools_clear (the topmost element at its centre is the button).
"""
import pytest
from playwright.sync_api import expect

from tests.e2e.test_panel_tabs import choose_colour, phone
from tests.e2e.test_timebar import boxes_overlap
from tests.e2e.test_viewer import settle, wait_until
from test_journeys import open_more

COLOURS = ["status", "type", "orbit", "owner", "operator", "constellation", "system"]
TOOLS_BOX = "JSON.stringify(document.querySelector('.sattrack-tabtools').getBoundingClientRect())"


def rotated(start):
    """COLOURS starting from COLOURS[start % 7]: the colouring a size loads fresh first, the rest switched in the page."""
    i = start % len(COLOURS)
    return COLOURS[i:] + COLOURS[:i]


def switch_colour(pg, colour):
    """Choose a colouring in the page as a visitor does (the rail's Colour button, then the choice), then close the
    drawer again (Esc: on a landscape phone the sheet covers the rail's buttons), so the layout is the tracker's with
    the new key."""
    choose_colour(pg, colour)
    pg.keyboard.press("Escape")
    expect(pg.locator("#panel-pane-colour")).to_be_hidden()
    expect(pg.locator("#sattrack-key")).to_be_visible()


def open_coloured(pg, url, colour):
    pg.goto(url + f"/sat_visualisation?colour={colour}", wait_until="domcontentloaded")
    wait_until(pg, "() => !!(window.sattrackViewer && (window.sattrackViewer.ready || window.sattrackViewer.error))")
    assert pg.evaluate("window.sattrackViewer.error") is None
    wait_until(pg, f"() => window.sattrackViewer.legend && window.sattrackViewer.legend.mode === '{colour}'")
    expect(pg.locator("#sattrack-key")).to_be_visible()
    settle(pg, TOOLS_BOX, timeout_ms=1000)   # was a fixed 200 ms


def assert_tools_clear(pg, touch=False):
    open_more(pg, tap=touch)   # zoom and Reset view sit under More in the slim column (tracker pick B, D-121)
    tools = pg.locator(".sattrack-tabtools")
    assert pg.evaluate("document.querySelector('.sattrack-tabtools').closest('#sat-viz-tabs') !== null")   # in the tabs' row
    box, globe = tools.bounding_box(), pg.locator("#globe").bounding_box()
    # in the globe's top right corner: the slim column starts there and the tools sit in it, under the views (D-121)
    col = pg.locator("#sat-viz-tabs").bounding_box()
    assert col["y"] <= globe["y"] + 70 and col["x"] + col["width"] >= globe["x"] + globe["width"] - 30, (col, globe)
    assert col["y"] <= box["y"] and box["y"] + box["height"] <= col["y"] + col["height"] + 0.5, (box, col)
    assert box["x"] + box["width"] >= globe["x"] + globe["width"] - 30, (box, globe)
    for other in ("#sattrack-key", "#sattrack-show", "#sattrack-timebar"):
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
    open_more(pg)
    pg.locator("#sattrack-zoom-in").click()
    wait_until(pg, f"() => window.sattrackViewer.cameraHeight() < {before} * 0.9")


LAPTOP_HEIGHTS = [900, 768]     # 768: the owner's report, the key reached the middle of the globe
PHONE_WIDTHS = [360]            # 390: on test_floating_no_overlap.py's colour-key load (14 Dec 2026)


def show_colouring(pg, url, i, colour):
    """The i-th colouring of a size: the first loaded fresh with ?colour=, the others switched in the page."""
    if i == 0:
        open_coloured(pg, url, colour)
    else:
        switch_colour(pg, colour)
        settle(pg, TOOLS_BOX, timeout_ms=1000)


@pytest.mark.parametrize("height", LAPTOP_HEIGHTS)
def test_on_a_laptop_the_map_tools_sit_in_the_corner_clear_of_the_key(page, viewer_url, height, subtests):
    page.set_viewport_size({"width": 1366, "height": height})
    home = None
    # each size starts from a different colouring, after those test_floating_no_overlap.py loads fresh
    for i, colour in enumerate(rotated(5 + LAPTOP_HEIGHTS.index(height))):
        with subtests.test(colour=colour, loaded="fresh" if i == 0 else "switched in the page"):
            show_colouring(page, viewer_url, i, colour)
            if home is None:
                home = page.evaluate("window.sattrackViewer.cameraHeight()")
            assert_tools_clear(page)
            if i == 0:
                zoom_in_works(page)
            # full screen (D-055): the tabs' row stays, the tools with it
            page.locator("#sattrack-fullscreen").click()
            wait_until(page, "() => window.sattrackViewer.fullWindow === true")
            settle(page, TOOLS_BOX, timeout_ms=1000)   # was a fixed 500 ms
            assert_tools_clear(page)
            if i == 0:
                zoom_in_works(page)
            if page.locator("#sattrack-more").get_attribute("aria-expanded") == "true":
                page.keyboard.press("Escape")   # Esc closes the open More first (D-121), then leaves full screen
                expect(page.locator("#sattrack-more")).to_have_attribute("aria-expanded", "false")
            page.keyboard.press("Escape")
            wait_until(page, "() => window.sattrackViewer.fullWindow === false")
            if i == 0:
                # back to the whole Earth, as a fresh load starts, before the next colourings
                open_more(page)
                page.locator("#sattrack-reset-view").click()
                wait_until(page, f"() => window.sattrackViewer.cameraHeight() >= {home} * 0.98")
    assert page.errors == []


@pytest.mark.parametrize("width", PHONE_WIDTHS)
def test_on_a_phone_the_map_tools_sit_in_the_corner_clear_of_the_key(browser, viewer_url, width, subtests):
    context, pg = phone(browser)
    try:
        pg.set_viewport_size({"width": width, "height": 844})
        for i, colour in enumerate(rotated(PHONE_WIDTHS.index(width))):
            with subtests.test(colour=colour, loaded="fresh" if i == 0 else "switched in the page"):
                show_colouring(pg, viewer_url, i, colour)
                assert_tools_clear(pg, touch=True)
                pg.locator("#sattrack-fullscreen").tap()
                wait_until(pg, "() => window.sattrackViewer.fullWindow === true")
                settle(pg, TOOLS_BOX, timeout_ms=1000)   # was a fixed 500 ms
                assert_tools_clear(pg, touch=True)
                pg.locator("#sattrack-fullscreen").tap()
                wait_until(pg, "() => window.sattrackViewer.fullWindow === false")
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
        settle(pg, "JSON.stringify(document.getElementById('sattrack-timebar').getBoundingClientRect())", timeout_ms=1000)
        vp = pg.viewport_size
        # Sources stays one tap away in full screen (the (i) in the strip, round 12), and its sheet opens from the bottom
        open_more(pg, tap=True)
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
