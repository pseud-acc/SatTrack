"""E2E: selecting one object on the globe (roadmap 3.4; D-018, D-019, D-023, D-024, D-054), with the sample objects
and object_detail datasets in headless Chromium.

- A click on a dot selects it: ring, name label and the panel (headline, "More details" sections with sources).
- The live height, speed and longitude come from the worker; checked against the Python sgp4 library and a
  geodetic conversion written here (independent code).
- Orbit and ground track toggles draw lines, Follow moves the camera with the object, x clears the selection.
- A shared link (#v=1&sat=...) opens with the object selected, even one the filters hide; Link and Cite copy text.
- A search pick selects and flies to the object (local experiment B).
- "Page" opens the object's own page (/satellite/<SATCAT number>, D-062).
- Every visible control in the panel does something (no dead controls).
"""
import gzip
import importlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from playwright.sync_api import expect

from tests.e2e.test_explore_reentries import LABELS_FIT, VALUES_WRAP_AT_SPACES

from tests.e2e.test_viewer import open_viewer, sample_records, settle, wait_until, check_security
from test_journeys import open_more as open_tools_more, open_pane   # open_more here is the card's More

REPO_ROOT = Path(__file__).resolve().parents[2]
DETAIL = REPO_ROOT / "tests" / "app_data" / "object_detail.json.gz"



def tabs_top(pg):
    """Where the phone's five tabs begin (D-121): the screen's bottom edge for the tracker's sheets."""
    return pg.evaluate("document.querySelector('.st-topbar .st-nav').getBoundingClientRect().top")

def detail_records():
    return {r["satcat_id"]: r for r in json.loads(gzip.decompress(DETAIL.read_bytes()))["records"]}


def click_a_shown_object(page, prefer=None):
    """Click the first shown object that is on screen (prefer: a satcat_id to try first). Returns its satcat_id."""
    ids = page.evaluate("window.sattrackViewer.shownIds()")
    if prefer in ids:
        ids.remove(prefer)
        ids.insert(0, prefer)
    box = page.locator("#globe canvas").first.bounding_box()
    for satcat_id in ids:
        pos = page.evaluate(f"window.sattrackViewer.screenOf({satcat_id})")
        if not pos or not (5 < pos["x"] < box["width"] - 5 and 5 < pos["y"] < box["height"] - 5):
            continue
        page.mouse.click(box["x"] + pos["x"], box["y"] + pos["y"])
        for _ in range(6):   # up to 300 ms for the selection, as the fixed wait was, returning as soon as it is there
            page.wait_for_timeout(50)
            sel = page.evaluate("window.sattrackViewer.selection")
            if sel:
                return sel["satcat_id"]
    raise AssertionError("no shown object could be clicked")


def wait_detail(page):
    wait_until(page, "() => window.sattrackViewer.selection && window.sattrackViewer.selection.detail")


def open_more(page):
    """Card A (owner's pick, 13 Dec 2026): Only this, Link, Cite, Page and Passes over me sit in the list the card's
    More cell opens. Opens it unless it is open already (More toggles)."""
    if page.locator("#sattrack-select-later").is_hidden():
        page.locator("#sattrack-select-more").click()
    expect(page.locator("#sattrack-select-later")).to_be_visible()


def test_click_selects_and_the_panel_shows_the_headline_and_sources(page, viewer_url):
    open_viewer(page, viewer_url)
    records = {r["satcat_id"]: r for r in sample_records()["records"]}
    details = detail_records()
    satcat_id = click_a_shown_object(page)
    wait_detail(page)
    rec, det = records[satcat_id], details[satcat_id]
    panel = page.locator("#sattrack-select")
    expect(panel).to_be_visible()
    expect(panel.locator(".sattrack-select-name")).to_have_text(rec["object_name"])
    # the one-line description (owner's C2): status and kind, GCAT's first mission category as written, who runs it
    kind = {"PAYLOAD": "satellite", "ROCKET BODY": "Rocket body", "DEBRIS": "Debris"}[rec["object_type"]]
    expect(panel.locator(".sattrack-select-desc")).to_contain_text(kind)
    if rec["object_type"] == "PAYLOAD":
        expect(panel.locator(".sattrack-select-desc")).to_contain_text(rec["operational_status"])
        if rec["mission_category_labels"]:
            expect(panel.locator(".sattrack-select-desc")).to_contain_text(rec["mission_category_labels"][0])
    if det["owner_org_names"]:
        expect(panel.locator(".sattrack-select-facts")).to_contain_text(det["owner_org_names"][0])
    # The sections open on their own, each with its source line; the browser remembers which are open
    sections = page.evaluate("window.sattrackViewer.selectionSections")
    assert {"Identity", "Orbit"} <= set(sections)
    orbit = panel.locator("#sattrack-select-sec-orbit")
    expect(orbit.locator("dl")).to_be_hidden()
    orbit.locator("summary").click()
    expect(orbit).to_contain_text("USSPACECOM via Space-Track.org")
    panel.locator("#sattrack-select-sec-identity summary").click()
    expect(panel.locator("#sattrack-select-sec-identity")).to_contain_text(f"{satcat_id}")
    if det["gcat_updated_at"]:
        expect(panel.locator("#sattrack-select-sec-identity")).to_contain_text("GCAT (J. McDowell")
    # the browser records a section's toggle a moment after the click
    wait_until(page, "() => (JSON.parse(localStorage.getItem('sattrack-open-sections')) || []).length === 2")
    assert set(page.evaluate("JSON.parse(localStorage.getItem('sattrack-open-sections'))")) == {"Orbit", "Identity"}
    page.evaluate("window.sattrackViewer.clearSelection()")
    page.evaluate(f"window.sattrackViewer.selectSatcat({satcat_id})")
    expect(panel.locator("#sattrack-select-sec-orbit")).to_have_attribute("open", "")   # remembered
    # the hash carries the selection (D-024)
    assert page.evaluate("location.hash") == f"#v=1&sat={satcat_id}"
    # the ring and label sit on the dot
    assert page.evaluate("window.sattrackViewer.selection.satcat_id") == satcat_id
    assert page.errors == []
    check_security(page)


def card_names_the_operator_as_the_explore_pages_do(page):
    """D-061: the Operator line and the one-line description use the grouped operator name, the one the Explore pages
    count by; the Owner line keeps GCAT's own name for the organisation. Run on the tracker as it opens, by
    test_the_orbit_section_names_the_shape_only_when_it_applies (a load of its own until 31 Dec 2026)."""
    records = {r["satcat_id"]: r for r in sample_records()["records"]}
    regrouped = [d for d in detail_records().values()
                 if d["operator_group_name"] and d["operator_group_name"] != d["operator_name"]
                 and d["operator_group_name"] not in " ".join(d["owner_org_names"])
                 and d.get("current_operator_group_name") in (None, d["operator_group_name"])   # not sold or handed on
                 and records[d["satcat_id"]]["object_type"] == "PAYLOAD"]
    assert regrouped, "the sample has no payload whose grouped operator name differs from GCAT's own"
    det = regrouped[0]
    page.evaluate(f"window.sattrackViewer.selectSatcat({det['satcat_id']})")
    wait_until(page, "() => { const s = window.sattrackViewer.selection; return s && s.satcat_id === %d && s.detail; }"
               % det["satcat_id"])
    panel = page.locator("#sattrack-select")
    expect(panel.locator(".sattrack-select-desc")).to_contain_text(det["operator_group_name"])
    expect(panel.locator(".sattrack-select-facts")).to_contain_text(det["owner_org_names"][0])   # Owner: GCAT's own name
    # card A: the Operator line is in Organisations (the default card shows four rows)
    orgs = panel.locator("#sattrack-select-sec-organisations")
    if orgs.get_attribute("open") is None:
        orgs.locator("summary").click()
    expect(orgs.locator("dl")).to_contain_text(det["operator_group_name"])   # Operator: grouped
    expect(orgs.locator("dl")).not_to_contain_text("Launched by")              # same operator today: no second line


def changed_hands():
    """The sample's payload that changed hands (today's operator differs from the one at launch) with the longest two
    names together: the worst case for the card's Operator line."""
    records = {r["satcat_id"]: r for r in sample_records()["records"]}
    moved = [d for d in detail_records().values()
             if d.get("current_operator_group_name") and d["operator_group_name"]
             and d["current_operator_group_name"] != d["operator_group_name"]
             and records[d["satcat_id"]]["object_type"] == "PAYLOAD"]
    assert moved, "the sample has satellites that changed hands"
    return max(moved, key=lambda d: (len(d["current_operator_group_name"]) + len(d["operator_group_name"]), -d["satcat_id"]))


# What the Operator line shows, its pieces' boxes and whether anything runs out of the card
OPERATOR_LINE = """() => { const c = document.getElementById('sattrack-select').getBoundingClientRect();
  const dt = [...document.querySelectorAll('#sattrack-select-sec-organisations dt')].find(e => e.textContent === 'Operator');
  if (!dt) return null; const dd = dt.nextElementSibling, below = dd.querySelector('.sattrack-select-below');
  const r = dd.getBoundingClientRect(), b = below && below.getBoundingClientRect();
  const first = document.createRange(); first.setStart(dd.firstChild, 0); first.setEnd(dd.firstChild, 1);
  return { text: dd.textContent, below: below && below.textContent.trim(), firstTop: first.getBoundingClientRect().top,
           belowTop: b && b.top, inCard: r.left >= c.left - 0.5 && r.right <= c.right + 0.5,
           fits: dd.scrollWidth <= dd.clientWidth + 1 && (!below || below.scrollWidth <= below.clientWidth + 1) }; }"""


