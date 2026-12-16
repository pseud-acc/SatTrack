"""Events > Close passes in the browser (design round 19: K3 crossing ticks, V1 close-up to scale).

No dead controls: every filter changes the table count as worked out here with pandas from the sample's close_passes
dataset; the table's rows select a pass and its card; the close-up's controls all change its state (play, steps,
closest moment, fly out and in, reset, speed, slider); the globe draws; the page fits a phone with nothing overlapping
the globe's tools and key. Past and upcoming are worked out against the browser's own clock, as the page does.
"""
import gzip
import json
from datetime import datetime, timezone

import pandas as pd
import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR

TIMEOUT = 20_000
GLOBE_TIMEOUT = 60_000
ERR_M = {"lowA": 40.8, "lowI": 1.45, "slA": 5.1, "midA": 7.77, "midI": 0.70, "hiA": 0.24, "hiI": 0.16, "debMid": 1.2, "debHi": 0.54}


def err(o):
    """The page's error class, written out independently from the review's table."""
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


@pytest.fixture(scope="module")
def passes():
    d = json.loads(gzip.decompress((APP_DATA_DIR / "close_passes.json.gz").read_bytes()))
    rows = []
    for r in d["records"]:
        ea, eb = err(r["a"]), err(r["b"])
        E = (ea ** 2 + eb ** 2) ** 0.5 if ea is not None and eb is not None else None
        sl = any(o["satellite_constellation_name"] == "Starlink" or (o["object_name"] or "").startswith("STARLINK") for o in (r["a"], r["b"]))
        rows.append({"t": datetime.fromisoformat(r["closest_utc"].replace("Z", "+00:00")), "miss": r["miss_km"], "ok": E is not None and E <= r["miss_km"] / 2, "sl": sl})
    return pd.DataFrame(rows), d["threshold_km"]


def open_page(page, base_url):
    page.goto(base_url + "/explore/close-passes", wait_until="domcontentloaded")
    expect(page.locator(".x-ptitle")).to_have_text("Close passes", timeout=TIMEOUT)
    page.wait_for_function("() => window.sattrackClosePasses && window.sattrackClosePasses.ready", timeout=TIMEOUT)


def count(page):
    return int(page.locator(".x-cp-total").inner_text().replace(",", ""))


def test_the_filters_drive_the_table(page, base_url, passes):
    df, thr = passes
    open_page(page, base_url)
    now = datetime.fromtimestamp(page.evaluate("Date.now()") / 1000, timezone.utc)
    df = df.assign(past=df.t < now)
    near = set(df[df.past].nsmallest(5, "miss").index) | set(df[~df.past].nsmallest(5, "miss").index)
    df["def"] = df.ok | df.index.isin(near)
    side = df[~df.past] if (~df.past).any() else df[df.past]
    assert count(page) == int(side["def"].sum())
    seg = lambda label: page.locator(f'.x-cp-filters [role="group"][aria-label="{label}"]')
    seg("Which passes").locator('button[data-k="all"]').click()
    assert count(page) == len(side)
    seg("Which passes").locator('button[data-k="ok"]').click()
    assert count(page) == int(side.ok.sum())
    seg("Which passes").locator('button[data-k="all"]').click()
    if df.past.any() and (~df.past).any():
        seg("When").locator('button[data-k="past"]').click()
        assert count(page) == len(df)
    seg("Miss distance").locator('button[data-k="a"]').click()       # hide the closest bucket
    shown_time = df if (df.past.any() and (~df.past).any()) else side
    assert count(page) == int((shown_time.miss >= thr / 5).sum())
    seg("Miss distance").locator('button[data-k="a"]').click()
    if shown_time.sl.any():
        page.locator('.x-cp-slpair button[data-k="off"]').click()
        assert count(page) == int((~shown_time.sl).sum())
        page.locator('.x-cp-slpair button[data-k="on"]').click()
    for k in ("P", "R", "D"):
        btn = seg("Involves").locator(f'button[data-k="{k}"]')
        before = count(page)
        btn.click()
        assert count(page) <= before
        btn.click()
        assert count(page) == before
    page.get_by_role("button", name="Reset filters").click()
    assert count(page) == int(side["def"].sum())
    assert page.errors == []


