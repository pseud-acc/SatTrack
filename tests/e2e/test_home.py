"""E2E: the home page of the front-page refresh (owner's pick B · Balanced, split hero L1, 17 Dec 2026; D-103).

- The live globe draws: the tracker's worker places the objects the tracker opens with (as many as the sample's
  active payloads with a position, counted here with plain pandas over the objects dataset), and the canvas has
  drawn frames. It takes no input: a wheel over it scrolls the page, and a click opens the tracker.
- The hero's search box finds a satellite from the search list and opens the tracker with it selected.
- Every control on the home page leads somewhere (no dead controls): each link and button is followed.
- At 1366, 390 and 360 px: no sideways scrolling; the globe spans the window behind the hero's text and, once the
  opening ends, the Earth sits clear of the text (beside it on desktop, above it on a phone).
- "The story in numbers" at 1280 and 390 px: History, Now and Next in that order; no sideways scrolling; no text
  overlapping other text or leaving its card; on a laptop the cards share rows (figures, small figures and buttons
  line up) and each small figure stacks its icon above its number; each button opens its page (every other link in
  the cards: test_production_controls.py).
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
    belt (orbit classes LEO, GSO, GEO, D-067); all of them (owner's pick B, 18 Dec 2026)."""
    w = active_payloads()
    return w[w["orbit_class"].isin(["LEO", "GSO", "GEO"])]


