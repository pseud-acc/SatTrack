"""E2E: the Fleets section, /fleets and /fleets/<slug> (D-120), on the sample in headless Chromium.

- The pages read in full with JavaScript off: every pane shown, the tab links jump to them, the copy buttons (which
  need the script) hidden.
- Every control does something (no dead controls; tests/e2e/test_production_controls.py checks this list covers
  every control the pages show): the tabs show one pane each and follow the address; the league table's headings
  sort it (the order worked out here, from the rows' own figures); "See these on the globe" opens the tracker with
  the fleet set; "Download CSV" saves the yearly series; the copy buttons copy the figure, the citation and the link.
- The Over time chart is drawn from the page's series, with every label inside the chart.
- Text never overflows (owner, 22 Dec 2026), at 1440/1366/1280/1024/768/390/360, on the index and on the fleet with the
  longest name in the sample, "Tracking and Data Relay Satellite System (TDRSS)", on Starlink (the biggest figures), on
  the operator with the longest name, and on every operator's list (/fleets/operator, over a thousand rows).
- Operators by today's operator (D-120 as built, current operator): the index's 50 largest lead to every operator's
  list, which sorts (including by the count by operator at launch) and opens each page; an operator page whose count by
  operator at launch differs says so in one line, whose "Data" link opens the yearly table with both counts.
- No JavaScript or console error, no failed request, no off-site request beyond the page shell's, no CSP report.
"""
import re
from datetime import date, timedelta

import pytest
from playwright.sync_api import expect

from tests.e2e.test_journeys import open_panel_tab, wait_for_globe
from tests.e2e.test_viewer import check_security, wait_until

SITE = "https://www.sattrackapp.com"
TIMEOUT = 20_000
WIDTHS = (1440, 1366, 1280, 1024, 768, 390, 360, 320)   # 320: the narrowest supported width (31 Dec 2026)
LONGEST = "tracking-and-data-relay-satellite-system-tdrss"
LONGEST_OPERATOR = "operator/eutelsat-americas"   # the longest operator name fleet_yearly's sample has (17 characters)
LONGEST_NAMES = "operator/telesat-skynet"           # the longest satellite name in the sample, "TELSTAR 4 (TELSTAR 402R)"
DIFFERS = "operator/nro"                          # by operator at launch: 324 working against 322 today (the sample)

# Each control the pages show, by id (or id pattern), and the test below that checks what it does
CONTROLS = {
    r"\(no id\) <a href=.https://docs\.fcc\.gov/.+": "test_the_filings_controls_are_checked_in_their_own_file",   # a plain link
    r"ff-.+": "test_the_filings_controls_are_checked_in_their_own_file",
    r"tab-fleet-(now|over|sats|data)": "test_the_tabs_show_one_pane_and_follow_the_address",
    r"fleet-sats-sort-(name|id|status|launch|orbit|operator)": "test_the_satellites_tab_sorts_pages_and_opens_satellites",
    r"fleet-sats-(prev|next)": "test_the_satellites_tab_sorts_pages_and_opens_satellites",
    r"fleet-sat-\d+": "test_the_satellites_tab_sorts_pages_and_opens_satellites",
    r"fleet-sats-csv(-more)?": "test_the_satellites_tab_sorts_pages_and_opens_satellites",
    r"fleet-sats-show-(all|working|idle|gone)": "test_past_satellites_are_listed_and_can_be_chosen",
    r"fleet-flown-(\d+|all)|fleet-gone-list": "test_past_satellites_are_listed_and_can_be_chosen",
    r"fleet-sats-src-info": "test_the_satellites_tab_sorts_pages_and_opens_satellites",
    r"tab-fleet-(constellations|systems|operators)": "test_the_tabs_show_one_pane_and_follow_the_address",
    r"fleet-table-(constellation|system|operator)-sort-(name|working|change|inactive)": "test_the_league_table_sorts",
    # /fleets, the way in (tests/e2e/test_fleets_entry.py)
    r"fleet-row-.+|fleet-found-.+": "test_a_row_lights_its_fleet_and_opens_its_page",
    r"fleet-about-(why|words|how|inside)": "test_the_answers_show_one_at_a_time_and_lead_on",
    r"fleet-(why|words|how)-.+": "test_the_answers_show_one_at_a_time_and_lead_on",
    r"fleet-use-.+": "test_a_filter_narrows_the_list_and_the_globe_at_once",
    r"fleet-table-operator-all-sort-(name|working|change|inactive|launch)": "test_every_operators_list_sorts_and_opens_pages",
    r"fleet-all-operators": "test_every_operators_list_sorts_and_opens_pages",
    r"fleet-launch-data": "test_the_operator_at_launch_note_leads_to_both_counts",
    r"fleet-link-.+": "test_the_league_table_sorts",
    r"fleet-open-globe": "test_see_these_on_the_globe_opens_the_tracker_with_the_fleet_set",
    r"fleet-show-table": "test_show_as_table_opens_the_charts_figures",
    r"fleet-all-data": "test_show_as_table_opens_the_charts_figures",
    r"fleet-cite-info": "test_the_copy_buttons_copy_the_figure_citation_and_link",
    r"fleet-daily-csv": "test_the_csvs_save_the_days_and_the_year_ends",
    r"fleet-csv": "test_the_csvs_save_the_days_and_the_year_ends",
    r"fleet-cite-working|fleet-copy-cite|fleet-copy-link": "test_the_copy_buttons_copy_the_figure_citation_and_link",
    r"fleet-crumb-.+": "test_the_tabs_show_one_pane_and_follow_the_address",
    r"fleet-src-all|fleet-src-info": "test_the_tabs_show_one_pane_and_follow_the_address",   # credits behind ⓘ (D1)
    r"fleet-what(-(constellation|system|operator))?-src": "test_operator_rows_open_their_pages_and_the_words_are_sourced",
    r"fleet-op-fleet-.+": "test_operator_rows_open_their_pages_and_the_words_are_sourced",
    r"fleet-what(-(constellation|system|operator))?-src-info|fleet-src-definition-info": "test_the_source_bubbles_open_and_close",
    r"fleet-src-(grouping|definition)": "test_the_tabs_show_one_pane_and_follow_the_address",
    r"fleet-more-(constellations|systems)": "test_fleets_under_in_orbit_opens_the_section_and_its_links_lead_on",
    r"fleet-stations": "test_fleets_under_in_orbit_opens_the_section_and_its_links_lead_on",   # pinned card (D-121)
}

