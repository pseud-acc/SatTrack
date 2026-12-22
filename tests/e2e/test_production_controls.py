"""E2E guard: no filter control that does nothing reaches production (owner, 26 Nov 2026, after #82 shipped Space junk
mode to a production page that could only draw payloads).

Runs the app as production does (`base_url`: the globe on, the default since D-052) and checks two things:
  1. Coverage: every control a visitor can see in the filter panel (with its collapsed sections opened) has an
     effect check below. A new control without one fails here, so it can't ship unchecked.
  2. Effect: each control, used as a visitor would, changes what the visible view draws in the way the person
     asked for, on the globe. "What they asked for" is worked out here with plain pandas over the sample's objects
     dataset (every object type), never with the app's code, so a control whose request the globe can't draw fails.

Each effect runs on a fresh page, so effects don't depend on each other.

The List View's download (roadmap 5.5, D-063) is checked the same way at the end: pressing it in the production page
saves a file holding exactly the objects the visitor's filters ask for.
"""
import gzip
import io
import json
import re
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd
import pytest
from playwright.sync_api import expect, TimeoutError as PlaywrightTimeout

from _support import APP_DATA_DIR
from test_journeys import choose_in_dropdown, open_tracker
from test_viewer import settle, wait_until

CHANGE_TIMEOUT = 20_000   # ms for the view to change after a control is used


@pytest.fixture
def page(warm_page):
    """This module's pages share one context (conftest warm_context: the HTTP cache is kept, so Cesium is fetched once
    per module), each a fresh page with its own recorders and cleared storage; none measures a cold start."""
    return warm_page

# The visible controls: each element a visitor can operate (input, button, slider) mapped to its nearest Dash
# component id. The panel's own disclosures (collapse, "More filters" rows) open sections and filter nothing.
VISIBLE_CONTROLS = """() => {
  const ids = new Set();
  for (const e of document.querySelectorAll('#filter-collapse input, #filter-collapse button, #filter-collapse [role=slider]')) {
    if (e.classList.contains('accordion-button')) continue;
    const c = e.closest('[id]');
    if (!c || c.id === 'filter-collapse' || c.tagName === 'DETAILS') continue;   // a section, not a control
    const r = c.getBoundingClientRect();
    if (r.width > 0 && r.height > 0 && !c.closest('[hidden]')) ids.add(c.id);
  }
  return [...ids].sort();
}"""


def open_sections(page):
    """Open every collapsed section of the panel, so the controls inside count as visible."""
    # since the look refresh the panel sits in a drawer the tool rail's Filter button opens (assets/11_rail.js):
    # a visitor opens it the same way
    if not page.locator("#panel-pane-filter").is_visible():
        page.locator("#panel-tab-filter").click()
    expect(page.locator("#panel-pane-filter")).to_be_visible(timeout=CHANGE_TIMEOUT)
    for button in page.locator("#filter-collapse .accordion-button.collapsed").all():
        button.click()
    page.evaluate("document.querySelectorAll('#filter-collapse details').forEach(d => d.open = true)")
    # the panel's tabs (D-072) are sections too: every pane shown, so every control in them counts
    page.evaluate("document.querySelectorAll('#filter-collapse .st-pane').forEach(p => p.hidden = false)")
    # the sections have finished opening (was a fixed 500 ms): no Bootstrap collapse still sliding, the panel still
    wait_until(page, "() => !document.querySelector('#filter-collapse .collapsing')", timeout_s=CHANGE_TIMEOUT / 1000)
    settle(page, "document.getElementById('filter-collapse').getBoundingClientRect().height", timeout_ms=2000)


# ---- what the visitor asked for, from the objects dataset --------------------------------------------------------

def objects():
    doc = json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))
    return pd.DataFrame.from_records(doc["records"])


# The five orbit classes (D-067), the data's orbit_class values; the buttons show "LEO" ... "VHEO"
ALL_ORBITS = ["LEO", "MEO", "GSO", "GEO",
              "VHEO"]


def start_state():
    """The panel as production opens it: active payloads, every orbit class, the whole launch-year range."""
    return {"types": ["PAYLOAD"], "status": ["Active"], "orbit": ALL_ORBITS,
            "name": None, "satcat": None, "owner": [], "vehicle": [], "purpose": [],
            "constellation": [], "system": [], "primary": False, "stations": False,
            "year": [1958, datetime.now(timezone.utc).year]}


