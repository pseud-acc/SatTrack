"""Browser journeys for the Explore Over time tab (D-109; app/core/explore_over_time.py, assets/09_explore_over_time.js),
on Countries, at 1280 px and at a 390 px phone: the tabs switch and follow the address (?view=over-time), the measure
chips switch the chart, the hover card's figures for a year match the sample's history_yearly (worked out here with
plain json, not the app's code), the arrow keys step through the years, the small charts read "YEAR: N", nothing
overlaps, there is no sideways scrolling, and every control does something. Headless Chromium only."""
import gzip
import json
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
    assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1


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


def test_chips_switch_the_measure(pg, base_url):
    open_over_time(pg, base_url)
    up, launched = pg.locator("#ot-countries-up"), pg.locator("#ot-countries-launched")
    expect(up).to_have_attribute("aria-pressed", "true")
    title = pg.locator(".x-ot-title span:visible")
    before_title, before_svg = title.inner_text(), pg.locator("svg.x-ot-svg").inner_html()
    assert "satellites in orbit since" in before_title
    launched.click()
    expect(launched).to_have_attribute("aria-pressed", "true")
    expect(up).to_have_attribute("aria-pressed", "false")
    expect(title).to_contain_text("launched the most satellites every year since")
    assert pg.locator("svg.x-ot-svg").inner_html() != before_svg
    expect(pg.locator("svg.x-ot-svg")).to_contain_text("Total launched, each year")
    expect(pg.locator('.x-ot-key[data-m="launched"]')).to_be_visible()
    expect(pg.locator('.x-ot-key[data-m="up"]')).to_be_hidden()
    expect(pg.locator('.x-ot-sm[data-m="launched"] svg.x-ot-spark path').first).to_be_attached()
    up.click()
    expect(title).to_have_text(before_title)
    no_sideways_scroll(pg)
    assert pg.errors == []


def card_rows(page):
    tip = page.locator(".x-ot-tip")
    expect(tip).to_be_visible()
    head = tip.locator("b").inner_text()
    rows = {r.locator("span").nth(0).inner_text(): r.locator("span").nth(1).inner_text() for r in tip.locator(".x-ot-tr").all()}
    return head, rows


def check_card(page, key, year):
    by, tot = counts(key)
    head, rows = card_rows(page)
    assert head.split(" ")[0] == str(year), head
    total_label = "Total in orbit" if key == "up" else "Total launched"
    assert rows.pop(total_label) == f"{tot[year]:,}"
    named = 0
    for name, text in rows.items():
        if name == "All others":
            continue
        assert text == f"{by[year].get(name, 0):,} · {pct(by[year].get(name, 0), tot[year])}", (name, text)
        named += by[year].get(name, 0)
    assert rows["All others"] == f"{tot[year] - named:,} · {pct(tot[year] - named, tot[year])}"
    assert len(rows) == 7   # six owners and All others


def point_at_year(page, year):
    """Hover (desktop) or tap (phone) the chart at a year's x, from the drawing's own scale."""
    svg = page.locator("svg.x-ot-svg")
    x = page.evaluate("""([y]) => { const s = document.querySelector('svg.x-ot-svg'), f = s._f,
        d = JSON.parse(s.closest('.x-ot').getAttribute('data-ot')), i = d.years.indexOf(y);
        return f.x(i) * s.getBoundingClientRect().width / f.W; }""", [year])
    if page.width < 500:
        svg.tap(position={"x": x, "y": 60})
    else:
        svg.hover(position={"x": x, "y": 60})


@pytest.mark.parametrize("key", ["up", "launched"])
def test_hover_card_matches_the_data(pg, base_url, key):
    open_over_time(pg, base_url)
    pg.locator(f"#ot-countries-{key}").click()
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
    no_sideways_scroll(pg)
    assert pg.errors == []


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
    keys = [s.bounding_box() for s in pg.locator(f'.x-ot-key[data-m="{key}"] > span').all()]
    assert len(keys) == 7 and overlaps(keys) is None
    if pg.width > 500:   # the labels on the right, one per group, pushed apart
        assert len(pg.locator("svg.x-ot-svg rect.x-ot-swr").all()) == 7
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


