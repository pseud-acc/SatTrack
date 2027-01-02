"""E2E: the List tab on AG Grid Community (roadmap 2.4, D-105), the owner's round-13 design (export B, phone cards).

Every control the List tab shows outside the grid's cells is used here as a visitor would (test_production_controls
checks the list of them): the search and its clear button, the three column filters ("Show (any of)", "Contains",
From / To), the chips and Clear all, sorting by a header, the ⋯ menu (Columns…, Row height, Copy the citation),
the export sheet (Rows, Columns, the preview, Download, closing it), a row opening the object on the globe, and on a
phone the card per object, Sort… and the bottom sheet.

Expected rows come from the grid's own row data filtered here in Python by the documented rules (app/core/list_view.py
module docstring), never from the page's code; the file "As filtered" must hold exactly the rows the grid shows.
"""
import io
import re
from pathlib import Path

import pandas as pd
import pytest
from playwright.sync_api import expect

from test_journeys import open_pane, TIMEOUT, open_list, open_tracker

ALL_ROWS = "() => { const out = []; window.sattrackList.api.forEachNode(n => out.push(n.data)); return out; }"
SHOWN_IDS = ("() => { const out = []; window.sattrackList.api.forEachNodeAfterFilterAndSort(n => out.push(n.data.id));"
             " return out; }")
COUNT = "#list-count"


@pytest.fixture
def page(warm_page):
    return warm_page


def tracker_list(page, base_url, junk=True):
    open_tracker(page, base_url)
    if junk:   # every type, so the filters have debris and rocket bodies to work on
        open_pane(page, "filter")
        page.get_by_label("Space junk mode").check()
    open_list(page)
    if junk:
        page.wait_for_function("() => window.sattrackList.api.getDisplayedRowCount() > 0 && "
                               "new Set((() => { const t = []; window.sattrackList.api.forEachNode(n => t.push(n.data.type)); return t; })()).size > 1",
                               timeout=TIMEOUT)


def low(v):
    return "" if v is None else str(v).lower()


def search_pass(r, q):
    return (q in low(r["name"]) or q in str(r["id"]) or q in low(r["owner"]) or q in low(r["op"])
            or q in low(r["cons"]))


def open_filter(page, col):
    page.locator(f'#satellite-list .ag-header-cell[col-id="{col}"] .ag-header-cell-filter-button').click()
    expect(page.locator(".st-lg-filter")).to_be_visible()


def close_filter(page):
    page.keyboard.press("Escape")
    expect(page.locator(".st-lg-filter")).to_have_count(0)


def expect_shown(page, want_ids):
    expect(page.locator(COUNT)).to_contain_text(f"{len(want_ids):,} of", timeout=TIMEOUT)
    assert sorted(page.evaluate(SHOWN_IDS)) == sorted(want_ids)