def asked_for(df, s):
    """How many objects match state `s`. Inactive also covers a missing status; a missing year is outside any range."""
    st = df["operational_status"]
    keep = st.isin(s["status"]) | (st.isna() & ("Inactive" in s["status"]))
    keep &= df["object_type"].isin(s["types"]) & df["orbit_class"].isin(s["orbit"])
    keep &= df["launch_year"].between(*s["year"])
    if s["name"] is not None:
        keep &= df["object_name"] == s["name"]
    if s["satcat"] is not None:
        keep &= df["satcat_id"] == s["satcat"]
    if s["owner"]:
        keep &= df["owner_country"].isin(s["owner"])
    if s["vehicle"]:
        keep &= df["launch_vehicle_brand"].isin(s["vehicle"])
    if s["purpose"]:
        keep &= df["mission_category_labels"].map(lambda v: bool(set(v or []) & set(s["purpose"])))
    if s["constellation"]:
        keep &= df["satellite_constellation_name"].isin(s["constellation"])
    if s["system"]:   # every system the object is part of, or only the one it was built for (roadmap 3.14)
        keep &= (df["primary_satellite_system_name"].isin(s["system"]) if s["primary"]
                 else df["satellite_system_names"].map(lambda v: bool(set(v or []) & set(s["system"]))))
    if s["stations"]:   # CelesTrak's space station list (flag_space_station)
        keep &= df["flag_space_station"] == 1
    return int(keep.sum())


def hosted_system(df):
    """A system some of `df`'s objects are part of without being built for it, so "built for" narrows it."""
    for r in df.itertuples():
        for s in (r.satellite_system_names or []):
            if s != r.primary_satellite_system_name:
                return s
    raise AssertionError("the sample has no hosted system among the active payloads")


# ---- effects: (use the control, how the request changes) ----------------------------------------------------------

def most_common(column, df):
    return df[column].value_counts().index[0]


def _segment(box, label):
    """Click one segment of a segmented control (roadmap 3.3b), as a visitor does: its input is visually hidden."""
    return lambda page: page.locator(f"#{box}").get_by_text(label, exact=True).click()


def _pick(dropdown, label):
    return lambda page: choose_in_dropdown(page, dropdown, label)


def _drag_lower_year(page):
    """Drag the slider's lower thumb most of the way to the upper one, as a visitor would."""
    thumbs = page.locator("#launchyear-filter-slider [role=slider]")
    thumbs.first.scroll_into_view_if_needed()   # the panel can be taller than the window (the search list, D-052)
    lo, hi = thumbs.first.bounding_box(), thumbs.nth(1).bounding_box()
    y = lo["y"] + lo["height"] / 2
    page.mouse.move(lo["x"] + lo["width"] / 2, y)
    page.mouse.down()
    page.mouse.move(hi["x"] - 30, y, steps=10)
    page.mouse.up()


def _slider_years(page):
    thumbs = page.locator("#launchyear-filter-slider [role=slider]")
    return [int(thumbs.nth(i).get_attribute("aria-valuenow")) for i in range(2)]


