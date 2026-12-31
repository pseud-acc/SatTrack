"""Browser journeys for the Explore Over time tab (D-109; app/core/explore_over_time.py, assets/09_explore_over_time.js),
on Countries, at 1280 px and at a 390 px phone: the tabs switch and follow the address (?view=over-time), the measure
chips switch the chart, the hover card's figures for a year match the sample's history_yearly (worked out here with
plain json, not the app's code), the arrow keys step through the years, the small charts read "YEAR: N", nothing
overlaps, there is no sideways scrolling, and every control does something. Then Missions, and Launches with its By
rocket rows (the order they first led, the shared tooltip on focus and pointer, the arrow keys, and no overflow at
eight widths with a 24-character rocket name). Headless Chromium only."""
import gzip
import json
import re
from collections import defaultdict

import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR

TIMEOUT = 60_000
PATH = "/explore/countries"
LABEL = {"Russian Federation": "Russia"}   # the page's short name for the long owner name (explore_ui.OWNER_SHORT)
MEASURES = {"up": ("in_orbit_end_of_year", ("payload_working", "payload_inactive")), "launched": ("entered_orbit", ("payload",))}


def counts(key):
    """{year: {owner: count}} and {year: total} for one measure, from the sample's records."""
    name, kinds = MEASURES[key]
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "history_yearly.json.gz").read_bytes()))
    by, tot = defaultdict(lambda: defaultdict(int)), defaultdict(int)
    for r in doc["records"]:
        if r["measure"] == name and r["object_kind"] in kinds:
            if r["breakdown"] == "owner_state":
                by[r["year"]][LABEL.get(r["group_name"], r["group_name"])] += r["object_count"]
            elif r["breakdown"] == "all":
                tot[r["year"]] += r["object_count"]
    return by, tot


def pct(part, whole):
    x = part / whole if whole else 0
    return "<1%" if 0 < x < 0.005 else f"{round(100 * x)}%"


@pytest.fixture(params=[1280, 390], ids=["desktop", "phone"])
def pg(request, browser):
    """A page at 1280 px and at a 390 px phone. A test whose answer cannot differ between the two asks for one of
    them (parametrize "pg", indirect)."""
    width = request.param
    context = browser.new_context(viewport={"width": width, "height": 900 if width > 500 else 844},
                                  has_touch=width < 500, is_mobile=width < 500)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    page = context.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.width = width
    yield page
    context.close()


def open_over_time(page, base_url, by_address=True):
    if by_address:
        page.goto(base_url + PATH + "?view=over-time", wait_until="domcontentloaded")
    else:
        page.goto(base_url + PATH, wait_until="domcontentloaded")
        page.locator("#tab-countries-over").click()
    expect(page.locator("#pane-countries-over")).to_be_visible(timeout=TIMEOUT)
    expect(page.locator("#pane-countries-over svg.x-ot-svg path.x-ot-band").first).to_be_attached(timeout=TIMEOUT)


def no_sideways_scroll(page):
    """After a press or with a tab open by its address: states the site sweep's plain load does not reach
    (tests/e2e/test_site_sweep.py checks each page as it first opens)."""
    assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1


@pytest.mark.parametrize("pg", [1280], indirect=True, ids=["desktop"])   # the same at both widths: once (D-145)
def test_tabs_switch_and_follow_the_address(pg, base_url):
    pg.goto(base_url + PATH, wait_until="domcontentloaded")
    now, over = pg.locator("#tab-countries-now"), pg.locator("#tab-countries-over")
    expect(over).to_be_visible(timeout=TIMEOUT)
    expect(over).to_have_attribute("aria-selected", "false")
    expect(pg.locator("#pane-countries-over")).to_be_hidden()
    over.click()
    expect(pg.locator("#pane-countries-over")).to_be_visible()
    expect(pg.locator("#pane-countries-now")).to_be_hidden()
    assert "view=over-time" in pg.url
    expect(pg.locator("#pane-countries-over svg.x-ot-svg path.x-ot-band").first).to_be_attached()   # drawn once shown
    no_sideways_scroll(pg)
    now.click()
    expect(pg.locator("#pane-countries-now")).to_be_visible()
    expect(pg.locator("#pane-countries-over")).to_be_hidden()
    assert "view=" not in pg.url
    open_over_time(pg, base_url)   # straight to the tab by address
    expect(over).to_have_attribute("aria-selected", "true")
    no_sideways_scroll(pg)
    assert pg.errors == []


def card_rows(page):
    tip = page.locator(".x-ot:not([hidden]) .x-ot-tip")
    expect(tip).to_be_visible()
    head = tip.locator("b").inner_text()
    rows = {r.locator("span").nth(0).inner_text(): r.locator("span").nth(1).inner_text() for r in tip.locator(".x-ot-tr").all()}
    return head, rows


def named_labels(page):
    """The groups the page names (their labels, from the pane's own payload), All others left out."""
    return page.evaluate("""() => JSON.parse(document.querySelector('.x-ot:not([hidden])').closest('.x-ot')
        .getAttribute('data-ot')).labels.slice(0, -1)""")


def expected_rows(names, by, tot, year):
    """{label: "N · S%"} a year's card shows: only the groups with something that year (owner, 22 Dec 2026), then
    All others when the rest is above 0."""
    rows = {g: f"{by[year][g]:,} · {pct(by[year][g], tot[year])}" for g in names if by[year].get(g, 0) > 0}
    rest = tot[year] - sum(by[year].get(g, 0) for g in names)
    if rest > 0:
        rows["All others"] = f"{rest:,} · {pct(rest, tot[year])}"
    return rows


