"""Callback tests: the filter panel (app/callbacks/callback_filters.py), through /_dash-update-component, starting
from the page's own panel values.

Scope: the filter-spec store and Space junk mode (3.3a); the live count, the type switches' "matching / total", the
zero-match hints, the chips, Clear all and the "More filters" rows (3.3b), with counts from plain pandas over the
sample's objects dataset; the search lists are set once in the layout (Q8 S2); the collapse and fold buttons.
"""
import pytest

from _support import ALL_ORBITS, expected_object_count, objects_sample, split_outputs

SEARCH_NAME, SEARCH_ID = "satname-filter-dropdown", "satcatid-filter-dropdown"


@pytest.fixture(scope="module")
def objects():
    return objects_sample()


def test_the_page_carries_no_search_list(callbacks, dependencies):
    """D-052 (owner, 27 Nov 2026): the ~40,000 dropdown options went; the list comes from /data/search.json
    (tests/app/test_search_index.py). The picked satellite is a hidden value no callback rebuilds."""
    outputs = {o for d in dependencies for o in d["output"].strip(".").split("...")}
    assert not {o for o in outputs if o.endswith(".options") and o.split(".")[0] in (SEARCH_NAME, SEARCH_ID)}
    for cid in (SEARCH_NAME, SEARCH_ID):
        assert callbacks.initial(cid, "options") is None and callbacks.initial(cid, "type") == "hidden"


def test_picked_satellite_chip_shows_its_name(callbacks, sample_df):
    row = sample_df.iloc[0]
    status, out = callbacks.call("filter-count", f"{SEARCH_ID}.value", **{f"{SEARCH_ID}.value": str(row.SatCatId)})
    assert status == 200
    assert out["chip-satcatid-text.children"] == f"{row.ObjectName} (SATCAT number {row.SatCatId})"


def test_panel_strip_button(callbacks):
    """Desktop: the fold button adds st-panel-folded to the tracker row and takes it off again, keeping the
    row's other classes; the chevron points the way the panel will move."""
    def press(row_class):
        return callbacks.call("tracker-row", "panel-strip-toggle.n_clicks",
                              **{"panel-strip-toggle.n_clicks": 1, "tracker-row.className": row_class})
    base = "g-2 g-md-3 st-tracker-row"
    assert press(base) == (200, {"tracker-row.className": base + " st-panel-folded",
                                 "panel-strip-icon.className": "st-icon st-icon-chevron-right"})
    assert press(base + " st-panel-folded") == (200, {"tracker-row.className": base,
                                                      "panel-strip-icon.className": "st-icon st-icon-chevron-left"})


def test_collapse_button_runs_in_the_browser(dependencies):
    """Owner, 27 Nov 2026: opening Filters on a phone waited for a server round trip. The sheet (D-072) opens and
    closes in the browser: Filters, Done and the colour button (which also picks the Colour tab), and the tabs. The
    browser journeys use them (tests/e2e/test_panel_tabs.py)."""
    toggle = [d for d in dependencies if split_outputs(d["output"])[0][0] == "filter-collapse"]
    assert len(toggle) == 1 and toggle[0].get("clientside_function")
    assert {o[0] for o in split_outputs(toggle[0]["output"])} == {"filter-collapse", "toggle-filters", "panel-tab"}
    assert [x["id"] for x in toggle[0]["inputs"]] == ["toggle-filters", "sheet-done", "bar-colour-btn",
                                                       "panel-tab-filter", "panel-tab-colour", "panel-tab-find"]
    panes = [d for d in dependencies if split_outputs(d["output"])[0][0] == "panel-pane-filter"]
    assert len(panes) == 1 and panes[0].get("clientside_function")
    assert [x["id"] for x in panes[0]["inputs"]] == ["panel-tab"]
    assert {o[0] for o in split_outputs(panes[0]["output"])} == {
        "panel-pane-filter", "panel-pane-colour", "panel-pane-find",
        "panel-tab-filter", "panel-tab-colour", "panel-tab-find"}


