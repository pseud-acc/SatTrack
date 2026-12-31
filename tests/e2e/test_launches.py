"""E2E: upcoming launches (D-118): the Upcoming launches row on /events (D-121), and two of the Launches pages (D-143): Coming up
(/events/launches, D-135) and Rockets and failures (/events/launches/rockets), on the sample (Launch Library 2's list of 23 Dec 2026, the launches' clock frozen 20 minutes after it:
tests/e2e/serve.py; past launches: every failure since 1957 and every launch from 2022).

- At 1380 to 360 px: the launches row lines up with the other Events rows, and every text in it stays
  inside its box (no word runs past a border; LL2's names can be long), with no sideways scrolling or page errors.
- Both pages, at eight sizes: every filter, launch, rocket and failure shown in turn, nothing cut off or off the page, and what a
  press opens in view; the globe turns on a press and never from scrolling; paths leave from the pad; the calendar file; no WebGL.
- Every control works (CONTROLS names the test for each; test_production_controls.py checks none is missing).
Runs headless (conftest), offline.
"""
import re
from urllib.parse import parse_qs, quote, urlsplit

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


TITLE = re.compile(r"^A rocket sets off for orbit about every \d+ hours$")

# Every control on the page, by its id, with the test here that checks what it does
CONTROLS = {
    r"launch-tab-(why|how|firm|from)": "test_the_introductions_tabs_and_their_buttons",
    r"launch-go-(last|next|high)": "test_the_introductions_tabs_and_their_buttons",
    r"launch-go-(rockets|failures)|launch-(flight|failure)-page": "test_the_rockets_page_jumps_to_its_two_parts_and_names_each_launchs_page",
    r"st-topic-launches-\w+": "test_the_four_tabs_lead_to_the_four_pages",
    r"launch-(purpose|rocket|clear)|launch-quick-\d+": "test_the_filters_narrow_the_list_together",
    r"launch-all": "test_everything_fits_and_what_a_press_opens_is_in_view",
    r"launch-row-\d+": "test_everything_fits_and_what_a_press_opens_is_in_view",
    r"launch-site-\d+": "test_the_keyboard_reaches_the_sites_and_shows_a_label",
    r"launch-here-(prev|next)": "test_pressing_a_launch_site_opens_its_launches_in_turn",
    r"launch-record-\d+": "test_a_launch_leads_to_its_rockets_record_and_back",
    r"launch-rocket-next": "test_a_launch_leads_to_its_rockets_record_and_back",
    r"launch-cal-\d+": "test_the_countdown_runs_and_the_calendar_button_downloads",
    r"launch-copy-\d+|launch-found-copy": "test_the_copy_buttons_copy_what_they_say",
    r"launch-order-[01]|launch-rockets-all|launch-rocket-\d+|launch-rocket-more": "test_choosing_a_rocket_shows_its_record",
    r"launch-flight-(prev|next|line|failure)|launch-flights-(all|failed)": "test_a_rockets_flights_can_be_stepped_through_and_its_failures_alone",
    r"launch-why-\d|launch-since-\d+|launch-worth-\w+|launch-fail-(prev|next)": "test_the_failures_can_be_narrowed_stepped_and_pressed",
    r"launch-find|launch-found-more|launch-found-\d{4}-\w+": "test_searching_the_failures",
    r"launches-src-info|launches-data": "test_every_link_on_the_list_page_answers_and_the_events_label_leads_here",
}


def ready(pg):
    """The page's own parts are drawn: the globe on Coming up, past launches on Rockets and failures. Polled, as the page's security policy allows no wait_for_function."""
    for _ in range(240):
        if pg.evaluate("!!(window.sattrackLaunches && (document.querySelector('.st-la-sky') ? sattrackLaunches.ready && document.querySelector('.st-la-sky.is-drawn') : sattrackLaunches.records))"):
            return
        pg.wait_for_timeout(250)
    raise AssertionError(pg.evaluate("window.sattrackLaunches ? sattrackLaunches.error || 'not ready' : 'not mounted'"))


def launches_page(browser, url, width=1280, height=800):
    context, pg = open_page(browser, url, "/events/launches", width, height, TITLE)
    ready(pg)
    return context, pg


def rockets_page(browser, url, width=1280, height=800, query=""):
    context, pg = open_page(browser, url, "/events/launches/rockets" + query, width, height, "Rockets and failures")
    ready(pg)
    return context, pg