def check_card(page, key, year):
    by, tot = counts(key)
    head, rows = card_rows(page)
    assert head.split(" ")[0] == str(year), head
    total_label = "Total in orbit" if key == "up" else "Total launched"
    assert rows.pop(total_label) == f"{tot[year]:,}"
    assert rows == expected_rows(named_labels(page), by, tot, year)
    assert "0 · 0%" not in "".join(rows.values())


def point_at_year(page, year):
    """Hover (desktop) or tap (phone) the chart at a year's x, from the drawing's own scale."""
    svg = page.locator("svg.x-ot-svg:visible")   # Missions has a second set of charts behind its switch
    x = page.evaluate("""([y]) => { const s = document.querySelector('.x-ot:not([hidden]) svg.x-ot-svg'), f = s._f,
        d = JSON.parse(s.closest('.x-ot').getAttribute('data-ot')), i = d.years.indexOf(y);
        return f.x(i) * s.getBoundingClientRect().width / f.W; }""", [year])
    if page.width < 500:
        svg.tap(position={"x": x, "y": 60})
    else:
        svg.hover(position={"x": x, "y": 60})


@pytest.mark.parametrize("key", ["launched"])   # the "up" card: test_arrow_keys_step_through_the_years (D-145)
def test_hover_card_matches_the_data(pg, base_url, key):
    """The chip switches the measure (title, drawing, key and small charts; its own test until 31 Dec 2026, D-145), then
    the card for a year matches the data, and the first chip brings the first title back."""
    open_over_time(pg, base_url)
    up, launched = pg.locator("#ot-countries-up"), pg.locator("#ot-countries-launched")
    expect(up).to_have_attribute("aria-pressed", "true")
    title = pg.locator(".x-ot-title span:visible")
    before_title, before_svg = title.inner_text(), pg.locator("svg.x-ot-svg").inner_html()
    assert "satellites in orbit since" in before_title
    pg.locator(f"#ot-countries-{key}").click()
    expect(launched).to_have_attribute("aria-pressed", "true")
    expect(up).to_have_attribute("aria-pressed", "false")
    expect(title).to_contain_text("launched the most satellites every year since")
    assert pg.locator("svg.x-ot-svg").inner_html() != before_svg, "the chip did not redraw the chart"
    expect(pg.locator("svg.x-ot-svg")).to_contain_text("Total launched, each year")
    expect(pg.locator('.x-ot-key[data-m="launched"]')).to_be_visible()
    expect(pg.locator('.x-ot-key[data-m="up"]')).to_be_hidden()
    expect(pg.locator('.x-ot-sm[data-m="launched"] svg.x-ot-spark path').first).to_be_attached()
    point_at_year(pg, 1991)
    check_card(pg, key, 1991)
    tip, wrap = pg.locator(".x-ot-tip").bounding_box(), pg.locator(".x-ot-wrap").bounding_box()
    assert tip["x"] >= wrap["x"] - 1 and tip["x"] + tip["width"] <= wrap["x"] + wrap["width"] + 1   # inside the chart
    if pg.width < 500:   # a tap elsewhere closes the card
        pg.locator(".x-ot-title").tap()
        expect(pg.locator(".x-ot-tip")).to_be_hidden()
    else:
        pg.mouse.move(0, 0)
        expect(pg.locator(".x-ot-tip")).to_be_hidden()
    up.click()
    expect(title).to_have_text(before_title)   # the first chip brings the first title back
    no_sideways_scroll(pg)
    assert pg.errors == []


@pytest.mark.parametrize("pg", [1280], indirect=True, ids=["desktop"])   # the same at both widths: once (D-145)
def test_arrow_keys_step_through_the_years(pg, base_url):
    open_over_time(pg, base_url)
    svg = pg.locator("svg.x-ot-svg")
    svg.focus()
    svg.press("ArrowLeft")   # the first press shows the latest year
    by, tot = counts("up")
    last = max(tot)
    head, _ = card_rows(pg)
    assert head.startswith(str(last)) and "(to " in head   # the part year carries its date
    for _ in range(last - 2000):
        svg.press("ArrowLeft")
    check_card(pg, "up", 2000)
    svg.press("ArrowRight")
    check_card(pg, "up", 2001)
    svg.press("Home")
    assert card_rows(pg)[0] == "1957"
    svg.press("Escape")
    expect(pg.locator(".x-ot-tip")).to_be_hidden()
    assert pg.errors == []


def test_small_charts_read_year_and_count(pg, base_url):
    open_over_time(pg, base_url)
    box = pg.locator('.x-ot-sm[data-m="up"] .x-ot-box').filter(has_text="USSR")
    spark, cap = box.locator("svg.x-ot-spark"), box.locator(".x-ot-sc")
    before = cap.inner_text()
    assert before.startswith("peak ")
    spark.focus()
    spark.press("ArrowLeft")
    by, tot = counts("up")
    last = max(tot)
    for _ in range(last - 1991):
        spark.press("ArrowLeft")
    expect(cap).to_have_text(f"1991: {by[1991]['USSR']:,}")
    bb = spark.bounding_box()
    (spark.tap if pg.width < 500 else spark.hover)(position={"x": 2, "y": bb["height"] / 2})
    expect(cap).to_have_text(f"1957: {by[1957].get('USSR', 0):,}")
    pg.locator(".x-ot-title").click()
    expect(cap).to_have_text(before)
    assert len(pg.locator(".x-ot-sm:visible .x-ot-box").all()) == 6
    assert pg.errors == []