CONTROLS_JS = """() => [...document.querySelectorAll('main a[href], main button')]
  .filter(e => !e.hidden && e.getBoundingClientRect().width > 0 && !e.closest('[hidden]'))
  .map(e => e.id || ('(no id) ' + e.outerHTML.slice(0, 80)))"""


def test_the_filings_controls_are_checked_in_their_own_file():
    """The US filings' switch, buttons and bubbles on these pages (D-151)."""
    from tests.e2e import test_fcc_filings
    assert callable(test_fcc_filings.test_the_switch_hides_the_filings_on_every_fleets_page)


def test_the_pages_read_in_full_without_javascript(browser, base_url):
    context = browser.new_context(java_script_enabled=False)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        assert pg.goto(f"{base_url}/fleets/starlink").status == 200
        for pane in ("#pane-fleet-now", "#pane-fleet-over", "#fleet-sources", "#fleet-citation", "#fleet-all-data"):
            expect(pg.locator(pane)).to_be_visible()
        expect(pg.locator("#fleet-copy-cite")).to_be_hidden()
        expect(pg.locator("#fleet-cite-working")).to_be_hidden()
        pg.locator("#fleet-show-table").click()                      # the figures as a table: a native toggle, no script
        expect(pg.locator("#fleet-yearly")).to_be_visible()
        pg.locator("#tab-fleet-over").click()
        assert pg.url.endswith("#pane-fleet-over")
        assert pg.goto(f"{base_url}/fleets").status == 200
        for pane in ("#pane-fleet-constellations", "#pane-fleet-systems", "#pane-fleet-operators"):
            expect(pg.locator(pane)).to_be_visible()
        for part in ("#fleet-find", "#fleet-globe", "#fleet-about-why", "#fleet-words-system"):   # they need the script
            expect(pg.locator(part)).to_be_hidden()
        for about in pg.locator(".fe-pane").all():
            expect(about).to_be_visible()
    finally:
        context.close()


def test_the_tabs_show_one_pane_and_follow_the_address(page, base_url):
    page.goto(f"{base_url}/fleets/starlink", wait_until="load")
    panes = ["#pane-fleet-now", "#pane-fleet-over", "#pane-fleet-sats"]
    expect(page.locator("#tab-fleet-data")).to_have_count(0)   # no Data tab (owner, 24 Dec 2026: "Happy with recommendation A")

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
    only("#pane-fleet-sats")
    expect(page.locator("#tab-fleet-sats")).to_be_focused()
    page.locator("#tab-fleet-sats").press("ArrowRight")
    only("#pane-fleet-now")
    expect(page.locator("#tab-fleet-now")).to_be_focused()
    # a link to a tab opens it
    page.goto(f"{base_url}/fleets/starlink#pane-fleet-sats", wait_until="load")
    only("#pane-fleet-sats")
    page.goto(f"{base_url}/fleets/starlink#pane-fleet-data", wait_until="load")   # an old link to the Data tab: Now
    only("#pane-fleet-now")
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
    expect(page.locator("h1")).to_contain_text("satellites")
    # the credits sit behind a ⓘ (owner, 24 Dec 2026: "visible citation blocks are clunky"): only the caution shows
    expect(page.locator("#fleet-src-pop")).to_be_hidden()
    expect(page.locator("#fleet-sources")).to_contain_text("must not be used for conjunction")
    page.locator("#fleet-src-info").click()
    expect(page.locator("#fleet-src-pop")).to_contain_text("GCAT")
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
    page.locator("#fleet-compare-systems summary").click()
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
    # a system's page sets the system
    page.goto(f"{base_url}/fleets/sdcm", wait_until="load")
    page.locator("#fleet-open-globe").click()
    expect(page).to_have_url(re.compile(r"/sat_visualisation\?system=SDCM"))
    wait_for_globe(page)
    open_panel_tab(page, "filter")
    expect(page.locator("#chip-system-text")).to_contain_text("SDCM", timeout=TIMEOUT)
    assert page.errors == []


