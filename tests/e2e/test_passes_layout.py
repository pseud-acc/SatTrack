"""E2E: the Passes page on phones and laptops, and its controls (roadmap 7.1, D-081).

- The device checklist (D-079's design loop): 360 and 320 px with real touch events sent through the browser's
  input pipeline; every screen and state; no sideways scrolling, 40 px touch targets, nothing overlapping or cut off.
  390 px gets the same layout check on every screen of the controls' tour (below), which is on a 390 px phone.
- A laptop: three panes side by side; nothing sits on top of the sky chart or the map.
- No dead controls (owner, 26 Nov 2026): every control the page can show is listed in CONTROLS with the test that
  checks its effect; a tour of the page fails if it meets one that isn't listed, or never meets one that is.
"""
import re

import pytest
from playwright.sync_api import expect

import test_look_now
import test_passes
import test_passes_many
from _passes_support import TIMEOUT, Visit, records, star, stations, which
from test_passes import visit  # noqa: F401 - the fixture

LAYOUT = """() => {
  const out = [], d = document.documentElement, W = window.innerWidth;
  if (d.scrollWidth > W + 1) out.push(`sideways scroll: ${d.scrollWidth} > ${W}`);
  const seen = [];
  for (const e of document.querySelectorAll('#page-passes button, #page-passes a, #page-passes input, #page-passes summary')) {
    const r = e.getBoundingClientRect();
    if (!r.width || !r.height || !e.checkVisibility({ contentVisibilityAuto: true, visibilityProperty: true })) continue;   // e.g. inside a closed <details>
    const name = e.id || e.textContent.trim().slice(0, 24);
    if (r.left < -1 || r.right > W + 1) out.push(`off the screen: ${name}`);
    if (W < 600 && r.height < 39.5 && e.type !== 'checkbox' && !e.closest('#p-credits')) out.push(`touch target ${Math.round(r.height)} px: ${name}`);
    for (const [other, o] of seen) {
      if (e.contains(other) || other.contains(e)) continue;
      const w = Math.min(r.right, o.right) - Math.max(r.left, o.left), h = Math.min(r.bottom, o.bottom) - Math.max(r.top, o.top);
      if (w > 1 && h > 1) out.push(`overlap: ${name} and ${other.id || other.textContent.trim().slice(0, 24)}`);
    }
    seen.push([e, r]);
  }
  for (const e of document.querySelectorAll('#page-passes .p-pass-head, #page-passes .p-count, #page-passes .p-num, #page-passes .p-table, #page-passes .p-tz, #page-passes .p-satpick, #page-passes .p-locline')) {
    if (e.scrollWidth > e.clientWidth + 1) out.push(`cut off: ${e.className}`);
  }
  return out;
}"""


def swipe(page, x, y0, y1, steps=6):
    """A real touch drag through the browser's input pipeline (CDP), not a scripted scroll. The finger rests before
    it lifts, so the page isn't left coasting: Chromium uses the next tap to stop a coasting page, not as a tap."""
    cdp = page.context.new_cdp_session(page)
    point = lambda y: [{"x": round(x), "y": round(y), "id": 1}]
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": point(y0)})
    for k in range(1, steps + 1):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": point(y0 + (y1 - y0) * k / steps)})
        page.wait_for_timeout(20)
    page.wait_for_timeout(250)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_timeout(300)


