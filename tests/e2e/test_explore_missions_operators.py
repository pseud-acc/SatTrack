"""Missions and operators in the browser (D-114, the owner's pick "B2" of 22 Dec 2026), on the sample, headless Chromium.

- No text in the figures strip or the grid overflows its box, and the page never scrolls sideways, at 1440, 1280,
  1024, 768, 390, 360 and 320 px (owner's rule: text never overflows). On a phone the grid scrolls sideways inside its
  panel with the operator names staying put.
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
WIDTHS = [1440, 1280, 1024, 768, 390, 360, 320]

# Every element with text of its own in the strip and the grid panel: its text must sit inside its box (the nearest
# block-level box, for inline text), and that box must not overflow. Elements hidden from view (a closed fold, the
# screen-reader caption) are skipped.
OVERFLOWS = """() => {
  const bad = [];
  const roots = [...document.querySelectorAll('#pane-missions-now .x-figs, #missions-grid')];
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
            sideways = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            if bad or sideways > 1:
                problems[width] = {"sideways": sideways, "overflow": bad[:8]}
        assert problems == {}
    finally:
        context.close()


@pytest.mark.parametrize("width", [390, 320])
def test_on_a_phone_the_grid_scrolls_inside_its_panel_and_names_stay(browser, base_url, width):
    context = browser.new_context(viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True)
    try:
        pg = context.new_page()
        open_page(pg, base_url)
        scroller = pg.locator("#missions-grid .x-mgscroll")
        assert scroller.evaluate("e => e.scrollWidth > e.clientWidth")   # the grid is wider than the phone
        name = pg.locator("#missions-grid tbody th.x-mg-nm").first
        before = name.bounding_box()["x"]
        scroller.evaluate("e => { e.scrollLeft = 200; }")
        pg.wait_for_timeout(100)
        assert scroller.evaluate("e => e.scrollLeft") > 0
        assert abs(name.bounding_box()["x"] - before) <= 1   # sticky operator names
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
    finally:
        context.close()


def dot_for(pg, operator, mission_label):
    """The dot in the operator's row under the mission's column, by the header's text."""
    heads = pg.locator("#missions-grid thead th").all_inner_texts()
    col = [h.strip() for h in heads].index(mission_label)   # the first header is the names column
    row = pg.locator("#missions-grid tbody tr").filter(has=pg.locator("th.x-mg-nm", has_text=operator)).first
    return row.locator("td").nth(col - 1).locator("svg.x-mgdot")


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


def test_the_old_operators_address_lands_on_missions_and_operators(page, base_url):
    page.goto(base_url + "/explore/operators", wait_until="domcontentloaded")
    expect(page.locator(".x-ptitle")).to_have_text("Missions and operators", timeout=TIMEOUT)
    assert page.url.split("?")[0].endswith("/explore/missions")
    assert page.errors == []
