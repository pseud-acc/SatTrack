"""The re-entry pages in the browser (D-075, D-077; look refresh, owner's picks B3 and C3 + D1 + P4, 13 Dec 2026).

Re-entries in numbers (/explore/reentries): every switch changes what the page shows (no dead controls), the median is
labelled "median: ..." with a hover card, the land or sea switch shows the other set of figures, hovering the glow
names the places within 500 km, and the page fits a phone.

Re-entered objects (/explore/reentries/history): the globe starts; the filters are multi-select (every button lit =
shown, tap to hide) and drive the globe, the list and every count; turning off a group's last button turns the group
back on with a message; a mark or a row opens the object's card (a corner card on a laptop, a panel under the globe on
a phone) and Esc or x closes it; the list groups by when, type or how. Expected counts come from the sample's
reentries_recent dataset with pandas.
"""
import gzip
import json

import pandas as pd
import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR

TIMEOUT = 20_000
GLOBE_TIMEOUT = 60_000


@pytest.fixture(scope="module")
def recent():
    df = pd.DataFrame(json.loads(gzip.decompress((APP_DATA_DIR / "reentries_recent.json.gz").read_bytes()))["records"])
    df["kind"] = df["sat_type_class"].replace({"C": "D"})
    return df


# ---- Re-entries in numbers -----------------------------------------------------------------------------------------

def open_numbers(page, base_url):
    page.goto(base_url + "/explore/reentries", wait_until="domcontentloaded")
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
    pg.goto(base_url + "/explore/reentries", wait_until="domcontentloaded")
    expect(pg.locator(".x-ptitle")).to_have_text("Re-entries in numbers", timeout=TIMEOUT)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    expect(pg.locator(".x-chart.x-narrow").first).to_be_visible()
    pg.close()


# ---- Re-entered objects --------------------------------------------------------------------------------------------

def open_events(pg, base_url):
    pg.goto(base_url + "/explore/reentries/history", wait_until="domcontentloaded")
    expect(pg.locator(".x-ptitle")).to_have_text("Re-entered objects", timeout=TIMEOUT)
    pg.wait_for_function("() => window.sattrackReentryGlobe && window.sattrackReentryGlobe.ready", timeout=GLOBE_TIMEOUT)


def counts(pg, where=".x-rx-gband"):
    return pg.evaluate(f"""Object.fromEntries([...document.querySelectorAll('{where} .x-rx-fseg button')]
        .map(b => [b.closest('[aria-label]').getAttribute('aria-label').split(':')[0] + ':' + b.dataset.k,
                   [b.getAttribute('aria-pressed'), (b.querySelector('.x-rx-ct') || b.closest('.x-rx-fgrp').querySelector('.x-rx-ct')).textContent]]))""")


def test_the_about_panel_comes_straight_after_the_intro_folded(page, base_url):
    open_events(page, base_url)
    order = page.evaluate("""[...document.querySelectorAll('.x-ptitle, .x-rx-evlede, #rx-about, .x-rx-gbox')]
        .map(e => e.className || e.id)""")
    assert [o.split()[0] for o in order] == ["x-ptitle", "x-plede", "x-rx-about", "x-rx-gbox"]
    assert page.locator("#rx-about").get_attribute("open") is None
    assert page.errors == []


def test_the_filters_drive_the_list_and_every_count(page, base_url, recent):
    open_events(page, base_url)
    api = "window.sattrackReentryGlobe"
    assert page.evaluate(f"{api}.rows()") == len(recent)
    by_kind = recent["kind"].value_counts().to_dict()
    c = counts(page)
    for k, label in (("P", "Object type:P"), ("R", "Object type:R"), ("D", "Object type:D")):
        assert c[label] == ["true", f"{by_kind.get(k, 0):,}"], label
    # tap to hide: payloads go from the list, the globe's count and the summary
    page.locator(".x-rx-gband button[data-k='P']").first.click()
    expect(page.locator(".x-rx-gband button[data-k='P']").first).to_have_attribute("aria-pressed", "false")
    rest = recent[recent["kind"] != "P"]
    assert page.evaluate(f"{api}.rows()") == len(rest)
    assert page.evaluate(f"{api}.shown") == int(rest[["descent_longitude", "descent_latitude"]].notna().all(axis=1).sum())
    expect(page.locator(".x-rx-fsum")).to_contain_text(f"{len(rest):,} of {len(recent):,}")
    expect(page.locator(".x-rx-freset")).to_be_visible()
    # turning off the group's last lit button turns the whole group back on, and says so
    for k in ("R", "D"):
        page.locator(f".x-rx-gband button[data-k='{k}']").first.click()
    assert page.evaluate(f"{api}.rows()") == len(recent)
    expect(page.locator(".x-rx-toast")).to_contain_text("back on")
    assert all(v[0] == "true" for k, v in counts(page).items() if k.startswith("Object type"))
    assert page.errors == []