def test_search_column_filters_chips_and_clear_all(page, base_url):
    tracker_list(page, base_url)
    rows = page.evaluate(ALL_ROWS)
    total = len(rows)
    expect(page.locator(COUNT)).to_have_text(f"{total:,} of {total:,} objects")
    # the search: name, NORAD id, owner, operator or constellation, trimmed, any case
    page.locator("#list-search").fill("  DEB ")
    step = [r for r in rows if search_pass(r, "deb")]
    assert 0 < len(step) < total
    expect_shown(page, [r["id"] for r in step])
    expect(page.locator("#list-chips")).to_contain_text("Search: DEB")
    # Show (any of): the orbit class, LEO only
    open_filter(page, "orbit")
    page.locator(".st-lg-filter .st-lg-segb", has_text="LEO").click()
    close_filter(page)
    step = [r for r in step if r["orbit"] == "LEO"]
    expect_shown(page, [r["id"] for r in step])
    # From / To: height from 700 km, both ends included
    open_filter(page, "alt")
    page.get_by_label("Height (km) from").fill("700")
    close_filter(page)
    step = [r for r in step if r["alt"] is not None and r["alt"] >= 700]
    assert step
    expect_shown(page, [r["id"] for r in step])
    # Contains: the owner
    owner = step[0]["owner"]
    word = owner.split()[0][:4]
    open_filter(page, "owner")
    page.get_by_label("Owner contains").fill(word.upper())
    close_filter(page)
    step = [r for r in step if word.lower() in low(r["owner"])]
    expect_shown(page, [r["id"] for r in step])
    chips = page.locator("#list-chips .st-lg-chip")
    expect(chips).to_have_count(4)
    # removing a chip removes that filter only
    page.locator("#list-chips .st-lg-chip", has_text="Height").get_by_role("button").click()
    expect(chips).to_have_count(3)
    back = [r for r in rows if search_pass(r, "deb") and r["orbit"] == "LEO" and word.lower() in low(r["owner"])]
    expect_shown(page, [r["id"] for r in back])
    # Clear all: every filter and the search
    page.get_by_role("button", name="Clear all").click()
    expect(page.locator(COUNT)).to_have_text(f"{total:,} of {total:,} objects")
    expect(page.locator("#list-search")).to_have_value("")
    expect(page.locator("#list-chips")).to_be_hidden()
    # the search's own clear button
    page.locator("#list-search").fill("starlink")
    expect(page.locator("#list-search-clear")).to_be_visible()
    page.locator("#list-search-clear").click()
    expect(page.locator(COUNT)).to_have_text(f"{total:,} of {total:,} objects")
    assert page.errors == []


def test_a_header_sorts_and_the_launch_filter_uses_the_year(page, base_url):
    tracker_list(page, base_url)
    rows = page.evaluate(ALL_ROWS)
    page.locator('#satellite-list .ag-header-cell[col-id="alt"] .ag-header-cell-label').click()
    heights = [r for r in page.evaluate(
        "() => { const o = []; window.sattrackList.api.forEachNodeAfterFilterAndSort(n => o.push(n.data.alt)); return o; }")
        if r is not None]
    assert heights == sorted(heights)
    open_filter(page, "launch")
    page.get_by_label("Launch date from year").fill("2020")
    page.get_by_label("Launch date to year").fill("2022")
    close_filter(page)
    want = [r["id"] for r in rows if r["launch"] and 2020 <= int(r["launch"][:4]) <= 2022]
    assert want
    expect_shown(page, want)
    open_filter(page, "launch")
    page.get_by_role("button", name="Clear this filter").click()
    close_filter(page)
    expect(page.locator(COUNT)).to_have_text(f"{len(rows):,} of {len(rows):,} objects")
    assert page.errors == []


def test_an_older_filter_state_from_dash_never_undoes_the_visitors(page, base_url):
    """dash-ag-grid sets its filterModel property on the grid again after every change, late on a busy page, so a filter
    changed in the meantime was lost (CI, 1 Jan 2027: a typed filter never applied, a cleared one came back). Here the
    older state arrives every time, after the newer change."""
    tracker_list(page, base_url)
    total = len(page.evaluate(ALL_ROWS))
    late = "(model) => window.dash_clientside.set_props('satellite-list', { filterModel: model })"
    model = "() => window.sattrackList.api.getFilterModel()"
    older = {"alt": {"filterType": "range", "from": 700, "to": None}}
    open_filter(page, "launch")
    page.get_by_label("Launch date from year").fill("2020")
    close_filter(page)
    chips = page.locator("#list-chips .st-lg-chip")
    expect(chips).to_have_count(1)
    shown = sorted(page.evaluate(SHOWN_IDS))
    page.evaluate(late, older)
    page.wait_for_timeout(500)   # long enough for it to have been applied
    assert list(page.evaluate(model)) == ["launch"]
    assert sorted(page.evaluate(SHOWN_IDS)) == shown
    expect(chips).to_contain_text("Launch date")
    chips.get_by_role("button").click()
    expect(chips).to_have_count(0)
    page.evaluate(late, dict(older))
    page.wait_for_timeout(500)
    assert page.evaluate(model) == {}
    expect(page.locator(COUNT)).to_have_text(f"{total:,} of {total:,} objects")
    assert page.errors == []


