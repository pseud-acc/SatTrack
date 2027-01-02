"""E2E: passes of many satellites at once (roadmap 7.1, D-085), in headless Chromium on the sample data.

- The fast path (only visible passes, skipping times when none can be visible) finds exactly the visible passes the
  plain path finds, with far fewer orbit calculations; and, through the workers' own "scan" message, the visible
  passes of the independent Python predictor (tests/e2e/_passes_reference.py).
- The brightness estimate (D-084's formula) against the same formula worked out in Python from sgp4 and Meeus's Sun.
- Journeys: All satellites (visible passes only, the best first, a page at a time, the table and a CSV of everything,
  the sky chart of a pass from the long list); the owner's cap at tonight and 3 days for more than 5,000 satellites,
  and a search cancelled by a change; Choose satellites (several, added from the browsable list, removed again);
  Filter (the tracker's filters, the count, Clear, the list); "Worth looking up" with brightness estimates (the
  stations always and first, bright objects in, faint ones out, the number never shown).

Layout and the "no dead controls" tour for these controls are in tests/e2e/test_passes_layout.py.
"""
import csv
import io
import json
import re
from collections import Counter

import pytest
from playwright.sync_api import expect

import _passes_reference as reference
from _passes_support import (DAY, LONDON, NOW_MS, TIMEOUT, expected, low_orbit_ids, records, star, stations, which,
                             without_brightness)
from test_passes import visit  # noqa: F401 - the fixture

ENGINE = """async () => {
  const cfg = JSON.parse(document.getElementById("page-passes").dataset.config), sat = cfg.satellite;
  const [io, prop, tf, sun, shadow, core] = await Promise.all([
    import(sat + "dist/io.js"), import(sat + "dist/propagation.js"), import(sat + "dist/transforms.js"),
    import(sat + "dist/sun.js"), import(sat + "dist/shadow.js"), import(cfg.core)]);
  window.__calls = 0;
  const eng = core.engine({ sgp4: (r, m) => { window.__calls += 1; return prop.sgp4(r, m); }, gstime: prop.gstime,
    eciToEcf: tf.eciToEcf, geodeticToEcf: tf.geodeticToEcf, sunPos: sun.sunPos, shadowFraction: shadow.shadowFraction });
  const doc = await (await fetch(cfg.data)).json();
  const rec = (r) => io.json2satrec({ OBJECT_NAME: r.object_name, OBJECT_ID: r.object_id, NORAD_CAT_ID: r.satcat_id,
    EPOCH: r.epoch, MEAN_MOTION: r.mean_motion, ECCENTRICITY: r.eccentricity, INCLINATION: r.inclination,
    RA_OF_ASC_NODE: r.ra_of_asc_node, ARG_OF_PERICENTER: r.arg_of_pericenter, MEAN_ANOMALY: r.mean_anomaly,
    EPHEMERIS_TYPE: r.ephemeris_type, CLASSIFICATION_TYPE: r.classification_type, ELEMENT_SET_NO: r.element_set_no,
    REV_AT_EPOCH: r.rev_at_epoch, BSTAR: r.bstar, MEAN_MOTION_DOT: r.mean_motion_dot, MEAN_MOTION_DDOT: r.mean_motion_ddot });
  window.__engine = { eng, core, doc, rec };
}"""

FAST_VS_PLAIN = """([lat, lon, fromMs, toMs, minAngle]) => {
  const { eng, doc, rec } = window.__engine, obs = eng.observer(lat, lon), tab = eng.sky(obs, fromMs, toMs);
  const key = (p) => [p.rise.t, p.set.t, p.vis.start.t, p.vis.end.t, p.vis.start.why, p.vis.end.why, p.stars, p.shadowAt].join("|");
  const out = { plain: 0, fast: 0, differ: [], plainCalls: 0, fastCalls: 0 };
  for (const r of doc.records) {
    const s = rec(r);
    if (!s || s.error) continue;
    window.__calls = 0;
    const a = eng.findPasses(s, obs, fromMs, toMs, minAngle, r.orbital_period).passes.filter((p) => p.visible).map(key);
    out.plainCalls += window.__calls; window.__calls = 0;
    const b = eng.findVisiblePasses(s, obs, fromMs, toMs, minAngle, r.orbital_period, tab, false).map(key);
    out.fastCalls += window.__calls;
    out.plain += a.length; out.fast += b.length;
    if (a.join(",") !== b.join(",")) out.differ.push([r.satcat_id, a, b]);
  }
  return out;
}"""


def engine(page):
    page.evaluate(ENGINE)


@pytest.mark.parametrize("place, days, min_angle", [(LONDON, 3, 10), ((-33.87, 151.21), None, 20), ((64.15, -21.94), 3, 40)],
                         ids=["London-3days-10", "Sydney-tonight-20", "Reykjavik-3days-40"])
