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
from test_journeys import open_pane, choose_in_dropdown, open_tracker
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
        open_pane(page, "filter")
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
            "constellation": [], "system": [], "primary": False, "stations": False, "operator": [],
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
    if s.get("operator"):   # the operator group (D-061; the Fleets operator pages, D-120 as built)
        keep &= df["current_operator_group_name"].isin(s["operator"])   # today's operator (schema 6)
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
    operator = most_common("current_operator_group_name", active_payloads)
    return {
        "operator-filter-multi-dropdown": (_pick("operator-filter-multi-dropdown", operator),
                                           lambda s: {**s, "operator": [operator]}),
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
                 "stations": "stations-only-switch", "operator": "operator-filter-multi-dropdown"}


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


# Filter controls whose exact effect on the globe is checked in tests/e2e/test_viewer.py, on this same production server
# (viewer_url is base_url), against plain-Python expected ids: the status segment's All, the orbit segment's LEO, the
# orbit chip's remove button and Clear all in test_panel_count_chips_and_clear_all_drive_the_globe, Space junk mode in
# test_panel_type_switches_and_space_junk_mode_filter_the_globe_without_reloading (23 Dec 2026: no longer run twice).
# Their effects stay in effects() as the preparation for the chip and type checks that use them.
VIEWER_CHECKED = {"status-filter-checkbox", "orbit-filter-checkbox", "chip-x-orbit", "filter-clear-all", "junk-mode-switch"}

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
              *(f"colour-by-{v}" for v in ("status", "type", "orbit", "owner", "operator", "constellation", "system")),
              *VIEWER_CHECKED}
# The controls checked by test_each_visible_control_changes_the_view_as_asked below: every effect but VIEWER_CHECKED's.
EFFECT_CHECKED = [c for c in all_effects() if c not in VIEWER_CHECKED]
# A chip's remove button is checked in its control's own run (31 Dec 2026: it had a run of its own, which first used the
# control again on a fresh page): use the control, check the globe, remove the chip, check the globe is back. The status
# chip shows from the start, so it keeps its own run.
CHIP_OF = {control: chip for chip, control in CHIP_CONTROLS.items() if f"chip-x-{chip}" in EFFECT_CHECKED and chip != "status"}
EFFECT_RUNS = [c for c in EFFECT_CHECKED if not (c.startswith("chip-x-") and c != "chip-x-status")]
assert {f"chip-x-{chip}" for chip in CHIP_OF.values()} | set(EFFECT_RUNS) == set(EFFECT_CHECKED)   # no check left without a run
assert set(CHIP_OF) <= set(EFFECT_RUNS)


def test_every_visible_control_has_an_effect_check(page, base_url):
    open_tracker(page, base_url)
    # Roadmap 3.3b: filters apply at once, so there's no Update button to press (or to do nothing). Folded in from
    # test_no_update_button (14 Dec 2026): the same start state, one load fewer.
    assert page.locator("#time-update-btn").count() == 0
    open_sections(page)
    visible = set(page.evaluate(VISIBLE_CONTROLS))
    assert visible, "found no controls: the selector is out of date"
    unchecked = visible - set(EFFECT_CHECKED) - OWN_CHECKS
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


