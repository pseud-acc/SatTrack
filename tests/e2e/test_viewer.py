"""E2E: the Cesium viewer (roadmap 3.2; always on since D-080), with the real self-hosted Cesium and
satellite.js (vendor/fetch.py) and the sample objects dataset, in headless Chromium with software WebGL.

- Journeys: the globe opens with payloads coloured by type, toggles and space junk mode, credits, UNKNOWN hidden,
  the globe survives tab switches, and the clock follows the server's Date header.
- Parity: positions from the browser's worker against the Python sgp4 library (independent code), 50 m tolerance,
  both sides failing on the same objects.
- Budget (D-027): main-thread ms per frame, time to first positions and heap, on a full-size synthetic catalogue.
  CI has no GPU, so frame rates are a release check on the reference laptop, not here.
- Start-up (D-042): fixed budgets that don't depend on the runner's speed (bytes downloaded and records built
  before the first positions, heap), and, when CI provides a baseline checkout of the target branch, cold visits
  to both apps interleaved on the same runner, compared phase by phase. Both go to the CI job summary.
- Security: no off-site request from the viewer and no CSP violation beyond the known, recorded ones.

Waits poll from Python (page.evaluate) rather than page.wait_for_function, which evaluates a string in the page and
would itself be reported by the CSP.
"""
import gzip
import json
import math
import re
import os
import statistics
import time
import warnings
from pathlib import Path
from urllib.parse import urlparse

import pytest
from playwright.sync_api import expect

from app.core.viewer import SHELL_THIRD_PARTIES
from startup_stats import REGRESSION_FLOOR_MS, REGRESSION_LIMIT, STARTUP_VISITS, decide, failed_phases, spread
from test_journeys import open_more, open_pane

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE = REPO_ROOT / "tests" / "app_data" / "objects.json.gz"
TIMEOUT_S = 90
POLL_MS = 50        # wait_until and settle poll this often (was 250 ms: each wait overshot by 125 ms on average)
PARITY_KM = 0.050   # 50 m (roadmap 3.2); the spike measured 9.5 m at most
# Start-up checks (D-042). D-027's 1.5 s for first positions is a laptop budget: GitHub's runners render the globe in
# software (SwiftShader) on the CPUs the propagation worker needs and measured 1.40-1.98 s where the laptop measured
# 0.84-1.22 s. So CI's timing check is relative (this branch against the baseline, same runner, interleaved), with
# an absolute ceiling as a backstop, and the 1.5 s stays the release check on the reference laptop.
FIRST_POSITIONS_CEILING_MS = 3000        # backstop, and the only timing limit when there's no baseline
BUDGET_VISITS = 3                        # cold visits for the fixed budgets; the median visit is checked
# The comparison's limits, visits and rule (lower quartile, a confirmation round): tests/e2e/startup_stats.py
# Fixed budgets: the same on any machine. Bytes are as sent (Brotli), from the first request to the first positions.
BYTES_BEFORE_FIRST_POSITIONS_MB = 5.0     # measured 3.95-4.03 MB on 24 Nov 2026
HEAP_MB = 80
# D-027's main-thread budget a drawn frame, as CI judges it (D-110): the median frame over at least BUDGET_FRAMES
# drawn frames, with the slowest frame reported. Idle, the globe draws about 4-5 times a second (request-render,
# D-052), so 120 frames take about 25-30 s on CI's software WebGL.
MAIN_MS_PER_FRAME = 5
BUDGET_FRAMES = 120
BUDGET_FRAMES_TIMEOUT_S = 120
PHASES = (("data", "Data fetched + parsed"), ("cesium", "Cesium loaded"), ("viewer", "Globe created"),
          ("ready", "Records built + first samples"), ("firstPositions", "First positions"))
LONG_TASKS = """
window.__longTasks = [];
try {
  new PerformanceObserver((list) => { for (const e of list.getEntries()) window.__longTasks.push([e.startTime, e.duration]); })
    .observe({ type: "longtask", buffered: true });
} catch (e) {}
"""

# CSP reports that are known and recorded, by (directive, blocked, path of the reporting script). Anything else fails.
# Cesium reports nothing: its WebAssembly is allowed ('wasm-unsafe-eval') and its one eval is patched at vendoring
# (D-041). The one known report, the Plotly 2D map's blob: workers, went with that map in roadmap 3.6 (D-080), so the
# page now reports nothing. The policy is enforced since roadmap 3.6 (D-041): a violation is a blocked resource.
KNOWN_CSP = set()
SHELL_HOSTS = {u.split("://", 1)[1].removeprefix("*.") for urls in SHELL_THIRD_PARTIES.values() for u in urls}


class Measurement(UserWarning):
    """Parity and budget figures, shown in pytest's warnings summary so CI logs carry them on a passing run."""


def report(message):
    print(message)
    warnings.warn(message.strip(), Measurement, stacklevel=2)


def wait_until(page, expression, timeout_s=TIMEOUT_S):
    deadline = time.time() + timeout_s
    while True:
        value = page.evaluate(expression)
        if value:
            return value
        if time.time() > deadline:
            raise AssertionError(f"timed out waiting for {expression}; viewer error: "
                                 f"{page.evaluate('window.sattrackViewer && window.sattrackViewer.error')}")
        page.wait_for_timeout(POLL_MS)


# Finite CSS transitions and animations still running (an endless one, such as a spinner, never counts)
ANIMATING = """() => document.getAnimations().some((a) => a.playState === 'running' && a.effect
  && isFinite(a.effect.getComputedTiming().endTime))"""


def settle(page, expression, timeout_ms=3000, arg=None, stable_ms=POLL_MS):
    """`expression`'s value once the page has stopped moving: no finite CSS transition or animation running, then two
    readings at least `stable_ms` apart that agree, read every POLL_MS (replaces the fixed "sleep, then measure" waits,
    14 Dec 2026). Gives up after
    `timeout_ms`, the old sleep's upper bound or more, and returns the last reading, so a layout that never settles is
    still measured and still has to pass."""
    deadline = time.time() + timeout_ms / 1000
    while page.evaluate(ANIMATING) and time.time() < deadline:
        page.wait_for_timeout(POLL_MS)
    read = (lambda: page.evaluate(expression)) if arg is None else (lambda: page.evaluate(expression, arg))
    last, since = read(), time.time()
    while time.time() < deadline:
        page.wait_for_timeout(POLL_MS)
        now = read()
        if now != last:
            last, since = now, time.time()
        elif (time.time() - since) * 1000 >= stable_ms - 1:
            return now
    return last


def open_viewer(page, url):
    page.goto(url + "/sat_visualisation", wait_until="domcontentloaded")
    wait_until(page, "() => !!(window.sattrackViewer && (window.sattrackViewer.ready || window.sattrackViewer.error))")
    assert page.evaluate("window.sattrackViewer.error") is None
    return page.evaluate("window.sattrackViewer.metrics()")


