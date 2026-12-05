"""The Re-entries Explore view in the browser (roadmap 7.5b, D-075): every switch changes what the page shows (no dead
controls), the median is labelled "median: ..." with a hover card, and the page fits a phone with no sideways scroll.
With re-entry forecasts published the view is the History part of the section (D-077), at /explore/reentries/history."""
from playwright.sync_api import expect

TIMEOUT = 20_000


def open_view(page, base_url):
    page.goto(base_url + "/explore/reentries/history", wait_until="domcontentloaded")
    expect(page.locator(".x-ptitle")).to_have_text("Re-entries", timeout=TIMEOUT)


def test_how_they_came_down_switches_period(page, base_url):
    open_view(page, base_url)
    all_time, recent = page.locator(".x-rx-how-all"), page.locator(".x-rx-how-recent")
    expect(all_time).to_be_visible()
    expect(recent).to_be_hidden()
    page.get_by_role("button", name="Last 12 months").click()
    expect(recent).to_be_visible()
    expect(all_time).to_be_hidden()
    expect(page.get_by_role("button", name="Last 12 months")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="All time").click()
    expect(all_time).to_be_visible()
    assert page.errors == []


def test_the_map_switches_its_colouring_and_key(page, base_url):
    open_view(page, base_url)
    pin = page.locator(".x-rx-pin:not(.x-rx-unsure)").first
    expect(pin).to_be_attached()
    by_type = pin.evaluate("e => getComputedStyle(e).fill")
    expect(page.locator(".x-rx-ktype").first).to_be_visible()
    expect(page.locator(".x-rx-khow").first).to_be_hidden()
    page.get_by_role("button", name="How they came down").click()
    expect(page.locator(".x-rx-khow").first).to_be_visible()
    expect(page.locator(".x-rx-ktype").first).to_be_hidden()
    assert pin.evaluate("e => getComputedStyle(e).fill") != by_type
    assert page.errors == []


def test_the_table_shows_one_type_at_a_time(page, base_url):
    open_view(page, base_url)
    rows = page.locator(".x-rx-row")
    total = rows.count()
    assert total > 0
    page.locator('button[data-rx-key="type"][data-rx-val="d"]').click()
    shown = page.locator(".x-rx-row:visible")
    assert 0 < shown.count() < total
    for i in range(shown.count()):
        assert "x-rx-k-d" in shown.nth(i).get_attribute("class")
    page.locator('button[data-rx-key="type"][data-rx-val="all"]').click()
    expect(page.locator(".x-rx-row:visible")).to_have_count(min(40, total))      # the first page (Show more for the rest)
    assert page.errors == []


def test_the_median_has_a_label_and_a_hover_card(page, base_url):
    open_view(page, base_url)
    label = page.locator(".x-chart.x-wide .x-rx-mlabel").first
    expect(label).to_contain_text("median: ")
    line_hit = page.locator('.x-chart.x-wide rect.x-hit[data-tip*="median: "]').first
    line_hit.hover()
    expect(page.locator("#st-x-tip")).to_contain_text("Half came down sooner, half later")


def test_the_view_fits_a_phone(browser, base_url):
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg.goto(base_url + "/explore/reentries/history", wait_until="domcontentloaded")
    expect(pg.locator(".x-ptitle")).to_have_text("Re-entries", timeout=TIMEOUT)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    expect(pg.locator(".x-chart.x-narrow").first).to_be_visible()
    assert pg.locator(".x-rx-row:visible").count() <= 10
    pg.close()


def test_the_list_filters_by_how_and_shows_more(page, base_url):
    """The full list (owner, 5 Dec 2026): a "how" filter over every re-entry, combined with the type filter; "Show
    more" adds a page; the count says how many are shown of how many match."""
    open_view(page, base_url)
    info = page.locator(".x-rx-shown")
    total = page.locator(".x-rx-row").count()
    expect(info).to_contain_text(f"of {total:,}")
    page.locator('button[data-rx-key="status"][data-rx-val="la"]').click()
    landed = page.locator(".x-rx-row[data-h=\"la\"]").count()
    assert landed > 0
    expect(page.locator(".x-rx-row:visible")).to_have_count(min(40, landed))
    for i in range(page.locator(".x-rx-row:visible").count()):
        assert page.locator(".x-rx-row:visible").nth(i).get_attribute("data-h") == "la"
    expect(info).to_contain_text(f"of {landed:,}")
    page.locator('button[data-rx-key="type"][data-rx-val="p"]').click()
    both = page.locator(".x-rx-row[data-h=\"la\"][data-k=\"p\"]").count()
    expect(page.locator(".x-rx-row:visible")).to_have_count(min(40, both))
    page.locator('button[data-rx-key="status"][data-rx-val="all"]').click()
    page.locator('button[data-rx-key="type"][data-rx-val="all"]').click()
    expect(page.locator(".x-rx-row:visible")).to_have_count(min(40, total))
    if total > 40:
        page.locator(".x-rx-more").click()
        expect(page.locator(".x-rx-row:visible")).to_have_count(min(80, total))
    assert page.errors == []


def test_a_phone_shows_ten_at_a_time(browser, base_url):
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg.goto(base_url + "/explore/reentries/history", wait_until="domcontentloaded")
    expect(pg.locator(".x-rx-row:visible")).to_have_count(10, timeout=TIMEOUT)
    pg.locator(".x-rx-more").click()
    expect(pg.locator(".x-rx-row:visible")).to_have_count(20)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    pg.close()

