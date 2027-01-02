"""E2E: the Passes page (roadmap 7.1; D-081, D-082), in headless Chromium on the sample data, as production runs it.

- Parity: the page's own worker against an independent predictor (tests/e2e/_passes_reference.py: Python's sgp4 and
  geometry written out there): every pass's rise, highest point and set within a few seconds, and which passes are
  visible.
- Journeys: the tracker card's "Passes over me" opens the page with the satellite; each way of choosing a place;
  cards that open into numbers; the table, its sorting and the CSV; the reminder file; Remember; the tab opened
  directly ("Worth looking up", Which satellites and When, the satellite picker); the phone's Back button.
- Privacy: the place is in no request and never in the address; it is stored only while Remember is ticked.

Layout on phones and laptops, touch, and the "no dead controls" list are in tests/e2e/test_passes_layout.py.
Set-up (the clock, the sample's stand-in space stations): tests/e2e/_passes_support.py.
"""
import csv
import io
import json
import re

import pytest
from playwright.sync_api import expect

import _passes_reference as reference
from app.core.viewer import SEA_ICE
from _passes_support import (DAWN_MS, DAY, LOCAL_ONLY, LONDON, NOW_MS, TIMEOUT, Visit, big_cities, clock,
                             expected, firm, low_orbit_ids, nearest_place_name, place_list, records, star, stations,
                             which, without_brightness)
from test_journeys import open_pane


def rect(page, selector):
    """An element's box ({x, y, width, height}, as Playwright's bounding_box) read in one step in the page, so it can't
    be lost to a redraw between finding the element and measuring it."""
    return page.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect();"
                         " return {x: r.x, y: r.y, width: r.width, height: r.height}; }", selector)


@pytest.fixture
def visit(browser, base_url):
    made = []

    def make(**kwargs):
        made.append(Visit(browser, base_url, **kwargs))
        return made[-1]
    yield make
    for v in made:
        v.close()


# ---- parity ---------------------------------------------------------------------------------------------------------

ASK_WORKER = """async ([ids, lat, lon, fromMs, days, minAngle]) => {
  const cfg = JSON.parse(document.getElementById("page-passes").dataset.config);
  const w = new Worker(cfg.worker, { type: "module" });
  const ask = (msg, type) => new Promise((resolve, reject) => {
    const on = (e) => {
      if (e.data.type === "error") reject(new Error(e.data.error));
      if (e.data.type === type && (msg.id === undefined || e.data.id === msg.id)) { w.removeEventListener("message", on); resolve(e.data); }
    };
    w.addEventListener("message", on); w.postMessage(msg);
  });
  await ask({ type: "init", data: cfg.data, satellite: cfg.satellite, core: cfg.core }, "ready");
  const out = {};
  for (const id of ids) out[id] = await ask({ type: "passes", id: "p" + id, satcatId: id, lat, lon, fromMs, days, minAngle }, "passes");
  w.terminate();
  return out;
}"""


@pytest.mark.parametrize("place, min_angle", [(LONDON, 10), ((-33.87, 151.21), 20), ((64.15, -21.94), 40)],
                         ids=["London-10", "Sydney-20", "Reykjavik-40"])
def test_passes_match_python_sgp4_and_independent_geometry(visit, place, min_angle):
    """Twelve low-orbit sample satellites, two days, three places and angles: the page's worker finds the same passes
    as the reference, with rise, highest point and set within 2 s, the highest angle within 0.05 degrees and bearings
    within 0.5 degrees; the same passes are visible, their visible stretch within 10 s (the reference's shadow is a
    cylinder, the page's has a penumbra)."""
    v = visit()
    page = v.open()
    ids = list(low_orbit_ids()[:12])
    got = page.evaluate(ASK_WORKER, [ids, place[0], place[1], NOW_MS, 2, min_angle])
    compared = visible = 0
    for satcat_id in ids:
        want = reference.passes(records()[satcat_id], place[0], place[1], NOW_MS, NOW_MS + 2 * DAY, min_angle)
        have = got[str(satcat_id)]["passes"]
        # a pass whose highest point only just clears the angle may exist for one and not the other
        sure = [p for p in want if p["peak"]["angle"] > min_angle + 0.05]
        assert len(sure) <= len(have) <= len(want), (satcat_id, len(have), len(want))
        for w in sure:
            h = min(have, key=lambda p: abs(p["peak"]["t"] - w["peak"]["t"]))
            for key in ("rise", "set"):
                assert abs(h[key]["t"] - w[key]["t"]) <= 2000, (satcat_id, key, h[key]["t"] - w[key]["t"])
                turn = abs((h[key]["az"] - w[key]["bearing"] + 180) % 360 - 180)
                assert turn <= 0.5, (satcat_id, key, turn)
            assert abs(h["peak"]["el"] - w["peak"]["angle"]) <= 0.05, (satcat_id, h["peak"]["el"], w["peak"]["angle"])
            assert abs(h["peak"]["t"] - w["peak"]["t"]) <= 3000, (satcat_id, h["peak"]["t"] - w["peak"]["t"])
            compared += 1
            if 20 <= w["run_seconds"] <= 40:
                continue   # at the half-minute limit the two shadow models may fall either side
            assert h["visible"] == w["visible"], (satcat_id, w)
            if w["visible"]:
                visible += 1
                assert abs(h["vis"]["start"]["t"] - w["start"]) <= 10000, (satcat_id, w)
                assert abs(h["vis"]["end"]["t"] - w["end"]) <= 10000, (satcat_id, w)
    assert compared >= 15, compared
    if place == LONDON:
        assert visible >= 5, visible   # late November in London: long nights, plenty to compare
    assert v.errors == []


def test_a_geostationary_satellite_never_rises_or_sets(visit):
    """Not a pass list: the page says where it stays, or that it stays out of sight."""
    geo = next(i for i, r in records().items() if r["orbit_class"] == "GEO")
    v = visit()
    v.open(f"/passes?sat={geo}")
    v.use_time_zone()
    text = v.page.locator("#p-empty").inner_text()
    assert "doesn't rise or set here" in text or "doesn't rise higher than 10°" in text
    assert v.page.locator(".p-pass").count() == 0 and v.errors == []


# ---- journeys ------------------------------------------------------------------------------------------------------

