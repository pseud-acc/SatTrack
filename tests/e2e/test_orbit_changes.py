"""Events > Orbit changes in the browser (design rounds 23-24: M2 trails, S1 shells, G2 recency grouping).

The pages exist only with SATTRACK_ORBIT_CHANGES=1, so this module starts its own server with the flag on, serving the
committed sample (tests/app_data/history: 7 satellites' frozen files and 4 recent manoeuvres, as of 30 Nov 2026).

No dead controls: every filter in the drawer changes the band's count as worked out here from the sample file; a
filter shows as a chip that can be removed; Clear all restores the defaults; Colour by changes the key; a row opens
the card and the card's close button closes it; Group by changes the sections; each section folds and "Open or close
all" folds them all. Orbit history: the address opens a satellite, the span buttons and Group by change what is shown,
search finds a sample satellite and opens it, an object with no history says so. Expected figures come from the
sample file read here, never from the page.
"""
import gzip
import json
import math
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import brotli
import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR
from conftest import _record

TIMEOUT = 20_000
GLOBE_TIMEOUT = 60_000


@pytest.fixture(scope="module")
def recent():
    d = json.loads(gzip.decompress((APP_DATA_DIR / "history" / "recent_manoeuvres.json.gz").read_bytes()))
    now = datetime.fromisoformat(d["generated_at"].replace("Z", "+00:00"))
    for r in d["records"]:
        r["age"] = now - datetime.fromisoformat(r["window_end"].replace("Z", "+00:00"))
    return d


def within(recs, days):
    return [r for r in recs if r["age"] <= timedelta(days=days)]


def count(page):
    return int(page.locator(".x-cp-total").inner_text().replace(",", ""))


def open_recent(page, url):
    page.goto(url + "/events/orbit-changes", wait_until="domcontentloaded")
    expect(page.locator(".x-ptitle")).to_have_text("Orbit changes", timeout=TIMEOUT)
    page.wait_for_function("() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.ready", timeout=TIMEOUT)


def test_recent_manoeuvres_load_with_the_globe_and_the_menu(page, orbit_url, recent):
    open_recent(page, orbit_url)
    assert count(page) == len(within(recent["records"], 7))          # opens on the last 7 days
    page.wait_for_function("() => window.sattrackOrbitChanges.globeReady || window.sattrackOrbitChanges.globeError", timeout=GLOBE_TIMEOUT)
    assert page.evaluate("window.sattrackOrbitChanges.globeError") is None
    assert page.evaluate("window.sattrackOrbitChanges.trails") >= 1
    expect(page.locator('.x-oc-tab[aria-selected="true"]')).to_have_text("Recent manoeuvres")
    # the Events label opens the Events page, whose Orbit changes card leads here (D-121: no menu)
    page.locator("#nav-events").click()
    expect(page.locator('#events-cards a[href="/events/orbit-changes"]').first).to_be_visible()
    assert not page.errors, page.errors


def test_every_filter_changes_the_count_and_shows_a_chip(page, orbit_url, recent):
    recs = recent["records"]
    open_recent(page, orbit_url)
    rail = page.locator("#oc-ev .x-cp-railbtn")
    rail.click()
    expect(page.locator("#oc-drawer")).to_be_visible()
    # When: each choice gives the records within that many days
    for k, days in (("d30", 30), ("d1", 1), ("d7", 7)):
        page.locator(f'#oc-drawer fieldset[data-g="when"] input[data-k="{k}"]').check()
        assert count(page) == len(within(recs, days)), k
    page.locator('#oc-drawer fieldset[data-g="when"] input[data-k="d30"]').check()
    month = within(recs, 30)
    # How much: unticking a bucket drops its records and adds a chip; the chip's ✕ restores
    buckets = {"m1": lambda a: a < 1, "m2": lambda a: 1 <= a < 10, "m3": lambda a: 10 <= a < 100, "m4": lambda a: a >= 100}
    for k, f in buckets.items():
        page.locator(f'#oc-drawer fieldset[data-g="mag"] input[data-k="{k}"]').uncheck()
        assert count(page) == len([r for r in month if not f(abs(r["height_change_km"]))]), k
        page.locator(f'#oc-drawer fieldset[data-g="mag"] input[data-k="{k}"]').check()
    page.locator('#oc-drawer fieldset[data-g="mag"] input[data-k="m2"]').uncheck()
    chip = page.locator(".x-cp-chip", has_text="Change:")
    expect(chip).to_have_count(1)
    chip.locator(".x-cp-chipx").click()
    assert count(page) == len(month)
    # Show: unticking the SpaceX group drops its records
    spacex = page.locator('#oc-drawer fieldset[data-g="show"] input[data-k="SpaceX"]')
    spacex.uncheck()
    assert count(page) == len([r for r in month if r["operator_group_name"] != "SpaceX"])
    # Clear all: back to the defaults (last 7 days, everything shown)
    page.locator(".x-cp-clear").click()
    assert count(page) == len(within(recs, 7))
    # Colour by: the key's groups follow the choice
    page.locator('#oc-drawer fieldset[data-g="scheme"] input[data-k="band"]').check()
    expect(page.locator(".x-oc-key")).to_contain_text("Below 650 km")   # plain words for the bands (owner, 19 Dec 2026)
    page.locator('#oc-drawer fieldset[data-g="scheme"] input[data-k="op"]').check()
    expect(page.locator(".x-oc-key")).to_contain_text("SpaceX")
    # the drawer's close button, and Escape
    page.locator('#oc-drawer [aria-label="Close the filter"]').click()
    expect(page.locator("#oc-drawer")).to_be_hidden()
    rail.click()
    page.keyboard.press("Escape")
    expect(page.locator("#oc-drawer")).to_be_hidden()
    assert not page.errors, page.errors


def test_a_row_opens_the_card_and_the_card_links_on(page, orbit_url, recent):
    open_recent(page, orbit_url)
    first = sorted(within(recent["records"], 7), key=lambda r: r["age"])[0]
    page.locator(".x-oc-table .x-cp-rowbtn").first.click()
    card = page.locator(".x-oc-card")
    expect(card).to_be_visible()
    expect(card.locator(".x-oc-cname")).to_contain_text(first["object_name"])
    expect(card.locator(f'a[href="/events/orbit-history/{first["satcat_id"]}"]')).to_have_text("See its whole orbit history →")
    expect(card.locator(f'a[href="/sat_visualisation#v=1&sat={first["satcat_id"]}"]')).to_be_visible()
    expect(card.locator(".x-oc-shells")).to_be_visible()
    expect(card.locator(".x-oc-chart")).to_be_visible(timeout=TIMEOUT)   # its height over the past year
    card.locator('[aria-label="Close the card"]').click()
    expect(card).to_be_hidden()
    assert not page.errors, page.errors


def test_group_by_and_folding(page, orbit_url, recent):
    open_recent(page, orbit_url)
    page.evaluate("localStorage.clear()")
    table = page.locator(".x-oc-table")
    expect(table.locator('.x-oc-seg button[data-g="recent"]')).to_have_attribute("aria-pressed", "true")   # G2: by recency
    expect(table.locator(".x-oc-fold h3").first).to_have_text("Last 24 hours")
    table.locator('.x-oc-seg button[data-g="op"]').click()
    expect(table.locator(".x-oc-fold h3", has_text="SpaceX")).to_have_count(1)
    table.locator('.x-oc-seg button[data-g="recent"]').click()
    sec = table.locator(".x-oc-tsec").nth(1)
    fold = sec.locator(".x-oc-fold")
    expect(fold).to_have_attribute("aria-expanded", "true")
    fold.click()
    expect(fold).to_have_attribute("aria-expanded", "false")
    fold.click()
    expect(fold).to_have_attribute("aria-expanded", "true")
    table.locator(".x-oc-all").click()
    expect(table.locator('.x-oc-fold[aria-expanded="true"]')).to_have_count(0)
    table.locator(".x-oc-all").click()
    expect(table.locator('.x-oc-fold[aria-expanded="false"]')).to_have_count(0)
    assert not page.errors, page.errors


def test_orbit_history_by_address_spans_grouping_and_search(page, orbit_url, recent):
    sid = recent["records"][0]["satcat_id"]
    page.goto(orbit_url + f"/events/orbit-history/{sid}", wait_until="domcontentloaded")
    page.wait_for_function(f"() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.loaded === {sid}", timeout=TIMEOUT)
    expect(page.locator('.x-oc-tab[aria-selected="true"]')).to_have_text("Orbit history")
    expect(page.locator(".x-oc-hhead h2")).to_contain_text(recent["records"][0]["object_name"])
    # the span buttons each redraw the chart and show which is on
    for s in ("year", "five", "life"):
        b = page.locator(f'.x-oc-hsec .x-oc-seg button[data-s="{s}"]')
        b.click()
        expect(b).to_have_attribute("aria-pressed", "true")
        expect(page.locator(".x-oc-hchart svg")).to_have_count(1)
    # Group by: how much
    page.locator('.x-oc-mlist .x-oc-seg button[data-g="size"]').click()
    expect(page.locator(".x-oc-mlist .x-oc-fold h3").first).to_have_text("100 km or more")
    expect(page.locator(".x-oc-shells")).to_be_visible()
    # search: a sample satellite by name opens it and the address follows
    other = next(r for r in recent["records"] if r["satcat_id"] != sid)
    page.locator(".x-oc-q").fill(other["object_name"])
    page.locator(f'.x-oc-hits .x-oc-pick[data-id="{other["satcat_id"]}"]').click()
    page.wait_for_function(f"() => window.sattrackOrbitChanges.loaded === {other['satcat_id']}", timeout=TIMEOUT)
    assert page.url.endswith(f"/events/orbit-history/{other['satcat_id']}")
    assert not page.errors, page.errors


