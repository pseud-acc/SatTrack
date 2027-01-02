"""The re-entry pages in the browser (D-075, D-077; look refresh, owner's picks B3 and C3 + D1 + P4, 13 Dec 2026).

Re-entries in numbers (/re-entries): every switch changes what the page shows (no dead controls), the median is
labelled "median: ..." with a hover card, the land or sea switch shows the other set of figures, hovering the glow
names the places within 500 km, and the page fits a phone.

Re-entered objects (/re-entries/past; D-138): the globe starts; the filters drive the globe, the list and the count; a mark
or a row puts its object on the globe and in the card straight under it, in sight; the card's tabs, "To the list" and "Open its
page" work; the list groups four ways; a search offers every year; the biggest objects have their own map, card, search and list.
Expected counts come from the sample's own files with pandas.
"""
import gzip
import json
import re

import pandas as pd
import pytest
from playwright.sync_api import expect

from alone import until
from _support import APP_DATA_DIR
from sight import arrived, in_sight

TIMEOUT = 20_000
GLOBE_TIMEOUT = 60_000


@pytest.fixture(scope="module")
def recent():
    df = pd.DataFrame(json.loads(gzip.decompress((APP_DATA_DIR / "reentries_recent.json.gz").read_bytes()))["records"])
    df["kind"] = df["sat_type_class"].replace({"C": "D"})
    return df


# ---- Re-entries in numbers -----------------------------------------------------------------------------------------

def open_numbers(page, base_url):
    page.goto(base_url + "/re-entries/numbers", wait_until="domcontentloaded")
    expect(page.locator(".x-ptitle")).to_have_text("Re-entries in numbers", timeout=TIMEOUT)


def test_how_they_came_down_switches_period(page, base_url):
    open_numbers(page, base_url)
    all_time, last = page.locator(".x-rx-how-all"), page.locator(".x-rx-how-recent")
    expect(all_time).to_be_visible()
    expect(last).to_be_hidden()
    page.get_by_role("button", name="Last 12 months").click()
    expect(last).to_be_visible()
    expect(all_time).to_be_hidden()
    expect(page.get_by_role("button", name="Last 12 months")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="All time").click()
    expect(all_time).to_be_visible()
    assert page.errors == []


def test_the_median_has_a_label_and_a_hover_card(page, base_url):
    open_numbers(page, base_url)
    expect(page.locator(".x-chart.x-wide .x-rx-mlabel").first).to_contain_text("median: ")
    page.locator('.x-chart.x-wide rect.x-hit[data-tip*="median: "]').first.hover()
    expect(page.locator("#st-x-tip")).to_contain_text("Half came down sooner, half later")


def test_land_or_sea_switches_its_figures_and_the_glow_names_nearby_places(page, base_url):
    open_numbers(page, base_url)
    where = page.locator("#rx-where")
    with_all, without = where.locator(".x-rx-lsv-all"), where.locator(".x-rx-lsv-without")
    expect(with_all).to_be_visible()
    expect(without).to_be_hidden()
    with_all.locator('button[data-rx-val="without"]').click()
    expect(without).to_be_visible()
    expect(with_all).to_be_hidden()
    # both copies of the switch say which version shows
    pressed = where.locator('button[data-rx-key="ls"][aria-pressed="true"]')
    assert {pressed.nth(i).get_attribute("data-rx-val") for i in range(pressed.count())} == {"without"}
    without.locator('button[data-rx-val="all"]').click()
    expect(with_all).to_be_visible()
    glow = with_all.locator("svg.x-rx-glow")
    glow.scroll_into_view_if_needed()
    box = glow.bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
    page.mouse.move(box["x"] + box["width"] * 0.52, box["y"] + box["height"] * 0.5)
    expect(page.locator("#st-x-tip")).to_contain_text("500 km")
    assert page.errors == []


def test_the_numbers_page_fits_a_phone(browser, base_url):
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg.goto(base_url + "/re-entries/numbers", wait_until="domcontentloaded")
    expect(pg.locator(".x-ptitle")).to_have_text("Re-entries in numbers", timeout=TIMEOUT)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    expect(pg.locator(".x-chart.x-narrow").first).to_be_visible()
    pg.close()