# Sizes (31 Dec 2026, D-145): one for each class of the card's layout. 1440, 1366 and 1280 were one class (all over
# 1100 px, and over the 1270 px where the drawer and the card show together; the card is 400 px wide): 1366 stays. 390
# and 360 were one class (the phone's sheet, to 576 px): 360, the narrower, stays.
@pytest.mark.parametrize("width,height", [(1366, 768), (1024, 768), (768, 1024), (360, 800)])
def test_a_satellite_that_changed_hands_shows_todays_operator_then_who_launched_it(browser, viewer_url, width, height):
    """Owner, 24 Dec 2026: the details card shows today's operator, with "Launched by X" on its own line underneath
    only when it differs, in the line under the name too, at a laptop, a small laptop, a tablet and a 360 px phone
    with the longest names in the sample: nothing runs out of the card and values wrap only between words."""
    det = changed_hands()
    today, launch = det["current_operator_group_name"], det["operator_group_name"]
    touch = width < 600
    pg = browser.new_page(viewport={"width": width, "height": height}, is_mobile=touch, has_touch=touch)
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    try:
        open_viewer(pg, viewer_url)
        pg.evaluate(f"window.sattrackViewer.selectSatcat({det['satcat_id']}, {{fly: false}})")
        wait_detail(pg)
        if touch and pg.locator("#sattrack-select-expand").is_visible():
            pg.locator("#sattrack-select-expand").click()
        expect(pg.locator("#sattrack-select .sattrack-select-desc")).to_contain_text(today)
        pg.evaluate("document.querySelectorAll('#sattrack-select details').forEach(d => d.open = true)")
        line = pg.evaluate(OPERATOR_LINE)
        assert line and line["text"].startswith(today) and line["below"] == f"Launched by {launch}", line
        assert line["belowTop"] > line["firstTop"] + 2, line          # on its own line, under today's operator
        assert line["inCard"] and line["fits"], line
        bad = pg.evaluate(VALUES_WRAP_AT_SPACES, "#sattrack-select dd")
        assert bad == [], bad
        assert pg.errors == []
    finally:
        pg.close()


def geodetic(x, y, z):
    """WGS84 latitude, longitude (degrees) and height (km) from Earth-fixed km: Bowring's iteration, written here."""
    a, f = 6378.137, 1 / 298.257223563
    e2 = f * (2 - f)
    lon = math.degrees(math.atan2(y, x))
    p = math.hypot(x, y)
    lat = math.atan2(z, p * (1 - e2))
    for _ in range(10):
        n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        h = p / math.cos(lat) - n
        lat = math.atan2(z, p * (1 - e2 * n / (n + h)))
    n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    return math.degrees(lat), lon, p / math.cos(lat) - n


def python_state(record, iso):
    from sgp4 import omm
    from sgp4.api import Satrec, jday
    t = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc)
    jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6)
    fields = {k.upper(): record[k] for k in ("object_name", "object_id", "epoch", "mean_motion", "eccentricity",
                                              "inclination", "ra_of_asc_node", "arg_of_pericenter", "mean_anomaly",
                                              "ephemeris_type", "classification_type", "element_set_no",
                                              "rev_at_epoch", "bstar", "mean_motion_dot", "mean_motion_ddot")}
    fields["NORAD_CAT_ID"] = record["satcat_id"]
    sat = Satrec()
    omm.initialize(sat, {k: str(v) for k, v in fields.items()})
    e, p, v = sat.sgp4(jd, fr)
    assert e == 0
    # GMST (IAU 1982), the rotation satellite.js and sgp4 both use, written out here
    tut1 = (jd + fr - 2451545.0) / 36525.0
    g = (-6.2e-6 * tut1 ** 3 + 0.093104 * tut1 ** 2 + (876600.0 * 3600 + 8640184.812866) * tut1 + 67310.54841)
    g = math.radians((g % 86400) / 240.0)
    c, s = math.cos(g), math.sin(g)
    lat, lon, h = geodetic(p[0] * c + p[1] * s, -p[0] * s + p[1] * c, p[2])
    return {"lat": lat, "lon": lon, "heightKm": h, "speedKms": math.sqrt(sum(x * x for x in v))}


def test_live_height_speed_and_longitude_match_python_sgp4(page, viewer_url):
    """The panel's live values: the worker's state against sgp4 + a geodetic conversion written here, for a LEO and a
    GEO object of the sample."""
    open_viewer(page, viewer_url)
    doc = sample_records()
    when = doc["generated_at"].replace("+00:00", "Z")
    when = datetime.fromisoformat(when.replace("Z", "+00:00")).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    picks = [next(r for r in doc["records"] if r["orbit_class"] == k and r["object_type"] == "PAYLOAD")
             for k in ("LEO", "GEO")]
    for rec in picks:
        got = page.evaluate("([id, iso]) => window.sattrackViewer.stateAt(id, iso)", [rec["satcat_id"], when])
        want = python_state(rec, when)
        assert abs(got["heightKm"] - want["heightKm"]) < 0.1, (rec["satcat_id"], got, want)
        assert abs(got["speedKms"] - want["speedKms"]) < 1e-4
        assert abs(((got["lon"] - want["lon"] + 180) % 360) - 180) < 0.01
        assert abs(got["lat"] - want["lat"]) < 0.01
    if picks[1]["orbit_class"] == "GEO":   # the geostationary object's panel says where it sits
        page.evaluate(f"window.sattrackViewer.selectSatcat({picks[1]['satcat_id']})")
        wait_until(page, "() => window.sattrackViewer.selection && window.sattrackViewer.selection.live")
        orbit = page.locator("#sattrack-select-sec-orbit")   # card A: under Orbit, with the speed
        if orbit.get_attribute("open") is None:
            orbit.locator("summary").click()
        expect(orbit.locator("dl")).to_contain_text("Over")
    assert page.errors == []


def test_toggles_draw_the_orbit_and_ground_track_and_follow_moves_the_camera(page, viewer_url):
    open_viewer(page, viewer_url)
    click_a_shown_object(page)
    page.locator("#sattrack-select-orbit").click()
    wait_until(page, "() => (window.sattrackViewer.selectionLines || []).some(l => l.kind === 'orbit' && l.points > 100)")
    page.locator("#sattrack-select-ground").click()
    wait_until(page, "() => (window.sattrackViewer.selectionLines || []).length === 2")
    expect(page.locator("#sattrack-select-orbit")).to_have_attribute("aria-pressed", "true")
    page.locator("#sattrack-select-orbit").click()
    page.locator("#sattrack-select-ground").click()
    wait_until(page, "() => (window.sattrackViewer.selectionLines || []).length === 0")
    page.locator("#sattrack-select-follow").click()
    assert page.evaluate("window.sattrackViewer.selection.toggles.follow") is True
    page.locator("#sattrack-select-follow").click()
    assert page.evaluate("window.sattrackViewer.selection.toggles.follow") is False
    page.locator("#sattrack-select-close").click()
    expect(page.locator("#sattrack-select")).to_be_hidden()
    assert page.evaluate("window.sattrackViewer.selection") is None and page.evaluate("location.hash") == ""
    assert page.errors == []


def test_a_shared_link_opens_with_the_object_selected_even_when_filtered_out(page, viewer_url):
    """D-024's hash, version and satellite only: a debris object (hidden by the opening filters) is pinned and shown."""
    records = sample_records()["records"]
    hidden = next(r for r in records if r["object_type"] == "DEBRIS")
    page.goto(viewer_url + f"/sat_visualisation#v=1&sat={hidden['satcat_id']}", wait_until="domcontentloaded")
    wait_until(page, "() => window.sattrackViewer && window.sattrackViewer.ready")
    wait_until(page, f"() => window.sattrackViewer.selection && window.sattrackViewer.selection.satcat_id === {hidden['satcat_id']}")
    wait_until(page, f"() => window.sattrackViewer.shownIds().includes({hidden['satcat_id']})")
    expect(page.locator("#sattrack-select .sattrack-select-name")).to_have_text(hidden["object_name"])
    assert page.errors == []


# Each bad link is built around a satellite that is in the sample ({s}), so a parser that wrongly accepted it (a lax
# Number() or parseInt, a missing length or version check) would select that satellite and fail the test; links naming
# no sample object could not tell (23 Dec 2026). "#v=1&sat={s}" itself opens with it selected (the shared-link test).
BAD_LINKS = ["#v=2&sat={s}", "#v=1&sat=abc", "#v=1&sat={s}abc", "#v=1&sat=0", "#v=1&sat=0{s}",
             "#v=1&sat={s40}", "#v=1&sat={s}<img src=x>", "#v=1&sat=<img src=x>"]
SELECTION_MODULE = """() => performance.getEntriesByType('resource').map((e) => e.name)
  .find((n) => /\\/static\\/viewer\\/selection[^/]*\\.js(\\?|$)/.test(n))"""
# The address's hash changed as a visitor's browser changes it (a link followed on the open page): resolves once the
# page's own hashchange handler has run
SET_HASH = """(hash) => new Promise((done, fail) => {
  addEventListener('hashchange', () => setTimeout(done, 0), { once: true });
  setTimeout(() => fail(new Error('the hash did not change: ' + hash)), 5000);
  location.hash = hash; })"""


def test_a_bad_link_is_ignored(page, viewer_url, subtests):
    """One load for the eight bad links (31 Dec 2026, D-145; it was a load each, with a fixed 500 ms wait). The page
    reads a link in one place, the selection's fromHash() (static/viewer/selection.js), on opening and whenever the
    address's hash changes, and that calls parseHash(). So on one open tracker: a good link arriving as the hash
    selects its satellite (which shows this route can select, and how long it takes); then each bad link arrives the
    same way and nothing is selected, and parseHash() itself, the page's own copy of the module, refuses each one and
    accepts the good one. That a good link selects on opening is the shared-link test above."""
    s = str(sample_records()["records"][0]["satcat_id"])
    bad = [h.format(s=s, s40=s.rjust(40, "0")) for h in BAD_LINKS]   # 40 digits that Number() would read as the sample id
    good = f"#v=1&sat={s}"
    open_viewer(page, viewer_url)
    assert page.evaluate("window.sattrackViewer.selection") is None
    started = time.time()
    page.evaluate(SET_HASH, good)
    wait_until(page, f"() => window.sattrackViewer.selection && window.sattrackViewer.selection.satcat_id === {s}")
    took_ms = (time.time() - started) * 1000
    page.locator("#sattrack-select-close").click()
    wait_until(page, "() => window.sattrackViewer.selection === null")
    for link in bad:
        with subtests.test(link=link, how="arriving as the address's hash"):
            page.evaluate(SET_HASH, link)
            assert page.evaluate("window.sattrackViewer.selection") is None, f"{link} selected a satellite"
    # a selection takes a moment (the worker is asked for the record): several times as long as the good link took,
    # and never less than the 500 ms each bad link was given before. A wait that measures time on purpose.
    page.wait_for_timeout(max(500, min(3 * took_ms, 3000)))
    assert page.evaluate("window.sattrackViewer.selection") is None, "a bad link selected a satellite"
    module = page.evaluate(SELECTION_MODULE)
    assert module, "the page loaded static/viewer/selection.js"
    parsed = page.evaluate("async ([url, links]) => { const m = await import(url); return links.map((l) => m.parseHash(l)); }",
                           [module, bad + [good]])
    for link, got in zip(bad, parsed):
        with subtests.test(link=link, how="parseHash"):
            assert got is None, f"parseHash accepted {link}: {got}"
    assert parsed[-1] == {"satcatId": int(s)}, parsed[-1]
    assert page.errors == []