def test_an_object_without_history_says_so(page, orbit_url):
    page.goto(orbit_url + "/events/orbit-history/5", wait_until="domcontentloaded")
    expect(page.locator(".x-oc-empty")).to_contain_text("No orbit history", timeout=TIMEOUT)


def test_the_close_pass_card_links_to_orbit_history(page, orbit_url):
    page.goto(orbit_url + "/events/close-passes", wait_until="domcontentloaded")
    page.wait_for_function("() => window.sattrackClosePasses && window.sattrackClosePasses.ready", timeout=TIMEOUT)
    page.locator(".x-cp-rowbtn").first.click()
    links = page.locator(".x-cp-card a.x-cp-ohist")
    expect(links.first).to_be_visible()
    href = links.first.get_attribute("href")
    assert href.startswith("/events/orbit-history/") and href.split("/")[-1].isdigit()


# Owner, 18 Dec 2026: no label in the shells picture may overlap another label or any line, and (19 Dec 2026) none may
# be cut off. Measured in the page: every text box against every other, against points along every drawn path (widened
# by half its stroke; the lines' unseen hover targets, .x-oc-hit, are not drawn), and against the picture's edges.
LABELS_CLEAR = """(sel) => {
  const out = [];
  for (const svg of document.querySelectorAll(sel)) {
    const texts = [...svg.querySelectorAll('text')].map((t) => ({ t: t.textContent, b: t.getBBox() }));
    const vb = svg.viewBox.baseVal;
    for (const { t, b } of texts) if (b.x < vb.x - 0.5 || b.y < vb.y - 0.5 || b.x + b.width > vb.x + vb.width + 0.5 || b.y + b.height > vb.y + vb.height + 0.5) out.push(`${t} cut off`);
    const hit = (a, b) => !(a.x + a.width < b.x || b.x + b.width < a.x || a.y + a.height < b.y || b.y + b.height < a.y);
    for (let i = 0; i < texts.length; i++) for (let j = i + 1; j < texts.length; j++)
      if (hit(texts[i].b, texts[j].b)) out.push(`${texts[i].t} / ${texts[j].t}`);
    for (const p of svg.querySelectorAll('path:not(.x-oc-earth):not(.x-oc-hit)')) {
      const len = p.getTotalLength(), w = parseFloat(getComputedStyle(p).strokeWidth) || 1;
      for (let k = 0; k <= 60; k++) { const q = p.getPointAtLength(len * k / 60);
        for (const { t, b } of texts) if (q.x > b.x - w / 2 && q.x < b.x + b.width + w / 2 && q.y > b.y - w / 2 && q.y < b.y + b.height + w / 2) out.push(`${t} / ${p.getAttribute('class')}`); }
    }
  }
  return [...new Set(out)];
}"""


# Owner, 19 Dec 2026 ("clicking through shows weird captions"): the scale takes one even step with every line labelled
# on the right; the satellite's height sits next to its dot; every busy-height line drawn is named beyond its left
# end and lies wholly inside the range; the shells take most of the width (owner: "closer to 2/3"). Read from the drawing; checked in check_shells below.
SHELL_FACTS = """(sel) => {
  const svg = document.querySelector(sel), vb = svg.viewBox.baseVal, dot = svg.querySelector('.x-oc-satdot');
  const dx = +dot.getAttribute('cx'), dy = +dot.getAttribute('cy'), sat = svg.querySelector('text.x-oc-satt');
  const near = (b) => Math.hypot(Math.max(b.x - dx, 0, dx - b.x - b.width), Math.max(b.y - dy, 0, dy - b.y - b.height));
  const box = (t) => { const b = t.getBBox(); return { x: b.x, y: b.y, w: b.width, h: b.height }; };
  return { lo: +svg.dataset.lo, hi: +svg.dataset.hi, h: +dot.dataset.h, mid: vb.x + vb.width / 2,
    grid: [...svg.querySelectorAll('path.x-oc-grid')].map((p) => +p.dataset.km),
    labels: [...svg.querySelectorAll('text.x-oc-gridt[data-km]')].map((t) => ({ km: +t.dataset.km, text: t.textContent, ...box(t) })),
    sat: sat ? { text: sat.textContent, dist: near(sat.getBBox()) } : null,
    refs: [...svg.querySelectorAll('path.x-oc-ref')].map((p) => ({ name: p.dataset.name, v: +p.dataset.v, x: +p.dataset.x0, y: +p.dataset.y0 })),
    names: [...svg.querySelectorAll('text.x-oc-reft')].map((t) => ({ names: t.dataset.names.split('|'), text: t.textContent, ...box(t) })),
    hits: [...svg.querySelectorAll('.x-oc-hit')].length,
    span: Math.max(...[...svg.querySelectorAll('.x-oc-hit, path.x-oc-grid')].map((p) => p.getBBox().width)) / vb.width };   // the widest shell
}"""


def check_shells(page, sel, where):
    f = page.evaluate(SHELL_FACTS, sel)
    f["fixed"] = sorted((round(n["x"], 2), round(n["y"], 2), n["text"]) for n in f["names"])   # the busy heights' names
    g = sorted(f["grid"])
    assert len(g) >= 2, (where, f)
    step = g[1] - g[0]
    assert all(abs((b - a) - step) < 1e-6 for a, b in zip(g, g[1:])), (where, g)                  # one even step
    assert g[0] - step < f["lo"] <= g[0] and g[-1] <= f["hi"] < g[-1] + step + 1e-6, (where, g, f["lo"], f["hi"])   # none missing
    assert sorted(lab["km"] for lab in f["labels"]) == g, (where, f["labels"])                    # every line labelled
    assert all(lab["text"] == f"{n0(lab['km'])} km" and lab["x"] > f["mid"] for lab in f["labels"]), (where, f["labels"])   # on the right
    assert f["sat"] and f["sat"]["text"] == f"{n0(f['h'])} km" and f["sat"]["dist"] <= 12, (where, f["sat"])   # next to its dot
    for ref in f["refs"]:
        assert f["lo"] <= ref["v"] - 1.5 and ref["v"] + 1.5 <= f["hi"], (where, ref)            # no part-drawn band
        lab = [n for n in f["names"] if ref["name"] in n["names"]]
        assert len(lab) == 1, (where, ref, f["names"])
        n = lab[0]
        assert abs(n["x"] + n["w"] - ref["x"]) <= 10 and abs(n["y"] + n["h"] / 2 - ref["y"]) <= 12, (where, ref, n)   # at its left end
    assert f["hits"] == len(f["refs"]) + 1, (where, f["hits"])                                    # each drawn line has a target
    assert f["span"] >= 0.6, (where, f["span"])                                                  # the shells fill the width
    return f


def sample_ids():
    return sorted(int(p.name.split(".")[0]) for p in (APP_DATA_DIR / "history" / "frozen").iterdir() if p.name.split(".")[0].isdigit())


# Sizes (D-145): this page's layout changes at 420 px and 900 px only (08_explore_orbit_changes.css), and the bar's phone
# rules start below 360 px, so 390 and 360 are laid out alike: the narrower one is kept (31 Dec 2026; was 390 and 360).
@pytest.mark.parametrize("width", [360])
def test_shells_labels_never_overlap(page, orbit_url, width, objs):
    """At Now, at the slider's start and at every stop, in every span: no label overlaps or is cut off, the scale is
    even and whole, the satellite's label sits by its dot, and the busy heights' names never move. On a phone the
    panels stack; at 1366 px (side by side) the same checks run in test_where_it_flies_at_every_stop_on_a_laptop's walk."""
    page.set_viewport_size({"width": width, "height": 900})
    with_iss(page, objs)
    seen = 0
    heights = {}   # owner, 19 Dec 2026: both panels keep one height at each width, whatever the satellite, span or day

    def measure(where):
        a, b = page.locator(".x-oc-hsec-chart").bounding_box(), page.locator(".x-oc-hsec-shells").bounding_box()
        heights[where] = (round(a["height"], 1), round(b["height"], 1))
    for sid in sample_ids():
        page.goto(orbit_url + f"/events/orbit-history/{sid}", wait_until="domcontentloaded")
        page.wait_for_function(f"() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.loaded === {sid}", timeout=TIMEOUT)
        expect(page.locator(".x-oc-flies")).to_contain_text("Flies at")
        for span in ("life", "five", "year"):
            page.locator(f'.x-oc-hsec .x-oc-seg button[data-s="{span}"]').click()
            assert page.evaluate(LABELS_CLEAR, ".x-oc-hsec-shells .x-oc-shells") == [], (sid, span, "now")
            fixed = check_shells(page, ".x-oc-hsec-shells .x-oc-shells", (sid, span, "now"))["fixed"]   # stays put (owner, 19 Dec 2026)
            measure((sid, span, "now"))
            page.locator(".x-oc-slin").focus()
            page.keyboard.press("Home")
            assert page.evaluate(LABELS_CLEAR, ".x-oc-hsec-shells .x-oc-shells") == [], (sid, span, "start")
            assert check_shells(page, ".x-oc-hsec-shells .x-oc-shells", (sid, span, "start"))["fixed"] == fixed, (sid, span, "start")
            measure((sid, span, "start"))
            nxt = page.locator('.x-oc-slbtn[aria-label="Next stop"]')
            while nxt.count() and nxt.is_enabled():
                nxt.click()
                where = (sid, span, page.locator(".x-oc-slr1").inner_text())
                assert page.evaluate(LABELS_CLEAR, ".x-oc-hsec-shells .x-oc-shells") == [], where
                assert check_shells(page, ".x-oc-hsec-shells .x-oc-shells", where)["fixed"] == fixed, where
                measure(where)
                seen += 1
    assert seen > 0                                                                # the sample has stops to check
    assert len({v[0] for v in heights.values()}) == 1 and len({v[1] for v in heights.values()}) == 1, sorted(set(heights.values()))
    assert not page.errors, page.errors