def test_as_filtered_download_holds_the_rows_shown_with_the_shown_columns(page, base_url):
    tracker_list(page, base_url)
    rows = page.evaluate(ALL_ROWS)
    page.locator("#list-search").fill("a")
    open_filter(page, "type")
    page.locator(".st-lg-filter .st-lg-segb", has_text="Debris").click()
    page.locator(".st-lg-filter .st-lg-segb", has_text="Rocket body").click()
    close_filter(page)
    # The grid applies a filter's new model on a later tick (React state), so the rows are read only once the grid
    # shows the expected ones, worked out here from the data; reading them at once could catch "Debris" alone
    # (CI, #238: 20 rows read, 40 in the sheet).
    want = [r["id"] for r in rows if search_pass(r, "a") and r["type"] in ("Debris", "Rocket body")]
    assert want
    expect_shown(page, want)
    shown = page.evaluate(SHOWN_IDS)
    assert sorted(shown) == sorted(want)
    page.locator("#list-export-open").click()
    expect(page.locator("#list-sheet")).to_be_visible()
    expect(page.locator("#list-sheet-title")).to_be_focused()
    expect(page.locator("#list-rows-filtered-n")).to_have_text(f"{len(shown):,} rows")
    preview = page.locator("#list-preview")
    expect(preview).to_contain_text("USSPACECOM via Space-Track.org", timeout=TIMEOUT)
    expect(preview).to_contain_text("must not be used for conjunction")
    expect(preview).to_contain_text("object_name,satcat_id,object_type,operational_status,orbit_class,alt_km,"
                                    "owner_country,satellite_constellation_name,launch_date")
    expect(page.locator("#list-download-label")).to_have_text(f"Download CSV · {len(shown):,} rows, 9 columns")
    expect(page.locator("#list-file-name")).to_have_text(re.compile(r"sattrack-objects-\d{4}-\d{2}-\d{2}-\d{4}utc\.csv"))
    with page.expect_download(timeout=TIMEOUT) as started:
        page.locator("#list-download").click()
    body = Path(started.value.path()).read_bytes()
    got = pd.read_csv(io.BytesIO(body), comment="#")
    assert list(got.columns) == ["object_name", "satcat_id", "object_type", "operational_status", "orbit_class",
                                 "alt_km", "owner_country", "satellite_constellation_name", "launch_date"]
    assert got["satcat_id"].tolist() == sorted(shown)                      # exactly the rows shown, SATCAT order
    assert set(got["object_type"]) <= {"DEBRIS", "ROCKET BODY"}
    assert "List tab: Search" in body.decode("utf-8-sig")
    # Every field: the same rows, every column of the contract
    page.locator('#list-sheet [data-seg="cols"][data-v="all"]').click()
    expect(page.locator("#list-download-label")).to_have_text(re.compile(rf"{len(shown):,} rows, (7[6-9]|8\d) columns"),
                                                              timeout=TIMEOUT)
    with page.expect_download(timeout=TIMEOUT) as started:
        page.locator("#list-download").click()
    every = pd.read_csv(io.BytesIO(Path(started.value.path()).read_bytes()), comment="#")
    assert every["satcat_id"].tolist() == sorted(shown) and "jcat" in every.columns
    # Whole list: the panel's selection, whatever the list's own search and filters
    page.locator('#list-sheet [data-seg="rows"][data-v="all"]').click()
    whole = int(page.locator("#list-whole").input_value())
    expect(page.locator("#list-rows-all-n")).to_have_text(f"{whole:,} rows")
    expect(page.locator("#list-download-label")).to_contain_text(f"{whole:,} rows", timeout=TIMEOUT)
    assert whole > len(shown)
    assert [e for e in page.errors if not e.startswith("request failed:") or "/download/objects.csv" not in e] == []


