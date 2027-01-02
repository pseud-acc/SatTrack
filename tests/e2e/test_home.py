"""E2E: the front page's stories (owner's picks, rounds 3 to 8, 27 Dec 2026; D-129).

- The globe draws every object the page's dataset holds (counted here with plain pandas), from one download, never the
  tracker's objects dataset, and puts each where the sgp4 library does (parity).
- The opening shows the Sun beside the Earth and moves on to the turning view; with reduced motion nothing moves.
- A button in the row, or scrolling, turns the globe to its story; on a phone the globe stays and the section tabs jump.
- Labels on the globe never touch a marker or leave the picture; a satellite's marker sits on its drawn path.
- On the sample, without close passes and on the worst case (conftest.py worst_case_url), at sizes from 1920 x 1080 to
  320 x 568 and at short windows: nothing cut, overlapping or wider than the page, and the line under the search and the
  story's words are never wider than the search box (owner, 27 Dec 2026).
- Every control leads somewhere (no dead controls).
What the stories say and where their links land is checked over HTTP (tests/app/test_home.py). Runs headless, offline,
with no browser errors.
"""
import gzip
import json
import math
import re
from datetime import datetime, timezone

import pandas as pd
import pytest
from playwright.sync_api import expect
from sgp4 import omm
from sgp4.api import Satrec, jday

from alone import until
from _support import APP_DATA_DIR
from app.core.viewer import SEA_ICE

TIMEOUT = 60_000
PHONE = {"width": 390, "height": 844}


def records():
    return json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))["records"]


def wait_globe(page, key="drawn", timeout_s=90):
    """Until the globe has faded in with everything drawn (or `key` is set). The page's policy forbids eval, so no
    wait_for_function."""
    for _ in range(timeout_s * 5):
        state = page.evaluate("k => { const s = window.sattrackHomeGlobe; return s ? [!!s[k], s.error] : null; }", key)
        if state and (state[0] or state[1]):
            assert state[1] is None, state
            return
        page.wait_for_timeout(200)
    raise AssertionError(f"the front page's globe never became {key}")


def open_home(page, base_url, key="drawn"):
    page.goto(base_url + "/", wait_until="domcontentloaded")
    wait_globe(page, key)


def showing(page):
    return page.evaluate("[window.sattrackHomeGlobe.story, document.querySelector('.st-gs-story.is-on').dataset.story, "
                         "window.sattrackHomeGlobe.globe.scene.key]")


def keys(page):
    return page.evaluate("[...document.querySelectorAll('.st-gs-story')].map(e => e.dataset.story)")


def to_story(page, key):
    """Bring a story up as a visitor does: its button in the row on a wide screen, scrolling to it on a phone."""
    if page.evaluate("innerWidth >= 768"):
        page.evaluate("k => document.getElementById('home-pick-' + k).click()", key)
    else:
        page.evaluate("""k => { const s = document.getElementById('home-story-' + k), pin = document.querySelector('.st-gs-pin');
            scrollTo({top: s.getBoundingClientRect().top + scrollY - document.querySelector('.st-topbar').offsetHeight - pin.offsetHeight, behavior: 'instant'}); }""", key)
    for _ in range(25):
        if showing(page) == [key] * 3:
            return
        page.wait_for_timeout(80)
    assert showing(page) == [key] * 3


