"""E2E: upcoming launches (D-118; owner's picks horizon=30+later, payload=show, 23 Dec 2026): the Upcoming launches row
on /events (D-121: a row like the other events) and Events > Upcoming launches (/events/launches), on the sample (Launch Library 2's list of 23 Dec
2026, the launches' clock frozen 20 minutes after it: tests/e2e/serve.py).

- At 1380 to 360 px: the launches row lines up with the other Events rows, and every text in it and on the list page
  stays inside its box (no word runs past a border; LL2's names can be long), with no sideways scrolling or page errors.
- Every control works (no dead controls): the row opens the list page; the page's breadcrumb returns to Events; the
  Events label then the row leads there, with Events lit; every link answers.
Runs headless (conftest), offline.
"""
import re

import pytest
from playwright.sync_api import expect

TIMEOUT = 60_000
WIDTHS = [(1380, 860), (1280, 800), (1024, 768), (768, 1024), (390, 844), (360, 780)]

# every text box inside a container against the container's own box: a Range over each text node, so a word that
# runs past its box is caught even when the box itself doesn't grow
INSIDE = """(sel) => [...document.querySelectorAll(sel)].flatMap(box => {
    const o = box.getBoundingClientRect();
    const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
    const out = [];
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
        if (!n.textContent.trim()) continue;
        const r = document.createRange(); r.selectNodeContents(n);
        for (const x of r.getClientRects()) {
            if (!x.width) continue;
            if (x.left < o.left - 0.5 || x.right > o.right + 0.5)
                out.push({box: box.id || box.className, text: n.textContent.slice(0, 40), left: x.left - o.left,
                          right: o.right - x.right});
        }
    }
    return out; })"""


def open_page(browser, url, path, width, height, title):
    phone = width < 500
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)
    pg = context.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.goto(url + path, wait_until="domcontentloaded")
    expect(pg.locator(".x-ptitle").first).to_have_text(title, timeout=TIMEOUT)
    pg.evaluate("document.fonts.ready")
    return context, pg


@pytest.mark.parametrize("width,height", WIDTHS)
def test_the_launches_row_is_a_row_like_the_others_and_its_text_stays_inside(browser, base_url, width, height):
    """D-121: Upcoming launches is the first of the Events rows, the same size and structure as the rest."""
    context, pg = open_page(browser, base_url, "/events", width, height, "Events")
    try:
        geo = pg.evaluate("""() => [...document.querySelectorAll('#events-cards .st-ev-row')].map(a => {
            const r = a.getBoundingClientRect(); return {id: a.id, l: r.left, w: r.width}; })""")
        assert geo[0]["id"] == "events-card-launch-go"
        assert all(abs(g["l"] - geo[0]["l"]) <= 1 and abs(g["w"] - geo[0]["w"]) <= 1 for g in geo), geo
        assert pg.evaluate(INSIDE, "#events-card-launch-go") == [], width
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
        assert pg.errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width,height", WIDTHS)
def test_the_list_page_text_stays_inside_its_rows(browser, base_url, width, height):
    context, pg = open_page(browser, base_url, "/events/launches", width, height, "Upcoming launches")
    try:
        assert pg.locator(".st-ev-lrow").count() > 50
        expect(pg.locator("#launches-later")).to_be_visible()
        assert pg.evaluate(INSIDE, ".st-ev-lrow") == [], width
        assert pg.evaluate(INSIDE, "#launches-sources") == [], width
        assert pg.evaluate(INSIDE, "#launches-asof") == [], width
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
        # Later's rows carry their date (their headings name only a month or period), never a bare time; the next 30
        # days' rows show the time only, their day heading carrying the date (owner, 23 Dec 2026)
        later = pg.evaluate("[...document.querySelectorAll('#launches-later .st-ev-ltime')].map(e => e.textContent)")
        assert later and not [x for x in later if re.fullmatch(r"(about )?\d\d:\d\d UTC", x)], width
        # and no row repeats its heading: no year, no month name in full, under a month, quarter, half or year
        repeats = pg.evaluate("""[...document.querySelectorAll('#launches-later .st-ev-lgroup')].flatMap(g => {
            const words = g.querySelector('h3').firstChild.textContent.split(' ').filter(w => w.length > 3);
            return [...g.querySelectorAll('.st-ev-ltime')].map(e => e.textContent)
                .filter(t => words.some(w => t.includes(w))); })""")
        assert repeats == [], (width, repeats)
        soon = pg.evaluate("[...document.querySelectorAll('#launches-next .st-ev-ltime')].map(e => e.textContent)")
        assert soon and all(re.fullmatch(r"(about )?\d\d:\d\d UTC|Time not set|Day not set", x) for x in soon), soon
        if width >= 560:   # the time keeps to one line at laptop and tablet widths, dated or not
            lines = pg.evaluate("""[...document.querySelectorAll('.st-ev-ltime')].map(e => {
                const r = document.createRange(); r.selectNodeContents(e);
                return new Set([...r.getClientRects()].map(x => Math.round(x.top))).size; })""")
            assert set(lines) == {1}, width
        counts = pg.evaluate("[...document.querySelectorAll('.st-ev-lcount')].map(e => e.textContent)")
        assert counts and all(re.fullmatch(r"[\d,]+ launch(es)?", c) for c in counts), counts
        # the status pill keeps to one line and to its row
        pills = pg.evaluate("""() => [...document.querySelectorAll('.st-ev-lstatus')].map(p => p.getClientRects().length)""")
        assert set(pills) == {1}, width
        assert pg.errors == []
    finally:
        context.close()


def test_the_launches_row_opens_the_list(page, base_url):
    page.goto(base_url + "/events", wait_until="domcontentloaded")
    row = page.locator("#events-card-launch-go")
    expect(row).to_be_visible(timeout=TIMEOUT)
    expect(row).to_contain_text("See launches")
    row.click()
    expect(page).to_have_url(re.compile(r"/events/launches$"), timeout=TIMEOUT)
    expect(page.locator("#launches-title")).to_have_text("Upcoming launches", timeout=TIMEOUT)
    expect(page.locator("#nav-events")).to_have_class(re.compile(r"\bactive\b"))
    page.locator("#launches-crumbs a").click()
    expect(page.locator("#events-title")).to_have_text("Events", timeout=TIMEOUT)
    assert page.errors == []


def test_every_link_on_the_list_page_answers_and_the_events_label_leads_here(page, base_url):
    page.goto(base_url + "/sources", wait_until="domcontentloaded")
    page.locator("#nav-events").click()   # the Events label, then the Upcoming launches row (D-121)
    page.locator("#events-card-launch-go").click()
    expect(page).to_have_url(re.compile(r"/events/launches$"), timeout=TIMEOUT)
    expect(page.locator("#launches-title")).to_be_visible(timeout=TIMEOUT)
    controls = page.evaluate("""() => [...document.querySelectorAll('#page-events-launches a, #page-events-launches button')]
        .map(e => ({href: e.getAttribute('href'), shown: e.offsetParent !== null}))""")
    assert controls and all(c["shown"] and c["href"] for c in controls), controls
    for href in sorted({c["href"] for c in controls}):
        if href.startswith("/"):
            assert page.request.get(base_url + href).status == 200, href
        else:
            assert href == "https://thespacedevs.com/llapi"   # offline: the publisher's page isn't fetched
    assert page.errors == []