# Presses everything in turn and returns how many of each there were, and what didn't fit or couldn't be seen
PRESS = """async () => {
  const $ = (s, e = document) => e.querySelector(s), $$ = (s, e = document) => [...e.querySelectorAll(s)];
  const bad = [], W = document.documentElement.clientWidth, H = innerHeight, c = {}, rest = () => new Promise((r) => setTimeout(r, 0));
  const fits = (n) => {
    if (document.documentElement.scrollWidth > W + 1) bad.push(n + ': page wider');
    for (const e of $$('#launches-page *')) {
      if (e.closest('svg, .st-ln-er, .st-ln-tabs')) continue;   // the tabs are one line that scrolls inside its own box on a phone
      const r = e.getBoundingClientRect();
      if (!r.width || !e.checkVisibility({ visibilityProperty: true })) continue;
      if (r.right > W + 1 || r.left < -1) { bad.push(n + ': off ' + e.className + ' ' + e.textContent.slice(0, 30)); break; }
      if (/^(BUTTON|A|DD|H1|H2|H3|P|SMALL|SPAN|STRONG)$/.test(e.tagName) && e.clientWidth && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') {
        bad.push(n + ': cut ' + e.className + ' ' + e.textContent.slice(0, 30)); break; }
    }
  };
  const nav = $('.st-nav'), low = nav && getComputedStyle(nav).position === 'fixed' ? H - nav.offsetHeight : H;
  const seen = (e, n) => { const r = e.getBoundingClientRect(); if (r.top > low - 30 || r.bottom < 48) bad.push(n + ': out of view ' + Math.round(r.top)); };
  const press = (id) => { const b = document.getElementById(id); b.scrollIntoView({ block: 'center', behavior: 'instant' }); b.click(); return document.getElementById(id); };
  for (const t of $$('[role=tab]')) { t.click(); fits(t.id); }
  if ($('#launch-all')) { $('#launch-all').click(); c.launches = 0; }
  for (const id of $$('.st-ln-ro').map((b) => b.id)) {
    const more = $('.st-ln-dt', press(id).parentNode);
    if (more.hidden || $$('.st-ln-dt:not([hidden])').length !== 1) bad.push(id + ': not the one open');
    seen(more, id); if (++c.launches % 3 === 0 || c.launches < 12) fits(id);
    if (c.launches % 10 === 0) await rest();
  }
  if (!$('#launch-rockets-all')) return { c, bad: bad.slice(0, 12) };
  $('#launch-rockets-all').click(); c.rockets = 0;
  for (const id of $$('.st-ln-vh').map((b) => b.id)) {
    if (press(id).getAttribute('aria-pressed') !== 'true') bad.push(id + ': not pressed');
    seen($('.st-ln-vd h3'), id);
    if (document.getElementById('launch-rocket-more')) document.getElementById('launch-rocket-more').click();
    for (const x of ['launch-flight-prev', 'launch-flights-failed', 'launch-flight-prev']) { const b = document.getElementById(x); if (b && !b.disabled) { b.click(); fits(id + ' ' + x); } }
    if (/undefined|NaN|\bnull\b/.test($('.st-ln-vd').textContent)) bad.push('words: ' + id);
    fits(id); if (++c.rockets % 10 === 0) await rest();
  }
  c.failures = 1;
  for (let b; !(b = $('#launch-fail-prev')).disabled; c.failures++) {
    b.click(); if (c.failures % 6 === 0) fits('failure ' + c.failures);
    if (/undefined|NaN|\bnull\b/.test($('#launch-failure').textContent)) bad.push('words: ' + $('#launch-failure').textContent.slice(0, 120));
    if (c.failures % 25 === 0) await rest();
  }
  if (/undefined|NaN|\bnull\b/.test($('#launches-page').textContent)) bad.push('words');
  return { c, bad: bad.slice(0, 12) }; }"""


@pytest.mark.parametrize("width,height", WIDTHS + [(1280, 620), (1920, 1000)])
def test_everything_fits_and_what_a_press_opens_is_in_view(browser, base_url, width, height):
    context, pg = launches_page(browser, base_url, width, height)
    try:
        rows = pg.locator(".st-ln-item")
        assert pg.locator(".st-ln-item:visible").count() == 10 < rows.count()
        got = pg.evaluate(PRESS)
        assert got["bad"] == []
        assert got["c"] == {"launches": rows.count()}
        expect(pg.locator("#launch-all")).to_be_hidden()
        assert pg.errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width,height", WIDTHS + [(1280, 620), (1920, 1000)])
def test_every_rocket_and_failure_fits_and_is_in_view_when_pressed(browser, base_url, width, height):
    context, pg = rockets_page(browser, base_url, width, height)
    try:
        got = pg.evaluate(PRESS)
        assert got["bad"] == []
        assert got["c"] == pg.evaluate("({rockets: sattrackLaunches.records.rockets.length, failures: sattrackLaunches.records.failures.length})")
        assert pg.errors == []
    finally:
        context.close()


