"""Re-entry forecasts in the browser (roadmap 7.5, D-077; look refresh, 12 Dec 2026): the Events pages' two tabs and
the link to Re-entries in numbers lead where they say, and the numbers page's link cards lead to both Events pages; on Coming down
soon every timeline row and every map dot selects its object (band, point and line under the map; no dead controls);
an object's page leads back; every part fits a phone with no sideways scroll. The sample's forecasts are real TIP
messages of 5 Dec 2026 and the pages' clock is frozen at that export (tests/e2e/serve.py)."""
import re

from playwright.sync_api import expect

TIMEOUT = 20_000
ON = re.compile(r"\bx-fx-on\b")


def open_part(page, base_url, part="/soon"):
    page.goto(base_url + "/events/reentries" + part, wait_until="domcontentloaded")
    expect(page.locator(".x-fx-tabs")).to_be_visible(timeout=TIMEOUT)


def test_the_tabs_lead_to_each_part(page, base_url):
    """Events: Coming down soon and Re-entered objects as two tabs, and Re-entries in numbers as a link beside them."""
    open_part(page, base_url)
    expect(page.locator(".x-fx-tabs a[aria-current=page]")).to_have_text("Coming down soon")
    expect(page.locator(".x-ptitle")).to_contain_text("forecasts", timeout=TIMEOUT)
    page.locator(".x-fx-tabs").get_by_role("link", name="Re-entered objects").click()
    expect(page).to_have_url(re.compile(r"/events/reentries/history$"), timeout=TIMEOUT)
    expect(page.locator(".x-ptitle")).to_have_text("Re-entered objects", timeout=TIMEOUT)
    expect(page.locator(".x-fx-tabs a[aria-current=page]")).to_have_text("Re-entered objects")
    page.wait_for_function("() => window.sattrackReentryGlobe && window.sattrackReentryGlobe.ready", timeout=60_000)
    page.locator("#fx-to-numbers").click()
    expect(page).to_have_url(re.compile(r"/events/reentries$"), timeout=TIMEOUT)
    expect(page.locator(".x-ptitle")).to_have_text("Re-entries in numbers", timeout=TIMEOUT)
    # leaving the globe page cancels what Cesium was still fetching (its worker chunks load lazily): the page fixture
    # skips those cancellations (conftest.watch_requests), anything else fails
    assert page.errors == []


def test_the_numbers_pages_links_open_both_events_pages(page, base_url):
    page.goto(base_url + "/events/reentries", wait_until="domcontentloaded")
    page.locator("#rx-go-soon").click()
    expect(page.locator("#fx-timeline")).to_be_visible(timeout=TIMEOUT)
    page.goto(base_url + "/events/reentries", wait_until="domcontentloaded")
    page.locator("#rx-go-list").click()
    expect(page).to_have_url(re.compile(r"/events/reentries/history$"), timeout=TIMEOUT)
    expect(page.locator(".x-ptitle")).to_have_text("Re-entered objects", timeout=TIMEOUT)
    assert page.errors == []


def test_an_old_address_lands_on_the_new_one_with_its_query_and_hash(page, base_url):
    """D-108: the Events pages moved from /explore/ to /events/. A shared old link answers with a permanent redirect
    (the server keeps the sub-path and the query string; the browser keeps the #hash) and the page draws."""
    response = page.goto(base_url + "/explore/reentries/history?from=share#top", wait_until="domcontentloaded")
    assert response.request.redirected_from is not None
    assert response.request.redirected_from.redirected_to.url.endswith("/events/reentries/history?from=share")
    assert (response.request.redirected_from.response().status, page.url) == (
        301, base_url + "/events/reentries/history?from=share#top")
    expect(page.locator(".x-ptitle")).to_have_text("Re-entered objects", timeout=TIMEOUT)
    expect(page.locator("#nav-events .nav-link.active, #nav-events .dropdown-toggle.active")).to_have_count(1)
    page.goto(base_url + "/explore/reentries", wait_until="domcontentloaded")
    assert page.url == base_url + "/events/reentries"
    expect(page.locator(".x-ptitle")).to_have_text("Re-entries in numbers", timeout=TIMEOUT)
    assert page.errors == []


