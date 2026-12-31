"""Missions and operators in the browser (D-114, the owner's pick "B2" of 22 Dec 2026), on the sample, headless Chromium.

- No text in the summary or the grid overflows its box, and the page never scrolls sideways, at 1440, 1280,
  1024, 901, 768, 390, 360 and 320 px (owner's rule: text never overflows or is cut). Below the width where the full grid
  fits (the owner's pick "phone-grid B"), the grid fits its panel with no sideways scrolling: every column header is
  inside the panel, no text is ellipsised, and operator names wrap between words, never inside one.
- The summary strip (D-127): its segments fill it, and each shows its mission's figures on focus. No colour in the
  summary is one the grid uses for a kind of operator, and each kind's heading is a band in its colour.
- A dot shows its operator, count and mission on hover, on keyboard focus and on a tap; the count of the largest
  operator's dot in the largest mission's column is counted here with plain pandas.
- The old Operators address lands on this page.
"""
import gzip
import json

import pandas as pd
import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR, objects_sample

TIMEOUT = 20_000
PATH = "/explore/missions"
WIDTHS = [1440, 1280, 1024, 901, 768, 390, 360, 320]

# Every element with text of its own in the strip and the grid panel: its text must sit inside its box (the nearest
# block-level box, for inline text), and that box must not overflow. Elements hidden from view (a closed fold, the
# screen-reader caption) are skipped.
OVERFLOWS = """() => {
  const bad = [];
  const roots = [...document.querySelectorAll('#pane-missions-now .x-mgsum, #missions-grid')];
  for (const root of roots) for (const el of [root, ...root.querySelectorAll('*')]) {
    if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    if (el.closest('.x-mg-cap') || el.getClientRects().length === 0) continue;
    const fold = el.closest('details');
    if (fold && !fold.open && el.tagName !== 'SUMMARY' && !el.closest('summary')) continue;
    let box = el;
    while (getComputedStyle(box).display === 'inline') box = box.parentElement;
    const name = (el.className.baseVal !== undefined ? el.className.baseVal : el.className) + ': ' + el.textContent.trim().slice(0, 40);
    if (box.scrollWidth > box.clientWidth + 1 || box.scrollHeight > box.clientHeight + 1) bad.push('box overflows ' + name);
    const range = document.createRange(); range.selectNodeContents(el);
    const t = range.getBoundingClientRect(), b = box.getBoundingClientRect();
    if (t.left < b.left - 1 || t.right > b.right + 1 || t.top < b.top - 1 || t.bottom > b.bottom + 1) bad.push('text outside ' + name);
  }
  return bad;
}"""


@pytest.fixture(scope="module")
def expected():
    """The largest operator by working satellites, the largest mission, and how many of that operator's working
    satellites have that mission: plain pandas over the sample's datasets."""
    objects = objects_sample()
    details = pd.DataFrame(json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))["records"])
    column = "operator_group_name" if "operator_group_name" in details else "operator_name"
    w = objects[(objects["object_type"] == "PAYLOAD") & (objects["operational_status"] == "Active")]
    w = w.drop(columns=[column], errors="ignore").merge(details[["satcat_id", column]], on="satcat_id", how="left")
    w = w[w[column].notna()]
    ops = w[column].value_counts()
    top = sorted(ops[ops == ops.max()].index)[0]
    jobs = w[["satcat_id", column, "mission_category_labels"]].explode("mission_category_labels").dropna()
    jobs["col"] = jobs["mission_category_labels"].where(~jobs["mission_category_labels"].str.startswith("Meteorology"), "Weather")
    jobs = jobs.drop_duplicates(["satcat_id", "col"])
    size = jobs.groupby("col").size()
    mission = sorted(size.index, key=lambda c: (-size[c], c))[0]
    count = int(((jobs[column] == top) & (jobs["col"] == mission)).sum())
    return {"operator": top, "mission": mission, "count": count}


def open_page(pg, base_url):
    pg.goto(base_url + PATH, wait_until="domcontentloaded")
    expect(pg.locator("#missions-grid .x-mgrid")).to_be_visible(timeout=TIMEOUT)


def test_no_text_overflows_and_no_sideways_page_scroll_at_any_width(browser, base_url):
    context = browser.new_context(viewport={"width": WIDTHS[0], "height": 900})
    try:
        pg = context.new_page()
        open_page(pg, base_url)
        problems = {}
        for width in WIDTHS:
            pg.set_viewport_size({"width": width, "height": 900})
            pg.wait_for_timeout(150)   # layout settles (container queries)
            bad = pg.evaluate(OVERFLOWS)
            # one page resized through the widths, which the site sweep (a fresh load at each size) does not do
            sideways = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            if bad or sideways > 1:
                problems[width] = {"sideways": sideways, "overflow": bad[:8]}
        assert problems == {}
    finally:
        context.close()