def test_link_and_cite_copy_text(page, viewer_url):
    """Link and Cite copy their text, and the link the card copies works when followed: its path and hash, opened on
    this server, show the tracker with the same object selected. (Until 29 Nov 2026 the link was the site root, which
    shows the home page. The follow-through was test_a_copied_link_opens_the_tracker_with_that_object_selected, on a
    load, click and copy of its own, until 31 Dec 2026.)"""
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    open_viewer(page, viewer_url)
    satcat_id = click_a_shown_object(page)
    wait_detail(page)
    open_more(page)
    page.locator("#sattrack-select-link").click()
    wait_until(page, "() => window.sattrackViewer.copied && window.sattrackViewer.copied.key === 'link'")
    copied = page.evaluate("window.sattrackViewer.copied")
    assert copied["ok"] and copied["text"] == f"https://www.sattrackapp.com/sat_visualisation#v=1&sat={satcat_id}"
    link = copied["text"]
    page.locator("#sattrack-select-cite").click()
    wait_until(page, "() => window.sattrackViewer.copied.key === 'cite'")
    cite = page.evaluate("window.sattrackViewer.copied")
    assert cite["ok"] and f"SATCAT {satcat_id}" in cite["text"] and "USSPACECOM via Space-Track.org" in cite["text"]
    assert cite["text"].endswith(f": https://www.sattrackapp.com/sat_visualisation#v=1&sat={satcat_id}")
    # the copied link, followed in a second tab, so the first is not navigated away from while the globe is still
    # loading its imagery
    assert link.startswith("https://www.sattrackapp.com/"), link
    other = page.context.new_page()
    other.goto(viewer_url + link[len("https://www.sattrackapp.com"):], wait_until="domcontentloaded")
    wait_until(other, "() => window.sattrackViewer && window.sattrackViewer.ready")
    wait_until(other, f"() => window.sattrackViewer.selection && window.sattrackViewer.selection.satcat_id === {satcat_id}")
    expect(other.locator("#sattrack-select")).to_be_visible()
    other.close()
    assert page.errors == []


def test_an_old_link_to_the_home_page_is_forwarded_to_the_tracker(page, viewer_url):
    """Links copied before the fix point at the home page; they are forwarded so they still open the object. A hash
    that is not a share link leaves the home page alone."""
    records = sample_records()["records"]
    satcat_id = next(r for r in records if r["object_type"] == "PAYLOAD")["satcat_id"]
    # not a share link: the home page stays (checked first, so nothing is navigated away from mid-load)
    page.goto(viewer_url + "/#v=1&sat=abc", wait_until="domcontentloaded")
    expect(page.locator("#home-title")).to_be_visible(timeout=60000)
    assert page.url.endswith("/#v=1&sat=abc")
    page.goto("about:blank")
    page.goto(viewer_url + f"/#v=1&sat={satcat_id}", wait_until="domcontentloaded")
    page.wait_for_url(f"**/sat_visualisation#v=1&sat={satcat_id}", timeout=60000)
    wait_until(page, "() => window.sattrackViewer && window.sattrackViewer.ready")
    wait_until(page, f"() => window.sattrackViewer.selection && window.sattrackViewer.selection.satcat_id === {satcat_id}")
    # Being forwarded cuts the home page's own loading short: conftest.watch_requests skips those cancellations;
    # anything else (a script error, a blocked request) still fails the test
    assert page.errors == []


def test_a_search_pick_selects_and_flies_to_the_object_without_changing_the_filters(page, viewer_url):
    """On the globe a pick selects and flies (owner, 28 Nov 2026), and the filters stay as they were: no chip, no
    filter change."""
    open_viewer(page, viewer_url)
    changes = page.evaluate("window.sattrackViewer.filterChanges")
    shown = page.evaluate("window.sattrackViewer.shownCount")
    open_pane(page, "find")   # the search is the panel's Find tab (D-072)
    page.locator("#sat-search-input").click()
    first = page.locator(".st-search-row").first
    first.wait_for()
    name = first.locator(".st-search-name").inner_text()
    first.click()
    wait_until(page, "() => !!window.sattrackViewer.selection")
    expect(page.locator("#sattrack-select .sattrack-select-name")).to_have_text(name)
    page.wait_for_timeout(1000)
    assert page.evaluate("window.sattrackViewer.filterChanges") == changes
    assert page.evaluate("window.sattrackViewer.shownCount") == shown
    expect(page.locator("#chip-satcatid")).to_be_hidden()
    assert page.errors == []


def test_the_search_list_follows_the_filters_and_typing_finds_the_rest(page, viewer_url):
    """Owner's option 3: browsing lists what the globe shows; typing finds everything, the hidden objects under a
    divider. The expected sets come from the globe's matched ids and the sample's records."""
    open_viewer(page, viewer_url)
    records = sample_records()["records"]
    matched = set(page.evaluate("[...window.sattrackViewer.matchedIds()]"))
    open_pane(page, "find")   # the search is the panel's Find tab (D-072)
    page.locator("#sat-search-input").click()
    page.locator(".st-search-row").first.wait_for()
    expect(page.locator(".st-search-status")).to_contain_text(f"{len(matched):,} on the globe")
    rows = page.locator(".st-search-row")
    assert all(int(rows.nth(i).get_attribute("data-id")) in matched for i in range(min(20, rows.count())))
    debris = [r for r in records if r["object_type"] == "DEBRIS"]
    word = debris[0]["object_name"].split()[0]
    page.locator("#sat-search-input").fill(word)
    expect(page.locator(".st-search-divider")).to_contain_text("Hidden by your filters")
    after = page.locator(".st-search-divider ~ .st-search-row")
    assert after.count() > 0 and all(int(after.nth(i).get_attribute("data-id")) not in matched
                                     for i in range(min(20, after.count())))
    assert page.errors == []


def test_browsing_shows_groups_and_jumps_to_debris(page, viewer_url):
    """Owner's option A: headings with counts in the list's order, and links that jump to each group."""
    open_viewer(page, viewer_url)
    open_pane(page, "filter")                         # the rail opens the filters (look refresh)
    page.locator(".st-junk-switch input").click()                     # payloads, rocket bodies and debris
    wait_until(page, "() => window.sattrackViewer.filterChanges > 0")
    matched = set(page.evaluate("[...window.sattrackViewer.matchedIds()]"))
    records = {r["satcat_id"]: r for r in sample_records()["records"]}
    n_debris = sum(1 for i in matched if records[i]["object_type"] == "DEBRIS" and records[i]["flag_space_station"] != 1)
    open_pane(page, "find")   # the search is the panel's Find tab (D-072)
    page.locator("#sat-search-input").click()
    jump = page.locator(".st-search-jump-link", has_text="Debris")
    expect(jump).to_have_text(f"Debris {n_debris:,}")
    links = page.locator(".st-search-jump-link")
    on = lambda: [l.get_attribute("data-group") for l in links.all() if "is-on" in (l.get_attribute("class") or "")]
    assert on() == [links.first.get_attribute("data-group")]   # the group in view: the first, to start with
    jump.click()
    expect(page.locator(".st-search-top")).to_be_visible()
    expect(page.locator(".st-search-heading").first).to_have_text(f"Debris · {n_debris:,}")
    assert records[int(page.locator(".st-search-row").first.get_attribute("data-id"))]["object_type"] == "DEBRIS"
    # like the Passes card buttons (owner, 7 Dec 2026, option A): the tapped group is "on", ringed in the accent
    # colour, not filled; the count sits on the right in a quieter colour
    assert on() == ["Debris"] and jump.get_attribute("aria-current") == "true"
    style = lambda l: l.evaluate("""e => { const s = getComputedStyle(e), c = getComputedStyle(e.querySelector('.st-search-jump-count'));
      return [s.backgroundColor, s.borderTopColor, s.boxShadow, s.borderRadius, s.fontWeight, s.justifyContent, c.fontWeight]; }""")
    tok = lambda name: page.evaluate(f"getComputedStyle(document.documentElement).getPropertyValue('{name}').trim()")
    rgb = lambda hexa: "rgb({}, {}, {})".format(*(int(hexa[i:i + 2], 16) for i in (1, 3, 5)))
    bg, border, ring, radius, weight, justify, count_weight = style(jump)
    assert border == rgb(tok("--st-accent")) and "inset" in ring   # (its background is the hover colour under the mouse)
    assert float(radius.rstrip("px")) < 14 and weight == "600" and justify == "space-between" and count_weight == "400"
    off = links.first
    bg, border, ring, *_ = style(off)
    assert bg == rgb(tok("--st-raised")) and border != rgb(tok("--st-accent")) and ring == "none"
    assert off.get_attribute("aria-current") is None
    page.locator(".st-search-top").click()
    expect(page.locator(".st-search-top")).to_have_count(0)
    assert on() == [links.first.get_attribute("data-group")]
    assert page.errors == []


def test_minimise_keeps_the_selection_and_the_pill_brings_it_back(page, viewer_url):
    open_viewer(page, viewer_url)
    satcat_id = click_a_shown_object(page)
    page.locator("#sattrack-select-minimise").click()
    expect(page.locator("#sattrack-select")).to_be_hidden()
    pill = page.locator("#sattrack-select-pill")
    expect(pill).to_be_visible()
    assert page.evaluate("window.sattrackViewer.selection.satcat_id") == satcat_id   # still selected
    assert page.evaluate("location.hash") == f"#v=1&sat={satcat_id}"
    pill.click()
    expect(page.locator("#sattrack-select")).to_be_visible()
    expect(pill).to_be_hidden()
    assert page.errors == []


# test_orbit_names_match_the_filter_panel_and_the_contract (a file check, no browser) is in tests/app/test_orbit_classes.py
# since 14 Dec 2026.


def test_the_orbit_section_names_the_shape_only_when_it_applies(page, viewer_url, subtests):
    """D-067 (owner, 30 Nov 2026: "Show only when it applies"): a highly elliptical object's Orbit section has a Shape
    line; a near-circular one has none. Highly elliptical: eccentricity 0.50 or more (GCAT), worked out here.

    The card's other wording check shares the load (31 Dec 2026, D-145), reported on its own: the card names the
    operator as the Explore pages do (card_names_the_operator_as_the_explore_pages_do, D-061)."""
    open_viewer(page, viewer_url)
    shown = set(page.evaluate("window.sattrackViewer.shownIds()"))
    records = [r for r in sample_records()["records"] if r["satcat_id"] in shown]
    for rec, shape in ((next(r for r in records if r["eccentricity"] >= 0.50), True),
                       (next(r for r in records if r["eccentricity"] < 0.01), False)):
        with subtests.test(card="the Orbit section's Shape line", highly_elliptical=shape):
            page.evaluate(f"window.sattrackViewer.selectSatcat({rec['satcat_id']})")
            wait_until(page, f"() => window.sattrackViewer.selection && window.sattrackViewer.selection.satcat_id === {rec['satcat_id']}")
            orbit = page.locator("#sattrack-select-sec-orbit")
            expect(orbit).to_contain_text(rec["orbit_class"])
            if shape:
                expect(orbit).to_contain_text("Highly elliptical")
            else:
                expect(orbit).not_to_contain_text("Highly elliptical")
    with subtests.test(card="the operator, named as the Explore pages do"):
        card_names_the_operator_as_the_explore_pages_do(page)
    assert page.errors == []


