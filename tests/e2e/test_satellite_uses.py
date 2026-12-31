"""E2E: What satellites do (D-144), on the sample (which has four of the six uses: no station, no Landsat or Sentinel).

- The entry page: each choice changes the words, the links and the globe; the place changes the count, which is the number
  of satellites the globe draws lines to.
- A use's page: a tab swaps the words without a new page load, keeps the globe, and works with Back; each satellite in the
  list is found on the globe; the source opens from its ⓘ and closes with Escape.
- Without scripts every word and link still reads, and no control that can't work is shown.
- Nothing runs off the side at the owner's widths; the front page shows its six links once at each width.
"""
import re

import pytest
from playwright.sync_api import expect

TIMEOUT = 30_000
ENTRY = "/what-satellites-do"
WIDTHS = [320, 360, 390, 768, 1024, 1366, 1920]


def drawn(pg):
    expect(pg.locator(".is-drawn")).to_be_attached(timeout=90_000)


def status(pg, key):
    return pg.evaluate(f"() => window.sattrackUses.{key}")


def test_each_choice_turns_the_page_to_it(page, base_url):
    page.goto(base_url + ENTRY, wait_until="load")
    drawn(page)
    choices = page.locator(".wd-six button")
    expect(choices).to_have_count(4)
    for k in range(4):
        b = choices.nth(k)
        key = b.get_attribute("data-use")
        b.click()
        expect(b).to_have_attribute("aria-pressed", "true")
        expect(page.locator(".wd-six [aria-pressed=true]")).to_have_count(1)
        expect(page.locator("[data-said]:visible")).to_have_count(1)
        expect(page.locator(f'[data-said="{key}"]')).to_be_visible()
        assert status(page, "use") == key
        for link in ("#uses-meet", "#uses-track"):
            assert page.request.get(page.locator(link).evaluate("e => e.href").split("#")[0]).status == 200, (key, link)
    assert page.errors == [] and page.offsite == []
    assert page.evaluate("() => window.__cspViolations.length") == 0


def test_the_place_sets_the_count_and_goes_along(page, base_url):
    page.goto(base_url + ENTRY, wait_until="load")
    drawn(page)
    said = page.locator('[data-said="navigation"]')
    expect(said).to_contain_text("above London", timeout=TIMEOUT)
    page.locator("#wd-place").select_option(label="Singapore")
    expect(said).to_contain_text("above Singapore")
    assert int(said.locator("[data-above]").inner_text()) == status(page, "above") > 0
    page.locator("#uses-meet").click()
    page.wait_for_url("**/what-satellites-do/navigation#from=Singapore")
    drawn(page)
    expect(page.locator("#wd-place option:checked")).to_have_text("Singapore")
    expect(page.locator(".wd-lead")).to_contain_text("above Singapore", timeout=TIMEOUT)
    rows = page.locator("[data-signals] tbody tr")
    expect(rows).to_have_count(4, timeout=TIMEOUT)
    for text in rows.all_inner_texts():   # the time is the distance at the speed of light
        km, ms = re.search(r"([\d,]+) km\s+([\d.]+) ms", text).groups()
        assert float(ms) == pytest.approx(int(km.replace(",", "")) / 299.792458, abs=0.06), text
    page.locator('.wd-tabs [data-tab="weather"]').click()   # its words don't depend on a place
    expect(page.locator("label.wd-place")).to_be_hidden(timeout=TIMEOUT)
    assert page.errors == []


def test_a_tab_swaps_the_words_and_keeps_the_globe(page, base_url):
    page.goto(base_url + ENTRY + "/navigation", wait_until="load")
    drawn(page)
    page.evaluate("() => { window.__same = true; }")
    page.locator('.wd-tabs [data-tab="science"]').click()
    expect(page).to_have_url(re.compile("/science$"), timeout=TIMEOUT)
    expect(page.locator("h1")).to_have_text("Satellites that look into space")
    expect(page.locator(".wd-tabs [aria-current=page]")).to_have_attribute("data-tab", "science")
    expect(page).to_have_title(re.compile("telescopes"))
    assert page.evaluate("() => window.__same") is True and status(page, "use") == "science"
    page.go_back()
    expect(page.locator("h1")).to_have_text("Satellites that help you find your way", timeout=TIMEOUT)
    assert page.evaluate("() => window.__same") is True and status(page, "use") == "navigation"
    assert page.errors == []