# ---- Re-entered objects --------------------------------------------------------------------------------------------

def records_of(name):
    return pd.DataFrame(json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))["records"])


@pytest.fixture(scope="module")
def shown(recent):
    """The page's 12 months: GCAT's, and the falls Space-Track's final messages confirm that GCAT hasn't listed."""
    last = records_of("reentry_predictions").sort_values(["message_epoch", "tip_message_id"]).groupby("satcat_id").tail(1)
    waiting = last[(last["message_epoch"] > last["predicted_decay_epoch"]) & ~last["satcat_id"].isin(records_of("reentries_past")["satcat_id"].dropna())]
    return {"total": len(recent) + len(waiting), "waiting": len(waiting), "placed": int(recent["descent_longitude"].notna().sum() + waiting["predicted_latitude"].notna().sum())}


def open_events(pg, base_url, tail=""):
    pg.goto(base_url + "/re-entries/past" + tail, wait_until="domcontentloaded")
    pg.wait_for_function("() => window.sattrackReentryGlobe && window.sattrackReentryGlobe.ready", timeout=GLOBE_TIMEOUT)
    expect(pg.locator("#rx-card h3")).to_be_visible(timeout=TIMEOUT)


def matching(page):
    return int(page.locator("#rx-list h2").inner_text().split()[0].replace(",", ""))


