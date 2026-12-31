"""Events > Close passes in the browser (the owner's pick of 28 Dec 2026, close-passes round 3 version A).

No dead controls: the two views, the pairs and their kinds, every filter behind "More filters", the notes' buttons, the
order, the download and the replay's controls each change something, checked here against the sample's close_passes
dataset read with pandas. Every filter works on the count, the pairs and the list alike. A row and a pass in either
picture open the replay under what was pressed. The replay shows the Earth picture and opens the same way each time; its
distance label sits just above the upper path, clear of both paths and the dashed gap, from any view. The globe and the
replay have the tracker's sky, Sun and city lights, and every object is drawn in its type's colour. Expected figures come
from the dataset, never from the page.
"""
import gzip
import json
import math
import re
import warnings
from datetime import datetime, timezone

import pandas as pd
import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR, REPO_ROOT

TIMEOUT = 20_000
GLOBE_TIMEOUT = 60_000
@pytest.fixture(scope="module")
def passes():
    d = json.loads(gzip.decompress((APP_DATA_DIR / "close_passes.json.gz").read_bytes()))
    rows = []
    for r in d["records"]:
        kinds = sorted("sat" if (o["object_type"] or "").upper() == "PAYLOAD" else "deb" for o in (r["a"], r["b"]))
        lo, hi = r.get("distance_min_p68_km"), r.get("distance_max_p68_km")
        rows.append({"t": datetime.fromisoformat(r["closest_utc"].replace("Z", "+00:00")), "miss": r["miss_km"],
                     "E": max(0.0, hi - r["miss_km"]) if lo is not None and hi is not None else math.nan,   # "±X" (68%)
                     "g": "-".join(sorted(kinds, key=lambda k: k != "sat"))})
    return pd.DataFrame(rows), d["threshold_km"], 5.0      # the uncertainty filter opens at ±5 km (owner, 17 Dec 2026)


def open_page(page, base_url):
    page.goto(base_url + "/events/close-passes", wait_until="domcontentloaded")
    expect(page.locator(".x-ptitle")).to_have_text(re.compile(r"^[\d,]+ close passes in one hour$"), timeout=TIMEOUT)
    page.wait_for_function("() => window.sattrackClosePasses && window.sattrackClosePasses.ready", timeout=TIMEOUT)


def show_globe(page):
    page.locator('.x-cp-view [data-view="g"]').click()
    page.wait_for_function("() => window.sattrackClosePasses.globeReady || window.sattrackClosePasses.globeError", timeout=GLOBE_TIMEOUT)


def count(page):
    return int(page.locator(".x-cp-total").inner_text().replace(",", ""))


def drawer_box(page, group, key):
    return page.locator(f'#cp-drawer fieldset[data-g="{group}"] input[data-k="{key}"]')


# Moved out of the browser, 31 Dec 2026 (D-145): that the sample has all three pair groups is a check of the file
# (tests/app/test_close_passes.py test_the_sample_has_every_pair_group), and the old address's permanent redirect with
# its query string kept is checked over HTTP (tests/app/test_events_urls.py test_old_address_redirects_permanently:
# "/explore/close-passes?pair=25544-48274&km=5"); the #hash is kept by the browser, and the page working is every test here.


def test_more_filters_drive_the_count_the_pairs_and_the_list(page, base_url, passes):
    """Every filter changes the count as pandas says, shows as a chip that can be removed, and Clear all restores the
    page. The page opens on every pass (owner's pick, 28 Dec 2026: the headline's count is what the picture shows)."""
    df, thr, _ = passes
    open_page(page, base_url)
    now = datetime.fromtimestamp(page.evaluate("Date.now()") / 1000, timezone.utc)
    df = df.assign(past=df.t < now)
    assert count(page) == len(df)
    expect(page.locator(".x-cp-chip")).to_have_count(0)
    more = page.locator(".x-cp-morebtn")
    more.click()
    expect(page.locator("#cp-drawer")).to_be_visible()
    expect(more).to_have_attribute("aria-expanded", "true")
    panel, stage = page.locator("#cp-drawer").bounding_box(), page.locator(".x-cp-stage").bounding_box()
    assert panel["y"] + panel["height"] <= stage["y"] + 1                          # above the picture, never over it
    pairs = lambda: {g: int(page.locator(f'.x-cp-pair[data-g="{g}"] .x-cp-pn').inner_text().replace(",", "")) for g in ("sat-sat", "sat-deb", "deb-deb")}
    agree = lambda d: (count(page), pairs()) == (len(d), {g: int((d.g == g).sum()) for g in ("sat-sat", "sat-deb", "deb-deb")})
    for g, k, keep in [("dist", "d1", df.miss >= thr / 5), ("dist", "d3", df.miss < thr / 2)]:
        drawer_box(page, g, k).uncheck()
        assert agree(df[keep]), (g, k)
        expect(page.locator(f'.x-cp-chip[data-g="{g}"]')).to_have_count(1)
        drawer_box(page, g, k).check()
        assert agree(df)
    for k, keep in (("u1", df.E <= 1), ("u5", df.E <= 5), ("u25", df.E <= 25)):     # one at a time
        drawer_box(page, "unc", k).check()
        assert agree(df[keep]), k
        expect(page.locator("#cp-drawer input[name=cp-unc]:checked")).to_have_count(1)
    expect(page.locator(".x-cp-badge")).to_have_text("1")
    page.locator('.x-cp-chip[data-g="unc"] .x-cp-chipx').click()
    assert agree(df)
    if df.past.any() and (~df.past).any():
        drawer_box(page, "when", "past").uncheck()
        assert agree(df[~df.past])
        drawer_box(page, "when", "past").check()
    fleet = page.locator('#cp-drawer select[data-k="fleet"]')
    options = fleet.locator("option").all_inner_texts()
    if len(options) > 1:
        name, n = re.fullmatch(r"(.*) \(([\d,]+)\)", options[1]).groups()
        fleet.select_option(name)
        assert count(page) == int(n.replace(",", ""))
        expect(page.locator('.x-cp-chip[data-g="fleet"]')).to_contain_text(name)
    drawer_box(page, "dist", "d1").uncheck()
    page.get_by_role("button", name="Clear all").click()
    assert agree(df)
    expect(page.locator(".x-cp-badge")).to_be_hidden()
    drawer_box(page, "dist", "d1").focus()
    page.keyboard.press("Escape")
    expect(page.locator("#cp-drawer")).to_be_hidden()
    assert page.errors == []