def open_filters(page):
    """Open the filter drawer as a visitor does since the look refresh: the tool rail's Filter button (assets/11_rail.js).
    Pressing it again would close the drawer, so it is pressed only when the Filter pane is not showing."""
    if not page.locator("#panel-pane-filter").is_visible():
        open_pane(page, "filter")
    page.locator("#panel-pane-filter").wait_for(state="visible", timeout=20_000)


def sample_records():
    return json.loads(gzip.decompress(SAMPLE.read_bytes()))


def check_security(page):
    """No off-site request except the page shell's existing third parties (and none to any CDN for the viewer), and
    no CSP violation beyond KNOWN_CSP."""
    for url in page.offsite:
        host = urlparse(url).hostname
        assert any(host == h or host.endswith("." + h) for h in SHELL_HOSTS), f"off-site request: {url}"
    assert not [u for u in page.offsite if "cesium" in u.lower() or "satellite" in u.lower()]
    unknown = []
    for v in page.evaluate("window.__cspViolations"):
        path = urlparse(v["source"] or "").path
        if (v["directive"], v["blocked"], path) not in KNOWN_CSP:
            unknown.append(v)
    assert not unknown, f"CSP violations: {unknown}"


# ---- journeys ---------------------------------------------------------------------------------------------------

ALL_ORBITS = {"LEO", "MEO", "GSO", "GEO",
              "VHEO"}   # the five classes (D-067)


def expected_shown(records, page, types, statuses):
    """satcat_ids the page's filters should show, worked out here in plain Python over the sample (not with the app's
    filter code): the given types and statuses, any orbit class, a launch year inside the slider's range (objects with
    no year are outside it), never UNKNOWN; minus the objects satellite.js can't place."""
    year = page.evaluate("window.sattrackViewerBridge.filters.clauses.find(c => c.field === 'launch_year').value")
    lo, hi = year["min"], year["max"]
    shown = {r["satcat_id"] for r in records
             if r["object_type"] in types and r["object_type"] != "UNKNOWN"
             and (r["operational_status"] if r["operational_status"] is not None else "Inactive") in statuses
             and r["orbit_class"] in ALL_ORBITS
             and r["launch_year"] is not None and lo <= r["launch_year"] <= hi}
    return shown - set(page.evaluate("window.sattrackViewer.failed"))


def shown_ids(page):
    return set(page.evaluate("window.sattrackViewer.shownIds()"))


def objects_requests(page):
    return page.evaluate("performance.getEntriesByType('resource').filter(e => e.name.includes('/data/objects.json'))"
                         ".length")


def test_globe_opens_with_active_payloads_coloured_by_status(page, viewer_url):
    """The page's starting spec (every active payload, any orbit; owner 26 Nov 2026) masks the globe before its first
    positions; points take the status tokens and have no outline (owner, 24 Nov 2026).

    Also (folded in from test_journeys.py's tracker-opens test, 14 Dec 2026, one cold load instead of two), D-052: the
    globe is the tracker's view. The loading bar is in the page from the start and hides once the satellites are
    placed; the panel's start boxes are ticked and the globe shows as many objects as the panel counts."""
    from tests.e2e.test_journeys import ORBIT_BUTTONS, START_STATUS
    page.goto(viewer_url + "/sat_visualisation", wait_until="domcontentloaded")
    expect(page.locator("#globe .sattrack-loading")).to_be_attached(timeout=60_000)
    wait_until(page, "() => !!(window.sattrackViewer && (window.sattrackViewer.ready || window.sattrackViewer.error))")
    assert page.evaluate("window.sattrackViewer.error") is None
    m = page.evaluate("window.sattrackViewer.metrics()")
    expect(page.locator("#globe .sattrack-loading")).to_have_class(re.compile(r"\bis-done\b"), timeout=60_000)
    records = sample_records()["records"]
    assert m["engine"] == "worker-js" and m["count"] == len(records)
    expect(page.locator("#sat-viz-tabs .nav-link.active")).to_have_text("Globe")
    assert page.get_by_role("tab", name="3D View").count() == 0   # the Plotly 3D view was removed (D-052)
    for box, labels in (("#status-filter-checkbox", [START_STATUS]), ("#orbit-filter-checkbox", ORBIT_BUTTONS)):
        for label in labels:
            expect(page.locator(box).get_by_label(label, exact=True)).to_be_checked()
    wait_until(page, "() => window.sattrackViewer.shownCount > 0")
    counted = int(page.locator("#filter-count .st-count-n").inner_text().replace(",", ""))
    shown = page.evaluate("window.sattrackViewer.shownCount + window.sattrackViewer.hiddenFailed")
    assert counted > 0 and shown == counted
    want = expected_shown(records, page, {"PAYLOAD"}, {"Active"})
    assert len(want) > 0 and shown_ids(page) == want
    assert page.evaluate("window.sattrackViewer.colours") == {"active": "#e8564a", "inactive": "#7d8aa0"}
    assert page.locator(".sattrack-viewer-legend, .sattrack-viewer-panel input").count() == 0   # toggles: panel
    expect(page.locator("#globe canvas").first).to_be_visible()
    assert page.errors == []
    check_security(page)


def test_panel_type_switches_and_space_junk_mode_filter_the_globe_without_reloading(page, viewer_url):
    """Roadmap 3.3a: the panel's controls drive the globe through the filter spec. Debris on its own shows nothing
    while status is Active (the sample's debris are all Inactive; the note says they always are); junk mode adds rocket bodies, debris and
    Inactive; off restores. The data is fetched once and the canvas and worker survive every change."""
    open_viewer(page, viewer_url)
    open_filters(page)
    records = sample_records()["records"]
    page.evaluate("window.__canvas = document.querySelector('#globe canvas')")
    types = page.locator("#type-filter-checkbox")
    expect(page.locator(".st-type-note")).to_contain_text("Rocket bodies and debris are always inactive")
    changes = page.evaluate("window.sattrackViewer.filterChanges")

    types.get_by_text("Debris", exact=True).click()
    wait_until(page, f"() => window.sattrackViewer.filterChanges > {changes}")
    assert page.evaluate("window.sattrackViewer.matchCounts.DEBRIS") == 0
    assert shown_ids(page) == expected_shown(records, page, {"PAYLOAD"}, {"Active"})

    junk = page.get_by_label("Space junk mode")
    junk.check()
    expect(page.locator("#status-filter-checkbox").get_by_label("All", exact=True)).to_be_checked()
    want = expected_shown(records, page, {"PAYLOAD", "ROCKET BODY", "DEBRIS"}, {"Active", "Inactive"})
    wait_until(page, f"() => window.sattrackViewer.shownIds().length === {len(want)}")
    assert shown_ids(page) == want
    assert page.evaluate("window.sattrackViewer.matchCounts.DEBRIS") > 0

    junk.uncheck()
    expect(page.locator("#status-filter-checkbox").get_by_label("Active", exact=True)).to_be_checked()
    want = expected_shown(records, page, {"PAYLOAD"}, {"Active"})
    wait_until(page, f"() => window.sattrackViewer.shownIds().length === {len(want)}")
    assert shown_ids(page) == want

    page.locator("#orbit-filter-checkbox").get_by_text("LEO", exact=True).click()   # a segment: click it
    no_leo = {r["satcat_id"] for r in records if r["orbit_class"] == "LEO"}
    want = expected_shown(records, page, {"PAYLOAD"}, {"Active"}) - no_leo
    wait_until(page, f"() => window.sattrackViewer.shownIds().length === {len(want)}")
    assert shown_ids(page) == want

    assert objects_requests(page) == 1                                     # no data reload
    assert page.evaluate("document.querySelector('#globe canvas') === window.__canvas")
    assert not page.evaluate("window.sattrackViewer.error")
    assert page.errors == []
    check_security(page)


