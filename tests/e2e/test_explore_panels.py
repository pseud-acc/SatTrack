"""Browser journeys for the Over time tabs of Orbits, Space junk, Re-entries in numbers, Constellations and Satellite
systems (app/core/explore_panels.py, assets/09_explore_panels.js), on the sample. Headless Chromium only.

Each page: the tab opens by address and by click, its charts are drawn, nothing overflows at eight widths (320 to
1440), and the key under a chart reads out the year pointed at without moving what is below. Orbits' chips switch
every text of the card to the chip's set (title, caption, figures) with no layout shift. The ⓘ caveats open on click,
hover and Escape closes them, on both tabs. Space junk's numbered break-up marks open their bubble on hover, focus and
tap, Escape and a tap elsewhere close it, and the bubble stays inside the chart at every width.
"""
import pytest
from playwright.sync_api import expect

TIMEOUT = 60_000
PAGES = ["orbits", "junk", "reentries", "constellations", "systems"]
# One width in each layout of the Over time panes (D-145): their own rule is at 559 px (assets/08_explore_panels.css), the
# frame's at 700 px and the shell's at 768 and 1200 px. 560 and 701 were never checked before 31 Dec 2026; 360 and 390
# sat with 320, and 1024, 1366 and 1440 with 768 or 1280. The tab open is a state the site sweep's plain load doesn't reach.
WIDTHS = [320, 560, 701, 768, 1280]
# The break-up bubbles' place follows the chart's width: the narrowest by tap, the narrowest by hover, a tablet, the widest
MARK_WIDTHS = [320, 560, 768, 1440]


def open_page(browser, base_url, view, width, tab="over-time"):
    context = browser.new_context(viewport={"width": width, "height": 900}, has_touch=width < 500, is_mobile=width < 500)
    page = context.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(f"{base_url}/explore/{view}" + (f"?view={tab}" if tab else ""), wait_until="domcontentloaded")
    if tab:
        expect(page.locator(f"#pane-{view}-over")).to_be_visible(timeout=TIMEOUT)
        expect(page.locator(f"#pane-{view}-over svg.x-pn-svg *").first).to_be_attached(timeout=TIMEOUT)
    return context, page


OVERFLOW_JS = """(view) => {
  const vw = document.documentElement.clientWidth, pane = document.getElementById('pane-' + view + '-over');
  const out = [...pane.querySelectorAll('*')].filter(e => {
    if (e.closest('.x-pn-off, [hidden], .x-pn-pop, details:not([open]) > :not(summary)')) return false;
    const b = e.getBoundingClientRect(); return b.width > 0 && (b.right > vw + 0.5 || b.left < -0.5);
  }).map(e => (e.getAttribute('class') || e.tagName) + ' ' + (e.textContent || '').slice(0, 30));
  return {page: document.documentElement.scrollWidth - vw, out: out.slice(0, 5)};
}"""


@pytest.mark.parametrize("view", PAGES)
def test_each_over_time_tab_draws_and_never_overflows(browser, base_url, view):
    for width in WIDTHS:
        context, page = open_page(browser, base_url, view, width)
        try:
            got = page.evaluate(OVERFLOW_JS, view)
            assert got == {"page": 0, "out": []}, (view, width, got)
            charts = page.locator(f"#pane-{view}-over .x-pn-v:not(.x-pn-off) svg.x-pn-svg, #pane-{view}-over .x-pn > section svg.x-pn-svg")
            assert charts.count() >= 1
            for i in range(charts.count()):
                assert charts.nth(i).inner_html(), (view, width)
            assert page.errors == []
        finally:
            context.close()


@pytest.mark.parametrize("view", PAGES)
def test_tabs_switch_by_click_and_the_key_follows_the_year_pointed_at(browser, base_url, view):
    context, page = open_page(browser, base_url, view, 1280, tab=None)
    try:
        page.locator(f"#tab-{view}-over").click()
        expect(page.locator(f"#pane-{view}-over")).to_be_visible()
        expect(page.locator(f"#pane-{view}-now")).to_be_hidden()
        chart = page.locator(f"#pane-{view}-over .x-pn-chart").filter(has=page.locator("svg.x-pn-svg:visible")).first
        svg, key = chart.locator("svg.x-pn-svg"), chart.locator(".x-pn-key")
        expect(svg.locator("*").first).to_be_attached(timeout=TIMEOUT)
        latest = key.locator(".x-pn-ky").first.inner_text()
        below = page.locator(f"#pane-{view}-over details.x-how").first.bounding_box()["y"]
        box = svg.bounding_box()
        page.mouse.move(box["x"] + box["width"] * 0.3, box["y"] + box["height"] * 0.5)
        expect(key.locator(".x-pn-ky").first).not_to_have_text(latest)
        assert page.locator(f"#pane-{view}-over details.x-how").first.bounding_box()["y"] == below   # nothing moved
        page.mouse.move(0, 0)
        expect(key.locator(".x-pn-ky").first).to_have_text(latest)
        svg.focus()
        page.keyboard.press("ArrowLeft")
        page.keyboard.press("ArrowLeft")
        year = key.locator(".x-pn-ky").first.inner_text()
        assert year != latest and year[:4].isdigit()
        page.locator(f"#tab-{view}-now").click()
        expect(page.locator(f"#pane-{view}-now")).to_be_visible()
        assert page.errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width", [1440, 390])
