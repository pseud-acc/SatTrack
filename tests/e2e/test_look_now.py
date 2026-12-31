"""E2E: Look now, the compass view for the moment of a pass (roadmap 7.1, D-083), in headless Chromium.

The device's sensors are mocked: orientation events are dispatched as a phone would send them (Android's
deviceorientationabsolute; an iPhone's deviceorientation with webkitCompassHeading after a permission tap), and the
wake lock and vibration calls are recorded. The browser's clock is set around one real pass of a sample satellite,
found with the independent predictor (tests/e2e/_passes_reference.py); what the view says is checked against it.

- Magnetic declination: static/passes/wmm.js against the test values NOAA publishes with the model's coefficients.
- headingFrom(): the bearing and tilt of a phone held up and held flat.
- The phases: "Rises in", "Turn left/right N°", "Look up N fists", "Gone into Earth's shadow", "Pass over".
- The drawing: the ring turns with the heading, the gold mark sits at the satellite's bearing, the teardrop's round
  head leads along the path and its point trails, the shadowed stretch is dashed; no control sits on it.
- Replay (owner, 7 Dec 2026): the same view on a clock of its own, facing the highest point, with Play/Pause, a
  slider and three speeds; no sensors, no wake lock, no buzz.
- No compass: north at the top, tap the way you face. Poor accuracy: "figure of 8". Night, wake lock, the buzz.
- Nothing about the heading is sent anywhere.
"""
import functools
import re

import pytest
from playwright.sync_api import expect

import _passes_reference as reference
from _passes_support import LONDON, TIMEOUT, Visit, expected, firm, low_orbit_ids, records

# NOAA NCEI, WMM2025_TestValues.txt (published in WMM2025COF.zip with the coefficients):
# decimal year, height above the ellipsoid (km), latitude, longitude, declination (degrees)
NOAA_TEST_VALUES = [
    (2025.0, 28, 89, -121, -99.77), (2025.0, 48, 80, -96, -29.91), (2025.0, 54, 82, 87, 54.89),
    (2025.0, 65, 43, 93, 0.50), (2025.0, 51, -33, 109, -5.49), (2025.0, 39, -59, -8, -15.75),
    (2025.0, 3, -50, -103, 27.96), (2025.0, 94, -29, -110, 15.74), (2025.0, 66, 14, 143, -0.19),
    (2025.0, 18, 0, 21, 1.29),
]

CUE_TIMEOUT = 5000   # ms to wait for the cue to follow a simulated turn of the phone (it is redrawn every 100 ms)

MOCKS = """(() => {
  window.__look = { wake: [], released: 0, buzz: [] };
  const lock = () => ({ release: () => { window.__look.released += 1; return Promise.resolve(); }, addEventListener: () => {} });
  Object.defineProperty(Navigator.prototype, "wakeLock", { configurable: true, get: () => ({ request: (kind) => { window.__look.wake.push(kind); return Promise.resolve(lock()); } }) });
  Navigator.prototype.vibrate = function (pattern) { window.__look.buzz.push(pattern); return true; };
})();"""
# An iPhone whose first permission request fails (as it does outside a tap, or when dismissed), then is granted
IOS = """window.__asked = 0; DeviceOrientationEvent.requestPermission = () => { window.__asked += 1;
  return window.__asked === 1 ? Promise.reject(new DOMException("needs a tap", "NotAllowedError")) : Promise.resolve("granted"); };"""
# A phone with no permission step (older Android browsers): events simply arrive
NO_ASK = """delete DeviceOrientationEvent.requestPermission;"""
# An Android phone: `n` absolute orientation events (enough for the smoothed heading to settle)
ANDROID_EVENTS = """([alpha, beta, gamma, n]) => { for (let i = 0; i < n; i++) window.dispatchEvent(
  new DeviceOrientationEvent("deviceorientationabsolute", { alpha, beta, gamma, absolute: true })); }"""
IOS_EVENTS = """([heading, accuracy, beta, n]) => { for (let i = 0; i < n; i++) {
  const e = new DeviceOrientationEvent("deviceorientation", { alpha: 0, beta, gamma: 0, absolute: false });
  Object.defineProperty(e, "webkitCompassHeading", { value: heading }); Object.defineProperty(e, "webkitCompassAccuracy", { value: accuracy });
  window.dispatchEvent(e); } }"""


@functools.lru_cache(maxsize=None)
def chosen():
    """(SATCAT number, pass): a sample satellite's visible pass from London, in the 5 days after NOW, that fades into
    the Earth's shadow at least a minute before it sets and is visible for at least two minutes, so every phase can
    be shown on one pass. Found with the reference predictor."""
    for satcat_id in low_orbit_ids():
        if not firm(expected(satcat_id)):
            continue
        for p in expected(satcat_id):
            if (p["visible"] and p["shadow_at"] and p["set"]["t"] - p["end"] > 60000 and p["end"] - p["start"] > 120000
                    and abs(p["shadow_at"] - p["end"]) < 15000):
                return satcat_id, p
    raise AssertionError("no sample pass fades into the shadow in these 5 days")


def the_pass():
    return chosen()[1]


def sat_id():
    return chosen()[0]


def look(browser, base_url, at_ms, width=390, height=844, scripts=(MOCKS, NO_ASK), label="Look now", missing=()):
    """Open the Look now view (or with label="▶ Replay", the replay) of the_pass() with the clock at at_ms.
    missing: app routes answered 404, as when the pipeline has not published that dataset."""
    v = Visit(browser, base_url, width=width, height=height, now_ms=at_ms, scripts=scripts)
    for route in missing:
        v.context.route(f"**{route}", lambda r: r.fulfill(status=404, body="not published"))
    page = v.open(f"/passes?sat={sat_id()}")
    v.use_time_zone()
    p = the_pass()
    card = page.locator(".p-pass", has=page.locator(".p-time", has_text=re.compile(rf"^{clock_of(p)}$"))).first
    card.locator(".p-pass-head").click()
    button = page.locator("button:visible", has_text=label).first
    expect(button).to_be_visible(timeout=TIMEOUT)
    button.click()
    expect(page.locator("#p-look-compass .k-ring")).to_be_visible(timeout=TIMEOUT)
    return v


