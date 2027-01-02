"""E2E: the Tracker's own page (/tracker) and its two-step list in the bar (D-154) in a browser; the words, the links and every
count: tests/app/test_tracker_entry.py.

- Nothing runs off the side or covers anything at the widths the page changes at.
- Choosing a spacecraft or a group changes the globe, the words and the link; the whole Earth stays in view; the globe never
  turns because the page scrolls.
- The list works by mouse (the pointer may cut the corner to the second list), by touch and by keyboard, and what it opens
  in the tracker is what it says.
- Without WebGL or scripts every choice is a link into the tracker.
"""
import re

import pytest
from playwright.sync_api import expect

from test_journeys import wait_for_globe

TIMEOUT = 90_000
SIZES = [(320, 568), (360, 740), (390, 844), (667, 375), (768, 1024), (1024, 768), (1366, 768), (1440, 900)]
FIT = """(root) => { const bad = [];
  for (const e of document.querySelectorAll(`${root}, ${root} *`)) { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (e.matches('.te-main')) continue;   // on a phone the globe runs to both edges of the screen, past this box's sides on purpose
    if (r.width && s.visibility !== 'hidden' && (r.right > innerWidth + 0.5 || r.left < -0.5 || e.scrollWidth > e.clientWidth + 1 && s.display !== 'inline' && e.tagName !== 'SELECT')) bad.push(e.id || e.className || e.tagName); }
  return { bad, page: document.documentElement.scrollWidth - innerWidth }; }"""
OVER = """() => { const bad = [], boxes = [...document.querySelectorAll('.te-top > *, .te-rows > *, .te-sky, .te-words, .te-facts > *, #te-follow, .wd-place, .te-more li, .te-src')].map(e => [e.textContent.slice(0, 20), e.getBoundingClientRect()]).filter(b => b[1].width);
  boxes.forEach(([n, a], i) => boxes.slice(i + 1).forEach(([m, b]) => { if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5) bad.push(n + ' over ' + m); })); return bad; }"""


def drawn(pg):
    expect(pg.locator("#page-tracker.is-drawn")).to_be_attached(timeout=TIMEOUT)


def with_a_craft(pg):
    """The sample holds none of the six spacecraft: one it does hold (Chandra) stands in, put into the page as the server writes it."""
    def answer(route):
        got = route.fetch()
        link = '<a href="/sat_visualisation#v=1&amp;sat=25867" data-craft="25867"><span>Chandra</span><span class="te-over"></span></a>'
        body = got.text().replace('{&quot;craft&quot;:[]', '{&quot;craft&quot;:[{&quot;id&quot;:25867,&quot;name&quot;:&quot;Chandra&quot;,&quot;full&quot;:&quot;Chandra X-ray Observatory&quot;,'
                                  '&quot;say&quot;:&quot;Stand-in words.&quot;,&quot;href&quot;:&quot;/sat_visualisation#v=1&amp;sat=25867&quot;}]', 1)
        body = body.replace('<div class="te-choose">', f'<div class="te-choose"><div role="group"><h2>Follow one spacecraft</h2><div class="te-rows">{link}</div></div>', 1)
        assert link in body and "Stand-in words" in body
        route.fulfill(response=got, body=body)
    pg.route(re.compile(r"/tracker$"), answer)


def phone_or_laptop(browser, width, height):
    phone = min(width, height) < 500
    return browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)


