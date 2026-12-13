"""The re-entry pages in the browser (D-075, D-077; look refresh, owner's picks B3 and C3 + D1 + P4, 13 Dec 2026).

Re-entries in numbers (/explore/reentries): every switch changes what the page shows (no dead controls), the median is
labelled "median: ..." with a hover card, the land or sea switch shows the other set of figures, hovering the glow
names the places within 500 km, and the page fits a phone.

Re-entered objects (/explore/reentries/history): the globe starts; the filters are multi-select (every button lit =
shown, tap to hide) and drive the globe, the list and every count; turning off a group's last button turns the group
back on with a message; a mark or a row opens the object's card (a corner card on a laptop, a panel under the globe on
a phone) and Esc or x closes it; the list groups by when, type or how. Expected counts come from the sample's
reentries_recent dataset with pandas.
"""
import gzip
import json

import pandas as pd
import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR

TIMEOUT = 20_000
GLOBE_TIMEOUT = 60_000


@pytest.fixture(scope="module")
def recent():
    df = pd.DataFrame(json.loads(gzip.decompress((APP_DATA_DIR / "reentries_recent.json.gz").read_bytes()))["records"])
    df["kind"] = df["sat_type_class"].replace({"C": "D"})
    return df


# ---- Re-entries in numbers -----------------------------------------------------------------------------------------

def open_numbers(page, base_url):
    page.goto(base_url + "/explore/reentries", wait_until="domcontentloaded")
    expect(page.locator(".x-ptitle")).to_have_text("Re-entries in numbers", timeout=TIMEOUT)


def test_how_they_came_down_switches_period(page, base_url):
    open_numbers(page, base_url)
    all_time, last = page.locator(".x-rx-how-all"), page.locator(".x-rx-how-recent")
    expect(all_time).to_be_visible()
    expect(last).to_be_hidden()
    page.get_by_role("button", name="Last 12 months").click()
    expect(last).to_be_visible()
    expect(all_time).to_be_hidden()
    expect(page.get_by_role("button", name="Last 12 months")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="All time").click()
    expect(all_time).to_be_visible()
    assert page.errors == []


def test_the_median_has_a_label_and_a_hover_card(page, base_url):
    open_numbers(page, base_url)
    expect(page.locator(".x-chart.x-wide .x-rx-mlabel").first).to_contain_text("median: ")
    page.locator('.x-chart.x-wide rect.x-hit[data-tip*="median: "]').first.hover()
    expect(page.locator("#st-x-tip")).to_contain_text("Half came down sooner, half later")


def test_land_or_sea_switches_its_figures_and_the_glow_names_nearby_places(page, base_url):
    open_numbers(page, base_url)
    where = page.locator("#rx-where")
    with_all, without = where.locator(".x-rx-lsv-all"), where.locator(".x-rx-lsv-without")
    expect(with_all).to_be_visible()
    expect(without).to_be_hidden()
    with_all.locator('button[data-rx-val="without"]').click()
    expect(without).to_be_visible()
    expect(with_all).to_be_hidden()
    # both copies of the switch say which version shows
    pressed = where.locator('button[data-rx-key="ls"][aria-pressed="true"]')
    assert {pressed.nth(i).get_attribute("data-rx-val") for i in range(pressed.count())} == {"without"}
    without.locator('button[data-rx-val="all"]').click()
    expect(with_all).to_be_visible()
    glow = with_all.locator("svg.x-rx-glow")
    glow.scroll_into_view_if_needed()
    box = glow.bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
    page.mouse.move(box["x"] + box["width"] * 0.52, box["y"] + box["height"] * 0.5)
    expect(page.locator("#st-x-tip")).to_contain_text("500 km")
    assert page.errors == []


def test_the_numbers_page_fits_a_phone(browser, base_url):
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg.goto(base_url + "/explore/reentries", wait_until="domcontentloaded")
    expect(pg.locator(".x-ptitle")).to_have_text("Re-entries in numbers", timeout=TIMEOUT)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    expect(pg.locator(".x-chart.x-narrow").first).to_be_visible()
    pg.close()


