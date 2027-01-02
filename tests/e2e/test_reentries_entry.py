"""E2E: Re-entries' own page (/re-entries, UX rule N8, D-148), on the sample with the forecasts' clock frozen (tests/e2e/serve.py).

Only what a browser can answer; its words, figures, links and addresses are in tests/app/test_reentries_entry.py.
- It fits: nothing runs off the screen or out of its box with a long object name and the longest margin sentence, at 320 px,
  each side of where the page's padding changes (700 | 701 px) and of where its rows go from one column to two (731 | 732 px),
  and on a laptop. The page is built by the helper Launches' page uses, and is measured the same way (FIT, from its test).
- A press on the bar's label, a phone's tab or a re-entry page's crumb loads it in full from a Dash page, and its rows lead on.
Runs headless (conftest), offline.
"""
import re

import pytest
from playwright.sync_api import expect

from test_launches_entry import FIT, SIZES

TIMEOUT = 60_000
PAGE = "#page-reentries"


def fit(pg):
    return pg.evaluate(FIT.replace("#page-launches", PAGE))


@pytest.mark.parametrize("width,height,columns", SIZES)
def test_the_page_fits_with_the_longest_words(browser, base_url, width, height, columns):
    phone = width < 500
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)
    pg = context.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    try:
        pg.goto(base_url + "/re-entries", wait_until="load")
        expect(pg.locator(f"{PAGE} h1")).to_have_text("Re-entries from orbit", timeout=TIMEOUT)
        pg.evaluate("document.fonts.ready")
        assert pg.locator("#le-rows .x-lrow").count() == 3
        assert fit(pg) == {"bad": [], "page": 0, "columns": columns}, width
        # a long name with nowhere to break, the longest sentence about the margin, and the button's longest words
        pg.evaluate("""() => {
            document.getElementById('le-next-title').textContent = 'CZ-5B-Y9-CORE-STAGE-ROCKET-BODY-FRAGMENT-0123456789 is due to fall back to Earth';
            document.getElementById('le-next-said').textContent = 'Expected at about 23:59 UTC on 30 September, ±120 hours. That’s about 160 trips round the Earth, so nobody can say where yet.';
            document.getElementById('le-next-go').textContent = 'See all 199 re-entry forecasts'; }""")
        assert fit(pg) == {"bad": [], "page": 0, "columns": columns}, width
        assert errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width,height", [(1366, 768), (390, 844)])
def test_the_label_and_a_crumb_load_the_page_from_a_dash_page_and_its_rows_lead_on(browser, base_url, width, height):
    """/re-entries is written by the server and the pages under it are Dash's: a press from one of them must load it, not ask
    Dash's router for a page it doesn't have. On a phone the label is the Re-entries tab at the foot."""
    phone = width < 500
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)
    pg = context.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    try:
        pg.goto(base_url + "/re-entries/numbers", wait_until="domcontentloaded")
        expect(pg.locator(".x-ptitle")).to_have_text("Re-entries in numbers", timeout=TIMEOUT)
        (pg.locator("#nav-reentries").tap if phone else pg.locator("#nav-reentries").click)()
        if phone:   # the tab opens its list, whose last entry is the page (D-153)
            pg.locator("#nav-reentries-pv-all").tap()
        expect(pg).to_have_url(base_url + "/re-entries", timeout=TIMEOUT)
        expect(pg.locator(f"{PAGE} h1")).to_have_text("Re-entries from orbit", timeout=TIMEOUT)
        expect(pg.locator("#nav-reentries")).to_have_attribute("aria-current", "page")
        for key, title in (("soon", re.compile("Next to fall|Coming down soon")), ("history", re.compile("come down|Re-entered objects")), ("numbers", "Re-entries in numbers")):
            pg.locator(f"#le-row-{key}").click()
            expect(pg.locator("#page-content .x-ptitle").first).to_contain_text(title, timeout=TIMEOUT)
            expect(pg.locator(f"#st-topic-reentries-{key}")).to_have_attribute("aria-current", "page")
            pg.locator("#page-content .x-crumbs a").first.click()
            expect(pg.locator(f"{PAGE} h1")).to_have_text("Re-entries from orbit", timeout=TIMEOUT)
        pg.locator("#le-next-go").click()
        expect(pg).to_have_url(base_url + "/re-entries/soon", timeout=TIMEOUT)
        expect(pg.locator("#fx-list .x-re-fr[data-id]").first).to_be_visible(timeout=TIMEOUT)
        assert errors == []
    finally:
        context.close()
