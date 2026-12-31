"""What the privacy page says, measured in a browser (D-137, D-139): Google Analytics loads only after a yes, a no is kept and
its cookies go. That without a yes no cookie is set, no other site is contacted and nothing is kept beyond the page's own
list, on every page, and that the privacy page fits, are the site sweep's (tests/e2e/test_site_sweep.py, since 31 Dec
2026, D-145: 20 pages here until then). That a place is kept only while "Remember on this device" is ticked:
test_passes.py's test_remember_keeps_the_place_on_this_device_only_while_ticked."""
import re
import urllib.error
import urllib.request

import pytest
from playwright.sync_api import expect

TIMEOUT = 60_000
LIVE, TAG = "https://www.sattrackapp.com", "https://www.googletagmanager.com/gtag/js?id=G-LF4EP2J2F8"


@pytest.fixture
def live(browser, base_url):
    """The app under the site's own address, answered by the test server; Google is a stand-in that records what is asked."""
    context = browser.new_context(ask_analytics=True, viewport={"width": 1280, "height": 800})
    context.google = []

    def site(route):
        request = route.request
        sent = urllib.request.Request(base_url + request.url[len(LIVE):], data=request.post_data_buffer, method=request.method,
                                      headers={k: v for k, v in request.headers.items() if k not in ("host", "accept-encoding")})
        try:
            with urllib.request.urlopen(sent, timeout=60) as r:
                route.fulfill(status=r.status, headers=dict(r.headers), body=r.read())
        except urllib.error.HTTPError as e:
            route.fulfill(status=e.code, headers=dict(e.headers), body=e.read())

    def google(route):
        context.google.append(route.request.url)
        route.fulfill(content_type="text/javascript", body="window.tagRan = true")
    context.route(LIVE + "/**", site)
    context.route("https://www.googletagmanager.com/**", google)
    for name in ("_ga", "_ga_LF4EP2J2F8", "_gallery"):
        context.add_cookies([{"name": name, "value": "x", "domain": ".sattrackapp.com", "path": "/"}])
    yield context
    context.close()


def tag_runs(page):
    """Polled from here: the page's own policy refuses the string a wait_for_function would evaluate."""
    for _ in range(50):
        if page.evaluate("window.tagRan === true"):
            return
        page.wait_for_timeout(200)
    raise AssertionError("the tag was not added")


def cookies(context):
    return sorted(c["name"] for c in context.cookies())


def test_nothing_goes_to_google_until_the_visitor_allows_it(live):
    page = live.new_page()
    page.goto(LIVE + "/fleets", wait_until="load")
    expect(page.locator("#analytics-ask")).to_be_visible()
    page.wait_for_timeout(2500)
    assert live.google == [] and cookies(live) == ["_gallery"]   # cookies from before the question was asked go too
    page.click("#analytics-ask [data-analytics-set=yes]")
    tag_runs(page)
    assert live.google == [TAG] and page.locator("#analytics-ask").count() == 0
    page.goto(LIVE + "/passes?lat=51.5&lon=-0.1#here", wait_until="load")
    tag_runs(page)
    told = page.evaluate("JSON.stringify(dataLayer.map((a) => Array.from(a)))")
    assert LIVE + "/passes" in told and "51.5" not in told and "#here" not in told   # a place in the link isn't sent
    assert page.locator("#analytics-ask").count() == 0


def test_no_is_kept_and_can_be_chosen_later_on_the_privacy_page(live):
    page = live.new_page()
    page.goto(LIVE + "/fleets", wait_until="load")
    page.click("#analytics-ask [data-analytics-set=no]")
    page.goto(LIVE + "/privacy", wait_until="load")
    state = page.locator("#privacy-choice")
    expect(state).to_have_text(re.compile("It is off"), use_inner_text=True, timeout=TIMEOUT)
    page.wait_for_timeout(2500)
    assert live.google == [] and page.locator("#analytics-ask").count() == 0
    page.click("#page-privacy [data-analytics-set=yes]")
    expect(state).to_have_text("It is on, because you allowed it.", use_inner_text=True)
    tag_runs(page)
    page.evaluate("document.cookie = '_ga=1; domain=.sattrackapp.com; path=/'")
    page.click("#page-privacy [data-analytics-set=no]")
    expect(state).to_have_text("It is off.", use_inner_text=True)
    assert cookies(live) == ["_gallery"] and page.evaluate("window['ga-disable-G-LF4EP2J2F8']") is True


def test_global_privacy_control_is_a_no_without_asking(live):
    live.add_init_script("Object.defineProperty(navigator, 'globalPrivacyControl', {get: () => true})")
    page = live.new_page()
    page.goto(LIVE + "/fleets", wait_until="load")
    page.wait_for_timeout(2500)
    assert live.google == [] and page.locator("#analytics-ask").count() == 0


# The strip's one rule is at 768 px (assets/12_analytics_choice.css): the narrowest phone, the first width of the wide
# layout, and a laptop (D-145; 1440, 1024, 901, 390 and 360 sat with one of these). The question shown is a state the
# site sweep does not reach (its visitor has answered), so the page's width with it shown stays here.
@pytest.mark.parametrize("width", [1280, 768, 320])
def test_the_question_covers_nothing_and_gives_its_space_back(browser, base_url, width):
    pg = browser.new_page(ask_analytics=True, viewport={"width": width, "height": 740})
    for path, content in (("/fleets", "main, .x-frame"), ("/sat_visualisation", ".st-tracker-row")):
        pg.goto(base_url + path, wait_until="domcontentloaded")
        expect(pg.locator("#analytics-ask")).to_be_visible(timeout=TIMEOUT)
        first = pg.locator(content).first
        expect(first).to_be_visible(timeout=TIMEOUT)
        strip, bar = pg.locator("#analytics-ask").bounding_box(), pg.locator(".st-topbar").bounding_box()
        assert abs(strip["y"] - (bar["y"] + bar["height"])) <= 1 and strip["x"] == 0 and strip["width"] <= width, path
        below = first.bounding_box()["y"]
        assert below >= strip["y"] + strip["height"] - 1, path
        # with the analytics question showing: the site sweep's visitor has already answered it
        assert pg.evaluate("document.documentElement.scrollWidth") <= width, path
        sizes = pg.eval_on_selector_all("#analytics-ask button", "(b) => b.map((x) => x.offsetWidth)")
        assert max(sizes) - min(sizes) <= 1   # neither answer is made bigger than the other
    pg.click("#analytics-ask [data-analytics-set=no]")
    assert abs(below - pg.locator(".st-tracker-row").first.bounding_box()["y"] - strip["height"]) <= 1
    pg.close()


def test_the_privacy_page_asks_in_its_own_place_and_leaves_no_gap(browser, base_url):
    pg = browser.new_page(ask_analytics=True)
    pg.goto(base_url + "/privacy", wait_until="domcontentloaded")
    expect(pg.locator("#privacy-choice")).to_have_text("You haven't chosen, so it is off.", use_inner_text=True, timeout=TIMEOUT)
    expect(pg.locator("#analytics-ask")).to_be_hidden()
    expect(pg.locator(".st-topbar")).to_have_css("margin-bottom", "0px")
    pg.close()
