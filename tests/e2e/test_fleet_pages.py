"""E2E: the Fleets section, /fleets and /fleets/<slug> (D-120), on the sample in headless Chromium.

- The pages read in full with JavaScript off: every pane shown, the tab links jump to them, the copy buttons (which
  need the script) hidden.
- Every control does something (no dead controls; tests/e2e/test_production_controls.py checks this list covers
  every control the pages show): the tabs show one pane each and follow the address; the league table's headings
  sort it (the order worked out here, from the rows' own figures); "See these on the globe" opens the tracker with
  the fleet set; "Download CSV" saves the yearly series; the copy buttons copy the figure, the citation and the link.
- The Over time chart is drawn from the page's series, with every label inside the chart.
- Text never overflows (owner, 22 Dec 2026), at 1440/1280/1024/768/390/360, on the index and on the fleet with the
  longest name in the sample, "Tracking and Data Relay Satellite System (TDRSS)", and on Starlink (the biggest figures).
- No JavaScript or console error, no failed request, no off-site request beyond the page shell's, no CSP report.
"""
import re

import pytest
from playwright.sync_api import expect

from tests.e2e.test_journeys import open_panel_tab, wait_for_globe
from tests.e2e.test_viewer import check_security, wait_until

SITE = "https://www.sattrackapp.com"
TIMEOUT = 20_000
WIDTHS = (1440, 1280, 1024, 768, 390, 360)
LONGEST = "tracking-and-data-relay-satellite-system-tdrss"

# Each control the pages show, by id (or id pattern), and the test below that checks what it does
CONTROLS = {
    r"tab-fleet-(now|over|data)": "test_the_tabs_show_one_pane_and_follow_the_address",
    r"tab-fleet-(constellations|systems|operators)": "test_the_tabs_show_one_pane_and_follow_the_address",
    r"fleet-table-(constellation|system|operator)-sort-(name|working|change|inactive)": "test_the_league_table_sorts",
    r"fleet-link-.+": "test_the_league_table_sorts",
    r"fleet-open-globe": "test_see_these_on_the_globe_opens_the_tracker_with_the_fleet_set",
    r"fleet-open-list": "test_see_these_on_the_globe_opens_the_tracker_with_the_fleet_set",
    r"fleet-csv": "test_download_csv_saves_the_yearly_series",
    r"fleet-cite-working|fleet-copy-cite|fleet-copy-link": "test_the_copy_buttons_copy_the_figure_citation_and_link",
    r"fleet-crumb-.+": "test_the_tabs_show_one_pane_and_follow_the_address",
    r"fleet-src-all": "test_the_tabs_show_one_pane_and_follow_the_address",
    r"fleet-what(-(constellation|system|operator))?-src": "test_operator_rows_open_their_pages_and_the_words_are_sourced",
    r"fleet-op-fleet-.+": "test_operator_rows_open_their_pages_and_the_words_are_sourced",
    r"fleet-src-(grouping|definition)": "test_the_tabs_show_one_pane_and_follow_the_address",
}

CONTROLS_JS = """() => [...document.querySelectorAll('main a[href], main button')]
  .filter(e => !e.hidden && e.getBoundingClientRect().width > 0 && !e.closest('[hidden]'))
  .map(e => e.id || ('(no id) ' + e.outerHTML.slice(0, 80)))"""


def test_the_pages_read_in_full_without_javascript(browser, base_url):
    context = browser.new_context(java_script_enabled=False)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        assert pg.goto(f"{base_url}/fleets/starlink").status == 200
        for pane in ("#pane-fleet-now", "#pane-fleet-over", "#pane-fleet-data", "#fleet-sources", "#fleet-citation"):
            expect(pg.locator(pane)).to_be_visible()
        expect(pg.locator("#fleet-yearly")).to_be_visible()          # the figures as a table, for a reader with no script
        expect(pg.locator("#fleet-copy-cite")).to_be_hidden()
        expect(pg.locator("#fleet-cite-working")).to_be_hidden()
        pg.locator("#tab-fleet-data").click()
        assert pg.url.endswith("#pane-fleet-data")
        assert pg.goto(f"{base_url}/fleets").status == 200
        for pane in ("#pane-fleet-constellations", "#pane-fleet-systems", "#pane-fleet-operators"):
            expect(pg.locator(pane)).to_be_visible()
    finally:
        context.close()