# Below this width the full grid no longer fits its panel and is squeezed to fit (assets/08_explore_more.css)
FITS = """() => {
  const panel = document.querySelector('#missions-grid'), scroller = panel.querySelector('.x-mgscroll'), p = panel.getBoundingClientRect();
  const out = {panelScroll: panel.scrollWidth - panel.clientWidth, gridScroll: scroller.scrollWidth - scroller.clientWidth,
               headersOutside: [], ellipsis: [], splitWords: [], upright: []};
  panel.querySelectorAll('thead .x-mg-ph').forEach(h => {
    const r = h.getBoundingClientRect();
    if (r.left < p.left - 1 || r.right > p.right + 1 || r.top < p.top - 1) out.headersOutside.push(h.textContent);
    out.upright.push(getComputedStyle(h).writingMode);
  });
  panel.querySelectorAll('*').forEach(el => { if (getComputedStyle(el).textOverflow === 'ellipsis') out.ellipsis.push(el.textContent.slice(0, 30)); });
  panel.querySelectorAll('tbody th.x-mg-nm').forEach(th => {
    for (const node of th.childNodes) {
      if (node.nodeType !== 3) continue;
      // a word: a run between spaces or after a hyphen (where a line may break, as in "INMARSAT-Ltd")
      for (const m of node.textContent.matchAll(/[^\s-]+-?/g)) {
        const r = document.createRange(); r.setStart(node, m.index); r.setEnd(node, m.index + m[0].length);
        const lines = new Set([...r.getClientRects()].map(c => Math.round(c.top)));
        if (lines.size > 1) out.splitWords.push(m[0]);
      }
    }
  });
  return out;
}"""


@pytest.mark.parametrize("width", [390, 360, 320])
def test_on_a_phone_the_whole_grid_fits_its_panel(browser, base_url, width):
    context = browser.new_context(viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True)
    try:
        pg = context.new_page()
        open_page(pg, base_url)
        got = pg.evaluate(FITS)
        assert got["panelScroll"] == 0 and got["gridScroll"] == 0, got   # no sideways scrolling, page or panel
        assert got["headersOutside"] == [] and got["ellipsis"] == [] and got["splitWords"] == [], got
        assert set(got["upright"]) == {"vertical-rl"}   # mission names written upright over the columns
        # (the page itself no wider than the phone as it opens: the site sweep, tests/e2e/test_site_sweep.py)
        # every column is on screen: the last header and the last cell of the last row sit inside the panel
        panel = pg.locator("#missions-grid").bounding_box()
        last = pg.locator("#missions-grid .x-mgrid tbody tr:last-child td").last.bounding_box()
        assert last["x"] + last["width"] <= panel["x"] + panel["width"] + 1
        # long operator names wrap onto more lines (the row grows) rather than being cut
        heights = pg.evaluate("[...document.querySelectorAll('#missions-grid tbody th.x-mg-nm')].map(t => t.scrollHeight <= t.clientHeight + 1)")
        assert all(heights)
    finally:
        context.close()


def test_the_full_grid_shows_where_it_fits(browser, base_url):
    """At 1280 px the grid keeps its slanted labels and full-size dots, and still needs no sideways scrolling."""
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    try:
        pg = context.new_page()
        open_page(pg, base_url)
        got = pg.evaluate(FITS)
        assert got["gridScroll"] <= 1 and got["panelScroll"] <= 1
        assert set(got["upright"]) == {"horizontal-tb"}
        expect(pg.locator("#missions-grid circle.x-mg-wide").first).to_be_visible()
        expect(pg.locator("#missions-grid circle.x-mg-narrow").first).to_be_hidden()
    finally:
        context.close()


def mission_colours_are_not_operator_colours_and_kind_headings_are_bands(page):
    """Owner-reported: the missions' colours are not the operator kinds', and the kind headings are bands. Read from
    the page as it opens, before any pointer is on it (its own test until 31 Dec 2026; one load now, D-145)."""
    got = page.evaluate("""() => {
        const bg = e => getComputedStyle(e).backgroundColor;
        return {missions: [...document.querySelectorAll('.x-mgstrip .x-mgseg')].map(bg),
                edges: [...document.querySelectorAll('.x-mgmix .x-mgcard')].map(e => getComputedStyle(e).borderLeftColor),
                kinds: [...document.querySelectorAll('#missions-grid circle.x-mg-wide:not(.x-mg-dash)')].map(e => getComputedStyle(e).color),
                bands: [...document.querySelectorAll('#missions-grid .x-mg-gh th')].map(bg),
                shares: [...document.querySelectorAll('#missions-grid .x-mg-gh strong')].map(e => getComputedStyle(e).color),
                title: getComputedStyle(document.querySelector('.x-ptitle')).color,
                panel: bg(document.querySelector('#missions-grid'))}; }""")
    assert got["missions"] == got["edges"] and len(set(got["missions"])) == len(got["missions"])
    assert got["kinds"] and not set(got["missions"]) & set(got["kinds"])
    assert len(set(got["bands"])) == len(got["bands"]) and got["panel"] not in got["bands"]
    assert set(got["shares"]) == {got["title"]}   # the share is in the full text colour, not the grid's grey


