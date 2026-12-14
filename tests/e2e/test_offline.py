"""No browser test can reach anything but the local test server (conftest.launch_offline).

The page shell loads Google's analytics tag (run_app.py index_string). A test that opened its page with a plain
browser.new_page() used to skip the page fixture's blocking, so the tag ran on CI and sent page views to the live
analytics property. These tests open pages the ways tests do and check that nothing left 127.0.0.1.
"""
import pytest
from playwright.sync_api import Error

from conftest import LOCAL, OFFSITE

GA_HOSTS = ("https://www.googletagmanager.com/", "https://www.google-analytics.com/")


def _record(context):
    seen = {"requests": [], "failed": [], "answered": []}
    context.on("request", lambda r: seen["requests"].append(r.url))
    context.on("requestfailed", lambda r: seen["failed"].append(r.url))
    context.on("response", lambda r: seen["answered"].append(r.url))
    return seen


def _check_blocked(seen):
    offsite = [u for u in seen["requests"] if u.startswith(("http:", "https:")) and not u.startswith(LOCAL)]
    # The analytics tag tried to load (so this test would see a leak) and was stopped before any network.
    assert any(u.startswith(GA_HOSTS) for u in offsite), offsite
    assert all(u in seen["failed"] for u in offsite), offsite
    assert not [u for u in seen["answered"] if not u.startswith(LOCAL)], seen["answered"]


@pytest.mark.parametrize("opened_with", ["browser.new_page", "browser.new_context"])
def test_pages_a_test_opens_itself_are_offline(browser, base_url, opened_with):
    """The paths tests use directly, not the page fixture: the analytics tag's request is aborted."""
    if opened_with == "browser.new_page":
        pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        context = pg.context
    else:
        context = browser.new_context(viewport={"width": 1366, "height": 900})
        pg = context.new_page()
    try:
        seen = _record(context)
        pg.goto(base_url)
        pg.wait_for_function("() => Array.isArray(window.dataLayer) && window.dataLayer.length > 0")
        pg.wait_for_load_state("networkidle")
        _check_blocked(seen)
    finally:
        context.close()


def test_the_page_fixture_is_offline(page, base_url):
    seen = _record(page.context)
    page.goto(base_url)
    page.wait_for_load_state("networkidle")
    _check_blocked(seen)


def test_off_site_requests_fail_even_without_the_route(browser):
    """The second layer: with the context's route removed, the browser's dead proxy still stops the request, so a
    test that unroutes or replaces routes can't leak either."""
    context = browser.new_context()
    try:
        context.unroute(OFFSITE)
        seen = _record(context)
        pg = context.new_page()
        with pytest.raises(Error):
            pg.goto("https://www.googletagmanager.com/gtag/js", timeout=15_000)
        assert not seen["answered"], seen["answered"]
    finally:
        context.close()