def test_the_tabs_show_one_pane_and_follow_the_address(page, base_url):
    page.goto(f"{base_url}/fleets/starlink", wait_until="load")
    panes = ["#pane-fleet-now", "#pane-fleet-over", "#pane-fleet-data"]

    def only(shown):
        for p in panes:
            (expect(page.locator(p)).to_be_visible if p == shown else expect(page.locator(p)).to_be_hidden)()
    only("#pane-fleet-now")
    expect(page.locator("#tab-fleet-now")).to_have_attribute("aria-selected", "true")
    page.locator("#tab-fleet-over").click()
    only("#pane-fleet-over")
    assert page.url.endswith("#pane-fleet-over")
    wait_until(page, "() => !!document.querySelector('#fleet-chart svg')")
    page.locator("#tab-fleet-over").press("ArrowRight")
    only("#pane-fleet-data")
    expect(page.locator("#tab-fleet-data")).to_be_focused()
    # a link to a tab opens it
    page.goto(f"{base_url}/fleets/starlink#pane-fleet-data", wait_until="load")
    only("#pane-fleet-data")
    page.goto(f"{base_url}/fleets#pane-fleet-systems", wait_until="load")
    expect(page.locator("#pane-fleet-systems")).to_be_visible()
    expect(page.locator("#pane-fleet-constellations")).to_be_hidden()
    page.locator("#tab-fleet-operators").click()
    expect(page.locator("#pane-fleet-operators")).to_be_visible()
    expect(page.locator("#pane-fleet-systems")).to_be_hidden()
    # the crumb back to the index
    page.goto(f"{base_url}/fleets/gps", wait_until="load")
    for src in page.locator("#fleet-src-grouping, #fleet-src-definition").all():   # the publisher's own page
        assert src.get_attribute("href").startswith("https://")
    page.locator("#fleet-crumb-kind").click()
    page.wait_for_url("**/fleets#pane-fleet-systems")
    expect(page.locator("#pane-fleet-systems")).to_be_visible()
    page.goto(f"{base_url}/fleets/gps", wait_until="load")
    page.locator("#fleet-crumb-index").click()
    page.wait_for_url("**/fleets")
    expect(page.locator("h1")).to_have_text("Fleets")
    page.locator("#fleet-src-all").click()
    page.wait_for_url("**/sources")
    expect(page.locator("#page-sources")).to_be_visible(timeout=TIMEOUT)
    assert page.errors == []
    check_security(page)


def rows(page, table):
    return page.evaluate(f"""() => [...document.querySelectorAll('#{table} tbody tr')].map(r => ({{
        name: r.dataset.name, working: r.dataset.working, change: r.dataset.change, inactive: r.dataset.inactive}}))""")


def test_the_league_table_sorts(page, base_url):
    page.goto(f"{base_url}/fleets#pane-fleet-systems", wait_until="load")
    table = "fleet-table-system"
    start = rows(page, table)
    assert [r["name"] for r in start] == [r["name"] for r in sorted(start, key=lambda r: (-int(r["working"]), r["name"]))]
    num = lambda v: float("-inf") if v == "" else float(v)
    for key in ("name", "change", "inactive", "working"):
        page.locator(f"#{table}-sort-{key}").click()
        expect(page.locator(f"#{table}-sort-{key}")).to_have_attribute("aria-pressed", "true")
        got = rows(page, table)
        want = sorted(start, key=(lambda r: r["name"]) if key == "name" else (lambda r: (-num(r[key]), r["name"])))
        assert [r["name"] for r in got] == [r["name"] for r in want], key
    # a row's link opens its page
    first = page.locator(f"#{table} tbody tr").first.locator("a").first
    href = first.get_attribute("href")
    first.click()
    page.wait_for_url(f"**{href}")
    expect(page.locator("#fleet-working")).to_be_visible()
    # operators: names only (no pages yet); a row says where its figures come from
    page.goto(f"{base_url}/fleets#pane-fleet-operators", wait_until="load")
    assert len(rows(page, "fleet-table-operator")) > 5
    assert page.errors == []


def test_see_these_on_the_globe_opens_the_tracker_with_the_fleet_set(page, base_url):
    page.goto(f"{base_url}/fleets/starlink", wait_until="load")
    page.locator("#fleet-open-globe").click()
    expect(page).to_have_url(re.compile(r"/sat_visualisation\?constellation=Starlink$"))
    wait_for_globe(page)
    open_panel_tab(page, "filter")
    expect(page.locator("#chip-constellation-text")).to_contain_text("Starlink", timeout=TIMEOUT)
    # a system's page sets the system; the Data tab's list link also shows those no longer working
    page.goto(f"{base_url}/fleets/sdcm#pane-fleet-data", wait_until="load")
    expect(page.locator("#fleet-open-list")).to_have_attribute("href", "/sat_visualisation?system=SDCM&status=All")
    page.locator("#fleet-open-list").click()
    expect(page).to_have_url(re.compile(r"/sat_visualisation\?system=SDCM&status=All$"))
    wait_for_globe(page)
    open_panel_tab(page, "filter")
    expect(page.locator("#chip-system-text")).to_contain_text("SDCM", timeout=TIMEOUT)
    assert page.errors == []