def test_the_csvs_save_the_days_and_the_year_ends(page, base_url):
    page.goto(f"{base_url}/fleets/gps#pane-fleet-over", wait_until="load")
    expect(page.locator("#fleet-daily-csv")).to_have_text("Download this chart's data (CSV)")
    with page.expect_download() as info:
        page.locator("#fleet-daily-csv").click()
    assert info.value.suggested_filename == "sattrack-gps-daily.csv"
    days = [ln for ln in open(info.value.path(), encoding="utf-8").read().splitlines() if not ln.startswith("#")]
    assert len(days) - 1 == len(daily(page)["days"])
    page.locator("#fleet-show-table").click()
    expect(page.locator("#fleet-csv")).to_have_text("Download these yearly figures (CSV)")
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
    page.locator("#tab-fleet-over").click()
    page.locator("#fleet-cite-info").scroll_into_view_if_needed()   # (a scroll closes an open bubble)
    page.wait_for_timeout(200)
    page.locator("#fleet-cite-info").click()   # the citation behind its ⓘ, under the chart
    expect(page.locator("#fleet-citation")).to_be_visible()
    page.locator("#fleet-cite-info").click()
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
    if (e.closest('[hidden]') || e.closest('svg') || e.closest('.fl-scroll') || e.closest('.fe-tabs')) continue;   // .fe-tabs: a line of choices that scrolls sideways by itself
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
    (f"/fleets/{LONGEST}", ("now", "over", "sats")),
    ("/fleets/starlink", ("now", "over", "sats")),
    ("/fleets/search-rescue-sarsat", ("now", "sats")),
    ("/fleets/operator/spacex", ("now", "over", "sats")),
    (f"/fleets/{LONGEST_OPERATOR}", ("now", "over")),
    (f"/fleets/{DIFFERS}", ("now", "over")),
    (f"/fleets/{LONGEST_NAMES}", ("now", "over", "sats")),
    ("/fleets/operator", ()),
    ("/fleets/operator/contel", ("now", "over")),   # an operator found only at launch
    ("/fleets/operator/intelsat-sa-us", ("now", "over", "sats")),   # satellites launched by others: "launched by ..."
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
            if not panes:   # a page with no tabs (every operator's list)
                result = pg.evaluate(OVERFLOW_JS)
                assert result["bad"] == [], (path, width, result["bad"])
            for pane in panes:
                pg.locator(f"#tab-fleet-{pane}").click()
                if path == "/fleets":   # with its table unfolded
                    pg.evaluate("p => { document.getElementById('fleet-compare-' + p).open = true }", pane)
                if pane == "sats":   # the whole list, loaded when the tab opens
                    pg.wait_for_function("() => window.sattrackPage.sats || window.sattrackPage.satsError")
                if pane == "over":
                    pg.wait_for_function("() => { const s = document.querySelector('#fleet-chart svg'); return s && Math.abs(s.getBoundingClientRect().width - document.querySelector('#fleet-chart').clientWidth) < 2; }")
                    pg.evaluate("document.getElementById('fleet-table-toggle').open = true")   # with its table showing
                result = pg.evaluate(OVERFLOW_JS)
                assert result["bad"] == [], (path, width, pane, result["bad"])
        assert errors == []
    finally:
        context.close()


def test_the_chart_is_drawn_from_the_series(page, base_url):
    page.goto(f"{base_url}/fleets/starlink#pane-fleet-over", wait_until="load")
    wait_until(page, "() => !!document.querySelector('#fleet-chart svg')")
    n = len(daily(page)["days"])
    # a stepped line has two points a day a figure changed
    assert page.locator("#fleet-chart svg .fl-launched").get_attribute("d").count(",") == 2 * n
    assert page.locator("#fleet-chart svg .fl-wline").get_attribute("d").count(",") == 2 * n
    assert page.errors == []


def test_operator_rows_open_their_pages_and_the_words_are_sourced(page, base_url):
    """Operators (owner, 23 Dec 2026): a row opens its page, with Now, Over time and Data, said to count by today's
    operator, with its globe button (the tracker's Operator filter); its fleets link to their pages. Each kind's
    definition names its source, a link to the publisher's own page."""
    page.goto(f"{base_url}/fleets#pane-fleet-operators", wait_until="load")
    expect(page.locator("#fleet-what-operator")).to_be_visible()
    assert page.locator("#fleet-what-operator-src").get_attribute("href").startswith("https://")   # behind its ⓘ
    row = page.locator("#pane-fleet-operators .fe-list a").first
    href = row.get_attribute("href")
    assert href.startswith("/fleets/operator/")
    row.click()
    page.wait_for_url(f"**{href}")
    expect(page.locator("#fleet-operator-note")).to_contain_text("Counted by today's operator")
    expect(page.locator("#fleet-open-globe")).to_be_visible()   # the tracker's Operator filter (owner, 24 Dec 2026)
    page.locator("#tab-fleet-over").click()
    wait_until(page, "() => !!document.querySelector('#fleet-chart svg')")
    page.locator("#tab-fleet-now").click()
    fleets = page.locator("[id^=fleet-op-fleet-]")
    if fleets.count():
        target = fleets.first.get_attribute("href")
        fleets.first.click()
        page.wait_for_url(f"**{target}")
        expect(page.locator("#fleet-open-globe")).to_be_visible()   # near the top, on the Now tab and every other
        page.locator("#tab-fleet-sats").click()
        expect(page.locator("#fleet-open-globe")).to_be_visible()
    for kind in ("constellation", "system"):
        page.goto(f"{base_url}/fleets#pane-fleet-{kind}s", wait_until="load")
        assert page.locator(f"#fleet-what-{kind}-src").get_attribute("href").startswith("https://")
    assert page.errors == []


def test_fleets_under_in_orbit_opens_the_section_and_its_links_lead_on(page, base_url):
    """Fleets, the first entry under In orbit (D-147), from a Dash page opens /fleets, a full page load (the server
    writes it), with In orbit lit; the links the old Fleets menu had besides the fleets (D-121) open their pages: all
    constellations and all satellite systems compared, and Space stations on the globe when the data has any working."""
    page.goto(base_url + "/sources", wait_until="domcontentloaded")
    expect(page.locator("#page-sources")).to_be_visible(timeout=TIMEOUT)
    page.wait_for_load_state("networkidle")   # nothing of the page's own still loading when it is left
    page.locator("#nav-orbit").hover()
    page.locator("#nav-orbit-pv-fleets").click()
    page.wait_for_url("**/fleets")
    expect(page.locator("#page-fleets h1")).to_contain_text("satellites")
    expect(page.locator("#nav-orbit")).to_have_attribute("aria-current", "page")
    # each tab's heading carries its History comparison (owner, 24 Dec 2026), the Operators tab none
    for ident, heading, pane in (("fleet-more-constellations", "Satellite constellations", "constellations"),
                                 ("fleet-more-systems", "Satellite systems", "systems")):
        page.goto(base_url + "/fleets", wait_until="load")
        page.locator(f"#tab-fleet-{pane}").click()
        link = page.locator(f"#pane-fleet-{pane} .fl-hrow #{ident}")
        expect(link).to_be_visible()
        expect(link).to_have_text("Compare them all \u203a")
        link.click()
        expect(page.locator(".x-ptitle")).to_have_text(heading, timeout=TIMEOUT)
        expect(page.locator("#nav-orbit")).to_have_class(re.compile(r"\bactive\b"))
        page.wait_for_load_state("networkidle")
    page.goto(base_url + "/fleets", wait_until="load")
    # Space stations: a card pinned above the fleets, always (owner, 24 Dec 2026: "far too hidden"); it opens the tracker
    # with the stations-only switch on
    stations = page.locator("#fleet-stations")
    expect(stations).to_be_visible(timeout=TIMEOUT)
    assert stations.get_attribute("href") == "/sat_visualisation?stations=1"
    stations.click()
    expect(page).to_have_url(re.compile(r"/sat_visualisation\?stations=1$"), timeout=TIMEOUT)
    expect(page.locator("#stations-only-switch")).to_be_checked(timeout=TIMEOUT)
    assert page.errors == []