def test_panel_opens_on_the_filter_tab(callbacks):
    """D-072: the Filter tab shows first, every control is in the page whichever tab shows, and the Colour tab and the
    phones' colour button are offered (the viewer is always on since D-080, so they always colour something)."""
    assert callbacks.initial("panel-tab", "data") == "filter"
    assert callbacks.initial("panel-pane-filter", "hidden") is False
    assert callbacks.initial("panel-pane-colour", "hidden") is True and callbacks.initial("panel-pane-find", "hidden") is True
    assert callbacks.initial("panel-tab-filter", "aria-selected") == "true"
    assert not callbacks.initial("panel-tab-colour", "hidden")
    assert not callbacks.initial("bar-colour-btn", "hidden")
    assert not callbacks.initial("type-filter", "hidden")   # the type switches and junk mode, which every view shows
    assert callbacks.initial("panel-tab-badge", "hidden") is True   # nothing changed yet
    for cid in ("status-filter-checkbox", "orbit-filter-checkbox", "sat-search", "colour-by", "colour-by-orbit", "colour-key"):
        assert cid in callbacks.components
    # the sample is schema 4 (D-073): Operator is offered
    assert callbacks.initial("colour-by-operator", "hidden") is False


def test_filter_tab_badge_and_phone_bar_follow_the_controls(callbacks, objects):
    """The Filter tab's badge counts the controls changed from the opening values (here status and orbit: 2), and
    the phones' bar shows the count, from plain pandas like the panel's own count."""
    values = {"status-filter-checkbox.value": "Inactive", "orbit-filter-checkbox.value": ["LEO"]}
    status, out = callbacks.call("filter-count", "status-filter-checkbox.value", **values)
    assert status == 200
    assert out["panel-tab-badge.children"] == "2" and out["panel-tab-badge.hidden"] is False
    shown = objects[(objects.object_type == "PAYLOAD") & (objects.operational_status == "Inactive")
                    & (objects.orbit_class == "LEO")]
    texts = [c["props"]["children"] for c in out["filter-count-bar.children"]]
    assert texts[0] == f"{len(shown):,}"
    status, out = callbacks.call("filter-count", "status-filter-checkbox.value")
    assert out["panel-tab-badge.hidden"] is True


# ---- The filter-spec store and Space junk mode (roadmap 3.3a) ----------------------------------------------------

SPEC = "filter-spec"
CONTROLS_OUT = "junk-mode-switch"   # panel_controls: junk mode, chip removal, Clear all
TYPES, JUNK, STATUS, BEFORE = ("type-filter-checkbox.value", "junk-mode-switch.value", "status-filter-checkbox.value",
                               "status-before-junk.data")
ALL_ORBIT_CLASSES = ALL_ORBITS


def year_range(callbacks):
    return [int(y) for y in callbacks.initial("launchyear-filter-slider", "value")]


def test_filter_spec_starts_with_every_active_payload(callbacks):
    """The page opens on every active payload in any orbit class (owner, 26 Nov 2026), rendered into the store."""
    lo, hi = year_range(callbacks)
    assert callbacks.initial(SPEC, "data") == {"version": 1, "clauses": [
        {"field": "object_type", "op": "in", "value": ["PAYLOAD"]},
        {"field": "operational_status", "op": "in", "value": ["Active"]},
        {"field": "orbit_class", "op": "in", "value": ALL_ORBIT_CLASSES},
        {"field": "launch_year", "op": "between", "value": {"min": lo, "max": hi}},
    ]}


def test_filter_spec_follows_the_controls(callbacks):
    status, out = callbacks.call(SPEC, TYPES, **{TYPES: ["DEBRIS", "PAYLOAD"], STATUS: "All",
                                                 "orbit-filter-checkbox.value": ["LEO"],
                                                 "owner-filter-multi-dropdown.value": ["France", "Unknown"]})
    assert status == 200
    lo, hi = year_range(callbacks)
    assert out[f"{SPEC}.data"] == {"version": 1, "clauses": [
        {"field": "object_type", "op": "in", "value": ["PAYLOAD", "DEBRIS"]},          # display order
        {"field": "operational_status", "op": "in", "value": ["Active", "Inactive", None]},
        {"field": "orbit_class", "op": "in", "value": ["LEO"]},
        {"field": "launch_year", "op": "between", "value": {"min": lo, "max": hi}},
        {"field": "owner_country", "op": "in", "value": ["France", None]},             # "Unknown" is null (D-032)
    ]}


def test_no_type_ticked_selects_nothing(callbacks):
    status, out = callbacks.call(SPEC, TYPES, **{TYPES: []})
    assert status == 200 and out[f"{SPEC}.data"] is None


