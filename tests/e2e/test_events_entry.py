"""E2E: the Events page at /events (D-112), as rows (Events pick B of the minimalist redesign, 24 Dec 2026; D-121).

- At 1366, 1024, 768, 650, 360 and 320 px with Orbit changes switched on (five rows), and at 1366 and 360 px on the
  sample (four rows): the rows in the old menu's order, one column, each the page's width, no sideways scrolling, no
  page errors; in each row the name, line and figure stay inside the row (nothing cut or overflowing, no word past the
  row's border), the figure on one line; each row at least 44 px tall (a thumb's target).
- Each row opens its section (the whole row is the link), on one journey that also checks: every control on the page
  is shown and answers (no dead controls), the breadcrumb leads home, Upcoming launches opens its list and comes back,
  Coming down soon opens the dated list (D-115), and the numbers page's tabs lead back here with Events lit.
- Passes over me opens Passes with Tools lit (owner, 24 Dec 2026).
Runs headless (conftest), offline.
"""
import re

import pytest
from playwright.sync_api import expect

TIMEOUT = 60_000
# every kind of event, one row each at the same level, launches first (owner, 24 Dec 2026: "all events should get equal
# billing on the entry point"); the test fails if any kind is missing
SAMPLE = ["events-card-launch-go", "events-card-reentries-go", "events-card-history-go", "events-card-close-go"]
ORBIT_ON = SAMPLE + ["events-card-orbit-go"]
# Coming down soon opens the dated list (owner, 22 Dec 2026; D-115)
GOES = {"launch": "/events/launches", "reentries": "/events/reentries/soon", "history": "/events/reentries/history",
        "close": "/events/close-passes", "orbit": "/events/orbit-changes"}
# One size each side of every width a rule changes at on this page: the rows (06_home.css) at 600 and 760 px, the page's
# padding at 700, the bar (04_shell.css) at 340, 360, 768, 900, 1024 and 1100. 31 Dec 2026: 650 and 320 added (never
# tested before); 1440 and 1280 dropped (as 1366: no rule above 1100 and the page stops growing at 1080 px) and 390 (as
# 360: no rule from 360 to 600).
WIDTHS = [(1366, 768), (1024, 768), (768, 1024), (650, 900), (360, 780), (320, 700)]
# the sample's own four rows at one laptop and one phone size: the rows are the same boxes as with Orbit changes on,
# which runs at every size (the order of the rows on each server is also checked over HTTP, tests/app/test_events_entry.py)
RUNS = [("orbit_url", "five", w, h) for w, h in WIDTHS] + [("base_url", "four", 1366, 768), ("base_url", "four", 360, 780)]
TITLE = re.compile(r"^A rocket sets off for orbit about every \d+ hours$")

# every text box inside a row against the row's own box: a Range over each text node, so a word that runs past its box
# is caught even when the box itself doesn't grow (Launch Library 2's names can be long)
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

# each row's box and its parts' boxes, and whether any text is cut or runs out of it
ROWS = """() => [...document.querySelectorAll('#events-cards .st-ev-row')].map(a => {
    const o = a.getBoundingClientRect();
    const parts = [...a.querySelectorAll('.st-ev-ri, .st-ev-rtitle, .st-ev-rline, .st-ev-rfig, .st-ev-rsee')].map(e => {
        const r = e.getBoundingClientRect();
        return {cls: e.className, l: r.left - o.left, r: o.right - r.right, t: r.top - o.top, b: o.bottom - r.bottom,
                cut: e.scrollWidth > e.clientWidth + 1}; });
    const fig = a.querySelector('.st-ev-rfig b, .st-ev-rfig strong, .st-ev-rfig span');
    return {id: a.id, left: o.left, width: o.width, height: o.height, parts,
            icon: (s => ({fill: s.backgroundColor, shape: s.maskImage || s.webkitMaskImage}))(getComputedStyle(a.querySelector('.st-ev-ri .st-fp-tic'))),
            figureLines: fig ? fig.getClientRects().length : 1}; })"""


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