def test_the_rockets_page_jumps_to_its_two_parts_and_names_each_launchs_page(browser, base_url):
    context, pg = rockets_page(browser, base_url)
    try:
        for ident, part in (("launch-go-failures", "launches-failures"), ("launch-go-rockets", "launches-reliability")):
            pg.locator(f"#{ident}").click()
            expect(pg.locator(f"#{part} h2")).to_be_in_viewport()
        for ident in ("launch-flight-page", "launch-failure-page"):
            href = pg.locator(f"#{ident}").get_attribute("href")
            assert re.fullmatch(r"/events/launches/(19|20)\d\d-[a-z0-9-]+", href) and pg.request.get(base_url + href).status == 200
        assert pg.errors == []
    finally:
        context.close()


def test_the_introductions_tabs_and_their_buttons(browser, base_url):
    context, pg = launches_page(browser, base_url)
    try:
        for key in ("why", "how", "firm", "from"):
            pg.locator(f"#launch-tab-{key}").click()
            expect(pg.locator(f"#launch-pane-{key}")).to_be_visible()
            assert pg.locator("#launches-about [role=tabpanel]:visible").count() == 1
        pg.keyboard.press("ArrowRight")   # round to the first
        expect(pg.locator("#launch-tab-why")).to_be_focused()
        expect(pg.locator("#launch-pane-why")).to_be_visible()
        pg.locator("#launch-go-next").click()
        expect(pg.locator("#launches-next h2")).to_be_in_viewport()
        pg.locator("#launch-go-last").click()   # these two open Rockets and failures at what they name
        expect(pg).to_have_url(re.compile(r"/events/launches/rockets\?failure="))
        ready(pg)
        tag = parse_qs(urlsplit(pg.url).query)["failure"][0]
        lost = pg.evaluate("(t) => sattrackLaunches.records.failures.find((f) => f.launch_tag === t).lost", tag)
        expect(pg.locator("#launch-failure h3")).to_have_text(lost)
        expect(pg.locator("#launch-failure h3")).to_be_in_viewport()
        pg.go_back()
        ready(pg)
        pg.locator("#launch-tab-how").click()
        pg.locator("#launch-go-high").click()
        ready(pg)
        expect(pg.locator("#launches-failures h2")).to_be_in_viewport()
        assert pg.errors == []
    finally:
        context.close()


def test_the_filters_narrow_the_list_together(browser, base_url):
    context, pg = launches_page(browser, base_url)
    held = pg.evaluate("[...document.querySelectorAll('.st-ln-item')].map(e => [e.dataset.purpose, e.dataset.group])")
    listed = "[...document.querySelectorAll('.st-ln-item')].filter(e => !e.hidden).map(e => [e.dataset.purpose, e.dataset.group])"
    count = pg.locator("#launch-count strong")
    try:
        purpose, group = max(set(map(tuple, held)), key=held_count(held))
        pg.locator("#launch-purpose").select_option(purpose)
        both = [h for h in held if h[0] == purpose]
        assert pg.evaluate(listed) == both[:10]
        expect(count).to_have_text(re.compile(rf"^{len(both)} launch"))
        pg.locator("#launch-rocket").select_option(group)
        both = [h for h in both if h[1] == group]
        assert pg.evaluate(listed) == both[:10] and pg.locator(".st-ln-dt:visible").count() == 1
        expect(count).to_have_text(re.compile(rf"^{len(both)} launch"))
        # each filter counts what the other leaves, and offers nothing that would empty the list
        for value, text, off in pg.evaluate("[...document.querySelector('#launch-purpose').options].map(o => [o.value, o.text, o.disabled])"):
            n = sum(h[1] == group and value in ("", h[0]) for h in held)
            assert text.endswith(f"({n})") and off == (n == 0), (value, text)
        pg.locator("#launch-clear").click()
        expect(count).to_have_text(f"{len(held)} launches")
        expect(pg.locator("#launch-clear")).to_be_hidden()
        quick = pg.locator("[id^=launch-quick-]")
        assert quick.count() >= 1
        for i in range(quick.count()):
            quick.nth(i).click()
            expect(quick.nth(i)).to_have_attribute("aria-pressed", "true")
            want = quick.nth(i).evaluate("b => [b.dataset.purpose || '', b.dataset.rocket || '']")
            assert pg.evaluate(listed) == [h for h in held if want[0] in ("", h[0]) and want[1] in ("", h[1])][:10]
        assert pg.errors == []
    finally:
        context.close()


def held_count(held):
    return lambda pair: (held.count(list(pair)), pair)