def phone(browser):
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    pg = context.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    return context, pg


def drag(pg, dy):
    box = pg.locator("#sattrack-select .sattrack-select-handle").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    pg.mouse.move(x, y)
    pg.mouse.down()
    for k in range(1, 6):
        pg.mouse.move(x, y + dy * k / 5)
    pg.mouse.up()
    pg.wait_for_timeout(300)


def test_on_phones_a_small_card_that_expands_drags_and_keeps_its_top_in_view(browser, viewer_url):
    """Owner, 28 Nov 2026: a small card at the bottom (name, status, height, orbit type, speed) so the globe stays
    visible; More expands it; dragging the bar steps it up or down to the pill; the top (bar, name, - and x) stays in
    view while the details scroll."""
    context, pg = phone(browser)
    try:
        open_viewer(pg, viewer_url)
        shown = set(pg.evaluate("window.sattrackViewer.shownIds()"))
        rec = next(r for r in sample_records()["records"] if r["satcat_id"] in shown and r["orbit_class"] == "LEO")
        pg.evaluate(f"window.sattrackViewer.selectSatcat({rec['satcat_id']})")
        wait_until(pg, "() => window.sattrackViewer.selection && window.sattrackViewer.selection.live")
        panel = pg.locator("#sattrack-select")
        globe, box = pg.locator("#globe").bounding_box(), panel.bounding_box()
        # a sheet at the bottom of the screen, on the tabs (D-121), the full width (look refresh: it lies over the time bar while open;
        # the pill gives the bar back, tests/e2e/test_timebar.py)
        assert box["width"] >= globe["width"] - 2 and abs(box["y"] + box["height"] - tabs_top(pg)) <= 1
        assert box["height"] < globe["height"] * 0.3                    # small: the globe stays visible
        expect(pg.locator(".sattrack-select-peek-live")).to_contain_text(" km · LEO · ")
        expect(pg.locator(".sattrack-select-facts")).to_be_hidden()
        pg.locator("#sattrack-select-expand").tap()
        expect(pg.locator(".sattrack-select-facts")).to_be_visible()
        expect(pg.locator(".sattrack-select-facts")).to_contain_text("Low Earth orbit (LEO)")
        pg.locator("#sattrack-select-sec-orbit summary").tap()
        # card A: the details scroll between the header and the footer, which both stay in place
        pg.evaluate("const b = document.querySelector('.sattrack-select-body'); b.scrollTop = b.scrollHeight")
        assert abs(pg.locator(".sattrack-select-top").bounding_box()["y"] - panel.bounding_box()["y"]) < 3
        foot, pb = pg.locator(".sattrack-select-foot").bounding_box(), panel.bounding_box()
        assert abs(foot["y"] + foot["height"] - (pb["y"] + pb["height"])) < 3
        pg.evaluate("document.querySelector('.sattrack-select-body').scrollTop = 0")
        drag(pg, 120)                                                  # expanded -> small
        assert pg.evaluate("window.sattrackViewer.selectionExpanded") is False
        drag(pg, -120)                                                 # small -> expanded
        assert pg.evaluate("window.sattrackViewer.selectionExpanded") is True
        drag(pg, 120)
        drag(pg, 120)                                                  # small -> pill
        assert pg.evaluate("window.sattrackViewer.selectionMinimised") is True
        assert pg.evaluate("window.sattrackViewer.selection.satcat_id") == rec["satcat_id"]
        assert pg.errors == []
    finally:
        context.close()


def swipe(pg, x, y0, y1, steps=12):
    """A real finger swipe (touch events through the DevTools protocol), so the browser's own scrolling runs."""
    cdp = pg.context.new_cdp_session(pg)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y0}]})
    for k in range(1, steps + 1):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y0 + (y1 - y0) * k / steps}]})
        pg.wait_for_timeout(16)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    pg.wait_for_timeout(600)


def test_on_phones_the_open_card_scrolls_from_its_name_too(browser, viewer_url):
    """Owner, 6 Dec 2026: the card "wouldn't scroll up to more satellite details". Once open, a swipe up that starts on
    the name or status lines scrolls the details like the rest of the card; the bar at the top still drags it down."""
    context, pg = phone(browser)
    try:
        open_viewer(pg, viewer_url)
        shown = set(pg.evaluate("window.sattrackViewer.shownIds()"))
        rec = next(r for r in sample_records()["records"] if r["satcat_id"] in shown and r["orbit_class"] == "LEO")
        pg.evaluate(f"window.sattrackViewer.selectSatcat({rec['satcat_id']}, {{fly: false}})")
        wait_until(pg, "() => window.sattrackViewer.selection && window.sattrackViewer.selection.live")
        pg.locator("#sattrack-select-expand").tap()
        wait_until(pg, "() => window.sattrackViewer.selectionExpanded === true")
        pg.wait_for_timeout(300)
        # card A: the details scroll between the fixed header and footer (.sattrack-select-body)
        room = pg.evaluate("(p => p.scrollHeight - p.clientHeight)(document.querySelector('.sattrack-select-body'))")
        assert room > 40                                                       # there is more to scroll to
        head = pg.locator("#sattrack-select .sattrack-select-head").bounding_box()
        swipe(pg, head["x"] + 60, head["y"] + head["height"] / 2, head["y"] - 200)
        assert pg.evaluate("document.querySelector('.sattrack-select-body').scrollTop") > 40
        assert pg.evaluate("window.sattrackViewer.selectionExpanded") is True
        pg.evaluate("document.querySelector('.sattrack-select-body').scrollTop = 0")
        bar = pg.locator("#sattrack-select .sattrack-select-handle").bounding_box()
        swipe(pg, bar["x"] + bar["width"] / 2, bar["y"] + bar["height"] / 2, bar["y"] + 160)
        assert pg.evaluate("window.sattrackViewer.selectionExpanded") is False
        assert pg.errors == []
    finally:
        context.close()


def test_the_page_link_opens_the_selected_objects_page(page, viewer_url):
    """Roadmap 5.4, D-062: "Page" is a plain link to /satellite/<SATCAT number>, the object's own page.

    Roadmap 7.1, D-081, on the same load and the same More list (31 Dec 2026; it was a test of its own,
    test_passes_over_me_links_to_the_passes_page_with_the_satellite_only): "Passes over me" is a plain link to
    /passes?sat=<SATCAT number>. It carries the satellite and nothing else, and follows the selection; the journey onto
    the Passes page is tests/e2e/test_passes.py."""
    open_viewer(page, viewer_url)
    sid, other = page.evaluate("window.sattrackViewer.shownIds().slice(0, 2)")
    rec = next(r for r in sample_records()["records"] if r["satcat_id"] == sid)
    # Passes over me, for another object first: then it has to follow the selection to this one
    page.evaluate(f"window.sattrackViewer.selectSatcat({other})")
    open_more(page)
    passes = page.locator("#sattrack-select-passes")
    expect(passes).to_be_visible()
    label, href = passes.locator(".sattrack-select-al").inner_text(), passes.get_attribute("href")
    assert label == "Passes over me" and href == f"/passes?sat={other}", ("the Passes over me link", label, href)
    page.evaluate(f"window.sattrackViewer.selectSatcat({sid})")
    expect(passes).to_have_attribute("href", f"/passes?sat={sid}")   # it follows the selection
    open_more(page)
    link = page.locator("#sattrack-select-page")
    expect(link).to_be_visible()
    expect(link).to_have_attribute("href", f"/satellite/{sid}")
    assert page.errors == []
    link.click()
    page.wait_for_url(f"**/satellite/{sid}")
    expect(page.locator("h1#sat-name")).to_have_text(rec["object_name"])
    expect(page.locator("#sat-sec-identity")).to_contain_text(str(sid))
    # leaving the tracker cancels whatever the globe was still fetching (imagery tiles): skipped by
    # conftest.watch_requests, anything else fails
    assert page.errors == []


# Every control in the selection panel and the test that checks its effect (no dead controls in production). The
# pill shows only while minimised and More (sattrack-select-expand) only on phones, so they're listed separately.
PANEL_CONTROLS = {
    "sattrack-select-close": "test_toggles_draw_the_orbit_and_ground_track_and_follow_moves_the_camera",
    "sattrack-select-minimise": "test_minimise_keeps_the_selection_and_the_pill_brings_it_back",
    "sattrack-select-orbit": "test_toggles_draw_the_orbit_and_ground_track_and_follow_moves_the_camera",
    "sattrack-select-ground": "test_toggles_draw_the_orbit_and_ground_track_and_follow_moves_the_camera",
    "sattrack-select-follow": "test_toggles_draw_the_orbit_and_ground_track_and_follow_moves_the_camera",
    "sattrack-select-solo": "test_only_this_hides_every_other_object_until_it_is_switched_off",
    "sattrack-select-more": "test_the_card_footer_keeps_four_equal_cells_inside_the_card_and_more_opens_its_list",
    "sattrack-select-link": "test_link_and_cite_copy_text",
    "sattrack-select-cite": "test_link_and_cite_copy_text",
    "sattrack-select-page": "test_the_page_link_opens_the_selected_objects_page",
    "sattrack-select-passes": "test_the_page_link_opens_the_selected_objects_page",
    "sattrack-select-sections": "test_click_selects_and_the_panel_shows_the_headline_and_sources",   # each section
}
OTHER_CONTROLS = {
    "sattrack-select-pill": "test_minimise_keeps_the_selection_and_the_pill_brings_it_back",
    "sattrack-select-expand": "test_on_phones_a_small_card_that_expands_drags_and_keeps_its_top_in_view",
    "sattrack-select-showall": "test_only_this_hides_every_other_object_until_it_is_switched_off",   # only while Only this is on
}