def overlaps(boxes):
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a["x"] < b["x"] + b["width"] - 0.5 and b["x"] < a["x"] + a["width"] - 0.5 and \
               a["y"] < b["y"] + b["height"] - 0.5 and b["y"] < a["y"] + a["height"] - 0.5:
                return a, b
    return None


@pytest.mark.parametrize("key", ["up", "launched"])
def test_nothing_overlaps_and_text_stays_readable(pg, base_url, key):
    open_over_time(pg, base_url)
    pg.locator(f"#ot-countries-{key}").click()
    texts = pg.evaluate("""() => [...document.querySelectorAll('svg.x-ot-svg text')].map(t => {
        const r = t.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height,
        size: parseFloat(getComputedStyle(t).fontSize), text: t.textContent}; })""")
    assert texts and min(t["size"] for t in texts) >= 12, [t for t in texts if t["size"] < 12]
    assert overlaps(texts) is None, overlaps(texts)
    vw = pg.viewport_size["width"]
    assert all(t["x"] >= -1 and t["x"] + t["width"] <= vw + 1 for t in texts), "a label runs off the screen"
    # one key entry and one right-hand label per group with something in the latest year (no "0 0%")
    by, tot = counts(key)
    last = max(tot)
    shown = len(expected_rows(named_labels(pg), by, tot, last))
    assert shown == (7 if key == "up" else 6)   # the sample: the USSR launched nothing in the latest year
    keys = [s.bounding_box() for s in pg.locator(f'.x-ot-key[data-m="{key}"] > span').all()]
    assert len(keys) == shown and overlaps(keys) is None
    assert " 0%" not in pg.locator(f'.x-ot-key[data-m="{key}"]').inner_text().replace("<1%", "")
    if pg.width > 500:   # the labels on the right, one per group, pushed apart
        assert len(pg.locator("svg.x-ot-svg rect.x-ot-swr").all()) == shown
    else:
        assert pg.locator("svg.x-ot-svg rect.x-ot-swr").count() == 0   # the key below serves the phone
    sizes = pg.evaluate("""() => [...document.querySelectorAll('#pane-countries-over *')].filter(e => e.offsetParent !== null
        && e.childNodes.length && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))
        .map(e => parseFloat(getComputedStyle(e).fontSize))""")
    assert min(sizes) >= 12
    no_sideways_scroll(pg)
    assert pg.errors == []


def test_every_control_in_the_pane_does_something(pg, base_url):
    """The tab's controls: the two chips (checked above), the chart and the small charts (hover cards), and the
    folded method; nothing else is a control."""
    open_over_time(pg, base_url)
    controls = pg.evaluate("""() => [...document.querySelectorAll('#pane-countries-over button, #pane-countries-over a, '
        + '#pane-countries-over summary, #pane-countries-over [tabindex]')].filter(e => e.getClientRects().length)
        .map(e => e.id || e.className.baseVal || e.className || e.tagName)""")
    assert sorted(set(controls)) == sorted({"ot-countries-up", "ot-countries-launched", "x-ot-svg", "x-ot-spark", "SUMMARY"}), controls
    pg.locator("#pane-countries-over details.x-how summary").click()
    expect(pg.locator("#pane-countries-over details.x-how p")).to_be_visible()
    expect(pg.locator("#pane-countries-over details.x-how p")).to_contain_text("USSR")
    assert pg.errors == []


# ---------------------------------------------------------------------------------------------------------- Missions
# The same component on Missions (satellites by purpose group): eight purposes named; "Other" is in All others.
MISSIONS = "/explore/missions"


def purpose_counts(key):
    """{year: {purpose: count}} and {year: total} for one measure, from the sample's records (plain json)."""
    name, kinds = MEASURES[key]
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "history_yearly.json.gz").read_bytes()))
    by, tot = defaultdict(lambda: defaultdict(int)), defaultdict(int)
    for r in doc["records"]:
        if r["measure"] == name and r["object_kind"] in kinds:
            if r["breakdown"] == "purpose_group":
                by[r["year"]][r["group_name"]] += r["object_count"]
            elif r["breakdown"] == "all":
                tot[r["year"]] += r["object_count"]
    return by, tot


def open_missions_over_time(page, base_url):
    page.goto(base_url + MISSIONS + "?view=over-time", wait_until="domcontentloaded")
    expect(page.locator("#pane-missions-over")).to_be_visible(timeout=TIMEOUT)
    expect(page.locator("#ot-missions svg.x-ot-svg path.x-ot-band").first).to_be_attached(timeout=TIMEOUT)


@pytest.mark.parametrize("pg", [1280], indirect=True, ids=["desktop"])   # a press and an address, the same at both widths; the phone's width with this pane open is the layout test's below (D-145)
def test_missions_tab_is_present_and_switches(pg, base_url):
    pg.goto(base_url + MISSIONS, wait_until="domcontentloaded")
    now, over = pg.locator("#tab-missions-now"), pg.locator("#tab-missions-over")
    expect(over).to_be_visible(timeout=TIMEOUT)
    expect(pg.locator("#pane-missions-over")).to_be_hidden()
    over.click()
    expect(pg.locator("#pane-missions-over")).to_be_visible()
    expect(pg.locator("#pane-missions-now")).to_be_hidden()
    assert "view=over-time" in pg.url
    expect(pg.locator("#ot-missions svg.x-ot-svg path.x-ot-band").first).to_be_attached()
    expect(pg.locator("#ot-missions .x-ot-title span:visible")).to_have_text(
        re.compile(r"^Communications satellites have been the largest group in orbit since \d{4}; science satellites were "))
    expect(pg.locator("#ot-missions .x-ot-ab p")).to_contain_text(re.compile(r"Communications satellites are \d+% of those in orbit now, up from \d+% at the end of \d{4}"))
    no_sideways_scroll(pg)
    now.click()
    expect(pg.locator("#pane-missions-now")).to_be_visible()
    assert "view=" not in pg.url
    assert pg.errors == []