def test_the_trackers_card_opens_passes_with_the_satellite(visit):
    """"Passes over me" on the card is a link to /passes?sat=<SATCAT number>; the page opens with that satellite
    chosen and asks only for the place."""
    v = visit()
    page = v.page
    sid = star()
    page.goto(f"{v.base}/sat_visualisation#v=1&sat={sid}", wait_until="domcontentloaded")
    v.wait("window.sattrackViewer && window.sattrackViewer.ready")
    page.locator("#sattrack-select-more").click()   # card A: the link is in the card's More list
    link = page.locator("#sattrack-select-passes")
    expect(link).to_be_visible(timeout=TIMEOUT)
    assert link.locator(".sattrack-select-al").inner_text() == "Passes over me" and link.get_attribute("href") == f"/passes?sat={sid}"
    link.click()
    expect(page.locator("#p-title")).to_have_text("Where will you be watching from?", timeout=TIMEOUT)
    expect(page.locator(".p-satpick b")).to_have_text(records()[sid]["object_name"], timeout=TIMEOUT)
    assert page.url == f"{v.base}/passes?sat={sid}"
    expect(page.locator("#nav-passes")).to_have_class(re.compile(r"\bactive\b"))   # its own label (D-147)
    v.use_time_zone()
    expect(page.locator("#p-title")).to_have_text(f"Passes of {records()[sid]['object_name']}")
    expect(page.locator("#p-back-tracker")).to_have_attribute("href", f"/sat_visualisation#v=1&sat={sid}")


def test_cards_list_the_visible_passes_and_open_into_numbers(visit):
    v = visit(width=900, height=900)   # between the phone and the three-pane layout: a card opens in place
    page = v.open_star()
    want = expected(star())
    seen = [p for p in want if p["visible"]]
    expect(page.locator(".p-pass")).to_have_count(len(seen))
    hidden = len(want) - len(seen)
    assert page.locator("#p-summary").inner_text() == (
        f"{len(seen)} visible passes in the next 5 days" + (f" ({hidden} not visible hidden)" if hidden else ""))
    first = page.locator(".p-pass").first
    assert first.locator(".p-time").inner_text() == clock(seen[0]["start"])
    assert first.locator(".p-day").inner_text() in ("Tonight", "Tomorrow")
    assert re.fullmatch(r"Look [NESW]{1,3} → [NESW]{1,3}", first.locator(".p-what-1").inner_text())
    assert re.fullmatch(r"\d+ (min|s) · up to \d+°", first.locator(".p-what-2").inner_text())
    assert re.fullmatch(r"[1-5] of 5 stars", first.locator(".p-stars").get_attribute("aria-label"))
    # the countdown is to the first of them
    assert page.locator("#p-count .p-count-lbl").inner_text() == "Next visible pass"
    assert re.match(r"in (\d+ h )?\d+ min", page.locator("#p-count-big").inner_text())
    assert f"{clock(seen[0]['start'])} · look " in page.locator("#p-count .p-count-line").inner_text()
    # opened in place: three rows with times to the second, the angle and the compass bearing
    first.locator(".p-pass-head").click()
    rows = [[c.inner_text() for c in r.locator("th, td").all()] for r in first.locator(".p-num tbody tr").all()]
    assert rows[0][0] in ("Rises", "Appears") and rows[1][0] == "Highest" and rows[2][0] in ("Sets", "Fades")
    for r in rows:
        assert re.fullmatch(r"\d\d:\d\d:\d\d", r[1]) and re.fullmatch(r"\d+°", r[2])
        assert re.fullmatch(r"[NESW]{1,3} \d+°( \((shadow|dark enough|sky brightens)\))?", r[3])
    shown = reference.ms_of(f"2026-11-21T{rows[0][1]}Z")
    assert min((shown - seen[0]["start"]) % DAY, (seen[0]["start"] - shown) % DAY) <= 10000
    words = first.locator(".p-words").inner_text()
    assert re.match(r"Look (north|south|east|west)[a-z-]* at \d\d:\d\d", words)   # compass words written out
    # a pass that fades in mid-sky says why
    fading = [n for n, p in enumerate(seen) if p["shadow_at"] and p["end"] < p["set"]["t"] - 20000]
    if fading:
        card = page.locator(".p-pass").nth(fading[0])
        card.locator(".p-pass-head").click()
        last = card.locator(".p-num tbody tr").nth(2)
        assert last.locator("th").inner_text() == "Fades" and last.locator("td").nth(2).inner_text().endswith("(shadow)")
        assert "as it enters Earth's shadow" in card.locator(".p-words").inner_text()
    # the orbit data's age, the uncertainty, the credit and the caution
    age = page.locator("#p-age").inner_text()
    assert re.match(r"Orbit data from \d+ Nov, \d\d:\d\d\. Passes more than 3 days ahead may shift by a few minutes\.", age)
    credits = page.locator("#p-credits").inner_text()
    assert "USSPACECOM via Space-Track.org" in credits
    assert "must not be used for conjunction (collision) assessment" in credits
    assert v.errors == []


def test_visible_and_all_passes_the_span_and_the_angle_change_the_list(visit):
    v = visit(width=900, height=900)   # a card opens in place
    page = v.open_star()
    sid = star()
    visible5 = sum(p["visible"] for p in expected(sid))
    expect(page.locator(".p-pass")).to_have_count(visible5)
    page.locator("#p-chip-all").click()
    expect(page.locator(".p-pass")).to_have_count(len(expected(sid)))
    assert page.locator(".p-pass .p-badge.is-grey").count() == len(expected(sid)) - visible5
    assert page.locator(".p-pass:not(.is-vis) .p-what-1").first.inner_text() in (
        "Daylight pass", "In Earth's shadow", "Too brief to see")
    # Look now and Replay are offered for visible passes only (owner, 7 Dec 2026); the reminder and the globe for all
    hidden = page.locator(".p-pass:not(.is-vis)").first
    hidden.locator(".p-pass-head").click()
    actions = hidden.locator(".p-actions").first
    expect(actions).to_be_visible()
    assert actions.locator("button", has_text="Look now").count() == 0
    assert actions.locator("button", has_text="Replay").count() == 0
    assert actions.locator("button", has_text="Remind me").count() == 1 and actions.locator("a", has_text="Show on globe").count() == 1
    seen = page.locator(".p-pass.is-vis").first
    seen.locator(".p-pass-head").click()
    assert seen.locator(".p-actions button", has_text="Look now").count() >= 1
    assert seen.locator(".p-actions button", has_text="Replay").count() >= 1
    page.locator("#p-span-10").click()
    expect(page.locator("#p-summary")).to_have_text(f"{len(expected(sid, days=10))} passes in the next 10 days", timeout=TIMEOUT)
    page.locator("#p-span-3").click()
    expect(page.locator("#p-summary")).to_have_text(f"{len(expected(sid, days=3))} passes in the next 3 days", timeout=TIMEOUT)
    assert page.locator("#p-span-3").get_attribute("aria-pressed") == "true"
    page.locator("#p-span-5").click()
    page.locator("#p-angle-40").click()
    expect(page.locator(".p-angle-text")).to_have_text("40°")
    high = [p for p in expected(sid, min_angle=40) if p["peak"]["angle"] > 40.1]
    expect(page.locator("#p-summary")).to_have_text(re.compile(rf"^{len(high)} pass(es)? in the next 5 days$"), timeout=TIMEOUT)
    for text in page.locator(".p-pass .p-what-2").all_inner_texts():
        assert int(re.search(r"up to (\d+)°", text)[1]) >= 40
    page.locator("#p-angle-10").click()
    page.locator("#p-span-tonight").click()
    tonight = [p for p in expected(sid, days=1) if p["rise"]["t"] < DAWN_MS]
    expect(page.locator("#p-summary")).to_have_text(re.compile(r" tonight$"), timeout=TIMEOUT)
    assert 1 <= page.locator(".p-pass").count() <= len(tonight)
    page.locator("#p-chip-visible").click()
    expect(page.locator("#p-summary")).to_have_text(re.compile(r"visible pass(es)? tonight"))
    assert v.errors == []


