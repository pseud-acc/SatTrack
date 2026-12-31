"""The E2E recorder of failed requests (conftest.watch_requests): it skips a request the browser cancelled because the
page moved on, and still catches every real failure. No app server: each page is answered by page.route on a free
local port, and the refused connection goes to a port nothing listens on."""
import pytest

from conftest import LOCAL, _free_port, _record

HANGING = []   # routes left unanswered, so their requests are still loading when the page moves on


BOTH = ["page fixture", "warm page (_record)"]


@pytest.fixture
def rec(request, browser):
    """A page with its recorders. Both ways attach the one watch_requests (conftest): the page fixture's own lines and
    _record (warm_page, the site sweep). Each rule is checked once, on the page fixture; test_a_missing_file_is_caught
    runs on both, which shows each way has the recorder attached (31 Dec 2026, D-145: 18 runs to 10)."""
    if getattr(request, "param", BOTH[0]) == BOTH[0]:
        yield request.getfixturevalue("page")
        return
    context = browser.new_context()
    yield _record(context.new_page())
    context.close()


@pytest.fixture
def site(rec):
    """A tiny site on a free local port: /one and /two are pages, /static/slow.png and /api/slow never answer,
    /static/missing.png is a 404 and /api/broken a 500."""
    origin = f"{LOCAL}:{_free_port()}"
    html = "<!doctype html><title>t</title><body>{}</body>"

    def handle(route):
        path = route.request.url[len(origin):].split("?")[0]
        if path in ("/one", "/two"):
            route.fulfill(status=200, content_type="text/html", body=html.format(path))
        elif path in ("/static/slow.png", "/api/slow"):
            HANGING.append(route)
        elif path == "/static/missing.png":
            route.fulfill(status=404, body="not found")
        elif path == "/api/broken":
            route.fulfill(status=500, body="boom")
        else:
            route.fulfill(status=200, body="")

    rec.route(origin + "/**", handle)
    rec.goto(origin + "/one")
    yield origin
    HANGING.clear()


def start_loading(rec, url):
    with rec.expect_request(url):
        rec.evaluate("(u) => { const i = new Image(); i.src = u; document.body.append(i); window.__img = i; }", url)


def test_an_image_cancelled_by_navigating_away_is_skipped(rec, site):
    start_loading(rec, site + "/static/slow.png")
    with rec.expect_event("requestfailed", lambda r: r.url.endswith("/static/slow.png")) as failed:
        rec.goto(site + "/two")
    assert failed.value.failure == "net::ERR_ABORTED"
    assert rec.errors == []


def test_a_data_request_cancelled_by_navigating_away_is_skipped(rec, site):
    with rec.expect_request(site + "/api/slow"):
        rec.evaluate("(u) => { fetch(u).catch(() => {}); }", site + "/api/slow")
    with rec.expect_event("requestfailed", lambda r: r.url.endswith("/api/slow")):
        rec.goto(site + "/two")
    assert rec.errors == []


def test_a_static_file_cancelled_while_the_page_stays_is_skipped(rec, site):
    """A view swap without navigation (the page drops what it no longer shows): only a static file is skipped."""
    with rec.expect_event("requestfailed", lambda r: r.url.endswith("/static/slow.png")) as failed:
        rec.evaluate("""(u) => { const c = new AbortController(); fetch(u, {signal: c.signal}).catch(() => {});
                                 setTimeout(() => c.abort(), 200); }""", site + "/static/slow.png")
    assert failed.value.failure == "net::ERR_ABORTED"
    assert rec.errors == []


def test_a_data_request_cancelled_while_the_page_stays_is_caught(rec, site):
    with rec.expect_event("requestfailed", lambda r: r.url.endswith("/api/slow")):
        rec.evaluate("""(u) => { const c = new AbortController(); fetch(u, {signal: c.signal}).catch(() => {});
                                 setTimeout(() => c.abort(), 200); }""", site + "/api/slow")
    assert rec.errors == [f"request failed: {site}/api/slow (net::ERR_ABORTED)"]


@pytest.mark.parametrize("rec", BOTH, indirect=True)
def test_a_missing_file_is_caught(rec, site):
    with rec.expect_response(site + "/static/missing.png"):
        rec.evaluate("(u) => { const i = new Image(); i.src = u; document.body.append(i); }", site + "/static/missing.png")
    assert rec.errors == [f"HTTP 404: {site}/static/missing.png"]


def test_a_server_error_is_caught(rec, site):
    with rec.expect_response(site + "/api/broken"):
        rec.evaluate("(u) => fetch(u).then((r) => r.status)", site + "/api/broken")
    assert rec.errors == [f"HTTP 500: {site}/api/broken"]


def test_a_refused_connection_is_caught_even_for_a_static_file_and_when_navigating_away(rec, site):
    closed = f"{LOCAL}:{_free_port()}/static/gone.png"   # nothing listens on this port
    with rec.expect_event("requestfailed", lambda r: r.url == closed) as failed:
        rec.evaluate("(u) => { const i = new Image(); i.src = u; document.body.append(i); }", closed)
    assert failed.value.failure == "net::ERR_CONNECTION_REFUSED"
    rec.goto(site + "/two")
    assert rec.errors == [f"request failed: {closed} (net::ERR_CONNECTION_REFUSED)"]


def test_a_data_request_cancelled_just_before_the_navigation_is_reported_is_skipped(rec, site):
    """The race seen in CI: the cancellation arrives before the navigation that caused it. Here the fetch is aborted by
    the page itself and the navigation follows at once, well inside the grace period."""
    with rec.expect_event("requestfailed", lambda r: r.url.endswith("/api/slow")):
        rec.evaluate("""(u) => { const c = new AbortController(); fetch(u, {signal: c.signal}).catch(() => {});
                                 setTimeout(() => c.abort(), 50); }""", site + "/api/slow")
    rec.goto(site + "/two")
    assert rec.errors == []


def test_a_data_request_cancelled_long_before_a_navigation_is_still_caught(rec, site):
    """Outside the grace period the navigation is not its cause: the failure stays."""
    from conftest import ABORT_GRACE_S
    with rec.expect_event("requestfailed", lambda r: r.url.endswith("/api/slow")):
        rec.evaluate("""(u) => { const c = new AbortController(); fetch(u, {signal: c.signal}).catch(() => {});
                                 setTimeout(() => c.abort(), 50); }""", site + "/api/slow")
    rec.wait_for_timeout(int(ABORT_GRACE_S * 1000) + 500)
    rec.goto(site + "/two")
    assert rec.errors == [f"request failed: {site}/api/slow (net::ERR_ABORTED)"]