# Every label fits its button on one line, and every button fits its group (owner, 13 Dec 2026, after "Re-entered" ran
# into "Deorbited", "Starlink" was cut to "Starlin" and the card's "More" ran off the card's edge). Called with
# {sel, within, wrapOk}: for the buttons matching `sel`, each text sits on one line (unless it is in `wrapOk`, the known
# exceptions) inside its own button, and no word is broken; no group (the buttons' parent) is wider than it shows
# (scrollWidth) or clips them; every button lies inside its group (in a group that scrolls up and down, inside its scrolled height) and the group inside its container (`within`, the
# card or the frame, side to side); the cells of a group are equal in width (a row's last cells in the sheet's aligned rows included)
# and neighbouring buttons don't overlap. Shared with the other pages' segmented controls (test_selection.py).
LABELS_FIT = """({ sel, within, wrapOk = [] }) => { const bad = [], vis = (e) => !!e.offsetParent && getComputedStyle(e).visibility !== 'hidden';
    const btns = [...document.querySelectorAll(sel)].filter(vis), groups = new Set(btns.map((b) => b.parentElement));
    const inside = (a, b, slack = 1) => a.left >= b.left - slack && a.right <= b.right + slack && a.top >= b.top - slack && a.bottom <= b.bottom + slack;
    for (const b of btns) {
      const br = b.getBoundingClientRect(), name = b.innerText.replace(/\\s+/g, ' ').trim();
      if (name && b.scrollWidth > b.clientWidth + 0.5) bad.push(['wider than its button', name, b.scrollWidth, b.clientWidth]);
      const w = document.createTreeWalker(b, NodeFilter.SHOW_TEXT); let n;
      while ((n = w.nextNode())) {
        const t = n.textContent.trim();
        if (!t || !vis(n.parentElement)) continue;
        const r = document.createRange(); r.selectNodeContents(n);
        const lines = new Set([...r.getClientRects()].filter((x) => x.width > 0).map((x) => Math.round(x.top)));
        if (lines.size > 1 && !wrapOk.includes(t)) bad.push(['on two lines', t]);
        for (const word of t.split(/\\s+/)) {      // a word is never broken inside
          const i = n.textContent.indexOf(word), wr = document.createRange(); wr.setStart(n, i); wr.setEnd(n, i + word.length);
          if (new Set([...wr.getClientRects()].filter((x) => x.width > 0).map((x) => Math.round(x.top))).size > 1) bad.push(['word broken', word]);
        }
        const u = r.getBoundingClientRect();
        if (u.left < br.left - 0.5 || u.right > br.right + 0.5) bad.push(['outside its button', t]);
        for (let a = b.parentElement; a && a !== document.body; a = a.parentElement) {
          if (getComputedStyle(a).overflowX === 'visible') continue;
          const ar = a.getBoundingClientRect();
          if (u.left < ar.left - 0.5 || u.right > ar.right + 0.5) { bad.push(['cut off', t]); break; }
        }
      }
    }
    for (const g of groups) {
      const gr = g.getBoundingClientRect(), kids = btns.filter((b) => b.parentElement === g), label = g.getAttribute('aria-label') || g.className;
      if (g.scrollWidth > g.clientWidth + 0.5) bad.push(['group wider than it shows', label, g.scrollWidth, g.clientWidth]);
      // a group that scrolls up and down (the card's More list) holds its buttons in its whole scrolled height, not only
      // the part in view; whether every one can be reached is the caller's check (scroll it into view). k: the page's
      // CSS zoom (115% text), as the rects are zoomed and the scroll sizes are not
      const sy = /auto|scroll/.test(getComputedStyle(g).overflowY) && g.scrollHeight > g.clientHeight + 0.5,
        k = g.offsetHeight ? gr.height / g.offsetHeight : 1, top0 = gr.top + (g.clientTop - g.scrollTop) * k,
        room = sy ? { left: gr.left, right: gr.right, top: top0, bottom: top0 + g.scrollHeight * k } : gr;
      for (const b of kids) if (!inside(b.getBoundingClientRect(), room)) bad.push(['outside its group', b.innerText.trim(), label]);
      const box = within && g.closest(within);
      const bx = box && box.getBoundingClientRect();   // across: a container may scroll up and down, never sideways
      if (bx && (gr.left < bx.left - 1 || gr.right > bx.right + 1)) bad.push(['group outside its container', label, Math.round(gr.right), Math.round(bx.right)]);
      const widths = kids.map((b) => b.getBoundingClientRect().width), cols = new Set(kids.map((b) => Math.round(b.getBoundingClientRect().left))).size;
      const rows = new Set(kids.map((b) => Math.round(b.getBoundingClientRect().top))).size;
      if (rows === 1 && Math.max(...widths) - Math.min(...widths) > 1.5) bad.push(['unequal cells', label, widths.map(Math.round)]);
      if (rows > 1 && cols > 1) { const w0 = widths[0]; if (widths.some((x) => Math.abs(x - w0) > 1.5)) bad.push(['rows not aligned', label, widths.map(Math.round)]); }
    }
    for (const b of btns) for (const c of btns) {
      if (b === c || b.parentElement !== c.parentElement) continue;
      const x = b.getBoundingClientRect(), y = c.getBoundingClientRect();
      if (x.left < y.right - 1.5 && y.left < x.right - 1.5 && x.top < y.bottom - 1.5 && y.top < x.bottom - 1.5) bad.push(['overlaps', b.innerText, c.innerText]);
    }
    return { bad, n: btns.length }; }"""


# A value wraps only between words (owner, 13 Dec 2026, after the card's "Launched ... on Soyuz-ST-" broke to "B from
# Kourou"): for every visible element matching `sel`, a new line starts only after a space, never inside a word such as
# a rocket name at its hyphen or an ID. Returns the lines that break where the text has no space, as [text, where].
VALUES_WRAP_AT_SPACES = """(sel) => { const bad = [];
  for (const e of document.querySelectorAll(sel)) {
    if (!e.offsetParent) continue;
    const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); let top = null, space = false, n, prev = '';
    while ((n = w.nextNode())) {
      for (let i = 0; i < n.data.length; i++) {
        const c = n.data[i];
        if (/\\s/.test(c)) { space = true; continue; }
        const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + 1);
        const b = [...r.getClientRects()].find((x) => x.width > 0); if (!b) continue;
        if (top !== null && b.top > top + 2 && !space) bad.push([e.textContent.trim(), prev + '|' + n.data.slice(i, i + 6)]);
        top = b.top; space = false; prev = (prev + c).slice(-8);
      }
    }
  }
  return bad; }"""