# ---- Re-entered objects --------------------------------------------------------------------------------------------

def open_events(pg, base_url):
    pg.goto(base_url + "/explore/reentries/history", wait_until="domcontentloaded")
    expect(pg.locator(".x-ptitle")).to_have_text("Re-entered objects", timeout=TIMEOUT)
    pg.wait_for_function("window.sattrackReentryGlobe && window.sattrackReentryGlobe.ready", timeout=GLOBE_TIMEOUT)


def counts(pg, where=".x-rx-gband"):
    return pg.evaluate(f"""Object.fromEntries([...document.querySelectorAll('{where} .x-rx-fseg button')]
        .map(b => [b.closest('[aria-label]').getAttribute('aria-label').split(':')[0] + ':' + b.dataset.k,
                   [b.getAttribute('aria-pressed'), b.querySelector('.x-rx-ct').textContent]]))""")


def test_the_about_panel_comes_straight_after_the_intro_folded(page, base_url):
    open_events(page, base_url)
    order = page.evaluate("""[...document.querySelectorAll('.x-ptitle, .x-rx-evlede, #rx-about, .x-rx-gbox')]
        .map(e => e.className || e.id)""")
    assert [o.split()[0] for o in order] == ["x-ptitle", "x-plede", "x-rx-about", "x-rx-gbox"]
    assert page.locator("#rx-about").get_attribute("open") is None
    assert page.errors == []


def test_the_filters_drive_the_list_and_every_count(page, base_url, recent):
    open_events(page, base_url)
    api = "window.sattrackReentryGlobe"
    assert page.evaluate(f"{api}.rows()") == len(recent)
    by_kind = recent["kind"].value_counts().to_dict()
    c = counts(page)
    for k, label in (("P", "Object type:P"), ("R", "Object type:R"), ("D", "Object type:D")):
        assert c[label] == ["true", f"{by_kind.get(k, 0):,}"], label
    # tap to hide: payloads go from the list, the globe's count and the summary
    page.locator(".x-rx-gband button[data-k='P']").first.click()
    expect(page.locator(".x-rx-gband button[data-k='P']").first).to_have_attribute("aria-pressed", "false")
    rest = recent[recent["kind"] != "P"]
    assert page.evaluate(f"{api}.rows()") == len(rest)
    assert page.evaluate(f"{api}.shown") == int(rest[["descent_longitude", "descent_latitude"]].notna().all(axis=1).sum())
    expect(page.locator(".x-rx-fsum")).to_contain_text(f"{len(rest):,} of {len(recent):,}")
    expect(page.locator(".x-rx-freset")).to_be_visible()
    # turning off the group's last lit button turns the whole group back on, and says so
    for k in ("R", "D"):
        page.locator(f".x-rx-gband button[data-k='{k}']").first.click()
    assert page.evaluate(f"{api}.rows()") == len(recent)
    expect(page.locator(".x-rx-toast")).to_contain_text("back on")
    assert all(v[0] == "true" for k, v in counts(page).items() if k.startswith("Object type"))
    assert page.errors == []


def test_a_mark_opens_its_card_and_esc_closes_it(page, base_url):
    open_events(page, base_url)
    page.locator(".x-rx-gbox").scroll_into_view_if_needed()
    page.locator(".x-rx-gtl button[aria-pressed]").click()        # pause the turning globe
    page.wait_for_timeout(500)
    point = page.evaluate("""(() => { const S = window.sattrackReentryGlobe, b = document.querySelector('.x-rx-gl').getBoundingClientRect();
        for (let i = 0; i < S.recs; i++) { const p = S.screenOf(i);
          if (p && p.x > b.left + 160 && p.x < b.right - 160 && p.y > b.top + 120 && p.y < b.bottom - 160) return [p.x, p.y]; }
        return null; })()""")
    assert point, "no mark in the clear middle of the globe"
    page.mouse.click(*point)
    card = page.locator(".x-rx-gcard:not(.x-rx-ppan)")
    expect(card).to_be_visible()
    name = page.evaluate("window.sattrackReentryGlobe.selected")
    assert name and name in card.inner_text()
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    assert page.errors == []