# ---- /fleets, the way in (app/core/fleet_entry.py, static/viewer/fleets_entry.js) --------------------------------------

def open_index(page, base, where=""):
    page.goto(f"{base}/fleets{where}", wait_until="load")
    page.wait_for_function("() => window.sattrackFleets && (window.sattrackFleets.ready || window.sattrackFleets.error)", timeout=30_000)
    assert page.evaluate("window.sattrackFleets.error") is None


def caption(page):
    return page.locator("#fleet-caption").inner_text()


def lit(page):
    return page.evaluate("window.sattrackFleets.lit")


def in_sight(page, selector):
    return page.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return r.width > 0 && r.top >= 0 && r.bottom <= innerHeight }", selector)


@pytest.mark.alone
def test_a_row_lights_its_fleet_and_opens_its_page(page, base_url):
    open_index(page, base_url)
    whole = lit(page)
    assert whole > 0 and "constellations" in caption(page)
    row = page.locator("#fleet-row-oneweb")
    row.hover()
    assert caption(page).startswith("OneWeb: ") and 0 < lit(page) < whole
    assert row.evaluate("e => getComputedStyle(e).backgroundColor !== 'rgba(0, 0, 0, 0)'")
    assert page.evaluate("window.sattrackFleets.ms") < 100   # at once (owner, 28 Dec 2026: "much more responsive")
    assert page.evaluate("window.sattrackFleets.globe.since") == float("-inf")   # with no fade
    assert in_sight(page, "#fleet-caption")
    page.mouse.move(2, 2)
    page.locator("#fleet-row-starlink").focus()   # the keyboard does the same
    assert caption(page).startswith("Starlink: ")
    row.click()
    page.wait_for_url("**/fleets/oneweb")
    # one whose orbits nobody publishes says so
    open_index(page, base_url, "#pane-fleet-operators")
    dark = page.locator("#fleet-row-operator-nro")
    if dark.count():
        dark.hover()
        assert "nobody publishes" in caption(page) and lit(page) == 0
    assert page.errors == []
    check_security(page)


def test_the_kinds_share_one_globe_and_the_search_covers_them_all(page, base_url):
    open_index(page, base_url)
    counts = {}
    for kind in ("constellations", "systems", "operators"):
        page.locator(f"#tab-fleet-{kind}").click()
        assert page.locator(f"#pane-fleet-{kind} #fleet-globe").count() == 1 and page.locator("#fleet-globe").is_visible()
        counts[kind] = lit(page)
    assert len(set(counts.values())) == 3
    box = page.locator("#fleet-find")
    box.fill("starlink")
    expect(page.locator("#fleet-found-rows .fe-list a").first).to_be_visible()
    assert page.locator("#fleet-found #fleet-globe").count() == 1 and "match" in page.locator("#fleet-found-count").inner_text()
    assert not page.locator("#pane-fleet-operators").is_visible()
    box.fill("zzzz")
    expect(page.locator("#fleet-found-count")).to_contain_text("Nothing matches")
    page.locator("#tab-fleet-systems").click()   # a kind ends the search
    assert box.input_value() == "" and page.locator("#pane-fleet-systems").is_visible() and lit(page) == counts["systems"]
    box.fill("oneweb")
    box.press("Enter")
    page.wait_for_url("**/fleets/oneweb")
    assert page.errors == []


def test_the_answers_show_one_at_a_time_and_lead_on(page, base_url):
    open_index(page, base_url)
    for about in ("words", "how", "inside", "why"):
        page.locator(f"#fleet-about-{about}").click()
        assert page.locator(".fe-pane").evaluate_all("p => p.filter(e => e.offsetWidth).map(e => e.dataset.about)") == [about]
        assert page.locator(f"#fleet-about-{about}").get_attribute("aria-pressed") == "true"
    page.locator("#fleet-about-words").click()
    page.wait_for_function("""() => { const c = document.querySelector('.fe-words canvas'); if (c.width < 60) return false;
      return c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some(v => v) }""", timeout=TIMEOUT)
    for kind in ("system", "operator", "constellation"):
        page.locator(f"#fleet-words-{kind}").click()
        expect(page.locator(f"#pane-fleet-{kind}s")).to_be_visible()
        assert in_sight(page, f"#tab-fleet-{kind}s")
    page.locator("#fleet-about-how").click()
    for ident in ("celestrak", "gcat"):
        assert page.locator(f"#fleet-how-{ident}").get_attribute("href").startswith("https://")
    page.locator("#fleet-about-why").click()
    page.locator("#fleet-why-starlink").click()
    page.wait_for_url("**/fleets/starlink")
    assert page.errors == []