def panel_count(page):
    return int(page.locator("#filter-count .st-count-n").inner_text().replace(",", ""))


def browser_count(page):
    return sum(page.evaluate("window.sattrackViewer.matchCounts").values())


def wait_for_filter(page, changes):
    """Until the viewer has applied the next filter change (newly shown objects placed)."""
    wait_until(page, f"() => window.sattrackViewer.filterChanges > {changes}")
    return page.evaluate("window.sattrackViewer.filterChanges")


def test_panel_count_chips_and_clear_all_drive_the_globe(page, viewer_url):
    """Roadmap 3.3b: the server's count (the panel) equals the browser's match count after each change; the status and
    orbit segments, a chip's remove button and Clear all change the globe at once, with no Update button and no data
    reload."""
    open_viewer(page, viewer_url)
    open_filters(page)
    records = sample_records()["records"]
    wait_until(page, "() => window.sattrackViewer.shownCount > 0")
    assert panel_count(page) == browser_count(page) > 0                       # server count == browser count (Q4)
    assert shown_ids(page) == expected_shown(records, page, {"PAYLOAD"}, {"Active"})
    expect(page.locator("#filter-count")).to_contain_text(f"of {len(records):,} objects")
    assert page.locator("#time-update-btn").count() == 0                     # changes apply at once
    expect(page.locator("#filter-clear-all")).to_be_hidden()
    changes = page.evaluate("window.sattrackViewer.filterChanges")

    page.locator("#status-filter-checkbox").get_by_text("All", exact=True).click()
    changes = wait_for_filter(page, changes)
    want = expected_shown(records, page, {"PAYLOAD"}, {"Active", "Inactive"})
    assert shown_ids(page) == want
    expect(page.locator("#filter-count .st-count-n")).to_have_text(f"{browser_count(page):,}")
    expect(page.locator("#chip-status")).to_be_hidden()                      # All narrows nothing
    expect(page.locator("#filter-clear-all")).to_be_visible()

    page.locator("#orbit-filter-checkbox").get_by_text("LEO", exact=True).click()
    changes = wait_for_filter(page, changes)
    expect(page.locator("#chip-orbit")).to_contain_text("Orbit: MEO, GSO, GEO, VHEO")
    leo = {r["satcat_id"] for r in records if r["orbit_class"] == "LEO"}
    assert shown_ids(page) == want - leo
    expect(page.locator("#filter-count .st-count-n")).to_have_text(f"{browser_count(page):,}")

    page.locator("#chip-x-orbit").click()                                    # remove the orbit chip: every orbit
    changes = wait_for_filter(page, changes)
    expect(page.locator("#orbit-filter-checkbox").get_by_label("LEO", exact=True)).to_be_checked()
    expect(page.locator("#chip-orbit")).to_be_hidden()
    assert shown_ids(page) == want

    page.locator("#filter-clear-all").click()                                # back to the opening values
    wait_for_filter(page, changes)
    expect(page.locator("#status-filter-checkbox").get_by_label("Active", exact=True)).to_be_checked()
    expect(page.locator("#filter-clear-all")).to_be_hidden()
    assert shown_ids(page) == expected_shown(records, page, {"PAYLOAD"}, {"Active"})
    expect(page.locator("#filter-count .st-count-n")).to_have_text(f"{browser_count(page):,}")

    assert objects_requests(page) == 1
    assert page.errors == []
    check_security(page)


def test_more_filters_rows_show_their_values(page, viewer_url):
    open_viewer(page, viewer_url)
    open_filters(page)
    row = page.locator("#more-owner")
    expect(page.locator("#more-owner-summary")).to_have_text("Any")
    expect(page.locator("#owner-filter-multi-dropdown")).to_be_hidden()      # closed until opened
    row.locator("summary").click()
    expect(page.locator("#owner-filter-multi-dropdown")).to_be_visible()
    row.locator("summary").press("Enter")                                    # keyboard closes it again
    expect(page.locator("#owner-filter-multi-dropdown")).to_be_hidden()
    assert page.errors == []


def test_credits_replace_cesiums(page, viewer_url):
    """SatTrack's credits replace Cesium's. Since round 12 (owner's pick B, 13 Dec 2026) they open from the (i) tool
    in the view strip ("Sources and credits"): a popover on a laptop, grouped Data / Globe, sky and software / Note,
    the Space-Track citation and the conjunction caution first; focus goes to its heading; x, Esc and a press
    outside close it and focus goes back to the (i). No floating Sources pill is left on the globe."""
    open_viewer(page, viewer_url)
    btn, box = page.locator("#sattrack-sources-btn"), page.locator("#sattrack-sources")
    assert btn.get_attribute("aria-label") == "Sources and credits" and btn.get_attribute("aria-haspopup") == "dialog"
    assert page.evaluate("document.getElementById('sattrack-sources-btn').closest('#sat-viz-tabs') !== null")   # in the strip
    assert page.locator(".sattrack-viewer-credits").count() == 0                                             # no pill
    expect(box).to_be_hidden()
    open_more(page)   # Sources sits under More in the slim column (tracker pick B, D-121)
    btn.click()
    expect(box).to_be_visible()
    expect(btn).to_have_attribute("aria-expanded", "true")
    assert page.evaluate("document.activeElement.id") == "sattrack-sources-title"
    for text in ("USSPACECOM via Space-Track.org", "must not be used for conjunction", "GCAT (J. McDowell",
                 "CC-BY", "CesiumJS", "Apache-2.0", "satellite.js", "MIT", "Natural Earth", "Deep Star Maps 2020",
                 "Black Marble 2016", "three times its true size"):
        expect(box).to_contain_text(text)
    assert box.locator("h3").all_text_contents() == ["Data", "Globe, sky and software", "Note"]
    assert box.locator("p").first.inner_text().startswith("Orbital data: USSPACECOM via Space-Track.org")
    s, b = btn.bounding_box(), box.bounding_box()
    assert b["y"] >= s["y"] + s["height"] and b["x"] + b["width"] <= page.viewport_size["width"]   # under the strip
    page.keyboard.press("Escape")
    expect(box).to_be_hidden()
    assert page.evaluate("document.activeElement.id") == "sattrack-sources-btn"
    btn.click()
    page.locator("#sattrack-sources-close").click()
    expect(box).to_be_hidden()
    btn.click()
    page.mouse.click(200, 400)                                                                                # outside
    expect(box).to_be_hidden()
    expect(btn).to_have_attribute("aria-expanded", "false")
    assert page.locator("#globe .cesium-credit-logoContainer, #globe .cesium-widget-credits").count() == 0
    assert page.errors == []