def test_the_table_sorts_and_downloads_a_csv_of_what_it_shows(visit):
    v = visit()
    page = v.open_star()
    sid, want = star(), expected(star())
    page.locator("#p-chip-all").click()
    page.locator("#p-view-table").click()
    expect(page.locator("#p-table tbody tr")).to_have_count(len(want))
    assert [t.strip() for t in page.locator("#p-table thead th").all_inner_texts()] == [
        "When ▲", "Starts", "Highest", "Ends", "Lasts", "How bright", "Stars"]
    highest = lambda: [r.locator("td").nth(2).locator(".p-t2").inner_text() for r in page.locator("#p-table tbody tr").all()]
    by_time = highest()
    page.locator("#p-sort-angle").click()   # highest first
    angles = [int(re.match(r"(\d+)°", t)[1]) for t in highest()]
    assert angles == sorted(angles, reverse=True) and page.locator("th[aria-sort=descending]").count() == 1
    page.locator("#p-sort-angle").click()
    assert [int(re.match(r"(\d+)°", t)[1]) for t in highest()] == sorted(angles)
    page.locator("#p-sort-stars").click()
    stars = [int(t[0]) if t[0].isdigit() else 0 for t in (r.locator("td").last.inner_text() for r in page.locator("#p-table tbody tr").all())]
    assert stars == sorted(stars, reverse=True)
    page.locator("#p-sort-lasts").click()
    page.locator("#p-sort-time").click()
    assert highest() == by_time
    with page.expect_download() as got:
        page.locator("#p-csv").click()
    download = got.value
    assert download.suggested_filename == f"sattrack-passes-{sid}.csv"
    text = open(download.path(), encoding="utf-8-sig").read()
    notes = [line[2:] for line in text.splitlines() if line.startswith("# ")]
    assert notes[0] == f"SatTrack pass predictions for {records()[sid]['object_name']} (SATCAT {sid})"
    assert notes[1].startswith("Seen from 51.51° N, 0.13° W (rounded to 0.01 degrees, about 1 km)")
    assert "All passes that rise higher than 10 degrees above the horizon, from 2026-11-21T16:00:" in notes[2]
    assert "USSPACECOM via Space-Track.org" in notes[4]
    assert notes[5] == "Public element sets must not be used for conjunction (collision) assessment."
    rows = list(csv.DictReader(io.StringIO("\n".join(line for line in text.splitlines() if not line.startswith("#")))))
    assert len(rows) == len(want)
    assert set(rows[0]) >= {"norad_id", "start_utc", "highest_angle_deg", "end_bearing_deg", "visible", "stars"}
    for row, w in zip(rows, want):
        assert row["norad_id"] == str(sid) and row["visible"] == ("1" if w["visible"] else "0")
        if w["visible"]:   # a visible row gives the visible part
            assert abs(reference.ms_of(row["start_utc"]) - w["start"]) <= 10000
            assert abs(reference.ms_of(row["end_utc"]) - w["end"]) <= 10000
        else:
            assert abs(reference.ms_of(row["highest_utc"]) - w["peak"]["t"]) <= 3000
            assert abs(float(row["highest_angle_deg"]) - w["peak"]["angle"]) <= 0.1
    assert v.errors == []


def test_remind_me_downloads_a_calendar_file_for_the_pass(visit):
    v = visit(width=900, height=900)
    page = v.open_star()
    seen = [p for p in expected(star()) if p["visible"]]
    page.locator(".p-pass-head").first.click()
    with page.expect_download() as got:
        page.locator(".p-pass .p-actions button", has_text="Remind me").click()
    text = open(got.value.path(), encoding="utf-8", newline="").read()
    assert re.fullmatch(rf"sattrack-pass-{star()}-\d{{8}}T\d{{6}}Z\.ics", got.value.suggested_filename)
    assert text.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n") and text.endswith("END:VEVENT\r\nEND:VCALENDAR\r\n")
    start = re.search(r"DTSTART:(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)Z", text).groups()
    assert abs(reference.ms_of("{}-{}-{}T{}:{}:{}Z".format(*start)) - seen[0]["start"]) <= 10000
    unfolded = text.replace("\r\n ", "")
    assert f"SUMMARY:{records()[star()]['object_name']} passes near London" in unfolded   # named from the place list
    assert "TRIGGER:-PT10M" in text and "USSPACECOM via Space-Track.org" in unfolded
    assert "51.5" not in text and "0.13" not in text   # the place's name at most, never its coordinates
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))


# ---- choosing a place ------------------------------------------------------------------------------------------------

