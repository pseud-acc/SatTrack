"""E2E: past launches (D-143): Launches > Every launch, where one search and one set of choices drive the globe and the list, and the
page of one launch. On the sample: every launch that failed since 1957, every launch from 2022, and a few older ones with their objects.

- At seven widths: no sideways scrolling, nothing cut off, no script errors, no missing words; at one of them every link on a launch's page answers.
- The globe is one size and in one place: still, playing, whatever is chosen, on every launch's page (the owner, 30 Dec 2026).
- Every control works (CONTROLS names the test for each; test_production_controls.py checks none is missing).
Runs headless (conftest), offline.
"""
import re

import pytest
from playwright.sync_api import expect

TIMEOUT = 60_000
# One size each side of every width a rule changes at on these pages: 08_launch_history.css at 360 (360 itself is on the
# narrow side), 820, 1000 and 1100 px; the script's one-column layout at 820; 04_shell.css at 340, 360, 768, 900, 1024
# and 1100. Each is a fresh load, never a resize: the script lays some parts out once, by the width it starts at.
# 31 Dec 2026: 900 added (821 to 1000 px was never tested); 1920 dropped (as 1366: no rule above 1100, the words stop
# growing at 1288 px and nothing on the page goes by the window's height).
WIDTHS = [(320, 700), (360, 780), (390, 844), (768, 1024), (900, 900), (1024, 768), (1366, 900)]
LINKS_AT = (1366, 900)   # the size at which test_everything_fits also follows every link of each launch's page
assert LINKS_AT in WIDTHS
EVERY = "/events/launches/every"
# no longer working, with four pieces; a break-up; fifteen objects, some down; a failure with a height; one that rose a metre
PAGES = ("1958-bet", "1961-omi", "2023-102", "2024-f01", "1957-f01")

# Every control on these pages, by its id, with the test here that checks what it does
CONTROLS = {
    r"st-topic-launches-\w+|lv-crumb-\w+": "test_the_way_back_and_the_two_views",
    r"lv-view-(every|countries)": "test_the_way_back_and_the_two_views",
    r"lv-find|lv-all-years|lv-clear-here": "test_a_search_looks_across_every_year_and_what_was_carried",
    r"lv-pick-(by|site|rocket|for|outcome)|lv-clear": "test_the_choices_drive_the_globe_and_the_list_together",
    r"lv-year-(line|before|after|all)|lv-month": "test_the_year_strip_and_the_month",
    r"lv-try-\w+": "test_the_quick_picks",
    r"lv-start|lv-stop|lv-going-\d": "test_the_globe_is_one_size_still_playing_and_on_every_page",
    r"lv-see|lv-group-\w+|lv-set-\d+|lv-more-\d+|lv-every-group": "test_the_list_opens_groups_and_grows",
    r"lv-download": "test_the_list_downloads_as_a_file",
    r"note": "test_the_notes_open_and_shut",
    r"lv-row|lv-key": "test_a_launch_in_the_list_opens_its_page",
    r"lv-lift|lv-tracker|lv-copy": "test_a_launchs_buttons",
    r"lv-life|lv-show-(lines|list)|lv-objects-all": "test_the_lines_and_the_full_list",
    r"lv-(before|after|from-site|in-year|same-rocket|again(-\d)?|coming)|lv-object": "test_everything_fits",   # each answers
    r"lv-data": "test_everything_fits",
}
CONTROLS_JS = """() => [...document.querySelectorAll('.st-lv :is(button, select, input, summary, [tabindex], a[href])')].filter((e) => e.getClientRects().length)
    .map((e) => e.id || (e.matches('.st-lv-in') ? 'note' : e.closest('.st-lv-rows') ? 'lv-row' : e.closest('.st-lv-kc') ? 'lv-key' : e.closest('#lv-objects') ? 'lv-object' : '(no id) ' + e.outerHTML.slice(0, 90)))"""


def ready(pg):
    """The page is drawn. Polled, as the page's security policy allows no wait_for_function."""
    for _ in range(240):
        if pg.evaluate("!!(window.sattrackLaunchHistory && sattrackLaunchHistory.ready && sattrackLaunchHistory.drawn)"):
            return
        pg.wait_for_timeout(250)
    raise AssertionError(pg.evaluate("window.sattrackLaunchHistory ? sattrackLaunchHistory.error || 'not ready' : 'not mounted'"))