def clock_of(p):
    from _passes_support import clock
    return clock(p["start"] if p["visible"] else p["rise"]["t"])


def ring(page):
    """Where the ring's N is drawn (degrees clockwise from the top) and where the gold mark is."""
    return page.evaluate("""() => { const at = (x, y) => (Math.atan2(x - 150, 150 - y) * 180 / Math.PI + 360) % 360;
      const n = document.querySelector('#p-look-compass .k-nesw.is-north'), m = document.getElementById('p-look-mark');
      return { north: at(+n.getAttribute('x'), +n.getAttribute('y') - 4), mark: m ? at(+m.getAttribute('cx'), +m.getAttribute('cy')) : null }; }""")


def fisheye(az, el, heading):
    """The window's projection written out independently (owner, 8 Dec 2026, option C): azimuthal equidistant about
    the point on the horizon straight ahead, out to 130 degrees, in the drawing's units (centre 150, radius 112)."""
    import math
    r = math.radians
    v = (math.cos(r(el)) * math.sin(r(az)), math.cos(r(el)) * math.cos(r(az)), math.sin(r(el)))
    ahead, right = (math.sin(r(heading)), math.cos(r(heading)), 0.0), (math.cos(r(heading)), -math.sin(r(heading)), 0.0)
    theta = math.degrees(math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(v, ahead))))))
    if theta > 130:
        return None
    psi = math.atan2(v[2], sum(a * b for a, b in zip(v, right)))
    return (150 + theta / 130 * 112 * math.cos(psi), 150 - theta / 130 * 112 * math.sin(psi))


def near(a, b, tol):
    return abs((a - b + 180) % 360 - 180) <= tol


@pytest.fixture
def opened(browser, base_url):
    made = []

    def make(at_ms, **kwargs):
        made.append(look(browser, base_url, at_ms, **kwargs))
        return made[-1]
    yield make
    for v in made:
        v.close()


# ---- the model and the sensor arithmetic -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def module_visit(browser, base_url):
    """One Passes page for the tests that only import a module and evaluate it (the declination, the device angles
    and the window's projection): nothing they do changes the page, so they share it (14 Dec 2026; was a fresh visit
    each). The visit itself, for the tests that also check it logged no error."""
    v = Visit(browser, base_url)
    try:
        v.open()
        yield v
    finally:
        v.close()


@pytest.fixture
def module_page(module_visit):
    return module_visit.page


def test_declination_matches_noaas_published_test_values(module_page):
    """wmm.js evaluating the pinned coefficients gives NOAA's own answers to the 0.01 degree they are printed to."""
    page = module_page
    got = page.evaluate("""async (rows) => {
      const cfg = JSON.parse(document.getElementById("page-passes").dataset.config);
      const wmm = await import(cfg.wmmModule), model = wmm.modelFrom(await (await fetch(cfg.wmm)).json());
      return { model: [model.model, model.epoch, model.degree, model.coefficients.length],
               d: rows.map(([year, km, lat, lon]) => wmm.declination(model, lat, lon, km, year)),
               year: wmm.decimalYear(Date.UTC(2026, 6, 2, 12)) }; }""", [list(r[:4]) for r in NOAA_TEST_VALUES])
    assert got["model"] == ["WMM-2025", 2025.0, 12, 90]
    for row, d in zip(NOAA_TEST_VALUES, got["d"]):
        assert abs(d - row[4]) <= 0.0051, (row, d)
    assert abs(got["year"] - 2026.5) < 0.001


# (That /data/wmm.json is the pipeline's dataset, NOAA's file with its publisher and address named and 90 records, is
# checked over HTTP: tests/app/test_passes.py::test_the_wmm_dataset_is_noaas_file_with_its_90_coefficients.)

def test_without_the_model_look_now_uses_magnetic_north_and_says_so(browser, base_url):
    v = look(browser, base_url, the_pass()["start"] - 60000, missing=("/data/wmm.json",))
    try:
        page = v.page
        expect(page.locator("#p-look-nomodel")).to_have_text(
            "True north isn't available right now, so the compass uses magnetic north (a few degrees off in most places).")
        assert v.page.evaluate("async () => (await import(JSON.parse(document.getElementById('page-passes').dataset.config).look)).internals.L.declination") == 0
    finally:
        v.close()


@pytest.mark.parametrize("alpha, beta, gamma, heading, pitch", [
    (0, 0, 0, 0, None),          # flat on a table, top edge to the north: a compass
    (90, 0, 0, 270, None),       # alpha counts anticlockwise: the top edge points west
    (0, 90, 0, 0, 0),            # held upright, screen towards you, facing north: the back points at the horizon
    (0, 135, 0, 0, 45),          # tipped back to look half-way up
    (270, 120, 0, 90, 30),       # facing east, looking 30 degrees up
    (180, 90, 0, 180, 0),        # facing south
])
def test_heading_and_tilt_from_the_device_angles(module_page, alpha, beta, gamma, heading, pitch):
    page = module_page
    got = page.evaluate("""async (angles) => {
      const cfg = JSON.parse(document.getElementById("page-passes").dataset.config);
      await window.sattrackPasses.look;
      return (await import(cfg.look)).headingFrom(...angles); }""", [alpha, beta, gamma])
    assert near(got["heading"], heading, 0.01)
    assert got["pitch"] is None if pitch is None else abs(got["pitch"] - pitch) < 0.01