def test_globe_survives_tab_switches_and_page_changes(page, viewer_url):
    open_viewer(page, viewer_url)
    page.evaluate("window.__firstCanvas = document.querySelector('#globe canvas')")
    page.get_by_role("tab", name="List", exact=True).click()
    page.get_by_role("tab", name="Globe", exact=True).click()
    assert page.evaluate("document.querySelector('#globe canvas') === window.__firstCanvas")
    frames = page.evaluate("window.sattrackViewer.frameMs.length")
    wait_until(page, f"() => window.sattrackViewer.frameMs.length > {frames}")
    # leaving the tracker and coming back mounts a fresh viewer in the new div#globe. Wait for the page's requests to
    # finish first: a request the test cancels by navigating away (a globe tile, a callback) isn't an app error.
    page.wait_for_load_state("networkidle")
    page.locator("#nav-home, a[href='/']").first.click()
    # The home page must be drawn (the tracker and its canvas gone) before going back. Clicking Tracker while the
    # home page's content was still on its way left the old tracker in place, so no new canvas ever came (CI, #240).
    expect(page.locator("#home-title")).to_be_visible(timeout=TIMEOUT_S * 1000)
    expect(page.locator("#globe canvas")).to_have_count(0)
    page.locator("#nav-viz, a[href='/sat_visualisation']").first.click()
    wait_until(page, "() => !!document.querySelector('#globe canvas') && "
                     "document.querySelector('#globe canvas') !== window.__firstCanvas && window.sattrackViewer.ready")
    assert page.errors == []


def test_clock_follows_the_server_date_header(page, viewer_url):
    """A device clock an hour fast: the viewer corrects it from the server's Date header."""
    page.context.add_init_script("""(() => { const real = Date.now.bind(Date), RealDate = Date;
        Date.now = () => real() + 3600e3;
        window.Date = class extends RealDate { constructor(...a) { super(...(a.length ? a : [real() + 3600e3])); } };
        window.Date.now = Date.now; window.Date.parse = RealDate.parse; window.Date.UTC = RealDate.UTC; })();""")
    m = open_viewer(page, viewer_url)
    assert abs(m["clockOffsetMs"] + 3600e3) < 3000
    # the time bar shows the corrected time (D-065: the bar carries the time, the status line the count)
    shown = page.evaluate("Date.parse(document.querySelector('.sattrack-timebar-clock').dateTime)")
    assert abs(shown - time.time() * 1000) < 10_000


# ---- parity with the Python sgp4 library -------------------------------------------------------------------------

def python_positions(records, when):
    """Earth-fixed positions (km) from the sgp4 library directly: OMM fields, then TEME rotated by GMST (the
    rotation satellite.js's eciToEcf applies). Independent of the app and of the browser code."""
    from datetime import datetime, timezone

    from sgp4 import omm
    from sgp4.api import Satrec, jday
    from sgp4.propagation import gstime

    t = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(timezone.utc)
    jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6)
    g = gstime(jd + fr)
    out, failed = {}, set()
    for r in records:
        fields = {k.upper(): r[k] for k in ("object_name", "object_id", "epoch", "mean_motion", "eccentricity",
                                             "inclination", "ra_of_asc_node", "arg_of_pericenter", "mean_anomaly",
                                             "ephemeris_type", "classification_type", "element_set_no",
                                             "rev_at_epoch", "bstar", "mean_motion_dot", "mean_motion_ddot")}
        fields["NORAD_CAT_ID"] = r["satcat_id"]
        sat = Satrec()
        try:
            omm.initialize(sat, {k: str(v) for k, v in fields.items()})
            e, p, _ = sat.sgp4(jd, fr)
        except Exception:   # noqa: BLE001 - an object the library can't initialise counts as failed
            e = -1
        if e:
            failed.add(r["satcat_id"])
            continue
        c, s = math.cos(g), math.sin(g)
        out[r["satcat_id"]] = (p[0] * c + p[1] * s, -p[0] * s + p[1] * c, p[2])
    return out, failed


def with_failing_objects(doc):
    """The sample plus element sets SGP4 must reject, so 'both sides fail on the same objects' is tested even though
    every sample object propagates: eccentricity >= 1 (error 1) and an orbit decayed below the surface (error 6)."""
    base = next(r for r in doc["records"] if r["object_type"] == "PAYLOAD" and r["mean_motion"] > 14)
    bad = [{**base, "satcat_id": 999_001, "eccentricity": 1.2},
           {**base, "satcat_id": 999_002, "mean_motion": 17.5, "eccentricity": 0.0, "bstar": 0.5,
            "mean_motion_dot": 0.5}]
    return {**doc, "records": doc["records"] + bad, "count": doc["count"] + len(bad)}


@pytest.mark.parametrize("offset_days", [0, 30])
def test_parity_with_python_sgp4(page, viewer_url, offset_days):
    """At the dataset's generation time and 30 days later, with two element sets that must fail on both sides."""
    doc = with_failing_objects(sample_records())
    page.context.route("**/data/objects.json", lambda route: route.fulfill(
        status=200, body=json.dumps(doc), headers={"Content-Type": "application/json"}))
    open_viewer(page, viewer_url)
    from datetime import datetime, timedelta
    when = (datetime.fromisoformat(doc["generated_at"].replace("Z", "+00:00")) + timedelta(days=offset_days))
    when = when.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    rows = page.evaluate("iso => window.sattrackViewer.snapshot(iso)", when)
    browser = {r[0]: r[1:] for r in rows}
    py, py_failed = python_positions(doc["records"], when)
    assert set(browser) == {r["satcat_id"] for r in doc["records"]}
    b_failed = {sid for sid, v in browser.items() if not all(x is not None and math.isfinite(x) for x in v)}
    assert b_failed == py_failed, f"browser-only failures {b_failed - py_failed}, python-only {py_failed - b_failed}"
    assert {999_001, 999_002} <= py_failed
    diffs = sorted((math.dist(browser[sid], q), sid) for sid, q in py.items())
    report(f"\nparity at {when}: {len(diffs)} objects, max {diffs[-1][0] * 1000:.2f} m (satcat {diffs[-1][1]}), "
          f"failed on both sides {len(py_failed)}")
    assert diffs[-1][0] <= PARITY_KM


# ---- performance budget (D-027), CI-checkable parts ---------------------------------------------------------------

def synthetic_catalogue(n_payload=19_742, n_rb=2_219, n_debris=10_179, n_unknown=512):
    """A full-size catalogue (the 21 Nov 2026 mix) from the sample's element sets, re-numbered: positions don't
    matter here, only the amount of work."""
    doc = sample_records()
    src = [r for r in doc["records"] if r["object_type"] == "PAYLOAD"]
    records, sid = [], 1
    for obj_type, n in (("PAYLOAD", n_payload), ("ROCKET BODY", n_rb), ("DEBRIS", n_debris), ("UNKNOWN", n_unknown)):
        for i in range(n):
            records.append({**src[i % len(src)], "satcat_id": sid, "object_type": obj_type})
            sid += 1
    doc.update(records=records, count=len(records))
    return json.dumps(doc).encode()