def test_the_globe_turns_on_a_press_and_never_from_scrolling(browser, base_url):
    """Owner, 27 Dec 2026: scrolling that drives the picture "can be distracting"."""
    context, pg = launches_page(browser, base_url)
    where = "() => { const c = sattrackLaunches.globe.cam; return [c.lat, c.lon, c.zoom].map((v) => +v.toFixed(3)); }"
    try:
        still = pg.evaluate(where)
        for by in (300, 300, 600, 900, -900, -1200):
            pg.mouse.wheel(0, by)
            pg.wait_for_timeout(150)
        pg.wait_for_timeout(700)
        assert pg.evaluate(where) == still
        # a press turns it. The sample has pad positions for a few launches only: one with a pad, away from the first view
        pg.evaluate("""() => { document.querySelector('#launch-all').click();
            const c = JSON.parse(document.querySelector('#launches-page').dataset.config).globe.launches, on = c[sattrackLaunches.launch];
            [...document.querySelectorAll('.st-ln-item')].find(e => c[e.dataset.launch] && (!on || c[e.dataset.launch].site !== on.site)).querySelector('.st-ln-ro').click(); }""")
        pg.wait_for_timeout(1500)
        assert pg.evaluate(where) != still
        assert pg.errors == []
    finally:
        context.close()


MARKS = """() => { const r = document.querySelector('#launches-globe').getBoundingClientRect(), c = JSON.parse(document.querySelector('#launches-page').dataset.config).globe.launches;
    const on = c[sattrackLaunches.launch], listed = [...document.querySelectorAll('.st-ln-item')];
    const chosen = [document.querySelector('#launch-purpose').value, document.querySelector('#launch-rocket').value];
    const fits = listed.filter((e) => (!chosen[0] || e.dataset.purpose === chosen[0]) && (!chosen[1] || e.dataset.group === chosen[1]));
    return sattrackLaunches.sites.map((m) => ({ x: r.left + m.x, y: r.top + m.y, ids: m.ids, own: !!on && m.ids.includes(on.site),
        launches: fits.map((e) => e.dataset.launch).filter((i) => c[i] && m.ids.includes(c[i].site)) })); }"""
OPEN = "document.querySelector('.st-ln-ro[aria-expanded=true]').parentNode.dataset.launch"


def globe_in_view(pg):
    """The globe under the top bar, turned as far as it goes: its markers stand still."""
    pg.evaluate("document.querySelector('#launches-globe').scrollIntoView({block: 'center', behavior: 'instant'})")
    before = None
    for _ in range(40):
        now = pg.evaluate("sattrackLaunches.sites.map((m) => [Math.round(m.x), Math.round(m.y)].join()).join(' ')")
        if now and now == before:
            return
        before = now
        pg.wait_for_timeout(250)
    raise AssertionError("the globe is still turning")


def the_open_launch_is_in_sight(pg):
    """Its row is on screen, below the top bar and, on a phone, below the globe that stays above the list and above the menu."""
    return pg.evaluate("""() => { const row = document.querySelector('.st-ln-ro[aria-expanded=true]').getBoundingClientRect(), pane = document.querySelector('.st-ln-lf').getBoundingClientRect();
        const beside = row.left >= pane.right - 20, nav = document.querySelector('.st-nav'), low = nav && getComputedStyle(nav).position === 'fixed' ? innerHeight - nav.offsetHeight : innerHeight;
        return row.top >= (beside ? 40 : pane.bottom - 2) && row.top < low - 60; }""")


@pytest.mark.parametrize("width,height", [(1366, 900), (390, 844), (320, 700)])
def test_pressing_a_launch_site_opens_its_launches_in_turn(browser, base_url, width, height):
    """Owner, 29 Dec 2026: the launch sites on the globe can be pressed, not only the list."""
    context, pg = launches_page(browser, base_url, width, height)
    said, press = pg.locator("#launch-here span"), pg.touchscreen.tap if width < 500 else pg.mouse.click
    try:
        # the sample has few pads, so start from a launch without one: then every marker in sight is another site
        globe_in_view(pg)
        others = [m for m in pg.evaluate(MARKS) if not m["own"]]
        assert others and all(m["launches"] for m in others)
        m = max(others, key=lambda m: len(m["launches"]))
        press(m["x"] + 12, m["y"] - 12)   # beside the dot, inside the 44 px a finger needs
        assert pg.evaluate(OPEN) == m["launches"][0] and the_open_launch_is_in_sight(pg)   # the soonest
        n = len(m["launches"])
        expect(said).to_contain_text(f"1 of {n} from " if n > 1 else "The only launch listed from ")
        for i in range(1, n):
            pg.locator("#launch-here-next").click()
            assert pg.evaluate(OPEN) == m["launches"][i] and the_open_launch_is_in_sight(pg)
            expect(said).to_contain_text(f"{i + 1} of {n} from ")
        if n > 1:
            expect(pg.locator("#launch-here-next")).to_be_disabled()
            pg.locator("#launch-here-prev").click()
            assert pg.evaluate(OPEN) == m["launches"][n - 2]
        # and the other way: a row lights its own site's marker
        pg.wait_for_timeout(300)
        assert pg.evaluate("document.querySelectorAll('.st-ln-mk[aria-pressed=true]:not([hidden])').length") == 1
        assert pg.evaluate("[...document.querySelectorAll('.st-ln-mk')].every(b => b.hidden || (b.offsetWidth >= 44 && b.offsetHeight >= 44))")
        assert pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1") and pg.errors == []
    finally:
        context.close()


