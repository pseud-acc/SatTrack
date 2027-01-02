"""E2E: In orbit's own page (/in-orbit, D-153) in a browser; its words, figures and links: tests/app/test_in_orbit_entry.py.

- The globe draws every object that has a public orbit, each in the colour of its kind, which is the key's (the pixels are
  read back); it turns by itself, never because the page scrolls, and not at all for a visitor who asked for less motion.
- The key is a list beside the globe, level with its middle, and never over it (owner, 2 Jan 2027), from 320 px up.
- Nothing runs off the side or out of its box at the widths the page changes at, with long figures too.
- Without WebGL the page reads the same, with no empty box.
"""
import gzip
import json

import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR

TIMEOUT = 90_000
SIZES = [(320, 568), (360, 740), (390, 844), (667, 375), (768, 1024), (1024, 768), (1100, 800), (1366, 768), (1440, 900)]
FIT = """() => { const bad = [];
  for (const e of document.querySelectorAll('#page-in-orbit, #page-in-orbit *')) { if (e.closest('svg')) continue; const r = e.getBoundingClientRect();
    if (r.width && (r.right > innerWidth + 0.5 || r.left < -0.5 || e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline')) bad.push(e.id || e.className || e.tagName); }
  const boxes = [...document.querySelectorAll('.x-io-words, .x-io-sky, #io-key, #io-track, .x-io-tile, #io-nums a, .x-io-also, #io-sources')].map(e => [e.id || e.className, e.getBoundingClientRect()]);
  boxes.forEach(([n, a], i) => boxes.slice(i + 1).forEach(([m, b]) => { if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5) bad.push(n + ' over ' + m); }));
  return { bad, page: document.documentElement.scrollWidth - innerWidth }; }"""


def drawn(pg):
    expect(pg.locator("#page-in-orbit.x-is-drawn")).to_be_attached(timeout=TIMEOUT)


def cam(pg):
    return pg.evaluate("() => window.sattrackInOrbit.globe.cam.lon")


@pytest.mark.parametrize("width,height", SIZES)
def test_the_page_fits_and_the_key_is_beside_the_globe(browser, base_url, width, height):
    phone = min(width, height) < 500
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone)
    pg = context.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    try:
        pg.goto(base_url + "/in-orbit", wait_until="load")
        pg.evaluate("document.fonts.ready")
        sky, key = pg.locator(".x-io-sky").bounding_box(), pg.locator("#io-key").bounding_box()
        assert sky["width"] == pytest.approx(sky["height"], abs=1) and sky["width"] >= 150
        assert key["x"] >= sky["x"] + sky["width"] and abs(key["y"] + key["height"] / 2 - sky["y"] - sky["height"] / 2) <= 2, (sky, key)
        tops = pg.locator("#io-key li").evaluate_all("els => els.map(e => e.getBoundingClientRect().top)")
        assert tops == sorted(set(tops)) and len(tops) == 4   # one under another
        for _ in range(2):   # as it is, then with the longest words a figure can have
            fit = pg.evaluate(FIT)
            assert [b for b in fit["bad"] if b not in (["x-io-sky over io-track"])] == [] and fit["page"] == 0, (width, fit)
            pg.evaluate("""() => { for (const e of document.querySelectorAll('#io-nums span')) e.innerHTML = '<b>100,000</b> with a working satellite';
                for (const e of document.querySelectorAll('.x-io-tile span')) e.innerHTML = '<b>10,000</b> this week'; }""")
        assert errors == []
    finally:
        context.close()


def test_every_object_is_drawn_in_the_keys_colour(page, base_url):
    page.goto(base_url + "/in-orbit", wait_until="load")
    drawn(page)
    shown = [r for r in json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))["records"] if r["object_type"] in ("PAYLOAD", "ROCKET BODY", "DEBRIS")]
    got = page.evaluate("() => { const g = window.sattrackInOrbit.globe, d = g.data; return { ids: [...d.ids], failed: d.failed, mode: g.scene.mode, kinds: window.sattrackInOrbit.kinds, "
                        "flags: Object.fromEntries(['working', 'rocket_stage', 'debris'].map(k => [k, [...d.flags[k]]])) }; }")
    assert got["mode"] == 4 and got["ids"] == [r["satcat_id"] for r in shown]
    kind = lambda r: "working" if r["operational_status"] == "Active" else {"ROCKET BODY": "rocket_stage", "DEBRIS": "debris"}.get(r["object_type"])
    for flag in ("working", "rocket_stage", "debris"):
        assert got["flags"][flag] == [int(kind(r) == flag) for r in shown], flag
    swatches = page.locator("#io-key i").evaluate_all("els => els.map(e => getComputedStyle(e).backgroundColor.match(/\\d+/g).map(Number))")
    assert got["kinds"] == swatches and len({tuple(c) for c in swatches}) == 4
    # the dots on the screen: with the Earth and the sky taken away, each kind's own colour is there and no other hue is
    seen = page.evaluate("""() => { const g = window.sattrackInOrbit.globe, gl = g.gl; g.tex = {}; g.frame = (W, H) => ({ x: W / 2, y: H / 2, r: 60, grow: 1, small: 6 }); g.draw(performance.now(), 0.016);
        const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight, p = new Uint8Array(4 * w * h), K = window.sattrackInOrbit.kinds, n = [0, 0, 0, 0]; gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, p);
        for (let i = 0; i < p.length; i += 4) { if (p[i] + p[i + 1] + p[i + 2] < 200) continue;
          K.forEach((c, k) => { const a = k ? 0.8 : 0.85; if (c.every((v, j) => Math.abs(p[i + j] - v * a - [5, 7, 13][j] * (1 - a)) < 6)) n[k]++; }); } return n; }""")
    assert all(seen), seen
    assert page.errors == [] and page.offsite == []
    assert page.evaluate("() => window.__cspViolations.length") == 0