def shown_object(page):
    """The object whose band and point the big map shows, and the one its line under the map names."""
    layers = page.locator("#fx-where .x-fx-layer.x-fx-on")
    infos = page.locator("#fx-where .x-fx-info.x-fx-on")
    expect(layers).to_have_count(1)
    expect(infos).to_have_count(1)
    expect(infos).to_be_visible()
    assert layers.evaluate("e => getComputedStyle(e).display") != "none"
    return layers.get_attribute("data-fx-obj"), infos.get_attribute("data-fx-obj")


def test_every_timeline_row_shows_its_object_on_the_map(page, base_url):
    """No dead controls: each row, pressed, puts its own object on the map and under it, and only that one."""
    open_part(page, base_url, "/soon")
    rows = page.locator("#fx-timeline button.x-fx-row")
    count = rows.count()
    assert count >= 2
    hidden = page.locator("#fx-where .x-fx-layer:not(.x-fx-on)").first
    assert hidden.evaluate("e => getComputedStyle(e).display") == "none"
    first = page.locator("#fx-timeline button.x-fx-row[aria-pressed=true]")
    expect(first).to_have_count(1)
    assert shown_object(page) == (first.get_attribute("data-fx-pick"),) * 2
    for i in range(count):
        row = rows.nth(i)
        sid = row.get_attribute("data-fx-pick")
        row.click()
        expect(row).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#fx-timeline button.x-fx-row[aria-pressed=true]")).to_have_count(1)
        assert shown_object(page) == (sid, sid)
        expect(page.locator(f'#fx-where circle.x-fx-pick[data-fx-pick="{sid}"]')).to_have_class(re.compile(r"\bx-fx-sel\b"))
        expect(page.locator("#fx-where circle.x-fx-pick.x-fx-sel")).to_have_count(1)
    assert page.errors == []


def test_every_map_dot_selects_its_object_by_click_and_by_keyboard(page, base_url):
    open_part(page, base_url, "/soon")
    dots = page.locator("#fx-where circle.x-fx-pick")
    count = dots.count()
    assert count >= 2
    for i in range(count):
        dot = dots.nth(i)
        sid = dot.get_attribute("data-fx-pick")
        if i % 2:
            dot.focus()
            page.keyboard.press("Enter")
        else:
            # a real click, with Playwright's checks: scrolled into view, settled, and the dot itself on top. force=True
            # skipped the settled check, so a dot below the fold was sometimes clicked where it had been before the
            # page finished moving, and another object took the click (issue #146)
            dot.click()
        expect(page.locator(f'#fx-timeline button.x-fx-row[data-fx-pick="{sid}"]')).to_have_attribute("aria-pressed", "true")
        assert shown_object(page) == (sid, sid)
    assert page.errors == []


def test_the_only_controls_are_the_rows_and_the_dots(page, base_url):
    """Coverage for the two tests above: nothing else on the forecast pages is a button."""
    open_part(page, base_url, "/soon")
    others = page.evaluate("""() => [...document.querySelectorAll('.x-fx-page button, .x-fx-page [role=button], .x-fx-page input, .x-fx-page select')]
        .filter(e => !e.matches('#fx-timeline button.x-fx-row[data-fx-pick], #fx-where circle.x-fx-pick[data-fx-pick]')).map(e => e.outerHTML.slice(0, 80))""")
    assert others == []
    page.locator("#fx-every a").first.click()
    expect(page.locator("#fx-big")).to_be_visible(timeout=TIMEOUT)
    assert page.evaluate("document.querySelectorAll('.x-fx-page button, .x-fx-page [role=button], .x-fx-page input').length") == 0