def test_a_pair_picks_itself_out_in_the_picture_and_the_list(page, base_url, passes):
    df, _, _ = passes
    open_page(page, base_url)
    page.wait_for_function("() => window.sattrackClosePasses.height && window.sattrackClosePasses.height.earth", timeout=TIMEOUT)
    assert page.evaluate("window.sattrackClosePasses.height.crossings") == len(df)  # every pass is in the picture
    page.locator('.x-cp-plist [data-p="deb-deb"]').click()
    n = int((df.g == "deb-deb").sum())
    assert count(page) == n
    page.wait_for_function(f"() => window.sattrackClosePasses.height.crossings === {n}", timeout=TIMEOUT)
    expect(page.locator('.x-cp-tsec[data-g="sat-sat"] .x-cp-row')).to_have_count(0)
    subs = page.locator('.x-cp-pair[data-g="deb-deb"] .x-cp-psubs button')
    assert sum(int(t.replace(",", "")) for t in subs.locator("b").all_inner_texts()) == n
    sub = subs.filter(has_not=page.locator("b", has_text=re.compile("^0$"))).first
    want = int(sub.locator("b").inner_text().replace(",", ""))
    sub.click()
    assert count(page) == want
    page.locator('.x-cp-tsec[data-g="sat-sat"] [data-show]').click()                # another section's own button
    assert count(page) == int((df.g == "sat-sat").sum())
    page.locator('.x-cp-plist [data-p="sat-sat"]').click()                          # pressed again: every pass
    assert count(page) == len(df)
    assert page.errors == []


def test_a_pass_in_the_height_picture_opens_its_card_beside_it(page, base_url):
    open_page(page, base_url)
    page.wait_for_function("() => window.sattrackClosePasses.height && window.sattrackClosePasses.height.earth", timeout=TIMEOUT)
    page.locator(".x-cp-stage").scroll_into_view_if_needed()
    i = page.evaluate("+document.querySelector('.x-cp-row').dataset.i")
    xy = page.evaluate("(i) => window.sattrackClosePasses.spotOf(i)", i)
    page.mouse.move(xy["x"], xy["y"])
    expect(page.locator(".x-cp-tip")).to_be_visible()
    page.mouse.click(xy["x"], xy["y"])
    assert page.evaluate("window.sattrackClosePasses.selected") is not None
    expect(page.locator(".x-cp-picslot > .x-cp-card")).to_be_visible()
    expect(page.locator(".x-cp-picked")).to_be_visible()
    stage, card = page.locator(".x-cp-stage").bounding_box(), page.locator(".x-cp-card").bounding_box()
    assert card["x"] >= stage["x"] + stage["width"] and abs(card["y"] - stage["y"]) < 2      # beside it, level with its top
    expect(page.locator(".x-cp-pairs")).to_be_hidden()
    page.locator(".x-cp-others").click()
    expect(page.locator(".x-cp-card")).to_be_hidden()
    expect(page.locator(".x-cp-pairs")).to_be_visible()
    assert page.errors == []


# Sizes (D-145, 31 Dec 2026): the page's container is the window less 64 px, and its layout changes at 520, 600, 700,
# 860, 900, 980 and 1160 px of container: 1366 (1302), 1024 (960), 844 (780) and 768 (704) each sit in a class of their
# own; 390 (358) and 360 (328) are laid out alike, so the shorter and narrower 360 x 640 stands for both (390 x 844 dropped).
@pytest.mark.parametrize("size", [(1366, 768), (1024, 768), (768, 1024), (360, 640), (844, 390)])
def test_a_pass_pressed_in_the_picture_shows_its_card_without_scrolling(browser, base_url, size):
    ctx = browser.new_context(viewport={"width": size[0], "height": size[1]}, reduced_motion="reduce")
    pg = ctx.new_page()
    try:
        open_page(pg, base_url)
        pg.wait_for_function("() => window.sattrackClosePasses.height && window.sattrackClosePasses.height.earth", timeout=TIMEOUT)
        pg.evaluate("document.querySelector('.x-cp-stage').scrollIntoView({ block: 'center' })")
        xy = pg.evaluate("""() => { const S = window.sattrackClosePasses; for (const r of document.querySelectorAll('.x-cp-row')) {
            const p = S.spotOf(+r.dataset.i); if (p && p.y > 70 && p.y < innerHeight - 10) return p; } return null; }""")
        assert xy, "no listed pass in sight"
        pg.mouse.click(xy["x"], xy["y"])
        expect(pg.locator(".x-cp-picslot .x-cp-big")).to_be_in_viewport()      # how close they came
        expect(pg.locator(".x-cp-picslot .x-cp-oname").first).to_be_in_viewport()     # and who they are
        # after a pair is picked, a state the site sweep's plain load does not reach
        assert pg.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1
        pg.locator(".x-cp-row").nth(5).click()                                        # and from the list, back up at the picture
        expect(pg.locator(".x-cp-picslot .x-cp-big")).to_be_in_viewport()
        expect(pg.locator(".x-cp-stage")).to_be_in_viewport()
        pg.get_by_role("button", name="Back to the list").click()
        expect(pg.locator(".x-cp-row").nth(5)).to_be_in_viewport()
    finally:
        ctx.close()