def test_the_summary_strip_fills_its_width_and_shows_figures_on_focus_and_hover(page, base_url):
    open_page(page, base_url)
    mission_colours_are_not_operator_colours_and_kind_headings_are_bands(page)
    sums = page.evaluate("""() => { const s = document.querySelector('.x-mgstrip'), segs = [...s.querySelectorAll('.x-mgseg')];
        const gap = parseFloat(getComputedStyle(s).columnGap) || 0;
        return {strip: s.getBoundingClientRect().width, segs: segs.map(e => e.getBoundingClientRect().width), gap}; }""")
    assert sums["segs"] and min(sums["segs"]) >= 4   # the smallest mission is still a visible sliver
    assert sum(sums["segs"]) + sums["gap"] * (len(sums["segs"]) - 1) == pytest.approx(sums["strip"], abs=1)
    segs = page.locator(".x-mgstrip .x-mgseg")
    for i in range(segs.count()):
        seg = segs.nth(i)
        want = [part for part in seg.get_attribute("data-tip").split("|")]
        seg.focus()
        assert tip_lines(page) == want
        assert seg.get_attribute("aria-label") == ", ".join(want)
    segs.first.hover()
    assert tip_lines(page)[0] == segs.first.get_attribute("data-tip").split("|")[0]
    assert page.errors == []


def dot_for(pg, operator, mission_label):
    """The cell of the operator's row under the mission's column, by the header's text."""
    heads = pg.locator("#missions-grid thead th").all_inner_texts()
    col = [h.strip() for h in heads].index(mission_label)   # the first header is the names column
    row = pg.locator("#missions-grid tbody tr").filter(has=pg.locator("th.x-mg-nm", has_text=operator)).first
    return row.locator("td").nth(col - 1)   # the whole cell is the target


SHORT = {"Imaging (optical)": "Optical imaging", "Imaging (radar)": "Radar imaging", "Technology and training": "Technology",
         "Scientific studies": "Science", "Earth observing science": "Earth science", "Missile early warning": "Missile warning"}


def tip_lines(pg):
    tip = pg.locator("#st-x-tip")
    expect(tip).to_be_visible()
    return [line.strip() for line in tip.inner_text().splitlines() if line.strip()]


def test_a_dot_shows_operator_count_and_mission_on_hover_and_keyboard_focus(page, base_url, expected):
    open_page(page, base_url)
    label = SHORT.get(expected["mission"], expected["mission"])
    want = [expected["operator"], f"{expected['count']:,} working satellite{'' if expected['count'] == 1 else 's'}", f"Mission: {label}"]
    dot = dot_for(page, expected["operator"], label)
    dot.hover()
    assert tip_lines(page) == want
    page.mouse.move(2, 2)   # away: the card goes
    expect(page.locator("#st-x-tip")).to_be_hidden()
    dot.focus()   # by keyboard: the same card, beside the dot
    assert tip_lines(page) == want
    page.keyboard.press("Tab")   # the next dot takes the card
    focused = page.evaluate("document.activeElement.getAttribute('data-tip')")
    assert focused and tip_lines(page)[0] == focused.split("|")[0]
    page.keyboard.press("Escape")
    expect(page.locator("#st-x-tip")).to_be_hidden()
    assert page.errors == []


def test_a_tap_on_a_dot_shows_its_figures_on_a_phone(browser, base_url, expected):
    context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    try:
        pg = context.new_page()
        open_page(pg, base_url)
        label = SHORT.get(expected["mission"], expected["mission"])
        dot_for(pg, expected["operator"], label).tap()
        assert tip_lines(pg)[0] == expected["operator"]
    finally:
        context.close()


# The old /explore/operators address: a 301 to /explore/missions with its query kept, and the Missions page drawn when it
# is reached inside the app, are both checked without a browser (tests/app/test_explore.py
# test_operators_address_redirects_permanently_to_missions, tests/app/test_pages.py
# test_the_old_operators_page_shows_missions_and_operators_inside_the_app); its browser test went on 31 Dec 2026 (D-145).
