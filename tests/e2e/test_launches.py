"""E2E: upcoming launches (D-118; owner's picks horizon=30+later, payload=show, 23 Dec 2026): the Upcoming launches row
on /events (D-121: a row like the other events) and Events > Upcoming launches (/events/launches), on the sample (Launch Library 2's list of 23 Dec
2026, the launches' clock frozen 20 minutes after it: tests/e2e/serve.py).

- At 1380 to 360 px: the launches row lines up with the other Events rows, and every text in it stays
  inside its box (no word runs past a border; LL2's names can be long), with no sideways scrolling or page errors.
- The launches page (D-130), at eight sizes: every launch and every month shown in turn, nothing cut off or overlapping; the
  globes turn on a press and never from scrolling; paths leave from the pad; the calendar file; no WebGL.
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


def ready(pg):
    """The globes are drawn. Polled, as the page's security policy allows no wait_for_function."""
    for _ in range(240):
        if pg.evaluate("!!(window.sattrackLaunches && sattrackLaunches.ready && document.querySelector('.st-la-sky.is-drawn'))"):
            return
        pg.wait_for_timeout(250)
    raise AssertionError(pg.evaluate("window.sattrackLaunches ? sattrackLaunches.error || 'not ready' : 'not mounted'"))


SPILLS = """() => {   // text cut off or off the page, and the launch's words clear of the strip under them
    const out = [], W = document.documentElement.clientWidth;
    for (const e of document.querySelectorAll('#launches-page :is(h1, h2, p, a, button, summary, span, strong)')) {
        const c = getComputedStyle(e), r = e.getBoundingClientRect();
        if (c.visibility === 'hidden' || !r.width || e.classList.contains('st-la-mark')) continue;
        if (r.right > W + 1 || r.left < -1) out.push('off: ' + e.textContent.slice(0, 40));
        if (c.display !== 'inline' && e.scrollWidth > e.clientWidth + 1) out.push('cut: ' + e.textContent.slice(0, 40)); }
    const one = document.querySelector('.st-la-one.is-on').getBoundingClientRect(), strip = document.querySelector('.st-la-strip').getBoundingClientRect();
    if (one.bottom > strip.top + 1) out.push('words over the strip');
    const labels = [...document.querySelectorAll('.st-la-mark:not(.is-bare) .st-la-label')].map(e => e.getBoundingClientRect()).filter(r => r.width).sort((a, b) => a.left - b.left);
    labels.forEach((r, i) => { if (i && r.left < labels[i - 1].right) out.push('labels touch'); });
    if (document.documentElement.scrollWidth > W + 1) out.push('sideways');
    return out; }"""


@pytest.mark.parametrize("width,height", WIDTHS + [(1280, 620), (1920, 1000)])
def test_every_launch_and_month_fits(browser, base_url, width, height):
    context, pg = open_page(browser, base_url, "/events/launches", width, height, "Upcoming launches")
    try:
        ready(pg)
        n = pg.locator(".st-la-one").count()
        assert n >= 4 and pg.locator("#launch-prev").is_disabled()
        for i in range(n):
            expect(pg.locator(f"#launch-one-{i}")).to_be_visible()
            assert pg.locator(".st-la-one.is-on").count() == 1
            assert pg.evaluate(SPILLS) == [], (width, i)
            if i < n - 1:
                pg.locator("#launch-next").click()
        assert pg.locator("#launch-next").is_disabled()
        months = pg.locator(".st-la-month")
        for i in range(months.count()):
            months.nth(i).locator("summary").click()
            assert pg.locator(".st-la-month[open]").count() == 1   # one at a time
            if pg.locator(f"#launch-all-{i}").count():
                assert months.nth(i).locator(".st-la-row:visible").count() == 5
                pg.locator(f"#launch-all-{i}").click()
            rows = months.nth(i).locator(".st-la-row")
            assert rows.count() == months.nth(i).locator(".st-la-row:visible").count()
            rows.last.click()
            expect(months.nth(i).locator(".st-la-more:visible")).to_have_count(1)
            assert pg.evaluate(SPILLS) == [], (width, "month", i)
        assert pg.errors == []
    finally:
        context.close()


def test_the_globes_turn_on_a_press_and_never_from_scrolling(browser, base_url):
    """Owner, 27 Dec 2026: scrolling that drives the picture "can be distracting"."""
    context, pg = open_page(browser, base_url, "/events/launches", 1280, 800, "Upcoming launches")
    where = "() => Object.fromEntries(Object.entries(sattrackLaunches.globes).map(([k, g]) => [k, [g.cam.lat, g.cam.lon, g.cam.zoom].map(v => +v.toFixed(3))]))"
    try:
        ready(pg)
        first = pg.evaluate(where)["next"]
        pg.locator("#launches-later").scroll_into_view_if_needed()
        for _ in range(8):
            pg.mouse.wheel(0, 300)
            pg.wait_for_timeout(120)
        for _ in range(40):
            if pg.evaluate("!!sattrackLaunches.globes.later"):
                break
            pg.wait_for_timeout(250)
        still = pg.evaluate(where)
        pg.wait_for_timeout(700)
        pg.mouse.wheel(0, -900)
        pg.wait_for_timeout(700)
        assert pg.evaluate(where) == still and still["next"] == first
        # a press turns it. The sample has pad positions for a few launches only: one with a pad, away from the first view
        moved = pg.evaluate("""() => { const c = JSON.parse(document.querySelector('#launches-page').dataset.config).launches;
            const row = [...document.querySelectorAll('.st-la-row, .st-la-mark')].find(b => c[b.dataset.launch] && b.getAttribute('aria-pressed') !== 'true');
            const m = row.closest('details'); if (m) m.querySelector('summary').click(); row.click(); return m ? 'later' : 'next'; }""")
        pg.wait_for_timeout(1500)
        assert pg.evaluate(where)[moved] != still[moved]
        assert pg.errors == []
    finally:
        context.close()


