"""The Explore landing page in the browser (D-109; app/core/explore_landing.py, assets/09_explore_landing.js).

The main chart's year card: pointing at a year shows that year's figures (each kind, the total in orbit and everything
come down so far) and a guide line; the keyboard reaches the chart and the arrow keys, Home and End move the year;
key years carry their note. Every view row leads to its page (no dead controls; no Data control until the workbench exists, owner 22 Dec 2026), and the chart
uses its narrow drawing on a phone without a script error. Expected figures come from the sample's history_yearly
dataset, read here with pandas.
"""
import gzip
import json
import re

import pandas as pd
import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR

TIMEOUT = 20_000


@pytest.fixture(scope="module")
def rows():
    """{year: (working, inactive, rocket stages, debris and components, came down so far)}, from the dataset."""
    df = pd.DataFrame(json.loads(gzip.decompress((APP_DATA_DIR / "history_yearly.json.gz").read_bytes()))["records"])
    df = df[df.breakdown == "all"]
    years = range(1957, int(df.year.max()) + 1)
    io = df[df.measure == "in_orbit_end_of_year"].pivot_table(index="year", columns="object_kind",
                                                             values="object_count", aggfunc="sum").reindex(years).fillna(0)
    down = df[df.measure == "came_down"].groupby("year")["object_count"].sum().reindex(years).fillna(0).cumsum()
    return {y: tuple(int(v) for v in (io.loc[y, "payload_working"], io.loc[y, "payload_inactive"], io.loc[y, "rocket_stage"],
                                      io.loc[y, "debris"] + io.loc[y, "component"], down.loc[y])) for y in years}


def card_text(page):
    return " ".join(page.locator("#explore-lifecycle-card").inner_text().split())


def expect_year(page, year, r, last):
    head = f"{year}, to date" if year == last else f"End of {year}"
    expect(page.locator("#explore-lifecycle-card")).to_contain_text(head, timeout=TIMEOUT)
    text = card_text(page)
    for label, v in zip(("working satellites", "inactive satellites", "rocket stages", "debris"), r[:4]):
        assert f"{label} {v:,}" in text, (year, label, text)
    assert f"in orbit {sum(r[:4]):,}" in text and f"came down so far {r[4]:,}" in text, text


def open_landing(page, base_url):
    page.goto(base_url + "/in-orbit", wait_until="domcontentloaded")
    expect(page.locator("#explore-lifecycle")).to_be_visible(timeout=TIMEOUT)


def test_pointing_at_a_year_shows_its_figures(page, base_url, rows):
    open_landing(page, base_url)
    chart = page.locator("#explore-lifecycle")
    svg = chart.locator("svg.x-lc-svg.x-wide")
    box = svg.bounding_box()
    x0, x1 = (float(svg.get_attribute(a)) for a in ("data-x0", "data-x1"))
    scale = box["width"] / float(svg.get_attribute("viewBox").split()[2])
    years = sorted(rows)
    for year in (1991, 2009):
        j = years.index(year)
        px = box["x"] + (x0 + (x1 - x0) * j / (len(years) - 1)) * scale
        page.mouse.move(px, box["y"] + box["height"] * 0.3)
        expect_year(page, year, rows[year], years[-1])
        expect(chart.locator("svg.x-lc-svg.x-wide .x-lc-guide")).to_have_attribute("visibility", "visible")
    assert "Iridium 33 and Kosmos 2251 collide" in card_text(page)
    page.mouse.move(5, 5)
    expect(page.locator("#explore-lifecycle-card")).to_be_hidden()
    assert page.errors == []


def test_the_arrow_keys_move_the_year(page, base_url, rows):
    open_landing(page, base_url)
    years = sorted(rows)
    page.locator("#explore-lifecycle").focus()
    expect_year(page, years[-1], rows[years[-1]], years[-1])          # the latest year first
    page.keyboard.press("ArrowLeft")
    expect_year(page, years[-2], rows[years[-2]], years[-1])
    page.keyboard.press("Home")
    expect_year(page, 1957, rows[1957], years[-1])
    assert "Sputnik 1" in card_text(page)
    page.keyboard.press("ArrowRight")
    expect_year(page, 1958, rows[1958], years[-1])
    page.keyboard.press("End")
    expect_year(page, years[-1], rows[years[-1]], years[-1])
    page.keyboard.press("Escape")
    expect(page.locator("#explore-lifecycle-card")).to_be_hidden()
    assert page.errors == []


VIEWS = (("launches", "/launches/left-in-orbit"), ("countries", "/in-orbit/countries"),
         ("missions", "/in-orbit/missions"), ("orbits", "/in-orbit/orbits"), ("constellations", "/in-orbit/constellations"),
         ("systems", "/in-orbit/systems"), ("junk", "/in-orbit/junk"), ("reentries", "/re-entries/numbers"))


def test_each_view_row_leads_to_its_page(page, base_url):
    for key, path in VIEWS:
        open_landing(page, base_url)
        page.locator(f"#explore-view-{key}").click()
        expect(page).to_have_url(re.compile(re.escape(path) + "$"), timeout=TIMEOUT)
        expect(page.locator(".x-ptitle")).to_be_visible(timeout=TIMEOUT)
        expect(page.locator(".st-x-host")).not_to_contain_text("could not be loaded")
    assert page.errors == []


def test_on_a_phone_the_chart_uses_its_narrow_drawing_and_a_tap_shows_a_year(browser, base_url, rows):
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        open_landing(page, base_url)
        wide, narrow = page.locator("svg.x-lc-svg.x-wide"), page.locator("svg.x-lc-svg.x-narrow")
        expect(narrow).to_be_visible()
        expect(wide).to_be_hidden()
        assert narrow.bounding_box()["width"] >= 340   # drawn at about its own size: its 12 px text stays 12 px
        box = narrow.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.3)
        expect(page.locator("#explore-lifecycle-card")).to_contain_text("in orbit", timeout=TIMEOUT)
        card = page.locator("#explore-lifecycle-card").bounding_box()
        assert card["x"] >= 0 and card["x"] + card["width"] <= 390
        assert errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width", [1440, 768, 390])
def test_the_four_figures_sit_level(browser, base_url, width):
    """History's row of figures: every figure and every label on the same line as the others in its row (owner,
    24 Dec 2026: "remove the text below working now as it means the numbers arent aligned")."""
    pg = browser.new_page(viewport={"width": width, "height": 900})
    pg.goto(base_url + "/in-orbit", wait_until="domcontentloaded")
    expect(pg.locator(".x-lstages .x-lstage").first).to_be_visible(timeout=TIMEOUT)
    boxes = pg.evaluate("""() => [...document.querySelectorAll('.x-lstages .x-lstage')].map(s => {
        const r = s.getBoundingClientRect(), b = s.querySelector('b').getBoundingClientRect(),
              l = s.querySelector('span').getBoundingClientRect();
        return {top: Math.round(r.top), fig: Math.round(b.bottom), lab: Math.round(l.top)}; })""")
    assert len(boxes) == 4 and pg.locator("#explore-working-note").count() == 0
    rows = {}
    for b in boxes:
        rows.setdefault(b["top"], []).append(b)
    for row in rows.values():
        assert max(b["fig"] for b in row) - min(b["fig"] for b in row) <= 1, (width, boxes)
        assert max(b["lab"] for b in row) - min(b["lab"] for b in row) <= 1, (width, boxes)
    pg.close()