def test_every_panel_control_has_an_effect_check(page, base_url):
    """Run as production does (base_url): every button or disclosure a visitor can see in the panel is listed above
    with the test that checks it, so a new control can't ship unchecked."""
    open_viewer(page, base_url)
    sid = page.evaluate("window.sattrackViewer.shownIds()[0]")
    page.evaluate(f"window.sattrackViewer.selectSatcat({sid})")
    expect(page.locator("#sattrack-select")).to_be_visible()
    open_more(page)   # the four actions in the More list count as visible controls too (card A)
    seen = set(page.evaluate("""() => [...document.querySelectorAll('#sattrack-select button, #sattrack-select details, #sattrack-select a')]
        .filter(e => e.getBoundingClientRect().width > 0)
        .map(e => e.id.startsWith('sattrack-select-sec-') ? 'sattrack-select-sections' : e.id)"""))
    assert seen == set(PANEL_CONTROLS)
    assert all(name in globals() for name in {**PANEL_CONTROLS, **OTHER_CONTROLS}.values())


def test_full_screen_fills_the_window_with_a_filter_drawer(page, viewer_url):
    """Owner, 28 Nov 2026: Full screen makes the tracker fill the window; the filters open as a drawer whose controls
    still drive the globe; Esc closes the drawer, then leaves full screen. Since the look refresh the tool rail opens the
    drawer in full screen too (no separate Filters button), and the drawer sits beside the rail, clear of the map tools."""
    open_viewer(page, viewer_url)
    vp = page.viewport_size
    expect(page.locator("#sattrack-filters-drawer")).to_be_hidden()        # replaced by the rail (look refresh)
    page.locator("#sattrack-fullscreen").click()
    expect(page.locator("#sattrack-fullscreen")).to_have_attribute("aria-pressed", "true")
    settle(page, "JSON.stringify(document.getElementById('globe').getBoundingClientRect())", timeout_ms=2000)   # was 500 ms
    globe = page.locator("#globe").bounding_box()
    assert globe["width"] >= vp["width"] - 2 and globe["height"] >= vp["height"] - 60
    expect(page.locator(".st-panel-col")).to_be_hidden()
    expect(page.locator("#sattrack-filters-drawer")).to_be_hidden()
    open_pane(page, "filter")
    drawer = page.locator(".st-panel-col")
    expect(drawer).to_be_visible()
    d, tools = drawer.bounding_box(), page.locator("#sattrack-fullscreen").bounding_box()
    overlap = not (d["x"] + d["width"] <= tools["x"] or tools["x"] + tools["width"] <= d["x"]
                   or d["y"] + d["height"] <= tools["y"] or tools["y"] + tools["height"] <= d["y"])
    assert not overlap, (d, tools)                                         # the map tools stay reachable
    changes = page.evaluate("window.sattrackViewer.filterChanges")
    drawer.locator("#type-filter-checkbox").get_by_text("Debris", exact=True).click()
    wait_until(page, f"() => window.sattrackViewer.filterChanges > {changes}")
    page.keyboard.press("Escape")
    expect(drawer).to_be_hidden()
    assert page.evaluate("window.sattrackViewer.fullWindow") is True
    page.keyboard.press("Escape")
    assert page.evaluate("window.sattrackViewer.fullWindow") is False
    expect(page.locator("#tool-rail")).to_be_visible()                     # back on the page, the rail still there
    page.locator("#sattrack-fullscreen").click()
    wait_until(page, "() => window.sattrackViewer.fullWindow === true")
    page.wait_for_timeout(500)                                             # the browser's own full screen settles
    page.locator("#sattrack-fullscreen").click()                           # the button leaves it too
    wait_until(page, "() => window.sattrackViewer.fullWindow === false")
    page.wait_for_timeout(500)
    assert page.evaluate("window.sattrackViewer.fullWindow") is False
    assert page.errors == []


# test_full_screen_on_a_phone_opens_the_drawer_unfolded (filters showing, one box, the sheet's head kept at the top) is
# part of test_panel_tabs.py's test_phone_sheet_and_full_screen_drawer_scroll_by_touch since 31 Dec 2026: that test
# opens the same drawer in a phone's full screen.


def test_reset_view_returns_to_the_whole_earth_and_stops_follow(page, viewer_url):
    """Owner, 28 Nov 2026: Reset view flies back to the opening view; Follow stops; the selection stays."""
    open_viewer(page, viewer_url)
    start = page.evaluate("window.sattrackViewer.cameraHeight()")
    shown = set(page.evaluate("window.sattrackViewer.shownIds()"))
    satcat_id = next(r["satcat_id"] for r in sample_records()["records"]
                     if r["satcat_id"] in shown and r["orbit_class"] == "LEO")     # following it brings the camera in
    page.evaluate(f"window.sattrackViewer.selectSatcat({satcat_id})")
    wait_until(page, "() => window.sattrackViewer.selection && window.sattrackViewer.selection.live")
    page.locator("#sattrack-select-follow").click()
    page.wait_for_timeout(500)
    assert page.evaluate("window.sattrackViewer.cameraHeight()") < start / 2      # follow moved in close
    open_tools_more(page)                                                        # Reset view is under More (pick B)
    page.locator("#sattrack-reset-view").click()
    wait_until(page, f"() => Math.abs(window.sattrackViewer.cameraHeight() - {start}) < {start} * 0.05")
    assert page.evaluate("window.sattrackViewer.selection.toggles.follow") is False
    expect(page.locator("#sattrack-select-follow")).to_have_attribute("aria-pressed", "false")
    assert page.evaluate("window.sattrackViewer.selection.satcat_id") == satcat_id
    assert page.errors == []


def test_zoom_buttons_move_the_camera_in_and_out(page, viewer_url):
    """Owner, 28 Nov 2026: + and - zoom by 40% of the camera's height per press (in, then back out)."""
    open_viewer(page, viewer_url)
    start = page.evaluate("window.sattrackViewer.cameraHeight()")
    open_tools_more(page)                                                        # zoom is under More (pick B)
    page.locator("#sattrack-zoom-in").click()
    wait_until(page, f"() => Math.abs(window.sattrackViewer.cameraHeight() - {start * 0.6}) < {start * 0.02}")
    page.locator("#sattrack-zoom-out").click()
    wait_until(page, f"() => Math.abs(window.sattrackViewer.cameraHeight() - {start}) < {start * 0.02}")
    expect(page.locator("#sattrack-zoom-in")).to_have_attribute("aria-label", "Zoom in")
    assert page.errors == []


# The globe's own controls and the test that checks each (no dead controls in production). The map tools sit in the
# view tabs' row (D-079); the tabs themselves (Globe | Flat map | List) are checked by the switch test.
GLOBE_CONTROLS = {
    "sattrack-zoom-in": "test_zoom_buttons_move_the_camera_in_and_out",
    "sattrack-zoom-out": "test_zoom_buttons_move_the_camera_in_and_out",
    "sattrack-reset-view": "test_reset_view_returns_to_the_whole_earth_and_stops_follow",
    "sattrack-fullscreen": "test_full_screen_fills_the_window_with_a_filter_drawer",
    # tracker pick B (D-121): More opens zoom, Reset view and Sources
    "sattrack-more": "test_more_opens_and_closes_the_columns_extra_tools",
    "sattrack-key-toggle": "test_the_colour_keys_title_folds_it_and_opens_it_again",
    # the (i) in the view strip (look refresh, owner's sources-placement B): opens Sources and credits; x, Esc and a
    # press outside close it
    "sattrack-sources-btn": "test_viewer.test_credits_replace_cesiums",
}


def test_more_opens_and_closes_the_columns_extra_tools(page, viewer_url):
    """Tracker pick B (D-121): the slim column shows the views and Full screen; More opens zoom, Reset view and Sources
    under it, and a second press, Escape (back on More) or a click on the globe closes them."""
    open_viewer(page, viewer_url)
    more, reset = page.locator("#sattrack-more"), page.locator("#sattrack-reset-view")
    expect(more).to_be_visible()
    expect(reset).to_be_hidden()
    more.click()
    expect(more).to_have_attribute("aria-expanded", "true")
    for sel in ("#sattrack-reset-view", "#sattrack-sources-btn", "#sattrack-zoom-in", "#sattrack-zoom-out"):
        expect(page.locator(sel)).to_be_visible()
    more.click()
    expect(reset).to_be_hidden()
    more.click()
    page.keyboard.press("Escape")
    expect(reset).to_be_hidden()
    expect(more).to_be_focused()
    more.click()
    box = page.locator("#globe").bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(reset).to_be_hidden()
    expect(more).to_have_attribute("aria-expanded", "false")
    assert page.errors == []


def test_the_colour_keys_title_folds_it_and_opens_it_again(page, viewer_url):
    """Look refresh: the colour key's title is a button that folds the key to its one line and opens it again; its
    state is announced (aria-expanded). Coloured by type, so the key has several rows to hide."""
    page.goto(viewer_url + "/sat_visualisation?colour=type", wait_until="domcontentloaded")
    wait_until(page, "() => window.sattrackViewer && window.sattrackViewer.ready")
    wait_until(page, "() => window.sattrackViewer.legend && window.sattrackViewer.legend.mode === 'type'")
    toggle, rows = page.locator("#sattrack-key-toggle"), page.locator("#sattrack-key .st-key-row")
    expect(toggle).to_have_attribute("aria-expanded", "true")              # open to start with on a laptop
    expect(rows.first).to_be_visible()
    toggle.click()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(rows.first).to_be_hidden()
    expect(toggle).to_be_visible()                                         # the title stays, to open it again
    toggle.click()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(rows.first).to_be_visible()
    assert page.errors == []


def test_every_globe_control_has_an_effect_check(page, base_url):
    """Run as production does: every button on the globe or in the map tools outside the selection panel and the time
    bar is listed above with its test (the Filters drawer button shows only in full screen and is checked by the
    full-screen test; the time bar's controls have the same check in tests/e2e/test_timebar.py)."""
    open_viewer(page, base_url)
    open_tools_more(page)   # zoom, Reset view and Sources show under More
    seen = set(page.evaluate("""() => [...document.querySelectorAll('#globe button, .sattrack-tabtools button')]
        .filter(e => !e.closest('#sattrack-select') && !e.closest('#sattrack-timebar') && e.id !== 'sattrack-select-pill'
                     && e.getBoundingClientRect().width > 0)
        .map(e => e.id)"""))
    assert seen == set(GLOBE_CONTROLS)
    for name in GLOBE_CONTROLS.values():        # a test here, or "module.test" for one in another file of tests/e2e
        module, _, test = name.rpartition(".")
        assert callable(getattr(importlib.import_module(f"tests.e2e.{module}"), test) if module else globals().get(test)), name


