"""Coming down soon and an object's own page in the browser (D-077, D-138): the three tabs lead where they say from every page;
each row and each dot puts its object, and only it, on the map and in the card, in sight; every filter gives the count it promised;
a city narrows the map to the paths over it; each segment opens; an object's page draws its charts and leads back; every part fits a
phone with no sideways scroll. The sample's forecasts are real TIP messages of 5 Dec 2026 and the pages' clock is frozen at that
export (tests/e2e/serve.py)."""
import re

import pandas as pd
import pytest
from playwright.sync_api import expect

TIMEOUT = 20_000
TABS = [("Coming down soon", "/events/reentries/soon"), ("Re-entered objects", "/events/reentries/history"), ("In numbers", "/explore/reentries")]


def open_part(page, base_url, part="/soon"):
    page.goto(base_url + "/events/reentries" + part, wait_until="domcontentloaded")
    expect(page.locator(".st-topics")).to_be_visible(timeout=TIMEOUT)


def ready(page):
    expect(page.locator("#fx-list .x-re-fr[data-id]").first).to_be_visible(timeout=TIMEOUT)


def heights(page):
    """Sixty days of falling heights for whichever object the page asks about: the sample has no height history."""
    days = [str(d)[:10] for d in pd.date_range("2026-10-01", periods=60)]
    page.route("**/data/history/*.json", lambda r: r.fulfill(json={"days": {"day": days, "mean_height_km": [500 - 3 * i for i in range(60)]}}))


def still(page):
    """The page has stopped scrolling: the same place for a quarter of a second."""
    last, same = None, 0
    while same < 5:
        page.wait_for_timeout(50)
        at = page.evaluate("scrollY")
        last, same = at, same + 1 if at == last else 0


def in_sight(page, selector):
    """The whole of it lies between the top bar and, on a phone, the bottom tabs."""
    page.wait_for_timeout(700)
    last = None
    for _ in range(40):   # then until the smooth scroll has stopped: a slow runner can still be moving after 0.7 s
        now = page.evaluate("scrollY")
        if now == last:
            break
        last = now
        page.wait_for_timeout(250)
    return page.evaluate("""(s) => { const r = document.querySelector(s).getBoundingClientRect(), top = document.querySelector('.st-topbar').getBoundingClientRect().bottom,
        low = innerHeight - (parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--st-tabs-h')) || 0);
        return r.top >= top - 1 && r.bottom <= low + 1; }""", selector)


def test_the_tabs_lead_to_each_page_from_every_page(page, base_url):
    """One load, then each tab pressed from each page, its own included: nine presses (31 Dec 2026; there were three loads
    for the same nine presses, and two more in a test of the old address, which is now the way in).

    D-108: the Events pages moved from /explore/ to /events/. A shared old link answers with a permanent redirect
    (the server keeps the sub-path and the query string; the browser keeps the #hash) and the page draws."""
    response = page.goto(base_url + "/explore/reentries/history?from=share#top", wait_until="domcontentloaded")
    assert response.request.redirected_from is not None
    assert response.request.redirected_from.redirected_to.url.endswith("/events/reentries/history?from=share")
    assert (response.request.redirected_from.response().status, page.url) == (
        301, base_url + "/events/reentries/history?from=share#top")
    expect(page.locator(".x-ptitle")).to_contain_text(re.compile("come down|Re-entered objects"), timeout=TIMEOUT)
    expect(page.locator("#nav-events.active")).to_have_count(1)
    soon, history, numbers = TABS
    walk = [(history, history), (history, numbers), (numbers, numbers), (numbers, soon), (soon, soon), (soon, history),
            (history, soon), (soon, numbers), (numbers, history)]
    assert {(a, b) for a, b in walk} == {(a, b) for a in TABS for b in TABS} and all(walk[i][1] == walk[i + 1][0] for i in range(8))
    for (_, here), (label, there) in walk:
        assert here in page.url, (here, page.url)   # on the page this press is made from
        page.locator(".st-topics").get_by_role("link", name=label).click()
        expect(page).to_have_url(re.compile(re.escape(there) + "$"), timeout=TIMEOUT)
        expect(page.locator(".st-topics a[aria-current=page]")).to_have_text(label, timeout=TIMEOUT)
        expect(page.locator(".st-topics a")).to_have_text([t for t, _ in TABS])
        if there == "/explore/reentries":   # this one never moved: its own address, its own title
            assert page.url == base_url + "/explore/reentries"
            expect(page.locator(".x-ptitle")).to_have_text("Re-entries in numbers", timeout=TIMEOUT)
    # leaving the globe page cancels what Cesium was still fetching: skipped by conftest.watch_requests
    assert page.errors == []