def test_a_row_turns_the_globe_and_the_list_groups_three_ways(page, base_url, recent):
    open_events(page, base_url)
    placed_row = page.locator(".x-rx-row[title='Show it on the globe']").first
    placed_row.click()
    expect(page.locator(".x-rx-gcard:not(.x-rx-ppan)")).to_be_visible()
    expect(placed_row).to_have_attribute("aria-current", "true")
    page.get_by_role("button", name="Object type").last.click()
    heads = page.locator(".x-rx-grp").count()
    assert heads == recent["kind"].nunique()
    page.get_by_role("button", name="How it came down").last.click()
    expect(page.locator(".x-rx-grp").first).to_be_visible()
    assert page.errors == []


def test_on_a_phone_the_card_is_a_panel_under_the_globe(browser, base_url):
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    open_events(pg, base_url)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    wrap = pg.locator(".x-rx-pwrap")
    expect(wrap).to_be_hidden()                                       # no room kept until something is picked
    pg.locator(".x-rx-row[title='Show it on the globe']").first.click()
    expect(wrap).to_be_visible()
    pg.wait_for_timeout(400)                                          # the panel slides open in 0.22 s
    gap = pg.evaluate("""document.querySelector('.x-rx-ppan').getBoundingClientRect().top
        - document.querySelector('.x-rx-gbox').getBoundingClientRect().bottom""")
    assert round(gap) == 4
    pg.wait_for_timeout(500)                                          # past the guard against the selecting tap
    pg.locator(".x-rx-peekbtn").click()
    expect(pg.locator(".x-rx-ppan .x-rx-mini")).to_be_visible()
    pg.locator(".x-rx-ppan .x-rx-x").first.click()
    expect(wrap).to_be_hidden()
    # the on-globe controls stay small: caption, tools and the filter band within about a fifth of the globe
    share = pg.evaluate("""(() => { const g = document.querySelector('.x-rx-gbox').getBoundingClientRect(); let a = 0;
        for (const s of ['.x-rx-gcap', '.x-rx-gtl', '.x-rx-gband']) { const b = document.querySelector(s).getBoundingClientRect(); a += b.width * b.height; }
        return a / (g.width * g.height); })()""")
    assert share <= 0.22
    assert errors == []
    pg.close()