# ---- the phases of a pass ----------------------------------------------------------------------------------------------

def test_before_the_pass_it_counts_down_and_says_where_to_face(opened):
    p = the_pass()
    v = opened(p["start"] - 95000)
    page = v.page
    # with the model (the usual case) nothing is said about magnetic north; without it, the test above
    assert page.locator("#p-look-nomodel").count() == 0, "the magnetic-north note is shown although the model loaded"
    cue = page.locator("#p-look-cue").inner_text()
    assert re.fullmatch(r"(Rises|Appears) in 1:[0-3]\d", cue), cue
    first = reference.at(records()[sat_id()], *LONDON, p["start"])
    word = page.locator("#p-look-cue2").inner_text()
    assert re.fullmatch(r"Get ready: face (north|south|east|west)[a-z-]*, look (low|\d fists? up)", word), word
    assert page.locator("#p-look-name").inner_text() == records()[sat_id()]["object_name"]
    assert re.match(r"(Rises|Appears) at bearing \d+° · highest \d+° · \d+ (min|s) · No compass", page.locator("#p-look-nums").inner_text())
    # the drawing: 36 ticks, four letters, the start of the path ringed, the gold mark at the bearing it starts from
    assert page.locator("#p-look-compass .k-tick").count() == 36 and page.locator("#p-look-compass .k-nesw").count() == 4
    r = ring(page)
    assert near(r["north"], 0, 0.5) and near(r["mark"], first["bearing"], 2)   # no compass: north at the top
    assert page.locator("#p-look-sat").count() == 0
    # the ring where it appears is labelled, when it is inside the window
    if page.locator("#p-look-compass .k-start").count():
        assert page.locator("#p-look-appears").text_content() == "appears here"
    assert v.errors == []


def test_during_the_pass_it_says_turn_then_look_up(opened):
    """An Android phone's compass. Facing away from the satellite: "Turn left/right N°", N to the nearest 5. Facing
    it: "Look up N fists" from where the phone points, or "You're pointing at it"."""
    p = the_pass()
    mid = p["start"] + (p["end"] - p["start"]) * 0.4
    v = opened(mid)
    page = v.page
    fits(page, 390, 844, "Look now")   # the view as it opens, before the phone turns: 390 px's place in the fit test
    now = v.page.evaluate("Date.now()")
    sat = reference.at(records()[sat_id()], *LONDON, now)
    declination = v.page.evaluate("window.sattrackLook.declination")
    assert 0 < declination < 3   # London in 2026: between 1 and 2 degrees east (NOAA's calculator)
    # held upright facing 100 degrees to the left of the satellite: alpha is anticlockwise from north, magnetic
    facing = (sat["bearing"] - 100) % 360
    page.evaluate(ANDROID_EVENTS, [(360 - (facing - declination)) % 360, 90, 0, 60])
    assert near(v.page.evaluate("window.sattrackLook.heading"), facing, 0.5)
    # the drawing refreshes on a timer: wait for the cue itself, not for a fixed pause (a busy runner missed 300 ms)
    expect(page.locator("#p-look-cue")).to_have_text(re.compile(r"^Turn right (95|100|105)°$"), timeout=CUE_TIMEOUT)
    r = ring(page)
    assert near(r["north"], -facing, 1.5)             # the ring has turned: north is where north is
    assert near(r["mark"], 100, 4)                     # the gold mark: the satellite, 100 degrees to the right
    assert "Compass on" in page.locator("#p-look-nums").inner_text()
    assert page.locator("#p-look-nocompass").count() == 0
    # now facing it, the phone level: look up by its angle, in fists of 10 degrees
    now = v.page.evaluate("Date.now()")
    sat = reference.at(records()[sat_id()], *LONDON, now)
    page.evaluate(ANDROID_EVENTS, [(360 - (sat["bearing"] - declination)) % 360, 90, 0, 60])
    expect(page.locator("#p-look-cue")).not_to_have_text(re.compile("^Turn "), timeout=CUE_TIMEOUT)
    cue = page.locator("#p-look-cue").inner_text()
    if sat["angle"] > 12:
        n = max(1, round(sat["angle"] / 10))
        assert cue in (f"Look up {n} fist{'s' if n > 1 else ''}", f"Look up {n + 1} fists", f"Look up {max(1, n - 1)} fist{'s' if n > 2 else ''}"), (cue, sat)
    # and tipped back to its angle
    now = v.page.evaluate("Date.now()")
    sat = reference.at(records()[sat_id()], *LONDON, now)
    page.evaluate(ANDROID_EVENTS, [(360 - (sat["bearing"] - declination)) % 360, 90 + sat["angle"], 0, 80])
    expect(page.locator("#p-look-cue")).to_have_text("You're pointing at it", timeout=CUE_TIMEOUT)
    assert page.locator("#p-look-compass .k-aim").count() == 1
    # the teardrop, at the satellite's place in the window: straight ahead, its angle up from the horizon line
    marker = page.locator("#p-look-sat")
    assert marker.evaluate("e => e.tagName") == "path" and marker.get_attribute("d") == "M15 0 L2.6 -5.9 A6.4 6.4 0 1 0 2.6 5.9 Z"
    where = re.match(r"translate\(([\d.]+) ([\d.]+)\) rotate\((-?[\d.]+)\) scale\(1.35\)", marker.evaluate("e => e.parentNode.getAttribute('transform')"))
    # (the fisheye window, D-083's amendment: straight ahead, an angle e is e / 130 of the radius up from the centre)
    assert abs(float(where[1]) - 150) < 6 and abs((150 - float(where[2])) / 112 * 130 - sat["angle"]) < 2.5
    # the round head leads, the point trails (owner, 7 Dec 2026): the path's point (15, 0) is turned to face away from
    # where the satellite will be 4 s on, in the drawing's own projection
    now, heading = page.evaluate("[Date.now(), window.sattrackLook.heading]")
    a, b = (reference.at(records()[sat_id()], *LONDON, t) for t in (now, now + 4000))
    xy = lambda q: fisheye(q["bearing"], q["angle"], heading)
    (x1, y1), (x2, y2) = xy(a), xy(b)
    import math
    travel = math.degrees(math.atan2(y2 - y1, x2 - x1))
    assert near(float(where[3]), travel + 180, 10), (where[3], travel)
    nums = page.locator("#p-look-nums").inner_text()
    got = re.match(r"Bearing (\d+)° · Angle (\d+)° · ([\d,]+) km away · Compass on", nums)
    now = v.page.evaluate("Date.now()")
    sat = reference.at(records()[sat_id()], *LONDON, now)
    assert near(int(got[1]), sat["bearing"], 2.5) and abs(int(got[2]) - sat["angle"]) <= 1.5
    assert abs(int(got[3].replace(",", "")) - sat["range"]) <= 12
    assert re.fullmatch(r"Moving towards the [a-z-]+ · (fades|sets) in \d+:\d\d", page.locator("#p-look-cue2").inner_text())
    assert page.locator("#p-look-hint").inner_text() == "A steady bright star, moving smoothly. Blinking lights are a plane."
    # the travelled part of the path is dimmed over the gold
    assert page.locator("#p-look-compass .k-path.is-past").count() >= 1
    assert v.errors == []


