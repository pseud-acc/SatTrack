"""Events > Close passes in the browser (design round 22: the owner's layout; D1; colours C1).

No dead controls: every filter in the drawer changes the band's count as worked out here with pandas from the sample's
close_passes dataset, and shows as a chip that can be removed; Clear all restores the defaults. A row and a crossing
on the globe both open the card; the card's controls all change something (More about both, play and pause, slow
motion and full speed, reset, close). The replay shows the Earth picture and opens the same way each time. The page
fits a phone (the drawer and the card are sheets). Past and upcoming are worked out against the browser's own clock,
as the page does. Expected figures come from the dataset and the error table written out here, never from the page.
"""
import gzip
import json
import math
import re
from datetime import datetime, timezone

import pandas as pd
import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR

TIMEOUT = 20_000
GLOBE_TIMEOUT = 60_000
# the close-approach review's typical errors (km, 2025 public element sets), as the page's ERR table
ERR_M = {"lowA": 40.8, "lowI": 1.45, "slA": 5.1, "midA": 7.77, "midI": 0.70, "hiA": 0.24, "hiI": 0.16, "debMid": 1.2, "debHi": 0.54}


def err(o):
    """The typical error of one object, km, or None (written out independently from the review's table)."""
    h, t, act = o["height_km"], {"PAYLOAD": "P", "ROCKET BODY": "R", "DEBRIS": "D"}.get((o["object_type"] or "").upper(), "?"), o["operational_status"] == "Active"
    sl = o["satellite_constellation_name"] == "Starlink" or (o["object_name"] or "").startswith("STARLINK")
    if o["flag_space_station"] == 1:
        return None
    if t == "D":
        return ERR_M["lowI"] if h < 450 else ERR_M["debMid"] if h < 650 else ERR_M["debHi"] if h < 1000 else None
    if t == "P" and act:
        return ERR_M["lowA"] if h < 450 else (ERR_M["slA"] if sl else ERR_M["midA"]) if h < 650 else ERR_M["hiA"] if h < 1000 else None
    if t in ("P", "R"):
        return ERR_M["lowI"] if h < 450 else ERR_M["midI"] if h < 650 else ERR_M["hiI"] if h < 2000 else None
    return None


def sig(v, n):
    p = 10 ** (math.floor(math.log10(v)) - n + 1)
    return round(v / p) * p


@pytest.fixture(scope="module")
def passes():
    d = json.loads(gzip.decompress((APP_DATA_DIR / "close_passes.json.gz").read_bytes()))
    rows = []
    for r in d["records"]:
        ea, eb = err(r["a"]), err(r["b"])
        kinds = sorted("sat" if (o["object_type"] or "").upper() == "PAYLOAD" else "deb" for o in (r["a"], r["b"]))
        rows.append({"t": datetime.fromisoformat(r["closest_utc"].replace("Z", "+00:00")), "miss": r["miss_km"],
                     "E": math.hypot(ea, eb) if ea is not None and eb is not None else None,
                     "g": "-".join(sorted(kinds, key=lambda k: k != "sat"))})
    df = pd.DataFrame(rows)
    es = df.E.dropna().sort_values().to_list()
    q = lambda f: es[min(len(es) - 1, math.floor(f * len(es)))]
    cut = [sig(q(1 / 3), 1), sig(q(2 / 3), 1)]
    if cut[0] >= cut[1]:
        cut = [sig(q(1 / 3), 2), sig(q(2 / 3), 2)]
    return df, d["threshold_km"], cut


def open_page(page, base_url):
    page.goto(base_url + "/explore/close-passes", wait_until="domcontentloaded")
    expect(page.locator(".x-ptitle")).to_have_text("Close passes", timeout=TIMEOUT)
    page.wait_for_function("() => window.sattrackClosePasses && window.sattrackClosePasses.ready", timeout=TIMEOUT)


def count(page):
    return int(page.locator(".x-cp-total").inner_text().replace(",", ""))


def drawer_box(page, group, key):
    return page.locator(f'#cp-drawer fieldset[data-g="{group}"] input[data-k="{key}"]')