def test_the_globe_turns_by_itself_and_never_because_the_page_scrolls(page, base_url):
    page.goto(base_url + "/in-orbit", wait_until="load")
    drawn(page)
    a = cam(page)
    page.wait_for_function("(a) => Math.abs(window.sattrackInOrbit.globe.cam.lon - a) > 0.05", arg=a, timeout=TIMEOUT)
    page.evaluate("() => { window.sattrackInOrbit.globe.spin = false; }")
    page.wait_for_function("() => Math.abs(window.sattrackInOrbit.globe.cam.lat - 18) < 0.002", timeout=TIMEOUT)   # its first tilt is over
    page.wait_for_timeout(500)
    still = page.evaluate("() => ({ ...window.sattrackInOrbit.globe.cam })")
    page.mouse.move(900, 300)   # over the globe
    page.mouse.wheel(0, 200)
    page.wait_for_function("() => scrollY > 50", timeout=TIMEOUT)
    page.wait_for_timeout(500)
    assert page.evaluate("() => ({ ...window.sattrackInOrbit.globe.cam })") == pytest.approx(still, abs=0.01)


def test_it_keeps_still_for_a_visitor_who_asked_for_less_motion(browser, base_url):
    context = browser.new_context(reduced_motion="reduce", viewport={"width": 1366, "height": 768})
    try:
        pg = context.new_page()
        pg.goto(base_url + "/in-orbit", wait_until="load")
        drawn(pg)
        a = cam(pg)
        pg.wait_for_timeout(1500)
        assert cam(pg) == a
    finally:
        context.close()


def test_without_webgl_the_page_reads_in_full_with_no_empty_box(browser, base_url):
    context = browser.new_context(viewport={"width": 1366, "height": 768})
    try:
        pg = context.new_page()
        pg.add_init_script("HTMLCanvasElement.prototype.getContext = () => null;")
        pg.goto(base_url + "/in-orbit", wait_until="load")
        expect(pg.locator("#page-in-orbit.x-is-off")).to_be_attached(timeout=TIMEOUT)
        expect(pg.locator(".x-io-sky")).to_be_hidden()
        for part in ("#io-say", "#io-key", "#io-track", "#io-fleets", "#io-growth", "#io-sources"):
            expect(pg.locator(part)).to_be_visible()
        fit = pg.evaluate(FIT)
        assert fit == {"bad": [], "page": 0}
    finally:
        context.close()


def test_with_scripts_off_the_page_is_all_there_and_leads_on(browser, base_url):
    """What test_page_intro.py asks of the pages Dash draws, of the real page: the server writes this one in full."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, java_script_enabled=False)
    try:
        pg = context.new_page()
        assert pg.goto(base_url + "/in-orbit").status == 200
        expect(pg.locator("h1")).to_have_count(1)
        expect(pg.locator("h1")).to_be_visible()
        main = pg.locator("#page-in-orbit")
        assert len(main.inner_text().split()) >= 40
        expect(pg.locator(".x-io-sky")).to_be_hidden()   # no empty box where the globe would be
        for part in ("#io-say", "#io-key", "#io-track", "#io-fleets", "#io-growth", "#io-sources", "#app-footer"):
            expect(pg.locator(part)).to_be_visible()
        box = main.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 390
        pg.locator("#io-growth").click()
        expect(pg).to_have_url(base_url + "/in-orbit/growth")
    finally:
        context.close()


def test_the_way_to_the_tracker_shows_every_kind(page, base_url):
    page.goto(base_url + "/in-orbit", wait_until="load")
    page.locator("#io-track").click()
    page.wait_for_url("**/sat_visualisation**")
    expect(page.locator("#tracker-title")).to_be_attached(timeout=TIMEOUT)
    assert page.errors == []
