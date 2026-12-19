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
    # the menu entry under Events
    page.locator("#nav-events").click()
    expect(page.locator('a[href="/events/orbit-changes"]').first).to_be_visible()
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


# Owner, 18 Dec 2026: no label in the shells picture may overlap another label or any line. Measured in the page:
# every text box against every other, and against points along every path (widened by half its stroke).
LABELS_CLEAR = """(sel) => {
  const out = [];
  for (const svg of document.querySelectorAll(sel)) {
    const texts = [...svg.querySelectorAll('text')].map((t) => ({ t: t.textContent, b: t.getBBox() }));
    const hit = (a, b) => !(a.x + a.width < b.x || b.x + b.width < a.x || a.y + a.height < b.y || b.y + b.height < a.y);
    for (let i = 0; i < texts.length; i++) for (let j = i + 1; j < texts.length; j++)
      if (hit(texts[i].b, texts[j].b)) out.push(`${texts[i].t} / ${texts[j].t}`);
    for (const p of svg.querySelectorAll('path:not(.x-oc-earth)')) {
      const len = p.getTotalLength(), w = parseFloat(getComputedStyle(p).strokeWidth) || 1;
      for (let k = 0; k <= 60; k++) { const q = p.getPointAtLength(len * k / 60);
        for (const { t, b } of texts) if (q.x > b.x - w / 2 && q.x < b.x + b.width + w / 2 && q.y > b.y - w / 2 && q.y < b.y + b.height + w / 2) out.push(`${t} / ${p.getAttribute('class')}`); }
    }
  }
  return [...new Set(out)];
}"""


def sample_ids():
    return sorted(int(p.name.split(".")[0]) for p in (APP_DATA_DIR / "history" / "frozen").iterdir() if p.name.split(".")[0].isdigit())


@pytest.mark.parametrize("width", [1366, 390])
def test_shells_labels_never_overlap(page, orbit_url, width):
    page.set_viewport_size({"width": width, "height": 900})
    for sid in sample_ids():
        page.goto(orbit_url + f"/events/orbit-history/{sid}", wait_until="domcontentloaded")
        page.wait_for_function(f"() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.loaded === {sid}", timeout=TIMEOUT)
        if page.locator(".x-oc-shells").count():
            assert page.evaluate(LABELS_CLEAR, ".x-oc-shells") == [], sid
            expect(page.locator(".x-oc-flies")).to_contain_text("Flies at")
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
    seen = len(page.errors)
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
    # leaving the globe page cancels its unfinished globe requests (tiles, workers, sky); anything else is a real error
    errs = page.errors[:seen] + [e for e in page.errors[seen:] if not (e.startswith("request failed:") and ("/static/vendor/" in e or "/static/sky/" in e))]
    assert not errs, errs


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
    a = page.locator(".x-oc-hsec-chart").bounding_box()
    b = page.locator(".x-oc-hsec-shells").bounding_box()
    assert abs(a["y"] - b["y"]) < 1 and abs(a["height"] - b["height"]) < 1, (a, b)
    assert not page.errors, page.errors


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
    seen = len(page.errors)
    sid = recent["records"][0]["satcat_id"]
    page.goto(orbit_url + f"/events/orbit-history/{sid}", wait_until="domcontentloaded")
    page.wait_for_function(f"() => window.sattrackOrbitChanges && window.sattrackOrbitChanges.loaded === {sid}", timeout=TIMEOUT)
    for s in ("life", "five", "year"):
        page.locator(f'.x-oc-hsec .x-oc-seg button[data-s="{s}"]').click()
        ticks = page.evaluate(TICKS, ".x-oc-hchart")
        assert [t for t in ticks if t.endswith(" km")], (s, ticks)
        assert all(t.endswith(" km") or re.fullmatch(r"(\d{4}|[A-Z][a-z]{2} \d{4})", t) for t in ticks), (s, ticks)
    # leaving the globe page cancels its unfinished globe requests; anything else is a real error
    errs = [e for e in page.errors[seen:] if not (e.startswith("request failed:") and ("/static/vendor/" in e or "/static/sky/" in e))]
    assert not errs, errs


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


@pytest.mark.parametrize("width", [1366, 390, 360])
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
    seen = len(page.errors)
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
    errs = [e for e in page.errors[seen:] if not (e.startswith("request failed:") and ("/static/vendor/" in e or "/static/sky/" in e))]
    assert not errs, errs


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


@pytest.mark.parametrize("width", [1366, 390, 360])
def test_gradual_bands_on_every_chart_and_span(page, orbit_url, recent, width):
    """Each chart shows one band per gradual stretch inside its span, the full plot height, focusable and named, under
    the line and the steps; no text is added to the plot; the hint line shows only when there is a band."""
    page.set_viewport_size({"width": width, "height": 900})
    now = datetime.fromisoformat(recent["generated_at"].replace("Z", "+00:00"))
    seen_bands = 0
    for sid in sample_ids():
        doc = sample_doc(sid)
        open_history(page, orbit_url, sid)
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
        bands, tip = card.locator(".x-oc-band"), card.locator(".x-oc-tip")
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


def test_manoeuvres_show_their_size_and_height_after_only(page, orbit_url):
    """Until #202 makes before/after agree with the step size, a history's list shows the size and the height after,
    never a 'before → after' pair, and the shells view draws no 'before' line (owner, 19 Dec 2026)."""
    seen = 0
    for sid in sample_ids():
        open_history(page, orbit_url, sid)
        items = page.locator(".x-oc-evlist li")
        for i in range(items.count()):
            txt = items.nth(i).inner_text()
            assert "→" not in txt and " · after: " in txt and txt.rstrip().endswith(" km"), txt
            seen += 1
        assert page.locator(".x-oc-shells .x-oc-before").count() == 0, sid
    assert seen > 0                                                                # the sample has some to check
    assert not page.errors, page.errors