def test_the_globe_draws_the_trackers_opening_objects_and_opens_the_tracker(page, base_url):
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    page.goto(base_url + "/", wait_until="domcontentloaded")
    state = wait_globe(page)
    assert state["error"] is None, state
    # its own small dataset, downloaded once (the page's early fetch takes the response's preload), and never the
    # tracker's objects dataset (D-103 note, 20 Dec 2026)
    assert len([u for u in asked if "/data/home_globe.json?v=" in u]) == 1, [u for u in asked if "/data/" in u]
    assert not [u for u in asked if "objects.json" in u]
    # one reveal: the dots, the sky and the city lights were all in when it faded in
    at = state["atReveal"]
    assert at["points"] == state["points"] > 0 and at["sky"] and at["lights"] == "2048x1024", at
    # every object it may draw that the worker could place (a failed propagation is NaN and not drawn): at most the
    # count, and most of them (the sample's element sets are recent); no MEO, no dot with a ring
    n = len(home_globe_objects())
    assert len(active_payloads()) > n, "the sample has MEO satellites to leave out"
    assert 0.8 * n <= state["points"] <= n, (state["points"], n)
    # a point is made only for each object it may draw, not for every record in the dataset (D-103 note, 19 Dec 2026)
    assert state["created"] == state["masked"] == n, (state["created"], state["masked"], n)
    assert state["outlined"] == 0 and state["sizes"] == [2], state   # every dot alike, 2 px on a laptop
    # it fades in over 0.3 s
    assert page.evaluate("getComputedStyle(document.querySelector('.st-fp-canvas')).transitionDuration") == "0.3s"

    page.wait_for_timeout(500)
    assert page.evaluate("window.sattrackHomeGlobe.frames") > 0
    # no input: a wheel over the globe scrolls the page instead of zooming
    # (over the Earth, which sits beside the hero's text on the full-bleed globe)
    box = page.locator("#home-globe").bounding_box()
    earth = page.evaluate("window.sattrackHomeGlobe.onScreen().earth") or [box["width"] * 0.75, box["height"] / 2]
    page.mouse.move(box["x"] + earth[0], box["y"] + earth[1])
    page.mouse.wheel(0, 400)
    for _ in range(20):
        if page.evaluate("window.scrollY") > 0:
            break
        page.wait_for_timeout(100)
    assert page.evaluate("window.scrollY") > 0
    page.evaluate("window.scrollTo(0, 0)")
    # the opening move loads finer imagery as it closes in: let it end and settle, so leaving aborts no request
    for _ in range(100):
        if page.evaluate("window.sattrackHomeGlobe.phase") == "turning":
            break
        page.wait_for_timeout(250)
    globe_settled(page)
    # a click on the Earth (the hero's text sits over the globe's left part) opens the tracker
    earth = page.evaluate("window.sattrackHomeGlobe.onScreen().earth")
    page.locator("#home-globe").click(position={"x": earth[0], "y": earth[1]})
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
    with content."""
    page.goto(base_url + "/", wait_until="domcontentloaded")
    expect(page.locator("#home-title")).to_be_visible(timeout=TIMEOUT)
    globe_settled(page)
    hrefs = page.evaluate("""() => [...document.querySelectorAll('.st-fp a[href]')].map(a => a.getAttribute('href'))""")
    assert "/sat_visualisation" in hrefs and "/explore" in hrefs
    for href in sorted(set(hrefs) - {"/sat_visualisation"}):
        if href.startswith("/sat_visualisation"):
            continue                                   # the tracker's own links: checked by the search journey
        r = page.request.get(base_url + href)
        assert r.status == 200, href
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
        # the buttons under the search box fill exactly its width, edge to edge (owner, 19 Dec 2026)
        row = pg.evaluate("""() => { const r = (s) => document.querySelector(s).getBoundingClientRect();
            const s = r('#home-search .st-topsearch-input'), b = [...document.querySelectorAll('.st-fp-actions .btn')].map(e => e.getBoundingClientRect());
            return {sl: s.left, sr: s.right, bl: Math.min(...b.map(x => x.left)), br: Math.max(...b.map(x => x.right)), n: b.length,
                    rows: new Set(b.map(x => Math.round(x.top))).size}; }""")
        assert row["n"] == 2 and abs(row["bl"] - row["sl"]) <= 1 and abs(row["br"] - row["sr"]) <= 1, row
        assert row["rows"] == (2 if phone else 1), row          # a phone stacks them, each the full width
        # full-bleed hero (owner, 18 Dec 2026): the globe spans the window's width behind the text, and once the
        # opening move ends the Earth sits clear of the text (beside it on desktop, above it on a phone)
        for _ in range(120):
            if pg.evaluate("window.sattrackHomeGlobe.phase") == "turning":
                break
            pg.wait_for_timeout(250)
        assert pg.evaluate("window.sattrackHomeGlobe.phase") == "turning"
        geo = pg.evaluate("""() => { const r = (s) => document.querySelector(s).getBoundingClientRect();
            const g = r('#home-globe'), t = r('#home-title'), l = r('#home-lede');
            const e = window.sattrackHomeGlobe.onScreen().earth;
            return {left: g.left, right: g.right, top: g.top, height: g.height, width: document.documentElement.clientWidth,
                    titleTop: t.top, titleBottom: t.bottom, ledeRight: l.right, earth: e && [e[0] + g.left, e[1] + g.top]}; }""")
        assert geo["left"] <= 0.5 and geo["right"] >= geo["width"] - 0.5 and geo["height"] >= 300, geo
        assert geo["top"] <= geo["titleTop"] < geo["top"] + geo["height"], geo
        assert geo["earth"], geo
        if phone:
            assert geo["earth"][1] < geo["titleTop"], geo
        else:
            assert geo["earth"][0] > geo["ledeRight"], geo
        assert errors == []
    finally:
        context.close()


def test_a_home_flag_in_the_link_changes_nothing(page, base_url):
    """The ?home= variants were removed (owner's pick B, 18 Dec 2026): the old link draws the one globe."""
    page.goto(base_url + "/?home=a", wait_until="domcontentloaded")
    state = wait_globe(page)
    n = len(home_globe_objects())
    assert state["error"] is None and 0.8 * n <= state["points"] <= n and "variant" not in state, state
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
        after = pg.evaluate("window.sattrackHomeGlobe.camera()")
        assert all(abs(a - b) <= 1e-6 * max(1.0, abs(b)) for a, b in zip(after, before)), (before, after)   # still
        assert pg.evaluate("window.sattrackHomeGlobe.onScreen()")["sun"] is not None
        assert errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width,height", [(1366, 900), (1600, 900)])
def test_the_hero_text_keeps_clear_of_the_earth(browser, base_url, width, height):
    """Owner, 18 Dec 2026: the lede ran onto the globe at a laptop width. Once the opening ends, no part of the hero's
    text column (the union of its children's boxes) meets the Earth's projected disc."""
    context = browser.new_context(viewport={"width": width, "height": height})
    try:
        pg = context.new_page()
        pg.goto(base_url + "/", wait_until="domcontentloaded")
        assert wait_globe(pg)["error"] is None
        for _ in range(120):
            if pg.evaluate("window.sattrackHomeGlobe.phase") == "turning":
                break
            pg.wait_for_timeout(250)
        geo = pg.evaluate("""() => { const g = document.querySelector('#home-globe').getBoundingClientRect();
            const o = window.sattrackHomeGlobe.onScreen();
            const boxes = [...document.querySelectorAll('.st-fp-copy > *')].map(e => e.getBoundingClientRect()).filter(b => b.width && b.height);
            return {earth: [o.earth[0] + g.left, o.earth[1] + g.top], r: o.earthPx,
                    box: [Math.min(...boxes.map(b => b.left)), Math.min(...boxes.map(b => b.top)),
                          Math.max(...boxes.map(b => b.right)), Math.max(...boxes.map(b => b.bottom))]}; }""")
        (cx, cy), r, (x0, y0, x1, y1) = geo["earth"], geo["r"], geo["box"]
        nx, ny = min(max(cx, x0), x1), min(max(cy, y0), y1)   # the box's nearest point to the Earth's centre
        assert r > 50 and (nx - cx) ** 2 + (ny - cy) ** 2 > r ** 2, geo
    finally:
        context.close()


def test_the_dots_are_smaller_on_a_phone(browser, base_url):
    """Owner, 18 Dec 2026: "dots slightly smaller" on a phone; all still alike."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    try:
        pg = context.new_page()
        pg.goto(base_url + "/", wait_until="domcontentloaded")
        state = wait_globe(pg)
        assert state["error"] is None and state["outlined"] == 0 and state["sizes"] == [1.6], state
    finally:
        context.close()


# ---- "The story in numbers" (owner's pick W1, 20 Dec 2026) ----------------------------------------------------------

STORY = ["home-story-history", "home-story-now", "home-story-next"]
# where each control of the cards leads on the sample: the page's heading there (an unknown address would draw the
# home page or the Explore summary instead, so the heading proves the link did something)
LANDS = {"/explore": "Explore the catalogue", "/explore/launches": "Launch sites and vehicles",
         "/explore/constellations": "Satellite constellations", "/explore/junk": "Space junk",
         "/events/reentries/history": "Re-entered objects", "/events/reentries/soon": "forecasts",
         "/events/close-passes": "Close passes"}
BUTTONS = {"history": "/explore", "now": "/sat_visualisation", "next": "/events/reentries/soon"}

# every text box in a card, each checked against every other in its card and against the card's edges
TEXT_BOXES = """(cardSel) => {
    const out = [];
    for (const card of document.querySelectorAll(cardSel)) {
        const c = card.getBoundingClientRect();
        const boxes = [...card.querySelectorAll('.st-fp-tense, .st-fp-sbig, .st-fp-slabel, .st-fp-say, .st-fp-small b, '
                                              + '.st-fp-small > span:last-child, .st-fp-sgo')]
            .filter(e => e.offsetParent !== null)
            .map(e => { const r = e.getBoundingClientRect();
                        return {cls: e.className || e.tagName, l: r.left, t: r.top, r: r.right, b: r.bottom,
                                clipped: e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible'}; });
        out.push({id: card.id, card: {l: c.left, t: c.top, r: c.right, b: c.bottom}, boxes});
    }
    return out;
}"""


def overlaps(cards):
    """[(card, a, b)] for text boxes that overlap in a card, and [(card, a)] for one outside its card or clipped."""
    bad = []
    for c in cards:
        for i, a in enumerate(c["boxes"]):
            k = c["card"]
            if a["l"] < k["l"] - 0.5 or a["r"] > k["r"] + 0.5 or a["t"] < k["t"] - 0.5 or a["b"] > k["b"] + 0.5 or a["clipped"]:
                bad.append((c["id"], a["cls"], "outside or clipped"))
            for b in c["boxes"][i + 1:]:
                if min(a["r"], b["r"]) - max(a["l"], b["l"]) > 0.5 and min(a["b"], b["b"]) - max(a["t"], b["t"]) > 0.5:
                    bad.append((c["id"], a["cls"], b["cls"]))
    return bad


@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
def test_the_story_cards_in_order_without_overlap_or_sideways_scroll(browser, base_url, width, height):
    phone = width < 500
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base_url + "/", wait_until="domcontentloaded")
        expect(pg.locator("#home-story-next")).to_be_visible(timeout=TIMEOUT)
        assert wait_globe(pg)["error"] is None
        pg.locator("#home-story").scroll_into_view_if_needed()
        assert pg.evaluate("[...document.querySelectorAll('#home-story article')].map(a => a.id)") == STORY
        assert [t.split()[0] for t in pg.locator("#home-story .st-fp-tense").all_inner_texts()] == ["History", "Now", "Next"]
        # nothing below the cards but the credits (no "Explore by kind", "Four ways in" or audience bands)
        assert pg.evaluate("[...document.querySelector('.st-fp').children].map(e => e.id)") == [
            "home-hero", "home-story", "home-sources"]
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
        assert overlaps(pg.evaluate(TEXT_BOXES, "#home-story article")) == []
        geo = pg.evaluate("""() => [...document.querySelectorAll('#home-story article')].map(a => {
            const top = (s) => { const e = a.querySelector(s); return e ? Math.round(e.getBoundingClientRect().top) : null; };
            const small = a.querySelector('.st-fp-small');
            const ic = small && small.querySelector('.st-fp-sic').getBoundingClientRect();
            const b = small && small.querySelector('b').getBoundingClientRect();
            return {left: Math.round(a.getBoundingClientRect().left), figure: top('.st-fp-sbig'), smalls: top('.st-fp-smalls'),
                    go: top('.st-fp-sgo'), stacked: small ? ic.bottom <= b.top + 0.5 : null}; })""")
        if phone:
            assert len({g["left"] for g in geo}) == 1, geo                    # one column
        else:
            # three side by side, sharing rows: figures, small figures and buttons level across the cards
            assert len({g["left"] for g in geo}) == 3, geo
            for row in ("figure", "smalls", "go"):
                assert len({g[row] for g in geo}) == 1, (row, geo)
            assert all(g["stacked"] for g in geo if g["stacked"] is not None), geo   # icon above the number
        assert errors == []
    finally:
        context.close()


def test_each_story_button_opens_its_page(page, base_url):
    for key, href in BUTTONS.items():
        page.goto(base_url + "/", wait_until="domcontentloaded")
        globe_settled(page)   # leaving the home globe mid-request aborts it, which the page fixture counts
        page.locator(f"#home-story-{key}-go").click()
        expect(page).to_have_url(re.compile(re.escape(href) + "$"), timeout=TIMEOUT)
        if href == "/sat_visualisation":
            expect(page.locator("#page-content")).not_to_have_text("", timeout=TIMEOUT)
            page.wait_for_function("() => !!(window.sattrackViewer && window.sattrackViewer.ready)", timeout=TIMEOUT)
        else:
            expect(page.locator(".x-ptitle").first).to_contain_text(LANDS[href], timeout=TIMEOUT)
        resources_quiet(page)
    assert page.errors == []


def resources_quiet(page, quiet_ms=1500, timeout_s=60):
    """No new resource request for `quiet_ms`, so leaving the page aborts none (the page fixture counts those)."""
    count, since = -1, 0
    for _ in range(timeout_s * 10):
        n = page.evaluate("performance.getEntriesByType('resource').length")
        count, since = (n, 0) if n != count else (count, since + 100)
        if since >= quiet_ms:
            return
        page.wait_for_timeout(100)