def test_a_mark_opens_its_card_and_esc_closes_it(page, base_url):
    open_events(page, base_url)
    page.locator(".x-rx-gbox").scroll_into_view_if_needed()
    page.locator(".x-rx-gtl button[aria-pressed]").click()        # pause the turning globe
    page.wait_for_timeout(500)
    point = page.evaluate("""(() => { const S = window.sattrackReentryGlobe, b = document.querySelector('.x-rx-gl').getBoundingClientRect();
        for (let i = 0; i < S.recs; i++) { const p = S.screenOf(i);
          if (p && p.x > b.left + 160 && p.x < b.right - 160 && p.y > b.top + 120 && p.y < b.bottom - 160) return [p.x, p.y]; }
        return null; })()""")
    assert point, "no mark in the clear middle of the globe"
    page.mouse.click(*point)
    card = page.locator(".x-rx-gcard:not(.x-rx-ppan)")
    expect(card).to_be_visible()
    name = page.evaluate("window.sattrackReentryGlobe.selected")
    assert name and name in card.inner_text()
    # its name on the globe is theme B's selection (owner, 13 Dec 2026: no flat teal box): a slate panel with light
    # text and a blue ring, beside its mark
    lab = page.locator(".x-rx-sellab")
    expect(lab).to_be_visible()
    expect(lab).to_have_text(name)
    look = page.evaluate("""() => { const l = getComputedStyle(document.querySelector('.x-rx-sellab')), root = getComputedStyle(document.documentElement);
        const rgb = (v) => { const e = document.createElement('i'); e.style.color = v; document.body.append(e); const c = getComputedStyle(e).color; e.remove(); return c; };
        return { ring: l.borderTopColor, accentHi: rgb(root.getPropertyValue('--st-accent-hi')), text: l.color, fg: rgb(root.getPropertyValue('--st-fg')),
                 bg: l.backgroundImage + ' ' + l.backgroundColor, panel: rgb(root.getPropertyValue('--st-panel')), font: l.fontFamily }; }""")
    assert look["ring"] == look["accentHi"] and look["text"] == look["fg"], look
    assert look["panel"] in look["bg"] and "IBM Plex Sans" in look["font"], look
    box = lab.bounding_box()
    gap = max(box["x"] - point[0], point[0] - (box["x"] + box["width"]), box["y"] - point[1], point[1] - (box["y"] + box["height"]), 0)
    assert gap <= 24, (box, point)                                              # beside its mark
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    expect(lab).to_be_hidden()
    assert page.errors == []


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


@pytest.mark.parametrize("width,zoom", [(1366, 1), (1024, 1), (768, 1), (360, 1), (360, 1.15)])
def test_every_filter_label_fits_its_button_on_one_line(browser, base_url, width, zoom):
    """The Show strip's buttons (Payload / Rocket body / Debris; Re-entered / Deorbited / Landed; Starlink), the colour
    switch and Group by, at laptop, tablet and phone widths and with 115% text on a phone (CSS zoom stands in for
    Android's text size, as in test_timebar.py). When the strip is short of room the summary takes a line of its own,
    then the filters move to the Filters sheet, whose groups take aligned rows of equal cells when a row is short of
    room. A label never shrinks, wraps or overlaps, the cells of a group are equal, no group runs out of the globe's
    frame or the sheet, and the summary stays whole."""
    phone = width < 600
    pg = browser.new_page(viewport={"width": width, "height": 844 if phone else 800}, is_mobile=phone, has_touch=phone)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    if zoom != 1:
        pg.add_init_script(f"document.addEventListener('DOMContentLoaded', () => document.documentElement.style.zoom = '{zoom}')")
    open_events(pg, base_url)
    pg.wait_for_timeout(300)
    if pg.locator(".x-rx-fchip").is_visible():
        pg.locator(".x-rx-fchip").click()
        expect(pg.locator(".x-rx-fsheet")).to_be_visible()
    out = pg.evaluate(LABELS_FIT, {"sel": ".x-rx-seg button", "within": ".x-rx-gbox, .x-rx-fsheet, .x-rx-band, .x-rx-legend"})
    assert out["n"] >= 9 and out["bad"] == [], out
    assert pg.locator(".x-rx-slname").first.inner_text().split()[0] == "Starlink"          # the programme's row
    assert pg.locator(".x-rx-slpair").first.inner_text().split() == ["Shown", "Hidden"]
    fsum = pg.evaluate("(() => { const e = document.querySelector('.x-rx-fsum'), g = document.querySelector('.x-rx-gband').getBoundingClientRect(), r = e.getBoundingClientRect();"
                       " return [e.scrollWidth <= e.clientWidth + 0.5, r.left >= g.left - 0.5 && r.right <= g.right + 0.5, e.textContent]; })()")
    assert fsum[0] and fsum[1] and "on the globe" in fsum[2], fsum                # the summary stays whole
    if phone:   # finger-sized
        sizes = pg.evaluate("[...document.querySelectorAll('.x-rx-fsheet .x-rx-fseg button, .x-rx-fchip')].map(b => b.getBoundingClientRect().height)")
        assert sizes and min(sizes) >= 44, sizes
    assert errors == []
    pg.close()


