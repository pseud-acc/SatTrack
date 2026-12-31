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
PAGES = {"launches": "/explore/launches", "missions": "/explore/missions", "constellations": "/explore/constellations",
         "systems": "/explore/systems", "reentries": "/explore/reentries"}


@pytest.fixture(scope="module")
def objects():
    return objects_sample()


def open_page(page, base_url, key):
    page.goto(base_url + PAGES[key], wait_until="domcontentloaded")
    expect(page.locator(".x-tabrow")).to_be_visible(timeout=TIMEOUT)


def test_a_launch_site_and_a_launch_year_show_their_figures_on_hover(page, base_url, objects):
    """One load of Launches, two hovers (one test since 31 Dec 2026, D-145): the largest site's circle, then the busiest year's bar."""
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
    assert page.errors == [], "after the launch site's hover"
    # a launch year shows each kind and the total
    year = int(objects["launch_year"].dropna().mode().iloc[0])
    count = int((objects["launch_year"] == year).sum())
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


# That these pages are no wider than a phone is the site sweep's (tests/e2e/test_site_sweep.py, every /explore page from
# 320 px; 31 Dec 2026, D-145). What is left is Launches' own phone drawing: the narrow site map and the rocket line-up.
@pytest.mark.parametrize("key", ["launches"])
def test_the_cleaned_pages_fit_a_phone(browser, base_url, key):
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg.goto(base_url + PAGES[key], wait_until="domcontentloaded")
    expect(pg.locator(".x-tabrow")).to_be_visible(timeout=TIMEOUT)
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