def shown(page):
    """The object the card is about, the one ringed on the map, and the one row marked in the list."""
    card = page.locator("#fx-open").get_attribute("href").rsplit("/", 1)[1]
    expect(page.locator("#fx-map circle.x-fx-ring")).to_have_count(1)
    expect(page.locator(f'#fx-map circle.x-fx-pick[data-id="{card}"]')).to_have_count(0)      # drawn as the ringed one instead
    return card


def test_every_row_shows_its_object_on_the_map_in_sight(page, base_url):
    """No dead controls: each row, pressed, puts its own object on the map and in the card, and only that one."""
    open_part(page, base_url)
    ready(page)
    for key in page.locator("#fx-list .x-re-gh[aria-expanded=false]").evaluate_all("els => els.map(e => e.dataset.seg)"):
        page.locator(f'#fx-list [data-seg="{key}"]').click()
        expect(page.locator(f'#fx-list [data-seg="{key}"]')).to_have_attribute("aria-expanded", "true")
    ids = page.locator("#fx-list .x-re-fr[data-id]").evaluate_all("els => els.map(e => e.dataset.id)")
    assert len(ids) >= 6
    for sid in ids:
        row = page.locator(f'#fx-list .x-re-fr[data-id="{sid}"]')
        row.click()
        expect(row).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#fx-list .x-re-fr[aria-pressed=true]")).to_have_count(1)
        assert shown(page) == sid
        assert in_sight(page, ".x-re-cap"), sid
    page.locator("[data-to-list]").click()
    assert in_sight(page, "#fx-list .x-re-rw[data-on]")
    assert page.errors == []


def test_every_dot_selects_its_object_by_click_and_by_keyboard(page, base_url):
    open_part(page, base_url)
    ready(page)
    ids = page.locator("#fx-map circle[data-id]").evaluate_all("els => els.map(e => e.dataset.id)")
    assert "100789" in ids                                           # its point, 76° S, is past the map's edge: pressable all the same
    for i, sid in enumerate(ids):
        dot = page.locator(f'#fx-map circle[data-id="{sid}"]')
        if not dot.count():
            continue
        page.wait_for_timeout(100)
        still(page)                                                  # a click made mid-scroll lands on the dot next to it
        if i % 2:
            dot.focus()
            page.keyboard.press("Enter")
        else:
            dot.click()                                              # a real click, with the dot itself on top
        assert shown(page) == sid
        assert ("The map stops at 75° S; its point is further south, at 76° S." in page.locator("#fx-info").inner_text()) == (sid == "100789")
    assert page.errors == []


def test_every_filter_gives_the_count_it_promises(page, base_url):
    open_part(page, base_url)
    ready(page)
    title = page.locator("#fx-list h2")
    everything = title.inner_text()
    for select in page.locator("#fx-list select").evaluate_all("els => els.map(e => e.dataset.filter)"):
        for value, label in page.locator(f'[data-filter="{select}"] option').evaluate_all("els => els.slice(1).map(e => [e.value, e.textContent])"):
            page.locator(f'[data-filter="{select}"]').select_option(value)
            n = re.search(r"\((\d+)\)$", label).group(1)
            expect(title).to_have_text(re.compile(rf"^{n} of \d+ open forecasts?$"))
            assert page.locator("#fx-map circle.x-fx-dot").count() >= int(n)
            page.locator("[data-clear]").click()
            expect(title).to_have_text(everything)
    assert page.errors == []


def test_a_city_reassures_first_and_clears(page, base_url):
    open_part(page, base_url)
    ready(page)
    page.locator("#fx-city").select_option("London")
    expect(page.locator("#fx-over")).to_contain_text("Passing over isn’t a forecast of landing in London.")
    assert page.locator("#fx-over p").inner_text().startswith("Passing over isn’t")
    expect(page.locator("#fx-map text")).to_have_text("London")
    page.locator("[data-clear-city]").click()
    expect(page.locator("#fx-over")).to_be_empty()
    expect(page.locator("#fx-city")).to_have_value("")
    assert page.errors == []


def test_the_notes_and_the_context_open_in_sight_and_close(page, base_url):
    heights(page)
    for part in ("/soon", "/history", "/48572"):
        open_part(page, base_url, part)
        page.wait_for_timeout(800)
        for tab in page.locator(".x-re-ctx [role=tab]").all():
            tab.click()
            expect(tab).to_have_attribute("aria-selected", "true")
            expect(page.locator(".x-re-note:visible")).to_have_count(1)
            expect(page.locator("#" + tab.get_attribute("aria-controls"))).to_be_visible()
        notes = page.locator(".x-re-in:visible")
        assert notes.count() >= 1
        for i in range(notes.count()):
            notes.nth(i).click()
            expect(page.locator(".x-re-pop")).to_be_visible()
            assert len(page.locator(".x-re-pop").inner_text()) > 40 and in_sight(page, ".x-re-pop"), (part, i)
            page.keyboard.press("Escape")
            expect(page.locator(".x-re-pop")).to_have_count(0)
    assert page.errors == []