# Widths by the CSS that can change this page on a phone (31 Dec 2026): passes.css changes only at 768 and 1100 px and
# the script's phone layout is below 600 px, so 361 to 599 px is one class; the shell (assets/04_shell.css) changes at
# 360 px (the tabs' type) and at 340 px (the data-age word). 360 px is the owner's checklist width and 320 px the
# narrowest supported; 390 px is checked on the controls' tour below; 430 px was the same class as 390.
@pytest.mark.parametrize("width, height", [(360, 740), (320, 568)])
def test_every_screen_fits_a_phone_and_works_by_touch(visit, width, height):
    v = visit(width=width, height=height, flag=stations())
    page = v.open()

    def check(where):
        page.wait_for_timeout(150)
        found = page.evaluate(LAYOUT)
        assert found == [], f"{width} px, {where}: {found}"
    expect(page.locator("#p-tz-use")).to_be_visible(timeout=TIMEOUT)
    page.wait_for_timeout(600)
    check("place first")
    page.locator("#p-tile-map").tap()
    v.wait("[...document.querySelectorAll('#p-map img')].every(e => e.complete)")
    page.locator("#p-map").scroll_into_view_if_needed()
    box = page.locator("#p-map").bounding_box()
    page.touchscreen.tap(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.25)
    assert abs(v.state("S.pending.lat") - 45) < 1.5 and abs(v.state("S.pending.lon")) < 1.5
    check("map")
    # a swipe up over the map (not zoomed) scrolls the page, and doesn't move the pin
    before, top = v.state("[S.pending.lat, S.pending.lon]"), page.evaluate("window.scrollY")
    box = page.locator("#p-map").bounding_box()
    swipe(page, box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.8, box["y"] + box["height"] * 0.8 - 160)
    assert page.evaluate("window.scrollY") > top + 40 and v.state("[S.pending.lat, S.pending.lon]") == before
    page.locator("#p-zoom-in").tap()
    expect(page.locator("#p-map img")).to_have_count(8)
    assert v.state("S.zoom") == 2
    check("map zoomed")
    page.locator("#p-tile-dials").tap()
    check("dials")
    # a swipe up on a dial turns it one step per 18 px (three steps in 60 px) and the page stays put
    page.locator("#p-wheel-lat").scroll_into_view_if_needed()
    wheel = page.locator("#p-wheel-lat .p-wheel-ghost").first.bounding_box()
    lat, top = v.state("S.pending.lat"), page.evaluate("window.scrollY")
    y = wheel["y"] + wheel["height"] / 2
    swipe(page, wheel["x"] + wheel["width"] / 2, y, y - 60, steps=15)   # a finger's pace: 60 px in 0.3 s
    assert v.state("S.pending.lat") == lat + 3 and page.evaluate("window.scrollY") == top
    assert page.locator("#p-val-lat").inner_text() == f"{lat + 3:.0f}° N"
    # the dials' own button, just under them, takes the place they show
    page.locator("#p-dials-use").tap()
    v.listed()
    assert v.state("S.place.lat") == lat + 3
    check("tonight, from the dials")
    page.locator("#p-place-change").tap()
    expect(page.locator("#p-tz-use")).to_be_visible()
    check("the location screen again, with a recent place")
    page.locator("#p-tz-use").tap()
    v.listed()
    expect(page.locator("#p-place-name")).to_have_text("near London")
    check("tonight")
    page.locator(".p-pass-head").first.tap()
    expect(page.locator(".p-pass-more")).to_be_visible()
    check("tonight, a pass opened")
    page.locator("#p-view-table").tap()
    check("tonight, table")
    page.locator("#p-pick-link").tap()
    expect(page.locator(".st-search-row").first).to_be_visible(timeout=TIMEOUT)
    check("picker")
    # a swipe inside the list scrolls the list
    lst = page.locator(".st-search-list").bounding_box()
    shown_to = page.locator(".st-topbar .st-nav").bounding_box()["y"]   # the screen above the phone's tabs (D-121)
    swipe_from, swipe_to = min(lst["y"] + lst["height"], height, shown_to) - 40, lst["y"] + 30
    swipe(page, lst["x"] + lst["width"] / 2, swipe_from, swipe_to)
    # more than 100 px, or on a short screen (320 x 568) most of the way the finger went
    scrolled = page.locator(".st-search-list").evaluate("e => e.scrollTop")
    assert scrolled > min(100, 0.6 * (swipe_from - swipe_to)), (scrolled, swipe_from - swipe_to)
    page.locator("#sat-search-input").fill(records()[star()]["object_name"].lower())
    expect(page.locator(".st-search-row").first.locator(".st-search-name")).to_have_text(records()[star()]["object_name"], timeout=TIMEOUT)
    page.locator(".st-search-row").first.tap()
    v.listed()
    page.locator("#p-view-cards").tap()
    check("a satellite's passes")
    page.locator("#p-filters-sum").tap()
    page.locator("#p-chip-all").tap()
    page.locator("#p-angle-20").tap()
    expect(page.locator(".p-angle-text")).to_have_text("20°")
    check("filters open, all passes")
    page.locator(".p-pass-head").first.tap()
    expect(page.locator(".p-pass-more")).to_be_visible()
    check("a pass opened")
    page.locator("#p-view-table").tap()
    expect(page.locator("#p-csv")).to_be_visible()
    check("table")
    # all satellites (a long list, a page at a time) and the Filter screen
    which(page, "all", tap=True)
    v.wait("window.sattrackPasses.tonight && window.sattrackPasses.tonight.total !== null && !window.sattrackPasses.busy", 300)
    page.locator("#p-view-cards").tap()
    check("all satellites")
    which(page, "filter", tap=True)
    expect(page.locator("#p-filter-count")).to_contain_text("match", timeout=TIMEOUT)
    check("the filter screen")
    page.locator("#p-filter-back").tap()
    # the phone's tabs stay on screen over the page, More lit (it holds the tools on a phone, D-144)
    expect(page.locator("#nav-etc")).to_be_in_viewport()
    expect(page.locator("#nav-etc")).to_have_class(re.compile(r"\bactive\b"))
    assert v.errors == []