# ---------------------------------------------------------------------------------------------------- Launches
# The second page with the tab: orbital launches each year, by country launched from (the first chip) and by rocket
# (the second, its own breakdown and its own six names). Expected figures from the sample's records with plain json.
L_PATH = "/explore/launches"
L_BREAKDOWN = {"country": "launch_site_country", "rocket": "launch_vehicle_brand"}


def launch_counts(key):
    """{year: {name: launches}} for one chip's breakdown and {year: total launches}, from the sample's records."""
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "history_yearly.json.gz").read_bytes()))
    by, tot = defaultdict(lambda: defaultdict(int)), defaultdict(int)
    for r in doc["records"]:
        if r["measure"] != "orbital_launches":
            continue
        if r["breakdown"] == L_BREAKDOWN[key]:
            by[r["year"]][LABEL.get(r["group_name"], r["group_name"])] += r["object_count"]
        elif r["breakdown"] == "all":
            tot[r["year"]] += r["object_count"]
    return by, tot


def open_launches(page, base_url):
    page.goto(base_url + L_PATH + "?view=over-time", wait_until="domcontentloaded")
    expect(page.locator("#pane-launches-over")).to_be_visible(timeout=TIMEOUT)
    expect(page.locator("#pane-launches-over svg.x-ot-svg path.x-ot-band").first).to_be_attached(timeout=TIMEOUT)


def test_launches_tab_is_there_and_switches(pg, base_url):
    pg.goto(base_url + L_PATH, wait_until="domcontentloaded")
    over = pg.locator("#tab-launches-over")
    expect(over).to_be_visible(timeout=TIMEOUT)
    expect(over).to_have_text("Over time")
    expect(pg.locator("#pane-launches-over")).to_be_hidden()
    over.click()
    expect(pg.locator("#pane-launches-over")).to_be_visible()
    expect(pg.locator("#pane-launches-now")).to_be_hidden()
    assert "view=over-time" in pg.url
    expect(pg.locator("#pane-launches-over svg.x-ot-svg path.x-ot-band").first).to_be_attached()
    pane = pg.locator("#pane-launches-over")
    expect(pane.locator(".x-ot-ab")).to_contain_text("countries and territories have hosted an orbital launch since 1957")
    expect(pane.locator(".x-ot-title span:visible")).to_contain_text("has hosted the most launches every year since")
    expect(pane.locator(".x-srcline")).to_contain_text("GCAT (J. McDowell, planet4589.org)")
    pg.locator("#tab-launches-now").click()
    expect(pg.locator("#pane-launches-now")).to_be_visible()
    expect(pg.locator("#pane-launches-over")).to_be_hidden()
    no_sideways_scroll(pg)
    assert pg.errors == []


def test_launches_chips_switch_the_breakdown(pg, base_url):
    open_launches(pg, base_url)
    country, rocket = pg.locator("#ot-launches-country"), pg.locator("#ot-launches-rocket")
    expect(country).to_have_attribute("aria-pressed", "true")
    expect(country).to_have_text("By country launched from")
    title = pg.locator("#pane-launches-over .x-ot-title span:visible")
    before_title, before_svg = title.inner_text(), pg.locator("svg.x-ot-svg").inner_html()
    rocket.click()
    expect(rocket).to_have_attribute("aria-pressed", "true")
    expect(country).to_have_attribute("aria-pressed", "false")
    expect(title).to_contain_text("rockets have made the most launches every year since")
    assert pg.locator("svg.x-ot-svg").inner_html() != before_svg
    expect(pg.locator("svg.x-ot-svg")).to_contain_text("Total launches, each year")
    key = pg.locator('.x-ot-key[data-m="rocket"]')
    expect(key).to_be_visible()
    expect(key).to_contain_text("Falcon")
    expect(pg.locator('.x-ot-key[data-m="country"]')).to_be_hidden()
    expect(pg.locator('.x-ot-sm[data-m="rocket"] svg.x-ot-spark path').first).to_be_attached()
    assert len(pg.locator(".x-ot-sm:visible .x-ot-box").all()) == 6
    country.click()
    expect(title).to_have_text(before_title)
    no_sideways_scroll(pg)
    assert pg.errors == []