def test_the_time_zone_gives_a_rough_guess_in_one_tap(visit):
    v = visit(tz="Australia/Sydney")
    page = v.open(f"/passes?sat={star()}")
    expect(page.locator("#p-tz .p-lbl")).to_have_text("Rough guess from your time zone")
    expect(page.locator("#p-tz-place")).to_have_text("Sydney")
    assert [t.locator("b").inner_text() for t in page.locator(".p-tile").all()] == ["My location", "On the map", "Coordinates"]
    assert [t.locator("span").inner_text() for t in page.locator(".p-tile").all()] == ["One tap", "Tap a spot", "Scroll to set"]
    assert page.locator("#p-tile-dials svg").get_attribute("viewBox") == "0 0 32 32"   # the gridded globe
    assert page.locator("#p-tile-dials svg ellipse").count() == 1 and page.locator("#p-tile-dials svg circle").count() == 1
    v.use_time_zone()
    assert nearest_place_name(-33.87, 151.22) == "Sydney"   # the IANA place is in Natural Earth's list
    expect(page.locator("#p-place-name")).to_have_text("near Sydney")
    assert v.state("[S.place.lat, S.place.lon]") == [-33.87, 151.22]


def test_a_device_with_no_listed_time_zone_gets_no_guess(visit):
    v = visit(tz="UTC")
    page = v.open()
    expect(page.locator(".p-tile")).to_have_count(3)
    page.wait_for_timeout(800)
    assert page.locator("#p-tz").count() == 0
    assert page.locator(".p-place .p-lbl").first.inner_text() == "Choose how to set it"


def test_my_location_is_asked_for_on_a_tap_and_rounded_to_about_1_km(visit):
    v = visit(geolocation={"latitude": 48.37123, "longitude": 10.89876})
    page = v.open(f"/passes?sat={star()}")
    assert v.state("S.place") is None   # nothing is asked for or used until the tile is tapped
    page.locator("#p-tile-geo").click()
    v.listed()
    assert v.state("[S.place.lat, S.place.lon]") == [48.37, 10.9]
    assert nearest_place_name(48.37, 10.9) == "Augsburg"
    expect(page.locator("#p-place-name")).to_have_text("near Augsburg")


def test_a_place_set_before_the_names_arrive_is_named_when_they_do(visit):
    v = visit(geolocation={"latitude": 48.37123, "longitude": 10.89876})
    held = []
    v.page.route("**/data/places.json", lambda route: held.append(route))
    page = v.open(f"/passes?sat={star()}")
    page.locator("#p-tile-geo").click()
    expect(page.locator("#p-place-name")).to_have_text("48.37° N, 10.90° E", timeout=TIMEOUT)
    for route in held:
        route.continue_()
    expect(page.locator("#p-place-name")).to_have_text("near Augsburg", timeout=TIMEOUT)


def test_my_location_refused_says_what_to_do_instead(browser, base_url):
    context = browser.new_context(viewport={"width": 390, "height": 844}, timezone_id="Europe/London")
    context.route(LOCAL_ONLY, lambda route: route.abort())
    try:
        page = context.new_page()   # no geolocation permission: the browser refuses
        page.goto(f"{base_url}/passes", wait_until="domcontentloaded")
        page.locator("#p-tile-geo").click(timeout=TIMEOUT)
        expect(page.locator("#p-geo")).to_have_text(re.compile(r"Use the map or the dials instead\.$"), timeout=TIMEOUT)
        expect(page.locator("#p-tile-map")).to_be_visible()
    finally:
        context.close()


def test_a_tap_on_the_map_sets_the_place(visit):
    """The world map is Cesium's Natural Earth II picture (already self-hosted); the pin goes where the tap lands, the
    zoom buttons sit under the map, and the arrow keys move the pin."""
    v = visit()
    page = v.open(f"/passes?sat={star()}")
    # Let the page settle first: when the orbit data and the time zone's place arrive, it redraws once, and a box read
    # across that redraw comes back empty (it failed this way in CI, 7 Dec 2026). Boxes are then read in one step in
    # the page (rect()), so a redraw can't fall between finding the element and measuring it.
    expect(page.locator("#p-tz-use")).to_be_visible(timeout=TIMEOUT)
    v.wait("window.sattrackPasses && window.sattrackPasses.ready")
    page.locator("#p-tile-map").click()
    v.wait("document.querySelector('#p-map') && document.querySelector('#p-map').getBoundingClientRect().width > 0")
    box = rect(page, "#p-map")
    assert abs(box["width"] / box["height"] - 2) < 0.02
    assert page.locator("#p-map .p-map-ice").get_attribute("src") == SEA_ICE   # laid over the whole map (D-155)
    ice, whole = rect(page, "#p-map .p-map-ice"), rect(page, "#p-map .p-map-inner")
    assert all(abs(ice[k] - whole[k]) < 1 for k in ("x", "y", "width", "height"))
    tiles = page.locator("#p-map img:not(.p-map-ice)").evaluate_all("els => els.map(e => new URL(e.src).pathname)")
    assert len(tiles) == 8
    assert all(re.fullmatch(r"/static/vendor/cesium-[\d.]+/Assets/Textures/NaturalEarthII/1/[0-3]/[01]\.jpg", t) for t in tiles)
    v.wait("[...document.querySelectorAll('#p-map img:not(.p-map-ice)')].every(e => e.complete && e.naturalWidth === 256)")
    # Nairobi is at 1.29 S, 36.82 E: tap there
    page.mouse.click(box["x"] + box["width"] * (36.82 + 180) / 360, box["y"] + box["height"] * (90 + 1.29) / 180)
    lat, lon = v.state("[S.pending.lat, S.pending.lon]")
    assert abs(lat + 1.29) <= 0.6 and abs(lon - 36.82) <= 0.6 and round(lat, 2) == lat and round(lon, 2) == lon
    assert re.fullmatch(r"\d+\.\d° [NS], \d+\.\d° [EW]", page.locator("#p-map-readout b").inner_text())
    # zooming keeps the pin in view and sharpens the picture; nothing is drawn over the map
    page.locator("#p-zoom-in").click()
    page.locator("#p-zoom-in").click()
    expect(page.locator("#p-map img:not(.p-map-ice)")).to_have_count(32)
    expect(page.locator("#p-map .p-map-ice")).to_have_count(1)   # one sea ice picture over the closer tiles too
    pin, box = rect(page, ".p-map-pin"), rect(page, "#p-map")
    assert box["x"] <= pin["x"] + pin["width"] / 2 <= box["x"] + box["width"]
    assert box["y"] <= pin["y"] + pin["height"] <= box["y"] + box["height"] + 1
    assert page.locator("#p-map button, #p-map a").count() == 0
    # dragging the zoomed map moves the picture, not the pin
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] / 2 + 80, box["y"] + box["height"] / 2, steps=5)
    page.mouse.up()
    assert v.state("[S.pending.lat, S.pending.lon]") == [lat, lon] and v.state("S.pan[0]") != 0
    page.locator("#p-map").focus()
    page.keyboard.press("ArrowUp")
    assert v.state("S.pending.lat") == pytest.approx(lat + 2, abs=0.011)
    page.locator("#p-zoom-out").click()
    page.locator("#p-map-use").click()
    v.listed()
    assert v.state("[S.place.lat, S.place.lon]") == [pytest.approx(lat + 2, abs=0.011), lon]
    assert v.errors == []