def test_the_globe_draws_every_object_from_one_download_where_sgp4_puts_it(page, base_url):
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    open_home(page, base_url)
    df = pd.DataFrame.from_records(records())
    drawn = df[df["object_type"].isin(["PAYLOAD", "ROCKET BODY", "DEBRIS"])]
    assert page.evaluate("window.sattrackHomeGlobe.count") == len(drawn)
    assert len([u for u in asked if "/data/home_globe.json?v=" in u]) == 1 and not [u for u in asked if "objects.json" in u]
    for picture in ("earth.jpg", SEA_ICE, "black-marble-2016-home.png"):
        assert len([u for u in asked if picture in u]) == 1, picture
    # parity: Python's sgp4, turned to the Earth's frame by the IAU 1982 sidereal time, at the page's own moment
    page.wait_for_timeout(5000)   # between two refreshes, where the page turns each satellite on along its path itself
    ms, places = page.evaluate("""() => { const g = window.sattrackHomeGlobe.globe; return [Date.now(), Array.from(g.data.ids, (id, i) => [id, g.at(i)])]; }""")
    when = datetime.fromtimestamp(ms / 1000, timezone.utc)
    jd, fr = jday(when.year, when.month, when.day, when.hour, when.minute, when.second + when.microsecond / 1e6)
    d = jd - 2451545 + fr
    turn = math.radians((280.46061837 + 360.98564736629 * d + 0.000387933 * (d / 36525) ** 2) % 360)
    by_id, off = {r["satcat_id"]: r for r in records()}, []
    for sat, p in places:
        r, s = by_id[sat], Satrec()
        omm.initialize(s, {**{k.upper(): r[k] for k in ("epoch", "mean_motion", "eccentricity", "inclination", "ra_of_asc_node",
                                                        "arg_of_pericenter", "mean_anomaly", "bstar")},
                           "NORAD_CAT_ID": sat, "MEAN_MOTION_DOT": 0, "MEAN_MOTION_DDOT": 0, "EPHEMERIS_TYPE": 0,
                           "CLASSIFICATION_TYPE": "U", "ELEMENT_SET_NO": 999, "REV_AT_EPOCH": 0, "OBJECT_ID": "X", "OBJECT_NAME": "X"})
        err, (x, y, z), _ = s.sgp4(jd, fr)
        if err or p[0] is None or p[0] != p[0]:
            continue
        there = [x * math.cos(turn) + y * math.sin(turn), -x * math.sin(turn) + y * math.cos(turn), z]
        off.append(math.dist([6378.137 * v for v in p], there))
    off.sort()
    assert len(off) > 0.8 * len(drawn) and off[len(off) // 2] < 0.5 and off[int(0.98 * len(off))] < 5, (len(off), off[-8:])   # km
    before = page.evaluate("window.sattrackHomeGlobe.frames")
    page.wait_for_timeout(500)
    until(page, lambda: page.evaluate("window.sattrackHomeGlobe.frames") > before)
    assert page.evaluate("window.sattrackHomeGlobe.frames") > before
    assert page.errors == []


def test_the_globe_stays_hidden_until_every_object_is_drawn(page, base_url):
    """A bare Earth showed for half a second before the full globe (owner, 27 Dec 2026)."""
    page.add_init_script("""window.seen = []; (function look() { const c = document.querySelector('.st-gs-globe'), s = window.sattrackHomeGlobe;
        if (c && !(s && s.drawn)) seen.push([Number(getComputedStyle(c).opacity), !!(s && s.globe && s.globe.tex.day && !s.globe.data)]);
        requestAnimationFrame(look); })();""")
    held = []
    page.route("**/data/home_globe.json*", lambda route: held.append(route))   # the Earth is in before the objects are
    page.goto(base_url + "/", wait_until="domcontentloaded")
    for _ in range(150):
        if held and page.evaluate("window.seen.filter(s => s[1]).length > 5"):
            break
        page.wait_for_timeout(200)
    for route in held:
        route.continue_()
    wait_globe(page)
    seen = page.evaluate("window.seen")
    assert any(bare for _, bare in seen), "the Earth's picture was in before the objects"
    assert max(opacity for opacity, _ in seen) == 0
    expect(page.locator(".st-gs-globe")).to_have_css("opacity", "1")
    assert page.errors == []


def test_the_opening_shows_the_sun_and_moves_on_to_the_turning_view(page, base_url):
    """The Milky Way, the Sun, the Moon and the slow opening are the owner's (17 Dec 2026; kept 27 Dec 2026)."""
    open_home(page, base_url)
    first = page.evaluate("""() => { const g = window.sattrackHomeGlobe.globe, l = g.lights;
        return {path: !!g.path, opening: g.opening, sky: !!g.sky, moonIn: !!g.tex.moon, night: !!g.tex.night, sun: l.sun, earth: l.earth,
                w: g.canvas.clientWidth, h: g.canvas.clientHeight, lon: g.cam.lon, zoom: g.cam.zoom, frames: g.frames}; }""")
    assert first["path"] and first["opening"] == {"sun": True, "moon": True} and first["sky"] and first["moonIn"] and first["night"], first
    (x, y), (ex, ey, r) = first["sun"], first["earth"]
    assert 0 < x < first["w"] and 0 < y < first["h"] and math.hypot(x - ex, y - ey) > r, first   # in frame, off the Earth
    # it sets off at once: within its next few frames, counted, since a busy machine can take over a second to draw one
    for _ in range(100):
        lon, drawn = page.evaluate("(() => { const g = window.sattrackHomeGlobe.globe; return [g.cam.lon, g.frames]; })()")
        if drawn >= first["frames"] + 5:
            break
        page.wait_for_timeout(100)
    assert drawn >= first["frames"] + 5, "the globe keeps drawing"
    assert lon != first["lon"], "it sets off at once"
    for _ in range(100):
        if not page.evaluate("!!window.sattrackHomeGlobe.globe.path"):
            break
        page.wait_for_timeout(250)
    assert page.evaluate("!window.sattrackHomeGlobe.globe.path && window.sattrackHomeGlobe.globe.spin")
    assert page.errors == []


def test_reduced_motion_keeps_the_first_view_still(browser, base_url):
    context = browser.new_context(viewport={"width": 1366, "height": 768}, reduced_motion="reduce")
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        open_home(pg, base_url)
        cam = "(() => { const c = window.sattrackHomeGlobe.globe.cam; return [c.lat, c.lon, c.zoom]; })()"
        before = pg.evaluate(cam)
        pg.wait_for_timeout(2500)
        assert pg.evaluate(cam) == pytest.approx(before, abs=1e-9)
        assert errors == []
    finally:
        context.close()


def test_the_row_and_scrolling_turn_the_globe_to_each_story(page, base_url):
    page.set_viewport_size({"width": 1366, "height": 768})
    open_home(page, base_url)
    found = keys(page)
    assert showing(page) == ["now"] * 3 and len(found) >= 6, found
    for key in found[::-1]:
        page.locator(f"#home-pick-{key}").click()
        expect(page.locator(f"#home-story-{key}")).to_be_visible(timeout=TIMEOUT)
        assert showing(page) == [key] * 3
        assert page.evaluate("[...document.querySelectorAll('.st-gs-pick[aria-pressed=true]')].map(e => e.dataset.story)") == [key]
        page.locator(f"#home-story-{key}-go").click(trial=True)          # visible and nothing over it
        assert page.locator(".st-gs-story:visible").count() == 1
    page.evaluate("scrollTo({top: 0, behavior: 'instant'})")
    seen = []
    page.mouse.move(600, 400)
    for _ in range(60):
        now = page.evaluate("window.sattrackHomeGlobe.story")
        if not seen or seen[-1] != now:
            seen.append(now)
        page.mouse.wheel(0, 120)
        page.wait_for_timeout(60)
    assert seen == found, "scrolling goes through every story in order"
    page.locator("#home-pick-fleets").click()
    choices = page.locator(".st-gs-choice")
    for i in range(choices.count()):                                     # the fleets' own switch
        name = choices.nth(i).inner_text()
        choices.nth(i).click()
        expect(page.locator(".st-gs-said:visible")).to_contain_text(name)
        assert page.evaluate("window.sattrackHomeGlobe.globe.scene.flag") == name.lower()
    assert page.errors == []


def test_a_story_chosen_before_the_globes_script_arrives_is_shown_once_it_does(page, base_url):
    held = []
    page.route("**/viewer/home_stories.js*", lambda route: held.append(route))   # a slow connection
    page.goto(base_url + "/", wait_until="domcontentloaded")
    page.locator("#home-pick-past").click(timeout=TIMEOUT)
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(100)
    assert held and page.evaluate("window.sattrackHomeGlobe === undefined")
    for route in held:
        route.continue_()
    expect(page.locator("#home-story-past-go")).to_be_visible(timeout=TIMEOUT)
    page.wait_for_timeout(300)
    assert showing(page)[:2] == ["past"] * 2
    page.locator("#home-story-past-go").click()
    expect(page).to_have_url(re.compile(r"/in-orbit/growth$"), timeout=TIMEOUT)   # the chart since 1957 (D-153)
    assert page.errors == []


def test_on_a_phone_the_globe_stays_and_the_tabs_jump_to_their_section(browser, base_url):
    context = browser.new_context(viewport=PHONE, is_mobile=True, has_touch=True)
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        open_home(pg, base_url)
        sections = pg.evaluate("Object.fromEntries([...document.querySelectorAll('.st-gs-story')].reverse().map(e => [e.dataset.section, e.dataset.story]))")
        for section in ("past", "you", "next", "now"):
            if section not in sections:
                continue
            pg.locator(f"#home-tab-{section}").tap()
            pg.wait_for_timeout(200)
            assert showing(pg) == [sections[section]] * 3
            assert pg.evaluate("[...document.querySelectorAll('.st-gs-tab[aria-current]')].map(e => e.dataset.section)") == [section]
            place = pg.evaluate("""k => { const r = s => document.querySelector(s).getBoundingClientRect();
                return {bar: r('.st-topbar').bottom, globe: r('.st-gs-sky').top, tabs: r('.st-gs-tabs').bottom, words: r('#home-story-' + k + ' h2').top}; }""", sections[section])
            assert abs(place["globe"] - place["bar"]) <= 1 and place["words"] >= place["tabs"], place   # pinned; the words under it
        assert errors == []
    finally:
        context.close()


# Each label's box against every marker (its circle, 6.5 px with the edge) and the picture's edges
LABELS = """() => { const p = window.sattrackHomeGlobe.globe.placed; if (!p) return null; const bad = [];
    for (const [l, t, w, h] of p.boxes) { if (l < 0 || t < 0 || l + w > p.W || t + h > p.H) bad.push('cut');
        for (const [x, y] of p.marks) { const d = Math.hypot(Math.max(l - x, 0, x - l - w), Math.max(t - y, 0, y - t - h)) - 6.5; if (d < 6) bad.push('gap ' + d.toFixed(1)); } }
    return {labels: p.boxes.length, bad}; }"""


@pytest.mark.parametrize("width,height", [(1366, 768), (390, 844), (320, 568)])
def test_labels_on_the_globe_keep_clear_of_their_markers(browser, base_url, width, height):
    """Owner, 27 Dec 2026: "On phone - annotations can overlap or are too close to the event indicator on the globe"."""
    context = browser.new_context(viewport={"width": width, "height": height}, has_touch=width < 768)
    context.add_init_script("localStorage.setItem('sattrack.passes.v1', JSON.stringify({v: 1, place: {lat: 51.5, lon: -0.1}}))")
    try:
        pg = context.new_page()
        open_home(pg, base_url)
        labelled = 0
        for key in [k for k in keys(pg) if k in ("launch", "near", "down", "you")]:
            to_story(pg, key)
            for _ in range(100):   # the first frame with labels, which a busy computer draws late
                if pg.evaluate("!!window.sattrackHomeGlobe.globe.placed"):
                    break
                pg.wait_for_timeout(100)
            for _ in range(8):   # while the globe is turning there, and after
                pg.wait_for_timeout(150)
                got = pg.evaluate(LABELS)
                assert got["bad"] == [], (width, key, got)
                labelled += got["labels"]
        assert labelled, "at least one story marks something"
    finally:
        context.close()


# The countdown with its lift-off moved to `ms` from now: [heading, line in the list, words before shown, words after shown]
COUNT = """async ([ms, about]) => { const q = s => document.querySelector(s), h = q('#home-story-launch h2'), f = q('#home-pick-launch .st-gs-f');
    h.dataset.net = f.dataset.net = new Date(Date.now() + ms).toISOString(); h.dataset.about = about ? '1' : '0';
    await new Promise(r => setTimeout(r, 1300));
    return [h.textContent, f.textContent, !q('#home-story-launch .st-gs-before').hidden, !q('#home-story-launch .st-gs-after').hidden]; }"""


@pytest.mark.parametrize("width,height", [(1366, 768), (320, 568)])
def test_the_next_launch_counts_down_and_never_below_zero(browser, base_url, width, height):
    """Owner's pick B, 31 Dec 2026: the time left is the heading. 29 days is the longest it can be."""
    context = browser.new_context(viewport={"width": width, "height": height}, has_touch=width < 768)
    try:
        pg = context.new_page()
        open_home(pg, base_url)
        to_story(pg, "launch")
        day, hour, minute = 86_400_000, 3_600_000, 60_000
        for ms, about, left in ((29 * day + 23 * hour + 30 * minute, False, "29 days 23 h"), (day + hour + minute, False, "1 day 1 h"),
                                (3 * hour + 12 * minute + 30_000, False, "3 h 12 min"), (12 * minute + 30_000, True, "12 min")):
            heading, line, before, after = pg.evaluate(COUNT, [ms, about])
            assert heading.endswith(f" in {left}") and line == f"In {left}" and before and not after, (heading, line)
            assert pg.evaluate(LAYOUT) == [], (width, left)
        first = pg.evaluate(COUNT, [12 * minute + 30_000, False])
        assert re.search(r" in 12 min [0-9]+ s$", first[0]) and first[1] == "In " + first[0].split(" in ")[1]
        pg.wait_for_timeout(1500)
        assert pg.evaluate("document.querySelector('#home-story-launch h2').textContent") != first[0]   # it moves by itself
        assert pg.evaluate(COUNT, [-4 * minute, False]) == ["Lift-off time has passed", "Time has passed", False, True]
        assert pg.evaluate(LAYOUT) == []
    finally:
        context.close()


# Everything that could be cut, run over something or stick out, for the story being shown
LAYOUT = """() => { const r = e => e.getBoundingClientRect(), q = s => document.querySelector(s), bad = [], wide = innerWidth >= 768;
    const story = q('.st-gs-story.is-on'), row = q('.st-gs-row'), search = r(q('#home-search'));
    if (document.documentElement.scrollWidth > innerWidth + 1) bad.push('the page is wider than the window');
    for (const e of document.querySelectorAll('.st-gs :is(h1, h2, h3, p, button, a, span)'))
        if (e.offsetParent && getComputedStyle(e).display !== 'inline' && e.scrollWidth > e.clientWidth + 1) bad.push('text cut: ' + e.textContent.slice(0, 30));
    for (const e of story.querySelectorAll('h2, p, a, button')) { const b = r(e); if (b.width && (b.left < 0 || b.right > innerWidth)) bad.push('off screen: ' + e.textContent.slice(0, 30)); }
    if (wide) {
        const go = r(story.querySelector('.st-gs-go')), under = r(row).top;
        if (go.bottom > under - 4) bad.push('the button runs into the row by ' + Math.round(go.bottom - under));
        if (getComputedStyle(q('.st-gs-stage')).position === 'sticky' && r(row).bottom > innerHeight + 1) bad.push('the row is cut');
        const line = r(q('.st-gs-stories')), above = r(q('#home-quick')).bottom;
        if (line.right > search.right + 1 || line.left < search.left - 1) bad.push('the line is wider than the search box');
        if (line.top < above) bad.push('the line runs into the quick links');
        for (const e of story.querySelectorAll('h2, p')) if (r(e).right > search.right + 1) bad.push('words wider than the search box');
        const picks = [...document.querySelectorAll('.st-gs-pick')].map(r);
        picks.forEach((a, i) => picks.slice(i + 1).forEach(b => { if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) bad.push('buttons overlap'); }));
        if (picks.some(b => b.height < 44)) bad.push('a button is under 44 px tall');
    }
    return bad; }"""
SIZES = [(1920, 1080), (1366, 640), (1280, 560), (1024, 700), (820, 1180), (768, 1024), (844, 390), (430, 932), (360, 640), (320, 568)]


@pytest.mark.parametrize("server", ["base_url", "no_close_passes_url", "worst_case_url"])
def test_every_story_fits_at_every_size(request, browser, server):
    url = request.getfixturevalue(server)
    context = browser.new_context(viewport={"width": 1366, "height": 768}, reduced_motion="reduce")
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        open_home(pg, url, "ready")
        pg.evaluate("document.fonts.ready")
        found = keys(pg)
        assert ("near" in found) == (server != "no_close_passes_url"), found
        for width, height in SIZES:
            pg.set_viewport_size({"width": width, "height": height})
            pg.wait_for_timeout(200)
            for key in found:
                to_story(pg, key)
                assert pg.evaluate(LAYOUT) == [], (server, width, height, key)
        assert errors == []
    finally:
        context.close()


def test_the_search_opens_the_tracker_on_the_chosen_satellite(page, base_url):
    page.goto(base_url + "/", wait_until="domcontentloaded")
    box = page.locator("#home-search-input")
    expect(box).to_be_visible(timeout=TIMEOUT)
    df = pd.DataFrame.from_records(records())
    active = df[(df["object_type"] == "PAYLOAD") & (df["operational_status"] == "Active")]
    box.fill(sorted(n for n in active["object_name"].dropna() if n.isascii() and len(n) > 4)[0])
    row = page.locator("#home-search-list .st-search-row[data-id]").first   # a satellite (fleets and pages list too, D-121)
    expect(row).to_be_visible(timeout=TIMEOUT)
    sat = row.get_attribute("data-id")
    row.click()
    expect(page).to_have_url(re.compile(rf"/sat_visualisation#v=1&sat={sat}$"), timeout=TIMEOUT)
    assert page.errors == []


def test_every_control_leads_somewhere(page, base_url):
    """No dead controls: every link answers, the credits' ⓘ opens and closes, and the page's one search box is its own."""
    open_home(page, base_url, "ready")
    hrefs = set(page.evaluate("[...document.querySelectorAll('.st-fp a[href]')].map(a => a.getAttribute('href'))"))
    assert {"/sat_visualisation", "/fleets", "/in-orbit/growth", "/about", "/data/api"} <= hrefs, hrefs   # the history story leads to its chart (D-153)
    expect(page.locator("#nav-orbit")).to_have_attribute("href", "/in-orbit")   # the way to everything in orbit: the bar, one press
    for href in sorted(h for h in hrefs if not h.startswith("/sat_visualisation")):
        assert page.request.get(base_url + href).status == 200, href
    chips = page.locator("#home-quick a")
    assert chips.count() >= 1
    for i in range(chips.count()):
        chips.nth(i).click(trial=True, timeout=TIMEOUT)
    info, pop = page.locator("#home-src-info"), page.locator("#home-src-pop")
    expect(pop).to_be_hidden()
    info.click()
    expect(pop).to_contain_text("GCAT (J. McDowell, planet4589.org), CC BY 4.0")
    expect(info).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("Escape")
    expect(pop).to_be_hidden()
    expect(info).to_be_focused()
    expect(page.locator("#top-search")).to_be_hidden()
    page.locator("#home-pick-fleets").click()
    page.locator("#home-story-fleets-go").click()
    expect(page).to_have_url(base_url + "/fleets", timeout=TIMEOUT)
    expect(page.locator("#top-search-input")).to_be_visible(timeout=TIMEOUT)
    assert page.errors == []