def test_junk_mode_on_adds_the_junk_types_and_inactive_then_off_restores(callbacks):
    status, on = callbacks.call(CONTROLS_OUT, JUNK, **{JUNK: True, TYPES: ["PAYLOAD"], STATUS: "Active"})
    assert status == 200
    assert on[TYPES] == ["PAYLOAD", "ROCKET BODY", "DEBRIS"]
    assert on[STATUS] == "All"                            # rocket bodies and debris are always Inactive (D-053)
    assert on[BEFORE] == "Active"
    assert JUNK not in on                                 # the switch keeps the value the user gave it

    status, off = callbacks.call(CONTROLS_OUT, JUNK, **{JUNK: False, TYPES: on[TYPES], STATUS: on[STATUS],
                                                             BEFORE: on[BEFORE]})
    assert status == 200
    assert off[TYPES] == ["PAYLOAD"] and off[STATUS] == "Active" and off[BEFORE] is None


def test_ticking_both_junk_types_turns_the_switch_on_without_touching_status(callbacks):
    status, out = callbacks.call(CONTROLS_OUT, TYPES,
                                 **{JUNK: False, TYPES: ["PAYLOAD", "ROCKET BODY", "DEBRIS"], STATUS: "Active"})
    assert status == 200
    assert out[JUNK] is True and STATUS not in out and TYPES not in out


def test_unticking_one_junk_type_turns_the_switch_off(callbacks):
    status, out = callbacks.call(CONTROLS_OUT, TYPES,
                                 **{JUNK: True, TYPES: ["PAYLOAD", "DEBRIS"], STATUS: "All", BEFORE: "Active"})
    assert status == 200
    assert out[JUNK] is False and out[BEFORE] is None and STATUS not in out


def test_a_type_change_that_keeps_the_switch_state_changes_nothing(callbacks):
    status, _ = callbacks.call(CONTROLS_OUT, TYPES, **{JUNK: False, TYPES: ["DEBRIS"]})
    assert status == 204


# ---- What the panel shows (roadmap 3.3b) ---------------------------------------------------------------------------

SUMMARY = "filter-count"   # update_panel_summary's first output
CHIP_NAMES = ["types", "status", "orbit", "satname", "satcatid", "owner", "launchvehicle", "purpose", "constellation",
              "system", "operator", "year"]


def text(children):
    """Visible text of rendered Dash children (dicts from the JSON response, strings or lists)."""
    if children is None:
        return ""
    if isinstance(children, (str, int, float)):
        return str(children)
    if isinstance(children, list):
        return "".join(text(c) for c in children)
    if isinstance(children, dict):
        return text(children.get("props", {}).get("children"))
    return text(getattr(children, "children", None))   # a component from the layout


def summary(callbacks, **values):
    changed = next(iter(values), STATUS)
    status, out = callbacks.call(SUMMARY, changed, **values)
    assert status == 200
    return out


def type_cells(out):
    """object type -> (matching, total) from the type switches' options."""
    cells = {}
    for opt in out["type-filter-checkbox.options"]:
        m, total = text(opt["label"]["props"]["children"][1]).split(" / ")
        cells[opt["value"]] = (int(m.replace(",", "")), int(total.replace(",", "")))
    return cells


def shown_chips(out):
    return {n: out[f"chip-{n}-text.children"] for n in CHIP_NAMES if not out[f"chip-{n}.hidden"]}


def test_page_opens_with_the_count_of_active_payloads(callbacks, objects):
    """Rendered into the page (no callback at load): the active payloads, out of every object (the payloads-only total
    went with the Plotly views, D-080)."""
    n = expected_object_count(objects)
    assert text(callbacks.initial(SUMMARY, "children")) == f"{n:,}of {len(objects):,} objects"
    assert n > 0


@pytest.mark.parametrize("values, expect", [
    ({STATUS: "All"}, dict(status="All")),
    ({STATUS: "Inactive", TYPES: ["DEBRIS", "ROCKET BODY"]}, dict(status="Inactive", types=["DEBRIS", "ROCKET BODY"])),
    ({"orbit-filter-checkbox.value": ["LEO"], STATUS: "All", TYPES: ["PAYLOAD", "DEBRIS"]},
     dict(status="All", orbit=["LEO"], types=["PAYLOAD", "DEBRIS"])),
    ({"launchyear-filter-slider.value": [2000, 2015]}, dict(year=[2000, 2015])),
    ({"orbit-filter-checkbox.value": []}, dict(orbit=[])),
    ({TYPES: []}, dict(types=[])),
], ids=["all-status", "junk-inactive", "leo", "years", "no-orbit", "no-type"])
def test_count_and_type_counts_follow_the_controls(callbacks, objects, values, expect):
    out = summary(callbacks, **values)
    n = expected_object_count(objects, **expect)
    assert text(out[f"{SUMMARY}.children"]) == f"{n:,}of {len(objects):,} objects"
    others = {k: v for k, v in expect.items() if k != "types"}
    for t, (m, total) in type_cells(out).items():
        assert m == expected_object_count(objects, **{**others, "types": [t]}), t   # matching the other filters
        assert total == int((objects["object_type"] == t).sum()), t