def test_the_sheet_closes_by_escape_close_and_the_dimmed_list_and_keeps_focus_inside(page, base_url):
    tracker_list(page, base_url, junk=False)
    opener = page.locator("#list-export-open")
    for close in ("Escape", "button", "scrim"):
        opener.click()
        expect(page.locator("#list-sheet")).to_be_visible()
        if close == "Escape":
            for _ in range(12):    # Tab cycles through the sheet's controls without leaving it
                page.keyboard.press("Tab")
                assert page.evaluate("document.getElementById('list-sheet').contains(document.activeElement)")
            page.keyboard.press("Escape")
        elif close == "button":
            page.locator("#list-sheet-close").click()
        else:
            page.locator("#list-scrim").click(position={"x": 20, "y": 200})
        expect(page.locator("#list-sheet")).to_be_hidden()
        expect(opener).to_be_focused()
    assert page.errors == []


def test_the_menu_columns_row_height_and_reset(page, base_url):
    tracker_list(page, base_url, junk=False)
    api_visible = "k => window.sattrackList.api.getColumn(k).isVisible()"
    page.locator("#list-more").click()
    expect(page.locator("#list-more")).to_have_attribute("aria-expanded", "true")
    # Row height: Compact, then Comfortable
    page.locator("#list-pop").get_by_role("button", name="Compact").click()
    expect(page.locator("#satellite-list .ag-center-cols-container .ag-row").first).to_have_css("height", "28px")
    page.locator("#list-pop").get_by_role("button", name="Comfortable").click()
    expect(page.locator("#satellite-list .ag-center-cols-container .ag-row").first).to_have_css("height", "36px")
    # Columns…: Name can't be hidden; Latitude shows; Owner hides; Reset puts the owner's list back
    page.locator("#list-columns").click()
    expect(page.locator('.st-lg-cols button[data-col="name"]')).to_be_disabled()
    page.locator('.st-lg-cols button[data-col="lat"]').click()
    page.locator('.st-lg-cols button[data-col="owner"]').click()
    assert page.evaluate(api_visible, "lat") and not page.evaluate(api_visible, "owner")
    expect(page.locator('.st-lg-cols button[data-col="lat"]')).to_have_attribute("aria-pressed", "true")
    # the shown columns are the export's "As shown"
    page.keyboard.press("Escape")
    expect(page.locator("#list-more")).to_be_focused()
    page.locator("#list-export-open").click()
    expect(page.locator("#list-cols-shown-n")).to_have_text("9 columns")
    expect(page.locator("#list-preview")).to_contain_text("lat_deg", timeout=TIMEOUT)
    expect(page.locator("#list-preview")).not_to_contain_text("owner_country,")
    page.keyboard.press("Escape")
    page.locator("#list-more").click()
    page.locator("#list-columns").click()
    page.get_by_role("button", name="Reset columns").click()
    assert not page.evaluate(api_visible, "lat") and page.evaluate(api_visible, "owner")
    page.keyboard.press("Escape")
    assert page.errors == []


def test_copy_the_citation(browser, base_url):
    """Copy the citation puts the credits and the caution on the clipboard (a fresh context: it grants clipboard
    access)."""
    context = browser.new_context(viewport={"width": 1366, "height": 900})
    context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base_url)
    page = context.new_page()
    try:
        open_tracker(page, base_url)
        open_list(page)
        page.locator("#list-more").click()
        page.locator("#list-copy-cite").click()
        expect(page.locator("#list-toast")).to_have_text("Citation copied")
        text = page.evaluate("navigator.clipboard.readText()")
        assert "USSPACECOM via Space-Track.org" in text and "GCAT (J. McDowell, planet4589.org), CC-BY" in text
        assert "CelesTrak (Dr T.S. Kelso)" in text
        assert "Public element sets must not be used for conjunction (collision) assessment." in text
    finally:
        context.close()