def effects():
    df = objects()
    active_payloads = df[(df.object_type == "PAYLOAD") & (df.operational_status == "Active")]
    sat = active_payloads[active_payloads.orbit_class == "LEO"].iloc[0]
    owner = most_common("owner_country", active_payloads)
    vehicle = most_common("launch_vehicle_brand", active_payloads)
    constellation = most_common("satellite_constellation_name", active_payloads)
    system = hosted_system(active_payloads)
    return {
        # Constellations and satellite systems (roadmap 3.14). The switch narrows a picked system to the objects built
        # for it, so its check picks a system first.
        "constellation-filter-multi-dropdown": (_pick("constellation-filter-multi-dropdown", constellation),
                                                lambda s: {**s, "constellation": [constellation]}),
        "system-filter-multi-dropdown": (_pick("system-filter-multi-dropdown", system),
                                         lambda s: {**s, "system": [system]}),
        "system-primary-switch": (lambda page: page.get_by_label("Only satellites built for the system").check(),
                                  lambda s: {**s, "primary": True},
                                  _pick("system-filter-multi-dropdown", system),
                                  lambda s: {**s, "system": [system]}),
        "status-filter-checkbox": (_segment("status-filter-checkbox", "All"),
                                   lambda s: {**s, "status": ["Active", "Inactive"]}),
        "orbit-filter-checkbox": (_segment("orbit-filter-checkbox", "LEO"),
                                  lambda s: {**s, "orbit": [o for o in s["orbit"] if o != "LEO"]}),
        "owner-filter-multi-dropdown": (_pick("owner-filter-multi-dropdown", owner),
                                        lambda s: {**s, "owner": [owner]}),
        "launchvehicle-filter-multi-dropdown": (_pick("launchvehicle-filter-multi-dropdown", vehicle),
                                                lambda s: {**s, "vehicle": [vehicle]}),
        "purpose-filter-multi-dropdown": (_pick("purpose-filter-multi-dropdown", "Navigation"),
                                          lambda s: {**s, "purpose": ["Navigation"]}),
        # the lower thumb dragged up: the request is the range the slider then shows
        "launchyear-filter-slider": (_drag_lower_year, lambda s, page: {**s, "year": _slider_years(page)}),
        # The globe draws every type (D-052). Debris is all Inactive in the sample, so the check starts from status
        # Active + Inactive.
        "type-filter-checkbox": (lambda page: page.locator("#type-filter-checkbox").get_by_text("Debris", exact=True).click(),
                                 lambda s: {**s, "types": s["types"] + ["DEBRIS"]},
                                 _segment("status-filter-checkbox", "All"),
                                 lambda s: {**s, "status": ["Active", "Inactive"]}),
        # Space stations only (look refresh, 12 Dec 2026): the objects on CelesTrak's space station list. The sample has
        # none among the active payloads, so the switch empties the globe; the check is that it asks for exactly that
        "stations-only-switch": (lambda page: page.get_by_label("Space stations only").check(),
                                 lambda s: {**s, "stations": True}),
        "junk-mode-switch": (lambda page: page.get_by_label("Space junk mode").check(),
                             lambda s: {**s, "types": ["PAYLOAD", "ROCKET BODY", "DEBRIS"],
                                        "status": ["Active", "Inactive"]}),
    }


# Roadmap 3.3b: each chip's remove button undoes its control, and Clear all undoes everything. Their checks are built
# from the control's own: use the control (so the chip shows), then remove it; the request goes back to the start.
CHIP_CONTROLS = {"status": "status-filter-checkbox", "orbit": "orbit-filter-checkbox",
                 "constellation": "constellation-filter-multi-dropdown", "system": "system-filter-multi-dropdown",
                 "owner": "owner-filter-multi-dropdown", "launchvehicle": "launchvehicle-filter-multi-dropdown",
                 "purpose": "purpose-filter-multi-dropdown", "year": "launchyear-filter-slider",
                 "stations": "stations-only-switch"}


def all_effects():
    base = effects()
    out = dict(base)
    # The status chip shows from the start ("Active"): removing it widens status to All.
    out["chip-x-status"] = (lambda page: page.locator("#chip-x-status").click(),
                            lambda s: {**s, "status": ["Active", "Inactive"]})
    for chip, control in CHIP_CONTROLS.items():
        if chip == "status":
            continue
        act, change = base[control][:2]
        out[f"chip-x-{chip}"] = (lambda page, c=chip: page.locator(f"#chip-x-{c}").click(),
                                 lambda s, page=None: start_state(), act, change)
    act, change = base["orbit-filter-checkbox"][:2]
    out["filter-clear-all"] = (lambda page: page.locator("#filter-clear-all").click(),
                               lambda s, page=None: start_state(), act, change)
    return out


# Controls whose effect isn't a different set of objects, checked elsewhere: the search box narrows the search list and
# its toggle opens and closes it (tests/e2e/test_journeys.py test_search_list_browses_narrows_and_picks); on the globe a
# pick from the list selects the object and flies to it without changing the filters, and its group links jump
# through the list (roadmap 3.4; tests/e2e/test_selection.py). Off the globe a pick filters, checked by the journeys.
# The panel's tabs show one pane or another and "Colour by" recolours the dots without changing which are shown: both
# are checked in tests/e2e/test_panel_tabs.py (D-072), as are the drawer's Close and More / Less (look refresh).
OWN_CHECKS = {"sat-search-input", "sat-search-toggle", "sat-search-list", "sat-search",
              "panel-tab-filter", "panel-tab-colour", "panel-tab-find",
              # the drawer's Close and (phones) More / Less open and close the drawer, filtering nothing: checked in
              # tests/e2e/test_panel_tabs.py (look refresh)
              "sheet-done", "drawer-size",
              *(f"colour-by-{v}" for v in ("status", "type", "orbit", "owner", "operator", "constellation", "system"))}