def test_in_the_shadow_and_after_the_pass(opened):
    p = the_pass()
    v = opened(p["end"] + 12000)
    page = v.page
    assert page.locator("#p-look-cue").inner_text() == "Gone into Earth's shadow"
    assert page.locator("#p-look-cue2").inner_text() == "It's still up there, just no longer lit by the Sun"
    assert page.locator("#p-look").get_attribute("data-phase") == "shadow"
    marker = page.locator("#p-look-sat")
    if marker.count():   # inside the window when north is at the top
        # the same teardrop as while it was seen, grey now, and no glow (owner, 8 Dec 2026)
        assert marker.evaluate("e => e.tagName") == "path" and "is-dark" in marker.get_attribute("class")
        assert marker.get_attribute("d") == "M15 0 L2.6 -5.9 A6.4 6.4 0 1 0 2.6 5.9 Z"
        assert page.locator("#p-look-compass .k-glow").count() == 0
    assert "is-dark" in page.locator("#p-look-mark").get_attribute("class")
    later = [q for q in expected(sat_id()) if q["visible"] and q["start"] > p["end"]]
    if later:
        assert re.match(r"Next visible pass: [a-z0-9 ]+ \d\d:\d\d, look [NESW]{1,3}\.", page.locator("#p-look-hint").inner_text())
    # the clock moves on past the end of the pass
    page.evaluate("window.__advance(%d)" % (p["set"]["t"] - p["end"] + 20000))
    expect(page.locator("#p-look-cue")).to_have_text("Pass over", timeout=5000)
    assert page.locator("#p-look-mark").count() == 0 and page.locator("#p-look-sat").count() == 0
    if later:
        assert page.locator("#p-look-cue2").inner_text().startswith("Next visible pass: ")
    assert v.errors == []


def test_the_shadowed_stretch_of_the_path_is_grey_and_dashed(opened):
    p = the_pass()
    v = opened(p["start"] + 20000)
    page = v.page
    # face the place it enters the shadow, so that stretch is in the window
    edge = reference.at(records()[sat_id()], *LONDON, p["end"] + 15000)
    d = v.page.evaluate("window.sattrackLook.declination")
    page.evaluate(ANDROID_EVENTS, [(360 - (edge["bearing"] - d)) % 360, 90, 0, 60])
    page.wait_for_timeout(300)
    dashed = page.locator("#p-look-compass .k-path.is-shadow")
    assert dashed.count() >= 1
    assert dashed.first.evaluate("e => getComputedStyle(e).strokeDasharray") != "none"
    assert page.locator("#p-look-compass .k-path:not(.is-shadow):not(.is-past)").count() >= 1


# ---- without a compass, and an iPhone ------------------------------------------------------------------------------------

def test_with_no_compass_north_is_at_the_top_and_you_tap_the_way_you_face(opened):
    p = the_pass()
    v = opened(p["start"] + (p["end"] - p["start"]) * 0.4, scripts=(MOCKS,))   # this browser's own answer: "denied"
    page = v.page
    sat = reference.at(records()[sat_id()], *LONDON, page.evaluate("Date.now()"))
    expect(page.locator("#p-look-nocompass")).to_have_text(
        "The compass is switched off for this site. North is at the top. Tap the way you're facing:")
    assert page.locator("#p-look-ask").count() == 0   # asking again would change nothing: no button that does nothing
    assert "No compass: north at the top, tap the way you face" in page.locator("#p-look-nums").inner_text()
    assert re.fullmatch(r"Look [NESW]{1,3}, \d fists? up", page.locator("#p-look-cue").inner_text())
    assert near(ring(page)["north"], 0, 0.5)
    assert "is-off" in page.locator("#p-look-compass .k-ahead").get_attribute("class")
    faces = page.locator(".p-look-face")
    assert faces.all_inner_texts() == ["N", "E", "S", "W"]
    page.locator("#p-look-face-W").tap()
    expect(page.locator("#p-look-face-W")).to_have_attribute("aria-pressed", "true")
    r = ring(page)
    assert near(r["north"], 90, 0.5) and near(r["mark"], sat["bearing"] - 270, 3)   # west at the top now
    turn = (sat["bearing"] - 270 + 180) % 360 - 180
    cue = page.locator("#p-look-cue").inner_text()
    if abs(turn) > 25:
        assert cue.startswith("Turn right" if turn > 0 else "Turn left"), (cue, turn)
    elif abs(turn) < 15:
        assert cue.startswith("Look up"), (cue, turn)
    assert "you said you face W" in page.locator("#p-look-nums").inner_text()
    page.locator("#p-look-face-W").tap()   # tap again: back to north at the top
    assert near(ring(page)["north"], 0, 0.5)
    assert v.errors == []