@pytest.fixture
def launches(browser, base_url):
    """open(path, width, height) -> the page, ready; every one opened is checked for script errors and closed."""
    contexts = []

    def go(path, width=1366, height=900, wait=True, motion="reduce"):   # less motion: the globe is drawn at once, not eased, which is slow without a graphics card
        context = browser.new_context(viewport={"width": width, "height": height}, has_touch=width < 800, reduced_motion=motion)
        contexts.append(context)
        pg = context.new_page()
        pg.errors, context.pg = [], pg
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.goto(base_url + path, wait_until="domcontentloaded")
        if wait:
            ready(pg)
        return pg
    yield go
    errors = [e for c in contexts for e in c.pg.errors]
    for c in contexts:
        c.close()
    assert errors == []


def shown(pg):
    return pg.evaluate("sattrackLaunchHistory.shown()")


# The globe as drawn: the canvas's size, and the Earth's centre and radius in it. The camera's own zoom has to stand still too
SIZE = """() => { const c = document.querySelector('.st-lv-sky canvas'), f = sattrackLaunchHistory.frame(), g = sattrackLaunchHistory.globe;
    if (g.ctr[0] !== f.x || g.ctr[1] !== f.y || g.R !== f.r) return ['drawn at another size', g.ctr, g.R, f];
    return [c.clientWidth, c.clientHeight, c.offsetTop, ...g.ctr, g.R, g.cam.zoom].map((v) => Math.round(v * 100) / 100); }"""
FITS = """() => { const W = document.documentElement.clientWidth, out = [];
    if (document.documentElement.scrollWidth > W + 1) out.push('page wider');
    for (const e of document.querySelectorAll('.st-lv *')) {
        if (e.closest('svg, .x-tablewrap')) continue; const r = e.getBoundingClientRect(); if (!r.width || !e.checkVisibility()) continue;
        if (r.right > W + 1 || r.left < -1) out.push('off ' + e.className + ' ' + e.id);
        if (/^(BUTTON|A|TD|TH|DD|DT|H1|H2|H3|P)$/.test(e.tagName) && !e.matches('.st-lv-in, :has(.st-lv-in)') && e.clientWidth && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') out.push('cut ' + e.className + ' ' + e.textContent.slice(0, 30)); }
    for (const t of document.querySelectorAll('.st-lv svg text')) { const r = t.getBoundingClientRect(); if (r.width && (r.right > W + 1 || r.left < -1)) out.push('off svg ' + t.textContent); }
    if (/undefined|NaN|\\bnull\\b|Infinity/.test(document.querySelector('.st-lv').innerText)) out.push('words');
    return out.slice(0, 8); }"""


@pytest.mark.parametrize("width,height", WIDTHS)
def test_everything_fits(launches, base_url, width, height):
    """At the laptop size, every link on each launch's page also answers (31 Dec 2026: folded in from
    test_every_link_on_a_launchs_page_answers, which loaded the same five pages again to read their links; the links
    are read once the script has drawn the page, so those it writes are among them)."""
    seen = set()
    for path in (EVERY, EVERY + "?q=falcon&group=site", EVERY + "?q=nosuchthing", EVERY + "?view=countries", *(f"/events/launches/{s}" for s in PAGES)):
        pg = launches(path, width, height, wait="countries" not in path)
        if "countries" in path:
            expect(pg.locator("#lv-title")).to_be_visible(timeout=TIMEOUT)
        assert pg.evaluate(FITS) == [], path
        assert pg.evaluate("document.querySelectorAll('.st-lv h1').length") == 1
        if (width, height) == LINKS_AT and path.rsplit("/", 1)[1] in PAGES:
            hrefs = pg.evaluate("[...document.querySelectorAll('.st-lv a')].map((a) => a.getAttribute('href'))")
            assert hrefs, f"{path}: no link was read"
            for href in hrefs:
                if href not in seen:
                    seen.add(href)
                    assert href.startswith("/") and pg.request.get(base_url + href).status == 200, (path, href)
    if (width, height) == LINKS_AT:
        assert len(seen) > 15, "fewer links than a launch's pages have"


