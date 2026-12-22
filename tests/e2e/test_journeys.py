"""E2E: the main user journeys in a real browser (headless Chromium), against the app on the sample data with
the clock frozen at the sample's download time.

Narrow scope (roadmap 0.5): each journey runs without browser errors (uncaught JS errors, console errors,
failed or 4xx/5xx requests to the app) and shows the right thing:
  1. Home opens and "Open the tracker" leads to the tracker, with its nav link highlighted; the Explore menu,
     Sources and FAQ lead to their pages (D-059).
  2. The tracker opens on the globe (D-052) and shows as many objects as its panel counts.
  3. The list view shows the selected satellites, sorted by name.
  4. The search list can be browsed without typing, narrowed by typing, and picking from it filters the globe.
  5. Only the open tab holds a view, and there is no Plotly view at all (D-052, D-080).
  6. On a phone, opening Filters makes no server request (D-052).
  7. Without WebGL the viewer's area says so and the list still works (D-080).
Not in scope: visual appearance, map tiles and other third-party resources, performance, the live site.
"""
import re

import pytest

from playwright.sync_api import expect

from _support import expected_ids, expected_object_ids, objects_sample

# As it opens (3.3a: every orbit): the five classes (D-067) and the abbreviations their buttons show (owner, 30 Nov 2026)
START_STATUS = "Active"
START_ORBITS = ["LEO", "MEO", "GSO", "GEO",
                "VHEO"]
ORBIT_BUTTONS = ["LEO", "MEO", "GSO", "GEO", "VHEO"]
# The full class names the info cards show next to each code (D-067), written out here, not imported from the app
ORBIT_NAMES = ["Low Earth orbit", "Medium Earth orbit", "Geosynchronous orbit", "Geostationary orbit",
               "Very high Earth orbit"]
TIMEOUT = 60_000  # ms: the viewer renders in software WebGL on CI runners


def choose_in_dropdown(page, dropdown_id, label):
    """Pick one option in a dcc.Dropdown (Dash 4): open it, wait for its search box to have focus, search, click the
    option, and check the dropdown shows it. Typing straight after the click can lose keys on a slow CI runner."""
    page.locator(f"#{dropdown_id}").click()
    search = page.locator(".dash-dropdown-content .dash-dropdown-search")
    expect(search).to_be_focused(timeout=TIMEOUT)
    search.fill(label)
    page.locator(".dash-dropdown-content").get_by_role("option", name=label, exact=True).click()
    expect(page.locator(f"#{dropdown_id}")).to_contain_text(label, timeout=TIMEOUT)


def wait_for_globe(page):
    page.wait_for_function("() => window.sattrackViewer && window.sattrackViewer.ready", timeout=TIMEOUT)


def home_globe_ready(page):
    """The home page's live globe has loaded (D-103): its requests are done, so leaving the page aborts none."""
    from test_home import globe_settled
    globe_settled(page)


def open_tracker(page, base_url):
    page.goto(base_url + "/sat_visualisation", wait_until="domcontentloaded")
    wait_for_globe(page)


def test_explore_menu_leads_to_each_view_and_back(page, base_url):
    """D-059 (owner's N2 choice): Overview, Tracker, Explore (a menu), Sources and FAQ. The menu opens each view's
    page; the home page's Explore row and a summary card do too; the FAQ's topics open their questions; Sources opens;
    nothing in the bar is a dead end."""
    page.goto(base_url + "/", wait_until="domcontentloaded")
    expect(page.locator("#home-title")).to_be_visible(timeout=TIMEOUT)
    expect(page.locator("#home-quick .st-fp-chip").first).to_be_visible(timeout=TIMEOUT)
    home_globe_ready(page)   # leaving while the globe loads would abort its requests, which the page fixture counts
    for key, heading in (("constellations", "Satellite constellations"), ("systems", "Satellite systems"),
                         ("operators", "Satellite operators"), ("countries", "Ownership by country"),
                         ("missions", "Satellites by mission"), ("orbits", "Orbits and altitudes"),
                         ("launches", "Launch sites and vehicles"), ("junk", "Space junk"), ("reentries", "Re-entries in numbers"),
                         ("summary", "Explore the catalogue")):
        page.locator("#nav-explore").click()
        page.locator(f"#nav-explore-{key}").click()
        expect(page.locator(".x-ptitle")).to_have_text(heading, timeout=TIMEOUT)
        expect(page.locator("#nav-explore .dropdown-toggle")).to_have_class(re.compile(r"\bactive\b"))
    expect(page.locator(".x-card")).to_have_count(9)                      # with Re-entries (D-075)
    page.locator("#nav-home").click()
    home_globe_ready(page)
    page.locator("#home-door-explore").click()
    expect(page).to_have_url(re.compile(r"/explore$"))
    page.locator('.x-card[href="/explore/systems"]').click()
    expect(page).to_have_url(re.compile(r"/explore/systems$"))
    expect(page.locator(".x-scard").first).to_be_visible(timeout=TIMEOUT)
    expect(page.locator(".x-pagefaq .x-qa").first).to_be_visible()
    page.locator("#nav-site").click()                                 # FAQ and About are under Site info (look refresh)
    page.locator("#nav-faq").click()
    expect(page.locator(".x-thead")).to_have_count(8, timeout=TIMEOUT)   # eight topics since "Seeing satellites pass" (D-081)
    expect(page.locator(".x-qa:visible")).to_have_count(0)            # every topic starts closed
    page.locator(".x-thead").nth(1).click()
    expect(page.locator(".x-thead").nth(1)).to_have_attribute("aria-expanded", "true")
    page.locator(".x-qa:visible summary").first.click()
    expect(page.locator(".x-ans:visible").first).to_be_visible()
    page.locator(".x-openall").click()                                # laptop only: opens every topic and answer
    expect(page.locator(".x-openall")).to_have_text("Close all")
    assert page.locator(".x-ans:visible").count() == page.locator(".x-qa").count() > 20
    page.locator(".x-openall").click()
    expect(page.locator(".x-qa:visible")).to_have_count(0)
    page.locator("#nav-data").click()                                 # Sources is under Data
    page.locator("#nav-sources").click()
    expect(page.locator("#sources-caution")).to_be_visible()
    page.locator("#nav-site").click()
    page.locator("#nav-about").click()
    expect(page.locator("#about-creator")).to_contain_text("Francis Nwobu", timeout=TIMEOUT)
    expect(page.locator("#nav-about")).to_have_class(re.compile(r"\bactive\b"))
    page.locator("#about-sources").click()
    expect(page.locator("#sources-caution")).to_be_visible(timeout=TIMEOUT)
    assert page.errors == []


