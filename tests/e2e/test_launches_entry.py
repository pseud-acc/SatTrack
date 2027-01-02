"""E2E: Launches' own page (/launches, D-147), on the sample with the launches' clock frozen (tests/e2e/serve.py).

Only what a browser can answer; its words, figures, links and addresses are in tests/app/test_launches_entry.py.
- It fits: nothing runs off the screen or out of its box with the longest heading the countdown can show and a long mission
  name, at 320 px, each side of where the page's padding changes (700 | 701 px) and of where its rows go from one column to
  two (731 | 732 px), and on a laptop.
- The heading keeps counting without a reload, and stops at zero (the script it shares with the front page).
- A press on the bar's label, a phone's tab or a Launches page's crumb loads it in full from a Dash page, and its rows lead on.
Runs headless (conftest), offline.
"""
import re

import pytest
from playwright.sync_api import expect

TIMEOUT = 60_000
# (width, height, columns of rows)
SIZES = [(1366, 768, 2), (732, 900, 2), (731, 900, 1), (701, 900, 1), (700, 900, 2), (320, 568, 1)]
LONGEST = "The next rocket is due in about 29 days 23 h"
# what runs off the screen or out of its own box, and whether any two rows overlap
FIT = """() => { const bad = [];
  for (const e of document.querySelectorAll('#page-launches, #page-launches *')) { const r = e.getBoundingClientRect();
    if (r.width && (r.right > innerWidth + 0.5 || r.left < -0.5 || e.scrollWidth > e.clientWidth + 1)) bad.push(e.id || e.className.baseVal || e.className || e.tagName); }
  const rows = [...document.querySelectorAll('#le-rows .x-lrow')].map(e => e.getBoundingClientRect());
  rows.forEach((a, i) => rows.slice(i + 1).forEach((b) => { if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5) bad.push('rows overlap'); }));
  return { bad, page: document.documentElement.scrollWidth - innerWidth, columns: new Set(rows.map(r => Math.round(r.left))).size }; }"""


def open_entry(browser, url, width, height):
    phone = width < 500
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)
    pg = context.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.goto(url + "/launches", wait_until="domcontentloaded")
    expect(pg.locator("html[data-launches-counting]")).to_be_attached(timeout=TIMEOUT)   # the countdown is running
    pg.evaluate("document.fonts.ready")
    return context, pg


@pytest.mark.parametrize("width,height,columns", SIZES)
def test_the_page_fits_with_the_longest_words(browser, base_url, width, height, columns):
    context, pg = open_entry(browser, base_url, width, height)
    try:
        got = pg.evaluate(FIT)
        assert got == {"bad": [], "page": 0, "columns": columns}, (width, got)
        # the longest the heading can be (29 days is the furthest ahead; "about" for a time known to the hour), a mission with a
        # long name that has no space to break at, and the button's longest words
        pg.evaluate("""() => { const h = document.getElementById('le-next-title');
            h.dataset.net = new Date(Date.now() + 29 * 86400000 + 23.5 * 3600000).toISOString(); h.dataset.lead = 'The next rocket is due in about '; h.dataset.about = '1';
            document.getElementById('le-next-said').textContent = 'Long March 2D/YZ-3 is due to lift off from Jiuquan Satellite Launch Center in the People’s Republic of China at about 23:59 UTC on 30 September, carrying ' + 'Kosmos-2553-Neitron-Experimental'.repeat(3) + '. The date isn’t confirmed yet, so check back.';
            document.getElementById('le-next-go').textContent = 'See all 199 launches in the next 30 days'; }""")
        expect(pg.locator("#le-next-title")).to_have_text(LONGEST)
        got = pg.evaluate(FIT)
        assert got == {"bad": [], "page": 0, "columns": columns}, (width, got)
        assert pg.errors == []
    finally:
        context.close()


def test_the_heading_keeps_counting_and_stops_at_zero(browser, base_url):
    context, pg = open_entry(browser, base_url, 1366, 768)
    try:
        heading = pg.locator("#le-next-title")
        move = "ms => { document.getElementById('le-next-title').dataset.net = new Date(Date.now() + ms).toISOString(); }"
        pg.evaluate("document.getElementById('le-next-title').dataset.about = '0'")
        pg.evaluate(move, 12 * 60_000 + 30_000)
        expect(heading).to_have_text(re.compile(r" in 12 min \d+ s$"))
        first = heading.inner_text()
        expect(heading).not_to_have_text(first)                       # it moves by itself, with no reload
        expect(heading).to_have_text(re.compile(r" in 12 min \d+ s$"))
        expect(pg.locator("#le-next-said")).to_be_visible()
        expect(pg.locator("#le-next-after")).to_be_hidden()
        pg.evaluate(move, -4 * 60_000)
        expect(heading).to_have_text("Lift-off time has passed")
        expect(pg.locator("#le-next-said")).to_be_hidden()
        expect(pg.locator("#le-next-after")).to_be_visible()
        assert pg.evaluate(FIT)["bad"] == [] and pg.errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width,height", [(1366, 768), (390, 844)])
def test_the_label_and_a_crumb_load_the_page_from_a_dash_page_and_its_rows_lead_on(browser, base_url, width, height):
    """/launches is written by the server and the pages under it are Dash's: a press from one of them must load it, not ask Dash's
    router for a page it doesn't have. On a phone the label is the Launches tab at the foot."""
    phone = width < 500
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)
    pg = context.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    try:
        pg.goto(base_url + "/launches/rockets", wait_until="domcontentloaded")
        expect(pg.locator("#launches-title")).to_have_text("Rockets and failures", timeout=TIMEOUT)
        (pg.locator("#nav-launches").tap if phone else pg.locator("#nav-launches").click)()
        if phone:   # the tab opens its list, whose last entry is the page (D-153)
            pg.locator("#nav-launches-pv-all").tap()
        expect(pg).to_have_url(base_url + "/launches", timeout=TIMEOUT)
        expect(pg.locator("#page-launches h1")).to_have_text("Rocket launches", timeout=TIMEOUT)
        expect(pg.locator("#nav-launches")).to_have_attribute("aria-current", "page")
        for key, title in (("up", re.compile(r"^A rocket sets off for orbit about every \d+ hours$")), ("every", "Every launch since 1957")):
            pg.locator(f"#le-row-{key}").click()
            expect(pg.locator("#page-content h1").first).to_have_text(title, timeout=TIMEOUT)
            expect(pg.locator(f"#st-topic-launches-{key}")).to_have_attribute("aria-current", "page")
            pg.locator("#launches-crumb-section, #lv-crumb-launches").click()
            expect(pg.locator("#page-launches h1")).to_have_text("Rocket launches", timeout=TIMEOUT)
        pg.locator("#le-next-go").click()
        expect(pg).to_have_url(base_url + "/launches/upcoming", timeout=TIMEOUT)
        expect(pg.locator("#launches-title")).to_be_visible(timeout=TIMEOUT)
        assert pg.errors == []
    finally:
        context.close()