def heap_mb(page):
    """Live JS heap in MB (D-117): a full garbage collection first, so the reading is the memory the page keeps, not
    garbage the collector hasn't reached yet (without it the same code read 51 to 81 MB on CI)."""
    cdp = page.context.new_cdp_session(page)
    cdp.send("HeapProfiler.enable")
    cdp.send("HeapProfiler.collectGarbage")
    cdp.send("Performance.enable")
    metrics = {m["name"]: m["value"] for m in cdp.send("Performance.getMetrics")["metrics"]}
    cdp.detach()
    return metrics["JSHeapUsedSize"] / 1e6


def startup_profile(browser, url):
    """One first visit (a fresh browser context, nothing cached): each load phase in ms after the viewer started,
    the bytes received (as sent, compressed) before the first positions, the records the worker built before them,
    and the main thread's long tasks (> 50 ms) before them."""
    context = browser.new_context(viewport={"width": 1366, "height": 900})
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    context.add_init_script(LONG_TASKS)
    finished = []
    context.on("requestfinished", lambda req: finished.append(req))
    try:
        pg = context.new_page()
        open_viewer(pg, url)
        k = pg.evaluate("window.sattrackViewer.marks")
        first_epoch = pg.evaluate("performance.timeOrigin") + k["firstPositions"]
        received = 0
        for req in finished:
            t = req.timing
            if t["startTime"] + max(t["responseEnd"], 0) <= first_epoch:
                s = req.sizes()
                received += s["responseBodySize"] + s["responseHeadersSize"]
        tasks = [d for (st, d) in pg.evaluate("window.__longTasks || []") if st < k["firstPositions"]]
        return {
            "phases": {name: k[name] - k["start"] for name, _ in PHASES if name in k},
            "bytes": received,
            "built": pg.evaluate("window.sattrackViewer.builtBeforeReady"),
            "long_tasks": len(tasks),
            "longest_task": max(tasks, default=0),
        }
    finally:
        context.close()