def test_a_row_opens_the_object_on_the_globe(page, base_url):
    tracker_list(page, base_url, junk=False)
    row = page.locator("#satellite-list .ag-center-cols-container .ag-row[row-index='2']")
    want = int(row.locator("[col-id='id']").inner_text())
    row.locator("[col-id='status']").click()
    expect(page.locator("#globe")).to_be_visible(timeout=TIMEOUT)
    page.wait_for_function("id => { const s = window.sattrackViewer.selection; return s && "
                           "s.satcat_id === id; }", arg=want, timeout=TIMEOUT)
    expect(page.locator("#sattrack-select")).to_be_visible()
    # the keyboard too: Enter on a focused cell
    open_list(page)
    want = int(page.locator("#satellite-list .ag-center-cols-container .ag-row[row-index='0'] [col-id='id']").inner_text())
    page.evaluate("() => window.sattrackList.api.setFocusedCell(0, 'status')")
    page.locator("#satellite-list .ag-center-cols-container .ag-row[row-index='0'] [col-id='status']").press("Enter")
    page.wait_for_function("id => { const s = window.sattrackViewer.selection; return s && "
                           "s.satcat_id === id; }", arg=want, timeout=TIMEOUT)
    assert page.errors == []


@pytest.mark.parametrize("width", [390, 360])
def test_phone_cards_sort_and_bottom_sheet(browser, base_url, width):
    """Phones (owner, 13 Dec 2026): a card per object, read top to bottom with no sideways scroll; Sort… in the ⋯
    menu; the export as a bottom sheet; a tap opens the object on the globe."""
    context = browser.new_context(viewport={"width": width, "height": 800}, has_touch=True, is_mobile=True)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        open_tracker(page, base_url)
        open_list(page)
        assert page.evaluate("window.sattrackList.phone") is True
        card = page.locator("#satellite-list .ag-center-cols-container .ag-row[row-index='0'] .st-lg-crd")
        expect(card).to_be_visible()
        assert page.locator("#satellite-list .ag-header").bounding_box()["height"] <= 1   # no header row: cards
        assert page.evaluate("(() => { const v = document.querySelector('#satellite-list .ag-center-cols-viewport');"
                             " return v.scrollWidth - v.clientWidth; })()") <= 1
        box = page.locator("#list-card").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width + 0.5
        expect(card.locator(".m1")).to_contain_text("NORAD")
        # Sort…: height, highest first
        page.locator("#list-more").tap()
        expect(page.locator("#list-pop")).to_contain_text("Sort…")
        expect(page.locator("#list-pop")).not_to_contain_text("Columns…")
        page.locator("#list-pop").get_by_role("button", name="Sort…").tap()
        page.get_by_role("button", name="Height, highest first").tap()
        top = page.evaluate("() => { const o = []; window.sattrackList.api.forEachNodeAfterFilterAndSort(n => o.push(n.data.alt)); return o; }")
        assert top[0] == max(a for a in top if a is not None)
        # the bottom sheet
        page.locator("#list-export-open").tap()
        sheet = page.locator("#list-sheet")
        expect(sheet).to_be_visible()
        expect(page.locator("#list-preview")).to_contain_text("USSPACECOM", timeout=TIMEOUT)
        sb, cb = sheet.bounding_box(), page.locator("#list-card").bounding_box()
        assert abs((sb["y"] + sb["height"]) - (cb["y"] + cb["height"])) <= 2 and sb["width"] >= cb["width"] - 3
        btn = page.locator("#list-download").bounding_box()
        assert btn["x"] >= sb["x"] - 0.5 and btn["x"] + btn["width"] <= sb["x"] + sb["width"] + 0.5
        page.locator("#list-sheet-close").tap()
        expect(sheet).to_be_hidden()
        # a tap opens it on the globe
        want = page.evaluate("() => window.sattrackList.api.getDisplayedRowAtIndex(0).data.id")
        page.locator("#satellite-list .ag-center-cols-container .ag-row[row-index='0']").tap()
        page.wait_for_function("id => { const s = window.sattrackViewer.selection; return s && "
                               "s.satcat_id === id; }", arg=want, timeout=TIMEOUT)
        assert errors == []
    finally:
        context.close()


