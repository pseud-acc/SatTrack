"""Keyboard and screen reader basics, as the browser draws them: the tracker's heading and what its picture is called
(and the bar's update time going in full screen and coming back); the Passes map's zoom button; and the search
suggestions going when the focus moves on.

On every page of the site: one main part (never two while it loads), one heading in it, "Skip to content" as Tab's first
stop and the bar's press areas of 24 px or more are the site sweep's (tests/e2e/test_site_sweep.py, since 31 Dec 2026,
D-145: three tests here until then, on the menus' pages only).

These check the page's structure. They are no substitute for trying it with a screen reader."""
import re

import pytest
from playwright.sync_api import expect

from test_journeys import wait_for_globe
from test_viewer import check_security, open_viewer

TIMEOUT = 30_000


@pytest.mark.parametrize("width,height", [(1366, 768), (768, 1024), (390, 844), (320, 640), (740, 360)])
def test_the_trackers_heading_is_on_screen_and_clear_of_the_globe(browser, base_url, width, height):
    context = browser.new_context(viewport={"width": width, "height": height}, has_touch=width < 768, is_mobile=width < 768)
    pg = context.new_page()
    try:
        pg.goto(base_url + "/sat_visualisation")
        heading = pg.locator("#tracker-title")
        expect(heading).to_be_visible(timeout=TIMEOUT)
        expect(heading).to_have_text("Live satellite tracker")
        bar, title, globe = (pg.locator(s).bounding_box() for s in (".st-topbar", "#tracker-title", "#globe"))
        assert title["y"] >= bar["y"] + bar["height"] - 1 and title["y"] + title["height"] <= globe["y"] + 0.5
        assert title["height"] <= 28
        tabs = pg.locator(".st-nav").bounding_box()
        assert globe["y"] + globe["height"] <= (tabs["y"] if tabs["y"] > height / 2 else height) + 0.5   # the view still fits the window
    finally:
        context.close()


def test_the_globe_and_the_flat_map_say_what_they_are(page, viewer_url):
    open_viewer(page, viewer_url)
    wait_for_globe(page)
    canvas = page.locator("#globe canvas")
    expect(canvas).to_have_role("img")
    expect(canvas).to_have_accessible_name(re.compile("^Globe of the Earth with a dot for each satellite"))
    page.locator(".st-viz-tabs .st-tab-flat").click()
    expect(canvas).to_have_accessible_name(re.compile("^Flat map of the world"), timeout=TIMEOUT)
    # full screen: the line goes to the globe, the page keeps its name; the bar's update time is covered and comes
    # back (min2-stamp=B, accepted by the owner; from test_top_bar.py, 31 Dec 2026)
    fresh_on_top = """() => { const r = document.getElementById('nav-freshness').getBoundingClientRect();
      const hit = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
      return !!hit && document.getElementById('nav-freshness').contains(hit); }"""
    expect(page.locator("#nav-freshness")).to_be_visible()
    assert page.evaluate(fresh_on_top), "the update time is not on top of the bar"
    page.locator("#sattrack-fullscreen").click()
    expect(page.locator("body")).to_have_class(re.compile("st-fullwindow"))
    page.wait_for_function(f"() => !({fresh_on_top})()")
    assert page.locator("#globe").bounding_box()["y"] == 0
    assert page.evaluate("document.getElementById('tracker-title').getBoundingClientRect().height") <= 1
    expect(page.get_by_role("heading", level=1)).to_have_text("Live satellite tracker")
    page.locator("#sattrack-fullscreen").click()
    expect(page.locator("body.st-fullwindow")).to_have_count(0)
    page.wait_for_function(fresh_on_top)   # the update time is back
    check_security(page)
    assert page.errors == []


def test_the_passes_maps_resting_zoom_button_can_be_read(page, base_url):
    page.goto(base_url + "/passes")
    expect(page.locator("#p-zoom-out")).to_be_disabled(timeout=TIMEOUT)
    ink, paper = page.evaluate("""() => { const e = document.querySelector('#p-zoom-out'); let b = e; const c = x => getComputedStyle(x).backgroundColor;
        while (/, 0\\)$/.test(c(b))) b = b.parentElement;
        return [getComputedStyle(e).color, c(b)].map(s => s.match(/[\\d.]+/g).slice(0, 3).map(Number)); }""")

    def light(rgb):
        r, g, b = ((v / 255) / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in rgb)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    assert (light(ink) + 0.05) / (light(paper) + 0.05) >= 4.5


@pytest.mark.parametrize("width", [1366, 390])
def test_search_suggestions_go_and_stay_gone_when_the_focus_moves_on(browser, base_url, width):
    context = browser.new_context(viewport={"width": width, "height": 844}, has_touch=width < 768, is_mobile=width < 768)
    pg = context.new_page()
    try:
        held = []   # the satellite list, let through only after the focus has moved on: it must not open the suggestions again
        pg.route("**/data/search.json", lambda route: held.append(route))
        pg.goto(base_url + "/")
        box, found = pg.locator("#home-search-input"), pg.locator("#home-search-list")
        for key in ("Tab", "Shift+Tab"):
            box.focus()
            expect(found).to_be_visible(timeout=TIMEOUT)
            pg.keyboard.press(key)
            expect(found).to_be_hidden()
            expect(box).to_have_attribute("aria-expanded", "false")
        with pg.expect_response("**/data/search.json"):
            held.pop().continue_()
        pg.wait_for_timeout(500)
        expect(found).to_be_hidden()
        expect(box).to_have_attribute("aria-expanded", "false")
        # a press on a suggestion still works: it opens the page, and isn't taken for leaving the box
        box.focus()
        row = found.locator(".st-search-row", has_text="Space stations")
        (row.tap if width < 768 else row.click)()
        pg.wait_for_url("**/sat_visualisation?stations=1")
    finally:
        context.close()