@pytest.mark.parametrize("width", [1366, 390])
def test_opening_a_history_lands_on_it(page, orbit_url, recent, width):
    """From a manoeuvre card's link, and from a suggestion, the history's heading is on screen without scrolling."""
    page.set_viewport_size({"width": width, "height": 800 if width > 600 else 844})
    open_recent(page, orbit_url)
    first = sorted(within(recent["records"], 7), key=lambda r: r["age"])[0]
    page.locator(".x-oc-table .x-cp-rowbtn").first.click()
    expect(page.locator(".x-oc-card .x-oc-shells")).to_be_visible()
    assert page.evaluate(LABELS_CLEAR, ".x-oc-card .x-oc-shells") == []
    assert not page.errors, page.errors
    page.locator(f'.x-oc-card a[href="/events/orbit-history/{first["satcat_id"]}"]').click()
    page.wait_for_function(f"() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.loaded === {first['satcat_id']}", timeout=TIMEOUT)
    expect(page.locator(".x-oc-hhead h2")).to_be_in_viewport()
    # a suggestion chip opens its satellite (or says it has no history) and lands on it too
    chips = page.locator(".x-oc-sugg .x-oc-chip")
    assert 1 <= chips.count() <= 5
    for i in range(chips.count()):
        cid = int(chips.nth(i).get_attribute("data-id"))
        chips.nth(i).click()
        page.wait_for_function(f"() => window.sattrackOrbitChanges.selected === {cid}", timeout=TIMEOUT)
        expect(page.locator(".x-oc-hhead h2, .x-oc-empty").first).to_be_in_viewport(timeout=TIMEOUT)
    # leaving the globe page cancels its unfinished globe requests (tiles, workers, sky): conftest.watch_requests skips
    # those cancellations; anything else is a real error
    assert not page.errors, page.errors


def test_browse_more_opens_the_short_lists(page, orbit_url, recent):
    page.goto(orbit_url + "/events/orbit-history", wait_until="domcontentloaded")
    page.wait_for_function("() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.ready", timeout=TIMEOUT)
    # About states the lowest band's measured figures from the file (owner, 18 Dec 2026: k = 200 kept, rate stated)
    low = next(b for b in recent["bands"] if b["orbit_class"] == "LEO < 650 km")
    page.locator("#oc-about summary").first.click()
    expect(page.locator(".x-oc-lowband")).to_contain_text(
        f"about {low['false_per_object_year']} false alarms per satellite per year, and {round(low['precision'] * 100)}%")
    lists = page.locator(".x-oc-more .x-oc-blist")
    expect(lists.first).to_be_hidden()
    page.locator(".x-oc-more summary").click()
    expect(lists.first).to_be_visible()
    for i in range(lists.count()):
        assert 1 <= lists.nth(i).locator(".x-oc-pick").count() <= 5
    b = lists.first.locator(".x-oc-pick").first
    sid = int(b.get_attribute("data-id"))
    b.click()
    page.wait_for_function(f"() => window.sattrackOrbitChanges.selected === {sid}", timeout=TIMEOUT)
    assert not page.errors, page.errors


def test_the_chart_and_where_it_flies_panels_share_a_height(page, orbit_url, recent):
    """Owner, 19 Dec 2026: on a laptop the height chart and "Where it flies" sit side by side at the same height."""
    page.set_viewport_size({"width": 1366, "height": 900})
    sid = recent["records"][0]["satcat_id"]
    page.goto(orbit_url + f"/events/orbit-history/{sid}", wait_until="domcontentloaded")
    page.wait_for_function(f"() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.loaded === {sid}", timeout=TIMEOUT)
    def same():
        a = page.locator(".x-oc-hsec-chart").bounding_box()
        b = page.locator(".x-oc-hsec-shells").bounding_box()
        assert abs(a["y"] - b["y"]) < 1 and abs(a["height"] - b["height"]) < 1, (a, b)
        # and neither has empty space at its foot (owner, 19 Dec 2026): its last item ends at its padding
        slack = page.evaluate(SLACK)
        assert all(s < 4 for s in slack), slack
    same()
    # and still when the slider moves, a manoeuvre is stepped to, or the span changes
    page.locator(".x-oc-hsec-shells .x-oc-slin").focus()
    page.keyboard.press("Home")
    same()
    prev = page.locator('.x-oc-hsec-shells .x-oc-slbtn[aria-label="Previous stop"]')
    page.keyboard.press("End")
    if prev.count() and prev.is_enabled():
        prev.click()
        same()
    for s in ("year", "five"):
        page.locator(f'.x-oc-hsec .x-oc-seg button[data-s="{s}"]').click()
        same()
    assert not page.errors, page.errors


SLACK = """() => ['.x-oc-hsec-chart', '.x-oc-hsec-shells'].map((q) => { const sec = document.querySelector(q), cs = getComputedStyle(sec);
  return sec.getBoundingClientRect().bottom - parseFloat(cs.paddingBottom) - parseFloat(cs.borderBottomWidth) - sec.lastElementChild.getBoundingClientRect().bottom; })"""


TICKS = """(sel) => [...document.querySelectorAll(sel + ' text.x-oc-gridt')].map((t) => t.textContent)"""


def test_height_charts_say_km_and_full_years(page, orbit_url, recent):
    """Owner, 19 Dec 2026: the height axes carry km, month labels carry the whole year ("Dec 2025", not "Dec 25"),
    and "How sure" names the band in plain words."""
    open_recent(page, orbit_url)
    page.locator(".x-oc-table .x-cp-rowbtn").first.click()
    expect(page.locator(".x-oc-card .x-oc-chart")).to_be_visible(timeout=TIMEOUT)
    ticks = page.evaluate(TICKS, ".x-oc-card .x-oc-chart")
    heights = [t for t in ticks if t.endswith(" km")]
    months = [t for t in ticks if not t.endswith(" km")]
    assert heights and all(re.fullmatch(r"[\d,]+ km", t) for t in heights), ticks
    assert months and all(re.fullmatch(r"[A-Z][a-z]{2} \d{4}", t) for t in months), ticks
    conf = page.locator(".x-oc-card .x-oc-conf").inner_text()
    assert conf.startswith("How sure: for satellites ") and "LEO" not in conf and " band " not in conf, conf
    # the Orbit history tab's charts too, on every span
    assert not page.errors, page.errors
    sid = recent["records"][0]["satcat_id"]
    page.goto(orbit_url + f"/events/orbit-history/{sid}", wait_until="domcontentloaded")
    page.wait_for_function(f"() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.loaded === {sid}", timeout=TIMEOUT)
    for s in ("life", "five", "year"):
        page.locator(f'.x-oc-hsec .x-oc-seg button[data-s="{s}"]').click()
        ticks = page.evaluate(TICKS, ".x-oc-hchart")
        assert [t for t in ticks if t.endswith(" km")], (s, ticks)
        assert all(t.endswith(" km") or re.fullmatch(r"(\d{4}|[A-Z][a-z]{2} \d{4})", t) for t in ticks), (s, ticks)
    # leaving the globe page cancels its unfinished globe requests: conftest.watch_requests skips those; anything else
    # is a real error
    assert not page.errors, page.errors


# Owner, 19 Dec 2026: the title sits just above the plot; the line stays between the bottom and top ticks and inside
# the plot's width; the biggest (merged) change is always labelled. Measured in the page on each height chart.
CHART_FACTS = """(sel) => [...document.querySelectorAll(sel)].map((svg) => {
  const grid = [...svg.querySelectorAll('line.x-oc-grid')].map((l) => +l.getAttribute('y1'));
  const xs = [...svg.querySelectorAll('line.x-oc-grid')].map((l) => [+l.getAttribute('x1'), +l.getAttribute('x2')])[0];
  const path = svg.querySelector('path.x-oc-line'), len = path.getTotalLength(), out = [];
  for (let k = 0; k <= 200; k++) { const p = path.getPointAtLength(len * k / 200); out.push([p.x, p.y]); }
  const steps = [...svg.querySelectorAll('line.x-oc-step')].map((l) => ({ km: Math.abs(+l.dataset.km), big: !l.classList.contains('x-oc-step2') }));
  const scale = svg.getBoundingClientRect().height / svg.viewBox.baseVal.height;
  return { top: Math.min(...grid), bottom: Math.max(...grid), x0: xs[0], x1: xs[1], pts: out, steps, scale,
           svgTop: svg.getBoundingClientRect().top };
})"""


