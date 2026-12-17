"""E2E: the page per object, /satellite/<SATCAT number> (roadmap 5.4, D-062), on the sample in headless Chromium.

- The page reads in full with JavaScript switched off (what a search engine or a link preview gets), and its copy
  buttons, which need a script, are not shown then.
- Every control does something (no dead controls): "Show it on the globe" opens the tracker with the object selected,
  even one the opening filters hide; "Copy link" and "Copy citation" copy the page's address and its citation; on a
  phone the top bar's menu button opens the links, and a link in it goes to its page.
- The tracker's details card has a "Page" link that opens the selected object's page: tests/e2e/test_selection.py.
- No JavaScript or console error, no failed request to the app, no off-site request beyond the page shell's existing
  third party, and no Content-Security-Policy report.
"""
import gzip
import json
from pathlib import Path

from playwright.sync_api import expect

from tests.e2e.test_viewer import check_security, sample_records, wait_until

REPO_ROOT = Path(__file__).resolve().parents[2]
SITE = "https://www.sattrackapp.com"


def with_details(object_type):
    """A sample object of this type that has an object_detail record."""
    detail = json.loads(gzip.decompress((REPO_ROOT / "tests" / "app_data" / "object_detail.json.gz").read_bytes()))
    have = {r["satcat_id"]: r for r in detail["records"]}
    rec = next(r for r in sample_records()["records"] if r["object_type"] == object_type and r["satcat_id"] in have)
    return rec, have[rec["satcat_id"]]


def test_the_page_reads_in_full_without_javascript(browser, base_url):
    rec, det = with_details("PAYLOAD")
    context = browser.new_context(java_script_enabled=False)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        response = pg.goto(f"{base_url}/satellite/{rec['satcat_id']}")
        assert response.status == 200
        expect(pg.locator("h1")).to_have_text(rec["object_name"])
        assert pg.title() == f"{rec['object_name']} (SATCAT {rec['satcat_id']}) · SatTrack"
        expect(pg.locator("#sat-sec-identity")).to_contain_text(str(rec["satcat_id"]))
        expect(pg.locator("#sat-sec-organisations")).to_contain_text(det["owner_org_names"][0])
        expect(pg.locator("#sat-sec-orbit")).to_contain_text("USSPACECOM via Space-Track.org")
        expect(pg.locator("#sat-credits")).to_contain_text("must not be used for conjunction (collision) assessment")
        expect(pg.locator("#sat-citation")).to_contain_text(f"{SITE}/satellite/{rec['satcat_id']}")
        expect(pg.locator("#sat-open-globe")).to_be_visible()
        expect(pg.locator("#sat-copy-link")).to_be_hidden()    # a button that could do nothing is not shown
        expect(pg.locator("#sat-copy-cite")).to_be_hidden()
    finally:
        context.close()


def test_copy_link_and_copy_citation(page, base_url):
    """Also the page's enforced-CSP check (folded in from test_csp_enforced.py's satellite-page test, 14 Dec 2026: the
    same URL in the same fresh context): the policy is sent enforced, not report-only, and after the page has settled
    (network idle, then the CSP test's SETTLE_MS) nothing was blocked and nothing went off-site."""
    from tests.e2e.test_csp_enforced import settle as csp_settle
    rec, _ = with_details("PAYLOAD")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    response = page.goto(f"{base_url}/satellite/{rec['satcat_id']}", wait_until="load")
    assert response.status == 200
    headers = response.all_headers()
    assert "content-security-policy" in headers and "content-security-policy-report-only" not in headers
    expect(page.locator("h1")).to_have_text(rec["object_name"])
    link = page.locator("#sat-copy-link")
    expect(link).to_be_visible()
    link.click()
    wait_until(page, "() => window.sattrackPage.copied && window.sattrackPage.copied.id === 'sat-copy-link'")
    copied = page.evaluate("window.sattrackPage.copied")
    assert copied["ok"] and copied["text"] == f"{SITE}/satellite/{rec['satcat_id']}"
    expect(link).to_have_text("Copied")
    expect(link).to_have_text("Copy link", timeout=5000)
    page.locator("#sat-copy-cite").click()
    wait_until(page, "() => window.sattrackPage.copied.id === 'sat-copy-cite'")
    cite = page.evaluate("window.sattrackPage.copied")
    assert cite["ok"] and cite["text"] == page.locator("#sat-citation").text_content()
    assert f"SATCAT {rec['satcat_id']}" in cite["text"] and "USSPACECOM via Space-Track.org" in cite["text"]
    # the page's stylesheets are the app's own: the content sits in the Explore pages' frame, dark like the rest
    assert page.evaluate("getComputedStyle(document.querySelector('.x-sat-dl')).display") == "grid"
    csp_settle(page)   # network idle, then SETTLE_MS: late fetches have had time to be blocked, as in the CSP test
    assert page.errors == []
    check_security(page)


def test_show_it_on_the_globe_opens_the_tracker_with_the_object_selected(page, viewer_url):
    """A debris object, which the tracker's opening filters hide: the link still selects and shows it (D-024)."""
    rec, _ = with_details("DEBRIS")
    page.goto(f"{viewer_url}/satellite/{rec['satcat_id']}", wait_until="load")
    page.locator("#sat-open-globe").click()
    page.wait_for_url(f"**/sat_visualisation#v=1&sat={rec['satcat_id']}")
    wait_until(page, "() => window.sattrackViewer && window.sattrackViewer.ready")
    wait_until(page, f"() => window.sattrackViewer.selection && window.sattrackViewer.selection.satcat_id === {rec['satcat_id']}")
    expect(page.locator("#sattrack-select .sattrack-select-name")).to_have_text(rec["object_name"])
    assert page.errors == []


def test_on_a_phone_the_menu_button_opens_the_links(browser, base_url):
    rec, _ = with_details("PAYLOAD")
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"{base_url}/satellite/{rec['satcat_id']}", wait_until="load")
        assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth")   # nothing runs off the side
        sources = pg.locator("#navbar-collapse a", has_text="Sources")
        expect(sources).to_be_hidden()
        pg.locator("#navbar-toggler").tap()
        expect(sources).to_be_visible()
        expect(pg.locator("#navbar-toggler")).to_have_attribute("aria-expanded", "true")
        pg.locator("#navbar-toggler").tap()
        expect(sources).to_be_hidden()
        pg.locator("#navbar-toggler").tap()
        sources.tap()
        pg.wait_for_url("**/sources")
        expect(pg.locator("#page-sources")).to_be_visible()
        assert errors == []
    finally:
        context.close()