def test_the_dials_set_an_exact_place_without_typing(visit):
    v = visit()
    page = v.open(f"/passes?sat={star()}")
    expect(page.locator("#p-tz-use")).to_be_visible(timeout=TIMEOUT)
    page.locator("#p-tile-dials").click()
    assert v.state("[S.pending.lat, S.pending.lon]") == [51.51, -0.13]   # they start from the time zone's place
    assert page.locator("#p-dials-what").inner_text() == (
        "Map coordinates: how far north or south of the equator, and how far east or west of Greenwich.")
    assert page.locator("#p-wheel-sub-lat").inner_text() == "North – south"
    assert page.locator("#p-wheel-sub-lon").inner_text() == "East – west"
    assert page.locator("#p-step-note").inner_text() == "1° ≈ 111 km: fine for passes"
    page.locator("#p-up-lat").click()
    assert v.state("S.pending.lat") == 53 and page.locator("#p-val-lat").inner_text() == "53° N"
    page.locator("#p-step-10").click()
    assert page.locator("#p-step-note").inner_text() == "10° ≈ 1,100 km: jump between countries"
    page.locator("#p-down-lon").click()
    assert v.state("S.pending.lon") == -10
    page.locator("#p-step-0_1").click()
    page.locator("#p-wheel-lon").hover()
    page.mouse.wheel(0, -100)   # scrolling up moves east
    page.wait_for_timeout(100)
    assert v.state("S.pending.lon") == -9.9
    page.locator("#p-step-0_01").click()
    assert page.locator("#p-step-note").inner_text() == "0.01° ≈ 1 km: as precise as SatTrack keeps it"
    page.locator("#p-down-lat").click()
    assert v.state("S.pending.lat") == 52.99 and page.locator("#p-val-lat").inner_text() == "52.99° N"
    # a drag up on the wheel moves it one step per 18 px: 40 px is two steps
    ghost = page.locator("#p-wheel-lat .p-wheel-ghost").first.bounding_box()
    page.mouse.move(ghost["x"] + 20, ghost["y"] + 10)
    page.mouse.down()
    page.mouse.move(ghost["x"] + 20, ghost["y"] + 10 - 40, steps=8)
    page.mouse.up()
    assert v.state("S.pending.lat") == 53.01 and page.locator("#p-val-lat").inner_text() == "53.01° N"
    # typing is offered, never required
    page.locator("#p-val-lon").click()
    page.locator("#p-type-lon").fill("-3.2")
    page.keyboard.press("Enter")
    assert v.state("S.pending.lon") == -3.2
    page.locator("#p-dials-use").click()
    v.listed()
    assert v.state("[S.place.lat, S.place.lon]") == [53.01, -3.2]
    expect(page.locator("#p-place-name")).to_have_text(f"near {nearest_place_name(53.01, -3.2)}")
    assert v.errors == []


# Places to name, against the list worked out in Python: big cities, a small town's surroundings, both sides of the
# antimeridian, a point Natural Earth's older attributes put 40 km away (Lisburn), and open ocean (no name)
NAMED = [(-33.87, 151.22), (48.37, 10.9), (53.01, -3.2), (51.24, -0.57), (54.51, -6.05), (-1.29, 36.82),
         (64.15, -21.94), (35.69, 139.69), (-18.14, 178.44), (65.0, -179.9), (0.0, -140.0), (-60.0, 0.0)]


def test_place_names_and_big_city_chips_come_from_the_place_list(visit):
    """Natural Earth's populated places (D-082, amended), as the pipeline publishes them: a map or dial place is named
    "near <town>" from the nearest listed place within 100 km, and the chips are the six most populous places of the
    time zone's country, with the list's coordinates. Expected values come from the file read in plain Python."""
    assert len(place_list()) > 500   # the sample's cut of the 7,342 places (tests/app_data/README.md)
    expected_names = [nearest_place_name(lat, lon) for lat, lon in NAMED]
    assert expected_names[:2] == ["Sydney", "Augsburg"] and expected_names[-2:] == [None, None]
    v = visit()
    page = v.open(f"/passes?sat={star()}")
    cities = big_cities("GB")
    assert cities[:3] == ["London", "Birmingham", "Manchester"]
    expect(page.locator("#p-cities .p-chip")).to_have_text(cities, timeout=TIMEOUT)
    # the page's own naming function, on the list the page loaded
    names = page.evaluate("""async ([url, points]) => { const core = await import(url);
      return points.map(([lat, lon]) => { const p = core.nearestPlace(window.sattrackPasses.places, lat, lon); return p ? p.name : null; }); }""",
                          [v.state("S.cfg.core"), NAMED])
    assert names == expected_names
    page.locator("#p-tile-dials").click()
    page.locator("#p-step-0_1").click()
    for _ in range(3):
        page.locator("#p-down-lat").click()
    for _ in range(4):
        page.locator("#p-down-lon").click()
    near = nearest_place_name(51.2, -0.5)
    expect(page.locator("#p-dials-readout")).to_have_text(f"51.20° N, 0.50° W · near {near}")
    page.locator("#p-dials-use").click()
    v.listed()
    expect(page.locator("#p-place-name")).to_have_text(f"near {near}")
    page.locator("#p-place-change").click()
    page.locator("#p-cities .p-chip", has_text="Birmingham").click()
    v.listed()
    (brum,) = [p for p in place_list() if p["name"] == "Birmingham" and p["country"] == "GB"]
    assert v.state("[S.place.lat, S.place.lon, S.place.name]") == [brum["latitude"], brum["longitude"], "Birmingham"]
    assert v.errors == []


def test_no_chips_where_the_time_zone_has_no_country_in_the_list(visit):
    """A device on UTC gets no time-zone guess, so no country and no chips; naming still works for a dial place."""
    v = visit(tz="UTC")
    page = v.open(f"/passes?sat={star()}")
    v.wait("Array.isArray(window.sattrackPasses.places) && window.sattrackPasses.places.length > 0")
    assert page.locator("#p-cities").count() == 0