def check_chart(facts):
    for f in facts:
        assert all(f["top"] - 0.5 <= y <= f["bottom"] + 0.5 for _, y in f["pts"]), "the line leaves the height range"
        assert all(f["x0"] - 0.5 <= x <= f["x1"] + 0.5 for x, _ in f["pts"]), "the line leaves the plot"
        if f["steps"]:
            assert max(f["steps"], key=lambda s: s["km"])["big"], f["steps"]


@pytest.mark.parametrize("width", [1366, 360])   # one each side of 900 px; 390 is laid out as 360 (D-145, 31 Dec 2026)
def test_height_charts_fit_their_data_and_label_the_biggest_change(page, orbit_url, recent, width):
    page.set_viewport_size({"width": width, "height": 900})
    open_recent(page, orbit_url)
    page.locator(".x-oc-table .x-cp-rowbtn").first.click()
    expect(page.locator(".x-oc-card .x-oc-chart")).to_be_visible(timeout=TIMEOUT)
    facts = page.evaluate(CHART_FACTS, ".x-oc-card .x-oc-chart")
    check_chart(facts)
    title = page.locator(".x-oc-card .x-oc-clab").bounding_box()
    plot_top = facts[0]["svgTop"] + facts[0]["top"] * facts[0]["scale"]
    assert plot_top - (title["y"] + title["height"]) < 16, (title, plot_top)   # the title sits just above the plot
    assert not page.errors, page.errors
    for sid in sample_ids():
        page.goto(orbit_url + f"/events/orbit-history/{sid}", wait_until="domcontentloaded")
        page.wait_for_function(f"() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.loaded === {sid}", timeout=TIMEOUT)
        for s in ("life", "five", "year"):
            page.locator(f'.x-oc-hsec .x-oc-seg button[data-s="{s}"]').click()
            if page.locator(".x-oc-hchart path.x-oc-line").count():
                check_chart(page.evaluate(CHART_FACTS, ".x-oc-hchart svg"))
                head = page.locator(".x-oc-hsec-chart .x-oc-hsh").bounding_box()
                f = page.evaluate(CHART_FACTS, ".x-oc-hchart svg")[0]
                assert f["svgTop"] + f["top"] * f["scale"] - (head["y"] + head["height"]) < 24, (sid, s)
    assert not page.errors, page.errors


# ---- gradual climbs and descents (owner's pick, design round 3 "E", 19 Dec 2026; D-107) ------------------------------
# A faint amber band behind each gradual climb or descent on every height chart, with its detail in a tooltip on
# hover, tap or keyboard focus, and one muted hint line under the chart when it has any band. Expected stretches come
# from gradual_reference below: the design round's own Python (build3.py), independent of the page's JavaScript, and
# for the two satellites the owner looked at, from the figures the design round showed.

GRADUAL_CHECK = json.loads((Path(__file__).parent / "gradual_check.json").read_text(encoding="utf-8"))["satellites"]
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def gradual_reference(day, height):
    """The design round's rule, as build3.py wrote it: over a 3-point window ahead the height moves >= 0.5 km a day;
    such points <= 3 days apart join; keep a stretch of >= 5 days and >= 10 km net; same-direction stretches < 8 days
    apart merge. Returns (from, to, net km, days, ongoing)."""
    pairs = [(date.fromisoformat(d), v) for d, v in zip(day, height) if v is not None]
    days, h = [d for d, _ in pairs], [v for _, v in pairs]
    n, runs, cur = len(h), [], None
    for i in range(n):
        j = min(i + 3, n - 1); k = max(j - 3, 0); r = (h[j] - h[k]) / ((days[j] - days[k]).days or 1)
        if abs(r) >= 0.5:
            s = 1 if r > 0 else -1
            if cur and cur[2] == s and (days[i] - days[cur[1]]).days <= 3:
                cur[1] = i
            else:
                if cur:
                    runs.append(cur)
                cur = [i, i, s]
    if cur:
        runs.append(cur)
    out = []
    for a, b, _ in runs:
        b = min(b + 3, n - 1)
        if (days[b] - days[a]).days >= 5 and abs(h[b] - h[a]) >= 10:
            out.append([a, b])
    merged = []
    for a, b in out:
        if merged and (h[b] - h[a] > 0) == (h[merged[-1][1]] - h[merged[-1][0]] > 0) and (days[a] - days[merged[-1][1]]).days < 8:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(days[a].isoformat(), days[b].isoformat(), h[b] - h[a], (days[b] - days[a]).days, b == n - 1) for a, b in merged]


def gradual_words(s):
    """The tooltip's two lines for a stretch: "Climbed 37 km in 2 weeks" (days under 2 weeks; "Climbing: ... so far"
    when it runs to the last day) and "3 Sep to 18 Sep 2026"."""
    f, t, km, days, ongoing = s
    wk = round(days / 7)
    span = f"{wk} weeks" if wk >= 2 else f"{days} days"
    first = (f"{'Descending' if km < 0 else 'Climbing'}: {abs(km):.0f} km in {span} so far" if ongoing
             else f"{'Descended' if km < 0 else 'Climbed'} {abs(km):.0f} km in {span}")
    a, b = date.fromisoformat(f), date.fromisoformat(t)
    return first, f"{a.day} {MONTHS[a.month - 1]}{f' {a.year}' if a.year != b.year else ''} to {b.day} {MONTHS[b.month - 1]} {b.year}"


def sample_doc(sid):
    return json.loads(brotli.decompress((APP_DATA_DIR / "history" / "frozen" / f"{sid}.json.br").read_bytes()))


def expected_bands(doc, span, now):
    """The stretches a chart over `span` shows: those that end inside it (the page's span rule: the last 365 or 5 x 365
    days before the later of `now` and the last day, or the whole life)."""
    day = doc["days"]["day"]
    noon = lambda d: datetime.fromisoformat(d + "T12:00:00+00:00")
    end = max(now, noon(day[-1]))
    start = {"year": end - timedelta(days=365), "five": end - timedelta(days=5 * 365), "life": noon(day[0])}[span]
    return [s for s in gradual_reference(day, doc["days"]["mean_height_km"]) if noon(s[1]) >= start]


def open_history(page, url, sid):
    page.goto(url + f"/events/orbit-history/{sid}", wait_until="domcontentloaded")
    page.wait_for_function(f"() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.loaded === {sid}", timeout=TIMEOUT)


def test_the_gradual_rule_finds_the_design_rounds_stretches(page, orbit_url):
    """The shipped rule (window.sattrackOrbitChanges.gradualStretches, the page's own function) on the two satellites
    the owner looked at gives the stretches and words the design round showed."""
    page.goto(orbit_url + "/events/orbit-history", wait_until="domcontentloaded")
    page.wait_for_function("() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.ready", timeout=TIMEOUT)
    run = """([day, h]) => window.sattrackOrbitChanges.gradualStretches(day, h).map((s) =>
               [s.from, s.to, Math.round(s.km * 100) / 100, s.days, s.ongoing,
                window.sattrackOrbitChanges.gradualText(s), window.sattrackOrbitChanges.gradualWhen(s)])"""
    # STARLINK-3560 (NORAD 51859): fell about 69 km over 26 Jun-21 Jul 2026 with only two small steps detected
    sl = GRADUAL_CHECK["51859"]
    got = page.evaluate(run, [sl["day"], sl["mean_height_km"]])
    year = [g for g in got if g[1] >= "2025-11-30"]
    assert year == [["2026-06-26", "2026-07-21", -69.01, 25, False, "Descended 69 km in 4 weeks", "26 Jun to 21 Jul 2026"],
                    ["2026-11-18", "2026-11-30", -30.77, 12, True, "Descending: 31 km in 2 weeks so far", "18 Nov to 30 Nov 2026"]]
    # the past year on its own (as the design round cut it) gives the same two
    cut = [i for i, d in enumerate(sl["day"]) if d >= "2025-11-30"]
    assert page.evaluate(run, [[sl["day"][i] for i in cut], [sl["mean_height_km"][i] for i in cut]]) == year
    # QIANFAN-215 (NORAD 69814) since launch: four
    qf = GRADUAL_CHECK["69814"]
    assert page.evaluate(run, [qf["day"], qf["mean_height_km"]]) == [
        ["2026-07-31", "2026-08-06", 24.77, 6, False, "Climbed 25 km in 6 days", "31 Jul to 6 Aug 2026"],
        ["2026-09-03", "2026-09-18", 37.14, 15, False, "Climbed 37 km in 2 weeks", "3 Sep to 18 Sep 2026"],
        ["2026-09-20", "2026-09-25", -15.57, 5, False, "Descended 16 km in 5 days", "20 Sep to 25 Sep 2026"],
        ["2026-10-14", "2026-11-30", 128.66, 47, True, "Climbing: 129 km in 7 weeks so far", "14 Oct to 30 Nov 2026"]]
    # and the independent reference agrees, on these and on every sample satellite
    for sat in (sl, qf, *[sample_doc(sid)["days"] for sid in sample_ids()]):
        ref = [[f, t, round(km, 2), d, o, *gradual_words((f, t, km, d, o))] for f, t, km, d, o in gradual_reference(sat["day"], sat["mean_height_km"])]
        assert page.evaluate(run, [sat["day"], sat["mean_height_km"]]) == ref
    # days with no height are skipped; a stretch across new year names both years
    day = [(date(2025, 12, 20) + timedelta(days=i)).isoformat() for i in range(30)]
    h = [500.0] * 8 + [500.0 + 2 * i for i in range(1, 13)] + [524.0] * 10
    h[3] = None
    assert gradual_reference(day, h) == [("2025-12-25", "2026-01-10", 24.0, 16, False)]
    assert page.evaluate(run, [day, h]) == [["2025-12-25", "2026-01-10", 24, 16, False, "Climbed 24 km in 2 weeks", "25 Dec 2025 to 10 Jan 2026"]]
    assert not page.errors, page.errors