@pytest.mark.parametrize("server,rows_shown,width,height", RUNS)
def test_the_rows_in_order_one_column_nothing_cut(request, browser, server, rows_shown, width, height):
    """D-121: Upcoming launches is the first of the Events rows, the same size and structure as the rest (folded in
    31 Dec 2026 from test_launches.py's row test: no word of any row runs past the row's border)."""
    expected = {"four": SAMPLE, "five": ORBIT_ON}[rows_shown]
    context, pg = open_events(browser, request.getfixturevalue(server), width, height)
    try:
        rows = pg.evaluate(ROWS)
        assert [r["id"] for r in rows] == expected
        assert rows[0]["id"] == "events-card-launch-go"
        assert pg.evaluate(INSIDE, "#events-cards .st-ev-row") == [], f"at {width} px a word runs past its row's border"
        # kept with the row checks above, at this test's own widths (the site sweep has its own)
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
        assert len({round(r["left"]) for r in rows}) == 1 and max(r["width"] for r in rows) - min(r["width"] for r in rows) <= 1
        # the same structure in every row: icon, name, line, figure and "See ... ->"
        assert all(len(r["parts"]) == 5 for r in rows), (width, [len(r["parts"]) for r in rows])
        for r in rows:
            assert r["height"] >= 44, (width, r["id"], r["height"])
            assert r["figureLines"] == 1, (width, r["id"])
            # the icon is a shape cut from its fill: without both it is an empty square (2.40.1)
            assert r["icon"]["fill"] not in ("transparent", "rgba(0, 0, 0, 0)") and "url(" in r["icon"]["shape"], (width, r["id"], r["icon"])
            for p in r["parts"]:
                assert min(p["l"], p["r"], p["t"], p["b"]) >= -0.5 and not p["cut"], (width, r["id"], p)
        assert pg.errors == []
    finally:
        context.close()