def test_a_laptop_shows_three_panes_side_by_side(visit):
    """Left: satellite, place and filters. Middle: the cards or the table. Right: the chosen pass with its sky chart.
    Nothing sits on top of the chart."""
    v = visit(width=1366, height=820)
    page = v.open_star()
    found = page.evaluate(LAYOUT)
    assert found == [], found
    side, mid, detail = (page.locator(s).bounding_box() for s in (".p-side", ".p-mid", "#p-detail"))
    assert side["x"] + side["width"] <= mid["x"] and mid["x"] + mid["width"] <= detail["x"]
    assert abs(side["width"] - 340) <= 1 and abs(detail["width"] - 340) <= 1
    for control in ("#p-sat-change", "#p-place-change", "#p-remember", "#p-chip-visible", "#p-span-5", "#p-angle-10"):
        b = page.locator(control).bounding_box()
        assert side["x"] <= b["x"] and b["x"] + b["width"] <= side["x"] + side["width"], control
    assert page.locator(".p-pass-more:visible").count() == 0   # on a laptop a card opens in the right pane
    first = page.locator("#p-detail .p-h2").inner_text()
    page.locator(".p-pass-head").nth(1).click()
    expect(page.locator("#p-detail .p-h2")).not_to_have_text(first)
    assert page.locator(".p-pass.is-picked").count() == 1
    dome = page.locator("#p-detail svg.p-dome")
    expect(dome).to_be_visible()
    assert dome.locator("polyline.p-dome-path").count() == 2
    assert dome.get_attribute("aria-label").startswith("Sky chart of the pass: Look ")
    d = dome.bounding_box()
    over = page.evaluate("""([x, y, w, h]) => [...document.querySelectorAll('#page-passes button, #page-passes a')].filter((e) => {
        const r = e.getBoundingClientRect(); return r.width && r.left < x + w && r.right > x && r.top < y + h && r.bottom > y; }).map((e) => e.id)""",
                         [d["x"], d["y"], d["width"], d["height"]])
    assert over == []
    expect(page.locator("#p-detail .p-num tbody tr")).to_have_count(3)
    with page.expect_download() as got:   # the chosen pass's own button
        page.locator("#p-detail button", has_text="Remind me").click()
    assert got.value.suggested_filename.endswith(".ics")
    page.locator("#p-view-table").click()
    assert page.locator("#p-detail").count() == 0 and page.evaluate(LAYOUT) == []
    assert v.errors == []


