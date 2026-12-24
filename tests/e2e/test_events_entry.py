"""E2E: the Events page at /events (owner's pick A of the Events entry options, 22 Dec 2026; D-112).

- At 1280 and 390 px, on the sample (Re-entries and Close passes: two cards) and with Orbit changes switched on (three
  cards): the cards in the menu's order, no sideways scrolling, no page errors. From 1000 px the cards sit side by side
  sharing rows; at every width they keep the front page's set heights (owner, 22 Dec 2026: "set heights for types of
  content"): every card one height, each block the same height in every card (and level when side by side), every
  small figure a full-width row of one height; each row's text stays at least 10 px inside its edges, its figure on
  one line and uncut. Also at 1024, 768 and 360 px for the rows.
- Each button keeps its text clear of its border (owner, 22 Dec 2026) and opens its section; Re-entries' opens Coming
  down soon (D-115), and the numbers page's crumbs lead back here with the Events menu lit.
- Every control works (no dead controls): each link on the page answers with a page, the menu's "All events" opens
  the page, and the front page's Next card button lands here.
Runs headless (conftest), offline.
"""
import re

import pytest
from playwright.sync_api import expect

TIMEOUT = 60_000
SAMPLE = ["events-card-reentries", "events-card-close"]
ORBIT_ON = SAMPLE + ["events-card-orbit"]
# Re-entries opens Coming down soon (owner, 22 Dec 2026; D-115)
GOES = {"reentries": "/events/reentries/soon", "close": "/events/close-passes", "orbit": "/events/orbit-changes"}

# each row's text against the row's outer edge (a Range over its text), as the front page's rows are checked
TILES = """() => [...document.querySelectorAll('#events-cards .st-fp-row')].map(a => {
    const o = a.getBoundingClientRect();
    const kids = [...a.querySelectorAll('b, span')].filter(e => !e.classList.contains('st-fp-sic'));
    const rects = kids.flatMap(e => { const r = document.createRange(); r.selectNodeContents(e);
                                      return [...r.getClientRects()].filter(x => x.width && x.height); });
    const b = a.querySelector('b');
    return {id: a.id, width: o.width, height: o.height, top: Math.round(o.top + window.scrollY),
            left: Math.min(...rects.map(x => x.left)) - o.left, right: o.right - Math.max(...rects.map(x => x.right)),
            textTop: Math.min(...rects.map(x => x.top)) - o.top, bottom: o.bottom - Math.max(...rects.map(x => x.bottom)),
            figureLines: b.getClientRects().length, figureCut: b.scrollWidth > b.clientWidth + 1};
})"""

# each card's box and its blocks' tops and heights (picture, pill, figure, sentence slot, rows, button)
BLOCKS = """() => [...document.querySelectorAll('#events-cards article')].map(a => {
    const c = a.getBoundingClientRect(), q = (s) => a.querySelector(s).getBoundingClientRect();
    const say = a.querySelector('.st-fp-say');
    const b = (r) => ({top: r.top - c.top, page: r.top + window.scrollY, height: r.height});
    const rows = [...a.querySelectorAll('.st-fp-row')], last = rows.length ? rows[rows.length - 1].getBoundingClientRect() : null;
    return {id: a.id, height: c.height, width: c.width, lastRowBottom: last ? last.bottom - c.top : 0,
            sayOver: say ? say.scrollHeight > say.clientHeight + 1 || say.getBoundingClientRect().bottom > q('.st-fp-sbody').bottom + 0.5 : false,
            blocks: {art: b(q('.st-fp-art')), pill: b(q('.st-fp-tense')), head: b(q('.st-fp-shead')), body: b(q('.st-fp-sbody')),
                     rows: b(q('.st-fp-rows')), go: b(q('.st-fp-sgo'))}}; })"""


def check_set_heights(pg, width, side):
    """Side by side (1000 px and up) the cards keep the front page's set heights: one height, each block level. Stacked
    they size to their content (owner, 22 Dec 2026: no empty space on a phone): one width, and the button sits right
    under the last row."""
    cards = pg.evaluate(BLOCKS)
    assert max(c["width"] for c in cards) - min(c["width"] for c in cards) <= 1, (width, cards)
    if side:
        assert max(c["height"] for c in cards) - min(c["height"] for c in cards) <= 1, (width, cards)
        for name in ("art", "pill", "head", "body", "rows", "go"):
            for k in ("top", "height", "page"):
                vals = [c["blocks"][name][k] for c in cards]
                assert max(vals) - min(vals) <= 1, (width, name, k, vals)
    else:
        for c in cards:
            assert c["blocks"]["go"]["top"] - c["lastRowBottom"] <= 20, (width, c["id"], "space above the button")
    assert not any(c["sayOver"] for c in cards), (width, cards)
    return cards

