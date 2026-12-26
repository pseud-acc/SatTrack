"""E2E: the home page of the front-page refresh (owner's pick B · Balanced, split hero L1, 17 Dec 2026; D-103).

- The live globe draws: the tracker's worker places the objects the tracker opens with (as many as the sample's
  active payloads with a position, counted here with plain pandas over the objects dataset), and the canvas has
  drawn frames. It takes no input: a wheel over it scrolls the page, and a click opens the tracker.
- The hero's search box finds a satellite from the search list and opens the tracker with it selected.
- Every control on the home page leads somewhere (no dead controls), on one load: each link answers, the hero has one
  button (Open the tracker, home pick B of the minimalist redesign, D-121) and each figure in the row is visible and
  clickable (not covered). Where each figure lands is checked over HTTP in tests/app/test_home.py.
- Hero and globe, one load per width (1600, 1366, 1024, 768, 390, 360 px): at 1366, 390 and 360 no sideways
  scrolling, the button under the search box fills its width, and the globe spans the window behind the hero's text
  with the Earth, once the opening ends, beside the text on desktop and above it on a phone; at 768 to 1600 no part of
  the hero's text column meets the Earth's disc; on a phone the dots are smaller.
- The row of four figures (Now, Next: coming down, Next: close passes, History), on the sample, the sample without
  close passes and the worst case (conftest.py worst_case_url) at every width from 1440 to 320 px: in order, no
  sideways scrolling, no text overlapping other text, leaving its cell or cut, each big figure on one line, an object's
  name never broken, cells in one row one height, each at least 44 px tall; straight under the hero.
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
    # the opening move ends on the turning view, so the Earth's place on screen is where the click lands
    for _ in range(100):
        if page.evaluate("window.sattrackHomeGlobe.phase") == "turning":
            break
        page.wait_for_timeout(250)
    # a click on the Earth (the hero's text sits over the globe's left part) opens the tracker
    earth = page.evaluate("window.sattrackHomeGlobe.onScreen().earth")
    page.locator("#home-globe").click(position={"x": earth[0], "y": earth[1]})
    expect(page).to_have_url(re.compile(r"/sat_visualisation$"), timeout=TIMEOUT)
    assert page.errors == []


def test_the_hero_search_opens_the_tracker_on_the_chosen_satellite(page, base_url):
    page.goto(base_url + "/", wait_until="domcontentloaded")
    box = page.locator("#home-search-input")
    expect(box).to_be_visible(timeout=TIMEOUT)
    name = sorted(n for n in active_payloads()["object_name"].dropna() if n.isascii() and len(n) > 4)[0]
    box.fill(name)
    row = page.locator("#home-search-list .st-search-row[data-id]").first   # a satellite (fleets and pages list too, D-121)
    expect(row).to_be_visible(timeout=TIMEOUT)
    sat = row.get_attribute("data-id")
    row.click()
    expect(page).to_have_url(re.compile(rf"/sat_visualisation#v=1&sat={sat}$"), timeout=TIMEOUT)
    assert page.errors == []


def test_every_home_control_leads_somewhere(page, base_url):
    """No dead controls, on one load: every link on the home page (outside the top bar) answers; there is no visible
    button but the hero's one (Open the tracker, home pick B, D-121) and the links; every figure in the row is visible
    and can be clicked, nothing covering it (a trial click: visible, stable, receiving the pointer), and the History
    figure opens the History page. Where each figure lands is checked over HTTP (tests/app/test_home.py
    test_every_story_link_lands_on_its_own_page)."""
    page.goto(base_url + "/", wait_until="domcontentloaded")
    expect(page.locator("#home-title")).to_be_visible(timeout=TIMEOUT)
    expect(page.locator("#home-story")).to_be_visible(timeout=TIMEOUT)
    hrefs = page.evaluate("""() => [...document.querySelectorAll('.st-fp a[href]')].map(a => a.getAttribute('href'))""")
    assert "/sat_visualisation" in hrefs and "/explore" in hrefs and "/fleets" in hrefs
    for href in sorted(set(hrefs) - {"/sat_visualisation"}):
        if href.startswith("/sat_visualisation"):
            continue                                   # the tracker's own links: checked by the search journey
        r = page.request.get(base_url + href)
        assert r.status == 200, href
    # no visible button but the credits' ⓘ (the search box's phone opener is hidden: the box is always open here)
    assert [b.get_attribute("id") for b in page.locator(".st-fp button:visible").all()] == ["home-src-info"]
    assert [b.get_attribute("id") for b in page.locator(".st-fp .btn:visible").all()] == ["get-started-button",
                                                                                         "home-events"]
    chips = page.locator("#home-quick a")
    assert chips.count() >= 1   # the sample holds the ISS; the rest only when the data does
    for i in range(chips.count()):
        chips.nth(i).click(trial=True, timeout=TIMEOUT)
    cells = page.locator("#home-story .st-hs-card a")
    ids = [c.get_attribute("id") for c in cells.all()]
    assert ids == [f"home-story-{k}-{p}" for k in ("history", "now", "next") for p in ("figure", "go")], ids
    for i in range(cells.count()):
        cells.nth(i).click(trial=True, timeout=TIMEOUT)   # visible, stable, and nothing on top of it
    # the credits' ⓘ: a click opens it, Esc closes it and gives the focus back
    info, pop = page.locator("#home-src-info"), page.locator("#home-src-pop")
    expect(pop).to_be_hidden()
    info.click()
    expect(pop).to_be_visible()
    expect(pop).to_contain_text("GCAT (J. McDowell, planet4589.org), CC BY 4.0")
    expect(info).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("Escape")
    expect(pop).to_be_hidden()
    expect(info).to_be_focused()
    # one search box here: the top bar's is hidden on the home page only
    expect(page.locator("#top-search")).to_be_hidden()
    page.locator("#home-story-now-go").click()
    expect(page).to_have_url(base_url + "/fleets", timeout=TIMEOUT)
    expect(page.locator("#top-search-input")).to_be_visible(timeout=TIMEOUT)
    page.goto(base_url + "/", wait_until="domcontentloaded")
    page.locator("#home-story-history-go").click()
    expect(page).to_have_url(base_url + "/explore", timeout=TIMEOUT)
    expect(page.locator(".x-ptitle").first).to_be_visible(timeout=TIMEOUT)
    page.goto(base_url + "/", wait_until="domcontentloaded")
    page.locator("#home-events").click()
    expect(page).to_have_url(base_url + "/events", timeout=TIMEOUT)
    expect(page.locator("#events-title")).to_be_visible(timeout=TIMEOUT)
    page.go_back()
    page.locator("#home-quick a").first.click()
    expect(page).to_have_url(re.compile(r"/sat_visualisation[?#]"), timeout=TIMEOUT)   # the sample: Starlink
    assert page.errors == []


def test_a_home_flag_in_the_link_changes_nothing(page, base_url):
    """The ?home= variants were removed (owner's pick B, 18 Dec 2026): the old link draws the one globe."""
    page.goto(base_url + "/?home=a", wait_until="domcontentloaded")
    state = wait_globe(page)
    n = len(home_globe_objects())
    assert state["error"] is None and 0.8 * n <= state["points"] <= n and "variant" not in state, state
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


# Which hero checks run at each width (each width loaded once, 23 Dec 2026; before, 1366 was loaded twice and 390 three
# times by three tests): FITS at 1366, 390 and 360 px, CLEAR at 768 to 1600 px.
FITS = {1366, 390, 360}
CLEAR = {768, 1024, 1366, 1600}


@pytest.mark.parametrize("width,height", [(1600, 900), (1366, 900), (1024, 768), (768, 1024), (390, 844), (360, 780)])
def test_the_hero_fits_each_width_and_keeps_clear_of_the_earth(browser, base_url, width, height):
    """FITS: no sideways scrolling; the buttons under the search box fill its width; full-bleed hero (owner, 18 Dec 2026):
    the globe spans the window's width behind the text, and once the opening move ends the Earth sits clear of the
    text (beside it on desktop, above it on a phone).
    CLEAR (owner, 18 Dec 2026: the lede ran onto the globe at a laptop width): once the opening ends, no part of the
    hero's text column (the union of its children's boxes) meets the Earth's projected disc.
    On a phone (owner, 18 Dec 2026: "dots slightly smaller"): the dots are 1.6 px, all still alike."""
    phone = width < 500
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base_url + "/", wait_until="domcontentloaded")
        state = wait_globe(pg)
        assert state["error"] is None and state["points"] > 0, state
        if phone:
            assert state["outlined"] == 0 and state["sizes"] == [1.6], state
        if width in FITS:
            assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
            # the button under the search box fills exactly its width, edge to edge (owner, 19 Dec 2026)
            row = pg.evaluate("""() => { const r = (s) => document.querySelector(s).getBoundingClientRect();
                const s = r('#home-search .st-topsearch-input'), b = [...document.querySelectorAll('.st-fp-actions .btn')].map(e => e.getBoundingClientRect());
                return {sl: s.left, sr: s.right, bl: Math.min(...b.map(x => x.left)), br: Math.max(...b.map(x => x.right)), n: b.length,
                        rows: new Set(b.map(x => Math.round(x.top))).size}; }""")
            # the tracker and See today's events (back as on the live site: owner, 24 Dec 2026)
            assert row["n"] == 2 and abs(row["bl"] - row["sl"]) <= 1 and abs(row["br"] - row["sr"]) <= 1, row
            assert row["rows"] == (2 if phone else 1), row          # a phone stacks them, each the full width
        for _ in range(120):
            if pg.evaluate("window.sattrackHomeGlobe.phase") == "turning":
                break
            pg.wait_for_timeout(250)
        assert pg.evaluate("window.sattrackHomeGlobe.phase") == "turning"
        if width in FITS:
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
        if width in CLEAR:
            geo = pg.evaluate("""() => { const g = document.querySelector('#home-globe').getBoundingClientRect();
                const o = window.sattrackHomeGlobe.onScreen();
                const boxes = [...document.querySelectorAll('.st-fp-copy > *')].map(e => e.getBoundingClientRect()).filter(b => b.width && b.height);
                return {earth: [o.earth[0] + g.left, o.earth[1] + g.top], r: o.earthPx,
                        box: [Math.min(...boxes.map(b => b.left)), Math.min(...boxes.map(b => b.top)),
                              Math.max(...boxes.map(b => b.right)), Math.max(...boxes.map(b => b.bottom))]}; }""")
            (cx, cy), r, (x0, y0, x1, y1) = geo["earth"], geo["r"], geo["box"]
            nx, ny = min(max(cx, x0), x1), min(max(cy, y0), y1)   # the box's nearest point to the Earth's centre
            assert r > 50 and (nx - cx) ** 2 + (ny - cy) ** 2 > r ** 2, geo
        assert errors == []
    finally:
        context.close()