def test_a_filter_narrows_the_list_and_the_globe_at_once(page, fleets_url):
    """The filters come with the fleet_profiles dataset, so on its sample."""
    open_index(page, fleets_url)
    page.locator("#fleet-why-navigation").click()
    pane = page.locator("#pane-fleet-systems")
    expect(pane).to_be_visible()
    uses = pane.locator(".fe-list a").evaluate_all("a => a.filter(e => e.offsetWidth).map(e => e.dataset.use)")
    assert uses and set(uses) == {"navigation"} and page.locator("#fleet-use-system-navigation").get_attribute("aria-pressed") == "true"
    some = lit(page)
    assert "tell phones" in caption(page)
    page.locator("#fleet-use-system-all").click()
    assert lit(page) > some and pane.locator(".fe-list a").evaluate_all("a => a.every(e => e.offsetWidth)")
    assert page.errors == []


def test_without_webgl_the_list_takes_the_whole_width(browser, base_url):
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        pg.add_init_script("const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (k, ...a) { return /webgl/.test(k) ? null : g.call(this, k, ...a) }")
        pg.goto(f"{base_url}/fleets", wait_until="load")
        pg.wait_for_function("() => window.sattrackFleets && window.sattrackFleets.error")
        expect(pg.locator("#fleet-globe")).to_be_hidden()
        assert pg.locator("#pane-fleet-constellations .fe-list").bounding_box()["width"] > 1000
        pg.locator("#tab-fleet-operators").click()
        pg.locator("#fleet-find").fill("iridium")
        expect(pg.locator("#fleet-found-rows .fe-list a").first).to_be_visible()
        pg.locator("#fleet-found-rows .fe-list a").first.click()
        pg.wait_for_url(re.compile(r"/fleets/.*iridium"))
    finally:
        context.close()


# ---- hover cards (owner, 23 Dec 2026: "plots ... should have hovertext annotations") -----------------------------------

TIP_JS = """() => { const t = document.getElementById('fleet-tip'); if (!t || t.hidden) return null;
  const r = t.getBoundingClientRect();
  return {lines: window.sattrackPage.tip.lines, left: r.left, right: r.right, top: r.top, bottom: r.bottom,
          vw: document.documentElement.clientWidth, vh: window.innerHeight, flipped: t.classList.contains('fl-tip-left')}; }"""


def daily(pg):
    return pg.evaluate("JSON.parse(document.querySelector('#fleet-chart').dataset.daily)")


def expected_tip(series, day):
    """The card of one day (days since 1 Jan 1970), from the page's own figures: the last change on or before it."""
    at = max(i for i, d in enumerate(series["days"]) if d <= day)
    was = (series["launched"][at - 1], series["down"][at - 1]) if at else (0, 0)
    up, down = series["launched"][at] - was[0], series["down"][at] - was[1]
    when = date(1970, 1, 1) + timedelta(days=day)
    same = series["days"][at] == day
    return ([f"{when.day} {when.strftime('%b %Y')}", f"Launched so far: {series['launched'][at]:,}", f"Working: {series['w'][at]:,}",
             f"In orbit, not working: {series['i'][at]:,}", f"Came down so far: {series['down'][at]:,}"]
            + ([f"Launched that day: +{up:,}"] if same and up else []) + ([f"Came down that day: {down:,}"] if same and down else [])
            + [f"In orbit: {series['w'][at] + series['i'][at]:,}"])


def check_tip(tip, series, day):
    assert tip, day
    assert tip["lines"] == expected_tip(series, day)
    assert 0 <= tip["left"] and tip["right"] <= tip["vw"] and 0 <= tip["top"] and tip["bottom"] <= tip["vh"], tip


@pytest.mark.parametrize("width, path", [(1366, "starlink"), (390, "starlink"), (1366, LONGEST_OPERATOR),
                                         (390, LONGEST_OPERATOR)])
def test_the_chart_has_a_hover_card_for_every_day(browser, base_url, width, path):
    """Mouse at 1366, touch at 390: the card names the day, each running total, what happened that day and the
    total in orbit; it stays inside the window, flipping left near the right edge; a tap elsewhere hides it; the arrow
    keys step through the days a figure changed."""
    touch = width < 500
    context = browser.new_context(viewport={"width": width, "height": 900}, has_touch=touch, is_mobile=touch)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"{base_url}/fleets/{path}#pane-fleet-over", wait_until="load")
        pg.wait_for_function("() => !!document.querySelector('#fleet-chart svg')")
        series = daily(pg)
        first, last = series["days"][0], series["to"]
        pg.locator("#fleet-chart").scroll_into_view_if_needed()
        box = pg.locator("#fleet-chart svg").bounding_box()
        left, right = 44, 44 if width < 520 else 56   # the axis labels' room
        for part in (0.002, 0.5, 0.998):
            x, y = box["x"] + left + part * (box["width"] - left - right), box["y"] + 40
            if touch:
                pg.touchscreen.tap(x, y)
            else:
                pg.mouse.move(x, y)
            tip = pg.evaluate(TIP_JS)
            day = pg.evaluate("window.sattrackPage.tip.day")
            assert abs(day - (first + part * (last - first + 1))) <= 2 + (last - first) / (box["width"] - left - right)
            check_tip(tip, series, day)
            w = tip["right"] - tip["left"]
            if x + 14 + w > tip["vw"] - 8 and x - 14 - w >= 8:   # no room on the right, room on the left: it flips
                assert tip["flipped"] and tip["right"] <= x, tip
            if touch and part > 0.9:
                assert tip["flipped"], tip   # on a phone the last day is always near the edge
        if touch:
            pg.touchscreen.tap(20, pg.locator("h1").bounding_box()["y"] + 5)
        else:
            pg.mouse.move(5, 5)
        assert pg.evaluate(TIP_JS) is None
        pg.locator("#fleet-chart svg").focus()
        check_tip(pg.evaluate(TIP_JS), series, last)
        changes = [d for d in series["days"] if d < last]
        for want in changes[-1:-3:-1]:   # back through the days a figure changed
            pg.keyboard.press("ArrowLeft")
            check_tip(pg.evaluate(TIP_JS), series, want)
        pg.keyboard.press("ArrowRight")
        check_tip(pg.evaluate(TIP_JS), series, changes[-1])
        pg.keyboard.press("Home")
        check_tip(pg.evaluate(TIP_JS), series, first)
        pg.keyboard.press("Escape")
        assert pg.evaluate(TIP_JS) is None
        assert errors == []
    finally:
        context.close()