def test_the_search_finds_an_operator(page, base_url):
    """Owner, 18 Dec 2026: the operator is searched too. A word found only in some object's operator (not in its name,
    NORAD id, owner or constellation) brings that object up."""
    tracker_list(page, base_url)
    rows = page.evaluate(ALL_ROWS)
    word = None
    for r in rows:
        for w in low(r["op"]).replace("/", " ").split():
            if len(w) >= 4 and not (w in low(r["name"]) or w in low(r["owner"]) or w in low(r["cons"])):
                word = w
                break
        if word:
            break
    assert word, "the sample has an operator word found nowhere else in its row"
    page.locator("#list-search").fill(word.upper())
    want = [r["id"] for r in rows if search_pass(r, word)]
    assert any(word in low(r["op"]) and word not in low(r["name"]) for r in rows if r["id"] in want)
    expect_shown(page, want)
    assert page.errors == []


HINTS = ["Name, NORAD id, owner, operator", "Name, ID, owner, operator", "Search the list"]
FITS = """() => {
    const i = document.getElementById('list-search'), cs = getComputedStyle(i);
    const ctx = document.createElement('canvas').getContext('2d');
    ctx.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const room = i.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    return {placeholder: ctx.measureText(i.placeholder).width, typed: ctx.measureText(i.value).width, room,
            text: i.placeholder};
}"""


@pytest.mark.parametrize("width", [1366, 390, 360])
def test_the_search_box_shows_its_words_whole(browser, base_url, width):
    """Owner, 18 Dec 2026: no cut-off words in the search box. Its placeholder, and a typical search, fit inside the
    box (beside the search icon and the clear button) at a laptop and two phone widths."""
    context = browser.new_context(viewport={"width": width, "height": 800}, has_touch=width < 700,
                                  is_mobile=width < 700)
    page = context.new_page()
    try:
        open_tracker(page, base_url)
        open_list(page)
        page.evaluate("document.fonts.ready")
        got = page.evaluate(FITS)
        # the longest hint that fits whole: every field on a laptop, a shorter one where the box is narrower
        assert got["text"] in HINTS and got["placeholder"] <= got["room"], got
        if width >= 1000:
            assert got["text"] == HINTS[0]
        longer = HINTS[:HINTS.index(got["text"])]
        assert all(page.evaluate(f"t => {{ const c = document.createElement('canvas').getContext('2d'); "
                                 f"const s = getComputedStyle(document.getElementById('list-search')); "
                                 f"c.font = `${{s.fontStyle}} ${{s.fontWeight}} ${{s.fontSize}} ${{s.fontFamily}}`; "
                                 f"return c.measureText(t).width; }}", t) > got["room"] for t in longer)
        page.locator("#list-search").fill("INTELSAT 33E DEB")
        got = page.evaluate(FITS)
        assert got["typed"] <= got["room"], got
        assert page.locator(".st-lg-search").get_attribute("title") == \
            "Searches the name, NORAD id, owner, operator and constellation"
    finally:
        context.close()


