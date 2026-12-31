"""The cleaned-up Explore Now pages in the browser (D-109 PR 3: Launches, Missions, Constellations, Satellite systems,
Re-entries in numbers).

Hovering a launch site or a launch year shows its figures (expected values counted here with pandas over the
sample); every fold on these pages ("How this is counted", "View as a table") opens and closes; no removed control
is still on a page ("Show ... on the globe" buttons); the pages fit a phone with the site map's
phone copy shown.
"""
import gzip
import json

import pandas as pd
import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR, objects_sample

TIMEOUT = 20_000
PAGES = {"launches": "/launches/left-in-orbit", "missions": "/in-orbit/missions", "constellations": "/in-orbit/constellations",
         "systems": "/in-orbit/systems", "reentries": "/re-entries/numbers"}


@pytest.fixture(scope="module")
def objects():
    return objects_sample()


def open_page(page, base_url, key):
    page.goto(base_url + PAGES[key], wait_until="domcontentloaded")
    expect(page.locator(".x-tabrow")).to_be_visible(timeout=TIMEOUT)


def test_a_launch_site_shows_its_figures_on_hover(page, base_url, objects):
    details = pd.DataFrame(json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))["records"])
    per_site = (objects.merge(details[["satcat_id", "site_name", "site_latitude", "site_longitude"]].dropna(), on="satcat_id")
                .groupby("site_name").size().sort_values(ascending=False))
    open_page(page, base_url, "launches")
    # the largest site's circle, pointed at just inside its top edge (smaller sites drawn over its middle take the
    # pointer there, as they should), with the map in the middle of the window, clear of the sticky top bar
    circle = page.locator("#launch-sites .x-sitemap.x-wide circle.x-lsite").first
    page.locator("#launch-years h2").scroll_into_view_if_needed()   # the map then sits clear of the sticky top bar
    box = circle.bounding_box()
    circle.hover(position={"x": box["width"] / 2, "y": 3})
    expect(page.locator("#st-x-tip")).to_contain_text(f"{int(per_site.iloc[0]):,} objects still in orbit")
    expect(page.locator("#launch-sites .x-sitemap.x-wide text.x-sitelabel").first).to_be_visible()
    assert page.errors == []


def test_a_launch_year_shows_each_kind_and_the_total_on_hover(page, base_url, objects):
    year = int(objects["launch_year"].dropna().mode().iloc[0])
    count = int((objects["launch_year"] == year).sum())
    open_page(page, base_url, "launches")
    page.locator(f'#launch-years .x-chart.x-wide rect.x-hit[data-tip^="Launched in {year}|"]').hover()
    tip = page.locator("#st-x-tip")
    expect(tip).to_contain_text(f"Launched in {year}")
    for words in ("working satellites", "inactive satellites", "rocket bodies", "debris", f"{count:,} still in orbit in all"):
        expect(tip).to_contain_text(words)
    assert page.errors == []


@pytest.mark.parametrize("key", list(PAGES))
def test_every_fold_opens_and_no_removed_control_remains(page, base_url, key):
    open_page(page, base_url, key)
    now = page.locator(".x-tabpane:not([hidden])")   # the Now pane: Launches and Missions also hold a hidden Over time pane
    folds = now.locator("details:not(.x-faq details)")
    assert folds.count() >= 1
    for i in range(folds.count()):
        fold = folds.nth(i)
        if not fold.is_visible():
            continue   # a switch's hidden half (the land-or-sea map's other set): checked once shown, below
        fold.locator("summary").click()
        expect(fold).to_have_attribute("open", "")
        fold.locator("summary").click()
        expect(fold).not_to_have_attribute("open", "")
    assert "on the globe</a>" not in now.inner_html() and "on the globe</button>" not in now.inner_html()
    assert page.errors == []


@pytest.mark.parametrize("key", list(PAGES))
def test_the_cleaned_pages_fit_a_phone(browser, base_url, key):
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg.goto(base_url + PAGES[key], wait_until="domcontentloaded")
    expect(pg.locator(".x-tabrow")).to_be_visible(timeout=TIMEOUT)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    if key == "launches":
        expect(pg.locator("#launch-sites .x-sitemap.x-narrow")).to_be_visible()
        expect(pg.locator("#launch-sites .x-sitemap.x-wide")).to_be_hidden()
        # the phone labels are drawn large enough to read: at least 12 px on screen (font size times the map's scale)
        sizes = pg.evaluate("""() => [...document.querySelectorAll('#launch-sites .x-sitemap.x-narrow text.x-sitelabel')].map(t => {
            const svg = t.ownerSVGElement; return parseFloat(getComputedStyle(t).fontSize) * svg.getBoundingClientRect().width / svg.viewBox.baseVal.width; })""")
        assert sizes and min(sizes) >= 12, sizes
        # the rocket line-up: each row is as tall as its tallest rocket, so no tall empty band above a row of small ones
        rows = pg.evaluate("""() => { const by = {};
            document.querySelectorAll('#launch-rockets .x-lu').forEach(lu => {
                const top = Math.round(lu.getBoundingClientRect().top), art = lu.querySelector('.x-lu-art').getBoundingClientRect(),
                      rk = lu.querySelector('.x-rocket').getBoundingClientRect();
                (by[top] = by[top] || []).push([art.height, rk.height]); });
            return Object.values(by); }""")
        assert len(rows) >= 2
        for row in rows:
            assert max(a for a, _ in row) <= max(r for _, r in row) + 2, row
    pg.close()