def test_keyboard_focus_stays_on_a_control_after_it_is_used(visit):
    v = visit()
    page = v.open_star()
    page.locator("#p-chip-all").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#p-chip-all")).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("document.activeElement.id") == "p-chip-all"
    assert page.locator("#p-chip-visible").get_attribute("aria-pressed") == "false"
    outline = page.locator("#p-chip-all").evaluate("e => getComputedStyle(e).outlineStyle")
    assert outline != "none"   # the tokens' focus ring


# ---- no dead controls ------------------------------------------------------------------------------------------------

HERE = "test_passes_layout"
# Every control the page can show, by the stem of its id, and the test that checks what it does
CONTROLS = {
    "p-tz-use": "test_the_time_zone_gives_a_rough_guess_in_one_tap",
    "p-tile-geo": "test_my_location_is_asked_for_on_a_tap_and_rounded_to_about_1_km",
    "p-tile-map": "test_a_tap_on_the_map_sets_the_place",
    "p-map": "test_a_tap_on_the_map_sets_the_place",
    "p-zoom-in": "test_a_tap_on_the_map_sets_the_place",
    "p-zoom-out": "test_a_tap_on_the_map_sets_the_place",
    "p-map-use": "test_a_tap_on_the_map_sets_the_place",
    "p-tile-dials": "test_the_dials_set_an_exact_place_without_typing",
    "p-step": "test_the_dials_set_an_exact_place_without_typing",
    "p-up": "test_the_dials_set_an_exact_place_without_typing",
    "p-down": "test_the_dials_set_an_exact_place_without_typing",
    "p-val": "test_the_dials_set_an_exact_place_without_typing",
    "p-type": "test_the_dials_set_an_exact_place_without_typing",
    "p-dials-use": "test_the_dials_set_an_exact_place_without_typing",
    "p-city": "test_place_names_and_big_city_chips_come_from_the_place_list",
    "p-recent": "test_remember_keeps_the_place_on_this_device_only_while_ticked",
    "p-remember": "test_remember_keeps_the_place_on_this_device_only_while_ticked",
    "p-place-back": HERE,
    "p-place-change": "test_remember_keeps_the_place_on_this_device_only_while_ticked",
    "p-pick-link": "test_the_picker_is_the_trackers_browsable_list",
    "p-picker-back": "test_the_picker_is_the_trackers_browsable_list",
    "sat-search": "test_the_picker_is_the_trackers_browsable_list",
    "p-sat-change": "test_the_picker_is_the_trackers_browsable_list",
    "p-which-best": "test_the_tab_asks_for_the_place_first_then_lists_tonight",
    "p-which-one": "test_the_picker_is_the_trackers_browsable_list",
    "p-globe": "test_the_tab_asks_for_the_place_first_then_lists_tonight",
    "p-back-tracker": "test_the_trackers_card_opens_passes_with_the_satellite",
    "p-filters-sum": HERE,
    "p-chip-visible": "test_visible_and_all_passes_the_span_and_the_angle_change_the_list",
    "p-chip-all": "test_visible_and_all_passes_the_span_and_the_angle_change_the_list",
    "p-span": "test_visible_and_all_passes_the_span_and_the_angle_change_the_list",
    "p-angle": "test_visible_and_all_passes_the_span_and_the_angle_change_the_list",
    "p-view-cards": "test_the_place_is_in_no_request_and_never_in_the_address",
    "p-view-table": "test_the_table_sorts_and_downloads_a_csv_of_what_it_shows",
    "p-sort": "test_the_table_sorts_and_downloads_a_csv_of_what_it_shows",
    "p-csv": "test_the_table_sorts_and_downloads_a_csv_of_what_it_shows",
    "p-pass": "test_cards_list_the_visible_passes_and_open_into_numbers",
    "p-ics": "test_remind_me_downloads_a_calendar_file_for_the_pass",
    "p-all": "test_the_tab_asks_for_the_place_first_then_lists_tonight",
    "p-look": "test_look_now_is_offered_for_every_listed_pass_and_from_tonights_list",   # tests/e2e/test_look_now.py
    "p-replay": "test_replay_plays_the_pass_on_its_own_clock",                             # tests/e2e/test_look_now.py
    # many satellites at once (D-085): tests/e2e/test_passes_many.py
    "p-which-all": "test_all_satellites_lists_the_visible_passes_best_first_a_page_at_a_time",
    "p-order-best": "test_worth_looking_up_adds_bright_objects_and_ranks_the_stations_first",
    "p-order-soon": "test_worth_looking_up_adds_bright_objects_and_ranks_the_stations_first",
    "p-more": "test_all_satellites_lists_the_visible_passes_best_first_a_page_at_a_time",
    "p-sat-add": "test_choose_satellites_takes_several_from_the_browsable_list",
    "p-chosen": "test_choose_satellites_takes_several_from_the_browsable_list",
    "p-which-filter": "test_filter_starts_from_the_space_stations_with_quick_picks_and_every_tracker_filter",
    "p-f": "test_filter_starts_from_the_space_stations_with_quick_picks_and_every_tracker_filter",
    "p-filter-back": "test_filter_starts_from_the_space_stations_with_quick_picks_and_every_tracker_filter",
    "p-filter-clear": "test_filter_starts_from_the_space_stations_with_quick_picks_and_every_tracker_filter",
    "p-filter-use": "test_filter_starts_from_the_space_stations_with_quick_picks_and_every_tracker_filter",
    "p-filter-change": "test_filter_starts_from_the_space_stations_with_quick_picks_and_every_tracker_filter",
    "p-faq-link": HERE,
    "p-sources-link": HERE,
}
STEM = re.compile(r"^(p-(?:step|up|down|val|type|city|recent|span|angle|sort|pass|ics|all|look|replay|globe|f|chosen-x))-.*$")
VISIBLE = """() => [...document.querySelectorAll('#page-passes button, #page-passes a, #page-passes input, #page-passes summary, #page-passes [tabindex]')]
  .filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && e.checkVisibility({ contentVisibilityAuto: true, visibilityProperty: true }); })
  .map((e) => e.closest('#sat-search') ? 'sat-search' : (e.id || e.getAttribute('data-k') || ('(no id) ' + e.textContent.trim().slice(0, 30))))"""