def test_every_visible_control_has_an_effect_check(page, base_url):
    open_tracker(page, base_url)
    # Roadmap 3.3b: filters apply at once, so there's no Update button to press (or to do nothing). Folded in from
    # test_no_update_button (14 Dec 2026): the same start state, one load fewer.
    assert page.locator("#time-update-btn").count() == 0
    open_sections(page)
    visible = set(page.evaluate(VISIBLE_CONTROLS))
    assert visible, "found no controls: the selector is out of date"
    unchecked = visible - set(all_effects()) - OWN_CHECKS
    assert not unchecked, f"controls offered in production with no effect check: {sorted(unchecked)}"


def shown(page):
    """Objects the globe shows now, plus those in its filter it can't place (SGP4 fails): what the filter selects."""
    return page.evaluate("window.sattrackViewer.shownCount + window.sattrackViewer.hiddenFailed")


def wait_for_redraw(page, changes):
    """Wait until the globe has applied one more filter change than `changes`, then return what it shows."""
    try:
        page.wait_for_function("n => window.sattrackViewer.filterChanges > n", arg=changes, timeout=CHANGE_TIMEOUT)
    except PlaywrightTimeout:
        pass   # reported by the caller's assertion
    return shown(page)


@pytest.mark.parametrize("control", list(all_effects()))
def test_each_visible_control_changes_the_view_as_asked(page, base_url, t_ref, control):
    """The globe's change must match the request's exactly: shown objects plus those in the filter it can't place,
    so a control whose request the globe can only partly draw fails too."""
    open_tracker(page, base_url)
    open_sections(page)
    act, change, *prep = all_effects()[control]
    df = objects()
    before_state = start_state()
    if prep:
        changes = page.evaluate("window.sattrackViewer.filterChanges")
        prep[0](page)
        wait_for_redraw(page, changes)
        before_state = (prep[1](before_state, page) if prep[1].__code__.co_argcount == 2 else prep[1](before_state))
    if control not in page.evaluate(VISIBLE_CONTROLS):
        return   # not offered in production: nothing to check (the coverage test above covers the reverse)
    drawn, changes = shown(page), page.evaluate("window.sattrackViewer.filterChanges")
    assert drawn == asked_for(df, before_state), f"{control}: the globe shows {drawn} before, expected {asked_for(df, before_state)}"
    act(page)
    after_state = change(before_state, page) if change.__code__.co_argcount == 2 else change(before_state)
    wanted = asked_for(df, after_state) - asked_for(df, before_state)
    assert wanted != 0, f"{control}: the chosen action asks for no change; pick another"
    now = wait_for_redraw(page, changes)
    assert now - drawn == wanted, (
        f"{control} doesn't do what it offers in production: it asks for {wanted:+d} objects, the globe showed "
        f"{drawn} before and {now} after")
    assert page.errors == []


# ---- the List tab's download (roadmap 5.5, D-063; the export sheet since roadmap 2.4, D-105) -------------------------

# The List tab's own controls a visitor can operate outside the grid's cells, by id (or data-seg:data-v for the
# sheet's choices). Each is checked in tests/e2e/test_list_grid.py; a new one without a check there fails here.
LIST_CONTROLS = """() => [...document.querySelectorAll('#tab-list-body button, #tab-list-body input')]
    .filter(e => e.type !== 'hidden' && e.getBoundingClientRect().width > 0 && !e.closest('#satellite-list'))
    .map(e => e.id || `${e.dataset.seg}:${e.dataset.v}`)"""
TOOLBAR = ["list-search", "list-export-open", "list-more"]
SHEET = ["list-sheet-close", "rows:filtered", "rows:all", "cols:shown", "cols:all", "list-download"]


def asked_ids(df, s):
    """The satcat_ids state `s` asks for, for the states used below (types, status, orbit): plain pandas."""
    st = df["operational_status"]
    keep = st.isin(s["status"]) | (st.isna() & ("Inactive" in s["status"]))
    keep &= df["object_type"].isin(s["types"]) & df["orbit_class"].isin(s["orbit"])
    return sorted(int(i) for i in df.loc[keep, "satcat_id"])