def median_profile(profiles):
    """The phases of the visit with the median first positions (an odd number of visits), so the phases shown come
    from one real visit and stay in order, rather than per-phase medians taken from different visits."""
    ranked = sorted(profiles, key=lambda p: p["phases"]["firstPositions"])
    return dict(ranked[len(ranked) // 2]["phases"])


def frame_budget(page):
    """D-110: clear the viewer's timing series, wait for at least BUDGET_FRAMES drawn frames, and return the viewer's
    metrics plus the main thread's per-frame times over them: median (judged against the budget), slowest and mean
    (reported). The metrics and the series are read in one evaluate, so they cover the same frames."""
    page.evaluate("for (const k of ['frameMs', 'applyMs', 'workerMs']) window.sattrackViewer[k].length = 0")
    wait_until(page, f"() => window.sattrackViewer.applyMs.length >= {BUDGET_FRAMES}", BUDGET_FRAMES_TIMEOUT_S)
    got = page.evaluate("() => ({ m: window.sattrackViewer.metrics(), main: window.sattrackViewer.applyMs.slice() })")
    m, main = got["m"], got["main"]
    m.update(mainFrames=len(main), mainMsMedian=statistics.median(main), mainMsSlowest=max(main))
    return m


def job_summary(markdown):
    """The CI job summary (GITHUB_STEP_SUMMARY) when there is one, and the pytest warnings summary always."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(markdown + "\n\n")
    report("\n" + markdown)


def test_budget_full_catalogue(page, browser, budget_url):
    """D-027 budget and D-042's fixed start-up budgets, the parts CI can check without a GPU, with payloads (the
    default view) of a full-size catalogue served by the app (Brotli): bytes and records before the first positions,
    first positions under the ceiling (median of 3 first visits), main thread <= 5 ms a frame (the median of at least
    120 drawn frames, D-110; the slowest frame reported), heap <= 80 MB after a garbage collection (D-117). Then space junk mode (main thread checked the
    same way)."""
    profiles = [startup_profile(browser, budget_url) for _ in range(BUDGET_VISITS)]
    med = median_profile(profiles)
    m = open_viewer(page, budget_url)
    assert m["count"] == 32_652
    payloads = 19_742
    m = frame_budget(page)
    heap = heap_mb(page)
    mb = statistics.median(p["bytes"] for p in profiles) / 1e6
    built = profiles[0]["built"]
    long_tasks = statistics.median(p["long_tasks"] for p in profiles)
    longest = statistics.median(p["longest_task"] for p in profiles)
    rows = "\n".join(f"| {label} | {med[n]:,.0f} ms |" for n, label in PHASES if n in med)
    ok = lambda good: "ok" if good else "FAIL"  # noqa: E731
    job_summary(
        f"### Viewer start-up: fixed budgets (D-042)\n\n"
        f"Full-size catalogue (32,652 objects, payloads shown), median of {BUDGET_VISITS} first visits.\n\n"
        f"| Check | Value | Limit | |\n|---|---|---|---|\n"
        f"| Bytes before first positions | {mb:.2f} MB | {BYTES_BEFORE_FIRST_POSITIONS_MB} MB | "
        f"{ok(mb <= BYTES_BEFORE_FIRST_POSITIONS_MB)} |\n"
        f"| Records built before first positions | {built:,} | {payloads:,} (payloads only) | {ok(built == payloads)} |\n"
        f"| Heap after load (after garbage collection, D-117) | {heap:.1f} MB | {HEAP_MB} MB | {ok(heap <= HEAP_MB)} |\n"
        f"| Main thread per frame (median of {m['mainFrames']} frames, D-110) | {m['mainMsMedian']:.2f} ms | "
        f"{MAIN_MS_PER_FRAME} ms | {ok(m['mainMsMedian'] <= MAIN_MS_PER_FRAME)} |\n"
        f"| Main thread, slowest frame | {m['mainMsSlowest']:.2f} ms | reported only | |\n"
        f"| First positions (ceiling) | {med['firstPositions']:,.0f} ms | {FIRST_POSITIONS_CEILING_MS:,} ms | "
        f"{ok(med['firstPositions'] <= FIRST_POSITIONS_CEILING_MS)} |\n"
        f"| Long main-thread tasks before first positions | {long_tasks:.0f} (longest {longest:.0f} ms) | "
        f"reported only | |\n\n"
        f"| Phase (ms after the viewer started, the median visit) | |\n|---|---|\n{rows}")
    report(f"budget, payloads ({m['shown']:,} shown): main median {m['mainMsMedian']:.2f} ms/frame, slowest "
           f"{m['mainMsSlowest']:.2f} ms, mean {m['mainMsPerFrame']:.2f} ms over {m['mainFrames']} frames, worker "
           f"{m['workerMsPerPass']:.1f} ms/pass, step {m['step']} s, frame {m['frameMs']:.0f} ms (software WebGL)")
    assert m["frames"] >= BUDGET_FRAMES and m["mainFrames"] >= BUDGET_FRAMES
    assert m["mainMsMedian"] <= MAIN_MS_PER_FRAME
    assert mb <= BYTES_BEFORE_FIRST_POSITIONS_MB
    assert built == payloads, "the worker must build only the shown types' records before the first positions"
    assert med["firstPositions"] <= FIRST_POSITIONS_CEILING_MS
    assert heap <= HEAP_MB
    open_filters(page)
    page.get_by_label("Space junk mode").check()   # the panel's switch (3.3a): all types, Active + Inactive
    wait_until(page, "() => window.sattrackViewer.shownCount > 30000")
    m = frame_budget(page)
    report(f"budget, space junk mode ({m['shown']:,} shown): main median {m['mainMsMedian']:.2f} ms/frame, slowest "
           f"{m['mainMsSlowest']:.2f} ms, mean {m['mainMsPerFrame']:.2f} ms over {m['mainFrames']} frames, worker "
           f"{m['workerMsPerPass']:.1f} ms/pass, step {m['step']} s, heap {heap_mb(page):.1f} MB")
    assert m["frames"] >= BUDGET_FRAMES and m["mainFrames"] >= BUDGET_FRAMES
    assert m["mainMsMedian"] <= MAIN_MS_PER_FRAME
    assert page.errors == []


FILTER_MAIN_MS = 50   # the viewer's main-thread work per filter change (D-027: no viewer task over 50 ms)


def test_filter_change_cost(page, budget_url):
    """Roadmap 3.3b: what a filter change costs on a full-size catalogue. For each change: the time from the click to
    the spec reaching the viewer (Dash's round trip: the server builds the spec and the panel summary), then to the
    globe updated (the worker's mask and fresh positions for newly shown objects), the viewer's own main-thread part
    (limited), and the long main-thread tasks (> 50 ms) in the window, reported (Dash's and the renderer's work
    included). The search lists aren't rebuilt (Q8 S2), so a change no longer re-indexes them."""
    page.add_init_script(LONG_TASKS)
    open_viewer(page, budget_url)
    wait_until(page, "() => window.sattrackViewer.shownCount > 0")
    open_filters(page)
    page.wait_for_timeout(1500)
    steps = [
        ("Space junk mode on", lambda: page.get_by_label("Space junk mode").check()),
        ("Status: Active", lambda: page.locator("#status-filter-checkbox").get_by_text("Active", exact=True).click()),
        ("Orbit: LEO off", lambda: page.locator("#orbit-filter-checkbox").get_by_text("LEO", exact=True).click()),
        ("Clear all", lambda: page.locator("#filter-clear-all").click()),
    ]
    rows, worst_main = [], 0.0
    for label, act in steps:
        changes = page.evaluate("window.sattrackViewer.filterChanges")
        t0 = page.evaluate("performance.now()")
        act()
        wait_until(page, f"() => window.sattrackViewer.filterChanges > {changes}")
        received, applied, main_ms, matched = page.evaluate(
            "[window.sattrackViewer.filterReceivedAt, window.sattrackViewer.filterAppliedAt, "
            "window.sattrackViewer.filterMainMs.at(-1), "
            "Object.values(window.sattrackViewer.matchCounts).reduce((a, b) => a + b, 0)]")
        tasks = [d for (st, d) in page.evaluate("window.__longTasks") if t0 <= st <= applied]
        worst_main = max(worst_main, main_ms)
        rows.append(f"| {label} | {matched:,} | {received - t0:,.0f} ms | {applied - received:,.0f} ms | "
                    f"{main_ms:,.1f} ms | {len(tasks)} (longest {max(tasks, default=0):,.0f} ms) |")
    job_summary("### Filter change cost (roadmap 3.3b)\n\nFull-size catalogue (32,652 objects).\n\n"
                "| Change | Matched | Click to spec in the viewer | Then to globe updated | Viewer main thread | "
                "Long tasks (> 50 ms) |\n|---|---|---|---|---|---|\n" + "\n".join(rows)
                + f"\n\nLimit: viewer main thread <= {FILTER_MAIN_MS} ms per change; the rest is reported only.")
    assert worst_main <= FILTER_MAIN_MS
    assert objects_requests(page) == 1
    assert page.errors == []


def test_startup_against_baseline(browser, budget_url, baseline_url):
    """D-042, amended for issue #136: cold visits to this branch and the baseline (the target branch, same runner,
    same data), interleaved and alternating which goes first, compared phase by phase on each side's lower quartile
    (tests/e2e/startup_stats.py). A phase fails if it is over 20% and over 150 ms slower than the baseline. A round
    that flags a phase is confirmed by a second round before the test fails, the verdict coming from all the visits.
    Skipped, with a note in the summary, when CI provides no baseline."""
    if baseline_url is None:
        job_summary("### Viewer start-up: against the baseline (D-042)\n\nNo baseline with the viewer "
                    "(SATTRACK_BASELINE_DIR unset, or the target branch predates roadmap 3.2): fixed budgets only.")
        pytest.skip("no baseline with the viewer")
    profiles = {"branch": [], "baseline": []}

    def measure_round(n):
        start = len(profiles["branch"])
        for i in range(start, start + n):
            pair = [("branch", budget_url), ("baseline", baseline_url)]
            for who, url in (pair if i % 2 == 0 else pair[::-1]):
                profiles[who].append(startup_profile(browser, url))
        return ([p["phases"] for p in profiles["branch"][start:]],
                [p["phases"] for p in profiles["baseline"][start:]])

    rows, branch, baseline, flagged = decide(measure_round, PHASES)
    failed = failed_phases(rows)
    lines = []
    for name, label, b, p, bad in rows:
        lines.append(f"| {label} | {b:,.0f} ms ({spread([v[name] for v in baseline])}) | "
                     f"{p:,.0f} ms ({spread([v[name] for v in branch])}) | {(p - b) / b if b else 0:+.0%} | "
                     f"{'FAIL' if bad else 'ok'} |")
    bb = statistics.median(r["bytes"] for r in profiles["baseline"]) / 1e6
    pb = statistics.median(r["bytes"] for r in profiles["branch"]) / 1e6
    lines.append(f"| Bytes before first positions (median) | {bb:.2f} MB | {pb:.2f} MB | {(pb - bb) / bb:+.0%} | "
                 f"reported |")
    if flagged is None:
        confirmation = "No confirmation round needed."
    else:
        verdict = "Confirmed." if failed else "Not confirmed: a slow patch on the runner, not this branch."
        confirmation = (f"Round 1 flagged {', '.join(flagged)}, so a confirmation round ran; the table pools both "
                        f"rounds ({len(branch)} visits a side). {verdict}")
    first_positions = lambda side: ", ".join(f"{v['firstPositions']:,.0f}" for v in side)  # noqa: E731
    job_summary(
        f"### Viewer start-up: this branch against the baseline (D-042)\n\n"
        f"Same runner, same full-size catalogue, {STARTUP_VISITS} cold visits each, interleaved. Each phase compares "
        f"the two sides' lower quartile (the second fastest of 5 visits, the third of 10; fastest-slowest in "
        f"brackets). A phase fails when over {REGRESSION_LIMIT - 1:.0%} and over {REGRESSION_FLOOR_MS} ms slower. "
        f"{confirmation}\n\n"
        f"| Phase | Baseline | This branch | Change | |\n|---|---|---|---|---|\n" + "\n".join(lines) + "\n\n"
        f"First positions per visit (ms): baseline {first_positions(baseline)}; this branch "
        f"{first_positions(branch)}.")
    assert not failed, f"start-up slower than the baseline in: {', '.join(failed)}"


# ---- D-052: usable on a phone (owner, 27 Nov 2026) -----------------------------------------------------------------

def test_hover_label_names_the_object_under_the_pointer(page, viewer_url):
    """Pointing at a dot shows its name and details (pulled forward from roadmap 3.4), from the dataset's record."""
    open_viewer(page, viewer_url)
    records = {r["satcat_id"]: r for r in sample_records()["records"]}
    shown = page.evaluate("window.sattrackViewer.shownIds()")
    for satcat_id in shown:
        pos = page.evaluate(f"window.sattrackViewer.screenOf({satcat_id})")
        if not pos:
            continue
        page.evaluate(f"window.sattrackViewer.pointAt({pos['x']}, {pos['y']})")
        label = page.evaluate("window.sattrackViewer.label")
        if label and label["satcat_id"] == satcat_id:
            break
    else:
        raise AssertionError("no shown object could be pointed at")
    box = page.locator("#globe .sattrack-viewer-label")
    expect(box).to_be_visible()
    expect(box).to_contain_text(records[satcat_id]["object_name"])
    expect(box).to_contain_text(f"SATCAT {satcat_id}")
    page.mouse.move(5, 5)
    page.evaluate("window.sattrackViewer.pointAt(2, 2)")   # empty space: the label goes
    expect(box).to_be_hidden()
    assert page.errors == []


def test_idle_globe_draws_only_a_few_times_a_second(page, viewer_url):
    """Request-render mode (D-052): untouched, the globe draws when 0.25 s of simulation time has passed, not every
    frame; that is what keeps a phone free for the panel and filters."""
    open_viewer(page, viewer_url)
    page.wait_for_timeout(2000)
    before = page.evaluate("window.sattrackViewer.frameMs.length")
    page.wait_for_timeout(5000)
    per_second = (page.evaluate("window.sattrackViewer.frameMs.length") - before) / 5
    report(f"idle draws: {per_second:.1f} per second")
    assert 1 <= per_second <= 6
    assert page.errors == []


# Renderer strings as browsers report them (WEBGL_debug_renderer_info), and whether each is drawing in software
# (D-090, note of 15 Dec 2026). Hand-written from the strings each renderer reports, not from the viewer's pattern.
RENDERERS = [
    ("ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)", True),
    ("Google SwiftShader", True),
    ("ANGLE (Microsoft, Microsoft Basic Render Driver (0x0000008C) Direct3D11 vs_5_0 ps_5_0, D3D11)", True),
    ("Microsoft Basic Render Driver", True),
    ("ANGLE (Microsoft, WARP Direct3D11 vs_5_0 ps_5_0, D3D11)", True),
    ("llvmpipe (LLVM 15.0.7, 256 bits)", True),
    ("ANGLE (Mesa, llvmpipe (LLVM 17.0.6, 256 bits), OpenGL 4.5)", True),
    ("softpipe", True),
    ("ANGLE (Intel, Intel(R) UHD Graphics 620 (0x00005917) Direct3D11 vs_5_0 ps_5_0, D3D11)", False),
    ("ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 (0x00002503) Direct3D11 vs_5_0 ps_5_0, D3D11)", False),
    ("ANGLE (AMD, AMD Radeon RX 6800 XT (0x000073BF) Direct3D11 vs_5_0 ps_5_0, D3D11)", False),
    ("ANGLE (Apple, ANGLE Metal Renderer: Apple M1, Unspecified Version)", False),
    ("Apple GPU", False),
    ("Adreno (TM) 640", False),
    ("Mali-G78", False),
    ("Mesa Intel(R) Xe Graphics (TGL GT2)", False),
    ("WebKit WebGL", False),     # masked: no way to tell, so the full look
    ("", False),
    (None, False),
]
GPU_RENDERER = "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 (0x00002503) Direct3D11 vs_5_0 ps_5_0, D3D11)"
SOFTWARE_SCALE = 0.74   # sqrt(1000 x 630 / (1366 x 852)) = 0.736: main's canvas pixels on the look refresh's canvas
VIEWER_MODULE = """() => performance.getEntriesByType('resource').map((e) => e.name)
  .find((n) => /\\/static\\/viewer\\/viewer[^/]*\\.js(\\?|$)/.test(n))"""


def drawn_size(css, scale):
    """The canvas size Cesium draws for a CSS size (CesiumWidget: floor(css x resolutionScale x devicePixelRatio))."""
    return [math.floor(v * scale) for v in css]


def test_software_renderers_are_recognised(page, viewer_url):
    """softwareRenderer (static/viewer/viewer.js) on renderer strings from each kind of software drawing (SwiftShader,
    WARP, llvmpipe, softpipe) and from graphics cards (ANGLE on Intel, NVIDIA, AMD and Apple; phone GPUs; Mesa on a
    real GPU; a masked string)."""
    open_viewer(page, viewer_url)
    url = page.evaluate(VIEWER_MODULE)
    assert url, "viewer.js not among the page's resources"
    got = page.evaluate("async ([url, names]) => { const m = await import(url); return names.map((n) => m.softwareRenderer(n)); }",
                        [url, [r for r, _ in RENDERERS]])
    assert got == [want for _, want in RENDERERS]
    assert page.errors == []


def test_software_drawing_draws_fewer_pixels_and_no_sun_bloom(page, viewer_url):
    """Owner, 15 Dec 2026: "yes build it, detect WARP too". CI draws WebGL with SwiftShader, so the viewer draws 0.74 of
    each side of the canvas and turns the Sun's bloom off (D-090 note; D-027 budget)."""
    open_viewer(page, viewer_url)
    d = page.evaluate("window.sattrackViewer.drawing()")
    report(f"drawing: {d}")
    assert "SwiftShader" in d["renderer"]
    assert d["software"] is True
    assert d["resolutionScale"] == SOFTWARE_SCALE
    assert d["sunBloom"] is False
    assert d["canvas"] == drawn_size(d["css"], SOFTWARE_SCALE)
    assert page.errors == []


def test_a_graphics_card_keeps_the_full_look(browser, viewer_url):
    """With a graphics card's renderer string (the unmasked renderer reported as an NVIDIA card) nothing changes: the
    whole canvas is drawn and the Sun keeps its bloom, exactly as before the software-drawing settings."""
    context = browser.new_context(viewport={"width": 1366, "height": 900})
    context.route(re.compile(r"^(?!http://127\.0\.0\.1[:/]).*"), lambda route: route.abort())
    context.add_init_script("""(() => {
      const fake = %s;
      for (const C of [window.WebGLRenderingContext, window.WebGL2RenderingContext]) {
        if (!C) continue;
        const get = C.prototype.getParameter;
        C.prototype.getParameter = function (p) { return p === 0x9246 ? fake : get.call(this, p); };   // UNMASKED_RENDERER_WEBGL
      }
    })();""" % json.dumps(GPU_RENDERER))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        open_viewer(page, viewer_url)
        d = page.evaluate("window.sattrackViewer.drawing()")
        assert d["renderer"] == GPU_RENDERER
        assert d["software"] is False
        assert d["resolutionScale"] == 1
        assert d["sunBloom"] is True
        assert d["canvas"] == drawn_size(d["css"], 1)
        assert errors == []
    finally:
        context.close()


PHONE = {"viewport": {"width": 390, "height": 760}, "is_mobile": True, "has_touch": True, "device_scale_factor": 3}
PHONE_CPU = 4                     # CPU slowdown (Chrome DevTools throttling): a mid-range phone (D-027's 4x row)
PHONE_FILTER_S = 3.0              # click to dots updated, per filter change (5.7 s before D-052, 1.5 s after, locally)
PHONE_PANEL_S = 1.5               # Filters tapped to panel open (2.5 s before, 0.8 s after)
PHONE_BUSY = 0.6                  # share of the main thread in long tasks, 10-20 s after load (0.98 before, 0.32 after)


def test_phone_budget(browser, budget_url):
    """D-052: the tracker on a phone-sized page with the CPU slowed 4x and the full-size catalogue. Limits on the
    three things the owner found unusable: the main thread's load once started (it drew every frame), opening Filters
    (a server round trip) and a filter change (Dash re-reading ~40,000 dropdown options). Software WebGL on the CI
    runner draws on the CPU, so the limits leave room; each regression measured before D-052 is well past them."""
    context = browser.new_context(**PHONE)
    context.route(re.compile(r"^(?!http://127\.0\.0\.1[:/]).*"), lambda route: route.abort())
    page = context.new_page()
    try:
        page.add_init_script(LONG_TASKS)
        cdp = context.new_cdp_session(page)
        cdp.send("Emulation.setCPUThrottlingRate", {"rate": PHONE_CPU})
        open_viewer(page, budget_url)
        ready = page.evaluate("performance.now()")
        page.wait_for_timeout(10_000)
        t0 = page.evaluate("performance.now()")
        page.wait_for_timeout(10_000)
        t1 = page.evaluate("performance.now()")
        busy = sum(min(st + d, t1) - max(st, t0) for st, d in page.evaluate("window.__longTasks")
                   if st + d > t0 and st < t1) / (t1 - t0)
        start = time.time()
        open_pane(page, "filter")   # the rail's Filter opens the drawer (look refresh)
        expect(page.locator("#panel-pane-filter")).to_be_visible(timeout=30_000)
        panel_s = time.time() - start
        page.wait_for_timeout(1500)
        changes = page.evaluate("window.sattrackViewer.filterChanges")
        start = time.time()
        page.locator("#status-filter-checkbox").get_by_text("Inactive", exact=True).click()
        wait_until(page, f"() => window.sattrackViewer.filterChanges > {changes}")
        filter_s = time.time() - start
        first = page.evaluate("window.sattrackViewer.firstPositionsMs")
        ok = lambda good: "ok" if good else "FAIL"  # noqa: E731
        job_summary(
            f"### Phone budget (D-052)\n\n390x760 at 3x, CPU slowed {PHONE_CPU}x, full-size catalogue, software WebGL.\n\n"
            f"| Check | Value | Limit | |\n|---|---|---|---|\n"
            f"| Main thread in long tasks, 10-20 s after load | {busy:.0%} | {PHONE_BUSY:.0%} | {ok(busy <= PHONE_BUSY)} |\n"
            f"| Filters tapped to open | {panel_s:.2f} s | {PHONE_PANEL_S} s | {ok(panel_s <= PHONE_PANEL_S)} |\n"
            f"| Filter change, click to dots updated | {filter_s:.2f} s | {PHONE_FILTER_S} s | "
            f"{ok(filter_s <= PHONE_FILTER_S)} |\n"
            f"| First positions | {first:,.0f} ms (viewer start {ready:,.0f} ms after navigation) | reported | |")
        assert busy <= PHONE_BUSY
        assert panel_s <= PHONE_PANEL_S
        assert filter_s <= PHONE_FILTER_S
    finally:
        context.close()


def test_the_flat_map_fills_the_height_again_when_the_viewer_changes_size(browser, viewer_url):
    """Owner, 13 Dec 2026 (black bands above and below the flat map after going full screen on a phone): whenever the
    viewer changes size (full screen in or out, the phone turned round) the flat map is fitted again to fill the
    height, as when it opens. Zooming out to the whole world still works afterwards (owner, 6 Dec 2026)."""
    pg = browser.new_page(viewport={"width": 369, "height": 800}, is_mobile=True, has_touch=True)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    open_viewer(pg, viewer_url)
    pg.get_by_role("tab", name="Flat map").click()
    wait_until(pg, "() => window.sattrackViewer.sceneMode === '2d' && window.sattrackViewer.morphing === false")
    fill = """() => { const f = window.sattrackViewer.flatEdges; return f ? (f.top - f.bottom) / (2 * f.maxY) : null; }"""
    wait_until(pg, f"() => Math.abs(({fill})() - 1) < 0.01")                      # opens filling the height
    pg.locator("#sattrack-fullscreen").tap()
    wait_until(pg, "() => window.sattrackViewer.fullWindow === true")
    wait_until(pg, f"() => window.sattrackViewer.flatRefits >= 1 && Math.abs(({fill})() - 1) < 0.01")
    pg.locator("#sattrack-fullscreen").tap()
    wait_until(pg, "() => window.sattrackViewer.fullWindow === false")
    wait_until(pg, f"() => window.sattrackViewer.flatRefits >= 2 && Math.abs(({fill})() - 1) < 0.01")
    pg.set_viewport_size({"width": 800, "height": 369})                             # turned round
    wait_until(pg, f"() => window.sattrackViewer.flatRefits >= 3 && Math.abs(({fill})() - 1) < 0.01")
    pg.set_viewport_size({"width": 369, "height": 800})
    wait_until(pg, f"() => window.sattrackViewer.flatRefits >= 4")
    pg.mouse.move(180, 400)
    for _ in range(12):
        pg.mouse.wheel(0, 800)
        pg.wait_for_timeout(80)
    wait_until(pg, f"() => ({fill})() > 2")                                         # still zooms out past the height
    assert errors == [], errors
    pg.close()