@pytest.mark.parametrize("width,height", SIZES)
def test_the_page_and_the_list_fit(browser, base_url, width, height):
    context = phone_or_laptop(browser, width, height)
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        with_a_craft(pg)
        pg.goto(base_url + "/tracker", wait_until="load")
        drawn(pg)
        expect(pg.locator("#te-facts dd")).to_have_count(3)
        for _ in range(2):   # as it is, then with the longest words the facts can have
            fit = pg.evaluate(FIT, "#page-tracker")
            assert fit == {"bad": [], "page": 0} and pg.evaluate(OVER) == [], (width, fit, pg.evaluate(OVER))
            pg.evaluate("""() => { const d = document.querySelectorAll('#te-facts dd'); d[0].textContent = 'The seas around Indonesia'; d[2].textContent = 'Not in two days';
                document.querySelectorAll('#te-facts dt')[2].textContent = 'Next above Buenos Aires'; }""")
        sizes = pg.locator("#page-tracker .te-rows button, #te-open, #wd-place").evaluate_all("els => els.map(e => e.getBoundingClientRect().height)")
        assert min(sizes) >= (44 if width < 768 else 40)
        # the list, and each group in it
        small = width < 768 and height > width
        opener = pg.locator("#nav-viz-more" if pg.locator("#nav-viz-more").is_visible() else "#nav-viz")
        opener.click()
        menu = pg.locator("#nav-viz-menu")
        expect(menu).to_be_visible()
        # the longest name a fleet has, in every group's first entry
        pg.evaluate("() => { for (const s of document.querySelectorAll('.st-nav-sub')) s.querySelector('a').firstChild.textContent = 'Disaster Monitoring Constellation'; }")
        for step in menu.locator(".st-nav-step").all():
            step.click()
            sub = pg.locator("#" + step.get_attribute("aria-controls"))
            expect(sub).to_be_visible()
            assert pg.evaluate(FIT, "#nav-viz-menu")["bad"] == [], (width, step.inner_text())
            for a in sub.locator("a").all():
                a.scroll_into_view_if_needed()
                box = a.bounding_box()
                assert box["height"] >= 40 and box["y"] >= 0 and box["y"] + box["height"] <= height + 0.5, (width, a.inner_text())
            if sub.locator(".st-nav-back").is_visible():
                sub.locator(".st-nav-back").click()
                expect(step).to_be_focused()
            else:
                assert not small
        assert errors == []
    finally:
        context.close()


def test_a_day_with_none_of_the_six_opens_on_a_group(page, base_url):
    page.goto(base_url + "/tracker", wait_until="load")
    drawn(page)
    assert page.evaluate("() => window.sattrackEntry.pick") == page.locator("[data-group]").first.get_attribute("data-group")
    expect(page.locator("#te-facts dd")).to_have_count(2)
    assert page.errors == []


def test_a_choice_changes_the_globe_the_words_and_the_link(page, base_url):
    with_a_craft(page)
    page.goto(base_url + "/tracker", wait_until="load")
    drawn(page)
    buttons = page.locator(".te-rows button")
    assert buttons.count() >= 2
    for b in buttons.all():
        b.click()
        expect(b).to_have_attribute("aria-pressed", "true")
        expect(page.locator(".te-rows [aria-pressed=true]")).to_have_count(1)
        craft, pick = b.get_attribute("data-craft"), page.evaluate("() => window.sattrackEntry.pick")
        assert str(pick) == (craft or b.get_attribute("data-group"))
        href = page.locator("#te-follow").get_attribute("href")
        assert href.startswith("/sat_visualisation") and (not craft or href.endswith(f"&sat={craft}"))
        scene = page.evaluate("() => { const g = window.sattrackEntry.globe, s = g.scene, f = g.data.flags[s.flag]; return { mode: s.mode, lit: f ? f.reduce((a, b) => a + b, 0) : null, zoom: s.view.zoom }; }")
        assert scene["zoom"] <= 1   # the whole Earth, always (owner, 2 Jan 2027)
        if not craft and scene["mode"] == 2:
            count = page.locator("#te-facts dd").first.inner_text().replace(",", "")
            assert scene["lit"] == int(count), pick
    page.locator("[data-craft]").first.click()
    before = page.locator("#te-facts dt").nth(2).inner_text()
    page.locator("#wd-place").select_option(label="Tokyo")
    expect(page.locator("#te-facts dt").nth(2)).to_contain_text("Tokyo")
    assert before != page.locator("#te-facts dt").nth(2).inner_text()
    assert page.errors == [] and page.offsite == []
    assert page.evaluate("() => window.__cspViolations.length") == 0