def test_an_iphone_asks_on_a_tap_and_warns_when_the_compass_is_unsure(opened):
    p = the_pass()
    v = opened(p["start"] + (p["end"] - p["start"]) * 0.4, scripts=(MOCKS, IOS))
    page = v.page
    # the tap on "Look now" asked once and was refused: a button offers to ask again
    button = page.locator("#p-look-ask")
    expect(button).to_be_visible()
    assert button.inner_text() == "Turn on the compass" and page.evaluate("window.__asked") == 1
    page.evaluate(IOS_EVENTS, [200, 5, 90, 20])
    assert page.evaluate("window.sattrackLook.heading") is None   # nothing is read without permission
    button.tap()
    expect(button).to_be_hidden()
    assert page.evaluate("window.__asked") == 2
    d = page.evaluate("window.sattrackLook.declination")
    page.evaluate(IOS_EVENTS, [200, 35, 90, 60])
    page.wait_for_timeout(300)
    assert near(page.evaluate("window.sattrackLook.heading"), 200 + d, 0.5)   # magnetic to true
    expect(page.locator("#p-look-warn")).to_have_text("Wave your phone in a figure of 8 to steady the compass.")
    assert "Compass unsure: wave your phone in a figure of 8" in page.locator("#p-look-nums").inner_text()
    page.evaluate(IOS_EVENTS, [200, 5, 90, 10])
    page.wait_for_timeout(300)
    expect(page.locator("#p-look-warn")).to_have_count(0)
    assert "Compass ±5°" in page.locator("#p-look-nums").inner_text()
    assert v.errors == []


# ---- built for the moment ------------------------------------------------------------------------------------------------

def test_night_mode_the_wake_lock_and_the_way_back(opened):
    p = the_pass()
    v = opened(p["start"] - 95000)
    page = v.page
    assert page.evaluate("window.__look.wake") == ["screen"]   # the screen is kept awake while the view is open
    night = page.locator("#p-look-night")
    assert night.get_attribute("aria-pressed") == "false"
    night.tap()
    assert night.get_attribute("aria-pressed") == "true"
    assert "sepia" in page.evaluate("getComputedStyle(document.body).filter")
    requests = len(v.requests)
    page.evaluate(ANDROID_EVENTS, [123, 95, 2, 40])
    page.wait_for_timeout(600)
    assert len(v.requests) == requests   # the heading goes nowhere
    page.locator("#p-look-back").tap()
    expect(page.locator("#p-title")).to_have_text(re.compile("^Passes of "))
    assert page.evaluate("getComputedStyle(document.body).filter") == "none"
    assert page.evaluate("window.__look.released") == 1
    assert page.evaluate("window.sattrackLook.listening") is False
    assert v.errors == []


def test_the_phone_buzzes_once_when_the_pass_starts(opened):
    p = the_pass()
    v = opened(p["start"] - 15000)
    page = v.page
    assert page.evaluate("window.__look.buzz") == []
    assert re.fullmatch(r"(Rises|Appears) in 0:[01]\d", page.locator("#p-look-cue").inner_text())
    expect(page.locator("#p-look")).to_have_attribute("data-phase", "before")
    assert page.evaluate("window.__look.buzz") == []   # drawn as "before", and still no buzz
    # the clock moves on 15 s, past the start of the pass (31 Dec 2026; was 15 real seconds of waiting): the view's
    # own timer finds the pass begun on its next tick, as it would have
    page.evaluate("window.__advance(15000)")
    expect(page.locator("#p-look")).to_have_attribute("data-phase", "during", timeout=30_000)
    assert page.evaluate("window.__look.buzz") == [[200, 100, 200]]
    page.wait_for_timeout(1200)   # on purpose: a dozen more ticks of the timer, and still one buzz
    assert page.evaluate("window.__look.buzz.length") == 1


SLIDE = """(t) => { const s = document.getElementById('p-replay-slider'); s.value = String(t);
  s.dispatchEvent(new Event('input', { bubbles: true })); s.dispatchEvent(new Event('change', { bubbles: true })); }"""