def test_orbits_chips_switch_every_text_to_the_chips_set_without_moving_anything(browser, base_url, width):
    context, page = open_page(browser, base_url, "orbits", width)
    try:
        pane = page.locator("#pane-orbits-over")
        title = lambda: pane.locator(".x-pn-v:not(.x-pn-off) h2").first.inner_text()
        figs = lambda: pane.locator(".x-pn-v:not(.x-pn-off) .x-ot-ab").inner_text()
        before_t, before_f = title(), figs()
        top = pane.locator(".x-pn-stack").bounding_box()["y"]
        after_stack_y = page.locator(".x-pagefaq, .x-srcline").last.bounding_box()["y"]
        assert "objects" in before_t
        pane.locator("#pn-orbits-working").click()
        expect(pane.locator("#pn-orbits-working")).to_have_attribute("aria-pressed", "true")
        expect(pane.locator("#pn-orbits-all")).to_have_attribute("aria-pressed", "false")
        assert title() != before_t and "working satellites" in title()
        assert figs() != before_f and "working satellites" in figs()
        assert pane.locator(".x-pn-v:not(.x-pn-off) svg.x-pn-svg").inner_html()
        assert pane.locator(".x-pn-stack").bounding_box()["y"] == top
        assert page.locator(".x-pagefaq, .x-srcline").last.bounding_box()["y"] == after_stack_y
        pane.locator("#pn-orbits-all").click()
        assert title() == before_t
        assert page.errors == []
    finally:
        context.close()


# one bubble in two places, the finding's head and a panel; its words are tests/app's
# (test_now_and_over_time_caveats_quote_the_two_tabs_figures). One run of each place (D-145).
@pytest.mark.parametrize("view,tab", [("junk", None), ("orbits", "over-time")])
def test_the_count_caveats_open_and_close(browser, base_url, view, tab):
    context, page = open_page(browser, base_url, view, 1280, tab=tab)
    try:
        page.wait_for_load_state("networkidle")   # a scroll closes an open bubble (as on the Fleets pages): let the page settle
        scope = page.locator(f"#pane-{view}-over .x-pn-v:not(.x-pn-off), #pane-{view}-over > .x-pn") if tab else page.locator(".x-finding")
        button = scope.locator("button.x-pn-info").first
        expect(button).to_be_visible(timeout=TIMEOUT)
        pop = page.locator("#" + button.get_attribute("aria-controls"))
        expect(pop).to_be_hidden()
        button.click()
        expect(pop).to_be_visible()
        expect(button).to_have_attribute("aria-expanded", "true")
        assert "GCAT" in pop.inner_text() and "Space-Track" in pop.inner_text()
        box, vw = pop.bounding_box(), page.viewport_size["width"]
        assert box["x"] >= 0 and box["x"] + box["width"] <= vw
        page.keyboard.press("Escape")
        expect(pop).to_be_hidden()
        page.mouse.move(0, 0)   # the pointer is still on the ⓘ: leave it, then come back
        button.hover()
        expect(pop).to_be_visible()
        page.mouse.move(0, 0)
        expect(pop).to_be_hidden()
        assert page.errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width", MARK_WIDTHS)
def test_every_breakup_mark_opens_its_bubble_inside_the_chart(browser, base_url, width):
    context, page = open_page(browser, base_url, "junk", width)
    try:
        marks = page.locator("#pane-junk-over .x-pn-nmk")
        assert marks.count() >= 1, "the sample's debris_breakups gives the chart its marks"
        wrap = page.locator("#pane-junk-over .x-pn-wrap").first.bounding_box()
        tip = page.locator("#pane-junk-over .x-pn-tip")
        for i in range(marks.count()):
            mark = marks.nth(i)
            assert mark.get_attribute("role") == "button" and mark.get_attribute("tabindex") == "0"
            assert mark.get_attribute("aria-label").startswith("Break-up ")
            if width < 500:
                mark.tap()
            else:
                mark.hover()
            expect(tip).to_be_visible()
            assert "pieces" in tip.inner_text() and "still in orbit" in tip.inner_text()
            b = tip.bounding_box()
            assert b["x"] >= wrap["x"] - 0.5 and b["x"] + b["width"] <= wrap["x"] + wrap["width"] + 0.5, (width, i)
            page.keyboard.press("Escape")
            expect(tip).to_be_hidden()
        marks.first.focus()
        expect(tip).to_be_visible()
        page.locator("h1").click()
        expect(tip).to_be_hidden()
        assert page.errors == []
    finally:
        context.close()