# ---- privacy ---------------------------------------------------------------------------------------------------------

def test_remember_keeps_the_place_on_this_device_only_while_ticked(visit):
    v = visit()
    page = v.open_star()
    # but for the answer to the Google Analytics question, which conftest.py gives every context (D-139)
    stored = lambda: page.evaluate("Object.fromEntries(Object.entries(localStorage).filter(([k]) => k !== 'sattrack-analytics'))")
    assert stored() == {} and not page.locator("#p-remember").is_checked()   # nothing is kept unless asked
    assert page.evaluate("Object.keys(sessionStorage).length + document.cookie.length") == 0
    page.locator("#p-remember").check()
    saved = json.loads(stored()["sattrack.passes.v1"])
    assert nearest_place_name(*LONDON) == "London"
    assert saved == {"v": 1, "place": {"lat": 51.51, "lon": -0.13, "name": "near London"},
                     "recent": [{"lat": 51.51, "lon": -0.13, "name": "near London"}]}
    page.reload()
    v.listed()   # straight to the passes: the place is remembered
    expect(page.locator("#p-place-name")).to_have_text("near London")
    assert page.locator("#p-remember").is_checked()
    assert v.state("S.places") is None   # the place list loads only when the location screen opens
    page.locator("#p-place-change").click()
    v.wait("Array.isArray(window.sattrackPasses.places)")
    expect(page.locator("#p-recent .p-chip")).to_have_text(["near London"])
    page.locator("#p-recent .p-chip").click()
    v.listed()
    page.locator("#p-remember").uncheck()
    assert stored() == {}
    page.reload()
    expect(page.locator("#p-title")).to_have_text("Where will you be watching from?", timeout=TIMEOUT)


def test_the_place_is_in_no_request_and_never_in_the_address(visit):
    """A whole visit with a place whose digits appear nowhere else: geolocation, the passes, Remember, the table, a
    change of satellite and a reload. No request's address or body carries it, rounded or not, and the address bar
    only ever names the satellite."""
    v = visit(geolocation={"latitude": 48.37123, "longitude": 10.89876})
    page = v.open(f"/passes?sat={star()}")
    urls = [page.url]
    page.locator("#p-remember").check()
    page.locator("#p-tile-geo").click()
    v.listed()
    urls.append(page.url)
    page.locator("#p-chip-all").click()
    page.locator("#p-view-table").click()
    page.locator("#p-view-cards").click()
    which(page, "best")   # back to the suggestions
    v.listed()
    urls.append(page.url)
    which(page, "one")
    expect(page.locator(".st-search-row").first).to_be_visible(timeout=TIMEOUT)
    page.locator(".st-search-row").first.click()
    v.listed()
    urls.append(page.url)
    page.reload()
    v.listed()
    urls.append(page.url)
    assert v.state("[S.place.lat, S.place.lon]") == [48.37, 10.9]
    page.locator("#foot-faq").click()   # FAQ is in the footer (D-121)
    expect(page.locator(".x-thead").first).to_be_visible(timeout=TIMEOUT)
    assert len(v.requests) > 20
    secret = re.compile(r"48[.,]37|10[.,]89|10[.,]9\b|geolocation|latitude|longitude", re.I)
    for method, url, body in v.requests:
        path = url.split("?v=")[0]
        if "/static/vendor/" not in path and "/_dash-component-suites/" not in path:   # library file names carry versions
            assert not secret.search(path), url
        assert not secret.search(body), (url, body[:200])
    for url in urls:
        assert re.fullmatch(rf"{re.escape(v.base)}/passes(\?sat=\d+)?", url), url
    assert v.errors == []


def test_the_page_adds_no_csp_violation_and_calls_no_other_host(visit):
    v = visit(flag=stations())
    page = v.open()
    v.use_time_zone()
    page.locator("#p-pick-link").click()
    expect(page.locator(".st-search-row").first).to_be_visible(timeout=TIMEOUT)
    page.locator("#p-picker-back").click()
    page.locator("#p-place-change").click()
    page.locator("#p-tile-map").click()
    v.wait("[...document.querySelectorAll('#p-map img')].every(e => e.complete)")
    page.wait_for_timeout(500)
    assert page.evaluate("window.__csp") == []
    offsite = {u for _, u, _ in v.requests if not u.startswith(v.base) and not u.startswith(("data:", "blob:"))}
    assert offsite == set(), offsite
    # the reference datasets (D-082, amended) come from the app's own routes, like the orbit data
    asked = {u for _, u, _ in v.requests}
    assert {f"{v.base}/data/zones.json", f"{v.base}/data/places.json", f"{v.base}/data/wmm.json"} <= asked
    assert v.errors == []


# ---- the tab opened directly -----------------------------------------------------------------------------------------