BAND_FACTS = """(sel) => { const w = document.querySelector(sel), svg = w.querySelector('svg.x-oc-chart');
  return { bands: [...svg.querySelectorAll('rect.x-oc-band')].map((r) => ({ label: r.getAttribute('aria-label'), tab: r.getAttribute('tabindex'),
             y: +r.getAttribute('y'), h: +r.getAttribute('height') })),
           grid: [...svg.querySelectorAll('line.x-oc-grid')].map((l) => +l.getAttribute('y1')),
           texts: [...svg.querySelectorAll('text')].map((t) => t.getAttribute('class')),
           kids: [...w.children].map((c) => c.className.baseVal ?? c.className), vb: svg.viewBox.baseVal.height,
           role: svg.getAttribute('role'), last: svg.lastElementChild.tagName }; }"""


@pytest.mark.parametrize("width", [1366, 360])   # one each side of 900 px; 390 is laid out as 360 (D-145, 31 Dec 2026)
def test_gradual_bands_on_every_chart_and_span(page, orbit_url, recent, width):
    """Each chart shows one band per gradual stretch inside its span, the full plot height, focusable and named, under
    the line and the steps; no text is added to the plot; the hint line shows only when there is a band.

    On the same loads (folded in 31 Dec 2026 from test_manoeuvres_show_their_size_and_height_after_only): until #202
    makes before/after agree with the step size, a history's list shows the size and the height after, never a
    'before → after' pair, and the shells view draws no 'before' line (owner, 19 Dec 2026)."""
    page.set_viewport_size({"width": width, "height": 900})
    now = datetime.fromisoformat(recent["generated_at"].replace("Z", "+00:00"))
    seen_bands = 0
    seen_items = 0
    for sid in sample_ids():
        doc = sample_doc(sid)
        open_history(page, orbit_url, sid)
        items = page.locator(".x-oc-evlist li")
        for i in range(items.count()):
            txt = items.nth(i).inner_text()
            assert "→" not in txt and " · after: " in txt and txt.rstrip().endswith(" km"), f"the list shows a before/after pair or no height after: {txt!r} ({sid})"
            seen_items += 1
        assert page.locator(".x-oc-shells .x-oc-before").count() == 0, f"the shells view draws a 'before' line ({sid})"
        for s in ("life", "five", "year"):
            page.locator(f'.x-oc-hsec .x-oc-seg button[data-s="{s}"]').click()
            if not page.locator(".x-oc-hchart path.x-oc-line").count():
                continue
            want = expected_bands(doc, s, now)
            f = page.evaluate(BAND_FACTS, ".x-oc-hchart .x-oc-chartwrap")
            assert [b["label"] for b in f["bands"]] == [", ".join(gradual_words(x)) for x in want], (sid, s)
            assert all(b["tab"] == "0" and abs(b["y"] - min(f["grid"])) < 0.5 and abs(b["y"] + b["h"] - max(f["grid"])) < 0.5
                       for b in f["bands"]), (sid, s)                              # the full plot height
            assert set(f["texts"]) <= {"x-oc-gridt", "x-oc-stept"}, f["texts"]   # no text for them on the chart
            assert f["kids"] == ["x-oc-chart", "x-oc-tip", "x-oc-hint" + ("" if want else " x-oc-hint-off")], f["kids"]
            assert f["role"] == ("group" if want else "img") and f["last"] != "rect"   # the line and steps on top
            # the only shading on the chart is the bands: no unlabelled "last 30 days" shade (owner, 19 Dec 2026)
            assert page.locator(".x-oc-hchart rect:not(.x-oc-band)").count() == 0, (sid, s)
            hint = page.locator(".x-oc-hchart .x-oc-hint")
            if want:
                expect(hint).to_be_visible()
                expect(hint).to_have_text("Shaded: a gradual climb or descent. Tap or hover one for details.")
            else:
                expect(hint).to_be_hidden()
            seen_bands += len(want)
    assert seen_bands > 0                                                          # the sample has some to check
    assert seen_items > 0, "the sample has no manoeuvre in any history's list"   # the sample has some to check
    assert not page.errors, page.errors


def test_gradual_band_tooltips_on_hover_and_keyboard(page, orbit_url, recent):
    sid = 55781   # STARLINK-5820 in the sample: two stretches in the past year, four in its life
    now = datetime.fromisoformat(recent["generated_at"].replace("Z", "+00:00"))
    want = expected_bands(sample_doc(sid), "life", now)
    assert len(want) >= 2
    open_history(page, orbit_url, sid)
    tip, bands = page.locator(".x-oc-hchart .x-oc-tip"), page.locator(".x-oc-hchart .x-oc-band")
    expect(bands).to_have_count(len(want))
    expect(tip).to_be_hidden()
    # hover: the first band's words, amber first line; moving off the chart closes it
    bands.nth(0).hover()
    expect(tip).to_be_visible()
    assert tip.inner_text().split("\n") == list(gradual_words(want[0]))
    expect(tip.locator("b")).to_have_text(gradual_words(want[0])[0])
    assert "x-oc-on" in bands.nth(0).get_attribute("class")
    page.mouse.move(2, 2)
    expect(tip).to_be_hidden()
    # keyboard: Tab from the last span button reaches the bands in order, each showing its own words; Escape closes
    page.locator('.x-oc-hsec .x-oc-seg button[data-s="year"]').focus()   # the chart still shows the whole life
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.classList.contains('x-oc-band')")
    expect(tip).to_be_visible()
    assert tip.inner_text().split("\n") == list(gradual_words(want[0]))
    page.keyboard.press("Tab")
    expect(tip).to_contain_text(gradual_words(want[1])[0])
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == ", ".join(gradual_words(want[1]))
    page.keyboard.press("Escape")
    expect(tip).to_be_hidden()
    # the tooltip stays inside the chart's box
    bands.last.hover()
    t, w = tip.bounding_box(), page.locator(".x-oc-hchart .x-oc-chartwrap").bounding_box()
    assert w["x"] - 0.5 <= t["x"] and t["x"] + t["width"] <= w["x"] + w["width"] + 0.5, (t, w)
    assert not page.errors, page.errors


def test_gradual_band_tooltip_on_tap_in_the_card_and_the_card_keeps_its_height(browser, orbit_url, recent):
    """On a phone (touch): tapping a band in the manoeuvre card's chart shows its words, tapping elsewhere closes them,
    and the card's chart block is the same height with bands as without (the hint's line is kept, blank)."""
    now = datetime.fromisoformat(recent["generated_at"].replace("Z", "+00:00"))
    with_bands, without = 55781, 68694   # in the sample's recent file: two stretches in the past year, and none
    assert expected_bands(sample_doc(with_bands), "year", now) and not expected_bands(sample_doc(without), "year", now)
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
    pg = _record(context.new_page())
    try:
        open_recent(pg, orbit_url)
        heights = {}
        for sid in (without, with_bands):
            assert pg.evaluate(f"window.sattrackOrbitChanges.selectSat({sid})")
            card = pg.locator(".x-oc-card")
            expect(card.locator(".x-oc-chart")).to_be_visible(timeout=TIMEOUT)
            expect(card.locator(".x-oc-cname")).to_contain_text(next(r["object_name"] for r in recent["records"] if r["satcat_id"] == sid))
            heights[sid] = card.locator(".x-oc-cchart").bounding_box()["height"]
        assert abs(heights[with_bands] - heights[without]) < 0.5, heights
        want = expected_bands(sample_doc(with_bands), "year", now)
        card = pg.locator(".x-oc-card")
        bands, tip = card.locator(".x-oc-band"), card.locator(".x-oc-cchart .x-oc-tip")
        expect(bands).to_have_count(len(want))
        expect(card.locator(".x-oc-hint")).to_be_visible()
        bands.last.scroll_into_view_if_needed()
        bands.last.tap()
        expect(tip).to_be_visible()
        assert tip.inner_text().split("\n") == list(gradual_words(want[-1]))
        card.locator(".x-oc-latest").tap()   # elsewhere
        expect(tip).to_be_hidden()
        assert not pg.errors, pg.errors
    finally:
        context.close()


# "Where it flies" (owner, 19 Dec 2026): every line named, a tooltip on each, a date slider over the chart's span with
# manoeuvre steps, the ISS only when in range, and no empty view. Expected figures are worked out here, from the
# sample files and the tracker's element sets, never from the page's helpers.
MU, RE_KM = 398600.4418, 6378.135
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def height_of(r):
    n = r.get("mean_motion")
    return (MU / (n * 2 * math.pi / 86400) ** 2) ** (1 / 3) - RE_KM if n and n > 0 else None


def n0(v):
    return f"{math.floor(v + 0.5):,}"