@pytest.mark.parametrize("key, year", [("country", 1975), ("rocket", 2020)])
def test_launches_hover_card_matches_the_data(pg, base_url, key, year):
    """The card names the chip's own groups (by rocket: rockets, not countries) with the sample's counts."""
    open_launches(pg, base_url)
    pg.locator(f"#ot-launches-{key}").click()
    point_at_year(pg, year)
    by, tot = launch_counts(key)
    head, rows = card_rows(pg)
    assert head == str(year)
    assert rows.pop("Total launches") == f"{tot[year]:,}"
    named = 0
    for name, text in rows.items():
        if name != "All others":
            assert text == f"{by[year].get(name, 0):,} · {pct(by[year].get(name, 0), tot[year])}", (name, text)
            named += by[year].get(name, 0)
    assert rows["All others"] == f"{tot[year] - named:,} · {pct(tot[year] - named, tot[year])}"
    assert len(rows) == 7
    assert ("Falcon" in rows) == (key == "rocket") and ("Russia" in rows) == (key == "country")
    assert pg.errors == []


@pytest.mark.parametrize("key", ["country", "rocket"])
def test_launches_nothing_overlaps_and_text_stays_readable(pg, base_url, key):
    open_launches(pg, base_url)
    pg.locator(f"#ot-launches-{key}").click()
    texts = pg.evaluate("""() => [...document.querySelectorAll('svg.x-ot-svg text')].map(t => {
        const r = t.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height,
        size: parseFloat(getComputedStyle(t).fontSize), text: t.textContent}; })""")
    assert texts and min(t["size"] for t in texts) >= 12
    assert overlaps(texts) is None, overlaps(texts)
    vw = pg.viewport_size["width"]
    assert all(t["x"] >= -1 and t["x"] + t["width"] <= vw + 1 for t in texts), "a label runs off the screen"
    keys = [s.bounding_box() for s in pg.locator(f'.x-ot-key[data-m="{key}"] > span').all()]
    assert len(keys) == 7 and overlaps(keys) is None
    no_sideways_scroll(pg)
    assert pg.errors == []


def test_launches_every_control_in_the_pane_does_something(pg, base_url):
    open_launches(pg, base_url)
    controls = pg.evaluate("""() => [...document.querySelectorAll('#pane-launches-over button, #pane-launches-over a, '
        + '#pane-launches-over summary, #pane-launches-over [tabindex]')].filter(e => e.getClientRects().length)
        .map(e => e.id || e.className.baseVal || e.className || e.tagName)""")
    assert sorted(set(controls)) == sorted({"ot-launches-country", "ot-launches-rocket", "x-ot-svg", "x-ot-spark", "SUMMARY"}), controls
    pg.locator("#pane-launches-over details.x-how summary").click()
    expect(pg.locator("#pane-launches-over details.x-how p")).to_contain_text("not the country or company that launched it")
    assert pg.errors == []


def test_launches_by_rocket_names_past_leaders_in_all_others(pg, base_url):
    """Today's six rockets are named; the note under the key lists the past leaders inside All others, and the card for
    a year they led says so (pointer, tap and the arrow keys alike)."""
    open_launches(pg, base_url)
    note = pg.locator('#pane-launches-over .x-ot-onote[data-m="rocket"]')
    expect(note).to_be_hidden()
    pg.locator("#ot-launches-rocket").click()
    expect(note).to_be_visible()
    expect(note).to_contain_text("All others includes")
    expect(note).to_contain_text("Kosmos (")
    by, tot = launch_counts("rocket")
    point_at_year(pg, 1970)
    top = max(sorted(by[1970]), key=lambda g: by[1970][g])
    assert top == "Kosmos"
    expect(pg.locator(".x-ot-tip .x-ot-tnote")).to_have_text(f"Most this year: Kosmos ({by[1970]['Kosmos']:,}), in All others")
    head, rows = card_rows(pg)
    assert "Kosmos" not in rows and len(rows) == 8   # six rockets, All others and the total
    svg = pg.locator("svg.x-ot-svg")
    svg.focus()
    svg.press("End")
    svg.press("ArrowLeft")
    expect(pg.locator(".x-ot-tip .x-ot-tnote")).to_have_count(0)   # 2025: Falcon led, a named rocket
    pg.locator("#ot-launches-country").click()
    expect(note).to_be_hidden()
    assert pg.errors == []
