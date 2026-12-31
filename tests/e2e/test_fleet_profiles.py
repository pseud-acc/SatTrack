"""E2E: a fleet's full page (D-134) in headless Chromium, on the fleet_profiles sample (conftest fleets_url).

- Every control does what it says (CONTROLS; test_production_controls.py checks the list covers every control shown).
- Close passes: a cross picks its row and a row picks its cross, by mouse, touch and keyboard, the row brought in first
  when it is further down the list.
- Launches: one at a time in date order, by button, year, line, arrow key and "Next failure".
- Every section reads without JavaScript, and nothing overflows at any width, nor any label inside a picture.
"""
import gzip
import json
import re

import pytest
from playwright.sync_api import expect

from _support import APP_DATA_DIR

# One width each side of every width a rule changes at on these pages. The page's own rules go by its container, which is
# the window less 64 px of padding (32 px from 700 px down) and stops at 1240 px: 900 and 700 px of container are windows
# of 964 and 764 px. 08_fleets.css changes at 480, 600 and 700 px of window; 04_shell.css at 340, 360, 768, 900, 1024, 1100.
# 31 Dec 2026: 650 and 560 added (481 to 700 px was never tested); 1280 dropped (as 1440: the page has stopped growing
# and no rule lies between) and 390 (as 360: no rule from 360 to 480).
WIDTHS = (1440, 1024, 901, 768, 650, 560, 360, 320)
PANES = {"starlink": ("grow", "above", "orbits", "coverage", "launches", "risks", "compare", "story", "sats", "use"),
         "gps": ("grow", "above", "orbits", "coverage", "launches", "risks", "story", "sats", "use")}
TIMEOUT = 30_000

# each control only the full pages show, by id or data attribute, and the test that checks it
CONTROLS = {
    r"tab-fleet-(grow|above|orbits|coverage|launches|risks|compare|story|use)": "test_the_sections_open_one_at_a_time",
    r"fp-fleet": "test_the_drop_down_leads_to_every_fleet_in_the_same_section",
    r"fleet-main|tab-fleet-runs": "test_an_operators_short_page_leads_to_its_fleet",
    r"fp-n\d+-info": "test_a_source_opens_and_closes",
    r"fleet-passes|fleet-close-passes|fleet-reentries-(soon|history)": "test_the_links_lead_to_the_other_pages",
    r"fp-(span|events|map-of|launch-filter|layers|tilts) button": "test_each_switch_changes_its_picture",
    r"fp-fleet": "test_the_drop_down_leads_to_every_fleet_in_the_same_section",
    r"fp-(place|here|ahead)": "test_above_you_follows_the_place_and_the_time",
    r"fp-(moved-sort|moved-find|moved-more|launches-more|years-more|close-more)": "test_the_lists_sort_search_and_grow",
    r"more [a-z-]+": "test_every_show_more_button_shows_the_rest",
    r"fp-build(-years)? button|fp-build-line": "test_launches_step_through_in_date_order",
    r"fp-(kinds|close-rows) button|fp-close": "test_a_cross_and_its_row_pick_each_other",
}


@pytest.fixture(scope="module")
def records():
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "fleet_profiles" / "fleet_profiles.json.gz").read_bytes()))
    return {r["fleet_name"]: r for r in doc["records"]}


def open_fleet(page, base, slug, pane=None):
    page.goto(f"{base}/fleets/{slug}", wait_until="load")
    page.wait_for_function("() => window.sattrackFleet && (window.sattrackFleet.ready || window.sattrackFleet.error)", timeout=TIMEOUT)
    assert page.evaluate("window.sattrackFleet.error") is None
    if pane:
        page.locator(f"#tab-fleet-{pane}").click()
        expect(page.locator(f"#pane-fleet-{pane}")).to_be_visible()


def picture(page, selector):
    return page.evaluate("s => { const e = document.querySelector(s); return e.toDataURL ? e.toDataURL() : e.innerHTML }", selector)


def changes(page, selector, act):
    before = picture(page, selector)
    act()
    page.wait_for_function("([s, b]) => { const e = document.querySelector(s); return (e.toDataURL ? e.toDataURL() : e.innerHTML) !== b }",
                           arg=[selector, before], timeout=TIMEOUT)