def fday(d):
    return f"{d.day} {MON[d.month - 1]} {d.year}"


def km_txt(v):
    a = abs(v)
    return f"{math.floor(a * 100 + 0.5) * 10} m" if a < 1 else (f"{a:.1f} km" if a < 10 else f"{n0(a)} km")


def chg_txt(m):
    inc = m.get("inclination_change_deg") or 0
    return (f"{'Raised' if m['height_change_km'] >= 0 else 'Lowered'} {km_txt(m['height_change_km'])}"
            + (f", tilt {'+' if inc > 0 else '−'}{abs(inc):.2f}°" if abs(inc) >= 0.01 else ""))


@pytest.fixture(scope="module")
def objs(orbit_url):
    import urllib.request
    with urllib.request.urlopen(orbit_url + "/data/objects.json") as r:
        body = r.read()
        if r.headers.get("Content-Encoding") == "br":
            body = brotli.decompress(body)
        elif r.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return {o["satcat_id"]: o for o in json.loads(body)["records"]}


# The sample catalogue has no ISS, so the tests that need one add it to the tracker's element sets in the browser: a
# space station 15.5 turns a day (about 419 km up), inside a sample Starlink's whole-life heights, outside its past year.
ISS_REC = {"satcat_id": 25544, "object_name": "ISS (ZARYA)", "object_type": "PAYLOAD", "operational_status": "Active",
           "mean_motion": 15.5, "flag_space_station": 1}


def with_iss(page, objs):
    def handle(route):
        d = route.fetch().json()
        d["records"] = [r for r in d["records"] if r["satcat_id"] != 25544] + [ISS_REC]
        route.fulfill(status=200, content_type="application/json", body=json.dumps(d))
    page.route("**/data/objects.json", handle)
    return {**objs, 25544: ISS_REC}