@pytest.mark.parametrize("width,height", [(1366, 900), (390, 844), (320, 700)])
def test_the_globe_is_one_size_still_playing_and_on_every_page(launches, width, height):
    """The owner, 30 Dec 2026: "The globe changes size and aspect ratio with each launch - make sure it's fixed as the animation plays -
    and the size matches the static version"."""
    pg = launches(EVERY, width, height, motion="no-preference")
    size = pg.evaluate(SIZE)
    where = "() => ['#lv-play', '#lv-month', '.st-lv-kc', '#lv-see', '#lv-years', '#lv-list'].map((s) => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, Math.round(r.top + scrollY), r.height].join(); })"
    held = pg.evaluate(where)
    pg.locator("#lv-start").click()
    expect(pg.locator("#lv-stop")).to_be_visible()
    for _ in range(6):
        pg.wait_for_timeout(300)
        assert pg.evaluate(SIZE) == size and pg.evaluate(where) == held   # neither the globe nor a control moves while it plays
        assert pg.evaluate(FITS) == []
    expect(pg.locator("#lv-left")).to_have_text(re.compile(r"^[\d,]+ of [\d,]+ have left$"))
    if width > 800:
        assert pg.locator("#lv-stop").evaluate("b => b === document.activeElement")
    pg.locator("#lv-stop").click()
    expect(pg.locator("#lv-start")).to_be_visible()
    for path in (EVERY + "?year=all", EVERY + "?rocket=Falcon 9", *(f"/events/launches/{s}" for s in PAGES)):
        other = launches(path, width, height)
        other.wait_for_timeout(300)
        got = other.evaluate(SIZE)
        assert got[:2] + got[3:] == size[:2] + size[3:], path   # the same canvas, centre and radius (not how far down a phone's page it is)
        if "every" not in path:
            other.locator("#lv-lift").click()
            assert other.evaluate("sattrackLaunchHistory.lifting()")
            other.wait_for_timeout(600)
            assert other.evaluate(SIZE) == got, path
    first = pg.locator("[id^=lv-going-]").first
    first.click()   # one kind of path alone, and all again
    expect(first).to_have_attribute("aria-pressed", "true")
    first.click()
    expect(first).to_have_attribute("aria-pressed", "false")


def test_the_globe_never_moves_from_scrolling_and_a_site_on_it_can_be_pressed(launches):
    pg = launches(EVERY)
    where = "() => { const c = sattrackLaunchHistory.globe.cam; return [c.lat, c.lon, c.zoom].map((v) => +v.toFixed(2)); }"
    still = pg.evaluate(where)
    for by in (300, 600, -300, -600):
        pg.mouse.wheel(0, by)
        pg.wait_for_timeout(120)
    pg.wait_for_timeout(500)
    assert pg.evaluate(where) == still
    site = pg.evaluate("""() => { const box = document.querySelector('.st-lv-sky canvas').getBoundingClientRect();
        for (const o of document.querySelector('#lv-pick-site').options) { const s = o.value && sattrackLaunchHistory.siteAt(o.value);
            if (s && s[2]) return [o.value, box.left + s[0], box.top + s[1]]; } }""")
    assert site, "no launch site is in sight"
    pg.mouse.click(site[1], site[2])
    assert pg.locator("#lv-pick-site").input_value() != ""   # that site, or one under the same finger
    chosen = pg.locator("#lv-pick-site").input_value()
    expect(pg.locator("#lv-rows .st-lv-rows tbody tr").first).to_contain_text(chosen)
    # a drag that starts there turns the globe and chooses nothing new
    pg.locator("#lv-clear").click()
    pg.mouse.move(700, 400)
    pg.mouse.down()
    pg.mouse.move(820, 430, steps=5)
    pg.mouse.up()
    expect(pg.locator("#lv-pick-site")).to_have_value("")


def test_one_lost_on_the_pad_is_listed_but_never_counted_or_drawn(launches):
    pg = launches(EVERY + "?q=discoverer-0")   # the list writes "Discoverer 0"
    got = shown(pg)
    assert got["listed"] >= 1 and got["flown"] == 0
    expect(pg.locator("#lv-rows")).to_contain_text("Lost before lift-off")
    expect(pg.locator("#lv-play")).to_have_count(0)   # nothing went up, so nothing to play
    pg = launches(EVERY + "?year=all")
    got = shown(pg)
    assert got["listed"] > got["counted"] == got["flown"]
    expect(pg.locator("#lv-found")).to_contain_text("never lifted off")