def test_the_sections_open_one_at_a_time(page, fleets_url):
    open_fleet(page, fleets_url, "starlink")
    for pane in PANES["starlink"]:
        page.locator(f"#tab-fleet-{pane}").click()
        assert page.evaluate("[...document.querySelectorAll('.fp-pane')].filter(e => e.offsetWidth).map(e => e.id)") == [f"pane-fleet-{pane}"]
        assert page.url.endswith(f"#pane-fleet-{pane}")
    assert page.evaluate("() => { const l = document.querySelector('.fp-dates li'), s = getComputedStyle(l, '::before'); return s.width }") == "10px"    # key dates are a line with dots
    page.goto(f"{fleets_url}/fleets/starlink#pane-fleet-over", wait_until="load")    # an address the shorter page used
    expect(page.locator("#pane-fleet-use")).to_be_visible()


def test_the_drop_down_leads_to_every_fleet_in_the_same_section(page, fleets_url, records):
    open_fleet(page, fleets_url, "starlink", "orbits")
    pick = page.locator("#fp-fleet")
    assert page.evaluate("[...document.querySelectorAll('#fp-fleet optgroup')].map(g => g.label)") == ["Constellations", "Satellite systems", "Operators"]
    assert pick.locator("option").count() == len(records) + 1    # and SpaceX, whose page is a short one
    assert pick.input_value() == "/fleets/starlink"
    pick.select_option("/fleets/gps")
    page.wait_for_url("**/fleets/gps#pane-fleet-orbits", timeout=TIMEOUT)
    expect(page.locator("#pane-fleet-orbits")).to_be_visible()
    assert page.locator("#fp-fleet").input_value() == "/fleets/gps"
    page.go_back(wait_until="load")
    page.wait_for_function("() => window.sattrackFleet && window.sattrackFleet.ready", timeout=TIMEOUT)
    assert page.locator("#fp-fleet").input_value() == "/fleets/starlink"


def test_an_operators_short_page_leads_to_its_fleet(page, fleets_url):
    """SpaceX in the sample: nearly all its satellites are Starlinks, so it has the new design and a way in, not a copy."""
    open_fleet(page, fleets_url, "operator/spacex")
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 900})
        for tab in page.locator(".fl-tabs [id^=tab-fleet-]").evaluate_all("t => t.map(e => e.id)"):
            page.locator(f"#{tab}").click()
            expect(page.locator("#" + tab.replace("tab-", "pane-", 1))).to_be_visible()
            # with each tab open in turn; the site sweep sees only the first
            assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, (width, tab)
    page.set_viewport_size({"width": 1280, "height": 900})
    page.locator("#fp-fleet").select_option("/fleets/gps")
    page.wait_for_url("**/fleets/gps*", timeout=TIMEOUT)
    open_fleet(page, fleets_url, "operator/spacex")
    page.locator("#fleet-main").click()
    page.wait_for_url("**/fleets/starlink", timeout=TIMEOUT)
    assert page.errors == []


def test_a_source_opens_and_closes(page, fleets_url):
    open_fleet(page, fleets_url, "gps", "orbits")
    button = page.locator("#fleet-planned .fl-info").first
    pop = page.locator("#" + button.get_attribute("aria-controls"))
    button.scroll_into_view_if_needed()
    page.wait_for_timeout(200)            # a scroll closes a bubble, so let this one finish
    expect(pop).to_be_hidden()
    button.click()
    expect(pop).to_be_visible()
    assert pop.locator("a").get_attribute("href") == "https://www.gps.gov/space-segment"
    button.click()
    expect(pop).to_be_hidden()


def test_the_links_lead_to_the_other_pages(page, fleets_url):
    """One load (31 Dec 2026; there were six): the three links under Risks answer, then "Passes over me" is pressed.
    The same link on GPS, OneWeb and SDCM, with its address and that it answers, is checked over HTTP:
    tests/app/test_fleet_profiles.py::test_above_you_always_links_to_the_passes_page."""
    open_fleet(page, fleets_url, "starlink", "risks")
    for link, there in (("fleet-close-passes", "/events/close-passes"), ("fleet-reentries-soon", "/events/reentries"), ("fleet-reentries-history", "/")):
        address = page.locator(f"#{link}").get_attribute("href")
        assert address.startswith(there), link
        assert page.request.get(fleets_url + address.split("#")[0]).status == 200, (link, address)
    page.locator("#tab-fleet-above").click()
    expect(page.locator("#pane-fleet-above")).to_be_visible()
    page.locator("#fleet-passes").click()
    page.wait_for_url(re.compile(r"/(tools/)?passes"))