def test_missions_chips_switch_and_the_card_matches_the_data(pg, base_url):
    open_missions_over_time(pg, base_url)
    up, launched = pg.locator("#ot-missions-up"), pg.locator("#ot-missions-launched")
    title = pg.locator("#ot-missions .x-ot-title span:visible")
    before_svg = pg.locator("#ot-missions svg.x-ot-svg").inner_html()
    launched.click()
    expect(launched).to_have_attribute("aria-pressed", "true")
    expect(up).to_have_attribute("aria-pressed", "false")
    expect(title).to_contain_text("Communications satellites have been the largest group launched every year since")
    assert pg.locator("#ot-missions svg.x-ot-svg").inner_html() != before_svg
    expect(pg.locator('#ot-missions .x-ot-key[data-m="launched"]')).to_be_visible()
    expect(pg.locator('#ot-missions .x-ot-key[data-m="up"]')).to_be_hidden()
    # the hover card for 1991: eight purposes, All others (Other, no category) and the total
    point_at_year(pg, 1991)
    by, tot = purpose_counts("launched")
    head, rows = card_rows(pg)
    assert head.split(" ")[0] == "1991"
    assert rows.pop("Total launched") == f"{tot[1991]:,}"
    assert "Other" not in rows and "Human spaceflight" in rows and "Weather" in rows
    assert rows == expected_rows(named_labels(pg), by, tot, 1991)
    # 1957: only the purposes with a satellite that year have a row (no "0 · 0%")
    svg = pg.locator("#ot-missions svg.x-ot-svg")
    svg.focus()
    svg.press("Home")
    head, rows = card_rows(pg)
    assert head == "1957" and rows.pop("Total launched") == f"{tot[1957]:,}"
    assert rows == expected_rows(named_labels(pg), by, tot, 1957) and 0 < len(rows) < 8
    up.click()
    expect(up).to_have_attribute("aria-pressed", "true")
    expect(title).to_contain_text("largest group in orbit since")
    no_sideways_scroll(pg)
    assert pg.errors == []


def test_missions_layout_and_every_control_does_something(pg, base_url):
    open_missions_over_time(pg, base_url)
    texts = pg.evaluate("""() => [...document.querySelectorAll('#ot-missions svg.x-ot-svg text')].map(t => {
        const r = t.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height,
        size: parseFloat(getComputedStyle(t).fontSize)}; })""")
    assert texts and min(t["size"] for t in texts) >= 12 and overlaps(texts) is None
    keys = [s.bounding_box() for s in pg.locator('#ot-missions .x-ot-key[data-m="up"] > span').all()]
    # All others has nothing in the latest year, so it has no key entry or label (owner: "only show actual data")
    assert len(keys) == 8 and overlaps(keys) is None
    assert "All others" not in pg.locator('#ot-missions .x-ot-key[data-m="up"]').inner_text()
    if pg.width > 500:
        assert pg.locator("#ot-missions svg.x-ot-svg rect.x-ot-swr").count() == 8
        assert "All others" not in pg.locator("#ot-missions svg.x-ot-svg").inner_html()
    assert pg.locator('#ot-missions .x-ot-key[data-m="up"] svg.x-ot-ico').count() == 8   # purpose icons
    assert len(pg.locator("#ot-missions .x-ot-sm:visible .x-ot-box").all()) == 8
    # the two extra colours are real, distinct colours (the tokens resolve), not the default
    fills = pg.evaluate("""() => [...document.querySelectorAll('#ot-missions svg.x-ot-svg path.x-ot-band')]
        .map(p => getComputedStyle(p).fill)""")
    assert len(fills) == 9 and len(set(fills)) == 9, fills
    controls = pg.evaluate("""() => [...document.querySelectorAll('#pane-missions-over button, #pane-missions-over a, '
        + '#pane-missions-over summary, #pane-missions-over [tabindex]')].filter(e => e.getClientRects().length)
        .map(e => e.id || e.className.baseVal || e.className || e.tagName)""")
    assert sorted(set(controls)) == sorted({"ot-missions-by", "ot-operators-by", "ot-missions-up", "ot-missions-launched", "x-ot-svg", "x-ot-spark", "SUMMARY"}), controls
    pg.locator("#ot-missions details.x-how summary").click()
    expect(pg.locator("#ot-missions details.x-how p")).to_contain_text("The eight purposes named")
    box = pg.locator('#ot-missions .x-ot-sm[data-m="up"] .x-ot-box').filter(has_text="Science")
    spark, cap = box.locator("svg.x-ot-spark"), box.locator(".x-ot-sc")
    bb = spark.bounding_box()
    (spark.tap if pg.width < 500 else spark.hover)(position={"x": 2, "y": bb["height"] / 2})
    by, _ = purpose_counts("up")
    expect(cap).to_have_text(f"1957: {by[1957].get('Science', 0):,}")
    no_sideways_scroll(pg)
    assert pg.errors == []


