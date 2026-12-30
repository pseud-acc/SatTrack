"""What the privacy page says, measured in a browser (D-137): no cookie, no other site contacted, nothing kept beyond the
list on the page; cookies left by the old analytics tag go; the page's text fits every width."""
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


def test_the_place_is_kept_only_when_asked_and_goes_when_unticked(page, base_url):
    page.goto(base_url + "/passes")
    page.locator("#p-tile-dials, #p-place-change").first.wait_for(timeout=TIMEOUT)
    remember = page.locator("#p-remember")
    if not remember.is_visible():
        page.locator("#p-place-change").click()
    page.locator("#p-city-0").click()
    assert kept(page)[0] == []
    if not remember.is_visible():
        page.locator("#p-place-change").click()
    remember.check()
    assert kept(page)[0] == ["sattrack.passes.v1"]
    remember.uncheck()
    assert kept(page)[0] == []


def test_cookies_from_the_old_analytics_tag_are_removed_and_no_others(page, base_url):
    page.context.add_cookies([{"name": n, "value": "x", "url": base_url} for n in ("_ga", "_ga_LF4EP2J2F8", "_gallery")])
    page.goto(base_url + "/privacy")
    assert [c["name"] for c in page.context.cookies()] == ["_gallery"]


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