def test_the_choices_drive_the_globe_and_the_list_together(launches):
    pg = launches(EVERY + "?year=all")
    everything = shown(pg)["counted"]
    for key in ("by", "site", "rocket", "for", "outcome"):
        select = pg.locator(f"#lv-pick-{key}")
        value, said = pg.evaluate("(k) => { const o = document.querySelector('#lv-pick-' + k).options[1]; return [o.value, o.text]; }", key)
        select.select_option(value)
        n = int(re.search(r"\(([\d,]+)\)$", said)[1].replace(",", ""))
        got = shown(pg)
        assert got["counted"] == n and (got["flown"] == n or value == "pad")   # as the choice says; the same launches on the globe
        expect(pg.locator("#lv-found b").first).to_have_text(f"{n:,}")
        expect(pg.locator("#lv-panel h2")).to_contain_text(f"{n:,} launch")
        assert f"{key}=" in pg.url
        pg.locator("#lv-clear").click()
        assert shown(pg)["counted"] == everything and select.input_value() == ""
    # the address holds the choices, so a list can be shared; going back works
    pg.locator("#lv-pick-outcome").select_option("failed")
    pg.reload(wait_until="domcontentloaded")
    ready(pg)
    expect(pg.locator("#lv-pick-outcome")).to_have_value("failed")
    assert 0 < shown(pg)["counted"] < everything


def test_a_search_looks_across_every_year_and_what_was_carried(launches):
    pg = launches(EVERY)
    last = pg.evaluate("""async () => { const c = JSON.parse(document.querySelector('.st-lv').dataset.config), l = await fetch(c.list).then((r) => r.json());
        return Math.max(...l.records.map((r) => +r[l.fields.indexOf('date')].slice(0, 4))); }""")
    assert shown(pg)["years"] == [last, last]   # opens on the current year (owner, 31 Dec 2026)
    this_year = pg.evaluate("new Date().getUTCFullYear()") == last
    assert ("so far" in pg.locator("#lv-panel h2").inner_text()) == this_year
    pg.locator("#lv-find").fill("vanguard")
    pg.wait_for_timeout(1500)
    got = shown(pg)
    assert got["years"] is None and got["listed"] >= 5 and got["names"]
    assert "q=vanguard" in pg.url
    # by the name of something it carried, which the launch's own name doesn't hold
    name = pg.evaluate("""async () => { const c = JSON.parse(document.querySelector('.st-lv').dataset.config), [l, n] = await Promise.all([c.list, c.names].map((u) => fetch(u).then((r) => r.json())));
        const at = l.fields.indexOf('name'), tag = l.fields.indexOf('tag'), other = l.fields.indexOf('other_name'), fleet = l.fields.indexOf('fleet'), own = new Map(l.records.map((r) => [r[tag], [r[at], r[other], l.lists.fleet[r[fleet]]].join(' ')]));
        for (const [t, s] of Object.entries(n.names)) for (const x of s.split('|')) if (/^[A-Za-z]{6,}$/.test(x) && !own.get(t).toLowerCase().includes(x.toLowerCase())) return x; }""")
    pg.locator("#lv-find").fill(name)
    pg.wait_for_timeout(1500)
    for i in range(1, pg.locator("[id^=lv-set-]").count()):   # every year found, not only the newest
        pg.locator(f"#lv-set-{i}").click()
    expect(pg.locator("#lv-rows")).to_contain_text(f"Carried {name}", timeout=TIMEOUT)
    pg.locator("#lv-find").press("Enter")
    pg.wait_for_timeout(900)
    expect(pg.locator("#lv-found")).to_be_in_viewport()
    # nothing matches: the page says so and offers both ways out
    pg.goto(pg.url.split("?")[0] + "?q=vanguard&year=2023", wait_until="domcontentloaded")
    ready(pg)
    expect(pg.locator("#lv-panel h2")).to_have_text("Nothing matches in 2023")
    pg.locator("#lv-all-years").click()
    assert shown(pg)["listed"] >= 5
    pg.locator("#lv-find").fill("no such rocket")
    expect(pg.locator("#lv-panel h2")).to_have_text("Nothing matches")
    pg.locator("#lv-clear-here").click()
    expect(pg.locator("#lv-find")).to_have_value("")
    assert shown(pg)["listed"] > 1000