# ---- The story cards (owner's pick home1 A, 24 Dec 2026) -------------------------------------------------------------

STORY = ["home-story-history", "home-story-now", "home-story-next"]

# each card: its box, its body and foot parts' boxes (inside, cut, overlap), its big figure's lines
CARDS = """() => ({scroll: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    cards: [...document.querySelectorAll('#home-story .st-hs-card')].map(c => {
        const o = c.getBoundingClientRect();
        const parts = [...c.querySelectorAll('.st-hs-body > *, .st-hs-foot > *, .st-fp-tense')].filter(e => e.offsetParent !== null)
            .map(e => { const r = e.getBoundingClientRect();
                return {cls: e.className, l: r.left, t: r.top, r: r.right, b: r.bottom,
                        cut: e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible'}; });
        const go = c.querySelector('.st-hs-go').getBoundingClientRect();
        return {id: c.id, l: o.left, t: Math.round(o.top), r: o.right, b: o.bottom, height: o.height, parts, goTop: Math.round(go.top),
                bigLines: c.querySelector('.st-fp-sbig').getClientRects().length}; })})"""
CARD_WIDTHS = [1440, 1366, 1280, 1024, 1000, 999, 768, 390, 360, 320]


def check_cards(m, width, expected):
    assert [c["id"] for c in m["cards"]] == expected, (width, m["cards"])
    assert m["scroll"] <= 1, (width, "sideways scroll")
    by_row = {}
    for c in m["cards"]:
        assert c["bigLines"] == 1, (width, c["id"])
        by_row.setdefault(c["t"], []).append(c)
        for i, a in enumerate(c["parts"]):
            assert a["l"] >= c["l"] - 0.5 and a["r"] <= c["r"] + 0.5 and a["t"] >= c["t"] - 1 and a["b"] <= c["b"] + 0.5 \
                and not a["cut"], (width, c["id"], a)
            for b in c["parts"][i + 1:]:
                assert not (min(a["r"], b["r"]) - max(a["l"], b["l"]) > 0.5 and min(a["b"], b["b"]) - max(a["t"], b["t"]) > 0.5), \
                    (width, c["id"], a["cls"], b["cls"])
    for row in by_row.values():   # cards side by side are one height, their links on one line
        assert max(c["height"] for c in row) - min(c["height"] for c in row) <= 1, (width, row)
        assert max(c["goTop"] for c in row) - min(c["goTop"] for c in row) <= 1, (width, row)
    if width >= 1000:
        assert len(by_row) == 1, (width, "three side by side")