def test_the_height_and_the_next_pass_agree_with_a_plain_calculation(page, base_url):
    """What the card says of the first craft, worked out again from the globe's own position and the worker's track."""
    with_a_craft(page)
    page.goto(base_url + "/tracker", wait_until="load")
    drawn(page)
    page.wait_for_function("() => window.sattrackEntry.next !== null && window.sattrackEntry.next !== undefined", timeout=TIMEOUT)
    got = page.evaluate("""() => { const e = window.sattrackEntry, p = e.globe.at(e.globe.row.get(e.pick)); return { p, next: e.next, now: Date.now(), dd: [...document.querySelectorAll('#te-facts dd')].map(d => d.textContent) }; }""")
    r = sum(v * v for v in got["p"]) ** 0.5 * 6378.137
    said = int(re.sub(r"\D", "", got["dd"][1]))
    assert r - 6378.137 - 15 <= said <= r - 6356.752 + 15
    assert got["next"]["at"] is None or got["now"] - 60_000 <= got["next"]["at"] <= got["now"] + 2 * 86_400_000


def test_the_globe_never_turns_because_the_page_scrolls(page, base_url):
    page.goto(base_url + "/tracker", wait_until="load")
    drawn(page)
    page.locator("[data-group]").last.click()   # a group: nothing for the globe to follow
    # The turn to the group eases by drawn frames: 3 s was not enough on a slow machine (CI, 2 Jan 2027), so ask the globe
    page.wait_for_function("() => window.sattrackEntry.globe.atRest", timeout=TIMEOUT)
    where = "() => { const g = window.sattrackEntry.globe; return { cam: { ...g.cam }, to: { ...g.to }, frames: g.frames }; }"
    still = page.evaluate(where)
    page.mouse.move(900, 400)
    page.mouse.wheel(0, 300)
    page.wait_for_function("() => scrollY > 50", timeout=TIMEOUT)
    page.wait_for_function("(n) => window.sattrackEntry.globe.frames > n + 10", arg=still["frames"], timeout=TIMEOUT)   # drawn since
    page.wait_for_timeout(800)
    after = page.evaluate(where)
    assert after["to"] == still["to"]   # nothing sent it anywhere
    assert after["cam"]["lon"] == pytest.approx(still["cam"]["lon"], abs=0.05) and after["cam"]["lat"] == pytest.approx(still["cam"]["lat"], abs=0.05)
    assert after["cam"]["zoom"] == pytest.approx(still["cam"]["zoom"], abs=0.01)
    assert page.errors == []


def test_the_two_steps_by_mouse_and_keyboard(page, base_url):
    """The second list stays while the pointer cuts the corner to it across other groups; resting on a group opens it. By
    keyboard: down through the groups, right into one, left back, Escape shuts it all."""
    for path in ("/sources", "/fleets"):   # a Dash page and one the server writes
        page.goto(base_url + path, wait_until="load")
        menu, more = page.locator("#nav-viz-menu"), page.locator("#nav-viz-more")
        expect(page.locator("#top-search-open")).to_be_attached(timeout=TIMEOUT)
        more.click()
        expect(menu).to_be_visible()
        steps = menu.locator(".st-nav-step")
        first, last = steps.first, steps.last
        expect(first).to_have_attribute("aria-expanded", "true")   # there is always something beside the groups
        a, sub = first.bounding_box(), page.locator("#" + first.get_attribute("aria-controls"))
        end = last.bounding_box()
        page.mouse.move(a["x"] + 60, a["y"] + a["height"] / 2)
        page.mouse.move(a["x"] + a["width"] + 60, end["y"], steps=40)   # down and across, over every group between
        page.wait_for_timeout(500)
        expect(sub).to_be_visible()
        expect(first).to_have_attribute("aria-expanded", "true")
        page.mouse.move(end["x"] + 60, end["y"] + end["height"] / 2, steps=8)   # back, and resting on the last one
        expect(last).to_have_attribute("aria-expanded", "true", timeout=3000)
        expect(sub).to_be_hidden()
        page.mouse.move(5, 700)
        page.keyboard.press("Escape")
        expect(menu).to_be_hidden()
        more.focus()
        page.keyboard.press("Enter")
        expect(menu.locator("a").first).to_be_focused()   # Full tracker
        page.keyboard.press("ArrowDown")
        expect(first).to_be_focused()
        page.keyboard.press("ArrowDown")
        expect(steps.nth(1)).to_be_focused()
        expect(steps.nth(1)).to_have_attribute("aria-expanded", "true")
        page.keyboard.press("ArrowRight")
        inside = page.locator("#" + steps.nth(1).get_attribute("aria-controls") + " a")
        expect(inside.first).to_be_focused()
        page.keyboard.press("ArrowUp")
        expect(inside.last).to_be_focused()
        page.keyboard.press("ArrowLeft")
        expect(steps.nth(1)).to_be_focused()
        page.keyboard.press("Escape")
        expect(menu).to_be_hidden()
    assert page.errors == []