def test_list_download_saves_the_objects_the_filters_ask_for(page, base_url):
    """The download works in production: with Space junk mode on and LEO switched off, the export sheet's "Whole list"
    and "Every field" save a dated CSV whose rows are exactly the objects those filters ask for (the number the sheet
    itself announces), with the data contract's field names, readable by pandas with comment="#", and with the
    citation and the conjunction caution in it. The page stays where it was, with no errors."""
    df = objects()
    open_tracker(page, base_url)
    open_sections(page)
    page.get_by_label("Space junk mode").check()
    _segment("orbit-filter-checkbox", "LEO")(page)
    state = {**start_state(), "types": ["PAYLOAD", "ROCKET BODY", "DEBRIS"], "status": ["Active", "Inactive"],
             "orbit": [o for o in ALL_ORBITS if o != "LEO"]}
    wanted = asked_ids(df, state)
    assert 0 < len(wanted) < len(df) and len(wanted) == asked_for(df, state)
    page.get_by_role("tab", name="List", exact=True).click()
    expect(page.locator("#satellite-list .ag-center-cols-container .ag-row").first).to_be_visible(timeout=CHANGE_TIMEOUT)
    page.locator("#list-export-open").click()
    page.locator('#list-sheet [data-seg="rows"][data-v="all"]').click()
    page.locator('#list-sheet [data-seg="cols"][data-v="all"]').click()
    expect(page.locator("#list-rows-all-n")).to_have_text(f"{len(wanted):,} rows", timeout=CHANGE_TIMEOUT)
    expect(page.locator("#list-download-label")).to_contain_text(f"{len(wanted):,} rows", timeout=CHANGE_TIMEOUT)
    with page.expect_download(timeout=CHANGE_TIMEOUT) as started:
        page.locator("#list-download").click()
    download = started.value
    assert re.fullmatch(r"sattrack-objects-\d{4}-\d{2}-\d{2}-\d{4}utc\.csv", download.suggested_filename)
    body = Path(download.path()).read_bytes()
    got = pd.read_csv(io.BytesIO(body), comment="#")
    assert got["satcat_id"].tolist() == wanted
    contracts = APP_DATA_DIR.parents[1] / "app" / "contracts"
    schema = json.loads((contracts / "objects.schema.json").read_text("utf-8"))
    detail = json.loads((contracts / "object_detail.schema.json").read_text("utf-8"))["$defs"]["record"]["properties"]
    # a field both files carry (operator_group_name, D-073) comes once, in object_detail's place; a field kept out of
    # the download on purpose (estimated_standard_magnitude, rank only for now, D-084) is not in it
    fields = [f for f in schema["$defs"]["record"]["properties"]
              if (f not in detail or f == "satcat_id") and f != "estimated_standard_magnitude"]
    assert list(got.columns[:len(fields)]) == fields
    notes = body.decode("utf-8-sig")
    assert "USSPACECOM via Space-Track.org" in notes and "GCAT (J. McDowell, planet4589.org)" in notes
    assert "CelesTrak (Dr T.S. Kelso)" in notes
    assert "Public element sets must not be used for conjunction (collision) assessment." in notes
    # the page is still the tracker's list, and nothing failed
    expect(page.locator("#satellite-list .ag-center-cols-container .ag-row").first).to_be_visible()
    assert page.url.startswith(base_url + "/sat_visualisation")
    # Chromium reports a form post that turns into a download as an aborted navigation: that one entry is the
    # download itself, which arrived whole (checked above). Nothing else may fail.
    assert [e for e in page.errors if e != f"request failed: {base_url}/download/objects.csv"] == []


def test_the_lists_controls_are_all_checked_and_there_is_no_other_export(page, base_url):
    """The DataTable's own "Export" button is gone, so the list has one way to download; every control the List tab
    shows (its header, and the export sheet once open) is one tests/e2e/test_list_grid.py checks."""
    open_tracker(page, base_url)
    page.get_by_role("tab", name="List", exact=True).click()
    expect(page.locator("#list-export-open")).to_be_visible(timeout=CHANGE_TIMEOUT)
    assert page.locator("#tab-list-body button.export").count() == 0
    assert page.locator("#tab-list-body form").count() == 1
    assert page.evaluate(LIST_CONTROLS) == TOOLBAR
    page.locator("#list-export-open").click()
    expect(page.locator("#list-sheet")).to_be_visible()
    assert page.evaluate(LIST_CONTROLS) == TOOLBAR + SHEET