def test_whole_list_says_how_many_objects_have_no_position(page, base_url):
    """Owner, 18 Dec 2026: "Whole list" keeps the objects SGP4 can't place now, and the sheet says how many: the
    panel's count less the grid's rows, from the data."""
    tracker_list(page, base_url)
    total = len(page.evaluate(ALL_ROWS))
    page.locator("#list-export-open").click()
    whole = int(page.locator("#list-whole").input_value())
    unplaced = int(page.locator("#list-unplaced").input_value())
    assert unplaced == whole - total
    note = page.locator("#list-unplaced-note")
    if unplaced:
        expect(note).to_be_visible()
        word = "object" if unplaced == 1 else "objects"
        expect(note).to_have_text(re.compile(rf"^Whole list includes {unplaced:,} {word} without a current position"))
    else:
        expect(note).to_be_hidden()
    page.evaluate("v => { document.getElementById('list-unplaced').value = v; }", "32")   # the wording for many
    page.locator('#list-sheet [data-seg="rows"][data-v="all"]').click()
    expect(note).to_have_text("Whole list includes 32 objects without a current position (not in the list; their "
                              "position columns are empty).")
    page.evaluate("v => { document.getElementById('list-unplaced').value = v; }", "1")
    page.locator('#list-sheet [data-seg="rows"][data-v="filtered"]').click()
    expect(note).to_have_text("Whole list includes 1 object without a current position (not in the list; its "
                              "position columns are empty).")
    assert page.errors == []


GRID_REQUESTS = "() => performance.getEntriesByType('resource').filter(e => e.name.includes('dash_ag_grid')).length"


def test_the_grid_loads_only_when_the_list_opens(page, base_url):
    """Owner, 18 Dec 2026: the grid's script only on the tracker, not on every page. The home page and the Events
    page don't fetch it; the tracker fetches it only when the List tab opens; moving between pages (no reload) and
    back still shows the list, and the CSP blocks nothing."""
    for path in ("/", "/re-entries/numbers"):
        page.goto(base_url + path, wait_until="networkidle")
        assert page.evaluate(GRID_REQUESTS) == 0 and page.evaluate("typeof window.dash_ag_grid") == "undefined"
        assert page.locator("meta[name='st-grid-script']").count() == 1
    page.locator("#nav-viz-more").click()                      # to the tracker without a reload
    page.locator("#nav-viz-pv-full").click()
    page.wait_for_function("() => window.sattrackViewer && window.sattrackViewer.ready", timeout=TIMEOUT)
    assert page.evaluate(GRID_REQUESTS) == 0                   # the globe: still no grid
    open_list(page)
    assert page.evaluate("typeof window.dash_ag_grid") == "object"
    assert page.evaluate("performance.getEntriesByType('resource').filter(e => /dash_ag_grid\\.v.*\\.js/.test(e.name)).length") == 1
    first = page.locator(COUNT).inner_text()
    page.locator("#nav-home").click()                          # away and back, still without a reload
    expect(page.locator("#home-title")).to_be_visible(timeout=TIMEOUT)
    page.locator("#nav-viz-more").click()
    page.locator("#nav-viz-pv-full").click()
    page.wait_for_function("() => window.sattrackViewer && window.sattrackViewer.ready", timeout=TIMEOUT)
    open_list(page)
    expect(page.locator(COUNT)).to_have_text(first)
    page.locator("#list-search").fill("a")                    # the new grid is the one the list's tools drive
    expect(page.locator(COUNT)).not_to_have_text(first, timeout=TIMEOUT)
    assert page.evaluate("window.__cspViolations") == []
    assert page.errors == []


LOADING = "#list-grid-slot .st-lg-loading"
CENTRED = """() => { const b = document.querySelector('#list-grid-slot .st-lg-loading'),
    t = b.querySelector('.sattrack-loading-text'), s = document.getElementById('list-grid-slot').getBoundingClientRect(),
    r = t.getBoundingClientRect(), cs = getComputedStyle(t),
    muted = getComputedStyle(document.documentElement).getPropertyValue('--st-muted').trim();
    const probe = document.createElement('span'); probe.style.color = muted; document.body.append(probe);
    const want = getComputedStyle(probe).color; probe.remove();
    const top = b.querySelector('.sattrack-loading-bars').getBoundingClientRect().top;   // the bars and the words together
    return {dx: Math.abs((r.left + r.right) / 2 - (s.left + s.right) / 2), dy: Math.abs((top + r.bottom) / 2 - (s.top + s.bottom) / 2),
            color: cs.color, muted: want, bars: b.querySelectorAll('.sattrack-loading-bar').length,
            left: r.left - s.left}; }"""


