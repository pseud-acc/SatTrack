"""The Content-Security-Policy is enforced (roadmap 3.6, D-041): every page a visitor can open loads with no CSP
violation and no console error. Under an enforced policy a violation is a blocked script, worker, image or request,
so anything listed here would be broken for visitors, not only reported.

Every page as it first opens is the site sweep's (tests/e2e/test_site_sweep.py, since 31 Dec 2026, D-145: every page
of the menus and the sitemap at each of its sizes, where this file's walk had 15 pages and missed /events, /fleets,
/data, /radio and /privacy). Here: the pages after something is pressed, which one plain load does not show.
"""
from playwright.sync_api import expect

from test_satellite_page import with_details
from test_viewer import TIMEOUT_S, check_security, wait_until

SETTLE_MS = 1500   # after the page is ready: late fetches (fragments, workers, images) have time to be blocked


def settle(page):
    try:
        page.wait_for_load_state("networkidle", timeout=TIMEOUT_S * 1000)
    except Exception:   # a page that keeps a connection open is still checked, after the settle time
        pass
    page.wait_for_timeout(SETTLE_MS)


def assert_clean(page, response):
    headers = response.all_headers()
    assert "content-security-policy" in headers and "content-security-policy-report-only" not in headers
    check_security(page)   # no CSP violation (KNOWN_CSP is empty) and no off-site request
    assert page.errors == []


def open_page(page, base_url, path):
    response = page.goto(base_url + path, wait_until="load")
    assert response.status == 200, path
    return response


def test_tracker_globe_flat_map_and_list_with_no_csp_violation(page, base_url):
    """The globe (Cesium's workers and WebAssembly, 'wasm-unsafe-eval' and the patched eval), the Flat map and the
    List."""
    response = open_page(page, base_url, "/sat_visualisation")
    wait_until(page, "() => !!(window.sattrackViewer && (window.sattrackViewer.ready || window.sattrackViewer.error))")
    assert page.evaluate("window.sattrackViewer.error") is None
    wait_until(page, "() => window.sattrackViewer.shownCount > 0")
    page.get_by_role("tab", name="Flat map").click()
    wait_until(page, "() => window.sattrackViewer.sceneMode === '2d' && window.sattrackViewer.morphing === false")
    page.get_by_role("tab", name="List", exact=True).click()
    page.wait_for_timeout(SETTLE_MS)
    assert_clean(page, response)


def test_reentry_object_page_with_no_csp_violation(page, base_url):
    """One object's forecast page, reached from the table as a visitor does."""
    page.route("**/data/history/*.json", lambda r: r.fulfill(json=None))   # the sample has no height history
    response = open_page(page, base_url, "/events/reentries/soon")
    link = page.locator("#fx-list a.x-re-go").first
    expect(link).to_be_visible(timeout=TIMEOUT_S * 1000)
    link.click()
    expect(page.locator("#fx-name")).to_be_visible(timeout=TIMEOUT_S * 1000)
    settle(page)
    assert_clean(page, response)


def test_passes_page_with_no_csp_violation(page, base_url):
    """The pass predictor (its own worker, static/passes), with a sample satellite chosen."""
    rec, _ = with_details("PAYLOAD")
    response = open_page(page, base_url, f"/passes?sat={rec['satcat_id']}")
    settle(page)
    assert_clean(page, response)


# The satellite page's CSP check runs in tests/e2e/test_satellite_page.py::test_copy_link_and_copy_citation, on the
# same URL after it has pressed both copy buttons (folded in 14 Dec 2026).
