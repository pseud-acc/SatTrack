"""The words each page has before its scripts run (D-132): there with scripts off, gone once the page is drawn."""
from playwright.sync_api import expect

from test_viewer import TIMEOUT_S, check_security

PATHS = ["/", "/sat_visualisation", "/passes", "/events", "/events/launches", "/explore", "/sources", "/faq", "/privacy", "/about"]


def test_with_scripts_off_every_page_says_what_it_is_and_leads_on(browser, base_url):
    context = browser.new_context(viewport={"width": 390, "height": 844}, java_script_enabled=False)
    page = context.new_page()
    try:
        for path in PATHS:
            assert page.goto(base_url + path).status == 200
            expect(page.locator("h1")).to_have_count(1)
            expect(page.locator("h1")).to_be_visible()
            assert len(page.locator("#st-intro main").inner_text().split()) >= 40, path
            assert "need JavaScript" in page.content(), path   # in <noscript>, which Playwright's scripts-off mode doesn't draw
            box = page.locator("#st-intro").bounding_box()
            assert box["x"] >= 0 and box["x"] + box["width"] <= 390, path
        page.locator("#st-intro nav a", has_text="Passes over me").click()
        expect(page).to_have_url(base_url + "/passes")
        assert page.goto(base_url + "/no-such-page").status == 404
        expect(page.locator("h1")).to_have_text("There’s no page at this address")
    finally:
        context.close()


def test_the_words_go_when_the_page_is_drawn_and_the_tab_follows_the_page(page, base_url):
    """On every page the first words go, the page is drawn, the footer shows and nothing is refused by the policy: the
    site sweep waits for and checks exactly that on each page it opens (tests/e2e/test_site_sweep.py; ten pages were
    opened here for it until 31 Dec 2026, D-145). Here, About, and what only a move inside the app shows."""
    page.goto(base_url + "/about")
    expect(page.locator("#st-intro")).to_have_count(0, timeout=TIMEOUT_S * 1000)
    expect(page.locator("#page-content > *").first).to_be_attached()
    expect(page.locator("#app-footer")).not_to_have_css("visibility", "hidden", timeout=TIMEOUT_S * 1000)
    check_security(page)
    # on from About to Questions inside the app: the tab's title changes with no reload
    page.evaluate("window.__sameDocument = true")
    page.locator("#app-footer a[href='/faq']").click()
    expect(page).to_have_title("Questions about satellites and SatTrack · SatTrack")
    assert page.evaluate("window.__sameDocument") is True
    page.go_back()
    expect(page).to_have_title("About SatTrack: a free, open-source satellite tracker")
    assert page.errors == []