@pytest.mark.parametrize("server", ["base_url", "no_close_passes_url", "worst_case_url"])
def test_the_story_cards_in_order_whole_and_level_at_every_width(request, browser, server):
    url = request.getfixturevalue(server)
    context = browser.new_context(viewport={"width": CARD_WIDTHS[0], "height": 900})
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(url + "/", wait_until="domcontentloaded")
        expect(pg.locator("#home-story")).to_be_visible(timeout=TIMEOUT)
        pg.evaluate("document.fonts.ready")
        # the sample data holds only some of the Jump to links: add the live site's others, so the row is as full as there
        pg.evaluate("""() => { const row = document.querySelector('.st-fp-qrow'), first = row.querySelector('.st-fp-chip');
            const have = [...row.querySelectorAll('.st-fp-chip')].map(e => e.textContent.trim());
            for (const name of ['ISS', 'Hubble', 'Tiangong', 'Starlink'].filter(x => !have.includes(x))) {
                const c = first.cloneNode(true); c.lastChild.textContent = name; row.append(c); } }""")
        assert pg.evaluate("[...document.querySelector('.st-fp').children].map(e => e.id)") == [
            "home-hero", "home-story", "home-sources"]   # the hero, the cards and the credits: nothing else
        for width in CARD_WIDTHS:
            pg.set_viewport_size({"width": width, "height": 900})
            pg.wait_for_function(f"() => document.documentElement.clientWidth <= {width}")
            check_cards(pg.evaluate(CARDS), width, STORY)
            # the shorter placeholder at 360 px and under; Jump to on one line at every width (owner, 26 Dec 2026)
            want = "Search satellites and fleets" if width <= 360 else "Search satellites, fleets and pages"
            pg.wait_for_function("w => document.getElementById('home-search-input').placeholder === w", arg=want, timeout=5000)
            jump = pg.evaluate("""() => { const c = [...document.querySelectorAll('.st-fp-chip')].map(e => e.getBoundingClientRect());
                const row = document.querySelector('.st-fp-qrow').getBoundingClientRect();
                return {n: c.length, tops: new Set(c.map(r => Math.round(r.top))).size,
                        gap: Math.min(...c.slice(1).map((r, i) => r.left - c[i].right)),
                        past: Math.max(...c.map(r => r.right)) - row.right}; }""")
            assert jump["n"] == 4 and jump["tops"] == 1 and jump["gap"] >= 8 and jump["past"] <= 1, (width, jump)
        assert errors == []
    finally:
        context.close()