def test_the_two_steps_by_touch(browser, base_url):
    """A phone's tab opens the groups; a group's list takes their place, with a way back; an entry opens the tracker."""
    context = phone_or_laptop(browser, 390, 844)
    try:
        pg = context.new_page()
        pg.goto(base_url + "/fleets", wait_until="load")
        expect(pg.locator("#nav-viz")).to_have_attribute("aria-expanded", "false", timeout=TIMEOUT)
        pg.locator("#nav-viz").tap()
        menu = pg.locator("#nav-viz-menu")
        expect(menu.locator(".st-nav-sub:visible")).to_have_count(0)
        step = menu.locator(".st-nav-step").last
        step.tap()
        expect(menu.locator(".st-nav-steps")).to_be_hidden()
        menu.locator(".st-nav-back:visible").tap()
        expect(menu.locator(".st-nav-steps")).to_be_visible()
        assert pg.url.endswith("/fleets")
        menu.locator("#nav-viz-pv-all").tap()
        expect(pg.locator("#page-tracker h1")).to_have_text("Follow a satellite, live", timeout=TIMEOUT)
    finally:
        context.close()


def test_what_the_list_opens_is_what_it_says(page, base_url):
    """From another page and from the tracker itself: a fleet, one satellite, then the Full tracker with no filter left."""
    page.goto(base_url + "/fleets", wait_until="load")
    one = page.locator(".st-nav-sub a[href*='&sat=']").first.get_attribute("id")
    many = page.locator(".st-nav-sub a:has(.st-nav-n)").first
    many_id, count = many.get_attribute("id"), many.locator(".st-nav-n").text_content()

    def press(ident):
        page.locator("#nav-viz-more").click()
        group = page.evaluate("(id) => document.getElementById(id).closest('.st-nav-sub')?.id || null", ident)
        if group:
            page.locator(f"[aria-controls='{group}']").click()
        page.locator(f"#{ident}").click()
    press(many_id)
    wait_for_globe(page)
    page.wait_for_function("(n) => Object.values(window.sattrackViewer.matchCounts).reduce((a, b) => a + b, 0) === n",
                           arg=int(count.replace(",", "")), timeout=TIMEOUT)
    press(one)
    want = page.evaluate("(id) => Number(document.getElementById(id).getAttribute('href').split('sat=')[1])", one)
    page.wait_for_function("(id) => window.sattrackViewer && window.sattrackViewer.selection && window.sattrackViewer.selection.satcat_id === id", arg=want, timeout=TIMEOUT)
    expect(page.locator("#nav-viz-menu")).to_be_hidden()
    expect(page.locator("#nav-viz-more")).to_be_focused()   # chosen in place: the keyboard carries on from the bar
    press("nav-viz-pv-full")
    page.wait_for_function("() => location.pathname === '/sat_visualisation' && !location.search && !location.hash.includes('sat=') && window.sattrackViewer && window.sattrackViewer.ready", timeout=TIMEOUT)
    assert page.errors == []


def test_without_scripts_every_choice_is_a_link(browser, base_url):
    context = browser.new_context(viewport={"width": 390, "height": 844}, java_script_enabled=False)
    try:
        pg = context.new_page()
        pg.goto(base_url + "/tracker", wait_until="load")
        expect(pg.locator(".te-sky")).to_be_hidden()
        assert pg.locator(".te-rows a").count() == pg.locator(".te-rows > *").count() >= 2
        pg.locator("#te-open").click()
        expect(pg).to_have_url(base_url + "/sat_visualisation")
    finally:
        context.close()