def test_missions_human_spaceflight_reads_and_hovers(pg, base_url):
    """The smallest purpose (about ten in orbit): its key entry, its small chart and its hover readout still work."""
    open_missions_over_time(pg, base_url)
    by, tot = purpose_counts("up")
    last = max(tot)
    key = pg.locator('#ot-missions .x-ot-key[data-m="up"] > span').filter(has_text="Human spaceflight")
    expect(key).to_contain_text(f"Human spaceflight {by[last]['Human spaceflight']:,}")
    box = pg.locator('#ot-missions .x-ot-sm[data-m="up"] .x-ot-box').filter(has_text="Human spaceflight")
    spark, cap = box.locator("svg.x-ot-spark"), box.locator(".x-ot-sc")
    expect(spark.locator("path").first).to_be_attached()
    spark.focus()
    spark.press("ArrowLeft")
    for _ in range(last - 2000):
        spark.press("ArrowLeft")
    expect(cap).to_have_text(f"2000: {by[2000].get('Human spaceflight', 0):,}")
    point_at_year(pg, 2000)
    _, rows = card_rows(pg)
    assert rows["Human spaceflight"] == f"{by[2000]['Human spaceflight']:,} · {pct(by[2000]['Human spaceflight'], tot[2000])}"
    assert pg.errors == []


def test_missions_switches_to_operator_types_and_keeps_the_measure(pg, base_url):
    """By mission or By operator type, one at a time (owner, 26 Dec 2026): the measure, the data link and the address
    follow the switch, and the address opens it."""
    open_missions_over_time(pg, base_url)
    missions, kinds = pg.locator("#ot-missions"), pg.locator("#ot-operators")
    expect(kinds).to_be_hidden()
    pg.locator("#ot-missions-launched").click()
    pg.locator("#ot-operators-by").click()
    expect(kinds).to_be_visible()
    expect(missions).to_be_hidden()
    expect(pg.locator("#ot-operators-launched")).to_have_attribute("aria-pressed", "true")
    expect(pg.locator("#data-missions")).to_have_attribute("href", re.compile("breakdown=ownership_class"))
    assert "view=over-time" in pg.url and "by=operator-type" in pg.url
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "history_yearly.json.gz").read_bytes()))
    civil = sum(r["object_count"] for r in doc["records"] if r["measure"] == MEASURES["launched"][0] and r["year"] == 1991
                and r["object_kind"] in MEASURES["launched"][1] and r["breakdown"] == "ownership_class" and r["group_name"] == "Civil")
    point_at_year(pg, 1991)
    _, rows = card_rows(pg)
    assert rows["Civil operators"].split(" ")[0] == f"{civil:,}"
    texts = pg.evaluate("""() => [...document.querySelectorAll('#ot-operators svg.x-ot-svg text')].map(t => {
        const r = t.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height}; })""")
    assert texts and overlaps(texts) is None
    no_sideways_scroll(pg)
    pg.goto(base_url + MISSIONS + "?view=over-time&by=operator-type", wait_until="domcontentloaded")
    expect(kinds.locator("svg.x-ot-svg path.x-ot-band").first).to_be_visible(timeout=TIMEOUT)
    expect(missions).to_be_hidden()
    pg.locator("#ot-missions-by").click()
    expect(missions).to_be_visible()
    assert "by=" not in pg.url
    expect(pg.locator("#data-missions")).to_have_attribute("href", re.compile("breakdown=purpose_group"))
    assert pg.errors == []


# ---------------------------------------------------------------------------------------------------- Launches
# The third page with the tab: orbital launches each year, by country launched from and By rocket (the owner's pick B,
# 22 Dec 2026: a row per rocket that led a year, then Other rockets). Expected figures from the sample's records with
# plain json.
L_PATH = "/events/launches/every?view=countries"   # the second view of Launches > Every launch since D-143; /explore/launches?view=over-time leads here


def launch_counts():
    """{year: {name: launches}} by the country launched from, and {year: total launches}, from the sample's records."""
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "history_yearly.json.gz").read_bytes()))
    by, tot = defaultdict(lambda: defaultdict(int)), defaultdict(int)
    for r in doc["records"]:
        if r["measure"] != "orbital_launches":
            continue
        if r["breakdown"] == "launch_site_country":
            by[r["year"]][LABEL.get(r["group_name"], r["group_name"])] += r["object_count"]
        elif r["breakdown"] == "all":
            tot[r["year"]] += r["object_count"]
    return by, tot


def open_launches(page, base_url):
    page.goto(base_url + L_PATH, wait_until="domcontentloaded")
    expect(page.locator("#pane-launches-over")).to_be_visible(timeout=TIMEOUT)
    expect(page.locator("#pane-launches-over svg.x-ot-svg path.x-ot-band").first).to_be_attached(timeout=TIMEOUT)


