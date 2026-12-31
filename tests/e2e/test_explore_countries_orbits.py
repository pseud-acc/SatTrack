"""E2E: Explore > Countries and Explore > Orbits, the Now tabs (D-109, the owner's picks of 22 Dec 2026), in headless
Chromium on the sample.

  1. Countries: the four maps draw, a country shows its figure on hover, "What each owner has in orbit" shows ten rows
     and "Show all" opens the rest (a control that works).
  2. Orbits: each band's grouped bars show its figures on hover and the row opens that band in the tracker; the Earth
     drawing's labels on the right stay clear of the geostationary arc and no two labels touch, on a laptop and on a
     phone, where no drawing's text is smaller than 12 px.
"""
import pytest
from playwright.sync_api import expect

TIMEOUT = 60_000

# The drawing's right-hand text, measured in the page: how far each line ends short of the arc at its own top and
# bottom (viewBox units), and every pair of text boxes that overlap.
DRAWING_CHECK = """() => {
  const svg = [...document.querySelectorAll('svg.x-orbit')].find(s => s.getBoundingClientRect().width > 0);
  const ring = svg.querySelector('.x-ring'), cy = +ring.getAttribute('cy'), r = +ring.getAttribute('r');
  const clear = [...svg.querySelectorAll('text[text-anchor=end]')].map(t => { const b = t.getBBox();
    return Math.min(...[b.y, b.y + b.height].map(y => Math.sqrt(r * r - (y - cy) ** 2))) - (b.x + b.width); });
  const boxes = [...svg.querySelectorAll('text')].filter(t => t.textContent).map(t => [t.textContent, t.getBBox()]);
  const touching = [];
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) { const a = boxes[i][1], b = boxes[j][1];
    if (a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height) touching.push([boxes[i][0], boxes[j][0]]); }
  const scale = svg.getScreenCTM().a;
  const smallest = Math.min(...[...document.querySelectorAll('svg.x-chart')].filter(s => s.getBoundingClientRect().width > 0)
    .flatMap(s => [...s.querySelectorAll('text')].filter(t => t.textContent).map(t => parseFloat(getComputedStyle(t).fontSize) * s.getScreenCTM().a)));
  return {clear, touching, smallest, scale};
}"""


def tip_text(page):
    return page.locator("#st-x-tip").inner_text()


def test_countries_four_maps_hover_and_show_all(page, base_url):
    page.goto(base_url + "/in-orbit/countries", wait_until="domcontentloaded")
    maps = page.locator("svg.x-kmap")
    expect(maps).to_have_count(4, timeout=TIMEOUT)
    for k in "wird":
        expect(page.locator(f"#kmap-{k} svg.x-kmap")).to_be_visible()
    # the darkest country on the working-satellites map: a point the pointer really reaches on it, then its figure
    point = page.evaluate("""() => {
      const el = document.querySelector("#kmap-w use.x-cm[fill-opacity='1.0']");
      el.scrollIntoView({block: 'center'});
      const c = el.getBoundingClientRect();
      for (let i = 1; i < 40; i++) for (let j = 1; j < 40; j++) {
        const x = c.left + c.width * i / 40, y = c.top + c.height * j / 40;
        if (document.elementFromPoint(x, y) === el) return [x, y, el.getAttribute('data-tip')];
      }
      return null; }""")
    assert point, "no visible point on the darkest country"
    x, y, tip = point
    page.mouse.move(x, y)
    name = tip.split("|")[0]
    assert tip_text(page).startswith(name) and "working satellites" in tip_text(page)
    rows = page.locator("#countries-owners .x-sqrow:visible")
    expect(rows).to_have_count(10)
    rows.first.hover()
    expect(page.locator("#st-x-tip")).to_contain_text("in all")
    more = page.locator("#owners-all > summary")
    expect(more).to_contain_text("Show all")
    more.click()
    assert rows.count() > 10
    expect(more).to_contain_text("Show the top 10 only")
    more.click()
    expect(rows).to_have_count(10)
    assert page.errors == []


def test_orbits_grouped_bars_hover_and_open_the_band(page, base_url):
    page.goto(base_url + "/in-orbit/orbits", wait_until="domcontentloaded")
    rows = page.locator(".x-grow")
    expect(rows).to_have_count(5, timeout=TIMEOUT)
    rows.first.hover()
    expect(page.locator("#st-x-tip")).to_contain_text("Low Earth orbit")
    expect(page.locator("#st-x-tip")).to_contain_text("working satellites")
    page.locator(".x-altc.x-wide .x-hit").nth(30).hover()
    expect(page.locator("#st-x-tip")).to_contain_text("km")
    rows.nth(3).click()
    expect(page).to_have_url(base_url + "/sat_visualisation?orbit=GEO&status=All&types=all", timeout=TIMEOUT)
    assert page.errors == []


@pytest.mark.parametrize("width", [1280, 390])
def test_orbits_drawing_labels_clear_the_arc(browser, base_url, width):
    phone = width < 500
    context = browser.new_context(viewport={"width": width, "height": 900}, is_mobile=phone, has_touch=phone)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base_url + "/in-orbit/orbits", wait_until="domcontentloaded")
        expect(pg.locator("svg.x-orbit:visible")).to_have_count(1, timeout=TIMEOUT)
        got = pg.evaluate(DRAWING_CHECK)
        assert len(got["clear"]) == 4 and min(got["clear"]) >= 8, got
        assert got["touching"] == [], got
        assert got["smallest"] >= 12 - 0.5 or not phone, got   # the site's smallest text on a phone (D-109)
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
        pg.goto(base_url + "/in-orbit/countries", wait_until="domcontentloaded")
        expect(pg.locator("svg.x-kmap")).to_have_count(4, timeout=TIMEOUT)
        columns = pg.locator(".x-mm4").evaluate("e => getComputedStyle(e).gridTemplateColumns.split(' ').length")
        assert columns == (1 if phone else 2)   # one map per row on a phone
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
        assert errors == []
    finally:
        context.close()