def test_each_satellite_is_found_and_followed(page, base_url):
    page.goto(base_url + ENTRY + "/science", wait_until="load")
    drawn(page)
    found = page.locator(".wd-list button")
    for k in range(found.count()):
        b = found.nth(k)
        name = b.locator("b").inner_text()
        b.click()
        expect(b).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#uses-track")).to_contain_text(name)
        expect(page.locator(".wd-lead [data-name]")).to_have_text(name)
        expect(b.locator("[data-up]")).to_have_text(re.compile(r"^[\d,]+ km up$"), timeout=TIMEOUT)
        assert status(page, "pick") == k
    page.wait_for_timeout(1500)   # the path from the worker is drawn
    assert page.errors == []


def test_what_a_high_satellite_sees_is_a_faint_cone_never_a_line(page, base_url):
    """Owner, 30 Dec 2026: a ring round the Earth read as an orbit. From 35,786 km the part in view reaches acos(6378 / 42164)
    = 81.3 degrees from the point below. Half-way down the cone the picture is tinted, lightly, and beside it is clear."""
    page.emulate_media(reduced_motion="reduce")
    page.goto(base_url + ENTRY + "/weather", wait_until="load")
    drawn(page)
    for _ in range(60):   # not wait_for_function: the site's policy allows no eval
        if page.evaluate("() => { const g = sattrackUses.globe; return !!(g.covered && g.placed && g.frames > 5); }"):
            break
        page.wait_for_timeout(500)
    found = page.evaluate("""() => { const g = sattrackUses.globe, x = g.ctx, d = Math.min(2, devicePixelRatio || 1), s = g.placed.marks[0], tint = (px, py) => x.getImageData(px * d, py * d, 1, 1).data[3] / 255;
      const mid = [0.6, 0.65, 0.7].map((q) => tint(s[0] + (g.ctr[0] - s[0]) * q, s[1] + (g.ctr[1] - s[1]) * q));
      let most = 0; for (let a = 0; a < 6.28; a += 0.05) for (const r of [0.5, 0.8, 0.97]) most = Math.max(most, tint(g.ctr[0] + g.R * r * Math.cos(a), g.ctr[1] + g.R * r * Math.sin(a)));
      return { arc: g.covered.arc, cone: g.covered.cone, mid, beside: tint(s[0], s[1] + 100), most }; }""")
    assert found["arc"] == pytest.approx(81.3, abs=0.3) and found["cone"]
    assert all(0.02 < v < 0.3 for v in found["mid"]) and found["beside"] == 0, found
    assert found["most"] < 0.45, found   # no hard line on the Earth, and the land shows through
    expect(page.locator(".wd-lead")).to_contain_text("The shaded part of the Earth")
    assert page.errors == []


def test_a_source_opens_from_its_button(page, base_url):
    page.goto(base_url + ENTRY + "/weather", wait_until="load")
    pop = page.locator("#uses-why-pop")
    expect(pop).to_be_hidden(timeout=TIMEOUT)
    page.locator("#uses-why-info").click()
    expect(pop).to_be_visible()
    box = pop.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 1366
    page.keyboard.press("Escape")
    expect(pop).to_be_hidden()
    assert page.errors == []


