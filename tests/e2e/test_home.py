"""E2E: the home page of the front-page refresh (owner's pick B · Balanced, split hero L1, 17 Dec 2026; D-103).

- The live globe draws: the tracker's worker places the objects the tracker opens with (as many as the sample's
  active payloads with a position, counted here with plain pandas over the objects dataset), and the canvas has
  drawn frames. It takes no input: a wheel over it scrolls the page, and a click opens the tracker.
- The hero's search box finds a satellite from the search list and opens the tracker with it selected.
- Every control on the home page leads somewhere (no dead controls): each link and button is followed.
- At 1366, 390 and 360 px: no sideways scrolling, nothing overlaps the globe, the "Right now" cards' "Source and
  method" lines sit level on desktop, and on a phone the globe sits above the headline.
Runs headless (conftest), offline, with no browser errors.
"""
import gzip
import json
import re

import pandas as pd
import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR

TIMEOUT = 60_000


def wait_globe(page, timeout_s=90):
    for _ in range(timeout_s * 4):
        state = page.evaluate("() => window.sattrackHomeGlobe || null")
        if state and (state["ready"] or state["error"]):
            return state
        page.wait_for_timeout(250)
    raise AssertionError("the home globe never became ready")


def globe_settled(page, quiet_ms=1000, timeout_s=90):
    """The globe is ready and has stopped fetching (its sky pictures load after its first frame): no new resource
    for `quiet_ms`. Leaving the page before then aborts its requests, which the page fixture counts as failures."""
    assert wait_globe(page, timeout_s)["error"] is None
    count, since = -1, 0
    for _ in range(timeout_s * 10):
        n = page.evaluate("performance.getEntriesByType('resource').length")
        if n != count:
            count, since = n, 0
        else:
            since += 100
            if since >= quiet_ms:
                return
        page.wait_for_timeout(100)


def active_payloads():
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))
    df = pd.DataFrame.from_records(doc["records"])
    return df[(df["object_type"] == "PAYLOAD") & (df["operational_status"] == "Active")]


def home_globe_objects():
    """What the home globe may draw (owner, 17 Dec 2026): working satellites in low Earth orbit or the geosynchronous
    belt (orbit classes LEO, GSO, GEO, D-067), not highly elliptical. The sample holds fewer than variant A's 2,000, so
    both variants draw all of them."""
    w = active_payloads()
    return w[w["orbit_class"].isin(["LEO", "GSO", "GEO"]) & (w["flag_highly_elliptical"] != 1)]


def test_the_globe_draws_the_trackers_opening_objects_and_opens_the_tracker(page, base_url):
    page.goto(base_url + "/", wait_until="domcontentloaded")
    state = wait_globe(page)
    assert state["error"] is None, state
    # every object it may draw that the worker could place (a failed propagation is NaN and not drawn): at most the
    # count, and most of them (the sample's element sets are recent); no MEO, no dot with a ring
    n = len(home_globe_objects())
    assert len(active_payloads()) > n, "the sample has MEO satellites to leave out"
    assert 0.8 * n <= state["points"] <= n, (state["points"], n)
    assert state["outlined"] == 0 and state["variant"] == "a"
    page.wait_for_timeout(500)
    assert page.evaluate("window.sattrackHomeGlobe.frames") > 0
    # no input: a wheel over the globe scrolls the page instead of zooming
    box = page.locator("#home-globe").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, 400)
    page.wait_for_timeout(300)
    assert page.evaluate("window.scrollY") > 0
    page.evaluate("window.scrollTo(0, 0)")
    globe_settled(page)
    page.locator("#home-globe").click()
    expect(page).to_have_url(re.compile(r"/sat_visualisation$"), timeout=TIMEOUT)
    assert page.errors == []


def test_the_hero_search_opens_the_tracker_on_the_chosen_satellite(page, base_url):
    page.goto(base_url + "/", wait_until="domcontentloaded")
    box = page.locator("#home-search-input")
    expect(box).to_be_visible(timeout=TIMEOUT)
    globe_settled(page)   # its requests done before the page is left
    name = sorted(n for n in active_payloads()["object_name"].dropna() if n.isascii() and len(n) > 4)[0]
    box.fill(name)
    row = page.locator("#home-search-list .st-search-row").first
    expect(row).to_be_visible(timeout=TIMEOUT)
    sat = row.get_attribute("data-id")
    row.click()
    expect(page).to_have_url(re.compile(rf"/sat_visualisation#v=1&sat={sat}$"), timeout=TIMEOUT)
    assert page.errors == []