def test_the_notes_and_the_list_buttons_all_do_something(browser, base_url, passes):
    df, _, _ = passes
    ctx = browser.new_context(viewport={"width": 1366, "height": 900}, permissions=["clipboard-read", "clipboard-write"], accept_downloads=True)
    pg = ctx.new_page()
    try:
        open_page(pg, base_url)
        for k in ("how", "sure", "why"):                                # one note at a time, in the same room
            top = pg.locator(".x-cp-stage").bounding_box()["y"]
            pg.locator(f"#cp-tab-{k}").click()
            assert pg.evaluate("[...document.querySelectorAll('.x-cp-note')].filter(e => getComputedStyle(e).visibility === 'visible').map(e => e.id)") == [f"cp-note-{k}"]
            assert abs(pg.locator(".x-cp-stage").bounding_box()["y"] - top) < 1
        pg.keyboard.press("ArrowRight")
        expect(pg.locator("#cp-tab-how")).to_be_focused()
        pg.locator("#cp-how").click()
        assert pg.evaluate("document.querySelector('#cp-about').open")
        for k in ("why", "sure"):
            pg.locator(f"#cp-tab-{k}").click()
            pg.locator(f"#cp-more-{k}").click()
            expect(pg.locator(f"#cp-long-{k}")).to_be_visible()
            pg.locator(f"#cp-more-{k}").click()
            expect(pg.locator(f"#cp-long-{k}")).to_be_hidden()
        order = pg.locator(".x-cp-order")
        order.select_option("t|1")
        pg.locator("#cp-closest").click()
        expect(order).to_have_value("sure|1")
        if pg.locator("#cp-wreck").count():
            pg.locator("#cp-tab-why").click()
            pg.locator("#cp-wreck").click()
            expect(pg.locator('.x-cp-chip[data-g="wreck"]')).to_have_count(1)
            pg.get_by_role("button", name="Clear all").click()
        with pg.expect_download() as d:
            pg.locator(".x-cp-csv").click()
        got = pd.read_csv(d.value.path())
        assert len(got) == len(df) and sorted(got.closest_km.round(6)) == sorted(df.miss.round(6))
        pg.locator("#cp-copy").click()
        expect(pg.locator("#cp-copy")).to_have_text("Copied")
        said = pg.evaluate("navigator.clipboard.readText()")
        assert said.startswith(f"{len(df):,} pairs of objects") and "not collision predictions" in said
        pg.locator("#cp-method").click()
        assert pg.evaluate("document.querySelector('#cp-about').open")
    finally:
        ctx.close()


def test_the_globe_loads_only_when_asked_for_and_is_the_larger_picture(page, base_url):
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "/index.js" in r.url and "cesium" in r.url else None)
    open_page(page, base_url)
    small = page.locator(".x-cp-stage").bounding_box()
    assert asked == []
    show_globe(page)
    big = page.locator(".x-cp-stage").bounding_box()
    assert asked and big["width"] * big["height"] > 1.5 * small["width"] * small["height"]
    assert "view=globe" in page.url
    page.locator('.x-cp-view [data-view="h"]').click()
    expect(page.locator(".x-cp-hp")).to_be_visible()
    expect(page.locator(".x-cp-gl")).to_be_hidden()
    assert "view=" not in page.url and page.errors == []


def test_a_row_opens_the_card_and_its_controls_work(page, base_url):
    open_page(page, base_url)
    card = page.locator(".x-cp-card")
    expect(card).to_be_hidden()
    row = page.locator(".x-cp-row").first
    names = row.locator(".x-cp-c-pair b").all_inner_texts()
    row.click()
    expect(card).to_be_visible()
    expect(row).to_have_attribute("aria-current", "true")
    # up at the picture before the next press: a press during the glide makes the browser scroll itself and cuts it short
    page.wait_for_function("() => Math.abs(document.querySelector('.x-cp-stage').getBoundingClientRect().top - 64) < 2", timeout=TIMEOUT)
    expect(card.locator(".x-cp-oname a")).to_have_text(names)
    expect(card.locator(".x-cp-unc")).to_have_text(re.compile(r"^(Uncertainty ±[\d.,]+ k?m \(typical, 68%\)\.|Uncertainty not measured.*)$"))
    st = lambda: page.evaluate("window.sattrackClosePasses.replay.state()")
    page.wait_for_function("() => window.sattrackClosePasses.replay.state().d0 !== null", timeout=TIMEOUT)
    card.get_by_role("button", name="More about both").click()
    expect(card.locator(".x-cp-odl")).to_have_count(2)                 # both objects at once
    expect(card.locator(".x-cp-why")).to_be_visible()
    card.get_by_role("button", name="Less about both").click()
    expect(card.locator(".x-cp-odl")).to_have_count(0)
    card.get_by_role("button", name="Play", exact=True).click()
    page.wait_for_function("() => window.sattrackClosePasses.replay.state().playing", timeout=TIMEOUT)
    card.get_by_role("button", name="Pause", exact=True).click()
    assert not st()["playing"] and st()["t"] != 0
    card.get_by_role("button", name="Full speed").click()
    assert st()["slow"] is False
    card.get_by_role("button", name="Slow motion").click()
    assert st()["slow"] is True
    card.get_by_role("button", name="Reset the replay").click()
    assert st()["t"] == 0
    expect(page.locator(".x-cp-board .x-cp-card .x-cp-big")).to_be_in_viewport()   # up at the picture, not in the list
    expect(page.locator(".x-cp-stage")).to_be_in_viewport(ratio=0.9)
    page.get_by_role("button", name="Back to the list").click()
    expect(page.locator(".x-cp-row").first).to_be_in_viewport()
    card.get_by_role("button", name="Close", exact=True).click()
    expect(card).to_be_hidden()
    assert page.evaluate("window.sattrackClosePasses.selected") is None
    assert page.errors == []