def test_replay_plays_the_pass_on_its_own_clock(opened):
    """Hours before the pass, "▶ Replay" plays it from rise to set on its own clock (x10 to start with), following the
    satellite (owner, 8 Dec 2026). Play/Pause, the slider and the speeds work; what it shows at a moment agrees with
    the independent predictor; no compass is asked for, the screen isn't kept awake and the phone doesn't buzz."""
    p = the_pass()
    v = opened(p["start"] - 3 * 3600000, label="▶ Replay")
    page = v.page
    L = lambda expr: page.evaluate(f"(() => {{ const L = window.sattrackLook; return {expr}; }})()")
    requests = len(v.requests)
    rise = L("L.pass.rise.t")
    assert L("L.replay.speed") == 10 and L("L.replay.playing") is True
    assert page.locator("#p-replay-x10").get_attribute("aria-pressed") == "true"
    page.wait_for_timeout(1500)
    assert 8000 <= L("L.replay.t") - rise <= 30000   # about ten seconds of the pass for each real one
    expect(page.locator("#p-replay-play")).to_have_text("❚❚ Pause")
    # paused, the clock stops
    page.locator("#p-replay-play").click()
    expect(page.locator("#p-replay-play")).to_have_text("▶ Play")
    held = L("L.replay.t")
    page.wait_for_timeout(500)
    assert L("L.replay.t") == held
    assert re.fullmatch(r"\d\d:\d\d:\d\d", page.locator("#p-replay-clock").inner_text())
    # it faces the way you would face to follow it; the ring shows that way at the top
    assert near(ring(page)["north"], -L("L.replay.H"), 1.5)
    assert re.search(r"Facing [a-z-]+, following the satellite$", page.locator("#p-look-nums").inner_text())
    # the slider moves through the pass: mid-way through the visible part, the view agrees with the reference
    page.evaluate(SLIDE, int(p["start"] + (p["end"] - p["start"]) * 0.5))
    t = L("L.replay.t")
    sat = reference.at(records()[sat_id()], *LONDON, t)
    got = re.match(r"Bearing (\d+)° · Angle (\d+)° · ([\d,]+) km away", page.locator("#p-look-nums").inner_text())
    assert near(int(got[1]), sat["bearing"], 2.5) and abs(int(got[2]) - sat["angle"]) <= 1.5
    assert near(L("L.replay.H"), sat["bearing"], 1.5)   # a jump of the slider faces the satellite at once
    assert re.fullmatch(r"Look up \d+ fists?|On the horizon", page.locator("#p-look-cue").inner_text())
    assert re.fullmatch(r"Facing [a-z-]+ · it's \d+ fists? up in the [a-z-]+", page.locator("#p-look-cue2").inner_text())
    assert page.locator("#p-look-sat").evaluate("e => e.tagName") == "path"
    from datetime import datetime, timezone
    assert page.locator("#p-replay-clock").inner_text() == datetime.fromtimestamp(t / 1000, tz=timezone.utc).strftime("%H:%M:%S")
    # the speeds
    page.locator("#p-replay-x60").click()
    assert L("L.replay.speed") == 60
    assert [page.locator(f"#p-replay-x{k}").get_attribute("aria-pressed") for k in (1, 10, 60)] == ["false", "false", "true"]
    page.locator("#p-replay-x1").click()
    assert L("L.replay.speed") == 1
    # to the end: "Pass over", then Play again starts from the rise
    page.evaluate(SLIDE, L("L.track.to") - 1000)
    page.locator("#p-replay-play").click()
    expect(page.locator("#p-replay-play")).to_have_text("↺ Play again", timeout=10_000)
    assert page.locator("#p-look-cue").inner_text() == "Pass over"
    assert page.locator("#p-look-cue2").inner_text() == "End of the replay: press Play to watch it again"
    page.locator("#p-replay-play").click()
    assert L("L.replay.playing") is True and L("L.replay.t") - L("L.track.from") < 5000
    # nothing of the moment's own machinery
    assert page.evaluate("window.__look.wake") == [] and page.evaluate("window.__look.buzz") == []
    assert L("L.listening") is False and page.locator("#p-look-face-N").count() == 0
    assert len(v.requests) == requests
    page.locator("#p-look-back").click()
    expect(page.locator("#p-title")).to_have_text(re.compile("^Passes of "))
    assert L("L.replay") is None and L("L.timer") is None
    assert v.errors == []


def fits(page, width, height, label):
    """The view fits the screen and no control sits on the drawing: the checks of
    test_look_now_fits_the_screen_and_keeps_controls_off_the_drawing, for a view already open."""
    wider = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    assert wider <= 1, f"{label} at {width} px is {wider} px wider than the screen"
    # the drawing and the controls read in one go, once the page has stopped scrolling (read apart, a scroll between
    # the two readings moved one and not the other: seen on CI only, 24 Dec 2026)
    page.wait_for_function("""() => new Promise((ok) => { const y = scrollY; requestAnimationFrame(() => requestAnimationFrame(() => ok(scrollY === y))); })""")
    d, boxes = page.evaluate("""() => { const c = document.getElementById('p-look-compass').getBoundingClientRect();
      return [{ x: c.left, y: c.top, width: c.width, height: c.height },
              [...document.querySelectorAll('#p-look button, #p-look input')].map((e) => { const r = e.getBoundingClientRect(); return [e.id, r.left, r.top, r.right, r.bottom]; })]; }""")
    assert d["width"] <= width and abs(d["width"] / d["height"] - 300 / 312) < 0.02, (width, label, d)
    if label == "Look now":
        assert {b[0] for b in boxes} >= {"p-look-back", "p-look-night", "p-look-face-N", "p-look-face-E", "p-look-face-S", "p-look-face-W"}
    else:
        assert {b[0] for b in boxes} == {"p-look-back", "p-look-night", "p-replay-play", "p-replay-slider",
                                         "p-replay-x1", "p-replay-x10", "p-replay-x60", "p-replay-compass"}
    for name, left, top, right, bottom in boxes:
        assert right <= width + 1 and left >= -1, f"{name} is off the {width} px screen ({label})"
        if width < 600:
            assert bottom - top >= 39.5, (name, bottom - top, width, label)
        assert bottom <= d["y"] + 1 or top >= d["y"] + d["height"] - 1, f"{name} sits on the drawing ({width} px, {label})"
    if width < 600:   # the instruction and the drawing fit one screen without scrolling
        assert d["y"] + d["height"] <= height, f"the drawing ends below a {width} x {height} screen ({label})"