def test_download_csv_saves_the_yearly_series(page, base_url):
    page.goto(f"{base_url}/fleets/gps#pane-fleet-data", wait_until="load")
    with page.expect_download() as info:
        page.locator("#fleet-csv").click()
    download = info.value
    assert download.suggested_filename == "sattrack-gps-yearly.csv"
    text = open(download.path(), encoding="utf-8").read()
    lines = [ln for ln in text.splitlines() if not ln.startswith("#")]
    assert lines[0] == "year,working_end_of_year,not_working_end_of_year,entered_orbit,came_down"
    # the same figures as the page's table (newest first there; the year's "(to ...)" note is the page's only)
    table = page.evaluate("() => [...document.querySelectorAll('#fleet-yearly tbody tr')].map(r => [...r.cells].map(c => c.firstChild.textContent.trim().replace(/,/g, '')))")
    assert [ln.split(",") for ln in lines[1:]][::-1] == table
    assert "GCAT (J. McDowell, planet4589.org), CC BY 4.0" in text
    assert page.errors == []


def test_the_copy_buttons_copy_the_figure_citation_and_link(page, base_url):
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.goto(f"{base_url}/fleets/starlink", wait_until="load")
    figure = page.locator("#fleet-cite-working")
    expect(figure).to_be_visible()
    figure.click()
    wait_until(page, "() => window.sattrackPage.copied && window.sattrackPage.copied.id === 'fleet-cite-working'")
    copied = page.evaluate("window.sattrackPage.copied")
    working = page.locator("#fleet-working").text_content()
    assert copied["ok"] and copied["text"].startswith(f"Starlink: {working} working satellites at the end of ")
    assert "Source: GCAT (J. McDowell, planet4589.org), CC BY 4.0" in copied["text"]
    assert copied["text"].endswith(f"{SITE}/fleets/starlink")
    expect(figure).to_have_text("Copied")
    page.locator("#tab-fleet-data").click()
    page.locator("#fleet-copy-cite").click()
    wait_until(page, "() => window.sattrackPage.copied.id === 'fleet-copy-cite'")
    cite = page.evaluate("window.sattrackPage.copied")
    assert cite["ok"] and cite["text"] == page.locator("#fleet-citation").text_content()
    page.locator("#fleet-copy-link").click()
    wait_until(page, "() => window.sattrackPage.copied.id === 'fleet-copy-link'")
    assert page.evaluate("window.sattrackPage.copied.text") == f"{SITE}/fleets/starlink"
    assert page.errors == []
    check_security(page)


# ---- the chart and the widths -------------------------------------------------------------------------------------

OVERFLOW_JS = """() => {
  const bad = [], main = document.querySelector('main').getBoundingClientRect();
  if (document.documentElement.scrollWidth > window.innerWidth) bad.push('page scrolls sideways: ' + document.documentElement.scrollWidth);
  for (const e of document.querySelectorAll('main *')) {
    if (e.closest('[hidden]') || e.closest('svg') || e.closest('.fl-scroll')) continue;
    const r = e.getBoundingClientRect();
    if (!r.width) continue;
    if (r.right > main.right + 1 || r.left < main.left - 1) bad.push('outside main: ' + (e.id || e.className || e.tagName) + ' ' + Math.round(r.left) + '-' + Math.round(r.right));
    if (e.children.length === 0 && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible')
      bad.push('clipped: ' + (e.id || e.className || e.tagName));
  }
  for (const s of document.querySelectorAll('.fl-scroll')) {
    if (s.scrollWidth > s.clientWidth + 1) bad.push('table scrolls: ' + s.parentElement.id + ' ' + s.scrollWidth + '>' + s.clientWidth + ' cols ' +
      [...s.querySelectorAll('tr')].slice(0, 2).map(r => [...r.cells].filter(c => c.offsetWidth).map(c => c.offsetWidth + ':' + c.textContent.slice(0, 14)).join('|')).join(' / '));
  }
  for (const svg of document.querySelectorAll('main svg')) {
    if (svg.closest('[hidden]')) continue;
    const box = svg.getBoundingClientRect();
    for (const t of svg.querySelectorAll('text')) {
      const r = t.getBoundingClientRect();
      if (r.left < box.left - 1 || r.right > box.right + 1 || r.top < box.top - 1 || r.bottom > box.bottom + 1)
        bad.push('chart label outside: ' + t.textContent);
    }
  }
  const h1 = document.querySelector('h1');
  return {bad, h1Lines: Math.round(h1.getBoundingClientRect().height / parseFloat(getComputedStyle(h1).lineHeight))};
}"""