def test_the_fast_path_finds_exactly_the_plain_paths_visible_passes(visit, place, days, min_angle):
    """Every sample object: the same visible passes (rise, set, the visible stretch and why it starts and ends, the
    stars, the shadow), for under half the orbit calculations."""
    v = visit()
    page = v.open()
    engine(page)
    to = NOW_MS + days * DAY if days else page.evaluate(
        "([lat, lon, t]) => window.__engine.eng.tonight(window.__engine.eng.observer(lat, lon), t).end", [*place, NOW_MS])
    got = page.evaluate(FAST_VS_PLAIN, [place[0], place[1], NOW_MS, to, min_angle])
    assert got["differ"] == [], got["differ"][:3]
    assert got["plain"] == got["fast"] and got["plain"] >= 5, got
    assert got["fastCalls"] < got["plainCalls"] / 2, (got["fastCalls"], got["plainCalls"])
    assert v.errors == []


SCAN = """async ([ids, lat, lon, fromMs, toMs, minAngle]) => {
  const cfg = JSON.parse(document.getElementById("page-passes").dataset.config);
  const start = (data) => new Worker(cfg.worker, { type: "module" });
  const ask = (w, msg, type) => new Promise((resolve, reject) => {
    const on = (e) => { if (e.data.type === "error") reject(new Error(e.data.error));
                        if (e.data.type === type) { w.removeEventListener("message", on); resolve(e.data); } };
    w.onerror = () => reject(new Error("a worker failed to start")); w.addEventListener("message", on); w.postMessage(msg);
  });
  const primary = start(), helper = start();
  await ask(primary, { type: "init", data: cfg.data, satellite: cfg.satellite, core: cfg.core }, "ready");
  await ask(helper, { type: "init", data: null, satellite: cfg.satellite, core: cfg.core }, "helper-ready");
  const sel = await ask(primary, { type: "select", id: 1, sel: { which: "chosen", ids }, lat, lon, nowMs: fromMs, minAngle }, "selected");
  const got = await ask(helper, { type: "scan", id: 1, items: sel.items, lat, lon, fromMs, toMs, minAngle, visibleOnly: true }, "scanned");
  primary.terminate(); helper.terminate();
  return { chosen: sel.chosen, count: got.count, passes: got.passes };
}"""


def test_a_helper_workers_scan_matches_the_independent_predictor(visit):
    """Through the pool's own messages (select on the worker with the data, scan on a helper without it): the
    visible passes of 12 low-orbit sample satellites over two days from London, against Python's sgp4 with its own
    geometry: the same passes, their visible stretch within 10 s."""
    v = visit()
    page = v.open()
    ids = list(low_orbit_ids()[:12])
    got = page.evaluate(SCAN, [ids, *LONDON, NOW_MS, NOW_MS + 2 * DAY, 10])
    assert got["chosen"] == len(ids) and got["count"] == len(ids)
    compared = 0
    for satcat_id in ids:
        have = [p for p in got["passes"] if p["satcat_id"] == satcat_id]
        assert all(p["visible"] and p["track"] == [] for p in have)
        want = [p for p in reference.passes(records()[satcat_id], *LONDON, NOW_MS, NOW_MS + 2 * DAY, 10) if p["visible"]]
        sure = [p for p in want if not 20 <= p["run_seconds"] <= 40 and p["peak"]["angle"] > 10.05]
        assert len(sure) <= len(have) <= len(want), (satcat_id, len(have), len(want))
        for w in sure:
            h = min(have, key=lambda p: abs(p["vis"]["start"]["t"] - w["start"]))
            assert abs(h["vis"]["start"]["t"] - w["start"]) <= 10000 and abs(h["vis"]["end"]["t"] - w["end"]) <= 10000
            compared += 1
    assert compared >= 5, compared


def test_the_brightness_estimate_matches_the_formula_worked_out_independently(visit):
    """D-084's diffuse-sphere estimate at the highest visible point of real passes: the page's value against
    _passes_reference.magnitude (sgp4, Meeus's Sun direction) within 0.05 magnitudes."""
    v = visit()
    page = v.open()
    engine(page)
    sid = star()
    seen = [p for p in expected(sid) if p["visible"]][:4]
    for p in seen:
        t = (p["start"] + p["end"]) // 2
        got = page.evaluate("""([id, lat, lon, t]) => { const { eng, doc, rec } = window.__engine;
          return eng.apparentMagnitude(rec(doc.records.find((r) => r.satcat_id === id)), eng.observer(lat, lon), t, 5.0); }""",
                            [sid, *LONDON, t])
        want = reference.magnitude(records()[sid], *LONDON, t, 5.0)
        assert abs(got - want) <= 0.05, (got, want)
    assert page.evaluate("""() => window.__engine.eng.apparentMagnitude(window.__engine.rec(window.__engine.doc.records[0]),
                              window.__engine.eng.observer(51.51, -0.13), 0, null)""") is None   # no estimate: unknown


# ---- the journeys ----------------------------------------------------------------------------------------------------