def test_the_filters_drive_the_globe_the_list_and_the_count(page, base_url, recent, shown):
    open_events(page, base_url)
    marks = "window.sattrackReentryGlobe.shown"
    assert matching(page) == shown["total"] and page.evaluate(marks) == shown["placed"]
    expect(page.locator("#rx-list > .x-hint").first).to_contain_text(f"{shown['waiting']} recent falls are")
    assert [s for s in page.locator("#rx-where select").evaluate_all("els => els.map(e => e.value)")] == ["y1", "all", "all", "all", "all"]
    rockets = recent[recent["kind"] == "R"]
    page.locator("[data-f=k]").select_option("R")
    page.wait_for_function(f"() => {marks} < {shown['placed']}")
    assert matching(page) >= len(rockets) and page.evaluate(marks) >= int(rockets["descent_longitude"].notna().sum())
    names = page.locator("#rx-list .x-re-c3").all_inner_texts()
    assert names and all("satellite" not in n.lower() for n in names)
    page.locator("[data-f=k]").select_option("all")
    for name in ("h", "c", "m", "w"):                                # every other choice changes what is matched, or says nothing does
        for value in page.locator(f"[data-f={name}] option").evaluate_all("els => els.slice(1).map(e => e.value)"):
            page.locator(f"[data-f={name}]").select_option(value)
            page.wait_for_function("() => !document.querySelector('#rx-list').textContent.includes('Loading')", timeout=TIMEOUT)
            page.wait_for_timeout(150)
            n = matching(page)
            assert n != shown["total"], (name, value)
            if n == 0:
                page.locator("#rx-list [data-reset]").click()
        page.locator(f"[data-f={name}]").select_option("y1" if name == "w" else "all")
        page.wait_for_timeout(150)
        assert matching(page) == shown["total"]
    assert page.errors == []


def test_a_mark_and_a_row_both_open_the_card_beside_the_globe(page, base_url):
    open_events(page, base_url)
    page.locator(".x-rx-gbox").scroll_into_view_if_needed()
    page.locator(".x-rx-gtl button[aria-pressed]").click()           # pause the turning globe
    page.wait_for_timeout(500)
    point = page.evaluate("""(() => { const S = window.sattrackReentryGlobe, b = document.querySelector('.x-rx-gl').getBoundingClientRect(), low = Math.min(b.bottom, innerHeight);
        for (const k of JSON.parse(document.querySelector("#rx-ev-data").textContent).records.map((r) => r[0])) { const p = S.screenOf(k);
          if (p && p.x > b.left + 160 && p.x < b.right - 160 && p.y > b.top + 60 && p.y < low - 60) return [p.x, p.y]; }
        return null; })()""")
    assert point, "no mark in the clear middle of the globe"
    page.mouse.click(*point)
    page.wait_for_timeout(400)
    until(page, lambda: page.evaluate("window.sattrackReentryGlobe.selected") and page.locator("#rx-card h3").inner_text().startswith(page.evaluate("window.sattrackReentryGlobe.selected")))
    name = page.evaluate("window.sattrackReentryGlobe.selected")
    assert name and page.locator("#rx-card h3").inner_text().startswith(name)
    expect(page.locator(".x-rx-sellab")).to_have_text(name)
    row = page.locator("#rx-list [data-key]").nth(1)
    name = row.locator("b").inner_text()
    row.click()
    expect(page.locator("#rx-card h3")).to_contain_text(name)
    assert in_sight(page, "#rx-card .x-re-cap")
    page.locator("[data-to-list]").click()
    assert in_sight(page, "#rx-list [data-on]")
    expect(page.locator("#rx-list [data-on] b")).to_have_text(name)
    href = page.locator("#rx-open").get_attribute("href")
    assert page.request.get(base_url + href).status == 200
    assert page.errors == []