def test_an_objects_page_opens_from_the_list_and_leads_back(page, base_url):
    heights(page)
    open_part(page, base_url)
    ready(page)
    row = page.locator("#fx-list .x-re-rw", has=page.locator("a.x-re-go")).nth(1)
    name = row.locator("b").first.inner_text()
    row.locator("a.x-re-go").click()
    expect(page).to_have_url(re.compile(r"/events/reentries/\d+$"), timeout=TIMEOUT)
    expect(page.locator("#fx-name")).to_contain_text(name, timeout=TIMEOUT)
    expect(page.locator("#fx-messages tbody tr").first).to_be_visible()
    expect(page.locator("#fx-funnel svg")).to_be_visible()
    expect(page.locator("#fx-height svg")).to_be_visible()
    page.locator("#fx-back").click()
    ready(page)
    assert page.errors == []


def test_explore_and_home_lead_to_the_section(page, base_url):
    page.goto(base_url + "/explore", wait_until="domcontentloaded")
    line = page.locator("#explore-card-forecasts")
    expect(line).to_contain_text("coming down soon", timeout=TIMEOUT)
    line.click()
    expect(page.locator(".x-ptitle")).to_have_text("Re-entries in numbers", timeout=TIMEOUT)
    page.goto(base_url + "/", wait_until="domcontentloaded")
    page.locator("#home-pick-down").click(timeout=TIMEOUT)   # the front page's re-entry story (D-129)
    go = page.locator("#home-story-down-go")
    expect(go).to_contain_text("re-entry forecast", timeout=TIMEOUT)
    go.click()
    expect(page).to_have_url(re.compile(r"/events/reentries/soon$"), timeout=TIMEOUT)
    ready(page)
    assert page.errors == []


# text cut off, or anything past the page's edge (the globe's own names and a table that scrolls by itself aside)
FITS = """() => { const W = document.documentElement.clientWidth, bad = [];
  for (const e of document.querySelectorAll('.x-re *, .st-topics *')) {
    const r = e.getBoundingClientRect(); if (!r.width || e.closest('svg') || e.closest('.x-tscroll') || e.closest('.x-rx-gbox') || e.classList.contains('x-re-sr')) continue;
    if (r.right > W + 1 || r.left < -1) bad.push(['past the edge', String(e.className || e.tagName), Math.round(r.right)]);
    if (e.clientWidth && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible') bad.push(['cut off', String(e.className || e.tagName)]);
  }
  if (document.documentElement.scrollWidth > W) bad.push(['the page', document.documentElement.scrollWidth]);
  return bad.slice(0, 6); }"""


@pytest.mark.parametrize("width", [1440, 1024, 768, 390, 320])
def test_every_part_fits(browser, base_url, width):
    phone = width < 600
    pg = browser.new_page(viewport={"width": width, "height": 640 if width == 320 else 844}, is_mobile=phone, has_touch=phone)
    for part in ("/events/reentries/soon", "/events/reentries/history", "/events/reentries/48572", "/events/reentries/6633", "/explore/reentries"):
        pg.goto(base_url + part, wait_until="domcontentloaded")
        expect(pg.locator(".x-ptitle")).to_be_visible(timeout=TIMEOUT)
        pg.wait_for_timeout(1500)
        assert pg.evaluate(FITS) == [], part
        if part == "/explore/reentries":
            expect(pg.locator(".x-ptitle")).to_have_text("Re-entries in numbers")
            if phone:   # the charts drawn for a narrow screen show (31 Dec 2026: from test_explore_reentries.py's phone test)
                expect(pg.locator(".x-chart.x-narrow").first).to_be_visible()
        if phone:
            heights = pg.evaluate("[...document.querySelectorAll('.st-topics a, .x-re-tabs button, .x-re-fr[data-id], .x-re-go, .x-re select')].map(e => e.getBoundingClientRect().height).filter(Boolean)")
            assert heights and min(heights) >= 40, part                # finger-sized
    pg.close()


def test_on_a_phone_a_row_brings_the_map_and_its_card_into_sight(browser, base_url):
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    open_part(pg, base_url)
    ready(pg)
    pg.locator("#fx-list .x-re-fr[data-id]").nth(1).tap()
    assert in_sight(pg, "#fx-map") and in_sight(pg, ".x-re-cap")
    pg.close()