def point_at_a_shown_object(page):
    """Point at the first shown object the pointer can reach (as the hover-label test does). Returns its satcat_id."""
    for satcat_id in page.evaluate("window.sattrackViewer.shownIds()"):
        pos = page.evaluate(f"window.sattrackViewer.screenOf({satcat_id})")
        if not pos:
            continue
        page.evaluate(f"window.sattrackViewer.pointAt({pos['x']}, {pos['y']})")
        label = page.evaluate("window.sattrackViewer.label")
        if label and label["satcat_id"] == satcat_id:
            return satcat_id
    raise AssertionError("no shown object could be pointed at")


def test_resting_the_pointer_on_a_dot_draws_its_orbit(page, viewer_url, subtests):
    """Roadmap 3.16 (owner, 28 Nov 2026): the orbit shows after a short rest (not at once), for the object under the
    pointer, and goes when the pointer leaves.

    One load for the pointer's three checks (31 Dec 2026, D-145), each reported on its own; they share the page and the
    same pointAt call. A brief pass over a dot draws no orbit (was test_a_brief_pass_over_a_dot_draws_no_orbit).
    Pointing at a dot shows its name and details at once, from the dataset's record, and the label goes when the
    pointer leaves (was test_viewer.py's test_hover_label_names_the_object_under_the_pointer). Then the rest."""
    open_viewer(page, viewer_url)
    records = {r["satcat_id"]: r for r in sample_records()["records"]}
    box = page.locator("#globe .sattrack-viewer-label")
    with subtests.test(pointer="a brief pass draws no orbit"):
        point_at_a_shown_object(page)
        page.evaluate("window.sattrackViewer.pointAt(2, 2)")                     # gone before the rest is over
        page.wait_for_timeout(700)   # measures time on purpose: longer than the rest that would have drawn the orbit
        assert page.evaluate("window.sattrackViewer.hoverOrbit") is None, "an orbit was drawn after a brief pass"
    satcat_id = point_at_a_shown_object(page)
    assert page.evaluate("window.sattrackViewer.hoverOrbit") is None            # not before the rest
    with subtests.test(pointer="the label names the object at once"):
        expect(box).to_be_visible()
        expect(box).to_contain_text(records[satcat_id]["object_name"])
        expect(box).to_contain_text(f"SATCAT {satcat_id}")
    wait_until(page, "() => !!window.sattrackViewer.hoverOrbit")
    hover = page.evaluate("window.sattrackViewer.hoverOrbit")
    assert hover["satcat_id"] == satcat_id and hover["points"] > 100             # one period, ~180 points
    assert page.evaluate("window.sattrackViewer.selection") is None             # hovering selects nothing
    page.mouse.move(5, 5)
    page.evaluate("window.sattrackViewer.pointAt(2, 2)")                         # empty space: the orbit and the label go
    assert page.evaluate("window.sattrackViewer.hoverOrbit") is None
    expect(box).to_be_hidden()
    assert page.errors == []


