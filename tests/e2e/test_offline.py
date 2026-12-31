"""No browser test can reach anything but the local test server (conftest.launch_offline), and the site never tries to
(D-137: no page asks another site for anything).

The page shell once loaded Google's analytics tag, and a test that opened its page with a plain browser.new_page() sent
page views to the live property from CI. The tag is gone; these tests keep both halves true: nothing leaves, and a
request that did try would be stopped.
"""
import pytest
from playwright.sync_api import Error

from conftest import LOCAL, OFFSITE

ELSEWHERE = "https://example.com/"


def _record(context):
    seen = {"requests": [], "failed": [], "answered": []}
    context.on("request", lambda r: seen["requests"].append(r.url))
    context.on("requestfailed", lambda r: seen["failed"].append(r.url))
    context.on("response", lambda r: seen["answered"].append(r.url))
    return seen


def _offsite(urls):
    return [u for u in urls if u.startswith(("http:", "https:")) and not u.startswith(LOCAL)]


def _check(pg, seen, base_url):
    """The page asks only the app for things, and an off-site address is aborted before any network."""
    pg.goto(base_url, wait_until="load")
    pg.wait_for_timeout(2500)   # what the page adds once it is idle (the old tag came up to 2 s after the load event)
    assert _offsite(seen["requests"]) == []
    with pytest.raises(Error):
        pg.goto(ELSEWHERE, timeout=15_000)
    assert ELSEWHERE in seen["failed"] and not _offsite(seen["answered"]), seen


@pytest.mark.parametrize("opened_with", ["browser.new_page", "browser.new_context"])
def test_pages_a_test_opens_itself_are_offline(browser, base_url, opened_with):
    """The paths tests use directly, not the page fixture."""
    if opened_with == "browser.new_page":
        pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        context = pg.context
    else:
        context = browser.new_context(viewport={"width": 1366, "height": 900})
        pg = context.new_page()
    try:
        _check(pg, _record(context), base_url)
    finally:
        context.close()


# The page fixture opens its page with browser.new_context (conftest.page), the second of the two ways above, so it is
# offline by the same wrapped call: its own run of _check repeated that one (removed 31 Dec 2026, D-145).


def test_off_site_requests_fail_even_without_the_route(browser):
    """The second layer: with the context's route removed, the browser's dead proxy still stops the request, so a
    test that unroutes or replaces routes can't leak either."""
    context = browser.new_context()
    try:
        context.unroute(OFFSITE)
        seen = _record(context)
        pg = context.new_page()
        with pytest.raises(Error):
            pg.goto(ELSEWHERE, timeout=15_000)
        assert not seen["answered"], seen["answered"]
    finally:
        context.close()