def test_count_equals_the_store_spec_on_the_server(callbacks, app_module):
    """Q4: the count is the filter-spec store's spec, applied to the filter table."""
    from app.core import filter_spec
    from app.core.state import get_app_data
    values = {STATUS: "All", TYPES: ["PAYLOAD", "ROCKET BODY"], "orbit-filter-checkbox.value": ["LEO", "MEO"]}
    spec = callbacks.spec_for(values)
    table = get_app_data()["filter"]["table"]
    out = summary(callbacks, **values)
    assert text(out[f"{SUMMARY}.children"]).startswith(f"{int(filter_spec.apply(spec, table).sum()):,}of")


def test_a_shown_type_matching_nothing_says_why(callbacks, objects):
    assert expected_object_count(objects, status="Active", types=["DEBRIS"]) == 0     # the sample's debris: all Inactive
    out = summary(callbacks, **{TYPES: ["PAYLOAD", "DEBRIS"]})
    assert [text(h) for h in out["type-hint.children"]] == ["Debris: 0 match, because status is Active."]
    out = summary(callbacks, **{TYPES: ["DEBRIS"], STATUS: "All", "launchyear-filter-slider.value": [1958, 1958]})
    assert expected_object_count(objects, status="All", types=["DEBRIS"], year=[1958, 1958]) == 0
    assert [text(h) for h in out["type-hint.children"]] == ["Debris: 0 match the other filters."]
    assert summary(callbacks, **{STATUS: "All"})["type-hint.children"] == []


def test_chips_show_what_narrows_and_rows_show_their_values(callbacks):
    start = callbacks.initial
    assert {n: start(f"chip-{n}-text", "children") for n in CHIP_NAMES if not start(f"chip-{n}", "hidden")} == {
        "types": "Payloads", "status": "Active"}
    assert start("filter-clear-all", "hidden") is True          # nothing differs from the opening values
    out = summary(callbacks, **{
        STATUS: "All", TYPES: ["PAYLOAD", "DEBRIS"], "orbit-filter-checkbox.value": ["GEO", "LEO"],
        "owner-filter-multi-dropdown.value": ["France", "Japan", "Unknown"], "purpose-filter-multi-dropdown.value":
        ["Navigation"], "launchyear-filter-slider.value": [1990, 2005], f"{SEARCH_ID}.value": "25544"})
    assert shown_chips(out) == {
        "types": "Payloads, Debris", "orbit": "Orbit: LEO, GEO", "satcatid": "SATCAT number: 25544",
        "owner": "Owner: France +2", "purpose": "Purpose: Navigation", "year": "Launch year: 1990–2005"}
    assert out["filter-clear-all.hidden"] is False
    assert [out[f"more-{r}-summary.children"] for r in ("owner", "launchvehicle", "purpose", "year")] == [
        "France +2", "Any", "Navigation", "1990–2005"]
    assert [out[f"more-{r}-summary.children"] for r in ("constellation", "system")] == ["Any", "Any"]


def test_more_filters_rows_start_closed_saying_any(callbacks):
    """Each "More filters" row is in the page as it opens (no callback at load): a native <details>, closed, so its
    control is hidden until the row is opened, with a <summary> first, which is what a click and the keyboard (Enter)
    open and close in any browser, and its value beside the name: "Any" for the lists while nothing is picked.
    From tests/e2e/test_viewer.py's test_more_filters_rows_show_their_values (31 Dec 2026, D-145: text and markup the
    server renders are checked here); a real click opening the Owner row and its list is
    tests/e2e/test_journeys.py's test_open_owner_list_stays_inside_the_panel."""
    from dash import html
    from app.helper.helper__filter_display import ROWS
    controls = {"owner": "owner-filter-multi-dropdown", "launchvehicle": "launchvehicle-filter-multi-dropdown",
                "purpose": "purpose-filter-multi-dropdown", "constellation": "constellation-filter-multi-dropdown",
                "system": "system-filter-multi-dropdown", "operator": "operator-filter-multi-dropdown",
                "year": "launchyear-filter-slider"}
    assert set(controls) == set(ROWS), "a new More filters row: name its control here"
    from _support import walk_components
    for name, control in controls.items():
        row = callbacks.components[f"more-{name}"]
        assert isinstance(row, html.Details) and not getattr(row, "open", None), name        # closed until opened
        head, body = row.children
        assert isinstance(head, html.Summary), name                                          # the browser's own toggle
        assert callbacks.components[f"more-{name}-summary"] in list(walk_components(head)), name
        assert control in {getattr(c, "id", None) for c in walk_components(body)}, name      # its control is inside it
        if name != "year":
            assert callbacks.initial(f"more-{name}-summary", "children") == "Any", name
    assert callbacks.initial("more-owner-summary", "children") == "Any"