def test_the_tab_asks_for_the_place_first_then_lists_tonight(visit):
    """No satellite chosen: "What can you see tonight?", a faded preview under a clear label, then tonight's visible
    passes of the space stations group, each naming its satellite; a pass leads to all of that satellite's passes
    and to the tracker."""
    v = visit(width=900, height=900, flag=stations(), edit=without_brightness)   # schema 4, as live before D-084's run
    page = v.open()
    expect(page.locator("#p-title")).to_have_text("What can you see tonight?")
    expect(page.locator(".p-teaser-lbl")).to_have_text("Set a place to see these")
    assert page.locator(".p-teaser-rows").get_attribute("aria-hidden") == "true"
    # settle before measuring: the page redraws when the worker is ready and the time-zone place arrives (88dffde)
    v.wait("window.sattrackPasses.ready && window.sattrackPasses.zones")
    assert float(page.evaluate("getComputedStyle(document.querySelector('.p-teaser-rows')).opacity")) <= 0.35
    v.use_time_zone()
    expect(page.locator("#p-title")).to_have_text("Worth looking up tonight")
    assert page.locator("#p-teaser").count() == 0
    # Which satellites and When say what they are (owner, 7 Dec 2026)
    # layout A (owner, 8 Dec 2026): four square segments, each with a second line, and what the choice means under them
    expect(page.locator("#p-which-best")).to_have_attribute("aria-pressed", "true")
    assert page.locator("#p-which-one").get_attribute("aria-pressed") == "false"
    assert [b.inner_text().split("\n") for b in page.locator("#p-rows .p-seg-2x2 button").all()] == [
        ["★ Worth looking up", "Bright & easy"], ["All satellites", "Every object"], ["Choose", "One or more satellites"],
        ["Filter", "By type, owner…"]]
    assert page.locator("#p-which-line").inner_text() == "The space stations: easy to see with just your eyes."
    assert page.locator("#p-span-tonight").get_attribute("aria-pressed") == "true"
    want = sorted((p["start"], records()[i]["object_name"]) for i in stations() for p in expected(i, days=1)
                  if p["visible"] and p["start"] < DAWN_MS)
    cards = page.locator(".p-pass")
    assert page.locator("#p-order-best").count() == 0   # no brightness in the data: soonest first, no Best to offer
    expect(cards).to_have_count(len(want))
    assert [c.locator(".p-what-1").inner_text() for c in cards.all()] == [name for _, name in want]
    assert [c.locator(".p-time").inner_text() for c in cards.all()] == [clock(t) for t, _ in want]
    assert page.locator("#p-summary").inner_text() == f"{len(want)} visible pass{'es' if len(want) != 1 else ''} tonight"
    assert "CelesTrak (Dr T.S. Kelso)" in page.locator("#p-credits").inner_text()
    cards.first.locator(".p-pass-head").click()
    # every pass links to the tracker with its satellite chosen
    globe = cards.first.locator("a", has_text="Show on globe")
    sid = page.evaluate("window.sattrackPasses.tonight.passes.filter(p => p.visible)[0].satcat_id")
    assert globe.get_attribute("href") == f"/sat_visualisation#v=1&sat={sid}"
    cards.first.locator("button", has_text="All passes of").click()
    expect(page.locator("#p-title")).to_have_text(f"Passes of {want[0][1]}", timeout=TIMEOUT)
    assert re.search(r"/passes\?sat=\d+$", page.url)
    expect(page.locator("#p-which-one")).to_have_attribute("aria-pressed", "true")
    which(page, "best")
    expect(page.locator("#p-title")).to_have_text("Worth looking up tonight", timeout=TIMEOUT)
    assert page.url == f"{v.base}/passes" and v.errors == []


def test_the_suggestions_take_every_span_and_list_only_visible_passes(visit):
    """When (Tonight | 3 | 5 | 10 days) works for the suggestions as for one satellite. Worth looking up lists only
    the passes you can see, and says so (owner, 7 Dec 2026: by audience); the CSV says what it holds."""
    v = visit(width=900, height=900, flag=stations(), edit=without_brightness)   # schema 4, as live before D-084's run
    page = v.open()
    v.use_time_zone()
    expect(page.locator("#p-title")).to_have_text("Worth looking up tonight")
    expect(page.locator("#p-visible-note")).to_have_text("Worth looking up lists the passes you can see.")
    assert page.locator("#p-chip-all").count() == 0
    assert v.state("S.tonight.raw.every((p) => p.visible)")
    page.locator("#p-span-3").click()
    expect(page.locator("#p-title")).to_have_text("Worth looking up in the next 3 days", timeout=TIMEOUT)
    want = [p for i in stations() for p in expected(i, days=3) if p["visible"]]
    sure = all(firm(expected(i, days=3)) for i in stations())
    expect(page.locator("#p-summary")).to_have_text(re.compile(r"^\d+ visible pass(es)? in the next 3 days$"), timeout=TIMEOUT)
    got = page.locator(".p-pass").count()
    assert got == len(want) if sure else abs(got - len(want)) <= 1, (got, len(want))
    page.locator("#p-view-table").click()
    with page.expect_download() as download:
        page.locator("#p-csv").click()
    assert download.value.suggested_filename == "sattrack-passes-3-days.csv"
    text = open(download.value.path(), encoding="utf-8-sig").read()
    notes = [line[2:] for line in text.splitlines() if line.startswith("# ")]
    assert notes[0] == "SatTrack pass predictions: passes of the space stations"
    assert notes[2].startswith("Visible passes that rise higher than 10 degrees above the horizon, from 2026-11-21T16:00:")
    assert "to 2026-11-24T16:00:" in notes[2]
    page.locator("#p-span-10").click()
    expect(page.locator("#p-title")).to_have_text("Worth looking up in the next 10 days", timeout=TIMEOUT)
    page.locator("#p-span-tonight").click()
    expect(page.locator("#p-title")).to_have_text("Worth looking up tonight", timeout=TIMEOUT)
    assert v.errors == []


def test_objects_flying_together_are_listed_once(visit):
    """A station's modules and docked craft share one orbit: the same pass is listed once, under the object
    catalogued first, with the others named. Here one sample satellite's elements are given to a second object."""
    a = stations()[0]
    v = visit(width=900, height=900)

    def twin(route):
        doc = route.fetch().json()
        src = next(r for r in doc["records"] if r["satcat_id"] == a)
        src["flag_space_station"], src["estimated_standard_magnitude"] = 1, 3.8   # as the ISS's
        doc["records"].append({**src, "satcat_id": 99999, "object_name": "DOCKED CRAFT", "object_id": "2026-999A"})
        route.fulfill(json=doc)
    v.context.route("**/data/objects.json", twin)
    page = v.open()
    v.use_time_zone()
    names = page.locator(".p-pass .p-what-1").all_inner_texts()
    assert names and all(n == f"{records()[a]['object_name']} +1" for n in names)
    page.locator(".p-pass-head").first.click()
    expect(page.locator(".p-pass-more")).to_contain_text("Flying with it: DOCKED CRAFT.")


def test_with_no_station_in_the_data_the_tab_says_so_and_offers_the_picker(visit):
    v = visit()   # the sample as committed: no space station
    page = v.open()
    v.use_time_zone()
    expect(page.locator("#p-empty")).to_have_text(
        "No space station makes a visible pass here tonight. Try a longer time, or pick a satellite.")
    expect(page.locator("#p-pick-link")).to_be_visible()