def test_no_hover_orbit_on_touch_screens(browser, viewer_url):
    """Phones have no hover: a tap selects, and the card's Orbit toggle draws the orbit."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        open_viewer(pg, viewer_url)
        point_at_a_shown_object(pg)
        pg.wait_for_timeout(700)
        assert pg.evaluate("window.sattrackViewer.hoverOrbit") is None
    finally:
        context.close()


# ---- the flat map (roadmap 3.5, D-079) ---------------------------------------------------------------------------------

TAB_OF = {"3d": "Globe", "2d": "Flat map"}


def to_view(page, mode):
    """Open the Globe ("3d") or Flat map ("2d") tab (D-079) and wait for the view to settle."""
    page.locator("#sat-viz-tabs .nav-link", has_text=TAB_OF[mode]).first.click()
    wait_until(page, f"() => window.sattrackViewer.sceneMode === '{mode}' && window.sattrackViewer.morphing === false")
    page.wait_for_timeout(300)


def a_low_object(page):
    """A shown object in low Earth orbit: its ground track moves fast enough to see Follow work."""
    shown = set(page.evaluate("window.sattrackViewer.shownIds()"))
    return next(r["satcat_id"] for r in sample_records()["records"] if r["satcat_id"] in shown and r["orbit_class"] == "LEO")


def select(page, satcat_id):
    page.evaluate(f"window.sattrackViewer.selectSatcat({satcat_id}, {{fly: false}})")
    wait_until(page, f"() => window.sattrackViewer.selection && window.sattrackViewer.selection.satcat_id === {satcat_id}"
                     " && window.sattrackViewer.selection.live")


def test_the_switch_lays_the_same_objects_on_a_flat_map_and_back(page, viewer_url):
    """Roadmap 3.5, D-079: the view tabs Globe | Flat map | List (owner, 6 Dec 2026), each with its icon; the old Plotly
    2D tab is gone with the viewer on. The flat map is the same viewer: the same objects, laid out by longitude and
    latitude at one scale (checked with the worker's positions, themselves checked against sgp4 above), filling the
    viewer top to bottom (pole to pole; a viewer narrower than the map's 2:1 shows a little less than the full width);
    Globe brings the globe back as it opened."""
    open_viewer(page, viewer_url)
    # D-052 (owner, 27 Nov 2026: every tab was rendered at once), D-080: no Plotly graph in the page and Plotly's script
    # never loads; the Flat map is the same viewer, with no second canvas (from test_journeys.py, 31 Dec 2026, D-145)
    assert page.locator(".js-plotly-plot").count() == 0 and page.evaluate("() => !window.Plotly"), "Plotly is in the page"
    canvases = page.locator("canvas").count()
    start = page.evaluate("window.sattrackViewer.cameraHeight()")
    shown = page.evaluate("window.sattrackViewer.shownIds()")
    tabs = page.locator("#sat-viz-tabs .nav-link")
    assert [t.strip() for t in tabs.all_inner_texts()] == ["Globe", "Flat map", "List"]
    for i in range(3):   # each tab carries its icon (a masked ::before, owner: "retain the ... icons")
        assert tabs.nth(i).evaluate("e => getComputedStyle(e, '::before').maskImage || getComputedStyle(e, '::before').webkitMaskImage").startswith("url(")
    expect(page.locator("#sat-viz-tabs .nav-link.active")).to_have_text("Globe")
    to_view(page, "2d")
    expect(page.locator("#sat-viz-tabs .nav-link.active")).to_have_text("Flat map")
    expect(page.locator("#globe canvas").first).to_be_visible()                # the globe's pane stays shown under it
    assert page.evaluate("window.sattrackViewer.sceneMode") == "2d"
    assert page.locator("canvas").count() == canvases, "the Flat map added a canvas"
    assert page.evaluate("window.sattrackViewer.shownIds()") == shown
    # paused, so each dot stays where its position was read
    page.locator("#sattrack-time-play").click()
    wait_until(page, "() => !window.sattrackViewer.timeState().playing && window.sattrackViewer.timeState().settled")
    page.wait_for_timeout(500)
    iso = page.evaluate("new Date(window.sattrackViewer.timeState().ms).toISOString()")
    box = page.locator("#globe canvas").first.bounding_box()
    spots = []
    edges = page.evaluate("window.sattrackViewer.flatEdges")
    assert abs(edges["top"] - edges["maxY"]) < 1 and abs(edges["bottom"] + edges["maxY"]) < 1          # pole to pole
    for satcat_id in shown[:80]:
        pos = page.evaluate(f"window.sattrackViewer.screenOf({satcat_id})")
        state = page.evaluate(f"window.sattrackViewer.stateAt({satcat_id}, '{iso}')")
        if pos and 0 <= pos["x"] <= box["width"] and 0 <= pos["y"] <= box["height"]:
            spots.append((state["lon"], state["lat"], pos["x"], pos["y"]))
    assert len(spots) >= 40, len(spots)                                         # most of the world is in view
    # one scale both ways: pixels per degree from the two objects furthest apart in longitude, then every other one
    west, east = min(spots), max(spots)
    scale = (east[2] - west[2]) / (east[0] - west[0])
    assert scale > 0
    for lon, lat, x, y in spots:
        assert abs((x - west[2]) - (lon - west[0]) * scale) < 3, (lon, lat, x, y)
        assert abs((y - west[3]) + (lat - west[1]) * scale) < 3, (lon, lat, x, y)      # north is up
    to_view(page, "3d")
    wait_until(page, f"() => Math.abs(window.sattrackViewer.cameraHeight() - {start}) < {start} * 0.05")
    assert page.evaluate("window.sattrackViewer.shownIds()") == shown
    assert page.locator(".js-plotly-plot").count() == 0 and page.evaluate("() => !window.Plotly"), "Plotly came with the switch"
    assert page.errors == []


def test_on_the_flat_map_the_line_is_the_ground_track_not_the_orbit(page, viewer_url):
    """Owner, 6 Dec 2026: on a flat map people expect the path over the map. An orbit switched on over the globe
    becomes the ground track, the Orbit button is not offered there, and resting the pointer draws a ground track."""
    open_viewer(page, viewer_url)
    select(page, a_low_object(page))
    page.locator("#sattrack-select-orbit").click()
    wait_until(page, "() => (window.sattrackViewer.selectionLines || []).some(l => l.kind === 'orbit')")
    to_view(page, "2d")
    expect(page.locator("#sattrack-select-orbit")).to_be_hidden()
    expect(page.locator("#sattrack-select-ground")).to_have_attribute("aria-pressed", "true")
    wait_until(page, "() => { const l = window.sattrackViewer.selectionLines || [];"
                     " return l.length === 1 && l[0].kind === 'ground' && l[0].points > 100; }")
    assert page.evaluate("window.sattrackViewer.selection.toggles") == {"orbit": False, "ground": True, "follow": False}
    page.locator("#sattrack-select-close").click()
    point_at_a_shown_object(page)
    wait_until(page, "() => !!window.sattrackViewer.hoverOrbit")
    assert page.evaluate("window.sattrackViewer.hoverOrbit.kind") == "ground"
    page.evaluate("window.sattrackViewer.pointAt(2, 2)")
    to_view(page, "3d")
    select(page, a_low_object(page))
    expect(page.locator("#sattrack-select-orbit")).to_be_visible()
    expect(page.locator("#sattrack-select-ground")).to_have_attribute("aria-pressed", "false")   # closing the card reset it
    assert page.errors == []


def test_follow_on_the_flat_map_keeps_the_object_centred_and_the_zoom_free(page, viewer_url):
    """Owner, 6 Dec 2026: "2d map doesnt allow me to zoom in or out when following a satellite". The map slides under
    the object; + and the mouse wheel still zoom. Up and down it slides only as far as the map's edge allows, and a
    map zoomed out past the viewer's height stays centred (see the phone test below), so near a pole or zoomed right
    out the object sits off the middle vertically; across, it is always in the middle."""
    open_viewer(page, viewer_url)
    to_view(page, "2d")
    satcat_id = a_low_object(page)
    select(page, satcat_id)
    page.locator("#sattrack-select-follow").click()
    box = page.locator("#globe canvas").first.bounding_box()

    def centred():
        pos = page.evaluate(f"window.sattrackViewer.screenOf({satcat_id})")
        edges = page.evaluate("window.sattrackViewer.flatEdges")
        at_edge = edges["top"] >= edges["maxY"] - 1 or edges["bottom"] <= -edges["maxY"] + 1
        return pos and abs(pos["x"] - box["width"] / 2) < 2 and (at_edge or abs(pos["y"] - box["height"] / 2) < 2)

    page.wait_for_timeout(500)
    assert centred()
    wide = page.evaluate("window.sattrackViewer.cameraHeight()")
    open_tools_more(page)
    page.locator("#sattrack-zoom-in").click()
    wait_until(page, f"() => window.sattrackViewer.cameraHeight() < {wide} * 0.7")
    near = page.evaluate("window.sattrackViewer.cameraHeight()")
    page.mouse.move(box["x"] + box["width"] / 3, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, 600)                                                         # wheel out
    wait_until(page, f"() => window.sattrackViewer.cameraHeight() > {near} * 1.1")
    page.wait_for_timeout(1500)                                                      # the object has moved on
    assert centred()
    assert page.evaluate("window.sattrackViewer.selection.toggles.follow") is True
    to_view(page, "3d")                                                              # the two Follows differ: off on a switch
    expect(page.locator("#sattrack-select-follow")).to_have_attribute("aria-pressed", "false")
    assert page.errors == []


def test_on_a_phone_the_flat_map_fills_the_viewer_and_stops_at_the_poles(browser, viewer_url):
    """Owner, 6 Dec 2026: no black band past the top of the world on a phone, and "you cant zoom out in 2d view". The flat
    map opens filling the viewer from top to bottom (a slice of the world to slide along sideways); zooming out goes as
    far as the whole world, which then stays centred; dragging or following stops at the poles. Phones zoom by pinching
    (no + / - there, D-079), so the camera is zoomed here through the buttons' own handler."""
    context, pg = phone(browser)
    try:
        open_viewer(pg, viewer_url)
        to_view(pg, "2d")
        edges = lambda: pg.evaluate("window.sattrackViewer.flatEdges")

        e = edges()
        assert abs(e["top"] - e["maxY"]) < 1 and abs(e["bottom"] + e["maxY"]) < 1     # opens pole to pole
        for _ in range(5):
            pg.evaluate("document.getElementById('sattrack-zoom-out').click()")
            pg.wait_for_timeout(300)
        e = edges()
        assert abs((e["top"] - e["bottom"]) / 2 - e["widest"]) < 1                 # out to the whole world, no further
        assert abs(e["top"] + e["bottom"]) < 1                                     # and centred
        open_tools_more(pg, tap=True)
        pg.locator("#sattrack-reset-view").tap()
        pg.wait_for_timeout(500)
        e = edges()
        assert abs(e["top"] - e["maxY"]) < 1 and abs(e["bottom"] + e["maxY"]) < 1     # Reset view: the opening view
        for _ in range(2):
            pg.evaluate("document.getElementById('sattrack-zoom-in').click()")
            pg.wait_for_timeout(300)
        box = pg.locator("#globe canvas").first.bounding_box()
        for y0, y1 in [(box["y"] + 40, box["y"] + box["height"] - 40), (box["y"] + box["height"] - 40, box["y"] + 40)] * 2:
            pg.mouse.move(box["x"] + box["width"] / 2, y0)
            pg.mouse.down()
            pg.mouse.move(box["x"] + box["width"] / 2, y1, steps=10)
            pg.mouse.up()
            pg.wait_for_timeout(400)
            e = edges()
            assert e["top"] <= e["maxY"] * 1.0001 and e["bottom"] >= -e["maxY"] * 1.0001   # stops at the pole
        assert pg.errors == []
    finally:
        context.close()


def test_only_this_hides_every_other_object_until_it_is_switched_off(page, viewer_url):
    """Owner, 6 Dec 2026: one satellite "without all the noise". Only this hides the rest and shows the ground track;
    picking another object shows only that one; switching it off, or closing the card, brings the others back. Card A
    (13 Dec 2026): Only this is a checkable item in More (aria-checked), and while it is on a line above the footer
    says so, whose Show all switches it off."""
    open_viewer(page, viewer_url)
    shown = page.evaluate("window.sattrackViewer.shownIds()")
    first, second = shown[0], shown[1]
    solo, strip = page.locator("#sattrack-select-solo"), page.locator("#sattrack-select-solostrip")

    def tap_solo():
        open_more(page)
        solo.click()

    for mode in ("3d", "2d"):
        if mode == "2d":
            to_view(page, "2d")
        select(page, first)
        expect(strip).to_be_hidden()
        tap_solo()
        expect(solo).to_have_attribute("aria-checked", "true")
        expect(strip).to_be_visible()
        expect(strip).to_contain_text("Only this object is shown on the globe")
        wait_until(page, f"() => JSON.stringify(window.sattrackViewer.shownIds()) === '[{first}]'")
        expect(page.locator("#sattrack-select-ground")).to_have_attribute("aria-pressed", "true")
        wait_until(page, "() => (window.sattrackViewer.selectionLines || []).some(l => l.kind === 'ground')")
        assert page.evaluate("window.sattrackViewer.shownCount") == 1
        page.keyboard.press("Escape") if not page.locator("#sattrack-select-later").is_hidden() else None
        select(page, second)
        wait_until(page, f"() => JSON.stringify(window.sattrackViewer.shownIds()) === '[{second}]'")
        page.locator("#sattrack-select-showall").click()                          # the strip's way back
        wait_until(page, f"() => window.sattrackViewer.shownIds().length === {len(shown)}")
        expect(strip).to_be_hidden()
        expect(solo).to_have_attribute("aria-checked", "false")
        tap_solo()
        wait_until(page, "() => window.sattrackViewer.shownIds().length === 1")
        tap_solo()                                                                 # off again from More
        wait_until(page, f"() => window.sattrackViewer.shownIds().length === {len(shown)}")
        tap_solo()
        wait_until(page, "() => window.sattrackViewer.shownIds().length === 1")
        page.locator("#sattrack-select-close").click()
        wait_until(page, f"() => window.sattrackViewer.shownIds().length === {len(shown)}")
        select(page, first)
        expect(solo).to_have_attribute("aria-checked", "false")
        expect(strip).to_be_hidden()
        expect(page.locator("#sattrack-select-ground")).to_have_attribute("aria-pressed", "false")
        assert page.evaluate("window.sattrackViewer.selectionLines || []") == []
        page.locator("#sattrack-select-close").click()
    assert page.errors == []


def test_the_name_is_drawn_whole_beside_the_object_on_the_flat_map(page, viewer_url):
    """Owner, 6 Dec 2026: the name vanished where the flat map's two halves meet (180 degrees). There it is page text
    placed on the dot; checked by eye of the browser: hiding it changes the picture, so it is not behind the map."""
    open_viewer(page, viewer_url)
    satcat_id = a_low_object(page)
    select(page, satcat_id)
    name = page.locator(".sattrack-viewer-flatname")
    assert name.count() == 0 or name.is_hidden()                                     # the globe keeps its own label
    to_view(page, "2d")
    page.locator("#sattrack-select-follow").click()                                  # holds the dot still on screen
    page.locator("#sattrack-time-play").click()
    wait_until(page, "() => !window.sattrackViewer.timeState().playing && window.sattrackViewer.timeState().settled")
    page.wait_for_timeout(500)
    expect(name).to_be_visible()
    expect(name).to_have_text(page.evaluate("window.sattrackViewer.selection.name"))
    # the name is placed as each frame is drawn and screenOf answers at once, so on a slow machine they agree a frame later
    wait_until(page, f"""() => {{ const p = window.sattrackViewer.screenOf({satcat_id}), c = document.querySelector("#globe canvas").getBoundingClientRect(),
        b = document.querySelector(".sattrack-viewer-flatname").getBoundingClientRect();
        return b.x - c.x - p.x > 0 && b.x - c.x - p.x < 20 && Math.abs(b.y + b.height / 2 - c.y - p.y) < 30; }}""")
    pos, box = page.evaluate(f"window.sattrackViewer.screenOf({satcat_id})"), name.bounding_box()
    canvas = page.locator("#globe canvas").first.bounding_box()
    assert 0 < box["x"] - (canvas["x"] + pos["x"]) < 20 and abs(box["y"] + box["height"] / 2 - (canvas["y"] + pos["y"])) < 30
    with_name = page.screenshot(clip=box)
    page.evaluate("document.querySelector('.sattrack-viewer-flatname').style.visibility = 'hidden'")
    assert page.screenshot(clip=box) != with_name
    page.evaluate("document.querySelector('.sattrack-viewer-flatname').style.visibility = ''")
    assert page.evaluate("window.sattrackViewer.nearLabels || []") == []            # no nearby labels on the flat map
    to_view(page, "3d")
    expect(name).to_be_hidden()
    assert page.errors == []


# 412 x 915 and the 740 x 360 landscape phone came with the More list's checks (from test_floating_no_overlap.py, 14 Dec 2026)
TOOLBAR_SIZES = [((1366, 768), 1, False), ((1366, 768), 1, True), ((1024, 768), 1, False), ((600, 800), 1, False),
                 ((412, 915), 1, False), ((390, 844), 1, False), ((360, 800), 1, False), ((360, 800), 1.15, False),
                 ((740, 360), 1, False)]
# The sizes the rows-wrap checks run at (its own test until 14 Dec 2026, now on the footer test's load)
WRAP_SIZES = [((1366, 768), 1, False), ((390, 844), 1, False), ((360, 800), 1, False), ((360, 800), 1.15, False)]

# Satellites with long hyphenated launch rockets (GCAT), the names that broke at their hyphens; the card shows the first
# that the tracker shows, else its first satellite
LONG_ROCKETS = (37847, 38857, 39189, 40079, 4168, 727, 4068, 4510)


def open_card(browser, viewer_url, size, zoom, drawer):
    """The tracker with a satellite's card open (on a phone, unfolded); `drawer` opens the filter drawer beside it.
    A touch screen when the shorter side is under 600 px, as test_floating_no_overlap.py's open_tracker (so 740 x 360
    is a landscape phone). The satellite is the first of LONG_ROCKETS the tracker shows, else its lowest number."""
    w, h = size
    touch = min(w, h) < 600
    pg = browser.new_page(viewport={"width": w, "height": h}, is_mobile=touch, has_touch=touch)
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    if zoom != 1:
        pg.add_init_script(f"document.addEventListener('DOMContentLoaded', () => document.documentElement.style.zoom = '{zoom}')")
    open_viewer(pg, viewer_url)
    if drawer and not pg.locator("#panel-pane-filter").is_visible():
        open_pane(pg, "filter")
        expect(pg.locator("#panel-pane-filter")).to_be_visible()
    shown = set(pg.evaluate("window.sattrackViewer.shownIds()"))
    sid = next((s for s in LONG_ROCKETS if s in shown), min(shown))
    pg.evaluate(f"window.sattrackViewer.selectSatcat({sid}, {{fly: false}})")
    expect(pg.locator("#sattrack-select")).to_be_visible()
    if w < 600 or pg.locator("#sattrack-select-expand").is_visible():
        pg.locator("#sattrack-select-expand").click()
        settle(pg, "JSON.stringify(document.getElementById('sattrack-select').getBoundingClientRect())", timeout_ms=1000)
    pg.sid = sid
    return pg


def check_rows_wrap(pg):
    """The card's values wrap only between words, at its 400 px laptop width and on phones (owner, 13 Dec 2026: "on
    Soyuz-ST-" broke to "B from Kourou"). Launched is short, "day · rocket · site"; the time of day is under Launch.
    The sections sit apart from the key rows under a "More details" label and a divider in the stronger border.
    Opens every <details> in the card, so it runs last."""
    sid = pg.sid
    wait_until(pg, "document.querySelectorAll('#sattrack-select .sattrack-select-section').length > 0")
    launched = pg.evaluate("""(() => { const t = [...document.querySelectorAll('.sattrack-select-facts dt')].find(e => e.textContent === 'Launched');
        return t ? t.nextElementSibling.textContent : null; })()""")
    assert launched and "UTC" not in launched and " on " not in launched and " from " not in launched, launched
    over = pg.locator("#sattrack-select .sattrack-select-overline")
    expect(over).to_have_text("More details")
    look = pg.evaluate("""(() => { const s = getComputedStyle(document.querySelector('.sattrack-select-sections')),
        f = document.querySelector('.sattrack-select-facts').getBoundingClientRect(), g = document.querySelector('.sattrack-select-sections').getBoundingClientRect(),
        c = document.querySelector('#sattrack-select').getBoundingClientRect();
        return [s.borderTopWidth, s.borderTopColor, Math.round(g.top - f.bottom), Math.round(g.left - c.left), Math.round(c.right - g.right)]; })()""")
    line = pg.evaluate("""(() => { const p = document.createElement('i'); p.style.color = 'var(--st-control)'; document.body.append(p);
        const c = getComputedStyle(p).color; p.remove(); return c; })()""")
    assert 0.5 < float(look[0][:-2]) <= 1 and look[1] == line, (look, line)                # a hairline in the stronger border
    assert look[2] >= 12 and look[3] <= 1 and look[4] <= 1, look                           # full width, 12 px+ below the rows
    pg.evaluate("document.querySelectorAll('#sattrack-select details').forEach(d => d.open = true)")
    if pg.locator("#sattrack-select-sec-launch").count():
        date = pg.evaluate("""(() => { const t = [...document.querySelectorAll('#sattrack-select-sec-launch dt')].find(e => e.textContent === 'Date');
            return t ? t.nextElementSibling.textContent : ''; })()""")
        assert launched.split(" · ")[0] in date, (launched, date)                             # no fact lost
    bad = pg.evaluate(VALUES_WRAP_AT_SPACES, "#sattrack-select dd")
    assert bad == [], (sid, bad)


# The card's More list opens upwards inside the card, never over its header, scrolling if it needs more room (owner,
# 13 Dec 2026). On phones it is checked on the open card (the peek has no footer, so no More). From
# test_floating_no_overlap.py (14 Dec 2026).
MORE_BOX = """() => { const c = document.getElementById('sattrack-select').getBoundingClientRect(),
  t = document.querySelector('#sattrack-select .sattrack-select-top').getBoundingClientRect(),
  m = document.getElementById('sattrack-select-later'), r = m.getBoundingClientRect();
  return { card: [c.left, c.top, c.right, c.bottom], head: t.bottom, menu: [r.left, r.top, r.right, r.bottom],
           scrolls: m.scrollHeight > m.clientHeight, overflowY: getComputedStyle(m).overflowY }; }"""


def check_more_box(pg):
    box = pg.evaluate(MORE_BOX)
    c, m = box["card"], box["menu"]
    assert m[0] >= c[0] - 0.5 and m[2] <= c[2] + 0.5 and m[3] <= c[3] + 0.5, box   # inside the card
    assert m[1] >= box["head"] - 0.5, box                                          # never over the header
    assert box["overflowY"] in ("auto", "scroll"), box                              # scrolls when it is short
    last = pg.locator("#sattrack-select-later .sattrack-select-mi").last
    last.scroll_into_view_if_needed()
    expect_visible = pg.evaluate("""() => { const m = document.getElementById('sattrack-select-later').getBoundingClientRect(),
        l = [...document.querySelectorAll('#sattrack-select-later .sattrack-select-mi')].pop().getBoundingClientRect();
        return l.top >= m.top - 0.5 && l.bottom <= m.bottom + 0.5; }""")
    assert expect_visible, box                                                      # every item reachable


@pytest.mark.parametrize("size,zoom,drawer", TOOLBAR_SIZES)
def test_the_card_footer_keeps_four_equal_cells_inside_the_card_and_more_opens_its_list(browser, viewer_url, size, zoom, drawer, subtests):
    """Card A, as built (owner's pick, round 11, 13 Dec 2026): the card's footer is four equal cells, Follow, Orbit,
    Ground track and More, flush with the card (no box of its own), at laptop widths (with the filter drawer open too),
    on a tablet and on phones, with 115% text on a phone. Every label is on one line inside its cell, the cells and
    the footer sit inside the card, and switching the three on moves nothing and adds no tick (blue text, a blue icon
    and a short blue bar say it; the label also turns bold, so not colour alone). The default card shows four rows:
    Height, Owner, Launched and the constellation or system when there is one. More opens Only this, Link, Cite, Page
    and Passes over me, each with a hint, inside the card under its header, every item reachable (check_more_box), and
    closes on a second tap or Escape. At WRAP_SIZES the card's rows then wrap only between words (check_rows_wrap)."""
    pg = open_card(browser, viewer_url, size, zoom, drawer)
    errors = pg.errors
    sel = {"sel": ".sattrack-select-bar > button", "within": "#sattrack-select"}
    cells = """[...document.querySelectorAll('.sattrack-select-bar > button')].map(b => { const r = b.getBoundingClientRect();
        return [Math.round(r.top), Math.round(r.width), Math.round(r.height)]; })"""
    out = pg.evaluate(LABELS_FIT, sel)
    assert out["n"] == 4 and out["bad"] == [], ("off", out)
    before = pg.evaluate(cells)
    assert len({c[0] for c in before}) == 1, before                                       # one row
    assert pg.evaluate("[...document.querySelectorAll('.sattrack-select-bar > button .sattrack-select-cl')].map(e => e.textContent)") == \
        ["Follow", "Orbit", "Ground track", "More"]
    assert pg.evaluate("getComputedStyle(document.querySelector('.sattrack-select-bar')).borderTopWidth") == "0px"   # no box
    terms = pg.evaluate("[...document.querySelectorAll('.sattrack-select-facts dt')].map(e => e.textContent)")
    assert terms[:3] == ["Height", "Owner", "Launched"] and len(terms) <= 4 and set(terms[3:]) <= {"Constellation", "System"}, terms
    for key in ("follow", "orbit", "ground"):
        pg.locator(f"#sattrack-select-{key}").click()
        expect(pg.locator(f"#sattrack-select-{key}")).to_have_attribute("aria-pressed", "true")
    out = pg.evaluate(LABELS_FIT, sel)
    assert out["bad"] == [], ("on", out)
    after = pg.evaluate(cells)
    assert [c[1:] for c in after] == [c[1:] for c in before] and len({c[0] for c in after}) == 1, (before, after)
    assert pg.locator("#sattrack-select .sattrack-select-tick").count() == 0              # no ticks
    look = pg.evaluate("""(() => { const s = getComputedStyle(document.querySelector('#sattrack-select-orbit')), a = getComputedStyle(document.querySelector('#sattrack-select-orbit'), '::after');
        return [s.fontWeight, a.content !== 'none' && parseFloat(a.height) > 1]; })()""")
    assert look == ["600", True], look                                                     # bold, and the blue bar
    more, menu = pg.locator("#sattrack-select-more"), pg.locator("#sattrack-select-later")
    expect(menu).to_be_hidden()
    more.click()
    expect(menu).to_be_visible()
    expect(more).to_have_attribute("aria-expanded", "true")
    assert [menu.locator(".sattrack-select-al").nth(i).inner_text() for i in range(5)] == ["Only this", "Link", "Cite", "Page", "Passes over me"]
    assert all(menu.locator("small").nth(i).inner_text() for i in range(5))
    m, card = menu.bounding_box(), pg.locator("#sattrack-select").bounding_box()
    assert m["x"] >= card["x"] - 0.5 and m["x"] + m["width"] <= card["x"] + card["width"] + 0.5, (m, card)   # inside the card
    # each check below reported on its own (subtests), so one failing does not hide the others (14 Dec 2026)
    # On phones the list is shorter than its five items and scrolls (by design: never over the header); LABELS_FIT
    # takes a scrolling group's whole height, and check_more_box scrolls the last item into view (14 Dec 2026)
    with subtests.test(check="More items fit"):
        out = pg.evaluate(LABELS_FIT, {"sel": "#sattrack-select-later > .sattrack-select-mi", "within": "#sattrack-select"})
        assert out["n"] == 5 and not [b for b in out["bad"] if b[0] != "unequal cells"], out
    with subtests.test(check="More list inside the card under its header"):
        check_more_box(pg)
    with subtests.test(check="More closes on a second tap and Escape"):
        more.click()
        expect(menu).to_be_hidden()
        more.click()
        expect(menu).to_be_visible()
        pg.keyboard.press("Escape")
        expect(menu).to_be_hidden()
    if (size, zoom, drawer) in WRAP_SIZES:
        with subtests.test(check="rows wrap only between words"):
            check_rows_wrap(pg)
    assert errors == []
    pg.close()