@pytest.mark.parametrize("chip, control, widened", [
    ("status", STATUS, "All"),
    ("orbit", "orbit-filter-checkbox.value", ALL_ORBITS),
    ("owner", "owner-filter-multi-dropdown.value", []),
    ("satcatid", f"{SEARCH_ID}.value", None),
])
def test_a_chips_remove_button_widens_only_its_control(callbacks, chip, control, widened):
    status, out = callbacks.call(CONTROLS_OUT, f"chip-x-{chip}.n_clicks", **{f"chip-x-{chip}.n_clicks": 1})
    assert status == 200
    assert out == {control: widened}


def test_clear_all_restores_the_opening_values(callbacks):
    status, out = callbacks.call(CONTROLS_OUT, "filter-clear-all.n_clicks", **{
        "filter-clear-all.n_clicks": 1, JUNK: True, TYPES: ["DEBRIS"], STATUS: "Inactive", BEFORE: "Active"})
    assert status == 200
    lo, hi = year_range(callbacks)
    assert out == {JUNK: False, TYPES: ["PAYLOAD"], STATUS: "Active", BEFORE: None,
                   "orbit-filter-checkbox.value": ALL_ORBITS, f"{SEARCH_NAME}.value": None, f"{SEARCH_ID}.value": None,
                   "owner-filter-multi-dropdown.value": [], "launchvehicle-filter-multi-dropdown.value": [],
                   "purpose-filter-multi-dropdown.value": [], "launchyear-filter-slider.value": [lo, hi],
                   "constellation-filter-multi-dropdown.value": [], "system-filter-multi-dropdown.value": [],
                   "system-primary-switch.value": False, "stations-only-switch.value": False,
                   "operator-filter-multi-dropdown.value": []}


def test_search_list_follows_the_picked_value_in_the_browser(dependencies):
    """The search list (assets/07_search.js) is told when the picked satellite changes elsewhere (a chip's x, Clear
    all) by a clientside callback into "sat-search"; the browser journeys check the list itself."""
    sync = [d for d in dependencies if split_outputs(d["output"])[0][0] == "sat-search"]
    assert len(sync) == 1 and sync[0].get("clientside_function")
    assert [f"{i['id']}.{i['property']}" for i in sync[0]["inputs"]] == [f"{SEARCH_ID}.value"]


# ---- Constellations and satellite systems (roadmap 3.14, D-047) --------------------------------------------------

CONSTELLATION, SYSTEM, PRIMARY = ("constellation-filter-multi-dropdown.value", "system-filter-multi-dropdown.value",
                                  "system-primary-switch.value")


def count_of(out):
    """Payloads matching the filters (the type switch's "matching" figure)."""
    return type_cells(out)["PAYLOAD"][0]


def groupings(objects):
    """From the sample's objects, with plain pandas: a constellation with members, and a system some object belongs
    to without it being that object's primary system (a hosted payload), so the switch changes the result."""
    constellation = objects["satellite_constellation_name"].dropna().value_counts().index[0]
    hosted = objects[objects.apply(lambda r: isinstance(r["satellite_system_names"], list) and any(
        s != r["primary_satellite_system_name"] for s in r["satellite_system_names"]), axis=1)]
    system = next(s for r in hosted.itertuples() for s in r.satellite_system_names if s != r.primary_satellite_system_name)
    return constellation, system


def test_group_dropdowns_list_the_datasets_own_values(callbacks, objects):
    constellations = sorted(objects["satellite_constellation_name"].dropna().unique())
    systems = sorted({s for v in objects["satellite_system_names"] if isinstance(v, list) for s in v})
    assert callbacks.initial("constellation-filter-multi-dropdown", "options") == constellations
    assert callbacks.initial("system-filter-multi-dropdown", "options") == systems
    assert len(constellations) > 0 and len(systems) > 0
    assert callbacks.initial("system-primary-switch", "value") is False