def test_the_year_strip_and_the_month(launches):
    pg = launches(EVERY)
    year = shown(pg)["years"][0]
    pg.locator("#lv-year-before").click()
    assert shown(pg)["years"] == [year - 1, year - 1]
    pg.locator("#lv-year-after").click()
    assert shown(pg)["years"] == [year, year]
    whole = shown(pg)["listed"]
    pg.locator("#lv-month").select_option("3")
    got = shown(pg)
    assert got["month"] == 3 and 0 < got["listed"] < whole and "month=3" in pg.url
    expect(pg.locator("#lv-start")).to_have_text("Play March")
    line = pg.locator("#lv-year-line")
    line.press("ArrowLeft")
    assert shown(pg)["years"] == [year - 1, year - 1]
    line.scroll_into_view_if_needed()
    box = line.bounding_box()
    pg.mouse.move(box["x"] + box["width"] * .3, box["y"] + 30)   # a drag chooses several years
    pg.mouse.down()
    pg.mouse.move(box["x"] + box["width"] * .6, box["y"] + 30, steps=4)
    pg.mouse.up()
    a, b = shown(pg)["years"]
    assert b - a > 10 and f"year={a}-{b}" in pg.url
    pg.locator("#lv-year-all").click()
    assert shown(pg)["years"] is None and "year=all" in pg.url


def test_the_quick_picks(launches):
    pg = launches(EVERY)
    counts = {}
    for key in ("beyond", "crew", "many", "failed"):
        if not pg.locator(f"#lv-try-{key}").is_visible():   # the sample's launches with a purpose on record include no crew
            assert key == "crew" and "Human spaceflight" not in pg.locator("#lv-pick-for").inner_html()
            continue
        pg.locator(f"#lv-try-{key}").click()
        counts[key] = shown(pg)["listed"]
        assert shown(pg)["years"] is None and counts[key] > 0, key
    expect(pg.locator("#lv-pick-outcome")).to_have_value("failed")
    assert len(set(counts.values())) == len(counts) >= 3


def test_the_list_opens_groups_and_grows(launches):
    pg = launches(EVERY + "?year=all")
    pg.locator("#lv-see").click()
    pg.wait_for_timeout(1200)
    expect(pg.locator("#lv-found")).to_be_in_viewport()
    for key in ("rocket", "site", "by", "year"):
        pg.locator(f"#lv-group-{key}").click()
        expect(pg.locator(f"#lv-group-{key}")).to_have_attribute("aria-pressed", "true")
        assert pg.locator("[id^=lv-set-]").count() >= 5
    rows = pg.locator("#lv-rows tbody tr")
    assert rows.count() == 10   # the newest year is open
    pg.locator("#lv-more-0").click()
    assert rows.count() == 60
    pg.locator("#lv-set-0").click()
    assert rows.count() == 0
    pg.locator("#lv-set-1").click()
    assert rows.count() == 10
    groups = pg.locator("[id^=lv-set-]")
    assert groups.count() == 12
    pg.locator("#lv-every-group").click()
    assert groups.count() > 40
    pg.locator("#lv-every-group").click()
    assert groups.count() == 12


def test_the_list_downloads_as_a_file(launches):
    pg = launches(EVERY + "?outcome=failed&year=2023-2024")
    with pg.expect_download() as got:
        pg.locator("#lv-download").click()
    assert got.value.suggested_filename == "sattrack-launches.csv"
    lines = open(got.value.path(), encoding="utf-8-sig").read().splitlines()
    assert lines[0].startswith("launch,date,name,rocket") and len(lines) == 1 + shown(pg)["listed"]
    assert all("https://www.sattrackapp.com/events/launches/202" in line for line in lines[1:])


def test_a_launch_in_the_list_opens_its_page(launches):
    pg = launches(EVERY + "?q=vanguard")
    pg.wait_for_timeout(1500)
    link = pg.locator("#lv-rows .st-lv-rows a").first
    href, name = link.get_attribute("href"), link.inner_text()
    pg.locator("#lv-rows .st-lv-rows tbody tr").first.locator("td").nth(2).click()   # anywhere on the row
    expect(pg).to_have_url(re.compile(re.escape(href) + "$"), timeout=TIMEOUT)
    expect(pg.locator("h1:visible")).to_contain_text(name, timeout=TIMEOUT)
    pg.go_back()   # and back to the same search
    ready(pg)
    expect(pg.locator("#lv-find")).to_have_value("vanguard")
    pg.locator("#lv-find").fill("vanguard tv3bu")
    pg.wait_for_timeout(1500)
    key = pg.locator(".st-lv-kc a")   # few enough to name beside the globe
    assert 1 <= key.count() <= 4
    key.first.click()
    expect(pg).to_have_url(re.compile(r"/events/launches/1958-f\d+$"), timeout=TIMEOUT)