@pytest.mark.parametrize("control", EFFECT_RUNS)
def test_each_visible_control_changes_the_view_as_asked(page, base_url, t_ref, control):
    """The globe's change must match the request's exactly: shown objects plus those in the filter it can't place,
    so a control whose request the globe can only partly draw fails too. A control with a chip then has its chip's
    remove button pressed: the globe must go back to exactly what it showed before the control was used."""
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
    if control in CHIP_OF:
        chip = f"chip-x-{CHIP_OF[control]}"
        # the chip comes from the server a moment after the globe redraws: wait for it (until 31 Dec 2026 the chip's own
        # run looked once, at once, and passed without checking anything when the chip was not there yet)
        try:
            expect(page.locator(f"#{chip}")).to_be_visible(timeout=CHANGE_TIMEOUT)
        except AssertionError:
            raise AssertionError(f"{chip}: using {control} shows no chip to remove") from None
        assert now == asked_for(df, after_state), f"{chip}: the globe shows {now} before, expected {asked_for(df, after_state)}"
        back = asked_for(df, start_state()) - asked_for(df, after_state)
        assert back != 0, f"{chip}: removing the chip asks for no change; pick another"
        changes = page.evaluate("window.sattrackViewer.filterChanges")
        page.locator(f"#{chip}").click()
        undone = wait_for_redraw(page, changes)
        assert undone - now == back, (
            f"{chip} doesn't undo {control} in production: it asks for {back:+d} objects, the globe showed "
            f"{now} before and {undone} after")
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
    citation and the conjunction caution in it. The page stays where it was, with no errors.

    On the same load (folded in 31 Dec 2026 from test_the_lists_controls_are_all_checked_and_there_is_no_other_export):
    the DataTable's own "Export" button is gone, so the list has one way to download; every control the List tab shows
    (its header, and the export sheet once open) is one tests/e2e/test_list_grid.py checks."""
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
    expect(page.locator("#list-export-open")).to_be_visible(timeout=CHANGE_TIMEOUT)
    assert page.locator("#tab-list-body button.export").count() == 0, "the list has a second Export button"
    assert page.locator("#tab-list-body form").count() == 1, "the List tab has more than its one download form"
    found = page.evaluate(LIST_CONTROLS)
    assert found == TOOLBAR, f"the List tab's header shows a control with no check in test_list_grid.py: {found}"
    page.locator("#list-export-open").click()
    expect(page.locator("#list-sheet")).to_be_visible()
    found = page.evaluate(LIST_CONTROLS)
    assert found == TOOLBAR + SHEET, f"the export sheet shows a control with no check in test_list_grid.py: {found}"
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
    assert [e for e in page.errors if e != f"request failed: {base_url}/download/objects.csv (net::ERR_ABORTED)"] == []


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

# The home page's links (the figures, "See today's events" and Jump to) are checked in tests/e2e/test_home.py
# test_every_home_control_leads_somewhere, and where each story link lands in tests/app/test_home.py (23 Dec 2026).


# Over time pages with one measure have no chips (no lone chip); none has one today (Launches has By rocket again)
ONE_MEASURE: set = set()


# Each Explore page's "Get this data" button: the Data section page it opens from Now (and from Over time). Constellations
# and Satellite systems link to the groupings dataset, which the sample data lacks: no button there (no dead link).
DATA_BUTTONS = {
    "countries": ("/data/objects", "/data/history_yearly?breakdown=owner_state"),
    "launches": ("/data/objects", None),
    "orbits": ("/data/objects", "/data/history_yearly?breakdown=orbit_class"),
    "missions": ("/data/objects?object_type=PAYLOAD&operational_status=Active", "/data/history_yearly?breakdown=purpose_group"),
    "junk": ("/data/objects?operational_status=Inactive", None),
    "reentries": ("/data/history_yearly?measure=came_down", None),
}


def test_explore_tab_rows_hold_no_dead_control(page, base_url):
    """D-109: on every Explore view page the tab row draws no control while it has nothing to switch to: Now is a label
    until a page has Over time. Its one link, "Get this data" (shown since the Data section shipped), is the shared
    button with its label on one line, and opens the Data section page of the view shown, which loads (status 200) with
    the page's filter chosen and its rows counted; with Over time it follows the tab.
    Each page has one finding sentence, with words in it. A page with Over time has exactly the two tabs, and each
    shows its own pane; every measure chip on its Over time tab redraws the chart with its own figures (its strip label
    and a chart unlike the other chip's), and a page with one measure shows no chip at all.
    (23 Dec 2026: folded in test_journeys.py's finding-and-tab-row test and this file's chip test, one load per page.)"""
    from test_journeys import EXPLORE_PAGES, OVER_TIME_PAGES, PANEL_PAGES
    for path in EXPLORE_PAGES:
        page.goto(base_url + path, wait_until="domcontentloaded")
        expect(page.locator(".x-tabrow")).to_be_visible(timeout=CHANGE_TIMEOUT)
        expect(page.locator(".x-finding")).to_have_count(1)
        assert page.locator(".x-finding").inner_text().strip(), path
        controls = page.evaluate("""() => [...document.querySelectorAll('.x-tabrow a, .x-tabrow button, .x-tabrow [role=tab], .x-tabrow input')]
            .filter(e => e.getBoundingClientRect().width > 0).map(e => e.id)""")
        view = path.rsplit("/", 1)[1]
        want = DATA_BUTTONS.get(view)
        if want:
            assert controls[-1:] == [f"data-{view}"], (path, controls)
            controls = controls[:-1]
            btn = page.locator(f"#data-{view}")
            assert btn.inner_text().strip() == "Get this data", path
            box = btn.bounding_box()
            assert box["height"] < 48, (path, box)   # one line: the 40 px button, label unwrapped
            assert btn.get_attribute("href") == want[0], path
        else:
            assert page.locator(".x-databtn").count() == 0, path
        if path not in OVER_TIME_PAGES:
            assert controls == [], (path, controls)
            if want:
                _opens_its_data_page(page, base_url, view, want[0])
            continue
        view = path.rsplit("/", 1)[1]
        assert controls == [f"tab-{view}-now", f"tab-{view}-over"], (path, controls)
        for key, other in (("over", "now"), ("now", "over")):
            page.locator(f"#tab-{view}-{key}").click()
            expect(page.locator(f"#pane-{view}-{key}")).to_be_visible()
            expect(page.locator(f"#pane-{view}-{other}")).to_be_hidden()
        page.locator(f"#tab-{view}-over").click()
        if want:   # the button follows the tab (where the Over time tab has its own data), then back
            assert page.locator(f"#data-{view}").get_attribute("href") == (want[1] or want[0]), path
            page.locator(f"#tab-{view}-now").click()
            assert page.locator(f"#data-{view}").get_attribute("href") == want[0], path
            page.locator(f"#tab-{view}-over").click()
        if path in PANEL_PAGES:   # their controls: test_every_panels_control_has_an_effect_check below
            expect(page.locator(f"#pane-{view}-over svg.x-pn-svg *").first).to_be_attached(timeout=CHANGE_TIMEOUT)
            continue
        expect(page.locator(f"#pane-{view}-over svg.x-ot-svg path").first).to_be_attached(timeout=CHANGE_TIMEOUT)
        if path in ONE_MEASURE:
            assert page.locator(f"#pane-{view}-over button.x-ot-chip").count() == 0 and page.locator(f"#pane-{view}-over .x-ot-chips").count() == 0, path
            expect(page.locator(f"#pane-{view}-over svg.x-ot-svg")).to_contain_text("Total launches, each year")
            continue
        # each set of charts in turn: one on most pages; Missions has two behind its switch, whose buttons each show
        # their own set and hide the other
        switch = page.locator(f"#pane-{view}-over .x-ot-by button")
        assert switch.count() == (2 if view == "missions" else 0), path
        sets = [f"#{b.get_attribute('data-by')}" for b in switch.all()] or [f"#ot-{view}"]
        assert page.locator(f"#pane-{view}-over .x-ot").count() == len(sets), path
        seen = set()
        for k in reversed(range(len(sets))):   # last first, so every click changes something
            if switch.count():
                switch.nth(k).click()
                expect(switch.nth(k)).to_have_attribute("aria-pressed", "true")
                for other in sets:
                    expect(page.locator(other)).to_be_visible(visible=other == sets[k])
            box = page.locator(sets[k])
            chips = box.locator("button.x-ot-chip")
            assert chips.count() == 2, path
            for i in reversed(range(chips.count())):
                chips.nth(i).click()
                expect(chips.nth(i)).to_have_attribute("aria-pressed", "true")
                key = chips.nth(i).get_attribute("data-m")
                if key == "rocket":   # Launches by rocket: its own rows, drawn in the page, in place of the stacked chart
                    expect(box.locator(".x-ot-rk")).to_be_visible()
                    expect(box.locator(".x-ot-wrap")).to_be_hidden()
                    assert box.locator(".x-ot-rk .x-ot-rr[data-r]").count() >= 2, path
                    continue
                expect(box.locator(".x-ot-wrap")).to_be_visible()
                drawn = box.locator("svg.x-ot-svg").inner_html()
                assert drawn not in seen, path
                seen.add(drawn)
                label = {"up": "Total in orbit, each year", "launched": "Total launched, each year",
                         "country": "Total launches, each year"}[key]
                expect(box.locator("svg.x-ot-svg")).to_contain_text(label)
        if want:   # from Over time, the yearly history
            _opens_its_data_page(page, base_url, view, want[1])
    assert page.errors == []


def _opens_its_data_page(page, base_url, view, href):
    """Click "Get this data": the Data section page opens with the filter chosen and its rows counted."""
    with page.expect_navigation():
        page.locator(f"#data-{view}").click()
    assert page.url == base_url + href, (view, page.url)
    expect(page.locator(".dt-count.dt-on")).to_have_count(href.count("="))
    if "?" in href:
        expect(page.get_by_text(re.compile(r"[0-9,]+ rows match your filter")).first).to_be_visible()


# The Over time panels' controls (app/core/explore_panels.py), each kind with the test that checks what it does
PANEL_CONTROLS = {
    r"pn-orbits-(all|working)": "test_orbits_chips_switch_every_text_to_the_chips_set_without_moving_anything",
    r"chart": "test_tabs_switch_by_click_and_the_key_follows_the_year_pointed_at",
    r"spark": "test_tabs_switch_by_click_and_the_key_follows_the_year_pointed_at",
    r"mark": "test_every_breakup_mark_opens_its_bubble_inside_the_chart",
    r"[a-z]+-(all-|working-)?(over|now)-info": "test_the_count_caveats_open_and_close",
    r"link /fleets/[a-z0-9-]+": "tests/app/test_explore_panels.py",
    r"how": "tests/app/test_explore.py",
}
PANEL_CONTROLS_JS = """(view) => [...document.querySelectorAll('#pane-' + view + '-over a[href], #pane-' + view + '-over button,'
    + ' #pane-' + view + '-over [tabindex], #pane-' + view + '-over summary, .x-finding button')].map(e =>
    e.id ? e.id : e.matches('svg.x-pn-svg') ? 'chart' : e.matches('svg.x-pn-spark') ? 'spark' : e.matches('.x-pn-nmk') ? 'mark'
    : e.matches('summary') ? 'how' : e.matches('a') ? 'link ' + e.getAttribute('href') : '(unknown) ' + e.outerHTML.slice(0, 80))"""


def test_every_panels_control_has_an_effect_check(page, base_url):
    """On the five pages drawn with stacked panels: every control a visitor can reach on the Over time tab (and the ⓘ
    beside the head's total) is a kind in PANEL_CONTROLS, which names the test that checks what it does; a chart's
    links open a page that exists."""
    import tests.e2e.test_explore_panels as panel_tests
    from test_journeys import PANEL_PAGES
    for name in PANEL_CONTROLS.values():
        assert "/" in name or callable(getattr(panel_tests, name, None)), name
    for path in sorted(PANEL_PAGES):
        view = path.rsplit("/", 1)[1]
        page.goto(base_url + path + "?view=over-time", wait_until="load")
        expect(page.locator(f"#pane-{view}-over svg.x-pn-svg *").first).to_be_attached(timeout=CHANGE_TIMEOUT)
        for ident in page.evaluate(PANEL_CONTROLS_JS, view):
            assert any(re.fullmatch(p, ident) for p in PANEL_CONTROLS), (path, ident)
            if ident.startswith("link "):
                assert page.request.get(base_url + ident[5:]).status == 200, (path, ident)
    assert page.errors == []


def test_every_fleets_page_control_has_an_effect_check(page, base_url):
    """The Fleets section (/fleets, D-120) is written by the server, not Dash, so its controls are not in the filter
    panel above: every link and button its pages show must be in tests/e2e/test_fleet_pages.py CONTROLS, which names
    the test that checks what it does (and that test must exist)."""
    import tests.e2e.test_fleet_pages as fleet_tests
    from tests.e2e.test_fleet_pages import CONTROLS, CONTROLS_JS
    assert all(callable(getattr(fleet_tests, name, None)) for name in CONTROLS.values())
    for path in ("/fleets", "/fleets#pane-fleet-systems", "/fleets#pane-fleet-operators", "/fleets/starlink",
                 "/fleets/starlink#pane-fleet-over", "/fleets/starlink#pane-fleet-sats", "/fleets/sdcm",
                 "/fleets/operator/spacex", "/fleets/operator/spacex#pane-fleet-over", "/fleets/gps",
                 "/fleets/operator", "/fleets/operator/nro", "/fleets/operator/nro#fleet-table-toggle", "/fleets/operator/contel"):
        page.goto(base_url + path, wait_until="load")
        page.wait_for_timeout(100)
        for ident in page.evaluate(CONTROLS_JS):
            assert any(re.fullmatch(p, ident) for p in CONTROLS), (path, ident)
    assert page.errors == []


PROFILE_CONTROLS_JS = """() => [...new Set([...document.querySelectorAll('main a[href], main button, main select, main input, main canvas[tabindex], main summary')]
  .filter(e => e.getBoundingClientRect().width > 0 && !e.closest('[hidden]'))
  .map(e => e.id || (e.dataset.more ? 'more ' + e.dataset.more : e.closest('[id]').id + ' ' + e.tagName.toLowerCase())))]"""


@pytest.mark.parametrize("slug", ["starlink", "gps", "sdcm", "operator/spacex"])
def test_every_control_on_a_fleets_full_page_has_an_effect_check(page, fleets_url, slug):
    """A fleet's full page (D-134), section by section: every control shown is in tests/e2e/test_fleet_profiles.py or
    test_fleet_pages.py CONTROLS, or is a plain link or a native fold, which can't be dead."""
    import tests.e2e.test_fleet_pages as short
    import tests.e2e.test_fleet_profiles as full
    known = [*short.CONTROLS, *full.CONTROLS]
    assert all(callable(getattr(full, name, None)) for name in full.CONTROLS.values())
    page.goto(f"{fleets_url}/fleets/{slug}", wait_until="load")
    page.wait_for_function("() => window.sattrackFleet && window.sattrackFleet.ready", timeout=CHANGE_TIMEOUT)
    seen = set()
    for tab in page.locator(".fl-tabs [id^=tab-fleet-]").evaluate_all("t => t.map(e => e.id)"):
        page.locator(f"#{tab}").click()
        page.wait_for_timeout(150)
        for ident in page.evaluate(PROFILE_CONTROLS_JS):
            if ident.endswith((" a", " summary")):
                continue
            seen.add(ident)
            assert any(re.fullmatch(p, ident) for p in known), (slug, tab, ident)
    assert len(seen) > (3 if slug.startswith("operator/") else 12) and page.errors == []


def test_every_control_on_the_launches_page_has_an_effect_check(page, base_url):
    """Events > Upcoming launches (D-135): every button, link, choice and field it can show is in tests/e2e/test_launches.py
    CONTROLS, which names the test that checks what it does. Links without an id lead to a page: that file checks each answers."""
    import tests.e2e.test_launches as launch_tests
    assert all(callable(getattr(launch_tests, name, None)) for name in launch_tests.CONTROLS.values())
    seen = set()
    for press in ("list", None, "#launch-rocket-1", "#launch-rockets-all"):   # Coming up, then Rockets and failures (D-143)
        if press == "list":
            page.goto(base_url + "/events/launches", wait_until="domcontentloaded")
            expect(page.locator("#launches-next")).to_be_visible(timeout=CHANGE_TIMEOUT)
        elif press is None:
            page.goto(base_url + "/events/launches/rockets", wait_until="domcontentloaded")
            expect(page.locator(".st-ln-vd h3")).to_be_visible(timeout=CHANGE_TIMEOUT)
        else:
            page.locator(press).click()
        for ident in page.evaluate("""() => [...document.querySelectorAll('#launches-page :is(button, select, input, summary, [tabindex], a[href])')]
                .map(e => e.id || (e.matches('a') ? '' : '(no id) ' + e.outerHTML.slice(0, 90)))"""):
            seen.add(ident)
            assert not ident or any(re.fullmatch(p, ident) for p in launch_tests.CONTROLS), ident
    assert len(seen) > 100 and page.errors == []


def test_every_control_on_the_past_launches_pages_has_an_effect_check(page, base_url):
    """Launches > Every launch, its second view, and pages of launches (D-143): every control shown is in
    tests/e2e/test_launch_history.py CONTROLS, which names the test that checks what it does."""
    import tests.e2e.test_launch_history as past
    assert all(callable(getattr(past, name, None)) for name in past.CONTROLS.values())
    seen = set()
    for path in ("/events/launches/every", "/events/launches/every?q=hubble&year=2022", "/events/launches/every?year=all&group=site",
                 *(f"/events/launches/{s}" for s in past.PAGES)):
        page.goto(base_url + path, wait_until="domcontentloaded")
        past.ready(page)
        for ident in page.evaluate(past.CONTROLS_JS):
            seen.add(ident)
            assert any(re.fullmatch(p, ident) for p in past.CONTROLS), (path, ident)
    assert len(seen) > 45 and page.errors == []


# The top bar's and the footer's controls (D-121: five labels, the Tools menu, the search, the footer's site links), each with the test
# that checks what it does. A control added to either without an entry here fails the coverage check below.
BAR_CONTROLS = {
    "nav-home": "tests/e2e/test_top_bar.py::test_each_label_opens_its_page_lit_with_aria_current",
    "nav-viz": "tests/e2e/test_top_bar.py::test_each_label_opens_its_page_lit_with_aria_current",
    "nav-fleets": "tests/e2e/test_top_bar.py::test_each_label_opens_its_page_lit_with_aria_current",
    "nav-events": "tests/e2e/test_top_bar.py::test_each_label_opens_its_page_lit_with_aria_current",
    "nav-history": "tests/e2e/test_top_bar.py::test_each_label_opens_its_page_lit_with_aria_current",
    "nav-data": "tests/e2e/test_top_bar.py::test_each_label_opens_its_page_lit_with_aria_current",
    "nav-tools": "tests/e2e/test_top_bar.py::test_the_tools_menu_opens_by_click_tap_and_keyboard_and_leads_to_passes",
    "nav-tools-passes": "tests/e2e/test_top_bar.py::test_the_tools_menu_opens_by_click_tap_and_keyboard_and_leads_to_passes",
    "nav-tools-radio": "tests/e2e/test_top_bar.py::test_the_tools_menu_opens_by_click_tap_and_keyboard_and_leads_to_passes",
    "nav-why": "tests/e2e/test_top_bar.py::test_each_label_opens_its_page_lit_with_aria_current",
    "nav-etc": "tests/e2e/test_top_bar.py::test_the_tools_menu_opens_by_click_tap_and_keyboard_and_leads_to_passes",
    "nav-etc-passes": "tests/e2e/test_top_bar.py::test_the_tools_menu_opens_by_click_tap_and_keyboard_and_leads_to_passes",
    "nav-etc-radio": "tests/e2e/test_top_bar.py::test_the_tools_menu_opens_by_click_tap_and_keyboard_and_leads_to_passes",
    "nav-etc-data": "tests/e2e/test_top_bar.py::test_the_tools_menu_opens_by_click_tap_and_keyboard_and_leads_to_passes",
    "foot-for": "tests/e2e/test_top_bar.py::test_the_footers_links_lead_somewhere",
    "top-search-input": "tests/e2e/test_top_bar.py::test_search_finds_a_fleet_a_page_and_a_satellite",
    "top-search-open": "tests/e2e/test_top_bar.py::test_search_finds_a_fleet_a_page_and_a_satellite",
    "foot-sources": "tests/e2e/test_top_bar.py::test_the_footers_links_lead_somewhere",
    "foot-faq": "tests/e2e/test_top_bar.py::test_the_footers_links_lead_somewhere",
    "foot-about": "tests/e2e/test_top_bar.py::test_the_footers_links_lead_somewhere",
    "foot-privacy": "tests/e2e/test_top_bar.py::test_the_footers_links_lead_somewhere",
    "foot-data-docs": "tests/e2e/test_top_bar.py::test_the_footers_links_lead_somewhere",
    "foot-changelog": "tests/e2e/test_top_bar.py::test_the_footers_links_lead_somewhere",
    "foot-issues": "tests/e2e/test_top_bar.py::test_the_footers_links_lead_somewhere",
    "app-version": "tests/app/test_version.py::test_footer_is_on_every_page_and_links_to_the_changelog",   # D-066
}
# The labels' preview menus (owner, 24 Dec 2026): each chevron and each entry (the fleets in them come from the data, so
# they are matched by their ids' pattern) open by mouse, keyboard and touch in these two tests
PREVIEW_TESTS = ("tests/e2e/test_top_bar.py::test_the_preview_menus_open_by_mouse_and_keyboard",
                 "tests/e2e/test_top_bar.py::test_the_preview_menus_open_by_touch_on_a_tablet_and_never_on_a_phone")
PREVIEW_ID = re.compile(r"^nav-(why|fleets|events|history|data)-(more|pv-[a-z0-9-]+)$")


def bar_check(ident):
    """The test that checks a bar or footer control, or None."""
    if ident in BAR_CONTROLS:
        return BAR_CONTROLS[ident]
    return PREVIEW_TESTS[0] if PREVIEW_ID.match(ident) else None


BAR_CONTROLS_JS = """() => [...document.querySelectorAll('nav.st-topbar a[href], nav.st-topbar button, nav.st-topbar input,'
    + ' nav.st-topbar summary, #app-footer a[href], #app-footer button')].map(e => e.id || '(no id) ' + e.outerHTML.slice(0, 80))"""


@pytest.mark.parametrize("width", [1366, 390])
def test_every_bar_and_footer_control_has_an_effect_check(browser, orbit_url, width):
    """On a Dash page and the server-written pages, at a laptop's and a phone's width: every control in the top bar
    and the footer is in BAR_CONTROLS, which names the test that checks what it does (the file and the test exist).
    One menu is left (D-121): Tools, its button and its one entry; no <summary>. Run as production is configured, with
    Orbit changes switched on (SATTRACK_ORBIT_CHANGES=1), so the Events preview lists it."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    for where in set(BAR_CONTROLS.values()) | set(PREVIEW_TESTS):
        path, _, name = where.partition("::")
        text = (root / path).read_text(encoding="utf-8")
        assert not name or f"def {name}(" in text, where
    context = browser.new_context(viewport={"width": width, "height": 900})
    try:
        pg = context.new_page()
        seen = set()
        for path in ("/sources", "/fleets", "/fleets/starlink", "/satellite/25544"):
            pg.goto(orbit_url + path, wait_until="load")
            if pg.locator("#nav-viz").count() == 0:   # an object the sample lacks: its 404 page still has the bar
                expect(pg.locator("#nav-viz")).to_be_attached(timeout=CHANGE_TIMEOUT)
            expect(pg.locator("#top-search-open")).to_be_attached(timeout=CHANGE_TIMEOUT)
            expect(pg.locator("#app-footer a").first).to_be_attached(timeout=CHANGE_TIMEOUT)
            found = pg.evaluate(BAR_CONTROLS_JS)
            for ident in found:
                assert bar_check(ident), (path, ident)
            seen |= set(found)
        assert set(BAR_CONTROLS) <= seen   # and every entry is a control somewhere
        assert {f"nav-{k}-pv-all" for k in ("fleets", "events", "history")} <= seen   # the preview menus
        assert {"nav-data-pv-datasets", "nav-data-pv-dictionary", "nav-data-pv-sources"} <= seen   # the Data menu: data_links() alone
        assert {"nav-events-pv-launches", "nav-events-pv-soon", "nav-events-pv-history", "nav-events-pv-close-passes",
                "nav-events-pv-orbit-changes"} <= seen   # every kind of event, as on /events (orbit changes is live)
    finally:
        context.close()