def test_the_globe_draws_and_a_crossing_opens_its_card(page, base_url):
    open_page(page, base_url)
    show_globe(page)
    assert page.evaluate("window.sattrackClosePasses.globeError || null") is None
    page.evaluate("scrollBy({ top: document.querySelector('.x-cp-stage').getBoundingClientRect().top - 64, behavior: 'instant' })")   # all of it in sight
    # a crossing on the near side of the globe, clicked where the globe draws it
    xy = page.evaluate("""() => { const S = window.sattrackClosePasses, r = document.querySelector('.x-cp-gl').getBoundingClientRect();
        const c = S.scene.canvas.getBoundingClientRect();
        for (let i = 0; i < S.passes; i++) { const p = S.screenOf(i); if (!p || p.x < r.left + 80 || p.x > r.right - 80 || p.y < r.top + 80 || p.y > Math.min(r.bottom, innerHeight) - 80) continue;
          if (S.scene.drillPick({ x: p.x - c.left, y: p.y - c.top }, 4, 10, 10).some((o) => o.id === i)) return { i, ...p }; }   // drawn there, not behind the Earth
        return null; }""")
    if xy is None:
        # not a silent pass: the click-a-crossing check did not run, so say so in the run's warnings as well as its skips
        why = "no crossing on the near side of the globe in its opening view: the globe's click-a-crossing check did NOT run"
        warnings.warn(why)
        pytest.skip(why)
    page.mouse.click(xy["x"], xy["y"])
    page.wait_for_function("() => window.sattrackClosePasses.selected !== null", timeout=TIMEOUT)
    assert page.evaluate("window.sattrackClosePasses.selected") == xy["i"]
    expect(page.locator(".x-cp-card")).to_be_visible()
    assert page.errors == []