def test_a_row_turns_the_globe_and_the_list_groups_three_ways(page, base_url, recent):
    open_events(page, base_url)
    placed_row = page.locator(".x-rx-row[title='Show it on the globe']").first
    placed_row.click()
    expect(page.locator(".x-rx-gcard:not(.x-rx-ppan)")).to_be_visible()
    expect(placed_row).to_have_attribute("aria-current", "true")
    page.get_by_role("button", name="Object type").last.click()
    heads = page.locator(".x-rx-grp").count()
    assert heads == recent["kind"].nunique()
    page.get_by_role("button", name="How it came down").last.click()
    expect(page.locator(".x-rx-grp").first).to_be_visible()
    assert page.errors == []


def test_on_a_phone_the_card_is_a_panel_under_the_globe(browser, base_url):
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    open_events(pg, base_url)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    wrap = pg.locator(".x-rx-pwrap")
    expect(wrap).to_be_hidden()                                       # no room kept until something is picked
    pg.locator(".x-rx-row[title='Show it on the globe']").first.click()
    expect(wrap).to_be_visible()
    # the panel slides open in 0.22 s: read the gap once it has stopped moving (two readings 100 ms apart agree;
    # a fixed 0.4 s wait measured mid-slide on a slow CI runner and read 3 px)
    gap = pg.evaluate("""() => new Promise(done => {
        const read = () => document.querySelector('.x-rx-ppan').getBoundingClientRect().top
            - document.querySelector('.x-rx-gbox').getBoundingClientRect().bottom;
        let last = read(), t0 = performance.now();
        const tick = () => { const now = read();
            if ((now === last && performance.now() - t0 > 250) || performance.now() - t0 > 5000) return done(now);
            last = now; setTimeout(tick, 100); };
        setTimeout(tick, 100); })""")
    assert round(gap) == 4
    pg.wait_for_timeout(500)                                          # past the guard against the selecting tap
    pg.locator(".x-rx-peekbtn").click()
    expect(pg.locator(".x-rx-ppan .x-rx-mini")).to_be_visible()
    pg.locator(".x-rx-ppan .x-rx-x").first.click()
    expect(wrap).to_be_hidden()
    # the on-globe controls stay small: caption, tools and the filter band within about a fifth of the globe
    share = pg.evaluate("""(() => { const g = document.querySelector('.x-rx-gbox').getBoundingClientRect(); let a = 0;
        for (const s of ['.x-rx-gcap', '.x-rx-gtl', '.x-rx-gband']) { const b = document.querySelector(s).getBoundingClientRect(); a += b.width * b.height; }
        return a / (g.width * g.height); })()""")
    assert share <= 0.22
    assert errors == []
    pg.close()