def test_every_control_the_page_shows_has_an_effect_check(browser, base_url):
    """Run as production does: a tour of every screen and state, on a phone (where the filters fold away) and a
    laptop, collects each control a visitor can see. Each must be listed in CONTROLS with a test that exists, and
    every listed control must have been seen, so a control can neither ship unchecked nor linger in the list. The
    controls marked HERE are checked in this test: the way back from the location screen, the filters' fold on a
    phone, and the two plain links."""
    seen = set()
    for width, height in ((390, 844), (1366, 820)):
        # the laptop's tour has brightness estimates in its data (schema 5's field, added here), so the order is offered
        def mags(doc):
            for r in doc["records"]:
                r["estimated_standard_magnitude"] = 9.0 if r["satcat_id"] in stations() else None
        v = Visit(browser, base_url, width=width, height=height, flag=stations(), edit=mags if width > 600 else None)
        try:
            page = v.open()
            tour = []

            def collect():
                page.wait_for_timeout(150)
                seen.update(STEM.sub(r"\1", c) for c in page.evaluate(VISIBLE))
                if v.phone:   # the 390 px phone's layout, on every screen of the tour (was a second touch journey)
                    found = page.evaluate(LAYOUT)
                    assert found == [], f"{width} px, the controls' tour, screen {len(tour) + 1}: {found}"
                tour.append(None)
            expect(page.locator("#p-cities")).to_be_visible(timeout=TIMEOUT)
            collect()
            page.locator("#p-tile-map").click(); collect()
            page.locator("#p-tile-dials").click(); collect()
            page.locator("#p-val-lat").click(); collect()
            page.keyboard.press("Escape")
            page.locator("#p-remember").check()
            v.use_time_zone(); collect()
            page.locator(".p-pass-head").first.click(); collect()
            page.locator("#p-view-table").click(); collect()
            page.locator("#p-pick-link").click()
            expect(page.locator(".st-search-row").first).to_be_visible(timeout=TIMEOUT); collect()
            page.locator("#sat-search-input").fill(str(stations()[0]))
            page.locator(f'.st-search-row[data-id="{stations()[0]}"]').click(timeout=TIMEOUT)
            v.listed(); collect()
            if v.phone:   # the filters fold away on a phone: the summary opens them
                assert not page.locator("#p-chip-all").is_visible()
                page.locator("#p-filters-sum").click()
                expect(page.locator("#p-chip-all")).to_be_visible()
                collect()
            page.locator("#p-view-cards").click()
            page.locator(".p-pass-head").first.click(); collect()
            # several satellites, all satellites, a filter
            page.locator("#p-sat-add").click()
            page.locator("#sat-search-input").fill(str(stations()[1]))
            page.locator(f'.st-search-row[data-id="{stations()[1]}"]').click(timeout=TIMEOUT)
            expect(page.locator("#p-title")).to_have_text("Your satellites tonight", timeout=TIMEOUT); collect()
            which(page, "all")
            v.wait("window.sattrackPasses.tonight && window.sattrackPasses.tonight.total !== null && !window.sattrackPasses.busy", 300)
            collect()   # (on a phone the filters stay open from above)
            which(page, "filter")
            expect(page.locator("#p-filter-count")).to_contain_text("match", timeout=TIMEOUT); collect()
            page.locator("#p-f-status-All").click()
            expect(page.locator("#p-filter-use")).to_be_enabled(timeout=TIMEOUT)
            page.locator("#p-filter-use").click()
            expect(page.locator("#p-title")).to_have_text("Filtered satellites tonight"); collect()
            which(page, "one")
            page.locator("#sat-search-input").fill(str(stations()[0]))
            page.locator(f'.st-search-row[data-id="{stations()[0]}"]').click(timeout=TIMEOUT)
            v.listed()
            page.locator("#p-place-change").click(); collect()
            page.locator("#p-place-back").click()   # back to the passes, the place unchanged
            expect(page.locator("#p-title")).to_have_text(re.compile("^Passes of "))
            assert v.state("S.place.name") == "near London"   # named from Natural Earth's place list
            assert page.locator("#p-sources-link").get_attribute("href") == "/sources"
            page.locator("#p-faq-link").click()
            expect(page.locator(".x-thead", has_text="Seeing satellites pass")).to_be_visible(timeout=TIMEOUT)
            assert v.errors == []
        finally:
            v.close()
    seen = {"p-chosen" if c == "p-chosen-x" else c for c in seen}
    unlisted = sorted(seen - set(CONTROLS))
    assert not unlisted, f"controls with no effect check: {unlisted}"
    unseen = sorted(set(CONTROLS) - seen)
    assert not unseen, f"listed controls the tour never saw: {unseen}"
    for name in set(CONTROLS.values()) - {HERE}:
        assert callable(getattr(test_passes, name, None) or getattr(test_look_now, name, None)
                        or getattr(test_passes_many, name, None)), name