def test_every_home_control_leads_somewhere(page, base_url):
    """No dead controls: every link and button on the home page (outside the top bar) is followed and reaches a page
    with content, or (Source and method) opens its text."""
    page.goto(base_url + "/", wait_until="domcontentloaded")
    expect(page.locator("#home-title")).to_be_visible(timeout=TIMEOUT)
    globe_settled(page)
    hrefs = page.evaluate("""() => [...document.querySelectorAll('.st-fp a[href]')].map(a => a.getAttribute('href'))""")
    assert "/sat_visualisation" in hrefs and "/explore" in hrefs and "/passes" in hrefs
    for href in sorted(set(hrefs) - {"/sat_visualisation"}):
        if href.startswith("/sat_visualisation"):
            continue                                   # the tracker's own links: checked by the search journey
        r = page.request.get(base_url + href)
        assert r.status == 200, href
    for summary in page.locator(".st-fp-depth summary").all():
        summary.click()
    for text in page.locator(".st-fp-depth p").all():
        expect(text).to_be_visible()
    # no visible button but the page's links (the search box's phone opener is hidden: the box is always open here)
    assert page.locator(".st-fp button:visible").count() == 0
    page.locator("#home-events").click()
    expect(page.locator(".x-ptitle, .x-fx-page").first).to_be_visible(timeout=TIMEOUT)
    assert page.errors == []


@pytest.mark.parametrize("width,height", [(1366, 900), (390, 844), (360, 780)])
def test_the_home_page_fits_each_width(browser, base_url, width, height):
    phone = width < 500
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base_url + "/", wait_until="domcontentloaded")
        state = wait_globe(pg)
        assert state["error"] is None and state["points"] > 0, state
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
        geo = pg.evaluate("""() => { const r = (s) => document.querySelector(s).getBoundingClientRect();
            const g = r('#home-globe'), t = r('#home-title');
            const over = [...document.querySelectorAll('.st-fp-copy *')].some(e => { const b = e.getBoundingClientRect();
              return b.width && b.height && b.left < g.right && b.right > g.left && b.top < g.bottom && b.bottom > g.top; });
            return {globeTop: g.top, globeH: g.height, titleTop: t.top, over,
                    depth: [...document.querySelectorAll('.st-fp-depth')].map(e => Math.round(e.getBoundingClientRect().top))}; }""")
        assert not geo["over"], geo
        assert geo["globeH"] >= 200, geo
        if phone:
            assert geo["globeTop"] < geo["titleTop"] and geo["globeH"] <= 300, geo
        else:
            assert len(set(geo["depth"])) <= 1, geo
        assert errors == []
    finally:
        context.close()


def test_variant_b_draws_the_same_orbits_with_no_rings(page, base_url):
    page.goto(base_url + "/?home=b", wait_until="domcontentloaded")
    state = wait_globe(page)
    n = len(home_globe_objects())
    assert state["error"] is None and state["variant"] == "b" and 0.8 * n <= state["points"] <= n, state
    assert state["outlined"] == 0
    globe_settled(page)
    assert page.errors == []


def test_the_opening_moves_from_the_first_frame_and_the_lights_are_mipmappable(page, base_url):
    """Owner, 17 Dec 2026: the view reveals the Milky Way, the Sun and the Moon early, closer and slower, and "should
    start slowly zooming in straight away". The first view has the Sun and the Earth in frame and the camera is already
    moving in; it ends on the turning view. The city lights are resampled to a power of two (2048 x 1024) so Cesium
    mipmaps them and they don't flash."""
    page.goto(base_url + "/", wait_until="domcontentloaded")
    assert wait_globe(page)["error"] is None
    first = page.evaluate("window.sattrackHomeGlobe.onScreen()")
    assert first["sun"] is not None and first["earth"] is not None, first
    assert page.evaluate("window.sattrackHomeGlobe.phase") == "moving"
    r = lambda c: sum(x * x for x in c[:3]) ** 0.5
    start = r(page.evaluate("window.sattrackHomeGlobe.camera()"))
    page.wait_for_timeout(1500)
    assert r(page.evaluate("window.sattrackHomeGlobe.camera()")) < start, "the camera is moving in within 1.5 s"
    for _ in range(100):
        if page.evaluate("window.sattrackHomeGlobe.phase") == "turning":
            break
        page.wait_for_timeout(250)
    assert page.evaluate("window.sattrackHomeGlobe.phase") == "turning"
    assert page.evaluate("window.sattrackHomeGlobe.lights") == "2048x1024"
    assert page.errors == []


def test_reduced_motion_keeps_the_first_view_still(browser, base_url):
    context = browser.new_context(viewport={"width": 1366, "height": 900}, reduced_motion="reduce")
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base_url + "/", wait_until="domcontentloaded")
        assert wait_globe(pg)["error"] is None
        before = pg.evaluate("window.sattrackHomeGlobe.camera()")
        pg.wait_for_timeout(4000)
        assert pg.evaluate("window.sattrackHomeGlobe.phase") == "still"
        assert pg.evaluate("window.sattrackHomeGlobe.camera()") == before
        assert pg.evaluate("window.sattrackHomeGlobe.onScreen()")["sun"] is not None
        assert errors == []
    finally:
        context.close()