BUTTONS = """() => [...document.querySelectorAll('#page-events .btn')].map(b => {
    const r = document.createRange(); r.selectNodeContents(b);
    const rects = [...r.getClientRects()].filter(x => x.width && x.height);
    const o = b.getBoundingClientRect(), cs = getComputedStyle(b), bw = (k) => parseFloat(cs['border' + k + 'Width']);
    return {id: b.id, left: Math.min(...rects.map(x => x.left)) - (o.left + bw('Left')),
            right: (o.right - bw('Right')) - Math.max(...rects.map(x => x.right)),
            top: Math.min(...rects.map(x => x.top)) - (o.top + bw('Top')),
            bottom: (o.bottom - bw('Bottom')) - Math.max(...rects.map(x => x.bottom))};
})"""


def open_events(browser, url, width, height):
    phone = width < 500
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)
    pg = context.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.goto(url + "/events", wait_until="domcontentloaded")
    expect(pg.locator("#events-title")).to_have_text("Events", timeout=TIMEOUT)
    pg.evaluate("document.fonts.ready")
    return context, pg


@pytest.mark.parametrize("server,expected", [("base_url", SAMPLE), ("orbit_url", ORBIT_ON)])
@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
def test_the_cards_in_order_sharing_rows_with_equal_tiles(request, browser, server, expected, width, height):
    context, pg = open_events(browser, request.getfixturevalue(server), width, height)
    try:
        assert pg.evaluate("[...document.querySelectorAll('#events-cards article')].map(a => a.id)") == expected
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
        geo = pg.evaluate("""() => [...document.querySelectorAll('#events-cards article')].map(a => {
            const top = (s) => Math.round(a.querySelector(s).getBoundingClientRect().top);
            return {left: Math.round(a.getBoundingClientRect().left), figure: top('.st-fp-sbig'),
                    smalls: top('.st-fp-rows'), go: top('.st-fp-sgo')}; })""")
        tiles = pg.evaluate(TILES)
        assert len(tiles) == 2 * len(expected), tiles
        # every row the same width (the card's) at every width; the same height side by side (stacked, rows fit their text)
        assert max(t["width"] for t in tiles) - min(t["width"] for t in tiles) <= 1, tiles
        if width >= 1000:
            assert max(t["height"] for t in tiles) - min(t["height"] for t in tiles) <= 1, tiles
        check_set_heights(pg, width, width >= 1000)
        if width < 1000:
            assert len({g["left"] for g in geo}) == 1, geo                            # one column below 1000 px
        else:
            assert len({g["left"] for g in geo}) == len(expected), geo               # side by side
            for row in ("figure", "smalls", "go"):
                assert len({g[row] for g in geo}) == 1, (row, geo)                     # rows shared across cards
            assert len({t["top"] for t in tiles}) == 2, tiles                         # two rows, level across the cards
        assert pg.errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width,height", [(1280, 800), (1024, 768), (768, 1024), (390, 844), (360, 780)])
def test_tile_and_button_text_keeps_clear_of_the_borders(browser, orbit_url, width, height):
    context, pg = open_events(browser, orbit_url, width, height)
    try:
        check_set_heights(pg, width, width >= 1000)
        for t in pg.evaluate(TILES):
            assert min(t["left"], t["right"], t["textTop"], t["bottom"]) >= 9.5, (width, t)
            assert t["figureLines"] == 1 and not t["figureCut"], (width, t)
        buttons = pg.evaluate(BUTTONS)
        # the Coming up strip's button first (D-118; its own checks: tests/e2e/test_launches.py)
        assert [b["id"] for b in buttons] == ["events-launches-go"] + [f"events-card-{k}-go"
                                                                       for k in ("reentries", "close", "orbit")]
        for b in buttons:
            assert b["left"] >= 12 and b["right"] >= 12 and b["top"] >= 8 and b["bottom"] >= 8, (width, b)
    finally:
        context.close()


def test_each_button_opens_its_section(page, orbit_url):
    for key, href in GOES.items():
        page.goto(orbit_url + "/events", wait_until="domcontentloaded")
        page.wait_for_load_state("networkidle")   # the page's data has arrived before the button moves on (see below)
        page.locator(f"#events-card-{key}-go").click()
        expect(page).to_have_url(re.compile(re.escape(href) + "$"), timeout=TIMEOUT)
        expect(page.locator(".x-ptitle").first).to_be_visible(timeout=TIMEOUT)
        assert page.locator("#events-title").count() == 0
        page.wait_for_load_state("networkidle")   # and the section's, before the next goto leaves it
    # Every failure counts here. The page fixture skips a request cut short by a page change (conftest.watch_requests),
    # but on a slow runner Chromium can report the cancelled data request (close_passes.json) a moment before the page
    # change registers (CI, 23 Dec 2026), so the test lets each page's data finish before leaving it.
    assert page.errors == []