@pytest.mark.parametrize("width", [1366, 1440])
def test_a_laptops_location_screen_has_two_columns_and_a_big_map(visit, width):
    """Owner, 8 Dec 2026 ("On laptop, the select location is very narrow" -> option A): the guess, the three ways (as
    rows), Remember and the privacy line in a 400 px left column; the chosen way's panel on the right, the map by
    default, far bigger than in the old 560 px column, with the faded preview under it. Measured in one step once the
    page has settled (88dffde)."""
    v = visit(width=width, height=900)
    page = v.open()
    expect(page.locator("#p-tz-use")).to_be_visible(timeout=TIMEOUT)
    v.wait("window.sattrackPasses.ready && window.sattrackPasses.zones")
    page.wait_for_timeout(300)
    box = page.evaluate("""() => Object.fromEntries(['.p-place-left', '.p-place-right', '#p-map', '#p-tile-geo', '#p-tile-map',
      '#p-tile-dials', '#p-remember', '#p-privacy', '#p-teaser'].map((s) => { const e = document.querySelector(s);
      if (!e) return [s, null]; const r = e.getBoundingClientRect(); return [s, [r.left, r.top, r.width, r.height]]; }))""")
    left, right = box[".p-place-left"], box[".p-place-right"]
    assert abs(left[2] - 400) <= 1 and right[0] >= left[0] + left[2] + 20
    for part in ("#p-tile-geo", "#p-tile-map", "#p-tile-dials", "#p-privacy"):   # the ways and the promise: left
        assert left[0] - 1 <= box[part][0] and box[part][0] + box[part][2] <= left[0] + left[2] + 1, part
    tiles = [box[t] for t in ("#p-tile-geo", "#p-tile-map", "#p-tile-dials")]
    assert tiles[0][1] < tiles[1][1] < tiles[2][1] and all(abs(t[2] - 400) <= 1 for t in tiles)   # rows, full width
    assert box["#p-map"] and right[0] - 1 <= box["#p-map"][0]   # the map by default, on the right
    old = 560 - 2 * 13   # the old column's map: 560 px less the panel's border and padding
    assert box["#p-map"][2] >= (1.75 if width >= 1440 else 1.6) * old, box["#p-map"][2]
    assert box["#p-teaser"][1] > box["#p-map"][1] + box["#p-map"][3] and right[0] - 1 <= box["#p-teaser"][0]
    assert page.evaluate(LAYOUT) == []
    # the other ways open on the right too; a tap on the open one keeps it open
    page.locator("#p-tile-dials").click()
    expect(page.locator(".p-place-right #p-dials-panel")).to_be_visible()
    page.locator("#p-tile-dials").click()
    expect(page.locator(".p-place-right #p-dials-panel")).to_be_visible()
    page.locator("#p-tile-map").click()
    page.locator("#p-map-use").click()
    v.listed()
    assert v.errors == []