def test_fleets_events_and_tools_menus_lead_where_they_say(page, base_url):
    """The look refresh's menus (owner's menu B, 12 Dec 2026), so none of their entries is a dead end: Fleets opens with
    its first purpose unfolded, another purpose unfolds on a tap, a fleet opens the tracker filtered to it (the Filter
    tab's badge counts the change) and the two "All ..." entries open their Explore views; Events opens both re-entry
    pages; Tools opens Passes over me."""
    page.goto(base_url + "/", wait_until="domcontentloaded")
    expect(page.locator("#home-title")).to_be_visible(timeout=TIMEOUT)
    page.locator("#nav-fleets").click()
    first = page.locator("#nav-fleet-0-0")
    expect(first).to_be_visible()
    groups = page.locator(".st-fleet-group")
    if groups.count() > 1:   # a folded purpose opens on a tap and shows its fleets
        second = groups.nth(1)
        expect(second.locator(".st-fleet").first).to_be_hidden()
        second.locator("summary").click()
        expect(second.locator(".st-fleet").first).to_be_visible()
    href = first.get_attribute("href")
    assert re.fullmatch(r"/sat_visualisation\?(constellation|system)=.+", href), href
    first.click()
    expect(page).to_have_url(re.compile(re.escape(href) + "$"))
    wait_for_globe(page)
    expect(page.locator("#panel-tab-badge")).to_be_visible(timeout=TIMEOUT)
    for key, heading in (("fleets-constellations", "Satellite constellations"), ("fleets-systems", "Satellite systems")):
        page.locator("#nav-fleets").click()
        page.locator(f"#nav-{key}").click()
        expect(page.locator(".x-ptitle")).to_have_text(heading, timeout=TIMEOUT)
    for key, heading in (("events-soon", "forecasts"), ("events-history", "Re-entered objects")):
        page.locator("#nav-events").click()
        page.locator(f"#nav-{key}").click()
        expect(page.locator(".x-ptitle")).to_contain_text(heading, timeout=TIMEOUT)
    page.locator("#nav-tools").click()
    page.locator("#nav-passes").click()
    expect(page).to_have_url(re.compile(r"/passes$"), timeout=TIMEOUT)
    # leaving the re-entered objects page can cut its globe's requests short: not a failure of the app
    assert [e for e in page.errors if not e.startswith("request failed: ")] == []


def test_a_summary_link_opens_the_tracker_filtered(page, base_url):
    """A constellation card opens the tracker with that constellation set: its chip shows and the count is the
    constellation's, not the catalogue's."""
    page.goto(base_url + "/explore/constellations", wait_until="domcontentloaded")
    card = page.locator(".x-ccard").first
    expect(card).to_be_visible(timeout=TIMEOUT)
    name = card.locator(".x-cc-name").inner_text()
    card.click()
    expect(page).to_have_url(re.compile(r"/sat_visualisation\?constellation="))
    wait_for_globe(page)
    open_panel_tab(page, "filter")   # the chips are in the filter drawer (look refresh)
    expect(page.locator("#chip-constellation")).to_be_visible(timeout=TIMEOUT)
    expect(page.locator("#chip-constellation-text")).to_contain_text(name)
    assert page.errors == []