def test_every_control_on_the_page_works(page, orbit_url):
    """No dead controls: every link on the page is visible and answers with a page; the figures and tiles go to the
    card's section, the breadcrumb home, the credits to Sources, the Passes line to Passes (D-121)."""
    page.goto(orbit_url + "/events", wait_until="domcontentloaded")
    expect(page.locator("#events-cards")).to_be_visible(timeout=TIMEOUT)
    controls = page.evaluate("""() => [...document.querySelectorAll('#page-events a, #page-events button')].map(e => ({
        id: e.id, href: e.getAttribute('href'), shown: e.offsetParent !== null}))""")
    assert controls and all(c["shown"] and c["href"] for c in controls), controls
    assert page.locator("#page-events button").count() == 0
    hrefs = {c["href"] for c in controls}
    assert {"/", "/sources", "/events/reentries", "/events/reentries/soon", "/events/reentries/history",
            "/events/close-passes", "/events/orbit-changes", "/events/orbit-history",
            "/events/launches", "/passes"} == hrefs, hrefs   # the Coming up strip (D-118); Passes (D-121)
    for href in sorted(hrefs):
        assert page.request.get(orbit_url + href).status == 200, href
    page.locator("#events-crumbs a").click()
    expect(page.locator("#home-title")).to_be_visible(timeout=TIMEOUT)
    assert page.errors == []


def test_the_events_label_leads_here_and_on_to_passes(page, base_url):
    """The Events label opens this page (D-121: no menu), lit; its Passes over you link opens Passes, still lit."""
    page.goto(base_url + "/sources", wait_until="domcontentloaded")
    page.locator("#nav-events").click()
    expect(page).to_have_url(re.compile(r"/events$"), timeout=TIMEOUT)
    expect(page.locator("#events-title")).to_have_text("Events", timeout=TIMEOUT)
    expect(page.locator("#nav-events")).to_have_class(re.compile(r"\bactive\b"))
    expect(page.locator("#nav-events")).to_have_attribute("aria-current", "page")
    page.locator("#events-passes").click()
    expect(page.locator("#p-title")).to_be_visible(timeout=TIMEOUT)
    expect(page.locator("#nav-events")).to_have_class(re.compile(r"\bactive\b"))
    assert page.errors == []


def test_re_entries_lands_on_coming_down_soon_and_the_crumbs_lead_back(page, base_url):
    """Owner, 22 Dec 2026 ("its odd that clicking on reentries take you to explore"; D-115): the Re-entries button
    opens Coming down soon with the Events menu lit; Re-entries in numbers says "Events / ..." and its Events link
    returns to the Events page, with Events lit throughout and Explore not."""
    events_lit = page.locator("#nav-events")
    explore_lit = page.locator("#nav-history")
    page.goto(base_url + "/events", wait_until="domcontentloaded")
    go = page.locator("#events-card-reentries-go")
    expect(go).to_have_text("See what's coming down", timeout=TIMEOUT)
    go.click()
    expect(page).to_have_url(re.compile(r"/events/reentries/soon$"), timeout=TIMEOUT)
    # the page's heading is its forecast count; the lit tab names the page
    expect(page.locator('.x-fx-tabs a[aria-current="page"]')).to_have_text("Coming down soon", timeout=TIMEOUT)
    expect(page.locator(".x-crumbs").first).to_have_text("Events / Re-entries")
    expect(events_lit).to_have_class(re.compile(r"\bactive\b"))
    expect(explore_lit).not_to_have_class(re.compile(r"\bactive\b"))
    page.goto(base_url + "/events/reentries", wait_until="domcontentloaded")
    expect(page.locator(".x-ptitle").first).to_have_text("Re-entries in numbers", timeout=TIMEOUT)
    expect(page.locator(".x-crumbs").first).to_have_text("Events / Re-entries in numbers")
    expect(events_lit).to_have_class(re.compile(r"\bactive\b"))
    expect(explore_lit).not_to_have_class(re.compile(r"\bactive\b"))
    page.locator(".x-crumbs a").first.click()
    expect(page).to_have_url(re.compile(r"/events$"), timeout=TIMEOUT)
    expect(page.locator("#events-title")).to_have_text("Events", timeout=TIMEOUT)
    assert page.errors == []   # requests cut short by the navigations are skipped by conftest.watch_requests