def test_a_path_leaves_from_the_pad_at_the_right_tilt_and_height(page, base_url):
    """orbitFrom(): through the pad, to the height given, reaching as far north as the orbit's tilt."""
    page.goto(base_url + "/events/launches", wait_until="domcontentloaded")
    expect(page.locator("#launches-title")).to_be_visible(timeout=TIMEOUT)
    got = page.evaluate("""async () => {
        const url = JSON.parse(document.querySelector('#launches-page').dataset.config).module, { orbitFrom } = await import(url);
        const deg = 180 / Math.PI, out = [];
        for (const [pad, orbit, south] of [[[28.5, -80.6], [53, 500], false], [[34.6, -120.6], [97.5, 600], true], [[5.2, -52.8], [97.8, 600], false], [[62, 5], [97.8, 600], false]]) {
            const p = orbitFrom(pad, orbit, south), r = (v) => Math.hypot(...v), lat = (v) => Math.asin(v[2] / r(v)) * deg;
            out.push({ start: [lat(p[0]), Math.atan2(p[0][1], p[0][0]) * deg, r(p[0])], pad, high: (r(p[60]) - 1) * 6378.137, want: orbit,
                       north: Math.max(...p.map(lat)), goes: lat(p[1]) - lat(p[0]), south });
        }
        return out; }""")
    for g in got:
        assert g["start"][:2] == pytest.approx(g["pad"], abs=0.01) and g["start"][2] == pytest.approx(1)
        assert g["high"] == pytest.approx(g["want"][1], abs=1)
        assert g["north"] == pytest.approx(min(g["want"][0], 180 - g["want"][0]), abs=0.2)
        assert (g["goes"] < 0) == g["south"]


def test_the_countdown_runs_and_the_calendar_button_downloads(page, base_url):
    page.goto(base_url + "/events/launches", wait_until="domcontentloaded")
    ready(page)
    link = page.locator(".st-la-go").first
    index = link.evaluate("e => [...document.querySelectorAll('.st-la-one')].indexOf(e.closest('.st-la-one'))")
    page.locator(f"#launch-mark-{index}").click()
    # the sample's launches are of December 2026, so against a later real clock the countdown says the time has passed
    expect(page.locator(".st-la-one.is-on .st-la-count")).to_have_text(re.compile(r"^(In \d+ (days? \d+ h|h \d+ min|min \d+ s)|Lift-off time has passed)$"))
    with page.expect_download() as got:
        link.click()
    assert re.fullmatch(r"launch-2\d{3}-\d\d-\d\d\.ics", got.value.suggested_filename)
    assert [e for e in page.errors if ".ics (net::ERR_ABORTED)" not in e] == []   # how Chromium reports a download


def test_a_press_before_the_script_is_in_is_kept(browser, base_url):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    pg = context.new_page()
    held = []
    pg.route(re.compile(r"launches_globe\.js"), lambda route: held.append(route))
    try:
        pg.goto(base_url + "/events/launches", wait_until="domcontentloaded")
        pg.locator("#launch-next").click(timeout=TIMEOUT)
        for _ in range(40):
            if held:
                break
            pg.wait_for_timeout(100)
        held[0].continue_()
        expect(pg.locator("#launch-one-1")).to_be_visible(timeout=TIMEOUT)
    finally:
        context.close()


def test_without_webgl_the_words_still_work(browser, base_url):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    context.add_init_script("HTMLCanvasElement.prototype.getContext = () => null")
    pg = context.new_page()
    try:
        pg.goto(base_url + "/events/launches", wait_until="domcontentloaded")
        expect(pg.locator("#launches-globe-next .st-la-msg")).to_be_visible(timeout=TIMEOUT)
        pg.locator("#launch-next").click()
        expect(pg.locator("#launch-one-1")).to_be_visible()
        pg.locator("#launch-month-0").click()
        expect(pg.locator(".st-la-month[open] .st-la-row").first).to_be_visible()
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
    page.locator("#launches-src-info").click()   # the sources' links are behind the \u24d8
    expect(page.locator("#launches-src-pop")).to_be_visible()
    controls = page.evaluate("""() => [...document.querySelectorAll('#page-events-launches a')].map(e => ({href: e.getAttribute('href')}))""")
    assert len(controls) >= 4 and all(c["href"] for c in controls), controls
    for href in sorted({c["href"] for c in controls}):
        if href.startswith("/"):
            assert page.request.get(base_url + href).status == 200, href
        else:
            assert href == "https://thespacedevs.com/llapi"   # offline: the publisher's page isn't fetched
    assert page.errors == []