def test_home_and_explore_fit_a_phone(browser, base_url):
    """No sideways scrolling at phone width; the menu button opens the bar and the Explore menu works in it; the FAQ
    has no 'Open all' on a phone."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        for path, ready in (("/", "#home-quick .st-fp-chip"), ("/explore", ".x-card"), ("/explore/operators", ".x-dotf"),
                            ("/explore/systems", ".x-scard"), ("/explore/junk", ".x-sqrow"),
                            ("/explore/countries", ".x-ptitle"), ("/explore/launches", ".x-ptitle"),
                            ("/faq", ".x-thead"), ("/sources", "#sources-caution"), ("/about", "#about-creator")):
            pg.goto(base_url + path, wait_until="domcontentloaded")
            expect(pg.locator(ready).first).to_be_visible(timeout=TIMEOUT)
            assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1, path
        pg.goto(base_url + "/faq", wait_until="domcontentloaded")
        expect(pg.locator(".x-thead").first).to_be_visible(timeout=TIMEOUT)
        expect(pg.locator(".x-openall")).to_be_hidden()
        pg.locator(".x-thead").first.tap()
        expect(pg.locator(".x-qa:visible").first).to_be_visible()
        pg.locator("#navbar-toggler").tap()
        pg.locator("#nav-explore").tap()
        pg.locator("#nav-explore-missions").tap()
        expect(pg.locator(".x-ptitle")).to_have_text("Satellites by mission", timeout=TIMEOUT)
        assert errors == []
    finally:
        context.close()


@pytest.mark.parametrize("width", [320, 360, 390, 430])
def test_home_quick_links_fit_a_phone(browser, base_url, width):
    """Owner, 29 Nov 2026 (then on the quick-link cards; the front-page refresh's chips since D-103): on a phone every
    quick link sits inside the page, whole (none clipped), on at most two lines, and its label on one line."""
    context = browser.new_context(viewport={"width": width, "height": 800}, has_touch=True, is_mobile=True)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        pg.goto(base_url + "/", wait_until="domcontentloaded")
        expect(pg.locator("#home-quick .st-fp-chip").first).to_be_visible(timeout=TIMEOUT)
        chips = pg.evaluate("""() => [...document.querySelectorAll('#home-quick .st-fp-chip')].map(c => {
            const r = c.getBoundingClientRect(), lh = parseFloat(getComputedStyle(c).lineHeight) || 20;
            return {top: Math.round(r.top), left: r.left, right: r.right, lines: Math.round((r.height - 8) / lh),
                    clipped: c.scrollWidth > c.clientWidth + 1}; })""")
        assert chips, "no quick links"
        for chip in chips:
            assert chip["left"] >= 0 and chip["right"] <= width and not chip["clipped"] and chip["lines"] == 1, (width, chip)
        assert len({c["top"] for c in chips}) <= 2, (width, chips)
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
    finally:
        context.close()


def test_constellation_card_axis_labels_do_not_run_together_on_a_phone(browser, base_url):
    """Owner, 29 Nov 2026: on a phone the sparkline's year ticks and its caption ran together ("1997launched per
    year, 2026"). The two years share a line at the ends of the axis; the caption is on its own line beneath."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        pg.goto(base_url + "/explore/constellations", wait_until="domcontentloaded")
        expect(pg.locator(".x-ccard").first).to_be_visible(timeout=TIMEOUT)
        cards = pg.evaluate("""() => [...document.querySelectorAll('.x-ccard')].map(card => {
            const [a, b] = [...card.querySelectorAll('.x-cc-axis span')].map(s => s.getBoundingClientRect());
            const cap = card.querySelector('.x-cc-cap');
            const box = cap.getBoundingClientRect();
            const lh = parseFloat(getComputedStyle(cap).lineHeight) || box.height;
            return {sameLine: Math.abs(a.top - b.top) < 1, apart: b.left - a.right, below: box.top >= a.bottom - 1,
                    capLines: Math.round(box.height / lh)};
        })""")
        assert cards
        for card in cards:
            assert card["sameLine"] and card["apart"] > 20 and card["below"] and card["capLines"] == 1, card
    finally:
        context.close()


def open_panel_tab(page, key):
    """Show one of the panel's tabs (D-072): "filter", "colour" or "find" (the search). Since the look refresh the tabs
    are the tool rail's buttons and open the drawer; pressing the open tab's button again closes it, so it is pressed
    only when its pane is not showing."""
    if not page.locator(f"#panel-pane-{key}").is_visible():
        page.locator(f"#panel-tab-{key}").click()
    expect(page.locator(f"#panel-pane-{key}")).to_be_visible(timeout=TIMEOUT)


def pick_satellite(page, satcat_id):
    """Pick one satellite in the search list (D-052) while the list tab is open, where a pick filters to it
    (on the globe a pick selects it instead, roadmap 3.4): type its SATCAT number, click its row, wait for its chip."""
    open_panel_tab(page, "find")
    page.locator("#sat-search-input").fill(str(satcat_id))
    row = page.locator(f'.st-search-row[data-id="{satcat_id}"]')
    expect(row).to_be_visible(timeout=TIMEOUT)
    row.click()
    expect(page.locator("#sat-search-list")).to_be_hidden(timeout=TIMEOUT)   # picking closes the list
    # the chips show on the Filter pane (look refresh): Find opens straight on the search
    open_panel_tab(page, "filter")
    expect(page.locator("#chip-satcatid")).to_be_visible(timeout=TIMEOUT)


def start_selection(sample_df, t_ref):
    year = [int(sample_df.LaunchYear.min()), int(sample_df.LaunchYear.max())]
    return expected_ids(sample_df, t_ref, status=START_STATUS, orbit=START_ORBITS, year=year)


def test_home_leads_to_the_tracker(page, base_url):
    page.goto(base_url + "/", wait_until="domcontentloaded")
    expect(page.locator("#home-title")).to_contain_text("See what’s up there", timeout=TIMEOUT)
    home_globe_ready(page)
    page.locator("#get-started-button").click()
    expect(page).to_have_url(re.compile(r"/sat_visualisation$"))
    wait_for_globe(page)
    expect(page.locator("#nav-viz")).to_have_class(re.compile(r"\bactive\b"))
    assert page.errors == []


# The tracker opening on the globe with as many objects as the panel counts (D-052) is checked in
# tests/e2e/test_viewer.py::test_globe_opens_with_active_payloads_coloured_by_status, on the same cold load as its
# exact ids (folded in 14 Dec 2026).


GRID_NAMES = """() => { const out = []; window.sattrackList.api.forEachNodeAfterFilterAndSort(n => out.push(n.data.name));
    return out; }"""
GRID_TYPES = """() => { const out = new Set(); window.sattrackList.api.forEachNodeAfterFilterAndSort(n => out.add(n.data.type));
    return [...out]; }"""


def shown_names(objects, ids):
    """The names the list shows for these objects, in its order (by name, then NORAD id): an object Space-Track
    hasn't named yet shows as "Not yet named (designator)", as in the search list."""
    rows = objects[objects.satcat_id.isin(ids)]
    named = [(n if n != "TBA - TO BE ASSIGNED" else f"Not yet named ({d if isinstance(d, str) else '?'})", i)
             for n, d, i in zip(rows.object_name, rows.object_id, rows.satcat_id)]
    return [n for n, _ in sorted(named)]


def open_list(page):
    """Open the List tab and wait for its grid to hold the rows the panel asked for (AG Grid, roadmap 2.4, D-105)."""
    page.get_by_role("tab", name="List", exact=True).click()
    expect(page.locator("#satellite-list .ag-center-cols-container .ag-row").first).to_be_visible(timeout=TIMEOUT)
    page.wait_for_function("() => window.sattrackList && window.sattrackList.total > 0", timeout=TIMEOUT)


def test_list_view_shows_the_selected_satellites(page, base_url, sample_df, t_ref):
    open_tracker(page, base_url)
    open_panel_tab(page, "filter")
    open_list(page)
    # The list is built from the objects dataset (every object type; owner, 27 Nov 2026): at the start, the active
    # payloads sgp4 can place, sorted by name, with a Type column. The grid scrolls (no pages), so its rows are read
    # from the grid itself, in the order it shows them
    objects = objects_sample()
    expected = expected_object_ids(objects, t_ref)
    names = shown_names(objects, expected)
    assert page.evaluate(GRID_NAMES) == names
    expect(page.locator("#list-count")).to_have_text(f"{len(names):,} of {len(names):,} objects")
    first = page.locator("#satellite-list .ag-center-cols-container .ag-row[row-index='0']")
    expect(page.locator("#satellite-list .ag-pinned-left-cols-container .ag-row[row-index='0']")).to_have_text(names[0])
    headers = [h.strip() for h in page.locator("#satellite-list .ag-header-cell-text").all_inner_texts()]
    assert headers == ["Name", "NORAD id", "Type", "Status", "Orbit class", "Height (km)", "Owner", "Constellation",
                       "Launch date"]   # the owner's default columns (13 Dec 2026)
    assert first.locator("[col-id='type']").inner_text().strip() == "Payload"
    assert page.evaluate(GRID_TYPES) == ["Payload"]
    # Space junk mode: rocket bodies and debris join the list (they weren't in it before)
    page.get_by_label("Space junk mode").check()
    junk = expected_object_ids(objects, t_ref, status="All", types=["PAYLOAD", "ROCKET BODY", "DEBRIS"])
    all_names = shown_names(objects, junk)
    expect(page.locator("#list-count")).to_have_text(f"{len(all_names):,} of {len(all_names):,} objects", timeout=TIMEOUT)
    assert page.evaluate(GRID_NAMES) == all_names
    assert set(page.evaluate(GRID_TYPES)) == {"Payload", "Rocket body", "Debris"}
    assert len(junk) > len(expected)
    assert page.errors == []


STYLE_PROBE = """() => ({
    sheets: [...document.styleSheets].map(s => s.href).filter(Boolean),
    font: getComputedStyle(document.body).fontFamily,
    bg: getComputedStyle(document.body).backgroundColor,
    bsVersion: getComputedStyle(document.documentElement).getPropertyValue('--bs-breakpoint-xxl').trim(),
    fontLoaded: document.fonts.check('16px "IBM Plex Sans"'),
})"""


@pytest.mark.parametrize("path, ready", [("/", "See what’s up there, and what it’s doing."), ("/sat_visualisation", None)])
def test_pages_use_only_the_self_hosted_design(page, base_url, path, ready):
    """3.12 (D-044): every stylesheet comes from the app itself (no CDN, no Google Fonts, no Font Awesome), Bootstrap 4
    and the Cyborg theme are gone (Bootstrap 5 defines --bs-breakpoint-xxl; 4 doesn't), and the page body uses the
    tokens: IBM Plex Sans on the page colour (--st-bg #05070c; look refresh, D-090)."""
    page.goto(base_url + path, wait_until="domcontentloaded")
    if ready:
        expect(page.get_by_text(ready)).to_be_visible(timeout=TIMEOUT)
    else:
        wait_for_globe(page)
    page.evaluate("document.fonts.ready")
    probe = page.evaluate(STYLE_PROBE)
    assert probe["sheets"] and all(h.startswith(base_url) for h in probe["sheets"]), probe["sheets"]
    assert not [h for h in probe["sheets"] if "cyborg" in h.lower() or "font-awesome" in h.lower()]
    assert probe["bsVersion"] == "1400px"
    assert probe["font"].startswith('"IBM Plex Sans"') and probe["fontLoaded"]
    assert probe["bg"] == "rgb(5, 7, 12)"
    assert not [u for u in page.offsite if "fonts.g" in u or "cdnjs" in u or "jsdelivr" in u or "bootstrapcdn" in u]
    assert page.errors == []


def test_each_orbit_button_has_an_info_card_on_hover(page, base_url, subtests):
    """Owner, 26 Nov 2026: hovering an orbit button shows what that orbit class means; the button shows the
    abbreviation and the card names the class in full with it (D-067, owner's option a, 30 Nov 2026). One page for
    all five buttons (14 Dec 2026), each reported on its own: the pointer leaves and the card hides between them."""
    open_tracker(page, base_url)
    open_panel_tab(page, "filter")
    card = page.get_by_role("tooltip")
    for orbit, name in zip(ORBIT_BUTTONS, ORBIT_NAMES):
        with subtests.test(orbit=orbit):
            page.mouse.move(0, 0)
            expect(card).to_have_count(0, timeout=TIMEOUT)
            page.locator("#orbit-filter-checkbox").get_by_text(orbit, exact=True).hover()
            expect(card).to_be_visible(timeout=TIMEOUT)
            expect(card).to_contain_text(f"{name} ({orbit})")
            expect(card).to_contain_text("Height: ")                    # indicative height (owner, 26 Nov 2026)
    assert page.errors == []


SEGMENT_PROBE = """() => [...document.querySelectorAll('#status-filter-checkbox, #orbit-filter-checkbox')].map(box => {
    const opts = [...box.querySelectorAll('.dash-options-list-option')];
    const tops = opts.map(o => Math.round(o.getBoundingClientRect().top));
    return {id: box.id, height: box.getBoundingClientRect().height, rows: new Set(tops).size,
            clipped: opts.filter(o => {
                const text = o.querySelector('.dash-options-list-option-text');
                return o.scrollWidth > o.clientWidth + 1 || text.scrollWidth > text.clientWidth + 1;
            }).map(o => o.textContent),
            widths: opts.map(o => o.getBoundingClientRect().width)};
})"""


@pytest.mark.parametrize("phone", [False, True], ids=["desktop sidebar", "phone 390 px"])
def test_orbit_control_is_one_row_as_tall_as_status_with_no_label_cut(browser, base_url, phone):
    """Owner, 30 Nov 2026: the orbit control's labels were cut off and the pill grew to 53 px, as its buttons could not
    shrink and "Very high" wrapped. Now: one row, the same height as the Status control above it, no label clipped,
    at the desktop sidebar's width and on a 390 px phone; Status keeps three equal buttons."""
    context = browser.new_context(**({"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}
                                     if phone else {"viewport": {"width": 1366, "height": 900}}))
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        pg.goto(base_url + "/sat_visualisation", wait_until="domcontentloaded")
        wait_for_globe(pg)
        open_panel_tab(pg, "filter")   # the tool rail's Filter opens the drawer (look refresh), on a phone too
        expect(pg.locator("#orbit-filter-checkbox")).to_be_visible(timeout=TIMEOUT)
        status, orbit = pg.evaluate(SEGMENT_PROBE)
        assert status["id"] == "status-filter-checkbox" and orbit["id"] == "orbit-filter-checkbox"
        assert orbit["rows"] == 1 and status["rows"] == 1, (status, orbit)
        assert abs(orbit["height"] - status["height"]) <= 1, (status, orbit)
        assert status["height"] <= 35, status      # as before the fix: 32 px of button and the 1 px border (34.3 px)
        assert orbit["clipped"] == [] and status["clipped"] == [], (status, orbit)
        assert max(status["widths"]) - min(status["widths"]) <= 1, status   # Status: three equal buttons
        assert [t.strip() for t in pg.locator("#orbit-filter-checkbox .dash-options-list-option").all_inner_texts()]             == ORBIT_BUTTONS
        assert pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
    finally:
        context.close()


def test_open_owner_list_stays_inside_the_panel(page, base_url, sample_df):
    """Owner, 26 Nov 2026: the open owner list sized itself to the longest name and hung past the filter panel. It is
    now as wide as its dropdown and long names wrap, so even the longest owner in the data fits."""
    longest = max(sample_df.Owner.dropna().unique(), key=len)
    open_tracker(page, base_url)
    open_panel_tab(page, "filter")
    page.locator("#more-owner summary").click()
    page.locator("#owner-filter-multi-dropdown").click()
    search = page.locator(".dash-dropdown-content .dash-dropdown-search")
    expect(search).to_be_focused(timeout=TIMEOUT)
    search.fill(longest)
    option = page.locator(".dash-dropdown-content").get_by_role("option", name=longest, exact=True)
    expect(option).to_be_visible(timeout=TIMEOUT)
    panel = page.locator(".st-panel").bounding_box()
    trigger = page.locator("#owner-filter-multi-dropdown").bounding_box()
    listbox = page.locator(".dash-dropdown-content").bounding_box()
    text = option.locator(".dash-options-list-option-text").bounding_box()
    assert listbox["x"] + listbox["width"] <= panel["x"] + panel["width"]
    assert abs(listbox["width"] - trigger["width"]) <= 1
    assert text["x"] + text["width"] <= listbox["x"] + listbox["width"]      # wrapped, not cut off or spilling
    # Owner, 26 Nov 2026: the tick box is centred on the first line's capitals. It sat ~4 px high in every dropdown,
    # then 0.75 px low when centred on the whole line; the capitals' middle is 0.05em above the line's middle (drawn
    # pixels of "A" at 100-200% zoom, Source Sans 3).
    tick = option.locator("input").bounding_box()
    line, size = option.locator(".dash-options-list-option-text").evaluate(
        "t => [parseFloat(getComputedStyle(t).lineHeight), parseFloat(getComputedStyle(t).fontSize)]")
    lift = (text["y"] + line / 2) - (tick["y"] + tick["height"] / 2)
    assert abs(lift - 0.05 * size) <= 0.5
    assert page.errors == []


def test_search_list_browses_narrows_and_picks(page, base_url):
    """D-052 (owner's option A; browse-first, owner 24 Nov 2026): the list shows satellites without typing, in the
    search dataset's order; typing narrows it. On the List tab, picking one filters to it and names it on its chip;
    its chip's x clears the pick and the list starts over. (On the globe or the flat map a pick selects instead:
    test_selection.py.)"""
    open_tracker(page, base_url)
    page.get_by_role("tab", name="List", exact=True).click()
    open_panel_tab(page, "find")   # the search is the panel's Find tab (D-072)
    rows = page.locator(".st-search-row")
    # Collapsed until used (owner, 27 Nov 2026); the toggle opens it for browsing
    expect(page.locator("#sat-search-list")).to_be_hidden()
    page.locator(".st-search-toggle").click()
    expect(rows.first).to_be_visible(timeout=TIMEOUT)
    doc = page.evaluate("fetch('/data/search.json').then(r => r.json())")
    # browsing lists what the filters show, in the list's order (roadmap 3.4, owner's option 3)
    matched = set(page.evaluate("[...window.sattrackViewer.matchedIds()]"))
    first = [str(r["satcat_id"]) for r in doc["records"] if r["satcat_id"] in matched][:5]
    assert [rows.nth(i).get_attribute("data-id") for i in range(5)] == first, "browsing starts in the list's order"
    target = next(r for r in doc["records"] if r["object_type"] == "PAYLOAD" and r["operational_status"] == "Active")
    page.locator("#sat-search-input").fill(target["object_name"][:6])
    expect(page.locator(".st-search-status")).to_contain_text("match", timeout=TIMEOUT)
    assert all(target["object_name"][:6].lower() in rows.nth(i).locator(".st-search-name").inner_text().lower()
               for i in range(min(5, rows.count())))
    changes = page.evaluate("window.sattrackViewer.filterChanges")
    pick_satellite(page, target["satcat_id"])
    expect(page.locator("#sat-search-list")).to_be_hidden()   # picking closes the list
    page.wait_for_function(f"() => window.sattrackViewer.filterChanges > {changes}", timeout=TIMEOUT)
    assert page.evaluate("window.sattrackViewer.shownIds()") == [target["satcat_id"]]
    expect(page.locator("#chip-satcatid-text")).to_contain_text(target["object_name"])
    page.locator("#chip-x-satcatid").click()
    page.wait_for_function("() => window.sattrackViewer.shownCount > 1", timeout=TIMEOUT)
    expect(page.locator("#sat-search-input")).to_have_value("")
    expect(page.locator(".st-search-row.is-picked")).to_have_count(0)
    assert page.errors == []


def test_only_the_open_tab_holds_a_view(page, base_url):
    """D-052 (owner, 27 Nov 2026: every tab was rendered at once), D-079 (owner, 6 Dec 2026), D-080 (roadmap 3.6):
    there is no Plotly graph in the page at all and Plotly's script never loads. The tabs are Globe | Flat map | List;
    the Flat map tab is the same Cesium viewer laid flat (no second map, no second WebGL context)."""
    open_tracker(page, base_url)
    assert page.locator(".js-plotly-plot").count() == 0
    assert page.evaluate("() => !window.Plotly")
    assert page.locator("#sat-viz-tabs [role=tab]").all_inner_texts() == ["Globe", "Flat map", "List"]
    canvases = page.locator("canvas").count()
    page.get_by_role("tab", name="Flat map").click()
    page.wait_for_function("() => window.sattrackViewer.sceneMode === '2d' && window.sattrackViewer.morphing === false",
                           timeout=TIMEOUT)
    assert page.locator("canvas").count() == canvases
    page.get_by_role("tab", name="Globe").click()
    page.wait_for_function("() => window.sattrackViewer.sceneMode === '3d' && window.sattrackViewer.morphing === false",
                           timeout=TIMEOUT)
    assert page.locator(".js-plotly-plot").count() == 0 and page.evaluate("() => !window.Plotly")
    assert page.errors == []


# Makes the page's canvases refuse WebGL, as a device without it (or with it switched off) does
NO_WEBGL = """(() => {
  const getContext = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (type, ...args) {
    return /webgl/i.test(String(type)) ? null : getContext.call(this, type, ...args);
  };
})();"""


def test_without_webgl_the_viewer_area_says_so_and_the_list_works(browser, base_url):
    """D-080 (roadmap 3.6, the Plotly 2D fallback removed): a browser without WebGL gets a plain message in the
    viewer's area, not a blank box or a loading bar that never fills, no map tools (they would do nothing), and the
    List tab and the filters as usual."""
    context = browser.new_context(viewport={"width": 1366, "height": 900})
    context.route(re.compile(r"^(?!http://127\.0\.0\.1[:/]).*"), lambda route: route.abort())
    context.add_init_script(NO_WEBGL)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    try:
        page.goto(base_url + "/sat_visualisation", wait_until="domcontentloaded")
        box = page.locator("#globe .sattrack-loading.is-error")
        expect(box).to_be_visible(timeout=TIMEOUT)
        expect(box).to_have_attribute("role", "alert")
        expect(box).to_contain_text("needs WebGL")
        expect(box).to_contain_text("List tab")
        assert box.bounding_box()["height"] >= 300   # the area keeps its size: not a collapsed or blank box
        assert page.evaluate("window.sattrackViewer.failure") == "webgl"
        assert page.evaluate("window.sattrackViewer.ready") is False
        assert page.locator(".sattrack-tabtools").count() == 0   # no map tools that would do nothing
        page.get_by_role("tab", name="List", exact=True).click()
        expect(page.locator("#satellite-list .ag-center-cols-container .ag-row").first).to_be_visible(timeout=TIMEOUT)
        assert errors == []
    finally:
        context.close()


def test_filters_open_on_a_phone_without_a_server_request(browser, base_url):
    """D-052 (owner, 27 Nov 2026: opening Filters on a phone waited for the server): the toggle runs in the browser."""
    context = browser.new_context(viewport={"width": 390, "height": 760}, is_mobile=True, has_touch=True)
    context.route(re.compile(r"^(?!http://127\.0\.0\.1[:/]).*"), lambda route: route.abort())   # offline, as `page`
    page = context.new_page()
    try:
        open_tracker(page, base_url)
        sent = []
        page.on("request", lambda r: sent.append(r.url) if "_dash-update-component" in r.url else None)
        # since the look refresh the tool rail's Filter button opens the drawer (assets/11_rail.js, in the browser)
        expect(page.locator("#panel-pane-filter")).to_be_hidden()
        page.locator("#panel-tab-filter").click()
        expect(page.locator("#panel-pane-filter")).to_be_visible(timeout=TIMEOUT)
        page.wait_for_timeout(500)
        assert sent == [], f"opening Filters called the server: {sent}"
    finally:
        context.close()


def test_orbit_info_icon_is_a_short_explainer(page, base_url):
    """Owner, 27 Nov 2026: the (i) card repeated the buttons' definitions. It explains orbit types in a line and
    points to the buttons' own cards."""
    open_tracker(page, base_url)
    open_panel_tab(page, "filter")
    page.locator("#orbit-info-icon").hover()
    card = page.get_by_role("tooltip")
    expect(card).to_be_visible(timeout=TIMEOUT)
    expect(card).to_contain_text("Hover over an orbit for its definition")
    expect(card).not_to_contain_text("Low Earth orbit")
    assert page.errors == []


# The Explore view pages (D-109) and their Data button's target, written out here
EXPLORE_DATA = {"/explore/countries": "/sat_visualisation?status=All&types=all&view=list",
                "/explore/launches": "/sat_visualisation?status=All&types=all&view=list",
                "/explore/orbits": "/sat_visualisation?status=All&types=all&view=list",
                "/explore/missions": "/sat_visualisation?view=list",
                "/explore/constellations": "/sat_visualisation?view=list",
                "/explore/systems": "/sat_visualisation?view=list",
                "/explore/operators": "/sat_visualisation?view=list",
                "/explore/junk": "/sat_visualisation?status=Inactive&types=all&view=list",
                "/events/reentries": "/events/reentries/history"}


def test_each_explore_page_has_its_finding_tab_row_and_data_button(page, base_url):
    """Head, one finding, the Now tab (alone, as a label, until Over time is built) and Data at the row's right end."""
    for path, data in EXPLORE_DATA.items():
        page.goto(base_url + path, wait_until="domcontentloaded")
        row = page.locator(".x-tabrow")
        expect(row).to_be_visible(timeout=TIMEOUT)
        expect(page.locator(".x-finding")).to_have_count(1)
        assert page.locator(".x-finding").inner_text().strip(), path
        expect(row.locator(".x-xtab")).to_have_text(["Now"])
        expect(row.locator("button")).to_have_count(0)
        expect(page.get_by_text("Over time", exact=True)).to_have_count(0)
        data_btn = row.locator(".x-databtn")
        assert data_btn.get_attribute("href") == data, path
        now, btn = row.locator(".x-xtab").bounding_box(), data_btn.bounding_box()
        assert btn["x"] > now["x"] + now["width"] and btn["x"] + btn["width"] >= row.bounding_box()["x"] + row.bounding_box()["width"] - 2, path
    assert page.errors == []


def hover_tip(page, target):
    target.scroll_into_view_if_needed()
    target.hover()
    tip = page.locator("#st-x-tip")
    expect(tip).to_be_visible()
    return tip.inner_text()


def test_space_junk_and_operators_rows_show_their_figures_on_hover(page, base_url):
    page.goto(base_url + "/explore/junk", wait_until="domcontentloaded")
    expect(page.locator(".x-figs")).to_have_count(1, timeout=TIMEOUT)
    for pid in ("junk-bands", "junk-sources", "junk-owners"):
        rows = page.locator(f"#{pid} .x-sqrow")
        assert rows.count() > 0, pid
        for i in range(rows.count()):
            row = rows.nth(i)
            name = row.locator(".x-sq-name").inner_text().strip()
            total = row.locator(".x-sq-num").inner_text().strip()
            if total != "0":   # a row with objects shows at least one square
                assert row.locator(".x-sq").count() >= 1, (pid, name)
            if i < 2:
                text = hover_tip(page, row)
                assert text.splitlines()[0] == name and any(total in line for line in text.splitlines()[1:]), (pid, text)
    page.goto(base_url + "/explore/operators", wait_until="domcontentloaded")
    expect(page.locator(".x-figs .x-fig")).to_have_count(4, timeout=TIMEOUT)
    block = page.locator(".x-dotf .x-blk").first
    text = hover_tip(page, block)
    assert text.splitlines()[0] == block.locator(".x-blk-lab span").inner_text() and "working satellites" in text
    assert page.errors == []


def test_the_junk_pages_data_button_opens_the_list_on_its_objects(page, base_url):
    page.goto(base_url + "/explore/junk", wait_until="domcontentloaded")
    page.locator(".x-databtn").click()
    expect(page).to_have_url(re.compile(r"/sat_visualisation\?status=Inactive&types=all&view=list$"), timeout=TIMEOUT)
    expect(page.get_by_role("tab", name="List", exact=True)).to_have_class(re.compile(r"\bactive\b"), timeout=TIMEOUT)
    page.wait_for_function("() => window.sattrackList && window.sattrackList.total > 0", timeout=TIMEOUT)
    df = objects_sample()
    junk = int((~((df["object_type"] == "PAYLOAD") & (df["operational_status"] == "Active"))).sum())
    shown = page.evaluate("window.sattrackList.total")
    assert 0 < shown <= junk   # the list holds the objects SGP4 can place now (D-063)
    assert page.errors == []