def test_marks_at_one_spot_can_each_be_reached(page, base_url):
    """GCAT gives many falls the same place: a press there offers each of them in turn, and the card says how many."""
    open_events(page, base_url)
    placed = records_of("reentries_past").dropna(subset=["descent_longitude", "satcat_id"])
    spots = placed.groupby([placed["descent_longitude"].round(1), placed["descent_latitude"].round(1)])["satcat_id"].apply(list)
    ids = max(spots, key=len)
    assert len(ids) > 1                                              # the sample has such a spot
    page.locator("[data-f=w]").select_option("all")
    page.wait_for_function("() => !document.querySelector('#rx-list').textContent.includes('Loading')", timeout=TIMEOUT)
    page.locator("#rx-find").fill(str(int(ids[0])))                 # finding one turns the globe to it
    page.wait_for_timeout(3000)
    page.locator("#rx-find").fill("")
    page.wait_for_timeout(1000)
    page.locator(".x-rx-gbox").scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    at = page.evaluate(f"(() => {{ const p = window.sattrackReentryGlobe.screenOf({int(ids[0])}); return p && [p.x, p.y]; }})()")
    assert at, "the found object's mark is not in view"
    page.mouse.click(*at)
    line = page.locator(".x-re-here")
    expect(line).to_contain_text("recorded at this spot", timeout=TIMEOUT)
    seen, n = set(), int(re.search(r"of (\d+)", line.inner_text()).group(1))
    assert n >= len(ids)
    for _ in range(n):
        seen.add(page.locator("#rx-card h3").inner_text())
        step = page.locator('[data-step="1"]')
        if step.is_disabled():
            break
        step.click()
    assert len(seen) == n and page.errors == []


def test_the_globes_tools_the_switches_and_the_groups_all_do_something(page, base_url, shown):
    open_events(page, base_url)
    api = "window.sattrackReentryGlobe"
    height = lambda: page.evaluate(f"{api}.scene.camera.positionCartographic.height")
    tools = page.locator(".x-rx-gtl")
    spin = tools.locator("button[aria-pressed]")
    before = page.evaluate(f"{api}.spinning()")
    spin.click()
    assert page.evaluate(f"{api}.spinning()") is not before
    if page.evaluate(f"{api}.spinning()"):
        spin.click()
    start = height()
    tools.get_by_role("button", name="Zoom in").click()
    page.wait_for_function(f"() => {api}.scene.camera.positionCartographic.height < {start} * 0.95", timeout=TIMEOUT)
    zoomed = height()
    tools.get_by_role("button", name="Zoom out").click()
    page.wait_for_function(f"() => {api}.scene.camera.positionCartographic.height > {zoomed} * 1.05", timeout=TIMEOUT)
    # colour: the key, the marks and the rows change together
    swatches = lambda: page.locator("#rx-list .x-sw").evaluate_all("els => els.map(e => e.style.background)")
    by_type, key = swatches(), page.locator("#rx-key").inner_text()
    page.locator("[data-by=how]").click()
    assert swatches() != by_type and page.locator("#rx-key").inner_text() != key and "Fell by itself" in page.locator("#rx-key").inner_text()
    page.locator("[data-by=type]").click()
    assert swatches() == by_type
    # the card's tabs
    texts = set()
    for tab in page.locator("#rx-card [role=tab]").all():
        tab.click()
        expect(tab).to_have_attribute("aria-selected", "true")
        texts.add(page.locator("#rx-pane").inner_text())
    assert len(texts) == page.locator("#rx-card [role=tab]").count() >= 2
    # grouping: every way adds up to the whole
    for group in ("type", "who", "how", "when"):
        page.locator(f"[data-group={group}]").click()
        expect(page.locator(f"[data-group={group}]")).to_have_attribute("aria-pressed", "true")
        more = page.locator("[data-more]")
        if more.count():
            more.click()
        assert sum(int(t.replace(",", "")) for t in page.locator("#rx-list .x-re-gh span").all_inner_texts()) == shown["total"], group
    long = page.locator("#rx-list [data-full]").first
    if long.count():
        n = page.locator("#rx-list [data-key]").count()
        long.click()
        assert page.locator("#rx-list [data-key]").count() > n
    head = page.locator("#rx-list .x-re-gh[aria-expanded=true]").first
    head.click()
    assert page.locator("#rx-list .x-re-gh[aria-expanded=true]").count() == 0
    assert page.errors == []