@pytest.mark.parametrize("path, panes", [
    ("/fleets", ("constellations", "systems", "operators")),
    (f"/fleets/{LONGEST}", ("now", "over", "data")),
    ("/fleets/starlink", ("now", "over", "data")),
    ("/fleets/search-rescue-sarsat", ("now", "data")),
    ("/fleets/operator/spacex", ("now", "over", "data")),
])
def test_text_never_overflows_at_any_width(browser, base_url, path, panes):
    context = browser.new_context(viewport={"width": WIDTHS[0], "height": 900})
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base_url + path, wait_until="load")
        pg.evaluate("document.fonts.ready")
        for width in WIDTHS:
            pg.set_viewport_size({"width": width, "height": 900})
            pg.wait_for_function(f"() => document.documentElement.clientWidth <= {width}")
            for pane in panes:
                pg.locator(f"#tab-fleet-{pane}").click()
                if pane == "over":
                    pg.wait_for_function("() => { const s = document.querySelector('#fleet-chart svg'); return s && Math.abs(s.getBoundingClientRect().width - document.querySelector('#fleet-chart').clientWidth) < 2; }")
                result = pg.evaluate(OVERFLOW_JS)
                assert result["bad"] == [], (path, width, pane, result["bad"])
        assert errors == []
    finally:
        context.close()


def test_the_chart_is_drawn_from_the_series(page, base_url):
    page.goto(f"{base_url}/fleets/starlink#pane-fleet-over", wait_until="load")
    wait_until(page, "() => !!document.querySelector('#fleet-chart svg')")
    series = page.evaluate("JSON.parse(document.querySelector('#fleet-chart').dataset.series)")
    n = len(series["years"])
    assert page.locator("#fleet-chart svg .fl-hit").count() == n
    last = page.locator("#fleet-chart svg .fl-hit title").nth(n - 1).text_content()
    assert last.startswith(str(series["years"][-1])) and f"{series['w'][-1]:,} working" in last
    assert page.locator("#fleet-chart svg .fl-add").count() == sum(1 for v in series["add"] if v)
    assert page.errors == []


def test_operator_rows_open_their_pages_and_the_words_are_sourced(page, base_url):
    """Operators (owner, 23 Dec 2026): a row opens its page, with Now, Over time and Data, said to count by the operator
    at launch, and no globe button (the tracker has no operator filter); its fleets link to their pages. Each kind's
    definition names its source, a link to the publisher's own page."""
    page.goto(f"{base_url}/fleets#pane-fleet-operators", wait_until="load")
    expect(page.locator("#fleet-what-operator")).to_be_visible()
    assert page.locator("#fleet-what-operator-src").get_attribute("href").startswith("https://")
    row = page.locator("#fleet-table-operator tbody tr").first.locator("a")
    href = row.get_attribute("href")
    assert href.startswith("/fleets/operator/")
    row.click()
    page.wait_for_url(f"**{href}")
    expect(page.locator("#fleet-operator-note")).to_contain_text("operator at launch")
    expect(page.locator("#fleet-open-globe")).to_have_count(0)
    page.locator("#tab-fleet-over").click()
    wait_until(page, "() => !!document.querySelector('#fleet-chart svg')")
    page.locator("#tab-fleet-now").click()
    fleets = page.locator("[id^=fleet-op-fleet-]")
    if fleets.count():
        target = fleets.first.get_attribute("href")
        fleets.first.click()
        page.wait_for_url(f"**{target}")
        expect(page.locator("#fleet-open-globe")).to_be_visible()   # near the top, on the Now tab and every other
        page.locator("#tab-fleet-data").click()
        expect(page.locator("#fleet-open-globe")).to_be_visible()
    for kind in ("constellation", "system"):
        page.goto(f"{base_url}/fleets#pane-fleet-{kind}s", wait_until="load")
        assert page.locator(f"#fleet-what-{kind}-src").get_attribute("href").startswith("https://")
    assert page.errors == []


def test_all_fleets_in_the_fleets_menu_opens_the_section(page, base_url):
    """Fleets > "All fleets" from a Dash page opens /fleets, a full page load (the server writes it)."""
    page.goto(base_url + "/sources", wait_until="domcontentloaded")
    expect(page.locator("#page-sources")).to_be_visible(timeout=TIMEOUT)
    page.wait_for_load_state("networkidle")   # nothing of the page's own still loading when it is left
    page.locator("#nav-fleets").click()
    page.locator("#nav-fleets-all").click()
    page.wait_for_url("**/fleets")
    expect(page.locator("#page-fleets h1")).to_have_text("Fleets")
    assert page.errors == []