def test_the_page_fits_a_phone(browser, base_url):
    ctx = browser.new_context(viewport={"width": 360, "height": 780}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    try:
        pg.goto(base_url + "/events/close-passes", wait_until="domcontentloaded")
        pg.wait_for_function("() => window.sattrackClosePasses && window.sattrackClosePasses.ready", timeout=TIMEOUT)
        # that the page as it opens is no wider than the phone is the site sweep's (test_site_sweep.py); with the
        # filters open, below, is this test's
        box = lambda s: pg.locator(s).bounding_box()
        for b in pg.locator(".x-cp-view button, .x-cp-range .x-cp-pre").all():
            bb = b.bounding_box()
            assert bb["width"] >= 44 and bb["height"] >= 44 and bb["x"] + bb["width"] <= 361
        for b in pg.locator(".x-cp-tabs button").all():
            bb = b.bounding_box()
            assert bb["height"] >= 44 and bb["x"] + bb["width"] <= 361
        pg.locator("#cp-tab-how").tap()
        expect(pg.locator("#cp-note-how")).to_be_visible()
        pg.locator(".x-cp-morebtn").tap()
        stage, panel = box(".x-cp-stage"), box("#cp-drawer")
        assert panel["y"] + panel["height"] <= stage["y"] + 1       # the filters never cover the picture
        assert pg.evaluate("document.documentElement.scrollWidth") <= 361
        pg.locator(".x-cp-row").first.tap()
        card = box(".x-cp-card")
        assert card["x"] >= 0 and card["x"] + card["width"] <= 361
        for b in [b for b in pg.locator(".x-cp-card button").all() if b.is_visible()]:
            bb = b.bounding_box()
            assert bb["height"] >= 26 and bb["x"] >= 0 and bb["x"] + bb["width"] <= 361
    finally:
        ctx.close()


def test_the_replay_shows_the_earth_picture_and_opens_the_same_way(page, base_url):
    open_page(page, base_url)
    rows = page.locator(".x-cp-row")
    rows.nth(0).click()
    page.wait_for_function("() => { const s = window.sattrackClosePasses.replay.state(); return s.earth && s.d0 !== null; }", timeout=TIMEOUT)
    page.wait_for_timeout(300)
    first = page.evaluate("window.sattrackClosePasses.replay.state()")
    if rows.count() > 1:
        rows.nth(1).click()
        page.wait_for_function(f"() => window.sattrackClosePasses.replay.state().shown !== {first['shown']}", timeout=TIMEOUT)
        page.locator(".x-cp-row").nth(0).click()
        page.wait_for_function(f"() => window.sattrackClosePasses.replay.state().shown === {first['shown']}", timeout=TIMEOUT)
        page.wait_for_timeout(300)
        again = page.evaluate("window.sattrackClosePasses.replay.state()")
        assert (again["yaw"], again["pitch"]) == (first["yaw"], first["pitch"])   # worked out from the pass alone
    # the picture, not the outline drawing: the outline drawing's Earth is its two flat fills (ocean #0b1a2e, land
    # #2c3a4c) on black, so nearly every pixel there is close to one of them
    off = page.evaluate("""() => { const c = document.querySelector('.x-cp-replay canvas'), d = c.getContext('2d').getImageData(0, c.height * 0.7, c.width, c.height * 0.3).data;
        const F = [[11, 26, 46], [44, 58, 76], [2, 3, 5]]; let off = 0, n = 0;
        for (let i = 0; i < d.length; i += 4) { n++; if (F.every((f) => Math.hypot(d[i] - f[0], d[i + 1] - f[1], d[i + 2] - f[2]) > 14)) off++; } return off / n; }""")
    assert off > 0.5
    assert page.errors == []


def test_a_globe_that_cannot_start_says_why_and_offers_a_retry(page, base_url):
    failing = {"on": True}
    page.route("**/cesium-*/index.js", lambda route: route.fulfill(status=500, body="") if failing["on"] else route.continue_())
    messages = []
    page.on("console", lambda m: messages.append(m.text) if m.type == "error" else None)
    open_page(page, base_url)
    page.locator('.x-cp-view [data-view="g"]').click()
    box = page.locator(".x-cp-gwait")
    expect(box).to_contain_text("The globe could not load", timeout=GLOBE_TIMEOUT)
    expect(box).to_contain_text("What went wrong:")
    assert any("the globe could not start" in m for m in messages)
    failing["on"] = False
    box.get_by_role("button", name="Try again").click()
    page.wait_for_function("() => window.sattrackClosePasses.globeReady", timeout=GLOBE_TIMEOUT)
    expect(box).to_be_hidden()


# the type colours (owner, 16-17 Dec 2026: option A, debris in violet, option C): satellite --st-payload and rocket body
# --st-rocket read from the design tokens file, debris --st-debris, violet #A78BFA as the owner chose it (site-wide since
# D-100), a type not known --st-cat-other, and white for the gap
def _tokens():
    css = (REPO_ROOT / "assets" / "03_tokens.css").read_text(encoding="utf-8")
    return {m.group(1): m.group(2) for m in re.finditer(r"(--st-[a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})", css)}


def _rgb(hexv):
    return f"rgb({int(hexv[1:3], 16)}, {int(hexv[3:5], 16)}, {int(hexv[5:7], 16)})"


DEBRIS_VIOLET = "#A78BFA"
TYPE_TOKEN = {"PAYLOAD": "--st-payload", "ROCKET BODY": "--st-rocket", "DEBRIS": "debris"}   # anything else: --st-cat-other


def test_every_object_is_drawn_in_its_types_colour(page, base_url):
    tok = {**_tokens()}
    assert tok["--st-debris"].upper() == DEBRIS_VIOLET
    tok["debris"] = tok["--st-debris"]
    d = json.loads(gzip.decompress((APP_DATA_DIR / "close_passes.json.gz").read_bytes()))
    kind = {o["satcat_id"]: (o["object_type"] or "").upper() for r in d["records"] for o in (r["a"], r["b"])}
    open_page(page, base_url)
    key = page.locator(".x-cp-key span")
    unknown = any(kind[o["satcat_id"]] not in TYPE_TOKEN for r in d["records"] for o in (r["a"], r["b"]))
    expect(key).to_have_text(["Satellite", "Rocket body", "Debris"] + (["Type not known"] if unknown else []))
    got = [s.locator("i").evaluate("e => getComputedStyle(e).backgroundColor") for s in key.all()]
    assert got == [_rgb(tok[t]) for t in ["--st-payload", "--st-rocket", "debris"] + (["--st-cat-other"] if unknown else [])]
    icon = page.locator(".x-cp-tsh .x-cp-k-deb").first.evaluate("e => getComputedStyle(e).color")
    assert icon == _rgb(DEBRIS_VIOLET)
    seen = set()
    rows = page.locator(".x-cp-row")
    for i in range(min(rows.count(), 12)):
        if rows.nth(i).get_attribute("aria-current") != "true":
            rows.nth(i).click()
        for o in page.locator(".x-cp-card .x-cp-oname").all():
            sid = int(o.locator("a").get_attribute("href").rsplit("/", 1)[1])
            want = tok[TYPE_TOKEN.get(kind[sid], "--st-cat-other")]
            assert o.locator(".x-cp-dot").evaluate("e => getComputedStyle(e).backgroundColor") == _rgb(want)
            seen.add(TYPE_TOKEN.get(kind[sid], "--st-cat-other"))
    assert "--st-payload" in seen
    page.wait_for_function("() => window.sattrackClosePasses.replay.state().d0 !== null", timeout=TIMEOUT)
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--st-fg').trim()").lower() == tok["--st-fg"].lower()
    assert page.errors == []


ORBIT_NAME = {"LEO": "Low Earth orbit", "MEO": "Medium Earth orbit", "GSO": "Geosynchronous orbit",
              "GEO": "Geostationary orbit", "VHEO": "Very high Earth orbit"}
EARTH_TURN = 7.292115e-5          # rad/s


def _seg_hits_box(x1, y1, x2, y2, b):
    """Whether a segment crosses a box, by sampling it every 0.25 px (independent of the page's clipping test)."""
    n = max(2, int(math.hypot(x2 - x1, y2 - y1) * 4))
    return any(b["x"] <= x1 + (x2 - x1) * k / n <= b["x"] + b["w"] and b["y"] <= y1 + (y2 - y1) * k / n <= b["y"] + b["h"] for k in range(n + 1))


def _check_label(st):
    lab = st["label"]
    assert lab["clear"], lab["box"]
    b = lab["box"]
    pad = {"x": b["x"] - 1, "y": b["y"] - 1, "w": b["w"] + 2, "h": b["h"] + 2}
    for name in ("a", "b", "gap"):
        for s in lab["segs"][name]:
            assert not _seg_hits_box(*s, pad), (name, s, b)
    # above the upper path where that path runs under the label's middle
    cx = b["x"] + b["w"] / 2
    ys = [y1 + (y2 - y1) * (cx - x1) / (x2 - x1) for x1, y1, x2, y2 in lab["segs"][lab["upper"]] if x1 != x2 and (x1 - cx) * (x2 - cx) <= 0]
    if ys:
        assert b["y"] + b["h"] <= min(ys) + 0.5


def _speeds():
    """Orbital speed |v + omega x r| of each object and the relative speed |v_a - v_b| of each pair at the closest moment,
    worked out here with numpy from the dataset's state vectors, with each object's orbit class."""
    import numpy as np
    d = json.loads(gzip.decompress((APP_DATA_DIR / "close_passes.json.gz").read_bytes()))
    objs = {}
    for r in d["records"]:
        for o in (r["a"], r["b"]):
            rr, vv = np.array(o["position_ecef_km"]), np.array(o["velocity_ecef_km_s"])
            objs[(r["closest_utc"], o["satcat_id"])] = (o["orbit_class"], float(np.linalg.norm(vv + np.cross([0, 0, EARTH_TURN], rr))))
    rel = {(r["closest_utc"], frozenset((r["a"]["satcat_id"], r["b"]["satcat_id"]))):
           float(np.linalg.norm(np.array(r["a"]["velocity_ecef_km_s"]) - np.array(r["b"]["velocity_ecef_km_s"]))) for r in d["records"]}
    return objs, rel


def _check_card_speeds(page, objs, rel):
    """The open card gives each object's orbit and speed, and the replay how fast they meet; the orbit class's name is
    written out here as the tracker shows it."""
    sel = page.evaluate("() => { const S = window.sattrackClosePasses, i = S.selected; return S.passInfo ? S.passInfo(i) : null; }")
    tca, ids = sel["tca"], []
    for o in page.locator(".x-cp-card .x-cp-obj").all():
        sid = int(o.locator(".x-cp-oname a").get_attribute("href").rsplit("/", 1)[1]); ids.append(sid)
        cls, speed = objs[(tca, sid)]
        line = o.locator(".x-cp-oorbit").inner_text()
        name, shown = line.split(" · ")
        assert name == f"{ORBIT_NAME[cls]} ({cls})", f"the card's orbit name for {sid}: {line!r}"
        assert abs(float(shown.replace(" km/s", "")) - speed) <= 0.006, f"the card's speed for {sid}: {line!r}, expected {speed:.3f} km/s"
        assert 6.5 < speed < 8.2, speed                # low Earth orbit speeds, as a sanity check of the frame
    want = rel[(tca, frozenset(ids))]
    vrel = page.evaluate("window.sattrackClosePasses.replay.state().vrel")
    assert abs(vrel - want) <= 0.002, f"the stored relative speed {vrel} disagrees with the state vectors' {want}"
    said = page.locator(".x-cp-replay canvas").get_attribute("aria-label")
    assert f"passing each other at {vrel:.2f} km/s" in said, said
    passing = page.evaluate("window.sattrackClosePasses.replay.state().passing")
    assert passing == f"Passing at {vrel:.2f} km/s", passing   # plain words, no abbreviation


def test_the_distance_label_sits_above_the_upper_path_clear_of_the_lines(page, base_url):
    """The replay's distance label, on the first six rows and from other views. On the same six rows (folded in
    31 Dec 2026 from test_the_card_gives_each_objects_orbit_and_speed_and_the_replay_how_fast_they_meet, which opened
    them again on a second load): the card gives each object's orbit and speed and the replay how fast they meet."""
    objs, rel = _speeds()
    open_page(page, base_url)
    rows = page.locator(".x-cp-row")
    for i in range(min(rows.count(), 6)):
        rows.nth(i).click()
        page.wait_for_function("() => { const S = window.sattrackClosePasses, s = S.replay.state(); return s.d0 !== null && s.shown === S.selected && s.label && s.label.segs.gap.length; }", timeout=TIMEOUT)
        _check_label(page.evaluate("window.sattrackClosePasses.replay.state()"))
        _check_card_speeds(page, objs, rel)
    canvas = page.locator(".x-cp-replay canvas")
    canvas.focus()
    for key in ["ArrowLeft"] * 6 + ["ArrowUp"] * 3 + ["ArrowRight"] * 9:   # other views: placed afresh, still clear
        page.keyboard.press(key)
        page.wait_for_timeout(120)
        st = page.evaluate("window.sattrackClosePasses.replay.state()")
        if st["label"]["segs"]["gap"]:          # the gap can turn edge-on or out of view
            _check_label(st)
    assert page.errors == []


def _path_turns(segs, w, h, step=8.0):
    """Largest turn (degrees) along each drawn path on the canvas, after resampling the joined segments every `step`
    pixels: far ends crowded into sub-pixel segments still count (written out here, not taken from the page)."""
    chains, cur = [], []
    for sg in segs:
        if cur and abs(cur[-1][0] - sg[0]) < 0.5 and abs(cur[-1][1] - sg[1]) < 0.5:
            cur.append((sg[2], sg[3]))
        else:
            if len(cur) > 1:
                chains.append(cur)
            cur = [(sg[0], sg[1]), (sg[2], sg[3])]
    if len(cur) > 1:
        chains.append(cur)
    worst = 0.0
    for ch in chains:
        pts, acc, prev = [ch[0]], 0.0, ch[0]
        for q in ch[1:]:
            dx, dy = q[0] - prev[0], q[1] - prev[1]
            ln = math.hypot(dx, dy)
            while ln and acc + ln >= step:
                f = (step - acc) / ln
                prev = (prev[0] + dx * f, prev[1] + dy * f)
                pts.append(prev)
                dx, dy = q[0] - prev[0], q[1] - prev[1]
                ln = math.hypot(dx, dy)
                acc = 0.0
            acc += ln
            prev = q
        for a, b, c in zip(pts, pts[1:], pts[2:]):
            if 0 <= b[0] <= w and 0 <= b[1] <= h:
                v1, v2 = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
                n = math.hypot(*v1) * math.hypot(*v2)
                if n:
                    worst = max(worst, math.degrees(math.acos(max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / n)))))
    return worst