def test_the_list_shows_a_loading_box_then_the_rows(page, base_url):
    """Owner, 18 Dec 2026 ("Loading the list..." jammed against the edge in plain text): while the grid's script loads
    (the first opening of the tab, held back here for 1.5 s), the list's area shows the globe's loading box, centred,
    in the muted text colour, and the header (count, search, Export) is already there. Then the rows replace it; going
    to the globe and back shows them at once."""
    def slow(route):
        page.wait_for_timeout(1500)
        route.continue_()
    page.route("**/dash_ag_grid/dash_ag_grid.*.js", slow)
    open_tracker(page, base_url)
    page.get_by_role("tab", name="List", exact=True).click()
    box = page.locator(LOADING)
    expect(box).to_be_visible()
    expect(box).to_have_attribute("role", "status")
    expect(box).to_contain_text("Loading the list…")
    got = page.evaluate(CENTRED)
    assert got["dx"] <= 2 and got["dy"] <= 2 and got["left"] > 16 and got["bars"] == 3, got
    assert got["color"] == got["muted"], got
    expect(page.locator("#list-search")).to_be_visible()
    expect(page.locator("#list-export-open")).to_be_visible()
    expect(page.locator(COUNT)).to_have_text(re.compile(r"^[\d,]+ of [\d,]+ objects$"))   # before the grid
    expect(page.locator("#satellite-list .ag-center-cols-container .ag-row").first).to_be_visible(timeout=TIMEOUT)
    expect(box).to_have_count(0)
    page.get_by_role("tab", name="Globe", exact=True).click()
    page.get_by_role("tab", name="List", exact=True).click()
    expect(page.locator("#satellite-list .ag-center-cols-container .ag-row").first).to_be_visible(timeout=2_000)
    expect(page.locator(LOADING)).to_have_count(0)
    assert page.errors == []


def test_a_chip_can_be_removed_while_the_list_updates(page, base_url):
    """The grid tells the page it has updated even when no filter changed. The chips were rebuilt each time, so an update
    between the press and the release lost the click (seen in CI, 31 Dec 2026)."""
    tracker_list(page, base_url)
    page.locator("#list-search").fill("deb")
    chips = page.locator("#list-chips .st-lg-chip")
    expect(chips).to_have_count(1)
    box = chips.first.get_by_role("button").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.evaluate("window.sattrackList.api.refreshClientSideRowModel('filter')")
    page.wait_for_timeout(300)   # the grid sends its events a moment later
    page.mouse.up()
    expect(page.locator("#list-chips")).to_be_hidden()
    expect(page.locator("#list-search")).to_have_value("")


def test_a_failed_load_says_so_and_retries(page, base_url):
    """If the grid's script can't load, the list's area says so (the globe's error box); opening the tab again tries
    once more and then shows the list."""
    page.route("**/dash_ag_grid/dash_ag_grid.*.js", lambda route: route.abort())
    open_tracker(page, base_url)
    page.get_by_role("tab", name="List", exact=True).click()
    box = page.locator(LOADING)
    expect(box).to_have_attribute("role", "alert", timeout=TIMEOUT)
    expect(box).to_contain_text("The list could not load")
    page.unroute("**/dash_ag_grid/dash_ag_grid.*.js")
    page.get_by_role("tab", name="Globe", exact=True).click()
    page.get_by_role("tab", name="List", exact=True).click()
    expect(page.locator("#satellite-list .ag-center-cols-container .ag-row").first).to_be_visible(timeout=TIMEOUT)
    # the one failure is the aborted script request itself
    assert [e for e in page.errors if "dash_ag_grid" not in e] == []