def test_the_notes_open_and_shut(launches):
    for path in (EVERY, "/events/launches/1958-bet"):
        pg = launches(path)
        notes = pg.locator(".st-lv-in:visible")
        assert notes.count() >= 2
        for i in range(notes.count()):
            notes.nth(i).click()
            pop = pg.locator(".st-lv-pop")
            expect(pop).to_have_count(1)
            assert len(pop.inner_text()) > 30 and pg.evaluate(FITS) == []
            pg.keyboard.press("Escape")
            expect(pop).to_have_count(0)
        notes.first.click()
        pg.locator("h1:visible").click()
        expect(pg.locator(".st-lv-pop")).to_have_count(0)


def test_a_launchs_buttons(launches):
    pg = launches("/events/launches/1958-bet")
    pg.evaluate("Object.defineProperty(navigator, 'clipboard', {value: {writeText: async (t) => { window.copied = t; }}})")
    pg.locator("#lv-copy").click()
    expect(pg.locator("#lv-copy")).to_have_text("Copied the link")
    assert pg.evaluate("window.copied") == "https://www.sattrackapp.com/events/launches/1958-bet"
    pg.locator("#lv-lift").click()
    assert pg.evaluate("sattrackLaunchHistory.lifting()")
    assert pg.evaluate("sattrackLaunchHistory.live") >= 1   # what is still tracked, on its orbit now
    assert re.fullmatch(r"/sat_visualisation#v=1&sat=\d+", pg.locator("#lv-tracker").get_attribute("href"))
    expect(pg.locator(".st-lv-hint:visible")).to_contain_text("High orbits are drawn closer than they are")


def test_the_lines_and_the_full_list(launches):
    pg = launches("/events/launches/2023-102")
    life, said = pg.locator("#lv-life"), pg.locator("#lv-cap")
    life.press("ArrowDown")
    first = said.inner_text()
    life.press("End")
    assert said.inner_text() != first
    box = life.bounding_box()
    pg.mouse.move(box["x"] + 60, box["y"] + 20)
    before = said.inner_text()
    pg.mouse.move(box["x"] + 60, box["y"] + box["height"] - 60)
    assert said.inner_text() != before
    expect(pg.locator("#lv-objects")).to_be_hidden()
    pg.locator("#lv-show-list").click()
    expect(pg.locator("#lv-objects")).to_be_visible()
    expect(life).to_be_hidden()
    more = pg.locator("#lv-objects-all")
    if more.count():
        more.click()
        expect(more).to_be_hidden()
    assert pg.locator("#lv-objects tbody tr:visible").count() == pg.evaluate("JSON.parse(document.querySelector('#lv-data').textContent).objects.length")
    pg.locator("#lv-show-lines").click()
    expect(life).to_be_visible()


def test_the_way_back_and_the_two_views(launches):
    pg = launches("/events/launches/1958-bet")
    expect(pg.locator("#st-topic-launches-every")).to_have_attribute("aria-current", "page")
    pg.locator("#st-topic-launches-every").click()
    expect(pg.locator("#lv-view-every")).to_have_attribute("aria-current", "page", timeout=TIMEOUT)
    pg.locator("#lv-view-countries").click()
    expect(pg.locator("#lv-title")).to_have_text("Who launched the most, since 1957", timeout=TIMEOUT)
    pg.locator("#lv-view-every").click()
    expect(pg.locator("#lv-title")).to_have_text("Every launch since 1957", timeout=TIMEOUT)


def test_without_webgl_the_search_and_the_list_still_work(browser, base_url):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    context.add_init_script("HTMLCanvasElement.prototype.getContext = () => null")
    pg = context.new_page()
    try:
        pg.goto(base_url + EVERY, wait_until="domcontentloaded")
        expect(pg.locator(".st-lv-off")).to_be_visible(timeout=TIMEOUT)
        expect(pg.locator("#lv-rows tbody tr").first).to_be_visible(timeout=TIMEOUT)
        assert pg.locator("#lv-start").count() == 0 and pg.locator("[id^=lv-going-]").count() == 0   # nothing that would do nothing
        pg.locator("#lv-pick-outcome").select_option("failed")
        expect(pg.locator("#lv-found")).to_contain_text("launch")
        pg.goto(base_url + "/events/launches/1958-bet", wait_until="domcontentloaded")
        expect(pg.locator("#lv-life svg")).to_be_visible(timeout=TIMEOUT)
        expect(pg.locator("#lv-lift")).to_be_hidden()
    finally:
        context.close()