def test_a_search_offers_every_year_and_lands_on_the_best_match(page, base_url):
    open_events(page, base_url)
    page.locator("#rx-find").fill("skylab")                         # nothing in the past 12 months: it looks at every year itself
    expect(page.locator("#rx-card h3")).to_contain_text("Skylab", timeout=TIMEOUT)
    expect(page.locator("[data-f=w]")).to_have_value("all")
    page.locator("[data-f=w]").select_option("y1")                  # a period picked by hand is kept, even when nothing is in it
    expect(page.locator("#rx-list")).to_contain_text("Nothing matches those filters.", timeout=TIMEOUT)
    expect(page.locator("[data-f=w]")).to_have_value("y1")
    page.locator("[data-every-year]").click()
    expect(page.locator("#rx-card h3")).to_contain_text("Skylab", timeout=TIMEOUT)
    page.locator("#rx-find").fill("")
    page.locator("[data-f=w]").select_option("y1")
    page.locator("#rx-find").fill("starlink")
    page.locator("[data-every-year]").click(timeout=TIMEOUT)
    expect(page.locator("[data-f=w]")).to_have_value("all")
    expect(page.locator("[data-every-year]")).to_have_count(0)
    page.locator("#rx-find").fill("nothing is called this")
    expect(page.locator("#rx-list")).to_contain_text("Nothing matches those filters.", timeout=TIMEOUT)
    page.locator("#rx-list [data-reset]").click()
    expect(page.locator("#rx-find")).to_have_value("")
    assert page.errors == []


def test_an_objects_page_opens_the_list_at_itself(page, base_url):
    page.route("**/data/history/*.json", lambda r: r.fulfill(json=None))   # the sample has no height history
    page.goto(base_url + "/re-entries/6633", wait_until="domcontentloaded")
    page.get_by_role("link", name="See it among all re-entries").click(timeout=TIMEOUT)
    expect(page.locator("#rx-card h3")).to_contain_text("Skylab", timeout=GLOBE_TIMEOUT)
    page.locator("[data-to-list]").click()                          # its decade opens in full
    expect(page.locator("#rx-list [data-on] b")).to_have_text("Skylab")
    assert page.errors == []


FITS = """() => {
  const W = document.documentElement.clientWidth, bad = [];
  if (document.scrollingElement.scrollWidth > W) bad.push('page ' + document.scrollingElement.scrollWidth + '>' + W);
  for (const e of document.querySelectorAll('.x-re-nb *, #fx-what *')) {
    const r = e.getBoundingClientRect(), box = e.closest('.x-re-nb, #fx-what').getBoundingClientRect();
    if (!r.width || e.closest('svg')) continue;
    if (r.right > box.right + 1 || r.left < box.left - 1 || e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible')
      bad.push(e.tagName + '.' + e.className + ' ' + Math.round(r.right));
  }
  return bad;
}"""


def test_an_objects_weight_and_size_fit_at_every_width(browser, base_url):
    """Only a browser shows it: the weight with its ⓘ and the Size row, or "Not recorded", stay inside their boxes at 320, 390, 768
    and 1366 px; the drawing's caption leaves the sizes to the Size row; the ⓘ opens."""
    past = records_of("reentries_past")
    bare = int(past[past["mass_kg"].isna() & past["length_m"].isna() & past["diameter_m"].isna() & past["satcat_id"].notna()]["satcat_id"].iloc[0])
    pg = browser.new_page(viewport={"width": 1366, "height": 800})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.route("**/data/history/*.json", lambda r: r.fulfill(json=None))   # the sample has no height history
    for sid, size in ((6633, "36.1 m long, 6.6 m wide"), (bare, "Not recorded")):
        pg.goto(f"{base_url}/events/reentries/{sid}", wait_until="domcontentloaded")
        row = pg.locator("#fx-what .x-re-facts > div", has_text="Size")
        expect(row.locator("dd")).to_contain_text(size, timeout=TIMEOUT)
        if sid == 6633:
            expect(pg.locator("#fx-sketch figcaption")).to_have_text(re.compile(r"^Drawn to scale, beside a person 1\.7 m tall\."), timeout=TIMEOUT)
            expect(pg.locator(".x-re-nb dt", has_text="weight").locator(".x-re-in")).to_be_visible()
        else:
            expect(pg.locator("#fx-what .x-re-facts > div", has_text="Weight").locator("dd")).to_contain_text("Not recorded")
        for width in (1366, 768, 390, 320):
            pg.set_viewport_size({"width": width, "height": 800})
            pg.wait_for_function(f"() => document.documentElement.clientWidth <= {width}")
            assert pg.evaluate(FITS) == [], (sid, width)
        note = row.locator(".x-re-in")                                      # the ⓘ works at phone width
        note.click()
        expect(note).to_have_attribute("aria-expanded", "true")
        pg.set_viewport_size({"width": 1366, "height": 800})
    assert errors == []
    pg.close()