def slider_model(doc, span, now, h_now):
    """What the slider covers: its first day, its last ("Now"), each day's height (held from the last day seen), the
    manoeuvre stops (the day after each one, at most the last day) and every height it can reach."""
    pts = [(date.fromisoformat(d), v) for d, v in zip(doc["days"]["day"], doc["days"]["mean_height_km"]) if v is not None]
    noon = lambda d: datetime(d.year, d.month, d.day, 12, tzinfo=now.tzinfo)
    last = pts[-1][0]
    end_day, end = max(now.date(), last), max(now, noon(last))
    if span == "life":
        start_day = pts[0][0]
    else:
        frm = end - timedelta(days=365 if span == "year" else 5 * 365)
        first = frm.date() if noon(frm.date()) >= frm else frm.date() + timedelta(days=1)
        start_day = max(pts[0][0], first)

    def held(d):
        before = [p for p in pts if p[0] <= d]
        return before[-1] if before else pts[0]

    h_now = h_now if h_now is not None else pts[-1][1]
    reach = [v for d, v in pts if start_day <= d <= end_day] + [held(start_day)[1], h_now]
    # the stops, in date order: the day after each manoeuvre, and the middle of the part inside the span of each stable
    # stretch (if that part lasts at least 7 days; evenly spaced stops when it is longer than 30% of the span) and of
    # each gradual climb or descent
    stops, holds = {}, []
    for m in doc["manoeuvres"]:
        d = min(end_day, datetime.fromisoformat(m["window_end"].replace("Z", "+00:00")).date() + timedelta(days=1))
        if d >= start_day:
            stops.setdefault(d, []).append(("man", m))

    def part(f, t):
        a, b = max(start_day, date.fromisoformat(f)), min(end_day, date.fromisoformat(t))
        return (a, b) if b >= a else None

    def mid(a, b):
        ia, ib = (a - start_day).days, (b - start_day).days
        return start_day + timedelta(days=(ia + ib + 1) // 2)   # the page rounds a half day up

    for s in stable_reference(doc["days"]["day"], doc["days"]["mean_height_km"]):
        ab = part(s[0], s[1])
        if ab and (ab[1] - ab[0]).days >= 7:
            holds.append(ab)
            ia, n = (ab[0] - start_day).days, (ab[1] - ab[0]).days
            k = max(1, math.ceil(n / (0.3 * (end_day - start_day).days)))   # a spell over 30% of the span: a stop per 30%
            for q in range(k):
                stops.setdefault(start_day + timedelta(days=math.floor(ia + n * (q + 0.5) / k + 0.5)), []).append(("hold", s))
    for s in gradual_reference(doc["days"]["day"], doc["days"]["mean_height_km"]):
        ab = part(s[0], s[1])
        if ab:
            stops.setdefault(mid(*ab), []).append(("gradual", s))
    return {"start": start_day, "end": end_day, "held": held, "h_now": h_now, "reach": reach, "stops": dict(sorted(stops.items())), "holds": holds}


def stable_reference(day, height):
    """Steady spells, written out independently: from each day, the run of readings (at most 5 days apart) whose
    heights all lie within a 4 km band; kept if it lasts at least 7 days (then the next run starts after it).
    Returns (from, to, median km, days, ongoing)."""
    pts = [(date.fromisoformat(d), v) for d, v in zip(day, height) if v is not None]
    out, i, n = [], 0, len(pts)
    while i < n:
        lo = hi = pts[i][1]
        j = i
        while j + 1 < n and (pts[j + 1][0] - pts[j][0]).days <= 5:
            a, b = min(lo, pts[j + 1][1]), max(hi, pts[j + 1][1])
            if b - a > 4:
                break
            lo, hi, j = a, b, j + 1
        days = (pts[j][0] - pts[i][0]).days
        if days >= 7:
            vals = sorted(v for _, v in pts[i:j + 1])
            out.append((pts[i][0].isoformat(), pts[j][0].isoformat(), vals[(len(vals) - 1) // 2], days, j == n - 1))
            i = j + 1
        else:
            i += 1
    return out


def long_words(d):
    return f"{d} days" if d < 14 else f"{math.floor(d / 7 + 0.5)} weeks" if d < 61 else f"{math.floor(d / 30.44 + 0.5)} months" if d < 730 else f"{math.floor(d / 365.25 + 0.5)} years"


def stop_words(entries):
    ms = [e for k, e in entries if k == "man"]
    if ms:
        m = sorted(ms, key=lambda x: -abs(x["height_change_km"]))[0]
        d = datetime.fromisoformat(m["window_end"].replace("Z", "+00:00"))
        return f"{chg_txt(m)} · {fday(d)}" + (f" (and {len(ms) - 1} more that day)" if len(ms) > 1 else "")
    kind, s = next(((k, e) for k, e in entries if k == "gradual"), entries[0])
    first, when = gradual_words((s[0], s[1], 0, 0, False))
    if kind == "gradual":
        first, when = gradual_words(s)
    else:
        f, t, km, days, ongoing = s
        first = f"Holding {n0(km)} km: {long_words(days)} so far" if ongoing else f"Held {n0(km)} km for {long_words(days)}"
    return f"{first} · {when}"


def history_now(recent):
    return datetime.fromisoformat(recent["generated_at"].replace("Z", "+00:00"))


READ = "() => [document.querySelector('.x-oc-hsec-shells .x-oc-slr1').textContent, document.querySelector('.x-oc-hsec-shells .x-oc-slr2').textContent]"
SVG_STATE = """() => { const svg = document.querySelector('.x-oc-hsec-shells .x-oc-shells'), dot = svg.querySelector('.x-oc-satdot');
  const s = svg.getBoundingClientRect(), d = dot.getBoundingClientRect();
  return { lo: +svg.dataset.lo, hi: +svg.dataset.hi, h: +dot.dataset.h, inside: d.left >= s.left && d.right <= s.right && d.top >= s.top && d.bottom <= s.bottom }; }"""


def test_where_it_flies_names_every_line_with_hover_and_keyboard_tooltips(page, orbit_url, recent, objs):
    sid = 55781   # STARLINK-5820: over its whole life its heights take in the ISS and the typical Starlink height
    objs = with_iss(page, objs)
    open_history(page, orbit_url, sid)
    sh = page.locator(".x-oc-hsec-shells")
    starlinks = [h for o in objs.values() if o.get("object_type") == "PAYLOAD" and o.get("operational_status") == "Active"
                 and o.get("satellite_constellation_name") == "Starlink" and (h := height_of(o)) is not None]
    starlinks.sort()
    typ = starlinks[(len(starlinks) - 1) // 2]
    iss = height_of(objs[25544])
    h_now = height_of(objs[sid])
    want = {"This satellite": f"{n0(h_now)} km on {fday(history_now(recent))}",
            "ISS": f"{n0(iss)} km, the space station's height today",
            "Typical Starlink height": f"{n0(typ)} km (median of {n0(len(starlinks))} working Starlinks)"}
    hits = sh.locator(".x-oc-shells .x-oc-hit")
    names = [hits.nth(i).get_attribute("data-t") for i in range(hits.count())]
    assert sorted(names) == sorted(want), names
    tip = sh.locator(".x-oc-tip")
    for i in range(hits.count()):
        hit = hits.nth(i)
        assert hit.get_attribute("tabindex") == "0" and hit.get_attribute("aria-label") == f"{names[i]} · {want[names[i]]}"
    # every line is named on the drawing ("ISS" and "Starlink" at their left ends, the satellite's
    # height at its dot); the key only says what the colours mean
    words = sh.locator(".x-oc-shells text").evaluate_all("els => els.map((e) => e.textContent)")
    assert f"{n0(h_now)} km" in words and ("ISS" in words and "Starlink" in words or "ISS · Starlink" in words), words
    check_shells(page, ".x-oc-hsec-shells .x-oc-shells", sid)
    expect(sh.locator(".x-oc-skey li")).to_have_text(["This satellite", "Busy heights"])
    # hover: the satellite's line
    sh.scroll_into_view_if_needed()
    expect(tip).to_be_hidden()
    box = sh.locator(".x-oc-satdot").bounding_box()   # the line's middle, where the dot sits on it
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(tip).to_be_visible()
    assert tip.inner_text().split("\n") == ["This satellite", want["This satellite"]]
    page.mouse.move(2, 2)
    expect(tip).to_be_hidden()
    # keyboard: each line takes focus in turn and shows its own words; Escape closes
    hits.first.focus()
    expect(tip).to_be_visible()
    assert tip.inner_text().split("\n") == [names[0], want[names[0]]]
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.getAttribute('data-t')") == names[1]
    assert tip.inner_text().split("\n") == [names[1], want[names[1]]]
    page.keyboard.press("Escape")
    expect(tip).to_be_hidden()
    # the tooltip stays inside the panel
    hits.last.focus()
    t, w = tip.bounding_box(), sh.bounding_box()
    assert w["x"] <= t["x"] and t["x"] + t["width"] <= w["x"] + w["width"], (t, w)
    assert not page.errors, page.errors


def test_where_it_flies_tooltips_on_tap_and_in_the_card(browser, orbit_url, recent, objs):
    """On a phone: tapping a line shows its words and tapping elsewhere closes them, on the Orbit history panel and in
    the manoeuvre card's simpler drawing (named lines, no slider)."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, device_scale_factor=2)
    pg = _record(context.new_page())
    try:
        open_history(pg, orbit_url, 55781)
        sh = pg.locator(".x-oc-hsec-shells")
        sat = sh.locator('.x-oc-shells .x-oc-hit[data-t="This satellite"]')
        sat.scroll_into_view_if_needed()
        box = sh.locator(".x-oc-satdot").bounding_box()
        pg.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        tip = sh.locator(".x-oc-tip")
        expect(tip).to_be_visible()
        assert tip.inner_text().split("\n")[0] == "This satellite"
        sh.locator(".x-oc-flies").tap()
        expect(tip).to_be_hidden()
        open_recent(pg, orbit_url)
        first = sorted(within(recent["records"], 7), key=lambda r: r["age"])[0]
        assert pg.evaluate(f"window.sattrackOrbitChanges.selectSat({first['satcat_id']})")
        card = pg.locator(".x-oc-card")
        expect(card.locator(".x-oc-shells")).to_be_visible(timeout=TIMEOUT)
        assert card.locator(".x-oc-slider").count() == 0
        h_now = height_of(objs[first["satcat_id"]]) or first["height_after_km"]
        csat = card.locator('.x-oc-shells .x-oc-hit[data-t="This satellite"]')
        assert csat.get_attribute("aria-label") == f"This satellite · {n0(h_now)} km on {fday(history_now(recent))}"
        card.locator(".x-oc-shells").scroll_into_view_if_needed()
        b = card.locator(".x-oc-satdot").bounding_box()
        pg.touchscreen.tap(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        ctip = card.locator(".x-oc-shellpic .x-oc-tip")
        expect(ctip).to_be_visible()
        assert ctip.inner_text().split("\n") == ["This satellite", f"{n0(h_now)} km on {fday(history_now(recent))}"]
        card.locator(".x-oc-latest").tap()
        expect(ctip).to_be_hidden()
        expect(card.locator(".x-oc-skey li").first).to_have_text("This satellite")
        assert pg.evaluate(LABELS_CLEAR, ".x-oc-card .x-oc-shells") == []
        check_shells(pg, ".x-oc-card .x-oc-shells", "card")
        figs = set()   # the card's drawing and key keep one height whatever the satellite
        for r in recent["records"]:
            assert pg.evaluate(f"window.sattrackOrbitChanges.selectSat({r['satcat_id']})")
            expect(card.locator(".x-oc-shells")).to_be_visible(timeout=TIMEOUT)
            figs.add(round(card.locator(".x-oc-shellfig").bounding_box()["height"], 1))
        assert len(figs) == 1, figs
        assert not pg.errors, pg.errors
    finally:
        context.close()


def test_the_slider_steps_by_keyboard_and_reads_out_the_day(page, orbit_url, recent, objs):
    sid = 55927
    now = history_now(recent)
    open_history(page, orbit_url, sid)
    m = slider_model(sample_doc(sid), "life", now, height_of(objs[sid]))
    sl = page.locator(".x-oc-hsec-shells .x-oc-slin")
    ends = page.locator(".x-oc-hsec-shells .x-oc-slends")
    expect(ends.locator("span").first).to_have_text(fday(m["start"]))
    expect(ends.locator(".x-oc-slnow")).to_have_text("Now")

    def expect_day(d):
        if d == m["end"]:
            assert page.evaluate(READ)[0] == f"Now · {n0(m['h_now'])} km"
            assert page.locator(".x-oc-hsec-shells .x-oc-flies").inner_text().startswith(f"Flies at {n0(m['h_now'])} km")
            return
        dd, v = m["held"](d)
        r1, r2 = page.evaluate(READ)
        assert r1 == f"{fday(d)} · {n0(v)} km", (d, r1)
        if d in m["stops"]:
            assert r2 == stop_words(m["stops"][d])
        elif dd != d:
            assert r2 == f"No reading that day; last seen {fday(dd)}"
        else:
            assert r2 == "That day's mean height"
        assert sl.get_attribute("aria-valuetext") == f"{fday(d)}: {n0(v)} km. {r2}"
        # the sentence above describes the day shown
        flies = page.locator(".x-oc-hsec-shells .x-oc-flies").inner_text()
        assert flies.startswith(f"On {fday(d)} it flew at {n0(v)} km, "), flies
        assert abs(page.evaluate(SVG_STATE)["h"] - v) < 1e-3

    r1, r2 = page.evaluate(READ)
    assert r1 == f"Now · {n0(m['h_now'])} km" and r2 == f"The latest element set, {fday(now)}"
    sl.focus()
    page.keyboard.press("ArrowLeft"); expect_day(m["end"] - timedelta(days=1))
    page.keyboard.press("PageDown"); expect_day(m["end"] - timedelta(days=31))
    page.keyboard.press("PageUp"); expect_day(m["end"] - timedelta(days=1))
    page.keyboard.press("Home"); expect_day(m["start"])
    page.keyboard.press("ArrowRight"); expect_day(m["start"] + timedelta(days=1))
    page.keyboard.press("PageDown"); expect_day(m["start"])                        # no further back than the start
    page.keyboard.press("End"); expect_day(m["end"])
    page.keyboard.press("PageUp"); expect_day(m["end"])
    # a day with no reading holds the last height seen, and says when
    gaps = [d for d in (m["start"] + timedelta(days=i) for i in range((m["end"] - m["start"]).days)) if m["held"](d)[0] != d and d not in m["stops"]]
    if gaps:
        page.keyboard.press("Home")
        for _ in range((gaps[0] - m["start"]).days):
            page.keyboard.press("ArrowRight")
        expect_day(gaps[0])
    # changing the chart's span starts the slider again at Now, over the new span
    page.keyboard.press("Home")
    page.locator('.x-oc-hsec .x-oc-seg button[data-s="year"]').click()
    y = slider_model(sample_doc(sid), "year", now, height_of(objs[sid]))
    expect(ends.locator("span").first).to_have_text(fday(y["start"]))
    assert page.evaluate(READ)[0] == f"Now · {n0(y['h_now'])} km"
    assert sl.input_value() == sl.get_attribute("max") == str((y["end"] - y["start"]).days)
    # the track is a proper target: at least 24 px tall
    assert sl.bounding_box()["height"] >= 24
    assert not page.errors, page.errors


SHELLS_SVG = ".x-oc-hsec-shells .x-oc-shells"


def test_where_it_flies_at_every_stop_on_a_laptop(page, orbit_url, recent, objs, subtests):
    """At 1366 px (the chart and "Where it flies" side by side), one walk through every sample satellite, every span and
    every stop, each check reported on its own (pytest subtests). Until 23 Dec 2026 four tests walked these same states
    one after another; each of their checks runs here at every state it ran at before:

    - the shells' labels (test_shells_labels_never_overlap at 1366, owner 18-19 Dec 2026): at Now, at the slider's start
      and at every stop, no label overlaps or is cut off, the scale is even and whole, the satellite's label sits by its
      dot, the busy heights' names never move, and both panels keep one height, equal side by side;
    - the stop buttons (owner, 19 Dec 2026): ‹ › step, in date order, through each manoeuvre, each steady spell and each
      gradual change in the span, with plain words for each (read once, stepping back from Now; stepping forward again
      checks the counter and the Now reading), disabled at the ends; a tick per manoeuvre, a thin bar per steady spell.
      Now in the five-year span too (it was life and year);
    - never an empty view: the drawn range covers every height the slider can reach, stays the same as the slider moves,
      and the satellite's dot stays inside the drawing at Now, at the slider's start and at every stop;
    - the ISS is drawn only when in range (now checked in the five-year span too), and the shipped rule draws it for a
      space station whatever its own heights.

    - the stops cover the span (folded in 31 Dec 2026 from test_stops_cover_the_span; owner, 19 Dec 2026: "it'd odd that
      clicking through the slider only takes you through 15% of it"): for every satellite and span no two consecutive
      stops are more than 40% of the span apart, measured on the page's own slider (its value at each stop over its
      maximum) and on the model worked out here; and a long steady spell is a stop: STARLINK-5820 (55781) held about
      550 km for over two years, read from the page's words.

    The ISS is added to the catalogue (with_iss) for the whole walk, as the labels test always did; production's
    catalogue has it. The sample has no space station, so no satellite's drawing range depends on it."""
    page.set_viewport_size({"width": 1366, "height": 900})
    iss = height_of(with_iss(page, objs)[25544])
    now = history_now(recent)
    sh = page.locator(".x-oc-hsec-shells")
    prev, nxt, counter = (sh.locator('.x-oc-slbtn[aria-label="Previous stop"]'), sh.locator('.x-oc-slbtn[aria-label="Next stop"]'),
                          sh.locator(".x-oc-slct"))
    slider = sh.locator(".x-oc-slin")
    heights = {}            # owner, 19 Dec 2026: both panels keep one height, whatever the satellite, span or day
    iss_seen = {True: 0, False: 0}
    words_read = 0
    held_words = {}         # the second line read at each stop, by (satellite, span)
    for sid in sample_ids():
        open_history(page, orbit_url, sid)
        expect(page.locator(".x-oc-flies")).to_contain_text("Flies at")
        for span in ("life", "five", "year"):
            page.locator(f'.x-oc-hsec .x-oc-seg button[data-s="{span}"]').click()
            m = slider_model(sample_doc(sid), span, now, height_of(objs.get(sid, {})))
            stops, n = list(m["stops"]), len(m["stops"])
            at_stops = []   # the page's slider value (days from its start) at each stop it steps to
            total = int(slider.get_attribute("max"))
            with subtests.test(msg="the stops cover the span: the model's stops are in order, none over 40% apart", sat=sid, span=span):
                gaps = [(b - a).days / (m["end"] - m["start"]).days for a, b in zip(stops, stops[1:])]
                assert max(gaps, default=0) <= 0.4, (sid, span, max(gaps, default=0))
                assert stops == sorted(stops)
                assert total == (m["end"] - m["start"]).days, (sid, span, total)
            if stops and stops[-1] == m["end"]:
                at_stops.append(int(slider.input_value()))   # Now is itself a stop
            names = {}      # the busy heights' names as drawn at Now: they stay put (owner, 19 Dec 2026)
            s0 = page.evaluate(SVG_STATE)   # the drawn range at Now

            def drawing(at):
                """The labels and the range checks at the slider's current state."""
                where = (sid, span, at)
                with subtests.test(msg="shells: labels clear, scale whole, names fixed", sat=sid, span=span, at=at):
                    assert page.evaluate(LABELS_CLEAR, SHELLS_SVG) == [], where
                    fixed = check_shells(page, SHELLS_SVG, where)["fixed"]
                    assert names.setdefault("fixed", fixed) == fixed, where
                a, b = page.locator(".x-oc-hsec-chart").bounding_box(), page.locator(".x-oc-hsec-shells").bounding_box()
                heights[where] = (round(a["height"], 1), round(b["height"], 1))
                with subtests.test(msg="never an empty view", sat=sid, span=span, at=at):
                    st = page.evaluate(SVG_STATE)
                    assert st["inside"] and st["lo"] <= st["h"] <= st["hi"], (where, st)
                    assert (st["lo"], st["hi"]) == (s0["lo"], s0["hi"]), (where, st, s0)

            # ---- at Now
            with subtests.test(msg="never an empty view: the range covers every height the slider reaches", sat=sid, span=span):
                assert s0["lo"] <= min(m["reach"]) and s0["hi"] >= max(m["reach"]), (sid, span, s0, min(m["reach"]), max(m["reach"]))
            drawing("now")
            inside = s0["lo"] <= iss - 1.5 and iss + 1.5 <= s0["hi"]
            iss_seen[inside] += 1
            with subtests.test(msg="the ISS only when in range", sat=sid, span=span):
                assert sh.locator('.x-oc-ref[data-kind="iss"]').count() == (1 if inside else 0), (sid, span, s0, iss)
                assert sh.locator('.x-oc-hit[data-t="ISS"]').count() == (1 if inside else 0)
                assert sh.locator('.x-oc-ref[data-kind="geo"]').count() == 0   # far from every sample satellite
            with subtests.test(msg="stop buttons at Now", sat=sid, span=span):
                expect(sh.locator(".x-oc-slm")).to_have_count(sum(any(k == "man" for k, _ in m["stops"][d]) for d in stops))
                expect(sh.locator(".x-oc-slh")).to_have_count(len(m["holds"]))
                if not stops:
                    expect(prev).to_have_count(0)
                    expect(sh.locator(".x-oc-slnone")).to_have_text("Nothing to step through in this span")
                else:
                    expect(nxt).to_be_disabled()                                     # at Now, nothing after
                    if stops[-1] == m["end"]:
                        expect(counter).to_have_text(f"Stop {n} of {n}")             # Now is itself a stop
            if stops:
                # ---- back from Now to the first stop: each stop's words, its counter, and the drawing
                for k in reversed(range(n)):
                    d = stops[k]
                    if d == m["end"]:
                        continue
                    prev.click()
                    with subtests.test(msg="the stop's words", sat=sid, span=span, at=fday(d)):
                        r1, r2 = page.evaluate(READ)
                        assert r1.startswith(fday(d) + " · ") and r2 == stop_words(m["stops"][d]), (sid, span, d, r1, r2)
                        expect(counter).to_have_text(f"Stop {k + 1} of {n}")
                    words_read += 1
                    at_stops.append(int(slider.input_value()))
                    held_words.setdefault((sid, span), []).append(page.evaluate(READ)[1])
                    drawing(fday(d))
                with subtests.test(msg="the stops cover the span: on the page's slider none is over 40% from the next", sat=sid, span=span):
                    on_page = sorted(at_stops)
                    assert len(on_page) == n and len(set(on_page)) == n, (sid, span, on_page, n)   # every stop was stepped to
                    worst = max(((b - a) / total for a, b in zip(on_page, on_page[1:])), default=0)
                    assert worst <= 0.4, f"clicking through leaves {worst:.0%} of the slider between two stops ({sid}, {span}): {on_page} of {total}"
                with subtests.test(msg="stop buttons at the first stop", sat=sid, span=span):
                    expect(prev).to_be_disabled()                                    # the first stop: nothing before
                    expect(nxt).to_be_enabled()
                # ---- forward again to Now: the counter and the reading's day (the words were read on the way back)
                for k in range(1, n):
                    d = stops[k]
                    nxt.click()
                    with subtests.test(msg="stepping forward", sat=sid, span=span, at=fday(d)):
                        expect(counter).to_have_text(f"Stop {k + 1} of {n}")
                        r1 = page.evaluate(READ)[0]
                        assert r1.startswith("Now · " if d == m["end"] else fday(d) + " · "), (sid, span, d, r1)
                with subtests.test(msg="stop buttons at the last stop", sat=sid, span=span):
                    expect(nxt).to_be_disabled()
                    slider.focus()
                    page.keyboard.press("ArrowLeft")                                 # off the stops: the counter says how many
                    if m["end"] - timedelta(days=1) not in m["stops"]:
                        expect(counter).to_have_text(f"{n} stop{'s' if n != 1 else ''}")
            # ---- the slider's start
            slider.focus()
            page.keyboard.press("Home")
            drawing("start")
    with subtests.test(msg="the walk saw stops, and the ISS both in and out of range"):
        assert words_read > 0                                                        # the sample has stops to check
        assert iss_seen[True] and iss_seen[False], iss_seen                          # the sample shows both cases
    with subtests.test(msg="a long steady spell is a stop: STARLINK-5820 held about 550 km for over two years"):
        doc = sample_doc(55781)
        long = [s for s in stable_reference(doc["days"]["day"], doc["days"]["mean_height_km"]) if s[3] >= 730]
        assert long, "no long steady spell for 55781"
        words = held_words.get((55781, "life"), [])
        assert any(w.startswith(f"Held {n0(long[0][2])} km for ") and "years" in w for w in words), words
    with subtests.test(msg="both panels keep one height, equal side by side"):
        assert len({v[0] for v in heights.values()}) == 1 and len({v[1] for v in heights.values()}) == 1, sorted(set(heights.values()))
        assert all(abs(a - b) < 1 for a, b in heights.values()), sorted(set(heights.values()))
    with subtests.test(msg="a space station's drawing takes in the ISS (the shipped rule)"):
        rg = page.evaluate("""() => { const refs = [{ kind: 'iss', v: 418, h0: 416.5, h1: 419.5 }];
          return [window.sattrackOrbitChanges.shellsRange([300, 310], refs, true), window.sattrackOrbitChanges.shellsRange([300, 310], refs, false)]; }""")
        assert rg[0]["lo"] <= 300 and rg[0]["hi"] >= 418 and rg[1]["hi"] < 418, rg
    assert not page.errors, page.errors