def test_each_switch_changes_its_picture(page, fleets_url):
    open_fleet(page, fleets_url, "starlink", "grow")
    changes(page, "#fp-growth", lambda: page.locator("#fp-span button[aria-pressed=false]").first.click())
    changes(page, "#fp-growth", lambda: page.locator("#fp-events [data-event]").first.click())   # older than this view: it widens
    expect(page.locator("#fp-span button").first).to_have_attribute("aria-pressed", "true")
    page.locator("#tab-fleet-orbits").click()
    other = page.locator("#fp-layers button[aria-pressed=false]").first
    height = other.locator("b").inner_text().split()[0]
    changes(page, "#fp-layer", other.click)
    expect(page.locator("#fp-layer-words")).to_contain_text(height)
    planned = page.evaluate("() => window.sattrackFleet.planned")
    assert planned["satellites"] == planned["expected"]        # the picture holds the satellites its label counts
    tilt = page.locator("#fp-tilts button[aria-pressed=false]").first
    name = tilt.locator("b").inner_text()
    changes(page, "#fp-planned-globe", tilt.click)
    expect(page.locator("#fp-planned-globe")).to_have_attribute("aria-label", re.compile(re.escape(f"tilt of {name}")))
    page.locator("#fleet-planned summary").click()
    expect(page.locator("#fp-planned")).to_be_visible()
    page.locator("#tab-fleet-launches").click()
    page.locator("#fp-launch-filter button", has_text="Went wrong").click()
    expect(page.locator("#fp-launches tbody tr")).to_have_count(1)
    open_fleet(page, fleets_url, "gps", "coverage")
    if page.locator("#fp-map-of button").count():
        changes(page, "#fp-map", lambda: page.locator("#fp-map-of button[aria-pressed=false]").first.click())


def test_above_you_follows_the_place_and_the_time(page, fleets_url):
    open_fleet(page, fleets_url, "starlink", "above")
    page.context.grant_permissions(["geolocation"])
    page.context.set_geolocation({"latitude": -33.9, "longitude": 151.2})
    expect(page.locator("#fp-sky-title")).to_contain_text("London")
    page.locator("#fp-place select, select#fp-place").first.select_option(label="Tokyo")
    expect(page.locator("#fp-sky-title")).to_contain_text("Tokyo")
    before = page.locator("#fp-time").inner_text()
    page.locator("#fp-ahead").evaluate("e => { e.value = e.max; e.dispatchEvent(new Event('input', {bubbles: true})) }")
    assert page.locator("#fp-time").inner_text() != before
    page.locator("#fp-here").click()
    expect(page.locator("#fp-sky-title")).not_to_contain_text("Tokyo")
    assert "151" not in page.url and "33.9" not in page.url      # a visitor's place never enters the address


def test_the_lists_sort_search_and_grow(page, fleets_url, records):
    open_fleet(page, fleets_url, "starlink", "orbits")
    rows, moved = page.locator("#fp-moved tbody tr"), records["Starlink"]["moved"]
    first = rows.first.inner_text()
    shown = rows.count()
    page.locator("#fp-moved-more").click()
    assert rows.count() == min(len(moved), shown + 50)
    page.locator("#fp-moved-sort").select_option(index=1)
    assert rows.first.inner_text() != first
    page.locator("#fp-moved-find").fill("no such satellite")
    assert "STARLINK" not in page.locator("#fp-moved").inner_text()
    page.locator("#tab-fleet-launches").click()
    launches, total = page.locator("#fp-launches tbody tr"), len(records["Starlink"]["launches"])
    while page.locator("#fp-launches-more").is_visible():
        page.locator("#fp-launches-more").click()
    expect(launches).to_have_count(total)
    page.locator("#tab-fleet-grow").click()
    years = page.locator("#fp-years tbody tr:visible")
    page.locator("[data-more=fp-years]").click()
    got = [t[:4] for t in years.all_inner_texts()]
    assert got == [str(y["year"]) for y in reversed(records["Starlink"]["years"])]     # each once: the list extends