def test_a_drag_or_a_press_beside_the_sites_chooses_nothing_and_the_far_side_has_no_markers(browser, base_url):
    context, pg = launches_page(browser, base_url, 1366, 900)
    try:
        globe_in_view(pg)
        first, marks = pg.evaluate(OPEN), pg.evaluate(MARKS)
        m = next(m for m in marks if not m["own"])
        pg.mouse.move(m["x"], m["y"])
        expect(pg.locator(".st-ln-tip")).to_contain_text(f"{len(m['launches'])} launch")
        assert pg.evaluate("getComputedStyle(document.querySelector('.st-la-globe')).cursor") == "pointer"
        pg.mouse.down()   # a drag from a marker turns the globe and opens nothing, though it ends on it
        pg.mouse.move(m["x"] + 90, m["y"], steps=6)
        pg.mouse.move(m["x"], m["y"], steps=6)
        pg.mouse.up()
        assert pg.evaluate(OPEN) == first
        r = pg.evaluate("(() => { const r = document.querySelector('#launches-globe').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
        clear = next((x, y) for x in range(40, int(r[2]) - 40, 30) for y in range(40, int(r[3]) - 40, 30)
                     if all((r[0] + x - m["x"]) ** 2 + (r[1] + y - m["y"]) ** 2 > 60 ** 2 for m in pg.evaluate(MARKS)))
        pg.mouse.click(r[0] + clear[0], r[1] + clear[1])
        assert pg.evaluate(OPEN) == first
        # every marker offered is on the near side: the angle from the globe's centre of view is under 90 degrees
        far = pg.evaluate("""() => { const c = JSON.parse(document.querySelector('#launches-page').dataset.config).globe.launches, cam = sattrackLaunches.globe.cam, d = Math.PI / 180;
            const by = new Map(Object.values(c).map((o) => [o.site, o.at])), shown = new Set(sattrackLaunches.sites.flatMap((m) => m.ids));
            return [...by].map(([s, [a, b]]) => [shown.has(s), Math.sin(a * d) * Math.sin(cam.lat * d) + Math.cos(a * d) * Math.cos(cam.lat * d) * Math.cos((b - cam.lon) * d)]); }""")
        assert all(near > 0 for shown, near in far if shown) and any(near < 0 and not shown for shown, near in far)
        assert pg.errors == []
    finally:
        context.close()


def test_the_markers_follow_the_filters(browser, base_url):
    context, pg = launches_page(browser, base_url, 1366, 900)
    try:
        globe_in_view(pg)
        every = {i for m in pg.evaluate(MARKS) for i in m["ids"]}
        pg.evaluate("""() => { const c = JSON.parse(document.querySelector('#launches-page').dataset.config).globe.launches;   // a rocket with a known site
            const e = [...document.querySelectorAll('.st-ln-item')].find((e) => c[e.dataset.launch]), s = document.querySelector('#launch-rocket');
            s.value = e.dataset.group; s.dispatchEvent(new Event('change', { bubbles: true })); }""")
        for _ in range(20):   # the next frame drawn, slow without a graphics card
            now = pg.evaluate(MARKS)
            if now and all(m["launches"] for m in now):
                break
            pg.wait_for_timeout(250)
        assert now and all(m["launches"] for m in now) and {i for m in now for i in m["ids"]} != every
        assert pg.errors == []
    finally:
        context.close()


def test_the_keyboard_reaches_the_sites_and_shows_a_label(browser, base_url):
    context, pg = launches_page(browser, base_url, 1366, 900)
    try:
        globe_in_view(pg)
        pg.locator("#launch-clear, #launch-quick-0").last.focus()
        for _ in range(12):
            pg.keyboard.press("Tab")
            if pg.evaluate("document.activeElement.matches('.st-ln-mk[aria-pressed=false]')"):
                break
        label = pg.evaluate("document.activeElement.getAttribute('aria-label')")
        expect(pg.locator(".st-ln-tip")).to_be_visible()
        assert re.sub(r"\W", "", pg.locator(".st-ln-tip").inner_text()) == re.sub(r"\W", "", label) and re.search(r", \d+ launch(es)?$", label)
        site = pg.evaluate("+document.activeElement.dataset.site")
        want = next(m["launches"][0] for m in pg.evaluate(MARKS) if site in m["ids"])
        pg.keyboard.press("Enter")
        assert pg.evaluate(OPEN) == want and the_open_launch_is_in_sight(pg)
        pg.wait_for_timeout(1500)
        assert pg.evaluate("document.activeElement.matches('.st-ln-mk:not([hidden])')")   # the focus stays on the marker as the globe turns
        assert pg.errors == []
    finally:
        context.close()


def test_a_launch_leads_to_its_rockets_record_and_back(browser, base_url):
    context, pg = launches_page(browser, base_url)
    try:
        pg.locator("#launch-all").click()
        i = pg.evaluate("[...document.querySelectorAll('.st-ln-item')].findIndex(e => e.querySelector('[id^=launch-record-]'))")
        pg.locator(f"#launch-row-{i}").click()
        pg.locator(f"#launch-record-{i}").click()
        expect(pg).to_have_url(re.compile(r"/events/launches/rockets\?rocket="))
        ready(pg)
        name = parse_qs(urlsplit(pg.url).query)["rocket"][0]
        expect(pg.locator(".st-ln-vd h3")).to_have_text(name)
        expect(pg.locator(".st-ln-vd h3")).to_be_in_viewport()
        pg.locator("#launch-rocket-next").click()
        expect(pg).to_have_url(re.compile(r"/events/launches\?launch="))
        ready(pg)
        assert pg.evaluate(OPEN) == parse_qs(urlsplit(pg.url).query)["launch"][0]
        assert pg.locator(".st-ln-ro[aria-expanded=true]").locator("xpath=..").locator("[id^=launch-record-]").get_attribute("href").endswith(quote(name))
        expect(pg.locator(".st-ln-ro[aria-expanded=true]")).to_be_in_viewport()
        assert pg.errors == []
    finally:
        context.close()


def test_choosing_a_rocket_shows_its_record(browser, base_url):
    context, pg = rockets_page(browser, base_url)
    flown = "[...document.querySelectorAll('#launch-rockets-many .st-ln-vh small')].map(e => +e.textContent.replace(/\\D/g, ''))"
    try:
        doc = pg.evaluate("sattrackLaunches.records")
        pg.locator("#launch-order-1").click()
        got = pg.evaluate(flown)
        assert got == sorted(got, reverse=True) and len(got) == sum(v["flights"] >= doc["enough_flights"] for v in doc["rockets"])
        pg.locator("#launch-order-0").click()
        assert pg.evaluate(flown) == [v["flights"] for v in doc["rockets"] if v["flights"] >= doc["enough_flights"]]
        fresh = sum(v["flights"] < doc["enough_flights"] for v in doc["rockets"])
        pg.locator("#launch-rockets-all").click()
        expect(pg.locator("#launch-rockets-new .st-ln-vh")).to_have_count(fresh)
        for v in (max(doc["rockets"], key=lambda v: v["failures"]), max(doc["rockets"], key=lambda v: len(v["versions"]))):
            pg.locator(f"#launch-rocket-{v['rank']}").click()
            expect(pg.locator(".st-ln-vd h3")).to_have_text(v["rocket"])
            expect(pg.locator(".st-ln-vd .st-ln-n")).to_contain_text(f"{v['flights']:,} flight")
            for which, date in (("first", v["first_flight"]), ("latest", v["last_flight"])):
                expect(pg.locator(f"#launch-rocket-{which}")).to_contain_text(re.compile(rf"^{int(date[8:10])} \w{{3}} {date[:4]}$"))
            if len(v["versions"]) > 1:
                more, rows = pg.locator("#launch-rocket-more"), pg.locator(".st-ln-vb > span:nth-child(odd)")
                expect(rows.first).to_be_hidden()
                more.click()
                expect(rows).to_have_count(len(v["versions"]))
                expect(rows.last).to_be_visible()
                more.click()
                expect(rows.first).to_be_hidden()
        worst = max(doc["rockets"], key=lambda v: v["failures"])
        pg.locator(f"#launch-rocket-{worst['rank']}").click()
        lost = {f["launch_tag"]: f["lost"] for f in doc["failures"]}[worst["failed_flights"][-1]["launch_tag"]]
        assert worst["failures"] < worst["flights"]
        pg.locator("#launch-flights-failed").click()   # its failures are one press away, then lead to the picture of every failure
        pg.locator("#launch-flight-line").press("End")
        expect(pg.locator("#launch-flight h4")).to_have_text(lost)
        expect(pg.locator("#launch-flight h4")).to_be_in_viewport()
        pg.locator("#launch-flight-failure").click()
        expect(pg.locator("#launch-failure h3")).to_have_text(lost)
        expect(pg.locator("#launch-failure h3")).to_be_in_viewport()
        assert pg.errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
def test_a_rockets_flights_can_be_stepped_through_and_its_failures_alone(browser, base_url, width, height):
    context, pg = rockets_page(browser, base_url, width, height)
    where, head = pg.locator("#launch-flight-where"), pg.locator("#launch-flight h4")
    try:
        doc = pg.evaluate("sattrackLaunches.records")
        v = max((v for v in doc["rockets"] if 1 < v["failures"] < v["flights"] - 2), key=lambda v: v["flights"])
        lost, bad, n = {f["launch_tag"]: f["lost"] for f in doc["failures"]}, v["failed_flights"], v["flights"]
        title = lambda i: lost.get(v["launches"][i - 1]["launch_tag"]) or v["launches"][i - 1]["name"]  # noqa: E731
        pg.locator(f"#launch-rocket-{v['rank']}").click()
        expect(where).to_have_text(f"Flight {n:,} of {n:,}")   # the newest first
        expect(head).to_have_text(title(n))
        expect(pg.locator("#launch-flight-next")).to_be_disabled()
        pg.locator("#launch-flight-prev").click()
        expect(head).to_have_text(title(n - 1))
        expect(head).to_be_in_viewport()
        pg.locator("#launch-flight-next").click()
        expect(where).to_have_text(f"Flight {n:,} of {n:,}")
        line = pg.locator("#launch-flight-line")
        line.scroll_into_view_if_needed()
        box = line.bounding_box()
        line.click(position={"x": 1, "y": box["height"] / 2})
        got = int(re.search(r"[\d,]+", where.inner_text())[0].replace(",", ""))
        assert got <= max(1, round(n * 3 / box["width"]))   # the line pressed is the flight shown
        line.press("End")
        expect(where).to_have_text(f"Flight {n:,} of {n:,}")
        line.press("ArrowLeft")
        expect(where).to_have_text(f"Flight {n - 1:,} of {n:,}")
        pg.locator("#launch-flights-failed").click()   # only those that failed, from the nearest
        line.press("End")
        for k in range(len(bad), 0, -1):
            expect(where).to_have_text(f"Failure {k} of {len(bad)}")
            expect(head).to_have_text(lost[bad[k - 1]["launch_tag"]])
            expect(pg.locator("#launch-flight .st-ln-fo")).to_contain_text("Failed")
            if k > 1:
                pg.locator("#launch-flight-prev").click()
        expect(pg.locator("#launch-flight-prev")).to_be_disabled()
        pg.locator("#launch-flights-all").click()   # stays on that flight
        expect(where).to_have_text(f"Flight {bad[0]['flight_number']:,} of {n:,}")
        assert pg.errors == []
    finally:
        context.close()


def test_the_failures_can_be_narrowed_stepped_and_pressed(browser, base_url):
    context, pg = rockets_page(browser, base_url)
    where = pg.locator("#launch-fail-where")
    try:
        doc = pg.evaluate("sattrackLaunches.records")
        fails = doc["failures"]
        for g in range(len(doc["groups"])):
            mine = [f for f in fails if f["group"] == g]
            if mine:
                pg.locator(f"#launch-why-{g + 1}").click()
                expect(where).to_have_text(re.compile(rf" of {len(mine)}$"))
        pg.locator("#launch-why-0").click()
        pg.locator("#launch-since-2000").click()
        expect(where).to_have_text(re.compile(rf" of {sum(f['launch_date'] >= '2000' for f in fails)}$"))
        pg.locator("#launch-since-0").click()
        pg.locator("#launch-worth-new").click()
        head = pg.locator("#launch-failure h3")
        expect(head).to_have_text(fails[-1]["lost"])
        expect(pg.locator("#launch-fail-next")).to_be_disabled()
        pg.locator("#launch-fail-prev").click()
        expect(head).to_have_text(fails[-2]["lost"])
        pg.locator("#launch-fail-next").click()
        expect(head).to_have_text(fails[-1]["lost"])
        pg.locator("#launch-worth-most").click()
        assert max(f["payload_count"] for f in fails) == next(f["payload_count"] for f in fails if f["lost"] == head.inner_text())
        pg.locator(".st-ln-cb canvas").click(position={"x": 6, "y": 200})   # the left edge: the first years
        assert int(re.search(r"\d{4}", pg.locator("#launch-failure .st-ln-fine").first.inner_text())[0]) < 1962
        assert pg.errors == []
    finally:
        context.close()


def test_searching_the_failures(browser, base_url):
    context, pg = rockets_page(browser, base_url)
    rows = pg.locator("button.st-ln-tr")
    try:
        assert rows.count() == 8
        pg.locator("#launch-found-more").click()
        assert rows.count() == 38
        pg.locator("#launch-find").fill("challenger")
        expect(rows).to_have_count(1)
        rows.first.click()
        expect(pg.locator("#launch-failure")).to_contain_text("All seven people aboard died.")
        expect(pg.locator("#launch-failure h3")).to_be_in_viewport()
        pg.locator("#launch-find").fill("no such rocket")
        expect(pg.locator(".st-ln-tb")).to_contain_text("Nothing matches")
        assert pg.errors == []
    finally:
        context.close()


def test_the_copy_buttons_copy_what_they_say(browser, base_url):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    context.add_init_script("Object.defineProperty(navigator, 'clipboard', {value: {writeText: async (t) => { window.copied = t; }}})")
    pg = context.new_page()
    try:
        pg.goto(base_url + "/events/launches", wait_until="domcontentloaded")
        ready(pg)
        copy = pg.locator("[id^=launch-copy-]:visible")
        while not copy.count():   # the first listed with a time
            pg.locator(".st-ln-item:has([id^=launch-copy-]) .st-ln-ro").first.click()
        rocket = pg.locator(".st-ln-ro[aria-expanded=true] b").inner_text()
        copy.click()
        expect(copy).to_have_text("Copied, with sources")
        assert rocket in pg.evaluate("window.copied") and "Launch Library 2" in pg.evaluate("window.copied")
        pg.goto(base_url + "/events/launches/rockets", wait_until="domcontentloaded")
        ready(pg)
        pg.locator("#launch-find").fill("falcon 9")
        pg.locator("#launch-found-copy").click()
        expect(pg.locator("#launch-found-copy")).to_have_text(re.compile(r"^Copied \d+ rows?$"))
        lines = pg.evaluate("window.copied").split("\n")
        assert lines[0].startswith("Date\tRocket\t") and "GCAT" in lines[-1]
        assert f"Copied {len(lines) - 2} row" in pg.locator("#launch-found-copy").inner_text()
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
    page.locator(".st-ln-item:has(.st-la-go) .st-ln-ro").first.click()
    link = page.locator(".st-la-go:visible")
    # the sample's launches are of December 2026, so against a later real clock the countdown says the time has passed
    expect(page.locator(".st-ln-cd[data-net]:visible")).to_have_text(re.compile(r"^(In \d+ (days? \d+ h|h \d+ min|min \d+ s)|Lift-off time has passed)$"))
    with page.expect_download() as got:
        link.click()
    assert re.fullmatch(r"launch-2\d{3}-\d\d-\d\d\.ics", got.value.suggested_filename)
    assert [e for e in page.errors if ".ics (net::ERR_ABORTED)" not in e] == []   # how Chromium reports a download


def test_a_press_before_the_script_is_in_is_kept(browser, base_url):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    pg = context.new_page()
    held = []
    pg.route(re.compile(r"launches_page\.js"), lambda route: held.append(route))
    try:
        pg.goto(base_url + "/events/launches", wait_until="domcontentloaded")
        pg.locator("#launch-row-1").click(timeout=TIMEOUT)
        for _ in range(40):
            if held:
                break
            pg.wait_for_timeout(100)
        held[0].continue_()
        expect(pg.locator("#launch-more-1")).to_be_visible(timeout=TIMEOUT)
    finally:
        context.close()


def test_without_webgl_the_words_still_work(browser, base_url):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    context.add_init_script("HTMLCanvasElement.prototype.getContext = () => null")
    pg = context.new_page()
    try:
        pg.goto(base_url + "/events/launches", wait_until="domcontentloaded")
        expect(pg.locator("#launches-globe .st-la-msg")).to_be_visible(timeout=TIMEOUT)
        pg.locator("#launch-row-1").click()
        expect(pg.locator("#launch-more-1")).to_be_visible()
    finally:
        context.close()


def test_the_launches_row_opens_the_list(page, base_url):
    page.goto(base_url + "/events", wait_until="domcontentloaded")
    row = page.locator("#events-card-launch-go")
    expect(row).to_be_visible(timeout=TIMEOUT)
    expect(row).to_contain_text("See launches")
    row.click()
    expect(page).to_have_url(re.compile(r"/events/launches$"), timeout=TIMEOUT)
    expect(page.locator("#launches-title")).to_have_text(TITLE, timeout=TIMEOUT)
    expect(page.locator("#nav-events")).to_have_class(re.compile(r"\bactive\b"))
    page.locator("#launches-crumbs a").click()
    expect(page.locator("#events-title")).to_have_text("Events", timeout=TIMEOUT)
    assert page.errors == []


def test_the_four_tabs_lead_to_the_four_pages(page, base_url):
    """One subject with four tabs, in the same order on each page (owner, 30 Dec 2026)."""
    seen = None
    for key, path, title in (("up", "/events/launches", TITLE), ("every", "/events/launches/every", "Every launch since 1957"),
                             ("rockets", "/events/launches/rockets", "Rockets and failures"), ("left", "/explore/launches", re.compile("."))):
        page.goto(base_url + ("/events/launches" if key != "up" else "/explore/launches"), wait_until="domcontentloaded")
        page.locator(f"#st-topic-launches-{key}").click(timeout=TIMEOUT)
        expect(page).to_have_url(base_url + path, timeout=TIMEOUT)
        expect(page.locator("#page-content h1").first).to_have_text(title, timeout=TIMEOUT)
        expect(page.locator(f"#st-topic-launches-{key}")).to_have_attribute("aria-current", "page")
        tabs = page.locator(".st-topics a").all_inner_texts()
        assert seen in (None, tabs)
        seen = tabs
    assert seen == ["Coming up", "Every launch", "Rockets and failures", "Left in orbit"] and page.errors == []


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