@pytest.mark.parametrize("pg", [1280], indirect=True, ids=["desktop"])   # a press and an address, the same at both widths; the phone's width with this pane open is the layout test's below (D-145)
def test_who_launched_the_most_is_a_view_of_every_launch(pg, base_url):
    """Launches' old Over time tab, now Every launch's second view (D-143): the old address leads to it, and each view to the other."""
    pg.goto(base_url + "/explore/launches?view=over-time", wait_until="domcontentloaded")
    expect(pg).to_have_url(base_url + L_PATH)
    pane = pg.locator("#pane-launches-over")
    expect(pane.locator("svg.x-ot-svg path.x-ot-band").first).to_be_attached(timeout=TIMEOUT)
    expect(pane.locator(".x-ot-ab")).to_contain_text("countries and territories have hosted an orbital launch since 1957")
    expect(pane.locator(".x-ot-title span:visible")).to_contain_text("has hosted the most launches every year since")
    expect(pane.locator(".x-srcline")).to_contain_text("GCAT (J. McDowell, planet4589.org)")
    no_sideways_scroll(pg)
    pg.locator("#lv-view-every").click()
    expect(pg.locator("#lv-title")).to_have_text("Every launch since 1957", timeout=TIMEOUT)
    pg.locator("#lv-view-countries").click()
    expect(pane).to_be_visible(timeout=TIMEOUT)
    assert pg.errors == []


@pytest.mark.parametrize("pg", [1280], indirect=True, ids=["desktop"])   # the same at both widths: once (D-145)
def test_launches_chips_switch_between_country_and_rocket(pg, base_url):
    """Two chips: By country launched from (the stacked chart, its key and six small charts) and By rocket (the rows;
    the stacked chart, key and small charts hidden). Each shows its own title and caption."""
    open_launches(pg, base_url)
    pane = pg.locator("#pane-launches-over")
    country, rocket = pg.locator("#ot-launches-country"), pg.locator("#ot-launches-rocket")
    expect(pane.locator("button.x-ot-chip")).to_have_count(2)
    expect(country).to_have_text("By country launched from")
    expect(rocket).to_have_text("By rocket")
    expect(country).to_have_attribute("aria-pressed", "true")
    expect(pane.locator(".x-ot-rk")).to_be_hidden()
    expect(pg.locator("#pane-launches-over svg.x-ot-svg")).to_contain_text("Total launches, each year")
    assert len(pane.locator(".x-ot-sm:visible .x-ot-box").all()) == 6
    rocket.click()
    expect(rocket).to_have_attribute("aria-pressed", "true")
    expect(country).to_have_attribute("aria-pressed", "false")
    expect(pane.locator(".x-ot-rk")).to_be_visible()
    expect(pane.locator(".x-ot-wrap")).to_be_hidden()
    expect(pane.locator(".x-ot-key")).to_be_hidden()
    expect(pane.locator(".x-ot-grow")).to_be_hidden()
    expect(pane.locator(".x-ot-title span:visible")).to_have_text(re.compile(r"^\w[\w ]* made the most launches in \d+ years, more than any other rocket; "))
    expect(pane.locator(".x-ot-cap:visible")).to_contain_text("square-root scale")
    country.click()
    expect(pane.locator(".x-ot-rk")).to_be_hidden()
    expect(pane.locator(".x-ot-wrap")).to_be_visible()
    expect(pane.locator(".x-ot-grow")).to_be_visible()
    expect(pane.locator(".x-ot-title span:visible")).to_contain_text("has hosted the most launches every year since")
    no_sideways_scroll(pg)
    assert pg.errors == []


@pytest.mark.parametrize("year", [1975])   # the third use of one card; its figures year by year are tests/app's (D-145)
@pytest.mark.parametrize("pg", [1280], indirect=True, ids=["desktop"])   # the same at both widths: once (D-145)
def test_launches_hover_card_matches_the_data(pg, base_url, year):
    """The card names the page's countries with the sample's counts; only those with launches that year."""
    open_launches(pg, base_url)
    point_at_year(pg, year)
    by, tot = launch_counts()
    head, rows = card_rows(pg)
    assert head == str(year)
    assert rows.pop("Total launches") == f"{tot[year]:,}"
    assert rows == expected_rows(named_labels(pg), by, tot, year)
    assert "Russia" in rows or "Kazakhstan" in rows
    assert pg.errors == []


def test_launches_nothing_overlaps_and_text_stays_readable(pg, base_url):
    open_launches(pg, base_url)
    texts = pg.evaluate("""() => [...document.querySelectorAll('svg.x-ot-svg text')].map(t => {
        const r = t.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height,
        size: parseFloat(getComputedStyle(t).fontSize), text: t.textContent}; })""")
    assert texts and min(t["size"] for t in texts) >= 12
    assert overlaps(texts) is None, overlaps(texts)
    vw = pg.viewport_size["width"]
    assert all(t["x"] >= -1 and t["x"] + t["width"] <= vw + 1 for t in texts), "a label runs off the screen"
    by, tot = launch_counts()
    last = max(tot)
    keys = [s.bounding_box() for s in pg.locator('.x-ot-key[data-m="country"] > span').all()]
    assert len(keys) == len(expected_rows(named_labels(pg), by, tot, last)) and overlaps(keys) is None
    no_sideways_scroll(pg)
    assert pg.errors == []