def test_an_objects_page_opens_from_the_table_and_leads_back(page, base_url):
    open_part(page, base_url, "/soon")
    link = page.locator("#fx-every a").first
    name = link.inner_text()
    link.click()
    expect(page).to_have_url(re.compile(r"/events/reentries/soon/\d+$"), timeout=TIMEOUT)
    expect(page.locator("#fx-name")).to_contain_text(name, timeout=TIMEOUT)
    expect(page.locator("#fx-messages tbody tr").first).to_be_visible()
    expect(page.locator(".x-fx-funnel.x-wide")).to_be_visible()
    expect(page.locator("#fx-caution")).to_contain_text("10km altitude")
    page.locator(".x-fx-back").click()
    expect(page.locator("#fx-timeline")).to_be_visible(timeout=TIMEOUT)
    assert page.errors == []


def test_explore_and_home_lead_to_the_section(page, base_url):
    page.goto(base_url + "/explore", wait_until="domcontentloaded")
    line = page.locator("#explore-card-forecasts")
    expect(line).to_contain_text("coming down soon", timeout=TIMEOUT)
    line.click()
    expect(page.locator(".x-ptitle")).to_have_text("Re-entries in numbers", timeout=TIMEOUT)
    page.goto(base_url + "/", wait_until="domcontentloaded")
    card = page.locator("#home-story-next")   # the home page's Next card (owner's pick W1, 20 Dec 2026)
    from test_journeys import home_globe_ready
    home_globe_ready(page)
    expect(card).to_contain_text("forecast to come down soon", timeout=TIMEOUT)
    # the card's button opens the Events page (owner, 22 Dec 2026); its big figure opens the forecasts it counts
    assert card.locator("#home-story-next-go").get_attribute("href") == "/events"
    card.locator("#home-story-next-figure").click()
    expect(page).to_have_url(re.compile(r"/events/reentries/soon$"), timeout=TIMEOUT)
    expect(page.locator("#fx-timeline")).to_be_visible(timeout=TIMEOUT)
    assert page.errors == []


def test_every_part_fits_a_phone(browser, base_url):
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    for part in ("", "/soon", "/history"):
        pg.goto(base_url + "/events/reentries" + part, wait_until="domcontentloaded")
        expect(pg.locator(".x-ptitle")).to_be_visible(timeout=TIMEOUT)
        assert pg.evaluate("document.documentElement.scrollWidth") <= 390, part
    pg.goto(base_url + "/events/reentries/soon", wait_until="domcontentloaded")
    row = pg.locator("#fx-timeline button.x-fx-row").nth(1)
    expect(row).to_be_visible(timeout=TIMEOUT)
    assert row.bounding_box()["height"] >= 40                 # finger-sized
    # each object is its own block on a phone (owner, 5 Dec 2026): a border, a gap to the next, the name clear of the bar
    first, second = pg.locator("#fx-timeline button.x-fx-row").nth(0), row
    assert second.bounding_box()["y"] - (first.bounding_box()["y"] + first.bounding_box()["height"]) >= 8
    assert row.evaluate("e => getComputedStyle(e).borderTopWidth") == "1px"
    name, bar = row.locator(".x-fx-nm").bounding_box(), row.locator(".x-fx-trk").bounding_box()
    assert bar["y"] - (name["y"] + name["height"]) >= 8
    tick, track = pg.locator("#fx-timeline .x-fx-ticks").bounding_box(), bar
    assert abs(tick["x"] - track["x"]) < 1 and abs(tick["width"] - track["width"]) < 1   # the axis lines up with the bars
    row.tap()
    expect(row).to_have_attribute("aria-pressed", "true")
    pg.locator("#fx-every a").first.tap()
    expect(pg.locator("#fx-big")).to_be_visible(timeout=TIMEOUT)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    expect(pg.locator(".x-fx-funnel.x-narrow")).to_be_visible()
    expect(pg.locator(".x-fx-funnel.x-wide")).to_be_hidden()
    pg.close()