def test_the_replay_paths_have_no_sharp_turns_from_any_view(page, base_url):
    """Owner, 18 Dec 2026: "why is there a right angle in the orbit paths?". With the whole ±120 s drawn, a path seen
    nearly end-on folded its far end into a hook near its vanishing point. Each path is now drawn only as far as its bend stays small for the view distance (4 to 15 s), so the turn
    along any path stays small (a few degrees at most) from every view: a full turn of the view at four heights."""
    open_page(page, base_url)
    rows = page.locator(".x-cp-row")
    worst = 0.0
    for i in range(min(rows.count(), 3)):
        rows.nth(i).click()
        page.wait_for_function("() => window.sattrackClosePasses.replay.state().d0 !== null && window.sattrackClosePasses.replaySegs", timeout=TIMEOUT)
        assert 4 <= page.evaluate("window.sattrackClosePasses.replayPathSpan") <= 15
        canvas = page.locator(".x-cp-replay canvas")
        canvas.focus()
        w, h = page.evaluate("[document.querySelector('.x-cp-replay canvas').clientWidth, document.querySelector('.x-cp-replay canvas').clientHeight]")
        for key in (["ArrowRight"] * 13 + ["ArrowUp"] * 3) * 4 + ["ArrowDown"] * 12 + ["ArrowRight"] * 26:
            page.keyboard.press(key)
            segs = page.evaluate("window.sattrackClosePasses.replaySegs")
            worst = max(worst, _path_turns(segs["a"], w, h), _path_turns(segs["b"], w, h))
    assert worst < 10, worst
    assert page.errors == []