@pytest.mark.parametrize("pg", [1280], indirect=True, ids=["desktop"])   # the same at both widths: once (D-145)
def test_launches_every_control_in_the_pane_does_something(pg, base_url):
    open_launches(pg, base_url)
    controls = pg.evaluate("""() => [...document.querySelectorAll('#pane-launches-over button, #pane-launches-over a, '
        + '#pane-launches-over summary, #pane-launches-over [tabindex]')].filter(e => e.getClientRects().length)
        .map(e => e.id || e.className.baseVal || e.className || e.tagName)""")
    assert sorted(set(controls)) == sorted({"ot-launches-country", "ot-launches-rocket", "x-ot-svg", "x-ot-spark", "SUMMARY"}), controls
    pg.locator("#ot-launches-rocket").click()   # By rocket: the chips, a cell per year with a value (tooltips), the method
    controls = pg.evaluate("""() => [...document.querySelectorAll('#pane-launches-over button, #pane-launches-over a, '
        + '#pane-launches-over summary, #pane-launches-over [tabindex]')].filter(e => e.getClientRects().length)
        .map(e => e.id || e.className.baseVal || e.className || e.tagName)""")
    assert sorted(set(controls)) == sorted({"ot-launches-country", "ot-launches-rocket", "x-ot-rh", "SUMMARY"}), controls
    pg.locator("#pane-launches-over details.x-how summary").click()
    expect(pg.locator("#pane-launches-over details.x-how p")).to_contain_text("not the country or company that launched it")
    expect(pg.locator("#pane-launches-over details.x-how p")).to_contain_text("the organisation that runs the site")
    expect(pg.locator("#pane-launches-over details.x-how p")).to_contain_text("Other rockets holds every launch")
    assert pg.errors == []


# ------------------------------------------------------------------------------------------- Launches: By rocket
def brand_counts():
    """{year: {rocket: launches}} from the sample's launch_vehicle_brand records, {year: total}, and {year: leader}
    (the most launches that year, ties by name), with plain json."""
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "history_yearly.json.gz").read_bytes()))
    by, tot = defaultdict(lambda: defaultdict(int)), defaultdict(int)
    for r in doc["records"]:
        if r["measure"] == "orbital_launches" and r["breakdown"] == "launch_vehicle_brand":
            by[r["year"]][r["group_name"]] += r["object_count"]
        elif r["measure"] == "orbital_launches" and r["breakdown"] == "all":
            tot[r["year"]] += r["object_count"]
    lead = {y: min((g for g in row if row[g] > 0), key=lambda g: (-row[g], g)) for y, row in by.items() if any(row.values())}
    return by, tot, lead


def open_by_rocket(page, base_url):
    open_launches(page, base_url)
    page.locator("#ot-launches-rocket").click()
    expect(page.locator("#pane-launches-over .x-ot-rk")).to_be_visible()


# The By rocket rows, their order (the order they first led), their labels and that each is drawn are written by the
# server: tests/app/test_explore_over_time.py test_by_rocket_rows_html_labels_tooltips_and_order and
# test_by_rocket_rows_are_the_years_leaders_in_the_order_they_first_led check them in full (their browser test went on
# 31 Dec 2026, D-145). The pane's width with the rows shown: test_by_rocket_never_overflows_at_eight_widths_with_a_long_name.


def tip_text(page):
    tip = page.locator("#st-x-tip")
    expect(tip).to_be_visible()
    return [n.inner_text() for n in tip.locator("b, span").all()]


@pytest.mark.parametrize("pg", [1280], indirect=True, ids=["desktop"])   # the same at both widths: once (D-145)
def test_by_rocket_tooltip_on_keyboard_focus_and_arrow_keys(pg, base_url):
    """Tab reaches one cell per row (its latest year); the shared Explore tooltip shows by the focused cell with the
    sample's figures; left and right step through the years, up and down move between rows."""
    open_by_rocket(pg, base_url)
    by, tot, lead = brand_counts()
    last = max(tot)
    pg.locator("#ot-launches-rocket").focus()
    pg.keyboard.press("Tab")   # into the first row (Falcon), at its latest year
    focused = pg.evaluate("[document.activeElement.closest('.x-ot-rr').dataset.r, document.activeElement.dataset.y]")
    assert focused == ["Falcon", str(last)]
    share = lambda a, b: f"{round(100 * a / b)}%" if a / b >= 0.005 else "<1%"
    v = by[last]["Falcon"]
    assert tip_text(pg) == [f"Falcon, {last} (to 21 Dec)", f"{v:,} of {tot[last]:,} launches ({share(v, tot[last])})"]\
        + (["the most that year"] if lead[last] == "Falcon" else [])
    pg.keyboard.press("ArrowLeft")
    y = last - 1
    v = by[y]["Falcon"]
    assert tip_text(pg) == [f"Falcon, {y}", f"{v:,} of {tot[y]:,} launches ({share(v, tot[y])})"] + (["the most that year"] if lead[y] == "Falcon" else [])
    pg.keyboard.press("ArrowDown")   # the next row, the same year
    nxt = pg.evaluate("[document.activeElement.closest('.x-ot-rr').dataset.r, document.activeElement.dataset.y]")
    assert nxt[1] == str(y) and nxt[0] != "Falcon"
    v = by[y][nxt[0]]
    assert tip_text(pg)[1] == f"{v:,} of {tot[y]:,} launches ({share(v, tot[y])})"
    # one tab stop per row: Tab leaves the row for the next one
    pg.keyboard.press("Tab")
    assert pg.evaluate("document.activeElement.closest('.x-ot-rr') && document.activeElement.closest('.x-ot-rr').dataset.r") not in (None, nxt[0])
    pg.keyboard.press("Escape")
    expect(pg.locator("#st-x-tip")).to_be_hidden()
    assert pg.errors == []