def test_every_show_more_button_shows_the_rest(page, fleets_url):
    for slug in PANES:
        open_fleet(page, fleets_url, slug)
        for pane in PANES[slug]:
            page.locator(f"#tab-fleet-{pane}").click()
            for target in page.locator(f"#pane-fleet-{pane} [data-more]:visible").evaluate_all("b => b.map(e => e.dataset.more)"):
                held = page.locator(f"#{target} .fp-x")
                before = held.count()
                assert before, (slug, pane, target)
                page.locator(f"[data-more={target}]").click()
                assert held.count() < before, (slug, pane, target)


def test_launches_step_through_in_date_order(page, fleets_url, records):
    open_fleet(page, fleets_url, "starlink", "launches")
    order = [q["launch_date"] for q in reversed(records["Starlink"]["launches"])]
    now = lambda: page.evaluate("window.sattrackFleet.launch")
    at = now()["i"]
    card = page.locator("#fp-build-card").inner_text()
    page.locator("#fp-build [data-go='-1']").click()
    assert now() == {"i": at - 1, "date": order[at - 1], "of": len(order)}
    assert page.locator("#fp-build-card").inner_text() != card
    page.locator("#fp-build [data-go='-1']").press("ArrowLeft")
    assert now()["i"] == at - 2
    page.locator("#fp-build-years [data-year='2024']").click()
    assert now()["date"].startswith("2024")
    page.locator("#fp-build [data-go=bad]").click()
    bad = next(q for q in records["Starlink"]["launches"] if q["outcome"] != "reached_orbit")
    assert now()["date"] == bad["launch_date"]
    expect(page.locator("#fp-build-card")).to_contain_text(bad["failure_cause"][:30])
    page.locator("#fp-build-line").scroll_into_view_if_needed()
    line = page.locator("#fp-build-line").bounding_box()
    page.mouse.click(line["x"] + 4, line["y"] + line["height"] / 2)
    assert now()["date"] == min(d for d in order if d.startswith("2024"))
    page.locator("#fp-build [data-go=play]").click()
    page.wait_for_function("() => window.sattrackFleet.launch.i < 60", timeout=TIMEOUT)
    first = now()["i"]
    page.wait_for_function("i => window.sattrackFleet.launch.i > i", arg=first, timeout=TIMEOUT)


def cross(page, i):
    page.locator("#fp-close").scroll_into_view_if_needed()
    return page.evaluate("""i => { const b = document.querySelector('#fp-close').getBoundingClientRect(), S = window.sattrackFleet.crosses,
      c = S.find(q => q[2] === i); return {x: b.left + c[0], y: b.top + c[1]} }""", i)


def lone_cross(page, past):
    """A cross no other is near, whose row is further down than the list shows."""
    return page.evaluate("""past => { const S = window.sattrackFleet.crosses;
      const far = q => Math.min(...S.filter(o => o !== q).map(o => Math.hypot(o[0] - q[0], o[1] - q[1])));
      return S.filter(q => q[2] >= past).sort((a, b) => far(b) - far(a))[0][2] }""", past)


def picked(page, i, record):
    row = page.locator(f"#fp-close-rows tr[data-pass='{i}']")
    expect(row).to_have_class(re.compile("is-on"))
    expect(row).to_be_in_viewport()
    expect(page.locator("#fp-close-rows .fp-details")).to_have_count(1)
    assert page.evaluate("window.sattrackFleet.pass") == i
    expect(row).to_contain_text(record["close_passes"][i]["other_name"])


@pytest.mark.parametrize("how", ["mouse", "touch"])
def test_a_cross_and_its_row_pick_each_other(browser, fleets_url, records, how):
    context = browser.new_context(viewport={"width": 1280 if how == "mouse" else 390, "height": 844}, has_touch=how == "touch",
                                  is_mobile=how == "touch")
    try:
        page, record = context.new_page(), records["Starlink"]
        open_fleet(page, fleets_url, "starlink", "risks")
        i = lone_cross(page, 6)
        expect(page.locator(f"#fp-close-rows tr[data-pass='{i}']")).to_have_count(0)      # further down than the list shows
        q = cross(page, i)
        (page.mouse.click if how == "mouse" else page.touchscreen.tap)(q["x"] + 6, q["y"] - 5)     # near it is enough
        picked(page, i, record)
        plain = picture(page, "#fp-close")
        button = page.locator("#fp-close-rows tr[data-pass='2'] button").first
        (button.click if how == "mouse" else button.tap)()
        picked(page, 2, record)
        assert picture(page, "#fp-close") != plain                                        # its cross is marked instead
        kind = page.locator("#fp-kinds button").first
        name = kind.get_attribute("data-kind")
        kind.click()
        assert page.evaluate("window.sattrackFleet.crosses.length") == sum(p["other_kind"] == name for p in record["close_passes"])
    finally:
        context.close()