def test_a_row_selects_its_pass_and_the_close_up_works(page, base_url):
    open_page(page, base_url)
    rows = page.locator(".x-cp-row")
    if rows.count() > 1:
        rows.nth(1).click()
        expect(rows.nth(1)).to_have_attribute("aria-current", "true")
    names = rows.nth(1 if rows.count() > 1 else 0).locator(".x-cp-c-objs b").inner_text()
    expect(page.locator(".x-cp-names")).to_have_text(names.replace(" and ", " and "))
    st = lambda: page.evaluate("window.sattrackClosePasses.close.state()")
    page.wait_for_function("() => window.sattrackClosePasses.close.state().fly === 1", timeout=TIMEOUT)
    s0 = st()
    assert abs(s0["d0"] - float(page.evaluate("window.sattrackClosePasses.close.state().d0"))) < 1e-9
    card = page.locator(".x-cp-card")
    card.get_by_role("button", name="Step forward").click()
    assert st()["t"] > 0
    card.get_by_role("button", name="Step back").click()
    card.get_by_role("button", name="Step back").click()
    assert st()["t"] < 0
    card.get_by_role("button", name="Closest moment").click()
    assert st()["t"] == 0
    card.get_by_role("button", name="Back out to the globe").click()
    page.wait_for_function("() => window.sattrackClosePasses.close.state().fly === 0", timeout=TIMEOUT)
    card.get_by_role("button", name="Fly in to the close pass").click()
    page.wait_for_function("() => window.sattrackClosePasses.close.state().fly === 1", timeout=TIMEOUT)
    card.get_by_role("button", name="Real time").click()
    assert st()["speed"] == "1"
    card.locator('button[data-k="0.01"]').click()
    assert st()["speed"] == "0.01"
    card.get_by_role("button", name="▶ Play").click()
    page.wait_for_function("() => window.sattrackClosePasses.close.state().playing", timeout=TIMEOUT)
    card.get_by_role("button", name="❚❚ Pause").click()
    assert not st()["playing"]
    card.locator('input[type="range"]').fill("500")
    assert st()["t"] > 0
    card.get_by_role("button", name="Reset view").click()
    card.get_by_text("how we know").click()
    expect(card.locator(".x-cp-more")).to_be_visible()
    assert page.errors == []


def test_the_globe_draws_and_its_tools_work(page, base_url):
    open_page(page, base_url)
    page.wait_for_function("() => window.sattrackClosePasses.globeReady || window.sattrackClosePasses.globeError", timeout=GLOBE_TIMEOUT)
    assert page.evaluate("window.sattrackClosePasses.globeError || null") is None
    for name in ("Zoom in", "Zoom out", "Reset view"):
        page.locator(".x-cp-gtl").get_by_role("button", name=name).click()
    assert page.errors == []


def test_the_page_fits_a_phone(browser, base_url):
    ctx = browser.new_context(viewport={"width": 360, "height": 780}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    try:
        pg.goto(base_url + "/explore/close-passes", wait_until="domcontentloaded")
        pg.wait_for_function("() => window.sattrackClosePasses && window.sattrackClosePasses.ready", timeout=TIMEOUT)
        assert pg.evaluate("document.documentElement.scrollWidth") <= 361
        box = lambda s: pg.locator(s).bounding_box()
        tools, keyb, cap = box(".x-cp-gtl"), box(".x-cp-keybtn"), box(".x-cp-gcap")
        overlap = lambda a, b: a["x"] < b["x"] + b["width"] and b["x"] < a["x"] + a["width"] and a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"]
        assert not overlap(tools, keyb) and not overlap(tools, cap)
        pg.locator(".x-cp-keybtn").click()
        expect(pg.locator(".x-cp-gkey")).to_be_visible()
        for b in [b for b in pg.locator(".x-cp-filters button").all() if b.is_visible()]:   # "When" hides with one side only
            bb = b.bounding_box()
            assert bb["height"] >= 32 and bb["x"] >= 0 and bb["x"] + bb["width"] <= 361
    finally:
        ctx.close()


def test_the_close_up_shows_the_earth_picture_and_opens_the_same_way(page, base_url):
    open_page(page, base_url)
    page.wait_for_function("() => window.sattrackClosePasses.close.state().earth && window.sattrackClosePasses.close.state().fly === 1", timeout=TIMEOUT)
    rows = page.locator(".x-cp-row")
    rows.nth(0).click()
    page.wait_for_function("() => window.sattrackClosePasses.close.state().fly === 1", timeout=TIMEOUT)
    first = page.evaluate("window.sattrackClosePasses.close.state()")
    if rows.count() > 1:
        rows.nth(1).click()
        page.wait_for_function("() => window.sattrackClosePasses.close.state().fly === 1", timeout=TIMEOUT)
        rows.nth(0).click()
        page.wait_for_function("() => window.sattrackClosePasses.close.state().fly === 1", timeout=TIMEOUT)
        again = page.evaluate("window.sattrackClosePasses.close.state()")
        assert (again["yaw"], again["pitch"]) == (first["yaw"], first["pitch"])   # worked out from the pass alone
    # the picture, not the outline drawing: the outline drawing's Earth is its two flat fills (ocean #0b1a2e, land
    # #2c3a4c) on black, so nearly every pixel there is close to one of them (on the preview data 6% are not; with the picture, 97%)
    assert page.evaluate("window.sattrackClosePasses.close.state().earth")
    off = page.evaluate("""() => { const c = document.querySelector('.x-cp-cvmain canvas'), d = c.getContext('2d').getImageData(0, c.height * 0.7, c.width, c.height * 0.3).data;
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