@pytest.mark.parametrize("pg", [390], indirect=True, ids=["phone"])   # the tap after a scroll; hover is the Missions dot's (D-145)
def test_by_rocket_other_rockets_tooltip_on_pointer(pg, base_url):
    """Other rockets reads "N launches by K other rockets", the sample's figures (pointer or tap)."""
    open_by_rocket(pg, base_url)
    by, tot, lead = brand_counts()
    leaders = set(lead.values())
    y = 1975
    cell = pg.locator(f'.x-ot-rr[data-r="Other rockets"] rect.x-ot-rh[data-y="{y}"]')
    # Scroll first and let the page's scroll event arrive before pointing: any scroll hides the shared tooltip
    # (09_explore.js), and on a slow runner a scroll event delivered after the pointer moved hid the card it had just
    # opened (CI, 23 Dec 2026). Then point at the cell's settled box.
    cell.scroll_into_view_if_needed()
    box = None
    for _ in range(50):
        pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        now = cell.bounding_box()
        if now and now == box:
            break
        box = now
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    if pg.width < 500:
        pg.touchscreen.tap(cx, cy)
    else:
        pg.mouse.move(cx, cy)
    n_other = tot[y] - sum(by[y][g] for g in leaders if g in by[y])
    k = sum(1 for g, v in by[y].items() if g not in leaders and v > 0)
    assert tip_text(pg) == [f"Other rockets, {y}", f"{n_other:,} launches by {k} other rockets"]
    assert pg.errors == []


# The worst case (text never overflows, owner 22 Dec 2026): a copy of the sample with Soyuz's records renamed to the
# longest name the layout must hold, 24 characters with no space to break on, at eight widths.
# One width in each layout of the pane (its container rules are at 560 and 700 px, the shell's at 768): 320 and 390 below
# 560 (the narrowest, and the phone the fixture above uses), 600 between the two rules (never checked before 31 Dec
# 2026), 768 and 1280 above. 1440, 1024, 412 and 360 sat beside one of these in the same layout (D-145).
WIDTHS = [1280, 768, 600, 390, 320]
LONG = "DB-PRECISIONFLIGHTWORKSP"


@pytest.fixture(scope="module")
def long_rocket_url(tmp_path_factory, vendor_dir):
    import os
    import shutil
    from conftest import _serve
    data_dir = tmp_path_factory.mktemp("long-rocket")
    shutil.copytree(APP_DATA_DIR, data_dir, dirs_exist_ok=True)
    path = data_dir / "history_yearly.json.gz"
    doc = json.loads(gzip.decompress(path.read_bytes()))
    for r in doc["records"]:
        if r["breakdown"] == "launch_vehicle_brand" and r["group_name"] == "Soyuz":
            r["group_name"] = LONG
    path.write_bytes(gzip.compress(json.dumps(doc).encode()))
    (data_dir / "history_yearly.json.br").unlink(missing_ok=True)   # the app reads .br first: keep one copy
    env = dict(os.environ, SATTRACK_VENDOR_DIR=str(vendor_dir), SATTRACK_E2E_DATA_DIR=str(data_dir))
    yield from _serve(tmp_path_factory, env)


@pytest.mark.parametrize("width", WIDTHS)
def test_by_rocket_never_overflows_at_eight_widths_with_a_long_name(browser, long_rocket_url, width):
    context = browser.new_context(viewport={"width": width, "height": 900}, has_touch=width < 500, is_mobile=width < 500)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    page = context.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.width = width
    try:
        open_by_rocket(page, long_rocket_url)
        expect(page.locator(f'.x-ot-rr[data-r="{LONG}"] .x-ot-rl b')).to_have_text(LONG)
        got = page.evaluate("""() => [...document.querySelectorAll('#pane-launches-over .x-ot-rr')].map(r => {
            const box = e => { if (!e) return null; const b = e.getBoundingClientRect(); return {x: b.x, y: b.y, width: b.width, height: b.height}; };
            const l = r.querySelector('.x-ot-rl'), s = r.querySelector('svg.x-ot-rs');
            const texts = [...r.querySelectorAll('.x-ot-rl b, .x-ot-rl span, .x-ot-rt i')].filter(e => e.getClientRects().length);
            return {name: r.dataset.r || 'axis', label: box(l), svg: box(s), row: box(r),
                    over: texts.concat(l ? [l] : []).filter(e => getComputedStyle(e).display !== 'inline'
                                                         && e.scrollWidth > e.clientWidth + 1).length,
                    texts: texts.map(e => Object.assign(box(e), {size: parseFloat(getComputedStyle(e).fontSize)}))}; })""")
        vw = page.viewport_size["width"]
        rows = [r for r in got if r["svg"]]
        assert len(rows) >= 10
        for r in rows:
            assert overlaps([r["label"], r["svg"]]) is None, (width, r["name"])   # the label never meets its row
            assert r["over"] == 0, (width, r["name"])
            for t in r["texts"]:
                assert t["x"] >= -1 and t["x"] + t["width"] <= vw + 1 and t["size"] >= 12, (width, r["name"], t)
            assert r["label"]["x"] + r["label"]["width"] <= vw + 1 and r["svg"]["x"] + r["svg"]["width"] <= vw + 1
        # rows stack without overlapping each other, the long name's row included
        assert overlaps([r["row"] for r in got]) is None, width
        long_row = next(r for r in rows if r["name"] == LONG)
        assert all(t["x"] + t["width"] <= long_row["row"]["x"] + long_row["row"]["width"] + 1 for t in long_row["texts"])
        axis = next(r for r in got if r["name"] == "axis")
        assert axis["texts"] and overlaps(axis["texts"]) is None
        no_sideways_scroll(page)
        assert page.errors == []
    finally:
        context.close()