# Every button on the home page keeps its text well inside its border (owner, 22 Dec 2026: "Be careful with padding
# with text in buttons. Make sure it doesn't go too close to borders."): the text's own box (a Range over the button's
# contents) is at least 12 px inside the border on the left and right and 8 px at the top and bottom.
BUTTON_TEXT = """() => [...document.querySelectorAll('.st-fp .btn')].filter(b => b.offsetParent !== null).map(b => {
    const r = document.createRange(); r.selectNodeContents(b);
    const rects = [...r.getClientRects()].filter(x => x.width && x.height);
    const t = {l: Math.min(...rects.map(x => x.left)), r: Math.max(...rects.map(x => x.right)),
               t: Math.min(...rects.map(x => x.top)), b: Math.max(...rects.map(x => x.bottom))};
    const o = b.getBoundingClientRect(), cs = getComputedStyle(b), bw = (k) => parseFloat(cs['border' + k + 'Width']);
    return {id: b.id, left: t.l - (o.left + bw('Left')), right: (o.right - bw('Right')) - t.r,
            top: t.t - (o.top + bw('Top')), bottom: (o.bottom - bw('Bottom')) - t.b, height: o.height,
            lines: Math.round((t.b - t.t) / parseFloat(cs.lineHeight))};
})"""


@pytest.mark.parametrize("width,height", [(1440, 900), (1280, 800), (1024, 768), (768, 1024), (390, 844), (360, 780)])
def test_button_text_keeps_clear_of_the_border(browser, base_url, width, height):
    phone = width < 500
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)
    try:
        pg = context.new_page()
        pg.goto(base_url + "/", wait_until="domcontentloaded")
        expect(pg.locator("#get-started-button")).to_be_visible(timeout=TIMEOUT)
        pg.evaluate("document.fonts.ready")
        buttons = pg.evaluate(BUTTON_TEXT)
        # the tracker and See today's events, back as on the live site (owner, 24 Dec 2026)
        assert [b["id"] for b in buttons] == ["get-started-button", "home-events"], buttons
        for b in buttons:
            assert b["left"] >= 12 and b["right"] >= 12 and b["top"] >= 8 and b["bottom"] >= 8, (width, b)
            assert b["lines"] == 1, (width, b)                                  # one line at these widths
        hero = {b["id"]: b["height"] for b in buttons}
        assert abs(hero["get-started-button"] - hero["home-events"]) <= 0.5, (width, hero)
        # side by side, or on a phone stacked, the tracker first; the Jump to row in sentence case, nothing wider
        # than the screen
        a, e = (pg.locator(f"#{i}").bounding_box() for i in ("get-started-button", "home-events"))
        assert (e["y"] >= a["y"] + a["height"] - 1) if phone else (abs(a["y"] - e["y"]) <= 1 and e["x"] > a["x"]), (a, e)
        expect(pg.locator("#home-quick-label")).to_have_text("Jump to")
        assert pg.evaluate("getComputedStyle(document.querySelector('#home-quick-label')).textTransform") == "none"
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
    finally:
        context.close()