def test_the_orbit_changes_key_button_folds_the_key_on_phones(browser, orbit_url):
    """Events > Orbit changes (owner, 18 Dec 2026): on a phone the colour key folds into a "Key" button that opens and
    closes it; on a laptop the key shows and the button does not. Checked with the page switched on (orbit_url), as it
    will run once it ships."""
    for width, height, phone in ((390, 844, True), (360, 780, True), (1366, 900, False)):
        context = browser.new_context(viewport={"width": width, "height": height})
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda exc: errors.append(str(exc)))
        pg.goto(orbit_url + "/events/orbit-changes", wait_until="domcontentloaded")
        expect(pg.locator(".x-oc-key")).to_have_count(1, timeout=CHANGE_TIMEOUT)
        key, btn = pg.locator(".x-oc-key"), pg.locator(".x-oc-keybtn")
        if phone:
            expect(btn).to_be_visible()
            expect(key).to_be_hidden()
            btn.click()
            expect(key).to_be_visible()
            expect(btn).to_have_attribute("aria-expanded", "true")
            btn.click()
            expect(key).to_be_hidden()
            expect(btn).to_have_attribute("aria-expanded", "false")
        else:
            expect(key).to_be_visible()
            expect(btn).to_be_hidden()
        assert errors == [], (width, errors)
        context.close()

# ---- the home page's links into the tracker and Events (D-103; owner, 17 Dec 2026) --------------------------------

def home_tile_groups(df):
    """{tile key: satcat_ids the tracker opens on for it}: working payloads (the tracker's opening filter) in each group
    the home page's "Explore by kind" tiles name, worked out with plain pandas from the groups the data holds."""
    w = df[(df["object_type"] == "PAYLOAD") & (df["operational_status"] == "Active")]
    has = lambda labels: w["mission_category_labels"].map(lambda ls: ls is not None and bool(set(ls) & set(labels)))
    groups = {"stations": w[w["flag_space_station"] == 1]}
    sizes = w["satellite_constellation_name"].dropna().value_counts()
    if len(sizes):
        groups["constellation"] = w[w["satellite_constellation_name"] == sizes.index[0]]
    for key, labels in {"navigation": ["Navigation"],
                        "weather": ["Meteorology (imaging)", "Meteorology (radio occultation)"],
                        "imaging": ["Imaging (optical)", "Imaging (radar)"],
                        "science": ["Scientific studies", "Earth observing science", "Astronomy"]}.items():
        groups[key] = w[has(labels)]
    return {k: set(int(i) for i in g["satcat_id"]) for k, g in groups.items() if len(g)}


def resources_quiet(page, quiet_ms=1500, timeout_s=60):
    """No new resource request for `quiet_ms`, so leaving the page aborts none (the page fixture counts those)."""
    count, since = -1, 0
    for _ in range(timeout_s * 10):
        n = page.evaluate("performance.getEntriesByType('resource').length")
        count, since = (n, 0) if n != count else (count, since + 100)
        if since >= quiet_ms:
            return
        page.wait_for_timeout(100)


def test_each_home_tile_opens_the_tracker_filtered_to_its_group(page, base_url):
    """Every "Explore by kind" tile offered in production lands on the tracker showing exactly its group: no tile
    leads to an unfiltered or empty tracker, and no group the data holds is missing a tile."""
    from test_home import globe_settled
    expected = home_tile_groups(objects())
    page.goto(base_url + "/", wait_until="domcontentloaded")
    expect(page.locator("#home-kinds a.st-fp-tile").first).to_be_visible(timeout=CHANGE_TIMEOUT)
    offered = page.evaluate("() => [...document.querySelectorAll('#home-kinds a.st-fp-tile')].map(a => a.id)")
    assert sorted(i.removeprefix("home-tile-") for i in offered) == sorted(expected), offered
    globe_settled(page)
    for tile in offered:
        key = tile.removeprefix("home-tile-")
        page.goto(base_url + "/", wait_until="domcontentloaded")
        globe_settled(page)
        page.locator(f"#{tile}").click()
        expect(page).to_have_url(re.compile(r"/sat_visualisation\?."), timeout=CHANGE_TIMEOUT)
        wait_until(page, "() => !!(window.sattrackViewer && window.sattrackViewer.ready)")
        settle(page, "() => window.sattrackViewer.shownCount + window.sattrackViewer.hiddenFailed")
        assert shown(page) == len(expected[key]), f"{tile}: the tracker shows {shown(page)}, the group has {len(expected[key])}"
        resources_quiet(page)   # the tracker fetches Cesium workers lazily: leaving mid-fetch would abort them
    assert page.errors == []