def test_the_league_tables_trend_lines_have_hover_cards(page, base_url):
    page.goto(f"{base_url}/fleets", wait_until="load")
    page.locator("#fleet-compare-constellations summary").click()
    spark = page.locator("#fleet-table-constellation svg.fl-spark").first
    spark.scroll_into_view_if_needed()
    vals = [int(v) for v in spark.get_attribute("data-w").split(",")]
    first, name = int(spark.get_attribute("data-first")), spark.get_attribute("data-name")
    box = spark.bounding_box()
    page.mouse.move(box["x"] + box["width"] - 2, box["y"] + box["height"] / 2)
    tip = page.evaluate(TIP_JS)
    assert tip and tip["lines"] == [f"{name} · {first + len(vals) - 1}", f"Working at the year end: {vals[-1]:,}"]
    assert tip["right"] <= tip["vw"]
    spark.focus()
    page.keyboard.press("Home")
    assert page.evaluate(TIP_JS)["lines"][0] == f"{name} · {first}"
    assert page.errors == []


# ---- the top bar on server pages: tests/e2e/test_top_bar.py checks it at every width, with the Dash pages' ----------

@pytest.mark.parametrize("width", [1366, 390])
def test_the_source_bubbles_open_and_close(browser, base_url, width):
    """Owner, 23 Dec 2026: a definition's source is "a clickable hovertext info bubble at most": hidden until its ⓘ is
    clicked or tapped (or hovered on a desktop), inside the window, closed by Escape, a tap elsewhere or the ⓘ again."""
    phone = width < 768
    context = browser.new_context(viewport={"width": width, "height": 900}, has_touch=phone, is_mobile=phone)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        for path, ident in (("/fleets#pane-fleet-constellations", "fleet-what-constellation-src"),
                            ("/fleets#pane-fleet-operators", "fleet-what-operator-src"),
                            ("/fleets/gps", "fleet-what-src")):
            pg.goto(base_url + path, wait_until="load")
            button, pop, link = pg.locator(f"#{ident}-info"), pg.locator(f"#{ident}-pop"), pg.locator(f"#{ident}")
            button.scroll_into_view_if_needed()
            expect(pop).to_be_hidden()
            (button.tap if phone else button.click)()
            expect(pop).to_be_visible()
            expect(button).to_have_attribute("aria-expanded", "true")
            assert link.get_attribute("href").startswith("https://") and "wikipedia" not in link.get_attribute("href")
            r, vw = pop.bounding_box(), pg.evaluate("document.documentElement.clientWidth")
            assert r["x"] >= 0 and r["x"] + r["width"] <= vw, (path, width, r)
            assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if phone:
                words = pg.locator(f"#{ident.rsplit('-src', 1)[0]} b").bounding_box()   # the definition's own word
                pg.touchscreen.tap(words["x"] + 3, words["y"] + 3)   # a tap elsewhere
            else:
                pg.keyboard.press("Escape")
            expect(pop).to_be_hidden()
            if not phone:
                pg.mouse.move(2, 2)   # the pointer off the ⓘ, then back onto it
                button.hover()
                expect(pop).to_be_visible()
                # ... and it stays open past the 150 ms close pause that leaving the ⓘ started (a stale close used to
                # hide it, so the check above failed whenever it came late: CI, #241)
                pg.wait_for_timeout(400)
                expect(pop).to_be_visible()
                pg.mouse.move(2, 2)
                expect(pop).to_be_hidden()
                button.click()
                button.click()   # the ⓘ again closes it
                expect(pop).to_be_hidden()
        assert errors == []
    finally:
        context.close()


def test_every_operators_list_sorts_and_opens_pages(page, base_url):
    """The index shows the 50 largest operators by today's operator; "All N operators" opens /fleets/operator, every
    operator, whose headings sort it (the order worked out here, from the rows' own figures) and whose rows open their
    pages. The count by operator at launch is a column of its own."""
    page.goto(f"{base_url}/fleets#pane-fleet-operators", wait_until="load")
    assert len(rows(page, "fleet-table-operator")) == 50
    link = page.locator("#fleet-all-operators")
    total = int(re.search(r"All ([\d,]+) operators", link.inner_text()).group(1).replace(",", ""))
    link.click()
    page.wait_for_url("**/fleets/operator")
    table = "fleet-table-operator-all"
    start = page.evaluate(f"""() => [...document.querySelectorAll('#{table} tbody tr')].map(r => ({{
        name: r.dataset.name, working: r.dataset.working, change: r.dataset.change, inactive: r.dataset.inactive,
        launch: r.dataset.launch}}))""")
    assert len(start) == total > 1000
    num = lambda v: float("-inf") if v == "" else float(v)
    for key in ("launch", "name", "change", "inactive", "working"):
        page.locator(f"#{table}-sort-{key}").click()
        expect(page.locator(f"#{table}-sort-{key}")).to_have_attribute("aria-pressed", "true")
        got = page.evaluate(f"() => [...document.querySelectorAll('#{table} tbody tr')].map(r => r.dataset.name)")
        if key == "name":
            assert got == sorted(got, key=lambda v: v) or got == page.evaluate(
                "names => [...names].sort((a, b) => a.localeCompare(b))", got), key
        else:
            figures = {r["name"]: num(r[key]) for r in start}
            assert [figures[nm] for nm in got] == sorted((figures[nm] for nm in got), reverse=True), key
    row = page.locator(f"#{table} tbody tr").nth(3).locator("a")
    href = row.get_attribute("href")
    row.click()
    page.wait_for_url(f"**{href}")
    expect(page.locator("#fleet-working")).to_be_visible()
    page.locator("#fleet-crumb-kind").click()   # the breadcrumb goes back to every operator
    page.wait_for_url("**/fleets/operator")
    assert page.errors == []
    check_security(page)