def test_the_object_names_keep_one_place_beside_their_dots_while_the_replay_plays(page, base_url):
    """Owner, 18 Dec 2026: the names "keep on jumping and switching sides". While the replay plays in one view, each
    name keeps the same offset from its dot on every frame, and shows whenever its dot does."""
    open_page(page, base_url)
    rows = page.locator(".x-cp-row")
    for i in range(min(rows.count(), 3)):
        rows.nth(i).click()
        page.wait_for_function("() => { const s = window.sattrackClosePasses.replay.state(); return s.d0 !== null && s.earth && window.sattrackClosePasses.replayNames; }", timeout=GLOBE_TIMEOUT)   # the Earth picture loaded first
        page.locator(".x-cp-play").click()                     # slow motion: the whole pass takes about 9 s
        seen, anchors = set(), None
        for _ in range(45):
            page.wait_for_timeout(200)
            n = page.evaluate("window.sattrackClosePasses.replayNames")
            if anchors is None:
                anchors = n["anchors"]
            assert n["anchors"] == anchors                       # one offset per name for the whole replay
            for d in n["shown"]:
                assert d["k"] in n["anchors"]                    # every dot on screen has its name
                seen.add(d["k"])
        assert seen, "no dot was on screen while playing"
        if page.evaluate("window.sattrackClosePasses.replay.playing"):
            page.locator(".x-cp-play").click()
    assert page.errors == []


def test_the_replay_labels_have_no_outline(page, base_url):
    """Owner, 18 Dec 2026: the black outline on the object labels made them hard to read. The replay draws no text
    outline (no strokeText at all); each label sits on a soft translucent pill instead."""
    page.add_init_script("""(() => { const P = CanvasRenderingContext2D.prototype, st = P.strokeText, ft = P.fillText;
      window.__cpText = { stroke: 0, fill: 0 };
      P.strokeText = function (...a) { window.__cpText.stroke++; return st.apply(this, a); };
      P.fillText = function (...a) { window.__cpText.fill++; return ft.apply(this, a); }; })()""")
    open_page(page, base_url)
    page.locator(".x-cp-row").first.click()
    page.wait_for_function("() => { const s = window.sattrackClosePasses.replay.state(); return s.d0 !== null && s.label; }", timeout=TIMEOUT)
    page.wait_for_function("() => window.__cpText.fill >= 4", timeout=TIMEOUT)    # names, distance, camcorder lines
    assert page.evaluate("window.__cpText.stroke") == 0
    style = page.evaluate("window.sattrackClosePasses.replayLabelStyle")
    assert style["stroke"] is False and 0.85 <= style["alpha"] < 1 and style["pill"].startswith("rgba(")
    assert page.errors == []


SOFTWARE = re.compile(r"swiftshader|microsoft basic render driver|\bwarp\b|llvmpipe|softpipe", re.I)


def test_the_globe_and_the_replay_have_the_trackers_sky_sun_moon_rim_and_city_lights(page, base_url):
    requested = []
    page.on("request", lambda r: requested.append(r.url))
    open_page(page, base_url)
    show_globe(page)
    page.wait_for_function("() => window.sattrackClosePasses.lightsReady || window.sattrackClosePasses.lightsError", timeout=GLOBE_TIMEOUT)
    g = page.evaluate("""() => { const S = window.sattrackClosePasses, sc = S.scene;
        return { sky: S.skyShown, sun: S.sunShown, skyBox: !!(sc.skyBox && sc.skyBox.show), sunOn: !!(sc.sun && sc.sun.show), lights: S.lightsReady || false,
                 moon: !!(sc.moon && sc.moon.show), moonErr: S.moonError || null, rim: !!(S.rimStage && S.rimStage.enabled),
                 lerr: S.lightsError || null, webgl: S.webgl, software: S.softwareDrawing, bloom: sc.sunBloom }; }""")
    assert g["sky"] and g["skyBox"] and g["sun"] and g["sunOn"] and g["lights"] and g["lerr"] is None, g
    assert g["moon"] and g["moonErr"] is None and g["rim"], g          # the tracker's Moon and soft rim of air
    assert g["software"] == bool(SOFTWARE.search(g["webgl"] or ""))
    assert g["bloom"] is (not g["software"])          # drawn in software: no Sun bloom, as on the tracker
    page.locator(".x-cp-row").first.click()
    page.wait_for_function("() => { const s = window.sattrackClosePasses.replay.state(); return s.look && s.look.sky && s.look.lights; }", timeout=TIMEOUT)
    # the same files as the tracker's, all from the app itself
    names = [u.split("?")[0] for u in requested]
    assert any("/static/sky/nasa-" in u for u in names) and any("/static/lights/black-marble-2016-" in u for u in names)
    look = [u for u in names if re.search(r"/(sky|lights)/|black-marble|nasa-[12]k", u)]
    assert look and all(u.startswith(base_url + "/static/") for u in look), look   # no picture from elsewhere
    # the night side: a pass in the dark over land somewhere shows city lights in the replay
    lit = page.evaluate("""async () => { const S = window.sattrackClosePasses; let best = null;
        for (let i = 0; i < S.passes && i < 80; i++) { S.selectIndex(i); await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
          const L = S.replay.state().look; if (L && L.sunHeight < -0.2 && (!best || L.litPixels > best.lit)) best = { i, lit: L.litPixels }; }
        return best; }""")
    if lit is None:
        pytest.skip("no pass on the night side in the sample")
    assert lit["lit"] > 0, lit
    assert page.errors == []