def test_the_laptops_left_panel_wraps_no_line(visit):
    """Owner, 8 Dec 2026: the left column is 340 px so "★ Worth looking up" and "London · 51.51° N, 0.13° W" each stay
    on one line. Counted as the lines the browser lays the text out on, once the page has settled (88dffde).
    At 1366 px only (31 Dec 2026; was 1440 px too): the column is a fixed 340 px from 1100 px up and no rule of the
    page or the shell changes between the two widths; 1440 px keeps its layout check on the location screen above."""
    v = visit(width=1366, height=900)
    page = v.open()
    v.use_time_zone()
    v.wait("window.sattrackPasses.ready && !window.sattrackPasses.busy")
    lines = page.evaluate("""() => { const count = (e) => { const r = document.createRange(); r.selectNodeContents(e);
        return new Set([...r.getClientRects()].map((q) => Math.round(q.top))).size; };
      return [count(document.querySelector('#p-which-best span')), count(document.querySelector('.p-panelA .p-loc-text')),
              document.querySelector('.p-panelA .p-loc-text').textContent]; }""")
    assert lines[0] == 1 and lines[1] == 1, lines
    assert lines[2] == "near London · 51.51° N, 0.13° W"   # named from Natural Earth's places (D-082, amended)
    assert page.evaluate(LAYOUT) == []
    assert v.errors == []