def test_without_scripts_every_word_and_link_reads(browser, base_url):
    context = browser.new_context(java_script_enabled=False, viewport={"width": 1366, "height": 900})
    try:
        pg = context.new_page()
        pg.goto(base_url + ENTRY, wait_until="load")
        expect(pg.locator(".wd-six a")).to_have_count(4)
        assert pg.locator("main select:visible, main button:visible").count() == 0
        assert "right now" not in pg.locator('[data-said="navigation"]').inner_text()   # a count only the script can make
        pg.goto(base_url + ENTRY + "/calls-and-internet", wait_until="load")
        expect(pg.locator(".wd-list a").first).to_have_attribute("href", re.compile(r"^/satellite/\d+$"))
        assert pg.locator("main select:visible, main button:visible").count() == 0
        expect(pg.locator("#uses-why-pop")).to_be_visible()   # the sources as plain text
    finally:
        context.close()


def test_the_page_says_so_when_the_globe_cannot_start(browser, base_url):
    context = browser.new_context(viewport={"width": 1366, "height": 900})
    context.add_init_script("HTMLCanvasElement.prototype.getContext = () => null;")
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base_url + ENTRY, wait_until="load")
        expect(pg.locator("main.is-off")).to_be_visible(timeout=TIMEOUT)
        expect(pg.locator("label.wd-place")).to_be_hidden()
        pg.locator('.wd-six [data-use="weather"]').click()
        expect(pg.locator('[data-said="weather"]')).to_be_visible()
        assert errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width", WIDTHS)
def test_nothing_runs_off_the_side(browser, base_url, width):
    phone = width < 768
    context = browser.new_context(viewport={"width": width, "height": 740 if phone else 768}, has_touch=phone, is_mobile=phone)
    try:
        pg = context.new_page()
        for path in ("", "/navigation", "/calls-and-internet"):
            pg.goto(base_url + ENTRY + path, wait_until="load")
            wide = pg.evaluate("""() => [document.documentElement.scrollWidth - innerWidth, [...document.querySelectorAll('main :is(h1, h2, h3, p, td, .wd-go, .wd-link, .wd-list b)')]
                .filter(e => e.offsetWidth && (e.getBoundingClientRect().right > innerWidth + 1 || e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline')).map(e => e.textContent.slice(0, 40))]""")
            assert wide[0] <= 0 and wide[1] == [], (path, wide)
            if phone:
                for a in pg.locator(".wd-six > *, .wd-tabs a").all():
                    assert a.bounding_box()["height"] >= 44, path
    finally:
        context.close()


@pytest.mark.parametrize("width,height", [(390, 844), (320, 640), (1024, 700), (1366, 768), (1366, 560), (1920, 1080)])
def test_the_front_page_offers_the_uses_once_at_each_size(browser, base_url, width, height):
    phone = width < 768
    context = browser.new_context(viewport={"width": width, "height": height}, has_touch=phone, is_mobile=phone)
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base_url + "/", wait_until="load")
        expect(pg.locator("#home-uses-row" if phone else "#home-uses")).to_be_visible(timeout=TIMEOUT)
        expect(pg.locator("#home-uses" if phone else "#home-uses-row")).to_be_hidden()
        # kept with the which-form-shows checks above, at this test's own widths (the site sweep has its own)
        assert pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        if height == 560:   # a very low window: one link for them all
            expect(pg.locator("#home-uses a:visible")).to_have_count(1)
            pg.locator("#home-uses-all").click()
            pg.wait_for_url("**/what-satellites-do")
            return
        links = pg.locator(("#home-uses-row" if phone else "#home-uses") + " div a")
        expect(links).to_have_count(4)
        if phone:   # a row to swipe: the last one comes into reach by scrolling the row, not the page
            assert all(a.bounding_box()["height"] >= 44 for a in links.all())
            links.last.scroll_into_view_if_needed()
        else:       # clear of the stories' row under them
            low = max(a.bounding_box()["y"] + a.bounding_box()["height"] for a in links.all())
            assert low <= pg.locator(".st-gs-row").bounding_box()["y"] + 1
        links.last.click()
        expect(pg.locator("#page-use")).to_be_visible(timeout=TIMEOUT)
        assert errors == []
    finally:
        context.close()