@pytest.mark.parametrize("width", [1366, 390])
def test_a_big_objects_photo_moves_nothing_when_it_arrives(page, base_url, width):
    """The card keeps its photo's place. One that grew as the photo came, with the page still scrolling to it, ended behind the top bar."""
    page.set_viewport_size({"width": width, "height": 844})
    held = []
    page.route("**/static/reentries/16609.jpg", lambda route: held.append(route))
    open_events(page, base_url)
    page.locator("#fx-big").scroll_into_view_if_needed()
    page.locator("#fx-big-find").fill("mir")
    page.locator('#fx-big-list button[data-big="16609"]').click()
    photo = page.locator("#fx-big-card img")
    expect(photo).to_have_attribute("src", "/static/reentries/16609.jpg")
    assert in_sight(page, "#fx-big-card h3")
    for _ in range(40):   # the browser asks for it once the card is near the screen
        if held:
            break
        page.wait_for_timeout(250)
    assert held and not photo.evaluate("e => e.complete && e.naturalWidth > 0")
    # places on the page, not on the screen: a scroll's last pixel is not the photo's doing
    boxes = """() => [...['#fx-big-card', '#fx-big-card h3', '#fx-big-card img', '#fx-big-find'].map((q) => { const r = document.querySelector(q).getBoundingClientRect();
        return [r.top + scrollY, r.width, r.height]; }), [document.documentElement.scrollHeight]].flat()"""
    before = page.evaluate(boxes)
    assert before[8] > 150   # the photo's place, before the photo
    held[0].continue_()
    page.wait_for_function("() => document.querySelector('#fx-big-card img').naturalWidth > 0", timeout=TIMEOUT)
    assert page.evaluate(boxes) == pytest.approx(before, abs=0.6)


@pytest.mark.parametrize("visitor", [False, True])
def test_a_scroll_cut_short_still_ends_at_the_card_unless_the_visitor_took_over(page, base_url, visitor):
    """The browser stops the smooth scroll after its first step: the page goes on to the card, but never against the visitor."""
    open_events(page, base_url)
    page.locator("#fx-big").scroll_into_view_if_needed()
    page.locator("#fx-big-find").fill("mir")
    row = page.locator('#fx-big-list button[data-big="16609"]')
    row.scroll_into_view_if_needed()
    page.evaluate("""(visitor) => { const by = window.scrollBy; window.scrollBy = function (o) { window.scrollBy = by; by.call(this, o);
        requestAnimationFrame(() => { scrollTo({ top: scrollY, behavior: 'instant' }); window.__cut = scrollY; if (visitor) dispatchEvent(new WheelEvent('wheel')); }); }; }""", visitor)
    row.click()
    expect(page.locator("#fx-big-card h3")).to_have_text("Mir")
    page.wait_for_function("() => window.__cut !== undefined")
    arrived(page)
    if visitor:
        page.wait_for_timeout(1000)
        assert abs(page.evaluate("scrollY - window.__cut")) <= 1
    else:
        assert abs(page.evaluate("scrollY - window.__cut")) > 50   # it had been cut short
        assert in_sight(page, "#fx-big-card h3")