def test_each_row_opens_its_section(page, orbit_url):
    """One journey through the page (31 Dec 2026: three more tests, each of which opened this page again, are steps of it).

    - No dead controls, on the first load: every link on the page is visible and answers with a page; the rows go to
      their sections, the Also line to Re-entered objects, Re-entries in numbers, one satellite's orbit and Passes, the
      breadcrumb home, the credits to Sources.
    - Each row opens its section (the router swaps the page in).
    - Upcoming launches opens the list with Events lit, and the list's crumb leads back here; this page's crumb leads home.
    - Owner, 22 Dec 2026 ("its odd that clicking on reentries take you to explore"; D-115): the Coming down soon row
      opens the dated list with Events lit. Re-entries in numbers is an aggregate, under History (owner, 24 Dec 2026;
      D-122): its old address /events/reentries lands on /explore/reentries, "Explore / ...", History lit, and its link
      to the dated forecasts returns to Events."""
    events_lit, explore_lit = page.locator("#nav-events"), page.locator("#nav-history")

    def settle():
        page.wait_for_load_state("networkidle")
        # networkidle has already been reached by a router page change, so wait for each data file the section asked
        # for to have finished (Close passes reads close_passes.json and the history index)
        page.wait_for_function("""() => performance.getEntriesByType('resource')
            .filter(e => e.name.includes('/data/')).every(e => e.responseEnd > 0)""", timeout=TIMEOUT)

    for key, href in GOES.items():
        page.goto(orbit_url + "/events", wait_until="domcontentloaded")
        page.wait_for_load_state("networkidle")   # the page's data has arrived before the row moves on (see below)
        row = page.locator(f"#events-card-{key}-go")
        if key == "launch":   # the first load: every control on the page
            expect(page.locator("#events-cards")).to_be_visible(timeout=TIMEOUT)
            controls = page.evaluate("""() => [...document.querySelectorAll('#page-events a, #page-events button')].map(e => ({
                id: e.id, href: e.getAttribute('href'), shown: e.offsetParent !== null}))""")
            assert controls and all(c["shown"] and c["href"] for c in controls), controls
            hrefs = {c["href"] for c in controls}
            assert {"/", "/sources", "/events/reentries/soon", "/events/reentries/history",
                    "/events/close-passes", "/events/orbit-changes", "/events/orbit-history",
                    "/events/launches", "/passes"} == hrefs, hrefs   # the Upcoming launches row (D-118); Passes (D-121)
            for link in sorted(hrefs):
                assert page.request.get(orbit_url + link).status == 200, link
            expect(row).to_contain_text("See launches")
        if key == "reentries":
            expect(row.locator("h3")).to_have_text("Coming down soon", timeout=TIMEOUT)
        row.click()
        expect(page).to_have_url(re.compile(re.escape(href) + "$"), timeout=TIMEOUT)
        expect(page.locator(".x-ptitle").first).to_be_visible(timeout=TIMEOUT)
        expect(page.locator("#events-title")).to_have_count(0, timeout=TIMEOUT)   # the router swapped the page in
        settle()   # the section's data too, before the next goto leaves it
        if key == "launch":   # the list, lit, and both crumbs back
            expect(page.locator("#launches-title")).to_have_text(TITLE, timeout=TIMEOUT)
            expect(events_lit).to_have_class(re.compile(r"\bactive\b"))
            page.locator("#launches-crumbs a").click()
            expect(page.locator("#events-title")).to_have_text("Events", timeout=TIMEOUT)
            settle()
            page.locator("#events-crumbs a").click()
            expect(page.locator("#home-title")).to_be_visible(timeout=TIMEOUT)
            settle()
        if key == "reentries":
            expect(page.locator('.st-topics a[aria-current="page"]')).to_have_text("Coming down soon", timeout=TIMEOUT)
            expect(page.locator(".x-crumbs").first).to_have_text("Events / Re-entries")
            expect(events_lit).to_have_class(re.compile(r"\bactive\b"))
            expect(explore_lit).not_to_have_class(re.compile(r"\bactive\b"))
            page.locator("#st-topic-reentries-numbers").click()   # the subject's tabs (D-138) lead to Re-entries in numbers
            expect(page).to_have_url(re.compile(r"/explore/reentries$"), timeout=TIMEOUT)
            settle()
            page.goto(orbit_url + "/events/reentries", wait_until="domcontentloaded")   # the old address: a permanent redirect
            expect(page).to_have_url(re.compile(r"/explore/reentries$"), timeout=TIMEOUT)
            expect(page.locator(".x-ptitle").first).to_have_text("Re-entries in numbers", timeout=TIMEOUT)
            expect(page.locator(".x-crumbs").first).to_have_text("Explore / Re-entries in numbers")
            expect(explore_lit).to_have_class(re.compile(r"\bactive\b"))
            expect(events_lit).not_to_have_class(re.compile(r"\bactive\b"))
            settle()
            page.locator("#st-topic-reentries-soon").click()   # and back to the dated forecasts, in Events
            expect(page).to_have_url(re.compile(r"/events/reentries/soon$"), timeout=TIMEOUT)
            expect(events_lit).to_have_class(re.compile(r"\bactive\b"))
            settle()
    # Every failure counts here. The page fixture skips a request cut short by a page change (conftest.watch_requests),
    # but on a slow runner Chromium can report the cancelled data request (close_passes.json) a moment before the page
    # change registers (CI, 23 Dec 2026), so the test lets each page's data finish before leaving it.
    assert page.errors == []


def test_the_events_label_leads_here_and_on_to_passes(page, base_url):
    """The Events label opens this page, lit; its quiet Passes over me link opens Passes with Tools lit (D-121)."""
    page.goto(base_url + "/sources", wait_until="domcontentloaded")
    page.locator("#nav-events").click()
    expect(page).to_have_url(re.compile(r"/events$"), timeout=TIMEOUT)
    expect(page.locator("#events-title")).to_have_text("Events", timeout=TIMEOUT)
    expect(page.locator("#nav-events")).to_have_class(re.compile(r"\bactive\b"))
    expect(page.locator("#nav-events")).to_have_attribute("aria-current", "page")
    page.locator("#events-passes").click()
    expect(page.locator("#p-title")).to_be_visible(timeout=TIMEOUT)
    expect(page.locator("#nav-tools")).to_have_class(re.compile(r"\bactive\b"))
    assert page.errors == []