def test_the_table_sorts_by_distance_uncertainty_and_time_within_each_section(page, base_url, passes):
    """Each sortable header orders every section by number or time (not text); pressing again reverses it.

    Before the first sort, the table as it opens (folded in 31 Dec 2026 from
    test_the_table_has_three_sections_with_full_date_times_and_uncertainty). Owner, 17 Dec 2026: Closest distance and a
    separate ± Uncertainty column (no "between" wording anywhere), and "Time of closest approach (UTC)", in the
    re-entries table's header style."""
    df, _, _ = passes
    open_page(page, base_url)
    base = df
    for grp in ("sat-sat", "sat-deb", "deb-deb"):
        expect(page.locator(f'.x-cp-tsec[data-g="{grp}"] .x-cp-tct')).to_have_text(str(int((base.g == grp).sum())))
    first = page.locator('.x-cp-tsec[data-g="sat-sat"] .x-cp-row').first   # closest even with its ± first
    best = base[base.g == "sat-sat"].assign(sure=lambda d: d.miss + d.E).sort_values("sure").iloc[0]
    shown_when = first.locator(".x-cp-c-when").inner_text().replace("\n", "")
    assert re.fullmatch(r"\d{1,2} [A-Z][a-z]{2} \d{4}, \d{2}:\d{2}:\d{2} UTC(past)?", shown_when), f"not a full date and time: {shown_when!r}"
    unc = first.locator(".x-cp-c-unc").inner_text()
    km0 = lambda t: float(re.sub(r"[^\d.]", "", t)) / (1000 if t.strip().endswith(" m") else 1)
    assert unc.startswith("±") and abs(km0(unc) - best.E) <= max(0.006, 0.06 * best.E), f"the first row's uncertainty: {unc!r}, expected ±{best.E}"
    heads = page.locator('.x-cp-tsec[data-g="sat-sat"] thead th').all_inner_texts()
    assert [re.sub(r"[\u2191\u2193\u2195]", "", t).strip() for t in heads] == ["Objects", "Closest distance", "Uncertainty", "Time of closest approach (UTC)", "Status", "Replay"], heads   # Status: every forward pass is Predicted
    assert page.locator(".x-cp-table table.x-rx-table").count() == 3, "the three sections are not the re-entries table's"
    assert "between" not in page.locator(".x-cp-table").inner_text().lower(), '"between" wording in the table'
    assert "between" not in page.locator(".x-cp-about").text_content().lower(), '"between" wording in the notes'
    g = base.g.value_counts().idxmax()                       # the section with the most rows
    sec = base[base.g == g]
    n = min(len(sec), 8)
    km = lambda t: float(re.sub(r"[^\d.]", "", t)) / (1000 if t.strip().endswith(" m") else 1)
    cells = lambda col: page.locator(f'.x-cp-tsec[data-g="{g}"] tbody .{col}').all_inner_texts()
    when = lambda t: datetime.strptime(t.replace("past", "").strip(), "%d %b %Y, %H:%M:%S UTC")
    th = lambda k: page.locator(f'.x-cp-tsec[data-g="{g}"] th:has(.x-cp-sort[data-k="{k}"])')
    expect(page.locator(".x-cp-order")).to_have_value("sure|1")                  # closest even with the ± first
    expect(th("miss")).to_have_attribute("aria-sort", "none")
    th("miss").locator("button").click()
    expect(page.locator(".x-cp-order")).to_have_value("miss|1")                  # the menu follows the headers
    shown = [km(t) for t in cells("x-cp-c-miss")]
    assert shown == sorted(shown) and len(shown) == n
    assert shown[0] == pytest.approx(sec.miss.min(), abs=0.006)
    th("miss").locator("button").click()
    expect(th("miss")).to_have_attribute("aria-sort", "descending")
    shown = [km(t) for t in cells("x-cp-c-miss")]
    assert shown == sorted(shown, reverse=True) and shown[0] == pytest.approx(sec.miss.max(), abs=0.006)
    th("unc").locator("button").click()
    expect(th("unc")).to_have_attribute("aria-sort", "ascending")
    expect(th("miss")).to_have_attribute("aria-sort", "none")
    shown = [km(t) for t in cells("x-cp-c-unc")]
    assert shown == sorted(shown) and shown[0] == pytest.approx(sec.E.min(), abs=max(0.006, 0.06 * sec.E.min()))
    th("t").locator("button").click()
    times = [when(t) for t in cells("x-cp-c-when")]
    assert times == sorted(times)                            # chronological, not text order
    assert abs((times[0] - sec.t.min().replace(tzinfo=None)).total_seconds()) <= 1
    th("t").locator("button").click()
    times = [when(t) for t in cells("x-cp-c-when")]
    assert times == sorted(times, reverse=True)
    for other in {"sat-sat", "sat-deb", "deb-deb"} - {g}:   # one order for every section
        expect(page.locator(f'.x-cp-tsec[data-g="{other}"] th:has(.x-cp-sort[data-k="t"])')).to_have_attribute("aria-sort", "descending")
    assert page.errors == []


def test_a_run_without_measured_uncertainty_still_opens_with_every_pass(page, base_url):
    """Fix, 18 Dec 2026: the live data came from a run before the uncertainty was measured (D-099), so no pass had a
    range; the filter opened at ±5 km and the globe and table were empty. The page now opens on
    every pass, measured or not."""
    d = json.loads(gzip.decompress((APP_DATA_DIR / "close_passes.json.gz").read_bytes()))
    for r in d["records"]:
        for f in ("distance_min_p68_km", "distance_max_p68_km", "distance_min_p95_km", "distance_max_p95_km"):
            r.pop(f, None)
    body = json.dumps(d)
    page.route("**/data/close_passes.json*", lambda route: route.fulfill(status=200, content_type="application/json", body=body))
    open_page(page, base_url)
    assert count(page) == len(d["records"]) > 0
    assert set(page.locator(".x-cp-row .x-cp-c-unc").all_inner_texts()) == {"not measured"}
    expect(page.locator(".x-cp-chip[data-g=\"unc\"]")).to_have_count(0)    # "Any" is no filter: no range chip
