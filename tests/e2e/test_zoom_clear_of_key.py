"""E2E: the globe's zoom buttons keep clear of the colour key (owner, 5 Dec 2026: the key covered + and - when
coloured by system), in headless Chromium on the sample.

- For every colouring (?colour=<v> links), on a laptop (1366 x 900 and x 768), on a 390 x 844 phone and in full
  screen, the zoom stack sits directly under the status box, top left, and its box meets neither the key, the status
  box nor the time bar; nothing is drawn over either button.
- The buttons still zoom where they now sit, and stay finger-sized on a phone.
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


def assert_zoom_clear(pg):
    zoom = pg.locator(".sattrack-viewer-zoom").bounding_box()
    status = pg.locator(".sattrack-viewer-panel").bounding_box()
    for sel in ("#sattrack-key", ".sattrack-viewer-panel", "#sattrack-timebar"):
        assert not boxes_overlap(zoom, pg.locator(sel).bounding_box()), sel
    assert 0 <= zoom["y"] - (status["y"] + status["height"]) <= 12          # directly under the status box
    assert abs(zoom["x"] - status["x"]) <= 1                                # on its left edge
    # nothing else is drawn over the buttons: the topmost element at each one's centre is the button itself
    for sel in ("#sattrack-zoom-in", "#sattrack-zoom-out"):
        b = pg.locator(sel).bounding_box()
        top = pg.evaluate("([x, y]) => document.elementFromPoint(x, y).id",
                          [b["x"] + b["width"] / 2, b["y"] + b["height"] / 2])
        assert top == sel[1:], (sel, top)


def zoom_in_works(pg, tap=False):
    before = pg.evaluate("window.sattrackViewer.cameraHeight()")
    button = pg.locator("#sattrack-zoom-in")
    button.tap() if tap else button.click()
    wait_until(pg, f"() => window.sattrackViewer.cameraHeight() < {before} * 0.9")


@pytest.mark.parametrize("colour", COLOURS)
@pytest.mark.parametrize("height", [900, 768])      # 768: the owner's report, the key reached the middle of the globe
def test_on_a_laptop_the_zoom_buttons_keep_clear_of_the_key(page, viewer_url, colour, height):
    page.set_viewport_size({"width": 1366, "height": height})
    open_coloured(page, viewer_url, colour)
    assert_zoom_clear(page)
    # full screen (D-055): the same, with the filter drawer closed
    page.locator("#sattrack-fullscreen").click()
    wait_until(page, "() => window.sattrackViewer.fullWindow === true")
    page.wait_for_timeout(500)
    assert_zoom_clear(page)
    zoom_in_works(page)
    page.keyboard.press("Escape")
    wait_until(page, "() => window.sattrackViewer.fullWindow === false")
    assert page.errors == []


@pytest.mark.parametrize("colour", COLOURS)
def test_on_a_phone_the_zoom_buttons_keep_clear_of_the_key(browser, viewer_url, colour):
    context, pg = phone(browser)
    try:
        open_coloured(pg, viewer_url, colour)
        assert_zoom_clear(pg)
        for sel in ("#sattrack-zoom-in", "#sattrack-zoom-out"):
            b = pg.locator(sel).bounding_box()
            assert b["width"] >= 36 and b["height"] >= 36, sel             # as before the move
        zoom_in_works(pg, tap=True)
        pg.locator("#sattrack-fullscreen").tap()
        wait_until(pg, "() => window.sattrackViewer.fullWindow === true")
        pg.wait_for_timeout(500)
        assert_zoom_clear(pg)
        assert pg.errors == []
    finally:
        context.close()