def test_the_sample_has_every_pair_group(passes):
    df, _, _ = passes
    assert set(df.g) == {"sat-sat", "sat-deb", "deb-deb"}   # the table's three sections all have rows to show


def test_the_drawer_filters_drive_the_band_and_the_table(page, base_url, passes):
    df, thr, cut = passes
    open_page(page, base_url)
    now = datetime.fromtimestamp(page.evaluate("Date.now()") / 1000, timezone.utc)
    df = df.assign(past=df.t < now)
    base = df[~df.past] if (~df.past).any() else df            # upcoming by default, when there are any
    assert count(page) == len(base)
    assert page.evaluate("window.sattrackClosePasses.uncCuts") == pytest.approx(cut)
    rail = page.locator(".x-cp-railbtn")
    rail.click()
    expect(page.locator("#cp-drawer")).to_be_visible()
    expect(rail).to_have_attribute("aria-expanded", "true")
    # each group's rows narrow the count as pandas says, and show as a chip in the band
    checks = [("grp", "sat-sat", base.g != "sat-sat"), ("grp", "deb-deb", base.g != "deb-deb"),
              ("dist", "d1", base.miss >= thr / 5), ("dist", "d3", base.miss < thr / 2),
              ("unc", "u1", ~(base.E.notna() & (base.E < cut[0]))), ("unc", "un", base.E.notna())]
    for g, k, keep in checks:
        drawer_box(page, g, k).uncheck()
        assert count(page) == int(keep.sum()), (g, k)
        expect(page.locator(f'.x-cp-chip[data-g="{g}"]')).to_have_count(1)
        drawer_box(page, g, k).check()
        assert count(page) == len(base)
    if df.past.any() and (~df.past).any():
        drawer_box(page, "when", "past").check()
        assert count(page) == len(df)
        drawer_box(page, "when", "past").uncheck()
    # a chip's ✕ takes its filter off; Clear all takes them all off
    drawer_box(page, "dist", "d1").uncheck()
    drawer_box(page, "grp", "sat-deb").uncheck()
    expect(page.locator(".x-cp-badge")).to_have_text("2")
    page.locator('.x-cp-chip[data-g="dist"] .x-cp-chipx').click()
    assert count(page) == int((base.g != "sat-deb").sum())
    page.get_by_role("button", name="Clear all").click()
    assert count(page) == len(base)
    expect(page.locator(".x-cp-badge")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(page.locator("#cp-drawer")).to_be_hidden()
    assert page.errors == []


def test_the_table_has_three_sections_with_full_date_times_and_uncertainty(page, base_url, passes):
    df, _, _ = passes
    open_page(page, base_url)
    now = datetime.fromtimestamp(page.evaluate("Date.now()") / 1000, timezone.utc)
    base = df[df.t >= now] if (df.t >= now).any() else df
    for g in ("sat-sat", "sat-deb", "deb-deb"):
        expect(page.locator(f'.x-cp-tsec[data-g="{g}"] .x-cp-tct')).to_have_text(str(int((base.g == g).sum())))
    first = page.locator('.x-cp-tsec[data-g="sat-sat"] .x-cp-row').first   # closest first
    best = base[base.g == "sat-sat"].sort_values("miss").iloc[0]
    assert re.fullmatch(r"\d{1,2} [A-Z][a-z]{2} \d{4}, \d{2}:\d{2}:\d{2} UTC(past)?", first.locator(".x-cp-c-when").inner_text().replace("\n", ""))
    unc = first.locator(".x-cp-c-unc").inner_text()
    if best.E is None or pd.isna(best.E):
        assert unc == "not measured"
    else:
        shown = float(re.sub(r"[^\d.]", "", unc)) / (1000 if unc.endswith(" m") else 1)
        assert abs(shown - best.E) <= max(0.006, 0.06 * best.E)
    assert page.errors == []


def test_a_row_opens_the_card_and_its_controls_work(page, base_url):
    open_page(page, base_url)
    card = page.locator(".x-cp-card")
    expect(card).to_be_hidden()
    row = page.locator(".x-cp-row").first
    names = row.locator(".x-cp-c-pair b").all_inner_texts()
    row.click()
    expect(card).to_be_visible()
    expect(row).to_have_attribute("aria-current", "true")
    expect(card.locator(".x-cp-oname a")).to_have_text(names)
    expect(card.locator(".x-cp-unc")).to_contain_text("Uncertainty")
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
    card.get_by_role("button", name="Close the card").click()
    expect(card).to_be_hidden()
    assert page.evaluate("window.sattrackClosePasses.selected") is None
    assert page.errors == []


def test_the_globe_draws_and_a_crossing_opens_its_card(page, base_url):
    open_page(page, base_url)
    page.wait_for_function("() => window.sattrackClosePasses.globeReady || window.sattrackClosePasses.globeError", timeout=GLOBE_TIMEOUT)
    assert page.evaluate("window.sattrackClosePasses.globeError || null") is None
    # a crossing on the near side of the globe, clicked where the globe draws it
    xy = page.evaluate("""() => { const S = window.sattrackClosePasses, r = document.querySelector('.x-cp-gl').getBoundingClientRect();
        const c = S.scene.canvas.getBoundingClientRect();
        for (let i = 0; i < S.passes; i++) { const p = S.screenOf(i); if (!p || p.x < r.left + 80 || p.x > r.right - 80 || p.y < r.top + 80 || p.y > r.bottom - 80) continue;
          if (S.scene.drillPick({ x: p.x - c.left, y: p.y - c.top }, 4, 10, 10).some((o) => o.id === i)) return { i, ...p }; }   // drawn there, not behind the Earth
        return null; }""")
    if xy is None:
        pytest.skip("no crossing on the near side of the globe in its opening view")
    page.mouse.click(xy["x"], xy["y"])
    page.wait_for_function("() => window.sattrackClosePasses.selected !== null", timeout=TIMEOUT)
    assert page.evaluate("window.sattrackClosePasses.selected") == xy["i"]
    expect(page.locator(".x-cp-card")).to_be_visible()
    expect(page.locator(".x-cp-stage")).to_have_class(re.compile(r"\bx-cp-open\b"))
    assert page.errors == []


def test_the_page_fits_a_phone(browser, base_url):
    ctx = browser.new_context(viewport={"width": 360, "height": 780}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    try:
        pg.goto(base_url + "/explore/close-passes", wait_until="domcontentloaded")
        pg.wait_for_function("() => window.sattrackClosePasses && window.sattrackClosePasses.ready", timeout=TIMEOUT)
        assert pg.evaluate("document.documentElement.scrollWidth") <= 361
        box = lambda s: pg.locator(s).bounding_box()
        rail = box(".x-cp-railbtn")
        assert rail["width"] >= 44 and rail["height"] >= 44
        pg.locator(".x-cp-railbtn").tap()
        stage, drawer = box(".x-cp-stage"), box("#cp-drawer")
        assert abs(drawer["y"] + drawer["height"] - (stage["y"] + stage["height"])) < 2 and drawer["width"] >= stage["width"] - 2   # a sheet
        pg.locator(".x-cp-row").first.tap()                       # the filter sheet gives way to the card
        expect(pg.locator("#cp-drawer")).to_be_hidden()
        card = box(".x-cp-card")
        assert abs(card["height"] / stage["height"] - 0.6) < 0.03 and card["x"] >= 0 and card["x"] + card["width"] <= 361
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
    box = page.locator(".x-cp-gwait")
    expect(box).to_contain_text("The globe could not load", timeout=GLOBE_TIMEOUT)
    expect(box).to_contain_text("What went wrong:")
    assert any("the globe could not start" in m for m in messages)
    failing["on"] = False
    box.get_by_role("button", name="Try again").click()
    page.wait_for_function("() => window.sattrackClosePasses.globeReady", timeout=GLOBE_TIMEOUT)
    expect(box).to_be_hidden()