def test_the_operator_at_launch_note_leads_to_both_counts(page, base_url):
    """Owner, 23 Dec 2026: "Current operator - but leave a note re. operator at launch". Where the two counts differ, one
    quiet line under the headline gives the other count; its "Over time" link opens the yearly table, whose last column is
    the count by operator at launch, and that column's latest figure is the line's."""
    page.goto(f"{base_url}/fleets/{DIFFERS}", wait_until="load")
    note = page.locator("#fleet-launch-basis")
    expect(note).to_be_visible()
    launch = re.search(r"By operator at launch: ([\d,]+) working", note.inner_text()).group(1)
    assert launch != page.locator("#fleet-working").inner_text()
    page.locator("#fleet-launch-data").click()   # opens Over time and its "Show as table"
    expect(page.locator("#pane-fleet-over")).to_be_visible()
    expect(page.locator("#pane-fleet-now")).to_be_hidden()
    expect(page.locator("#tab-fleet-over")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#fleet-launch-col")).to_be_visible()
    latest = page.locator("#fleet-yearly tbody tr").first.locator("td").last.inner_text()
    assert latest == launch
    page.goto(f"{base_url}/fleets/operator/spacex", wait_until="load")   # the same both ways: no line
    expect(page.locator("#fleet-launch-basis")).to_have_count(0)
    assert page.errors == []


def sat_rows(page):
    return page.evaluate("""() => [...document.querySelectorAll('#fleet-sats tbody tr')].map(r => ({
        id: Number(r.cells[1].textContent), name: r.cells[0].textContent, status: r.cells[2].textContent,
        launch: r.cells[3].textContent, href: r.querySelector('a').getAttribute('href')}))""")


def test_past_satellites_are_listed_and_can_be_chosen(page, base_url):
    """Owner, 2 Jan 2027: fleets show "the historic satellites (inactive) ones too" (D-157). A fleet with any no longer in
    orbit has a choice above its list; a press keeps the order and marks the choice."""
    import json as json_mod
    path = "/fleets/operator/spacex"   # 16 of the sample's have come down
    page.goto(f"{base_url}{path}#pane-fleet-sats", wait_until="load")
    wait_until(page, "() => !!window.sattrackPage.sats")
    full = json_mod.loads(page.evaluate(f"fetch('{path}/satellites.json').then(r => r.text())"))["rows"]
    groups = {"working": [r for r in full if r[2] == "Working"], "idle": [r for r in full if r[2] == "Not working"]}
    groups["gone"] = [r for r in full if r not in groups["working"] and r not in groups["idle"]]
    groups["all"] = full
    assert groups["gone"]
    for key in ("gone", "working", "idle", "all"):
        button = page.locator(f"#fleet-sats-show-{key}")
        if not groups[key]:
            expect(button).to_have_count(0)
            continue
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
        assert page.locator('#fleet-sats-show [aria-pressed="true"]').count() == 1
        st = page.evaluate("window.sattrackPage.sats")
        assert (st["show"], st["count"], st["key"], st["at"]) == (key, len(groups[key]), "launch", 0)
        assert page.locator("#fleet-sats tbody tr").count() == min(100, len(groups[key]))
    assert page.errors == []


def test_the_satellites_tab_sorts_pages_and_opens_satellites(page, base_url):
    """Owner, 24 Dec 2026: "would it make sense to have a list of the satellites in a fleet somewhere?". The Satellites
    tab loads the whole list when it opens: newest launch first, each heading sorts (again to reverse), Previous and
    Next page through it (the sample's largest fleet has 34, so the check sets a page of 10 on the table, the attribute
    the script reads its page size from), each row opens its satellite's page, the CSV downloads, the source sits
    behind its ⓘ."""
    import json as json_mod
    page.goto(f"{base_url}/fleets/operator/ussf-ssc", wait_until="load")
    page.evaluate("document.getElementById('fleet-sats').setAttribute('data-page', '10')")
    page.locator("#tab-fleet-sats").click()
    wait_until(page, "() => !!window.sattrackPage.sats")
    full = json_mod.loads(page.evaluate("fetch('/fleets/operator/ussf-ssc/satellites.json').then(r => r.text())"))["rows"]
    total = len(full)
    assert total > 20
    st = page.evaluate("window.sattrackPage.sats")
    assert st["count"] == total and st["at"] == 0 and len(st["ids"]) == 10
    assert st["ids"] == [r[0] for r in sorted(full, key=lambda r: (r[3], r[0]), reverse=True)][:10]
    expect(page.locator("#fleet-sats-prev")).to_be_hidden()
    expect(page.locator("#fleet-sats-range")).to_have_text(f"1–10 of {total}")
    seen = []
    while True:   # Next walks every row once, then hides itself
        seen += page.evaluate("window.sattrackPage.sats.ids")
        if page.locator("#fleet-sats-next").is_hidden():
            break
        page.locator("#fleet-sats-next").click()
    assert sorted(seen) == sorted(r[0] for r in full) and len(seen) == total
    page.locator("#fleet-sats-prev").click()
    assert page.evaluate("window.sattrackPage.sats.at") == ((total - 1) // 10 - 1) * 10
    by = {"name": lambda r: r[1], "id": lambda r: r[0], "status": lambda r: r[2], "operator": lambda r: r[6]}
    for key in ("name", "id", "status", "operator"):
        page.locator(f"#fleet-sats-sort-{key}").click()
        expect(page.locator(f"#fleet-sats-sort-{key}")).to_have_attribute("aria-pressed", "true")
        st = page.evaluate("window.sattrackPage.sats")
        assert st["at"] == 0 and st["key"] == key
        got = [next(r for r in full if r[0] == i) for i in st["ids"]]
        vals = [by[key](r) for r in got]
        if key == "id":
            assert vals == sorted(vals, reverse=True)       # numbers and dates start highest
        else:
            ordered = page.evaluate("v => [...v].sort((a, b) => String(a).localeCompare(String(b)))", vals)
            assert vals == ordered, key
    page.locator("#fleet-sats-sort-id").click()
    page.locator("#fleet-sats-sort-id").click()   # again: the other way
    st = page.evaluate("window.sattrackPage.sats")
    assert st["desc"] is False and st["ids"] == sorted(r[0] for r in full)[:10]
    # the source behind its ⓘ
    info = page.locator("#fleet-sats-src-info")
    info.click()
    expect(page.locator("#fleet-sats-src-pop")).to_contain_text("USSPACECOM via Space-Track.org")
    page.keyboard.press("Escape")
    expect(page.locator("#fleet-sats-src-pop")).to_be_hidden()
    # the CSV: every row, with the definitions
    with page.expect_download() as dl:
        page.locator("#fleet-sats-csv").click()
    text = open(dl.value.path(), encoding="utf-8").read()
    body = [ln for ln in text.splitlines() if not ln.startswith("#")]
    assert body[0].startswith("satcat_id,object_name,status") and len(body) - 1 == total
    assert "# satcat_id: " in text
    # a row opens its satellite's page
    first = page.locator("#fleet-sats tbody tr").first.locator("a")
    href = first.get_attribute("href")
    assert re.fullmatch(r"/satellite/\d+", href)
    first.click()
    page.wait_for_url(f"**{href}")
    assert page.errors == []
    check_security(page)


def test_the_satellites_tab_reads_without_javascript(browser, base_url):
    context = browser.new_context(java_script_enabled=False)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    try:
        pg = context.new_page()
        assert pg.goto(f"{base_url}/fleets/starlink").status == 200
        expect(pg.locator("#fleet-sats")).to_be_visible()
        assert pg.locator("#fleet-sats tbody tr").count() == min(100, int(pg.locator("#fleet-sats").get_attribute("data-count")))
        expect(pg.locator("#fleet-sats-pager")).to_be_hidden()
        expect(pg.locator("#fleet-sats-csv")).to_be_visible()
    finally:
        context.close()


def test_an_operator_opens_the_tracker_with_its_operator(page, base_url):
    """Owner, 24 Dec 2026: "no click through to tracker" on an operator page. "See these on the globe" sits above the
    tabs and opens the tracker with the panel's Operator filter set to it."""
    page.goto(f"{base_url}/fleets/operator/spacex", wait_until="load")
    button = page.locator("#fleet-open-globe")
    expect(button).to_be_visible()
    page.locator("#tab-fleet-over").click()
    expect(button).to_be_visible()   # on every tab
    button.click()
    expect(page).to_have_url(re.compile(r"/sat_visualisation\?operator=SpaceX$"))
    wait_for_globe(page)
    open_panel_tab(page, "filter")
    expect(page.locator("#chip-operator-text")).to_have_text("Operator: SpaceX", timeout=TIMEOUT)
    assert page.errors == []


def test_show_as_table_opens_the_charts_figures(page, base_url):
    """Owner, 24 Dec 2026 ("Happy with recommendation A"): no Data tab. Under the chart, "Show as table" opens the yearly
    figures (by mouse and by keyboard), next to the chart's CSV and the citation; one quiet "All SatTrack data" link
    leads to the site's Data entry, the Sources page for now."""
    page.goto(f"{base_url}/fleets/starlink#pane-fleet-over", wait_until="load")
    table = page.locator("#fleet-yearly")
    expect(table).to_be_hidden()
    page.locator("#fleet-show-table").click()
    expect(table).to_be_visible()
    first = page.locator("#fleet-yearly tbody tr").first.locator("td")
    assert first.nth(1).inner_text() == page.evaluate("document.getElementById('fleet-working').textContent")
    page.locator("#fleet-show-table").click()
    expect(table).to_be_hidden()
    page.locator("#fleet-show-table").focus()
    page.keyboard.press("Enter")
    expect(table).to_be_visible()
    page.locator("#fleet-all-data").click()
    page.wait_for_url("**/sources")
    assert page.errors == []


def test_an_operator_lists_and_opens_what_it_runs_today(page, base_url):
    """Owner, 24 Dec 2026: "yes add today's operator". An operator's Satellites tab lists what it runs today, with the
    operator at launch under today's where they differ, in the server's rows and the script's (after a sort); "See
    these on the globe" opens the tracker's Operator filter on today's operator, with as many working satellites as
    the page's tracker count."""
    page.goto(f"{base_url}/fleets/operator/intelsat-sa-us#pane-fleet-sats", wait_until="load")
    wait_until(page, "() => !!window.sattrackPage.sats")
    expect(page.locator("#fleet-sats-count")).to_contain_text("Where another operator launched one")
    assert page.locator("#fleet-sats .fl-launchop").count() > 0
    expect(page.locator("#fleet-sats .fl-launchop").first).to_contain_text("launched by ")
    page.locator("#fleet-sats-sort-name").click()   # rows drawn by the page script keep the line
    wait_until(page, "() => window.sattrackPage.sats.key === 'name'")
    assert page.locator("#fleet-sats .fl-launchop").count() > 0
    working = re.search(r"([\d,]+) of them working", page.locator("#fleet-sats-count").inner_text()).group(1)
    page.locator("#fleet-open-globe").click()
    expect(page).to_have_url(re.compile(r"/sat_visualisation\?operator=Intelsat%20SA%20%28US%29$"))
    wait_for_globe(page)
    open_panel_tab(page, "filter")
    expect(page.locator("#chip-operator-text")).to_have_text("Operator: Intelsat SA (US)", timeout=TIMEOUT)
    expect(page.locator("#filter-count")).to_have_text(re.compile(rf"^\s*{working}\s*of"), timeout=TIMEOUT)
    assert page.errors == []