def test_see_todays_events_opens_an_events_page(page, base_url):
    """"See today's events" is not a dead control: in production it opens the Events menu's first page (Close passes
    once its dataset and page exist, else Re-entries), and that page draws its content."""
    from test_home import globe_settled
    page.goto(base_url + "/", wait_until="domcontentloaded")
    globe_settled(page)
    resources_quiet(page)   # leaving the home globe mid-request aborts it, which the page fixture counts
    page.locator("#home-events").click()
    expect(page).to_have_url(re.compile(r"/events/(reentries|close-passes)$"), timeout=CHANGE_TIMEOUT)
    expect(page.locator("#page-content h1").first).to_be_visible(timeout=CHANGE_TIMEOUT)
    assert page.locator("#page-content").inner_text().strip() != ""
    assert "404" not in page.title()
    assert page.errors == []


def test_explore_tab_rows_hold_no_dead_control(page, base_url):
    """D-109: on every Explore view page the tab row draws no control while it has nothing to switch to: Now is a label
    until a page has Over time, and the Data button stays hidden until the data workbench ships (owner, 22 Dec 2026).
    A page with Over time has exactly the two tabs, and each shows its own pane."""
    from test_journeys import EXPLORE_PAGES, OVER_TIME_PAGES
    for path in EXPLORE_PAGES:
        page.goto(base_url + path, wait_until="domcontentloaded")
        expect(page.locator(".x-tabrow")).to_be_visible(timeout=CHANGE_TIMEOUT)
        controls = page.evaluate("""() => [...document.querySelectorAll('.x-tabrow a, .x-tabrow button, .x-tabrow [role=tab], .x-tabrow input')]
            .filter(e => e.getBoundingClientRect().width > 0).map(e => e.id)""")
        if path in OVER_TIME_PAGES:
            view = path.rsplit("/", 1)[1]
            assert controls == [f"tab-{view}-now", f"tab-{view}-over"], (path, controls)
            for key, other in (("over", "now"), ("now", "over")):
                page.locator(f"#tab-{view}-{key}").click()
                expect(page.locator(f"#pane-{view}-{key}")).to_be_visible()
                expect(page.locator(f"#pane-{view}-{other}")).to_be_hidden()
        else:
            assert controls == [], (path, controls)
        resources_quiet(page)   # leaving a page mid-request aborts it, which the page fixture counts
    assert page.errors == []


# Over time pages with one measure have no chips (no lone chip): Launches, until By rocket returns after its redesign
ONE_MEASURE = {"/explore/launches"}


def test_explore_over_time_measure_chips_each_change_the_chart(page, base_url):
    """D-109: every measure chip on an Over time tab redraws the chart with its own figures (its strip label and its
    title); none is a dead control. Every page with the tab (test_journeys.OVER_TIME_PAGES); a page with one measure
    shows no chip at all."""
    from test_journeys import OVER_TIME_PAGES
    for path in sorted(OVER_TIME_PAGES):
        view = path.rsplit("/", 1)[1]
        page.goto(base_url + path + "?view=over-time", wait_until="domcontentloaded")
        expect(page.locator(f"#pane-{view}-over svg.x-ot-svg path").first).to_be_attached(timeout=CHANGE_TIMEOUT)
        chips = page.locator(f"#pane-{view}-over button.x-ot-chip")
        if path in ONE_MEASURE:
            assert chips.count() == 0 and page.locator(f"#pane-{view}-over .x-ot-chips").count() == 0, path
            expect(page.locator(f"#pane-{view}-over svg.x-ot-svg")).to_contain_text("Total launches, each year")
            continue
        assert chips.count() == 2, path
        seen = set()
        for i in reversed(range(chips.count())):
            chips.nth(i).click()
            expect(chips.nth(i)).to_have_attribute("aria-pressed", "true")
            drawn = page.locator(f"#pane-{view}-over svg.x-ot-svg").inner_html()
            assert drawn not in seen, path
            seen.add(drawn)
            label = {"up": "Total in orbit, each year", "launched": "Total launched, each year"}[chips.nth(i).get_attribute("data-m")]
            expect(page.locator(f"#pane-{view}-over svg.x-ot-svg")).to_contain_text(label)
        resources_quiet(page)
    assert page.errors == []