def test_the_biggest_objects_have_a_map_a_card_a_search_and_a_list(page, base_url):
    open_events(page, base_url)
    page.locator("#fx-big").scroll_into_view_if_needed()
    expect(page.locator("#fx-big-card h3")).to_have_text("Skylab", timeout=TIMEOUT)
    past = records_of("reentries_past")
    for tonnes in (10, 5, 2, 1):
        button = page.locator(f'[data-floor="{tonnes * 1000}"]')
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
        n = int(re.search(r" of ([\d,]+)", button.locator("span").inner_text()).group(1).replace(",", ""))
        heavy = past[(past["mass_kg"] >= tonnes * 1000) & past["reentry_status_code"].isin(["R", "D"]) & (past["satellite_program_display_name"] != "Starlink")]
        assert len(heavy) - (heavy["sat_type"].str.startswith("PH")).sum() <= n <= len(heavy)
        assert f"of {n:,} with a recorded place" in page.locator("#fx-big-n").inner_text()
    page.locator("#fx-big-find").fill("mir")
    row = page.locator("#fx-big-list [data-big]").first
    name = row.locator("b").inner_text()
    row.click()
    expect(page.locator("#fx-big-card h3")).to_have_text(name)
    assert in_sight(page, "#fx-big-card h3")
    page.locator('[data-big-step="1"]').click()
    expect(page.locator("#fx-big-card h3")).not_to_have_text(name)
    page.locator("#fx-big-find").fill("")
    before = page.locator("#fx-big-list [data-big]").count()
    page.locator("[data-big-more]").click()
    assert page.locator("#fx-big-list [data-big]").count() > before
    for key in ("k", "y", "h"):
        base = page.locator("#fx-big-list .x-hint").inner_text()
        page.locator(f'[data-big-f="{key}"]').select_option(index=1)
        assert page.locator("#fx-big-list").inner_text() != base
        page.locator(f'[data-big-f="{key}"]').select_option("")
    # a mark on the map: pressing where Skylab's is, with another object open, opens Skylab
    page.locator('[data-floor="10000"]').click()
    page.locator("#fx-big-find").fill("skylab")
    page.locator("#fx-big-list [data-big]", has=page.locator("b", has_text=re.compile("^Skylab$"))).click()
    page.locator('[data-big-step="1"]').click()
    expect(page.locator("#fx-big-card h3")).not_to_have_text("Skylab")
    page.locator("#fx-big-list [data-big]", has=page.locator("b", has_text=re.compile("^Skylab$"))).click()
    page.wait_for_timeout(700)
    spot = "(() => { const c = document.querySelector('#fx-big-map circle').getBoundingClientRect(); return [c.x + c.width / 2 + scrollX, c.y + c.height / 2 + scrollY]; })()"
    x, y = page.evaluate(spot)
    page.locator('[data-big-step="1"]').click()
    page.locator("#fx-big-map").scroll_into_view_if_needed()
    page.wait_for_timeout(700)
    page.mouse.click(x - page.evaluate("scrollX"), y - page.evaluate("scrollY"))
    expect(page.locator("#fx-big-card h3")).to_have_text("Skylab")
    expect(page.locator("#fx-big-card h3")).to_be_visible()
    assert page.errors == []


@pytest.mark.parametrize("width", [390, 320])
def test_on_a_phone_the_globe_and_its_card_are_seen_together(browser, base_url, width):
    pg = browser.new_page(viewport={"width": width, "height": 844 if width == 390 else 640}, is_mobile=True, has_touch=True)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    open_events(pg, base_url)
    pg.locator("#rx-list [data-key]").nth(3).tap()
    assert in_sight(pg, ".x-rx-gbox") and in_sight(pg, "#rx-card .x-re-cap")
    assert errors == []
    pg.close()


@pytest.mark.parametrize("width", [1366, 1024, 768, 360])
def test_every_switch_label_fits_its_button(browser, base_url, width):
    phone = width < 600
    pg = browser.new_page(viewport={"width": width, "height": 844}, is_mobile=phone, has_touch=phone)
    open_events(pg, base_url)
    out = pg.evaluate(LABELS_FIT, {"sel": ".x-re-seg button", "within": ".x-panel"})
    out["bad"] = [b for b in out["bad"] if b[0] not in ("unequal cells",)]   # these cells are as wide as their words
    assert out["n"] >= 6 and out["bad"] == [], out
    pg.close()
