"""The US satellite filings in a browser (D-151): what the scripts add to pages that already work without them.
What each page says, counts and links to: tests/app/test_fcc_filings.py."""
import re

import pytest
from playwright.sync_api import expect

PATH = "/data/fcc_filings"
CONTROLS_JS = """() => [...document.querySelectorAll('#page-data-fcc_filings .dt-ds :is(a[href], button, input, select, summary)')]
  .filter(e => e.getClientRects().length && !e.closest('.fl-info-text')).map(e => e.id || e.className || e.tagName)"""
# every control in the page's own part -> how it is checked
CONTROLS = {
    "fv-size-.*": "test_the_list_changes_without_a_reload", "fv-more": "test_the_list_changes_without_a_reload",
    "fv-clear": "test_the_list_changes_without_a_reload", "fv-q": "test_the_list_changes_without_a_reload",
    "fv-kind|fv-company|fv-outcome|fv-year": "test_the_list_changes_without_a_reload", "fv-fbtn": "test_on_a_phone_the_lists_fold_and_the_card_is_a_sheet",
    "fv-open": "test_the_card_opens_in_a_drawer_that_keeps_the_keyboard",
    r"fv-src(-info)?|fv-how(-info)?|fv-\d+(-info)?": "the ⓘ: tests/e2e/test_fleet_pages.py", "data-to-dictionary": "a plain link",
}


def loaded(page, n):
    page.wait_for_function("n => window.sattrackFilings.loads >= n && !window.sattrackFilings.busy", arg=n)


def overflow(page):
    return page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


def test_the_list_changes_without_a_reload(page, base_url):
    page.goto(base_url + PATH)
    page.evaluate("window.same = true")
    for ident in page.evaluate(CONTROLS_JS):
        assert any(re.fullmatch(p, ident) for p in CONTROLS), ident
    rows = page.locator("#fv-list > li")
    page.click("#fv-more")
    loaded(page, 1)
    assert rows.count() > 30
    page.click("#fv-size-fleet")
    loaded(page, 2)
    assert rows.count() == int(page.locator("#fv-size-fleet b").inner_text()) and page.evaluate("document.activeElement.id") == "fv-size-fleet"
    page.locator("#fv-q").press_sequentially("zzqq")
    expect(page.locator(".fv-take")).to_contain_text("Nothing matches")
    assert page.evaluate("document.activeElement.id") == "fv-q" and "q=zzqq" in page.url
    page.click("#fv-clear")
    expect(rows).to_have_count(30)
    assert page.locator("#fv-q").input_value() == ""
    page.select_option("#fv-kind", "temporary")
    expect(page.locator("#fv-list > li:not(:has-text('Short-term permission'))")).to_have_count(0)
    assert "kind=temporary" in page.locator("#data-dl-shown").get_attribute("href")   # the downloads follow the list
    assert page.evaluate("window.same") and page.errors == []


def test_the_card_opens_in_a_drawer_that_keeps_the_keyboard(page, base_url):
    page.goto(base_url + PATH)
    focus = "document.activeElement.id"
    page.locator("#fv-open").press("Enter")
    expect(page.locator("#fv-drawer")).to_be_visible()
    assert page.evaluate(focus) == "fv-shut"
    page.keyboard.press("Shift+Tab")
    last = page.evaluate(focus)
    page.keyboard.press("Tab")
    assert last != "fv-shut" and page.evaluate(focus) == "fv-shut"
    page.keyboard.press("Escape")
    expect(page.locator("#fv-drawer")).to_be_hidden()
    assert page.evaluate(focus) == "fv-open" and page.errors == []


@pytest.mark.parametrize("width", [320, 390, 768, 1023, 1024])
def test_on_a_phone_the_lists_fold_and_the_card_is_a_sheet(page, base_url, width):
    page.set_viewport_size({"width": width, "height": 720})
    page.goto(base_url + PATH)
    assert overflow(page) <= 0
    phone = width < 768
    expect(page.locator("#fv-company")).to_be_hidden() if phone else expect(page.locator("#fv-fbtn")).to_be_hidden()
    if phone:
        page.click("#fv-fbtn")
    expect(page.locator("#fv-company")).to_be_visible()
    page.click("#fv-open")
    box = page.locator("#fv-drawer").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width + 1 and box["y"] + box["height"] <= 721
    assert overflow(page) <= 0 and page.errors == []


# ---- the Fleets pages ----

def test_the_switch_hides_the_filings_on_every_fleets_page(page, fleets_url):
    page.goto(fleets_url + "/fleets")
    line, sw = page.locator("#fleet-row-starlink .ff-line"), page.locator("#ff-switch")
    expect(line).to_be_visible()
    expect(sw).to_have_attribute("aria-checked", "true")
    sw.press("Space")
    expect(line).to_be_hidden()
    page.goto(fleets_url + "/fleets/starlink")
    expect(page.locator("#fleet-asked .ff-hid")).to_be_visible()
    expect(page.locator("#ff-tower")).to_be_hidden()
    page.locator("#fleet-asked [data-ff-show]").click()
    expect(page.locator("#ff-tower")).to_be_visible()
    assert page.evaluate("[document.activeElement.id, localStorage.getItem('sattrack-fleet-filings')]") == ["ff-switch", None]
    page.goto(fleets_url + "/fleets")
    expect(line).to_be_visible()
    assert page.errors == []


@pytest.mark.parametrize("width", [320, 390, 768, 1023, 1024, 1366])
def test_the_planned_fleets_and_the_tower_fit(page, fleets_url, width):
    page.set_viewport_size({"width": width, "height": 800})
    page.goto(fleets_url + "/fleets/planned")
    rows = page.locator("details.ff-row")
    wide = width >= 1024
    expect(page.locator("details.ff-row[open]")).to_have_count(1 if wide else 0)     # beside the bars, or under the one pressed
    rows.nth(1).locator("summary").click()
    expect(page.locator("details.ff-row[open]")).to_have_count(1)
    bar, details = (rows.nth(1).locator(s).bounding_box() for s in ("summary", ".ff-det"))
    assert details["x"] >= bar["x"] + bar["width"] if wide else details["y"] >= bar["y"] + bar["height"] - 1
    second = rows.nth(1).locator(".ff-bar")
    before = second.bounding_box()["width"]
    page.click(".ff-scale button[data-scale='10']")
    expect(page.locator("#ff-note")).to_contain_text("a tenth of the whole")
    assert second.bounding_box()["width"] == pytest.approx(10 * before, rel=.05) and overflow(page) <= 0
    page.goto(fleets_url + "/fleets/starlink")
    page.wait_for_function("window.sattrackFleetFilings && window.sattrackFleetFilings.ready")
    # each label starts level with its floor and ends before the next, and the floors are to one scale
    page.wait_for_function("""() => { const f = [...document.querySelectorAll('#ff-tower .ff-floor[data-n]')].map(e => ({n: +e.dataset.n, h: e.querySelector('.ff-f').offsetHeight,
        lab: e.querySelector('.ff-lab').offsetHeight, row: e.offsetHeight, up: e.querySelector('.ff-lab').offsetTop - e.querySelector('.ff-f').offsetTop}));
        return f.length === 3 && f.every(x => Math.abs(x.h / x.n - f[0].h / f[0].n) * x.n < 2 && x.lab <= x.row && x.up === 0); }""")
    assert overflow(page) <= 0
    page.goto(fleets_url + "/fleets")
    assert overflow(page) <= 0 and page.errors == []