def test_a_cross_and_its_row_pick_each_other_by_keyboard(page, fleets_url, records):
    open_fleet(page, fleets_url, "starlink", "risks")
    page.locator("#fp-close").focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    i = page.evaluate("window.sattrackFleet.pass")
    second = page.evaluate("[...window.sattrackFleet.crosses].sort((a, b) => a[0] - b[0] || a[1] - b[1])[1][2]")
    assert i == second
    picked(page, i, records["Starlink"])
    page.locator("#fp-close-rows tr[data-pass='1'] button").first.press("Enter")
    picked(page, 1, records["Starlink"])


OVERFLOW_JS = """() => {
  const W = document.documentElement.clientWidth, bad = [];
  if (document.scrollingElement.scrollWidth > W) bad.push('page ' + document.scrollingElement.scrollWidth + '>' + W);
  for (const e of document.querySelectorAll('.fp *')) {
    const r = e.getBoundingClientRect();
    if (!r.width || e.closest('.x-xtabs, .fp-years, .fl-scroll')) continue;
    if (r.right > W + 1 || r.left < -1) bad.push(e.tagName + '.' + e.className + ' ' + Math.round(r.right));
  }
  for (const svg of document.querySelectorAll('.fp svg')) {
    const b = svg.getBoundingClientRect(); if (!b.width) continue;
    for (const t of svg.querySelectorAll('text')) { const r = t.getBoundingClientRect(); if (r.left < b.left - 1 || r.right > b.right + 1) bad.push('label ' + t.textContent); }
  }
  for (const L of [window.sattrackFleet.labels, window.sattrackFleet.planned]) if (L) for (const [t, x, y, w, h] of L.labels) if (x < 0 || y < 0 || x + w > L.W + 1 || y + h > L.H + 1) bad.push('globe label ' + t);
  return bad.slice(0, 5);
}"""


def test_the_growth_labels_keep_clear_of_each_other_and_the_lines(page, fleets_url):
    """Each label sits in its own box, a little way off its line; on a laptop none covers a line."""
    page.set_viewport_size({"width": 1366, "height": 900})
    open_fleet(page, fleets_url, "starlink")
    page.locator("#tab-fleet-grow").click()
    for width in (1366, 390):
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(300)
        labels = page.evaluate("window.sattrackFleet.growth.labels")
        assert len(labels) > 3 and all(label["box"] for label in labels), labels
        boxes = [label["box"] for label in labels]
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                assert a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1], labels
        if width > 1000:
            assert not [label for label in labels if label["over"]], labels
        else:
            assert page.locator("#fp-growth .fp-key span").count() == 2


@pytest.mark.parametrize("slug", PANES)
def test_nothing_overflows_at_any_width(browser, fleets_url, slug):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        page = context.new_page()
        open_fleet(page, fleets_url, slug)
        page.evaluate("document.querySelectorAll('.fp details').forEach(d => { d.open = true; })")     # a folded table has no real width
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            for pane in PANES[slug]:
                page.locator(f"#tab-fleet-{pane}").click()
                page.wait_for_timeout(120)
                assert page.evaluate(OVERFLOW_JS) == [], (slug, width, pane)
        assert page.evaluate("window.sattrackFleet.error") is None
    finally:
        context.close()


def test_every_section_reads_without_javascript(browser, fleets_url, records):
    context = browser.new_context(java_script_enabled=False, viewport={"width": 1280, "height": 900})
    try:
        page = context.new_page()
        page.goto(f"{fleets_url}/fleets/starlink")
        for pane in PANES["starlink"]:
            expect(page.locator(f"#pane-fleet-{pane}")).to_be_visible()
        assert page.locator(".fp-js:visible").count() == 0
        expect(page.locator("#fp-years tbody tr:visible")).to_have_count(len(records["Starlink"]["years"]))
    finally:
        context.close()