def finished(v):
    v.wait("window.sattrackPasses.tonight && window.sattrackPasses.tonight.total !== null && !window.sattrackPasses.busy", 300)


def test_all_satellites_lists_the_visible_passes_best_first_a_page_at_a_time(visit):
    v = visit(width=1366, height=900, edit=without_brightness)   # schema 4, as live before D-084's first run
    page = v.open()
    v.use_time_zone()
    which(page, "all")
    expect(page.locator("#p-title")).to_have_text("All satellites tonight")
    finished(v)
    n = v.state("S.tonight.passes.length")
    assert n > 60, n   # enough for two pages
    assert v.state("S.tonight.passes.every((p) => p.visible)")
    expect(page.locator("#p-summary")).to_have_text(f"{n:,} visible passes tonight")
    assert page.locator("#p-which-line").inner_text() == f"Every object SatTrack tracks ({len(records()):,}). Only passes you can see, the best first."
    # visible passes only, said once in plain words; every span is offered (341 objects: under the cap)
    expect(page.locator("#p-visible-note")).to_have_text("With all satellites, only the passes you can see are listed.")
    assert page.locator("#p-chip-all").count() == 0 and page.locator("#p-span-note").count() == 0
    assert page.locator("button[id^=p-span-]").count() == 4
    # every sample object's visible passes, as the plain worker message finds them one by one
    plain = page.evaluate("""async ([ids, lat, lon, fromMs, toMs]) => {
      const cfg = JSON.parse(document.getElementById("page-passes").dataset.config), w = new Worker(cfg.worker, { type: "module" });
      const ask = (msg, type) => new Promise((res) => { const on = (e) => { if (e.data.type === type) { w.removeEventListener("message", on); res(e.data); } };
                                                    w.addEventListener("message", on); w.postMessage(msg); });
      await ask({ type: "init", data: cfg.data, satellite: cfg.satellite, core: cfg.core }, "ready");
      const out = [];
      for (const id of ids) for (const p of (await ask({ type: "passes", id, satcatId: id, lat, lon, fromMs, days: null, minAngle: 10 }, "passes")).passes)
        if (p.visible) out.push(`${id}|${p.vis.start.t}`);
      w.terminate(); return out; }""", [list(records()), *LONDON, v.state("S.tonight.asked.fromMs"), 0])
    have = v.state("S.tonight.raw.map((p) => `${p.satcat_id}|${p.vis.start.t}`)")
    assert sorted(have) == sorted(plain)
    # no brightness estimates in this data (owner, 8 Dec 2026: "fall back to soonest until the brightness data is
    # in"): the soonest first, and no Best to offer; a page of 50, then 50 more
    cards = page.locator(".p-pass")
    expect(cards).to_have_count(50)
    assert page.locator("#p-order-best, #p-order-soon").count() == 0
    expect(page.locator("#p-more")).to_have_text(f"Show 50 more ({n - 50:,} not shown yet)" if n >= 100 else f"Show {n - 50} more ({n - 50:,} not shown yet)")
    page.locator("#p-more").click()
    expect(cards).to_have_count(min(100, n))
    start = v.state("Object.fromEntries(S.tonight.passes.map((p) => [`${p.satcat_id}-${p.rise.t}`, p.vis.start.t]))")
    shown = [start[c.get_attribute("data-pass")] for c in cards.all()]
    assert shown == sorted(start.values())[:len(shown)]   # the soonest, soonest first
    # the chosen pass's sky chart: its path is worked out again when shown
    dome = page.locator("#p-detail svg.p-dome")
    expect(dome).to_be_visible(timeout=TIMEOUT)
    assert dome.locator("polyline.p-dome-path").count() == 2
    assert page.locator("#p-detail a", has_text="Show on globe").get_attribute("href").startswith("/sat_visualisation#v=1&sat=")
    # the table a page at a time, the CSV with everything
    page.locator("#p-view-table").click()
    expect(page.locator("#p-table tbody tr")).to_have_count(min(100, n))   # the same pages as the cards
    with page.expect_download() as got:
        page.locator("#p-csv").click()
    assert got.value.suggested_filename == "sattrack-passes-all-tonight.csv"
    text = open(got.value.path(), encoding="utf-8-sig").read()
    notes = [line[2:] for line in text.splitlines() if line.startswith("# ")]
    assert notes[0] == "SatTrack pass predictions: passes of all satellites"
    assert notes[2].startswith("Visible passes that rise higher than 10 degrees")
    rows = list(csv.DictReader(io.StringIO("\n".join(line for line in text.splitlines() if not line.startswith("#")))))
    assert len(rows) == n and all(r["visible"] == "1" for r in rows)
    assert v.errors == []