def test_constellation_and_system_go_into_the_spec(callbacks, objects):
    constellation, system = groupings(objects)
    status, out = callbacks.call(SPEC, CONSTELLATION, **{CONSTELLATION: [constellation]})
    assert status == 200
    assert out[f"{SPEC}.data"]["clauses"][-1] == {"field": "satellite_constellation_name", "op": "in",
                                                  "value": [constellation]}
    status, out = callbacks.call(SPEC, SYSTEM, **{SYSTEM: [system]})
    assert out[f"{SPEC}.data"]["clauses"][-1] == {"field": "satellite_system_names", "op": "contains_any",
                                                  "value": [system]}
    status, out = callbacks.call(SPEC, PRIMARY, **{SYSTEM: [system], PRIMARY: True})
    assert out[f"{SPEC}.data"]["clauses"][-1] == {"field": "primary_satellite_system_name", "op": "in",
                                                  "value": [system]}
    status, out = callbacks.call(SPEC, PRIMARY, **{PRIMARY: True})             # the switch alone filters nothing
    assert all(c["field"] != "primary_satellite_system_name" for c in out[f"{SPEC}.data"]["clauses"])


def test_group_filters_count_chip_and_row(callbacks, objects):
    """The live count for a constellation and for a system (every member, then built-for only), worked out here with
    plain pandas; the chip and the row name what filters."""
    constellation, system = groupings(objects)
    base = (objects["object_type"] == "PAYLOAD") & objects["orbit_class"].isin(ALL_ORBITS) & objects["launch_year"].notna()
    everything = {STATUS: "All"}

    out = summary(callbacks, **{**everything, CONSTELLATION: [constellation]})
    want = int((base & (objects["satellite_constellation_name"] == constellation)).sum())
    assert want > 0 and count_of(out) == want
    assert shown_chips(out)["constellation"] == f"Constellation: {constellation}"
    assert out["more-constellation-summary.children"] == constellation

    member = objects["satellite_system_names"].map(lambda v: isinstance(v, list) and system in v)
    out = summary(callbacks, **{**everything, SYSTEM: [system]})
    any_member = int((base & member).sum())
    assert count_of(out) == any_member
    assert shown_chips(out)["system"] == f"Satellite systems: {system}"

    out = summary(callbacks, **{**everything, SYSTEM: [system], PRIMARY: True})
    built_for = int((base & (objects["primary_satellite_system_name"] == system)).sum())
    assert count_of(out) == built_for and built_for < any_member
    assert shown_chips(out)["system"] == f"Primary satellite system: {system}"
    assert out["more-system-summary.children"] == system


@pytest.mark.parametrize("chip, control", [("constellation", CONSTELLATION), ("system", SYSTEM)])
def test_a_group_chips_remove_button_clears_only_its_dropdown(callbacks, chip, control):
    status, out = callbacks.call(CONTROLS_OUT, f"chip-x-{chip}.n_clicks", **{f"chip-x-{chip}.n_clicks": 1})
    assert status == 200 and out == {control: []}


# ---- Operators (D-120 as built, 24 Dec 2026: the Fleets operator pages open the tracker on one) --------------------

OPERATOR = "operator-filter-multi-dropdown.value"


def test_the_operator_filter_goes_into_the_spec_and_counts(callbacks, objects):
    """The Operator row lists the dataset's operator groups; picking one adds an "in" clause on current_operator_group_name (today's operator) and
    the live count, chip and row follow (worked out here with plain pandas)."""
    operators = sorted(objects["current_operator_group_name"].dropna().unique(), key=lambda v: (v.lower(), v))
    assert callbacks.initial("operator-filter-multi-dropdown", "options") == operators
    name = objects.loc[objects["object_type"] == "PAYLOAD", "current_operator_group_name"].value_counts().index[0]
    status, out = callbacks.call(SPEC, OPERATOR, **{OPERATOR: [name]})
    assert status == 200
    assert {"field": "current_operator_group_name", "op": "in", "value": [name]} in out[f"{SPEC}.data"]["clauses"]
    base = (objects["object_type"] == "PAYLOAD") & objects["orbit_class"].isin(ALL_ORBITS) & objects["launch_year"].notna()
    out = summary(callbacks, **{STATUS: "All", OPERATOR: [name]})
    want = int((base & (objects["current_operator_group_name"] == name)).sum())
    assert want > 0 and count_of(out) == want
    assert shown_chips(out)["operator"] == f"Operator: {name}"
    assert out["more-operator-summary.children"] == name