def test_the_globe_tools_colour_switch_and_list_controls_all_do_something(page, base_url, recent):
    """No dead controls on the Re-entered objects page: Pause / Turn stops and starts the turning globe; + and - zoom;
    Reset view goes back out and closes the card; Colour switches the marks' and the rows' colours; the most common
    programme's button (Starlink in the sample) hides its objects and Reset brings them back; a group's head folds and
    opens it; Show all and Show the first 8 change how many rows a long group shows; the card's "Show in the list" marks
    its row."""
    open_events(page, base_url)
    api = "window.sattrackReentryGlobe"
    height = lambda: page.evaluate(f"{api}.scene.camera.positionCartographic.height")
    tools = page.locator(".x-rx-gtl")
    spin = tools.locator("button[aria-pressed]")
    expect(spin).to_have_attribute("aria-pressed", "true")
    spin.click()
    expect(spin).to_have_attribute("aria-pressed", "false")
    assert page.evaluate(f"{api}.spinning()") is False
    spin.click()
    assert page.evaluate(f"{api}.spinning()") is True
    spin.click()                                                       # paused for the rest
    start = height()
    tools.get_by_role("button", name="Zoom in").click()
    page.wait_for_function(f"{api}.scene.camera.positionCartographic.height < {start} * 0.95", timeout=TIMEOUT)
    zoomed = height()
    tools.get_by_role("button", name="Zoom out").click()
    page.wait_for_function(f"{api}.scene.camera.positionCartographic.height > {zoomed} * 1.05", timeout=TIMEOUT)
    # a row opens its card; the card's "Show in the list" marks the row; Reset view closes the card
    row = page.locator(".x-rx-row[title='Show it on the globe']").first
    row.click()
    card = page.locator(".x-rx-gcard:not(.x-rx-ppan)")
    expect(card).to_be_visible()
    card.get_by_role("button", name="Show in the list").click()
    expect(page.locator(".x-rx-row[aria-current='true']")).to_have_count(1)
    tools.get_by_role("button", name="Reset view").click()
    expect(card).to_be_hidden()
    assert page.evaluate(f"{api}.selected") is None
    # Colour: type, then how it came down; the rows' swatches follow
    swatch = lambda: page.locator(".x-rx-row .x-rx-sw").evaluate_all("els => els.map(e => e.style.background)")
    by_type = swatch()
    page.locator(".x-rx-cseg button[data-v='how']").click()
    expect(page.locator(".x-rx-cseg button[data-v='how']")).to_have_attribute("aria-pressed", "true")
    assert swatch() != by_type
    page.locator(".x-rx-cseg button[data-v='type']").click()
    assert swatch() == by_type
    # the programme button hides its objects; Reset brings them back
    sl = page.locator(".x-rx-gband button[data-k='sl']").first
    family = recent["satellite_program_family"].value_counts().index[0] if "satellite_program_family" in recent else None
    before = page.evaluate(f"{api}.rows()")
    sl.click()
    expect(sl).to_have_attribute("aria-pressed", "false")
    after = page.evaluate(f"{api}.rows()")
    assert after < before
    if family is not None:
        assert after == len(recent) - int((recent["satellite_program_family"] == family).sum())
    page.locator(".x-rx-gband .x-rx-freset").click()
    assert page.evaluate(f"{api}.rows()") == before
    # a group's head folds it and opens it again; a group longer than 8 shows 8, then all, then 8
    head = page.locator(".x-rx-ghd").first
    expect(head).to_have_attribute("aria-expanded", "true")
    head.click()
    expect(page.locator(".x-rx-ghd").first).to_have_attribute("aria-expanded", "false")
    expect(page.locator(".x-rx-grp").first.locator(".x-rx-row")).to_have_count(0)
    page.locator(".x-rx-ghd").first.click()
    expect(page.locator(".x-rx-ghd").first).to_have_attribute("aria-expanded", "true")
    long = page.locator(".x-rx-grp", has=page.locator(".x-rx-gfoot:not([hidden])")).first
    if long.count():
        expect(long.locator(".x-rx-row")).to_have_count(8)
        long.get_by_role("button", name="Show all").click()
        n = int(long.locator(".x-rx-ghd .x-rx-badge").inner_text().replace(",", ""))
        expect(long.locator(".x-rx-row")).to_have_count(n)
        long.get_by_role("button", name="Show the first 8").click()
        expect(long.locator(".x-rx-row")).to_have_count(8)
    assert page.errors == []


def test_on_a_phone_the_filters_open_as_a_sheet_and_done_closes_it(browser, base_url):
    """Phones: the filter band is one Filters button; it opens the filter sheet (the same multi-select buttons), whose
    buttons still drive the list, and Done closes it."""
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    open_events(pg, base_url)
    chip, sheet = pg.locator(".x-rx-fchip"), pg.locator(".x-rx-fsheet")
    expect(chip).to_be_visible()
    expect(sheet).to_be_hidden()
    chip.click()
    expect(sheet).to_be_visible()
    expect(chip).to_have_attribute("aria-expanded", "true")
    before = pg.evaluate("window.sattrackReentryGlobe.rows()")
    sheet.locator("button[data-k='P']").first.click()
    assert pg.evaluate("window.sattrackReentryGlobe.rows()") < before
    sheet.get_by_role("button", name="Done").click()
    expect(sheet).to_be_hidden()
    expect(chip).to_have_attribute("aria-expanded", "false")
    assert errors == []
    pg.close()