def copies(times):
    """The sample file with `times` extra copies of every object (new SATCAT numbers, the same orbits): over the
    5,000-satellite cap, and each pass flown by a whole set of objects together."""
    def edit(doc):
        extra = []
        for k in range(1, times + 1):
            extra += [{**r, "satcat_id": 100000 * k + r["satcat_id"], "flag_space_station": 0} for r in doc["records"]]
        doc["records"] += extra
        doc["count"] = len(doc["records"])
    return edit


def test_more_than_5000_satellites_look_ahead_tonight_or_3_days_and_a_change_cancels_a_search(visit):
    """The owner's cap (7 Dec 2026: "Cap at tonight and 3 days"): with more than 5,000 satellites the When chips
    are Tonight and 3 days, and a plain line says so; a longer span chosen before becomes 3 days. Changing the span
    while a search runs starts the new one; nothing of the old one is listed. Objects flying together are listed
    once, with the others counted."""
    v = visit(width=1366, height=900, edit=copies(15))
    page = v.open()
    v.use_time_zone()
    total = len(records()) * 16
    page.locator("#p-span-10").click()
    which(page, "all")
    expect(page.locator("#p-span-3")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#p-title")).to_have_text("All satellites in the next 3 days")
    assert page.locator("button[id^=p-span-]").evaluate_all("els => els.map((e) => e.id)") == ["p-span-tonight", "p-span-3"]
    expect(page.locator("#p-span-note")).to_have_text(f"With {total:,} satellites, SatTrack looks ahead tonight or 3 days at most.")
    v.wait("window.sattrackPasses.tonight && window.sattrackPasses.tonight.done > 0", 120)
    page.locator("#p-span-tonight").click()   # while the 3-day search runs
    expect(page.locator("#p-title")).to_have_text("All satellites tonight")
    finished(v)
    g = v.state("({ span: S.tonight.asked.span, end: S.tonight.window.end, toMs: S.tonight.toMs, total: S.tonight.total, done: S.tonight.done })")
    assert g["span"] == "tonight" and g["toMs"] == g["end"] and g["done"] == g["total"]
    assert v.state(f"S.tonight.raw.every((p) => p.vis.start.t <= {g['end']})")
    assert v.state("S.pool.length") >= 1
    # each pass is flown by 16 copies of one object: never listed 16 times, always once with the others named (two
    # sample objects that happen to fly together can share a line)
    odd = v.state("S.tonight.passes.filter((p) => p.together.length < 15)"
                  ".map((p) => [p.satcat_id, p.together.length, p.vis.start.t, p.vis.end.t])")
    assert odd == [], odd[:5]
    # the first line names its 15 copies, or more when sample objects that fly together share it (4 of them: +63),
    # so the count is always a whole number of 16-copy sets (it read +63 once in CI, 8 Dec 2026)
    plus = page.locator(".p-pass .p-plus").first
    expect(plus).to_have_text(re.compile(r"^ \+\d+$"))
    assert (int(plus.inner_text().strip()[1:]) + 1) % 16 == 0, plus.inner_text()
    assert v.errors == []


def test_choose_satellites_takes_several_from_the_browsable_list(visit):
    v = visit(width=900, height=900)
    page = v.open()
    v.use_time_zone()
    a, b = star(), low_orbit_ids()[1] if low_orbit_ids()[0] == star() else low_orbit_ids()[0]
    pick = lambda sid: (page.locator("#sat-search-input").fill(str(sid)),
                        page.locator(f'.st-search-row[data-id="{sid}"]').click(timeout=TIMEOUT))
    which(page, "one")
    expect(page.locator("#p-title")).to_have_text("Which satellite?")
    pick(a)
    expect(page.locator("#p-title")).to_have_text(f"Passes of {records()[a]['object_name']}", timeout=TIMEOUT)
    page.locator("#p-chip-all").click()   # all passes for the one satellite...
    page.locator("#p-sat-add").click()
    expect(page.locator("#p-title")).to_have_text("Add a satellite")
    expect(page.locator("#p-picker-with")).to_have_text(f"With {records()[a]['object_name']}.")
    pick(b)
    expect(page.locator("#p-title")).to_have_text("Your satellites tonight", timeout=TIMEOUT)
    assert page.url == f"{v.base}/passes?sat={a},{b}"   # hand-picked satellites go in the link (up to 20)
    page.locator("#p-span-3").click()
    finished(v)
    assert set(v.state("S.tonight.raw.map((p) => p.satcat_id)")) == {a, b}
    names = set(t.split(" +")[0].strip() for t in page.locator(".p-pass .p-what-1").all_inner_texts())
    assert names == {records()[a]["object_name"], records()[b]["object_name"]}
    # ...a new choice starts on visible passes, with every pass one tap away (owner, 7 Dec 2026)
    expect(page.locator("#p-chip-visible")).to_have_attribute("aria-pressed", "true")
    assert all(c.get_attribute("class").count("is-vis") for c in page.locator(".p-pass").all())
    page.locator("#p-chip-all").click()
    expect(page.locator("#p-chip-all")).to_have_attribute("aria-pressed", "true")
    assert v.state("S.tonight.raw.some((p) => !p.visible)")   # every pass was worked out
    expect(page.locator(f"#p-chosen-x-{b}")).to_have_attribute("aria-label", f"Remove {records()[b]['object_name']}")
    page.locator(f"#p-chosen-x-{b}").click()
    expect(page.locator("#p-title")).to_have_text(f"Passes of {records()[a]['object_name']}", timeout=TIMEOUT)
    assert page.url == f"{v.base}/passes?sat={a}"
    assert v.errors == []


def tracker_keeps(r, c):
    """The tracker's filter rules, written out independently (helper__app_data.sidebar_filter_spec's docstring; D-032's
    missing values): what a panel set to `c` keeps."""
    statuses = {"Active": ["Active"], "Inactive": ["Inactive", None], "All": ["Active", "Inactive", None]}[c["status"]]
    unknown = lambda values: [None if v == "Unknown" else v for v in values]
    if r["object_type"] not in c["types"] or r["operational_status"] not in statuses or r["orbit_class"] not in c["orbit"]:
        return False
    if r["launch_year"] is None or not c["year"][0] <= r["launch_year"] <= c["year"][1]:
        return False
    if c["owner"] and r["owner_country"] not in unknown(c["owner"]):
        return False
    if c["launchvehicle"] and r["launch_vehicle_brand"] not in unknown(c["launchvehicle"]):
        return False
    labels = r.get("mission_category_labels") or []
    if c["purpose"] and not (set(labels) & set(c["purpose"]) or (not labels and "Unknown" in c["purpose"])):
        return False
    if c["constellation"] and r["satellite_constellation_name"] not in c["constellation"]:
        return False
    if c.get("stations") and r["satcat_id"] not in stations():   # the stations flag, added in the browser here
        return False
    if c["system"]:
        if c["systemprimary"]:
            return r["primary_satellite_system_name"] in c["system"]
        return bool(set(r.get("satellite_system_names") or []) & set(c["system"]))
    return True


PANEL = dict(status="Active", orbit=["LEO", "MEO", "GSO", "GEO", "VHEO"], owner=[], launchvehicle=[], purpose=[],
             year=[1958, 2026], types=["PAYLOAD"], constellation=[], system=[], systemprimary=False)
COMBOS = [
    {},
    {"types": ["PAYLOAD", "ROCKET BODY", "DEBRIS"], "status": "All"},
    {"status": "Inactive", "orbit": ["LEO"], "owner": ["United States", "China"]},
    {"status": "All", "launchvehicle": ["Falcon"], "purpose": ["Communications"], "year": [2015, 2026]},
    {"constellation": ["Starlink"]},
    {"status": "All", "system": ["GPS", "Galileo"]},
    {"status": "All", "system": ["GPS"], "systemprimary": True},
    {"types": ["ROCKET BODY"], "status": "Inactive", "orbit": ["LEO", "MEO"]},
]


def test_the_passes_filter_selects_what_the_trackers_filter_selects(visit):
    """For a set of panel values: the page builds the very spec the tracker builds (sidebar_filter_spec), and the
    worker selects exactly the objects the tracker's rules keep, worked out here from the data."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from app.helper.helper__app_data import sidebar_filter_spec
    v = visit()
    page = v.open()
    v.use_time_zone()
    for combo in COMBOS:
        c = {**PANEL, **combo}
        want = sidebar_filter_spec(c["status"], c["orbit"], None, None, c["owner"], c["launchvehicle"], c["purpose"],
                                   c["year"], c["types"], c["constellation"], c["system"], c["systemprimary"])
        got = page.evaluate("""async (c) => { const cfg = JSON.parse(document.getElementById("page-passes").dataset.config);
          return (await import(cfg.module)).internals.specFor(c); }""", c)
        assert got == want, (combo, got, want)
        ids = page.evaluate("""(spec) => new Promise((resolve) => { const w = window.sattrackPasses.worker;
          const on = (e) => { if (e.data.type === "selected" && e.data.id === "parity") { w.removeEventListener("message", on); resolve(e.data.ids); } };
          w.addEventListener("message", on);
          w.postMessage({ type: "select", id: "parity", sel: { which: "filter", spec }, lat: 0, minAngle: 10, countOnly: true }); })""", got)
        keep = sorted(i for i, r in records().items() if tracker_keeps(r, c))
        assert sorted(ids) == keep, (combo, len(ids), len(keep))
        assert keep or combo == {"types": ["ROCKET BODY"], "status": "Inactive", "orbit": ["LEO", "MEO"]}
    assert v.errors == []


WIDE = dict(PANEL, status="All", types=["PAYLOAD", "ROCKET BODY", "DEBRIS"], stations=True)


def test_filter_starts_from_the_space_stations_with_quick_picks_and_every_tracker_filter(visit):
    """Owner, 7 Dec 2026: the Filter starts from "Space stations", with quick picks from the data above the full
    tracker filters (the stations group, the four largest constellations and the four largest satellite systems, by
    how many objects carry each); Reset goes back to the stations."""
    v = visit(width=1366, height=900, flag=stations())
    page = v.open()
    v.use_time_zone()
    count = lambda c: sum(1 for r in records().values() if tracker_keeps(r, c))
    expect_count = lambda c: expect(page.locator("#p-filter-count")).to_have_text(re.compile(rf"^{count(c):,} satellites? match"))
    which(page, "filter")
    expect(page.locator("#p-title")).to_have_text("Filter satellites")
    expect_count(WIDE)
    assert count(WIDE) == len(stations())
    # the quick picks, worked out here from the data
    top = lambda key: [n for n, _ in sorted(Counter(r[key] for r in records().values() if r[key]).items(), key=lambda x: (-x[1], x[0]))[:4]]
    names = page.locator(".p-quick button .p-quick-name").all_inner_texts()
    assert names == ["Space stations"] + top("satellite_constellation_name") + top("primary_satellite_system_name")
    counts = page.locator(".p-quick button .p-quick-n").all_inner_texts()   # the objects carrying each, from the data
    k = lambda key, n: sum(1 for r in records().values() if r[key] == n)
    assert counts == [f"{n:,} object{'s' if n != 1 else ''}" for n in [len(stations())]
                      + [k("satellite_constellation_name", n) for n in top("satellite_constellation_name")]
                      + [k("primary_satellite_system_name", n) for n in top("primary_satellite_system_name")]]
    expect(page.locator("#p-f-quick-stations")).to_have_attribute("aria-pressed", "true")
    assert "p-quick-btn" in page.locator("#p-f-quick-stations").get_attribute("class")
    # a constellation: the tracker's starting filters with it, as a tracker link to it opens
    star_name = top("satellite_constellation_name")[0]
    page.locator(f"#p-f-quick-c-{star_name}").click()
    expect(page.locator(f"#p-f-quick-c-{star_name}")).to_have_attribute("aria-pressed", "true")
    expect_count(dict(PANEL, constellation=[star_name]))
    gnss = top("primary_satellite_system_name")[0]
    page.locator(f"#p-f-quick-s-{gnss}").click()
    expect_count(dict(PANEL, system=[gnss], systemprimary=True))
    page.locator(f"#p-f-x-system-{gnss}").click()
    page.locator("#p-f-systemprimary").uncheck()
    # from there, the tracker's own filters, labels and choices
    c = dict(PANEL)
    expect_count(c)
    assert [b.inner_text() for b in page.locator("#p-f-types button").all()] == ["Payloads", "Rocket bodies", "Debris"]
    assert [b.inner_text() for b in page.locator("#p-f-status button").all()] == ["Active", "Inactive", "All"]
    assert [b.inner_text() for b in page.locator("#p-f-orbit button").all()] == ["LEO", "MEO", "GSO", "GEO", "VHEO"]
    for name in ("Constellation", "Satellite systems", "Owner", "Launch vehicle", "Purpose"):
        expect(page.locator(".p-more-row .p-lbl", has_text=name)).to_have_count(1)
    # Space junk mode, as the tracker: rocket bodies and debris added, every status; off again restores both
    page.locator("#p-f-junk").check()
    expect(page.locator("#p-f-status-All")).to_have_attribute("aria-pressed", "true")
    c.update(types=["PAYLOAD", "ROCKET BODY", "DEBRIS"], status="All")
    expect_count(c)
    page.locator("#p-f-junk").uncheck()
    expect(page.locator("#p-f-status-Active")).to_have_attribute("aria-pressed", "true")
    c.update(types=["PAYLOAD"], status="Active")
    expect_count(c)
    page.locator("#p-f-orbit-LEO").click()
    c.update(orbit=["MEO", "GSO", "GEO", "VHEO"])
    expect_count(c)
    page.locator("#p-f-owner").select_option("United States")
    c.update(owner=["United States"])
    expect_count(c)
    page.locator("#p-f-system").select_option("GPS")
    c.update(system=["GPS"])
    expect_count(c)
    page.locator("#p-f-systemprimary").check()
    c.update(systemprimary=True)
    expect_count(c)
    page.locator("#p-f-x-owner-United_States").click()
    c.update(owner=[])
    expect_count(c)
    page.locator("#p-f-yearFrom").select_option("2010")
    c.update(year=[2010, 2026])
    expect_count(c)
    page.locator("#p-filter-clear").click()   # Reset: back to the space stations
    expect(page.locator("#p-f-quick-stations")).to_have_attribute("aria-pressed", "true")
    expect_count(WIDE)
    page.locator("#p-filter-use").click()
    expect(page.locator("#p-title")).to_have_text("Filtered satellites tonight")
    expect(page.locator("#p-which-note")).to_have_text("Space stations")
    expect(page).to_have_url(f"{v.base}/passes?which=filter&stations=1&status=All&types=all")
    finished(v)
    assert set(v.state("S.tonight.raw.map((p) => p.satcat_id)")) <= set(stations())
    assert not v.state("S.tonight.visibleOnly")   # a filter lists every pass, visible or not (owner, 7 Dec 2026)
    expect(page.locator("#p-chip-visible")).to_have_attribute("aria-pressed", "true")   # starts on visible passes
    expect(page.locator("#p-chip-all")).to_be_visible()
    page.locator("#p-filter-change").click()
    expect(page.locator("#p-f-quick-stations")).to_have_attribute("aria-pressed", "true")
    page.locator("#p-filter-back").click()
    expect(page.locator("#p-title")).to_have_text("Filtered satellites tonight")
    assert v.errors == []


def test_the_published_sample_has_brightness_and_worth_looking_up_uses_it(visit):
    """The sample as the pipeline publishes it since D-084 (schema 5, real estimates from GCAT's size): the page
    finds brightness, and every Worth looking up pass is a station's or peaks at magnitude 4.0 or brighter."""
    v = visit(width=1366, height=900, flag=stations())
    page = v.open()
    v.use_time_zone()
    expect(page.locator("#p-title")).to_have_text("Worth looking up tonight")
    finished(v)
    assert v.state("S.meta.magnitudes") is True
    got = v.state("S.tonight.raw.filter((p) => p.visible).map((p) => [p.satcat_id, p.mag, p.station])")
    assert got and all(station or (mag is not None and mag <= 4.0) for _, mag, station in got), got
    assert {g[0] for g in got} & set(stations())
    assert v.errors == []


def test_worth_looking_up_adds_bright_objects_and_ranks_the_stations_first(visit):
    """With brightness estimates in the data (D-084; schema 5's field, added here to the sample in the browser):
    "Worth looking up" is the space stations (every pass: their estimate is far too faint), but not a small satellite
    of the same group that could never be seen (DUPLEX and KNACKSAT-2, found live 31 Dec 2026), plus every pass at least
    magnitude 4.0 at its highest visible point; "Brightest" puts the stations first, then the brightest. The
    estimate shows in words, with its figure in an open pass; a station has neither (D-150)."""
    bright, faint = star(), next(i for i in low_orbit_ids() if i != star() and i not in stations())

    def mags(doc):
        for r in doc["records"]:
            r["estimated_standard_magnitude"] = {bright: -3.0, faint: 12.0}.get(r["satcat_id"], 5.0 if r["satcat_id"] in stations() else None)
    v = visit(width=1366, height=900, flag=(*stations(), faint), edit=mags)   # `faint` is in the group too
    page = v.open()
    v.use_time_zone()
    expect(page.locator("#p-title")).to_have_text("Worth looking up tonight")
    finished(v)
    assert v.state("S.meta.magnitudes") is True
    assert page.locator("#p-which-line").inner_text().startswith("The space stations and the brightest objects")
    assert "GCAT (J. McDowell, planet4589.org)" in page.locator("#p-credits").inner_text()
    got = v.state("S.tonight.raw.map((p) => [p.satcat_id, p.visible, p.mag, p.vis ? p.vis.peak.t : null])")
    by = Counter(g[0] for g in got)
    assert set(by) <= set(stations()) | {bright} and faint not in by and by[bright] >= 1
    for sid, visible, mag, peak in got:
        if sid == bright:
            assert visible and abs(mag - reference.magnitude(records()[bright], *LONDON, peak, -3.0)) <= 0.1
            assert mag <= 4.0
    # with brightness estimates, Best is offered and is where Worth looking up starts (owner, 7 and 8 Dec 2026)
    expect(page.locator("#p-order-best")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#p-order-best")).to_have_text("Brightest")
    page.locator("#p-order-soon").click()
    expect(page.locator("#p-order-soon")).to_have_attribute("aria-pressed", "true")
    page.locator("#p-order-best").click()
    order = [c.locator(".p-what-1").inner_text().split(" +")[0] for c in page.locator(".p-pass").all()]
    station_names = {records()[i]["object_name"] for i in stations()}
    first_other = next((k for k, name in enumerate(order) if name not in station_names), len(order))
    assert all(name in station_names for name in order[:first_other]) and all(name not in station_names for name in order[first_other:])
    for card in page.locator(".p-pass").all():
        said = card.locator(".p-bright").inner_text()
        assert (said == "Brightness unknown") == (card.locator(".p-what-1").inner_text().split(" +")[0] in station_names), said
    assert page.locator(".p-why:visible").inner_text().startswith("Bright\tNot measured yet, so SatTrack can’t say.")
    page.locator(".p-pass", has_text=records()[bright]["object_name"]).first.locator(".p-pass-head").click()
    assert re.search(r"Estimated from its size \(magnitude −?\d+\.\d\)", page.locator(".p-why:visible").inner_text())
    assert v.errors == []


def test_a_link_carries_the_choice_by_mode_and_opening_it_restores_it(visit):
    """Owner, 7 Dec 2026: links by mode, never a long list ("Could this lead to ridiculously long links if they
    selected groups - e.g. starlink constellation"): up to 20 hand-picked satellites as ?sat=, a filter as the
    tracker's own link parameters, Worth looking up and All satellites as the mode. (The place is never in it:
    tests/e2e/test_passes.py and tests/app/test_passes.py.)"""
    v = visit(width=1366, height=900)
    page = v.page
    a, b = low_orbit_ids()[0], low_orbit_ids()[1]
    page.goto(f"{v.base}/passes?sat={a},{b}", wait_until="domcontentloaded")
    page.locator("#p-remember").check()   # so each link below opens straight on the passes
    v.use_time_zone()
    expect(page.locator("#p-title")).to_have_text("Your satellites tonight", timeout=TIMEOUT)
    expect(page.locator(f"#p-chosen-x-{a}")).to_be_visible()
    expect(page.locator(f"#p-chosen-x-{b}")).to_be_visible()
    page.goto(f"{v.base}/passes?which=all", wait_until="domcontentloaded")
    expect(page.locator("#p-title")).to_have_text("All satellites tonight", timeout=TIMEOUT)
    # a tracker-style filter link: only offered values count, unknown ones are ignored
    page.goto(f"{v.base}/passes?which=filter&constellation=Starlink&constellation=Nowhere&status=All&types=all&orbit=HEO&orbit=LEO",
              wait_until="domcontentloaded")
    expect(page.locator("#p-title")).to_have_text("Filtered satellites tonight", timeout=TIMEOUT)
    assert v.state("[S.filterSpec.constellation, S.filterSpec.status, S.filterSpec.types.length, S.filterSpec.orbit, S.filterSpec.stations]") == [
        ["Starlink"], "All", 3, ["LEO", "VHEO"], False]
    expect(page.locator("#p-which-note")).to_have_text("Payloads and Rocket bodies and Debris · LEO or VHEO · Starlink")
    expect(page).to_have_url(f"{v.base}/passes?which=filter&constellation=Starlink&orbit=LEO&orbit=VHEO&status=All&types=all")
    # more than 20 satellites: just the mode; such a link opens the list to choose again
    ids = list(records())[:21]
    page.evaluate("""async (ids) => { const cfg = JSON.parse(document.getElementById("page-passes").dataset.config);
      (await import(cfg.module)).internals.setChosen(ids); }""", ids)
    expect(page).to_have_url(f"{v.base}/passes?which=chosen")
    page.goto(f"{v.base}/passes?which=chosen", wait_until="domcontentloaded")
    expect(page.locator("#p-title")).to_have_text("Which satellite?", timeout=TIMEOUT)
    page.goto(f"{v.base}/passes?sat={','.join(map(str, ids))}", wait_until="domcontentloaded")   # too many: ignored
    expect(page.locator("#p-title")).to_have_text("Worth looking up tonight", timeout=TIMEOUT)
    assert v.errors == []


RECTS = """(sel) => [...document.querySelectorAll(sel)].map((e) => { const r = e.getBoundingClientRect();
  return [r.left, r.width, r.height]; })"""


@pytest.mark.parametrize("width", [390, 1366])
def test_quick_picks_keep_their_column_width(visit, width):
    """Owner, 7 Dec 2026: "galileo is stretched across the bottom". The quick picks sit in fixed columns (three on a
    phone): every button is one column wide, the last ones included, at least 64 px tall, the name at the body size (15 px since the look refresh) in bold. Measured
    in one step once the page has settled (88dffde)."""
    v = visit(width=width, height=900, flag=stations())
    page = v.open()
    v.use_time_zone()
    which(page, "filter")
    expect(page.locator(".p-quick button")).not_to_have_count(0, timeout=TIMEOUT)
    v.wait("window.sattrackPasses.ready && window.sattrackPasses.draftCount !== null")
    grid = page.evaluate(RECTS, "#p-filter .p-quick")[0]
    cols = page.evaluate("getComputedStyle(document.querySelector('#p-filter .p-quick')).gridTemplateColumns.split(' ').length")
    if width < 600:
        assert cols == 3
    boxes = page.evaluate(RECTS, "#p-filter .p-quick button")
    column = (grid[1] - 6 * (cols - 1)) / cols
    for left, w, h in boxes:
        assert abs(w - column) <= 1, (w, column)   # never wider than its column
        assert h >= 64
    # the name at the app's body size, bold: 16 px until the look refresh's type scale (D-090) made the body 15 px
    name = page.evaluate("(() => { const s = getComputedStyle(document.querySelector('.p-quick-name')); return [s.fontSize, s.fontWeight]; })()")
    body = page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--st-fs-md').trim()")
    assert name == [body, "600"] and int(body.rstrip("px")) >= 15, (name, body)
    assert v.errors == []