def test_the_globe_tools_colour_switch_and_list_controls_all_do_something(page, base_url, recent):
    """No dead controls on the Re-entered objects page: Pause / Turn stops and starts the turning globe; + and - zoom;
    Reset view goes back out and closes the card; Colour switches the marks' and the rows' colours; the most common
    programme's button (Starlink in the sample) hides its objects and Reset brings them back; a group's head folds and
    opens it; Show all and Show the first 8 change how many rows a long group shows; the card's "Show in the list" marks
    its row."""
    open_events(page, base_url)
    api = "window.sattrackReentryGlobe"
    height = lambda: page.evaluate(f"{api}.scene.camera.positionCartographic.height")
    tools = page.locator(".x-rx-gtl")
    spin = tools.locator("button[aria-pressed]")
    expect(spin).to_have_attribute("aria-pressed", "true")
    spin.click()
    expect(spin).to_have_attribute("aria-pressed", "false")
    assert page.evaluate(f"{api}.spinning()") is False
    spin.click()
    assert page.evaluate(f"{api}.spinning()") is True
    spin.click()                                                       # paused for the rest
    start = height()
    tools.get_by_role("button", name="Zoom in").click()
    page.wait_for_function(f"() => {api}.scene.camera.positionCartographic.height < {start} * 0.95", timeout=TIMEOUT)
    zoomed = height()
    tools.get_by_role("button", name="Zoom out").click()
    page.wait_for_function(f"() => {api}.scene.camera.positionCartographic.height > {zoomed} * 1.05", timeout=TIMEOUT)
    # a row opens its card; the card's "Show in the list" marks the row; Reset view closes the card
    row = page.locator(".x-rx-row[title='Show it on the globe']").first
    row.click()
    card = page.locator(".x-rx-gcard:not(.x-rx-ppan)")
    expect(card).to_be_visible()
    card.get_by_role("button", name="Show in the list").click()
    expect(page.locator(".x-rx-row[aria-current='true']")).to_have_count(1)
    tools.get_by_role("button", name="Reset view").click()
    expect(card).to_be_hidden()
    assert page.evaluate(f"{api}.selected") is None
    # Colour: type, then how it came down; the rows' swatches follow
    swatch = lambda: page.locator(".x-rx-row .x-rx-sw").evaluate_all("els => els.map(e => e.style.background)")
    by_type = swatch()
    page.locator(".x-rx-cseg button[data-v='how']").click()
    expect(page.locator(".x-rx-cseg button[data-v='how']")).to_have_attribute("aria-pressed", "true")
    assert swatch() != by_type
    page.locator(".x-rx-cseg button[data-v='type']").click()
    assert swatch() == by_type
    # the programme's Hidden button hides its objects; Reset brings them back (Shown | Hidden, owner's pick B2)
    sl = page.locator(".x-rx-gband button[data-k='sl']").first
    family = recent["satellite_program_family"].value_counts().index[0] if "satellite_program_family" in recent else None
    before = page.evaluate(f"{api}.rows()")
    page.locator(".x-rx-gband button[data-k='sl-off']").first.click()
    expect(sl).to_have_attribute("aria-pressed", "false")
    expect(page.locator(".x-rx-gband button[data-k='sl-off']").first).to_have_attribute("aria-pressed", "true")
    after = page.evaluate(f"{api}.rows()")
    assert after < before
    if family is not None:
        assert after == len(recent) - int((recent["satellite_program_family"] == family).sum())
    page.locator(".x-rx-gband .x-rx-freset").click()
    assert page.evaluate(f"{api}.rows()") == before
    # a group's head folds it and opens it again; a group longer than 8 shows 8, then all, then 8
    head = page.locator(".x-rx-ghd").first
    expect(head).to_have_attribute("aria-expanded", "true")
    head.click()
    expect(page.locator(".x-rx-ghd").first).to_have_attribute("aria-expanded", "false")
    expect(page.locator(".x-rx-grp").first.locator(".x-rx-row")).to_have_count(0)
    page.locator(".x-rx-ghd").first.click()
    expect(page.locator(".x-rx-ghd").first).to_have_attribute("aria-expanded", "true")
    long = page.locator(".x-rx-grp", has=page.locator(".x-rx-gfoot:not([hidden])")).first
    if long.count():
        expect(long.locator(".x-rx-row")).to_have_count(8)
        long.get_by_role("button", name="Show all").click()
        n = int(long.locator(".x-rx-ghd .x-rx-badge").inner_text().replace(",", ""))
        expect(long.locator(".x-rx-row")).to_have_count(n)
        long.get_by_role("button", name="Show the first 8").click()
        expect(long.locator(".x-rx-row")).to_have_count(8)
    assert page.errors == []


def test_on_a_phone_the_filters_open_as_a_sheet_and_done_closes_it(browser, base_url):
    """Phones: the filter band is one Filters button; it opens the filter sheet (the same multi-select buttons), whose
    buttons still drive the list, and Done closes it."""
    pg = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    open_events(pg, base_url)
    chip, sheet = pg.locator(".x-rx-fchip"), pg.locator(".x-rx-fsheet")
    expect(chip).to_be_visible()
    expect(sheet).to_be_hidden()
    chip.click()
    expect(sheet).to_be_visible()
    expect(chip).to_have_attribute("aria-expanded", "true")
    before = pg.evaluate("window.sattrackReentryGlobe.rows()")
    sheet.locator("button[data-k='P']").first.click()
    assert pg.evaluate("window.sattrackReentryGlobe.rows()") < before
    sheet.get_by_role("button", name="Done").click()
    expect(sheet).to_be_hidden()
    expect(chip).to_have_attribute("aria-expanded", "false")
    assert errors == []
    pg.close()