# Widths by the CSS that can change this view (31 Dec 2026): passes.css changes at 768 and 1100 px, the script's phone
# layout is below 600 px, and the shell changes at 360 and 340 px. So: 320 px (the narrowest supported, new), 360 px
# and a laptop here; 390 px, the other side of the shell's 360 px rule, is checked by fits() in
# test_during_the_pass_it_says_turn_then_look_up, which opens this same view at this same moment at 390 px.
@pytest.mark.parametrize("width, height, label", [(320, 568, "Look now"), (360, 740, "Look now"), (1366, 820, "Look now"),
                                                  (360, 740, "▶ Replay"), (1366, 820, "▶ Replay")])
def test_look_now_fits_the_screen_and_keeps_controls_off_the_drawing(opened, width, height, label):
    p = the_pass()
    v = opened(p["start"] + (p["end"] - p["start"]) * 0.4, width=width, height=height, label=label)
    fits(v.page, width, height, label)
    assert v.errors == []


def test_look_now_is_offered_for_every_listed_pass_and_from_tonights_list(browser, base_url):
    from _passes_support import stations
    v = Visit(browser, base_url, width=900, height=900, flag=stations())
    try:
        page = v.open()
        v.use_time_zone()
        page.locator(".p-pass-head").first.click()
        page.locator(".p-pass-more button", has_text="Look now").click()
        expect(page.locator("#p-look-compass .k-ring")).to_be_visible(timeout=TIMEOUT)
        assert page.locator("#p-look-name").inner_text() == page.evaluate("window.sattrackLook.pass.name")
        page.locator("#p-look-back").click()
        expect(page.locator("#p-title")).to_have_text("Worth looking up tonight")
        assert v.errors == []
    finally:
        v.close()


# Look now's controls and the test above that checks each (no dead controls; tests/e2e/test_passes_layout.py lists
# the rest of the page's and names this module for "p-look", the button on a pass)
LOOK_CONTROLS = {
    "p-look-back": "test_night_mode_the_wake_lock_and_the_way_back",
    "p-look-night": "test_night_mode_the_wake_lock_and_the_way_back",
    "p-look-face": "test_with_no_compass_north_is_at_the_top_and_you_tap_the_way_you_face",
    "p-look-ask": "test_an_iphone_asks_on_a_tap_and_warns_when_the_compass_is_unsure",
    "p-replay-play": "test_replay_plays_the_pass_on_its_own_clock",
    "p-replay-slider": "test_replay_plays_the_pass_on_its_own_clock",
    "p-replay-x": "test_replay_plays_the_pass_on_its_own_clock",
    "p-replay-compass": "test_replay_can_use_the_phones_compass_as_look_now_does",
}


def test_every_look_now_control_has_an_effect_check(opened):
    p = the_pass()
    seen = set()
    for scripts, label in (((MOCKS, NO_ASK), "Look now"), ((MOCKS, IOS), "Look now"), ((MOCKS, NO_ASK), "▶ Replay")):
        v = opened(p["start"] - 95000, scripts=scripts, label=label)
        seen.update(re.sub(r"^(p-look-face|p-replay-x)[-\d].*$", r"\1", i) for i in v.page.evaluate(
            "[...document.querySelectorAll('#p-look button, #p-look a, #p-look input')].filter(e => e.getBoundingClientRect().width).map(e => e.id || e.textContent)"))
    assert seen == set(LOOK_CONTROLS), seen ^ set(LOOK_CONTROLS)
    assert all(callable(globals().get(name)) for name in LOOK_CONTROLS.values())


# ---- the fisheye window (owner, 8 Dec 2026: "most of the path is cut out because the view is circular"; "C is best") --

PROJECT = """async (points) => { const cfg = JSON.parse(document.getElementById("page-passes").dataset.config);
  await window.sattrackPasses.look; const look = await import(cfg.look);
  return points.map(([az, el, h]) => look.fisheye(az, el, h)); }"""


def test_the_window_puts_known_directions_where_the_projection_says(module_visit):
    """Straight ahead on the horizon is the centre; straight up is 90/130 of the radius above it; the horizon is the
    line across the middle; 90 degrees to the side is 90/130 out; more than 130 degrees from ahead is off the window.
    The page's figures against the formula written out here, for a spread of directions and headings."""
    import itertools
    v, page = module_visit, module_visit.page   # only evaluates a module: the shared page (31 Dec 2026; was its own visit)
    pts = [[az, el, h] for h, az, el in itertools.product((0, 77, 200, 333), range(0, 360, 25), (0, 10, 35, 60, 89))]
    got = page.evaluate(PROJECT, pts)
    for (az, el, h), q in zip(pts, got):
        want = fisheye(az, el, h)
        if want is None:
            assert q is None, (az, el, h, q)
        else:
            assert q is not None and abs(q[0] - want[0]) < 0.01 and abs(q[1] - want[1]) < 0.01, (az, el, h, q, want)
    assert page.evaluate(PROJECT, [[90, 0, 90], [90, 90, 90], [180, 0, 90], [0, 0, 90]]) == [
        [150, 150], pytest.approx([150, 150 - 90 / 130 * 112]), pytest.approx([150 + 90 / 130 * 112, 150]), pytest.approx([150 - 90 / 130 * 112, 150])]
    assert v.errors == []


def test_a_high_pass_faced_from_its_highest_point_fits_the_window_whole(module_visit):
    """The highest sample pass from London in 5 days, faced the way Replay faces it (the bearing of its highest
    point): every point above the horizon, worked out with the independent predictor every 5 s, is inside the
    window, both by the formula here and by the page's own projection."""
    best = max(((i, p) for i in low_orbit_ids() for p in expected(i)), key=lambda x: x[1]["peak"]["angle"])
    satcat_id, p = best
    assert p["peak"]["angle"] > 60, p["peak"]["angle"]
    facing = p["peak"]["bearing"]
    path = [reference.at(records()[satcat_id], *LONDON, t) for t in range(int(p["rise"]["t"]), int(p["set"]["t"]), 5000)]
    above = [[q["bearing"], q["angle"], facing] for q in path if q["angle"] >= 0]
    assert len(above) > 50
    assert all(fisheye(*q) is not None for q in above)   # 100% inside, by the formula
    v, page = module_visit, module_visit.page   # only evaluates a module: the shared page (31 Dec 2026)
    got = page.evaluate(PROJECT, above)
    assert all(q is not None and (q[0] - 150) ** 2 + (q[1] - 150) ** 2 <= 112 ** 2 + 0.01 for q in got)
    assert v.errors == []


