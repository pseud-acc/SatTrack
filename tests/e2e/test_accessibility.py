"""Keyboard and screen reader basics, as the browser draws them: on every page the menus lead to, one main part, one
heading in it and "Skip to content" as Tab's first stop; the tracker's heading and what its picture is called; the bar's
press areas; the Passes map's zoom button; and the search suggestions going when the focus moves on.

These check the page's structure. They are no substitute for trying it with a screen reader."""
import re

import pytest
from playwright.sync_api import expect

from test_journeys import wait_for_globe
from test_viewer import check_security, open_viewer

TIMEOUT = 30_000
# one main part, in place and drawn, with its heading (the page's words while it loads have gone)
READY = """() => { const m = document.querySelectorAll('main, [role=main]'), h = m.length === 1 && m[0].querySelector('h1');
  return !document.getElementById('st-intro') && !!h && h.checkVisibility() && h.textContent.trim().length > 0; }"""


def menu_pages(page):
    """The addresses of this site the bar's menus and the footer link to, read from the page itself."""
    return page.evaluate("""() => [...new Set([...document.querySelectorAll('.st-topbar a[href], #app-footer a[href]')]
        .map(a => a.getAttribute('href')).filter(h => h.startsWith('/')))]""")


def test_every_menu_page_has_one_main_part_a_heading_and_a_skip_link_first(page, base_url):
    page.goto(base_url + "/")
    expect(page.locator("#app-footer")).to_be_visible(timeout=TIMEOUT)
    paths = menu_pages(page)
    assert {"/", "/sat_visualisation", "/passes", "/launches", "/fleets", "/in-orbit", "/data", "/about"} <= set(paths)
    for path in paths:
        if "#" in path:   # Tracker's list has several satellites of the one page (D-154): without this only the part after the # changes, and nothing loads
            page.goto("about:blank")
        page.goto(base_url + path)
        page.wait_for_function(READY, timeout=TIMEOUT)
        assert page.evaluate("document.querySelectorAll('h1').length") == 1, path
        link = page.locator(".st-skip")
        assert link.bounding_box()["y"] + link.bounding_box()["height"] <= 0, path   # off the screen until it has the focus
        page.keyboard.press("Tab")
        expect(link).to_be_focused()
        box = link.bounding_box()
        assert box["x"] >= 0 and box["y"] >= 0 and box["height"] >= 24, (path, box)
        before = page.url
        page.keyboard.press("Enter")
        assert page.evaluate("document.activeElement.matches('main')"), path
        assert page.url == before, path   # the address, and what it holds after the #, is left alone
        page.keyboard.press("Tab")
        assert page.evaluate("!document.activeElement.closest('.st-topbar') && document.activeElement !== document.body"), path
    assert page.errors == []


def test_there_are_never_two_main_parts_while_a_page_loads(page, base_url):
    page.add_init_script("""window.__most = 0; (function look() { const n = [...document.querySelectorAll('main')]
        .filter(m => m.getAttribute('role') !== 'none').length; window.__most = Math.max(window.__most, n); requestAnimationFrame(look); })();""")   # at every frame drawn
    for path in ("/", "/passes", "/in-orbit", "/in-orbit/growth", "/in-orbit/close-passes"):
        page.goto(base_url + path)
        page.wait_for_function(READY, timeout=TIMEOUT)
        assert page.evaluate("window.__most") == 1, path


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
    # full screen: the line goes to the globe, the page keeps its name
    page.locator("#sattrack-fullscreen").click()
    expect(page.locator("body")).to_have_class(re.compile("st-fullwindow"))
    assert page.locator("#globe").bounding_box()["y"] == 0
    assert page.evaluate("document.getElementById('tracker-title').getBoundingClientRect().height") <= 1
    expect(page.get_by_role("heading", level=1)).to_have_text("Live satellite tracker")
    check_security(page)
    assert page.errors == []


@pytest.mark.parametrize("path", ["/", "/sat_visualisation", "/fleets"])
@pytest.mark.parametrize("width", [1366, 1024, 768])   # 1024 px: all seven labels at their closest
def test_the_bars_arrows_and_name_are_24_px_or_more_and_cover_nothing(browser, base_url, path, width):
    context = browser.new_context(viewport={"width": width, "height": 800})
    pg = context.new_page()
    try:
        pg.goto(base_url + path)
        expect(pg.locator("#nav-data-more")).to_be_visible(timeout=TIMEOUT)
        found = pg.evaluate("""() => [...document.querySelectorAll('.st-nav-more, #nav-home')].filter(e => e.getClientRects().length).map(e => { const r = e.getBoundingClientRect();
            const next = e.closest('.nav-item') && e.closest('.nav-item').nextElementSibling;
            return {id: e.id, w: r.width, h: r.height, gap: next && next.getClientRects().length ? next.getBoundingClientRect().left - r.right : 99}; })""")
        assert len(found) == (8 if width >= 1024 else 7)   # the brand and each list's arrow; What satellites do is in More below 1024 px (D-147)
        for b in found:
            assert b["w"] >= 24 and b["h"] >= 24 and b["gap"] >= 0, b
    finally:
        context.close()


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
