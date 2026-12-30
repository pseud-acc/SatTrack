"""What the privacy page says, measured in a browser (D-137, D-139): Google Analytics loads only after a yes, a no is kept and
its cookies go; without a yes no cookie is set, no other site is contacted and nothing is kept beyond the page's own list; the
page's text fits every width. That a place is kept only while "Remember on this device" is ticked: test_passes.py's
test_remember_keeps_the_place_on_this_device_only_while_ticked."""
import re
import urllib.error
import urllib.request

import pytest
from playwright.sync_api import expect

from app.layouts.layout_pages import KEPT_IN_BROWSER

TIMEOUT = 60_000
KEYS = tuple(k for keys, _, _ in KEPT_IN_BROWSER for k in keys)
PATHS = ["/", "/sat_visualisation", "/passes", "/events", "/events/launches", "/events/close-passes", "/events/reentries/soon",
         "/events/orbit-changes", "/explore", "/explore/orbits", "/fleets", "/fleets/gps", "/radio", "/data", "/data/objects",
         "/satellite/25544", "/sources", "/faq", "/about", "/privacy"]


def kept(page):
    return page.evaluate("[Object.keys(localStorage), Object.keys(sessionStorage), document.cookie]")


def test_a_visit_sets_no_cookie_contacts_no_other_site_and_keeps_only_what_the_page_lists(page, base_url):
    set_by_server = []
    page.context.on("response", lambda r: set_by_server.append(r.url) if "set-cookie" in r.headers else None)
    for path in PATHS:
        page.goto(base_url + path, wait_until="load")
        page.wait_for_timeout(1200)   # anything a page adds once it is idle
        local, session, cookie = kept(page)
        assert [k for k in local if not k.startswith(KEYS)] == [] and session == [] and cookie == "", path
    assert page.context.cookies() == [] and set_by_server == []
    assert page.offsite == []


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


@pytest.mark.parametrize("width", [1440, 1280, 1024, 901, 768, 390, 360, 320])
def test_the_question_fits_and_leaves_the_menu_free(browser, base_url, width):
    pg = browser.new_page(ask_analytics=True, viewport={"width": width, "height": 740})
    pg.goto(base_url + "/fleets", wait_until="load")
    box, menu = pg.locator("#analytics-ask").bounding_box(), pg.locator(".st-nav").first.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width and box["y"] + box["height"] <= 740
    assert menu["y"] < 100 or box["y"] + box["height"] <= menu["y"]
    sizes = pg.eval_on_selector_all("#analytics-ask button", "(b) => b.map((x) => x.offsetWidth)")
    assert max(sizes) - min(sizes) <= 1   # neither answer is made bigger than the other
    pg.close()


@pytest.mark.parametrize("width", [1440, 1280, 1024, 901, 768, 390, 360, 320])
def test_the_page_fits(browser, base_url, width):
    pg = browser.new_page(viewport={"width": width, "height": 844})
    pg.goto(base_url + "/privacy")
    expect(pg.locator("#privacy-date")).to_be_visible(timeout=TIMEOUT)
    assert pg.evaluate("document.documentElement.scrollWidth") <= width
    out = pg.evaluate("""() => [...document.querySelectorAll('#page-privacy *, #app-footer *')].filter((e) => {
        const r = e.getBoundingClientRect(); return r.width && (r.left < 0 || r.right > innerWidth); }).map((e) => e.outerHTML.slice(0, 80))""")
    assert out == []
    pg.close()