# ---- Replay follows the satellite (owner, 8 Dec 2026: "In the look now you centre with the compass - but in the
# replay you're fixed"; chose "Follow it + use my compass") ----------------------------------------------------------

def test_replay_turns_to_follow_the_satellite(opened):
    """The way Replay faces eases towards the satellite's bearing as the pass plays, whatever the frame rate, so the
    satellite stays near the top and the ring turns; it starts facing where the pass begins."""
    p = the_pass()
    v = opened(p["start"] - 3 * 3600000, label="▶ Replay")
    page = v.page
    L = lambda expr: page.evaluate(f"(() => {{ const L = window.sattrackLook; return {expr}; }})()")
    first = reference.at(records()[sat_id()], *LONDON, p["start"])
    assert near(L("L.replay.H"), first["bearing"], 3)   # where it first shows
    page.locator("#p-replay-play").click()   # pause
    page.evaluate(SLIDE, int(p["start"] + (p["end"] - p["start"]) * 0.3))
    page.locator("#p-replay-x1").click()
    t0 = L("L.replay.t")
    page.evaluate("window.sattrackLook.replay.H = (window.sattrackLook.replay.H + 90) % 360")   # turned away
    page.locator("#p-replay-play").click()   # real time
    page.wait_for_timeout(3500)
    t1 = L("L.replay.t")
    sat = reference.at(records()[sat_id()], *LONDON, t1)
    assert 2500 <= t1 - t0 <= 6000
    assert near(L("L.replay.H"), sat["bearing"], 6), (L("L.replay.H"), sat["bearing"])   # back on the satellite
    expect(page.locator("#p-look-cue")).not_to_have_text(re.compile("^Turn "))
    assert near(ring(page)["north"], -L("L.replay.H"), 1.5)
    assert v.errors == []


NO_SENSOR = """delete window.DeviceOrientationEvent;"""


def test_replay_offers_the_compass_only_where_one_can_work(opened):
    p = the_pass()
    v = opened(p["start"] - 95000, label="▶ Replay", scripts=(MOCKS, NO_SENSOR))
    assert v.page.locator("#p-replay-compass").count() == 0   # no orientation events in this browser: no button
    assert v.errors == []


def test_replay_can_use_the_phones_compass_as_look_now_does(opened):
    """With a compass (an Android phone's events, mocked), "Use my compass" turns the picture with the phone and gives
    Look now's own words; the screen is kept awake while it is on; off again, Replay follows the satellite."""
    p = the_pass()
    v = opened(p["start"] - 3 * 3600000, label="▶ Replay")
    page = v.page
    L = lambda expr: page.evaluate(f"(() => {{ const L = window.sattrackLook; return {expr}; }})()")
    page.locator("#p-replay-play").click()   # pause
    page.evaluate(SLIDE, int(p["start"] + (p["end"] - p["start"]) * 0.4))
    assert page.evaluate("window.__look.wake") == [] and L("L.listening") is False
    button = page.locator("#p-replay-compass")
    expect(button).to_have_attribute("aria-pressed", "false")
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    assert L("L.listening") is True and page.evaluate("window.__look.wake") == ["screen"]
    sat = reference.at(records()[sat_id()], *LONDON, L("L.replay.t"))
    d = L("L.declination")
    facing = (sat["bearing"] - 100) % 360   # facing 100 degrees to the left of it
    page.evaluate(ANDROID_EVENTS, [(360 - (facing - d)) % 360, 90, 0, 60])
    assert near(L("L.heading"), facing, 0.5)
    expect(page.locator("#p-look-cue")).to_have_text(re.compile(r"^Turn right (95|100|105)°$"), timeout=CUE_TIMEOUT)
    assert near(ring(page)["north"], -facing, 1.5)   # the ring follows the phone, not the satellite
    assert "Compass on" in page.locator("#p-look-nums").inner_text()
    page.evaluate(ANDROID_EVENTS, [(360 - (sat["bearing"] - d)) % 360, 90 + sat["angle"], 0, 80])
    expect(page.locator("#p-look-cue")).to_have_text("You're pointing at it", timeout=CUE_TIMEOUT)
    assert page.evaluate("window.__look.buzz") == []
    button.click()   # off: following again
    expect(button).to_have_attribute("aria-pressed", "false")
    assert L("L.listening") is False and page.evaluate("window.__look.released") == 1
    assert re.search(r"following the satellite$", page.locator("#p-look-nums").inner_text())
    assert v.errors == []


def test_replay_asks_an_iphone_for_its_compass_from_the_tap(opened):
    p = the_pass()
    v = opened(p["start"] - 3 * 3600000, label="▶ Replay", scripts=(MOCKS, IOS))
    page = v.page
    assert page.evaluate("window.__asked") == 0   # a replay asks for nothing by itself
    page.locator("#p-replay-compass").click()
    assert page.evaluate("window.__asked") == 1   # from the tap; refused the first time here, so a button asks again
    expect(page.locator("#p-look-ask")).to_be_visible()
    page.locator("#p-look-ask").click()
    assert page.evaluate("window.__asked") == 2
    expect(page.locator("#p-look-ask")).to_have_count(0)
    assert v.errors == []