def test_the_picker_is_the_trackers_browsable_list(visit):
    """Browse first (owner, 24 Nov 2026): the list is open with the catalogue in it before anything is typed; typing
    narrows it; a pick becomes the page's satellite and the address carries it."""
    v = visit()
    page = v.open()
    v.use_time_zone()
    page.locator("#p-pick-link").click()
    expect(page.locator("#p-title")).to_have_text("Which satellite?")
    rows = page.locator(".st-search-row")
    expect(rows.first).to_be_visible(timeout=TIMEOUT)
    assert rows.count() >= 50 and page.locator("#sat-search-input").input_value() == ""
    assert page.locator(".st-search-jump-link").count() >= 2   # the groups to jump to
    # the shared pills (owner, 7 Dec 2026): the group in view is "on"; a tap moves it
    expect(page.locator(".st-search-jump-link.is-on")).to_have_count(1)
    page.locator(".st-search-jump-link").nth(1).click()
    expect(page.locator(".st-search-jump-link").nth(1)).to_have_attribute("aria-current", "true")
    page.locator(".st-search-top").click()
    name = records()[star()]["object_name"]
    page.locator("#sat-search-input").fill(name.lower())
    expect(rows.first.locator(".st-search-name")).to_have_text(name, timeout=TIMEOUT)
    rows.first.click()
    expect(page.locator("#p-title")).to_have_text(f"Passes of {name}", timeout=TIMEOUT)
    assert page.url == f"{v.base}/passes?sat={star()}"
    # the span chosen for the suggestions (tonight) carries over; When changes it
    expect(page.locator("#p-span-tonight")).to_have_attribute("aria-pressed", "true")
    page.locator("#p-span-5").click()
    expect(page.locator(".p-pass")).to_have_count(sum(p["visible"] for p in expected(star())), timeout=TIMEOUT)
    # and back out of the picker without choosing
    page.locator("#p-sat-change").click()
    page.locator("#p-picker-back").click()
    expect(page.locator("#p-title")).to_have_text(f"Passes of {name}")
    # "One satellite" under Which satellites opens the same list
    which(page, "one")
    expect(page.locator("#p-title")).to_have_text("Which satellite?")
    expect(rows.first).to_be_visible(timeout=TIMEOUT)
    page.locator("#p-picker-back").click()
    expect(page.locator("#p-title")).to_have_text(f"Passes of {name}")
    assert v.errors == []


def test_the_phones_back_button_closes_a_screen_on_the_page(visit):
    """Owner, 7 Dec 2026: Back on Look now went to the tracker. Back now closes Look now, Replay, the picker and the
    place screen; the address never changes and never carries the place; once on the passes, Back leaves the page."""
    v = visit(width=390, height=844, flag=stations())
    page = v.page
    page.goto(f"{v.base}/faq", wait_until="domcontentloaded")
    expect(page.locator(".x-thead").first).to_be_visible(timeout=TIMEOUT)
    page.goto(f"{v.base}/passes?sat={star()}", wait_until="domcontentloaded")
    v.use_time_zone()
    start = page.url
    title = f"Passes of {records()[star()]['object_name']}"
    urls = []
    # the picker
    page.locator("#p-sat-change").click()
    expect(page.locator("#p-title")).to_have_text("Which satellite?")
    urls.append(page.url)
    page.go_back()
    expect(page.locator("#p-title")).to_have_text(title)
    # the place screen
    page.locator("#p-place-change").click()
    expect(page.locator("#p-tz-use")).to_be_visible()
    urls.append(page.url)
    page.go_back()
    expect(page.locator("#p-title")).to_have_text(title)
    # Look now and Replay: Back stops them as "← Passes" does
    for label in ("Look now", "▶ Replay"):
        if not page.locator(".p-pass-more").count():
            page.locator(".p-pass-head").first.click()
        page.locator(".p-pass-more button", has_text=label).click()
        expect(page.locator("#p-look-compass .k-ring")).to_be_visible(timeout=TIMEOUT)
        urls.append(page.url)
        page.go_back()
        expect(page.locator("#p-title")).to_have_text(title)
        assert page.evaluate("window.sattrackLook.pass === null && window.sattrackLook.timer === null")
    # a screen left with the page's own button takes its entry with it
    page.locator("#p-sat-change").click()
    page.locator("#p-picker-back").click()
    expect(page.locator("#p-title")).to_have_text(title)
    # a pick on the picker: the address names the new satellite once the picker's entry has gone
    which(page, "one")
    page.locator("#sat-search-input").fill(str(stations()[0]))
    page.locator(f'.st-search-row[data-id="{stations()[0]}"]').click(timeout=TIMEOUT)
    expect(page.locator("#p-title")).to_have_text(f"Passes of {records()[stations()[0]]['object_name']}", timeout=TIMEOUT)
    expect(page).to_have_url(f"{v.base}/passes?sat={stations()[0]}")
    assert all(u == start for u in urls), urls
    page.go_back()   # off the page, to where the visitor came from
    expect(page).to_have_url(f"{v.base}/faq", timeout=TIMEOUT)
    assert v.errors == []


def test_an_unknown_or_malformed_satellite_in_the_link(visit):
    v = visit()
    page = v.open("/passes?sat=999999")
    v.use_time_zone()
    expect(page.locator("#p-empty")).to_have_text("SatTrack has no orbit data for SATCAT 999999. Pick another satellite.")
    page.goto(f"{v.base}/passes?sat=<script>", wait_until="domcontentloaded")
    expect(page.locator("#p-title")).to_have_text("What can you see tonight?", timeout=TIMEOUT)
    assert v.errors == []


def test_the_trackers_own_search_still_selects_on_the_globe(visit):
    """The picker shares assets/07_search.js with the tracker: after using it, the tracker's list still works there."""
    v = visit()
    page = v.open()
    v.use_time_zone()
    page.locator("#p-pick-link").click()
    expect(page.locator(".st-search-row").first).to_be_visible(timeout=TIMEOUT)
    page.locator("#nav-viz").click()
    v.wait("window.sattrackViewer && window.sattrackViewer.ready")
    open_pane(page, "find")
    page.locator("#sat-search-input").click()
    expect(page.locator(".st-search-row").first).to_be_visible(timeout=TIMEOUT)
    page.locator(".st-search-row").first.click()
    v.wait("window.sattrackViewer.selection && window.sattrackViewer.selection.satcat_id")
    assert "/sat_visualisation" in page.url


def test_the_faq_page_opens_the_pass_questions(visit):
    v = visit(width=390, height=844)
    page = v.page
    page.goto(f"{v.base}/faq", wait_until="domcontentloaded")
    head = page.locator(".x-thead", has_text="Seeing satellites pass")
    expect(head).to_be_visible(timeout=TIMEOUT)
    head.tap()
    topic = page.locator(".x-topic", has=page.locator(".x-thead", has_text="Seeing satellites pass"))
    expect(topic.locator("summary")).to_have_count(11)   # brightness and the cloud forecast were the last two (D-150)
    topic.locator("summary", has_text="Does SatTrack know where I am?").tap()
    expect(topic.locator("details[open] .x-ans")).to_contain_text("never sent to SatTrack's server")
    assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
