"""E2E: the filter panel's tabs and the phones' sheet (roadmap 3.17), and "Colour by" with its key (roadmap 3.13),
D-072, in headless Chromium on the sample.

- Filter / Colour / Find (the tool rail's buttons since the look refresh) show one pane at a time without a server
  request; the count and chips show on the Filter pane; the Filter tab's badge counts the changed filters.
- Each "Colour by" choice recolours the dots: every shown object's colour and the key's counts are checked against
  the sample's records with plain pandas (independent of the viewer's code). Owner and constellation colour the six
  largest among the shown objects and grey the rest.
- A tracker link with ?colour=orbit opens coloured by orbit, its choice ticked in the Colour pane.
- Phones: the rail stays at the left edge; the drawer opens as a small sheet over the bottom of the screen, leaving the
  top of the globe in view; More makes it taller; Close closes it; no sideways scroll.

Loads (31 Dec 2026, D-145: one load, several checks; nothing a test asserted was dropped). The default colouring's key
and dot colours are checked on the cold-open load of test_viewer.py
(test_globe_opens_with_active_payloads_coloured_by_status, with status_colouring_matches_the_sample below). Type and
orbit share one load, opened from a ?colour=orbit link (the link test's load). The four "six largest" colourings share
one load, each chosen in the page as a visitor does and each recounted after a filter change. The phone's full-screen
drawer checks of test_selection.py (filters showing, one box, the head kept at the top) ride the touch-scroll test's
full-screen drawer.
"""
import re
from pathlib import Path

import pandas as pd
from playwright.sync_api import expect

from tests.e2e.test_viewer import open_viewer, sample_records, settle, wait_until

REPO_ROOT = Path(__file__).resolve().parents[2]
TIMEOUT = 20_000
TOKENS = dict(re.findall(r"(--st-[a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\b",
                         (REPO_ROOT / "assets" / "03_tokens.css").read_text(encoding="utf-8")))
TOKEN = {k: v.lower() for k, v in TOKENS.items()}

ORBIT_COLOUR = {"LEO": "--st-cat-1", "MEO": "--st-cat-2", "GSO": "--st-cat-6", "GEO": "--st-cat-3",
                "VHEO": "--st-cat-5"}
TYPE_COLOUR = {"PAYLOAD": "--st-payload", "ROCKET BODY": "--st-rocket", "DEBRIS": "--st-debris"}
SHEET_HEIGHT = "document.querySelector('.st-panel-col').getBoundingClientRect().height"
RANKED = ["--st-cat-1", "--st-cat-2", "--st-cat-3", "--st-cat-4", "--st-cat-5", "--st-cat-6"]


def records():
    return pd.DataFrame.from_records(sample_records()["records"])


def shown_records(page):
    """The sample's records the globe's filters match now (its mask), from the viewer's matched ids."""
    ids = set(page.evaluate("[...window.sattrackViewer.matchedIds()]"))
    df = records()
    return df[df.satcat_id.isin(ids)]


def open_tab(page, key):
    """Open the drawer on one of the panel's panes with the tool rail's button (look refresh): pressing the open pane's
    button again closes the drawer, so it is pressed only when its pane is not showing."""
    if not page.locator(f"#panel-pane-{key}").is_visible():
        page.locator(f"#panel-tab-{key}").click()
    expect(page.locator(f"#panel-pane-{key}")).to_be_visible(timeout=TIMEOUT)


def choose_colour(page, value):
    open_tab(page, "colour")
    page.locator(f"#colour-by-{value}").click()
    wait_until(page, f"() => window.sattrackViewer.legend && window.sattrackViewer.legend.mode === '{value}'")


def legend(page):
    return {e["label"]: e["count"] for e in page.evaluate("window.sattrackViewer.legend.entries")}


def colours_of(page, ids):
    return page.evaluate("ids => ids.map((i) => window.sattrackViewer.pointColour(i))", list(ids))


def test_tabs_switch_in_the_browser_and_keep_the_count_and_chips(page, viewer_url):
    open_viewer(page, viewer_url)
    sent = []
    page.on("request", lambda r: sent.append(r.url) if "_dash-update-component" in r.url else None)
    for key in ("colour", "find", "filter"):
        page.locator(f"#panel-tab-{key}").click()
        expect(page.locator(f"#panel-pane-{key}")).to_be_visible()
        for other in {"filter", "colour", "find"} - {key}:
            expect(page.locator(f"#panel-pane-{other}")).to_be_hidden()
        expect(page.locator(f"#panel-tab-{key}")).to_have_attribute("aria-selected", "true")
        # the count and the chips belong to the Filter pane (look refresh): Colour and Find open on their own controls
        if key == "filter":
            expect(page.locator("#filter-count")).to_be_visible()
            expect(page.locator("#chip-status")).to_be_visible()
        else:
            expect(page.locator("#filter-count")).to_be_hidden()
    page.wait_for_timeout(300)
    assert sent == [], f"switching tabs called the server: {sent}"
    # The badge counts what changed: status, then orbit
    expect(page.locator("#panel-tab-badge")).to_be_hidden()
    page.locator("#status-filter-checkbox").get_by_text("All", exact=True).click()
    expect(page.locator("#panel-tab-badge")).to_have_text("1", timeout=TIMEOUT)
    page.locator("#orbit-filter-checkbox").get_by_text("LEO", exact=True).click()
    expect(page.locator("#panel-tab-badge")).to_have_text("2", timeout=TIMEOUT)
    page.locator("#filter-clear-all").click()
    expect(page.locator("#panel-tab-badge")).to_be_hidden(timeout=TIMEOUT)
    assert page.errors == []


def status_colouring_matches_the_sample(page):
    """D-050 stays the default: Active red, Inactive grey; the key on the globe and in the Colour tab agree. Run on the
    cold-open load of test_viewer.py (test_globe_opens_with_active_payloads_coloured_by_status): the same fresh page in
    its starting state (it was a load of its own here until 31 Dec 2026)."""
    wait_until(page, "() => window.sattrackViewer.legend && window.sattrackViewer.legend.mode === 'status'")
    df = shown_records(page)
    active = int((df.operational_status == "Active").sum())
    assert legend(page)["Active"] == active, ("the status key's Active count", legend(page), active)
    sample = df.head(40)
    want = [TOKEN["--st-active"] if s == "Active" else TOKEN["--st-inactive"] for s in sample.operational_status]
    assert colours_of(page, sample.satcat_id) == want, "the first 40 dots take the status colours"
    expect(page.locator("#sattrack-key")).to_contain_text("Coloured by status")
    open_tab(page, "colour")
    expect(page.locator("#colour-key")).to_contain_text("Active")


def legend_counts_the_shown(page):
    """Wait until the key has been recounted for the filters now applied: its counts add up to the objects matched."""
    wait_until(page, """() => { const v = window.sattrackViewer; return v.legend &&
        v.legend.entries.reduce((n, e) => n + e.count, 0) === [...v.matchedIds()].length; }""", 20)


def check_valued(page, mode):
    """Every shown dot takes its value's colour and the key counts each value (type or orbit)."""
    df = shown_records(page)
    field, palette = ("object_type", TYPE_COLOUR) if mode == "type" else ("orbit_class", ORBIT_COLOUR)
    want = [TOKEN[palette[v]] if v in palette else TOKEN["--st-cat-other"] for v in df[field]]
    assert colours_of(page, df.satcat_id) == want, f"coloured by {mode}: every dot by its value"
    counts = df[field].value_counts()
    names = {"PAYLOAD": "Payloads", "ROCKET BODY": "Rocket bodies", "DEBRIS": "Debris"} if mode == "type" else {}
    key = legend(page)
    for value, n in counts.items():
        assert key[names.get(value, value)] == n, (mode, value, key)
    expect(page.locator("#sattrack-key")).to_contain_text(f"Coloured by {mode}")


def test_type_and_orbit_colour_every_dot_by_its_value(page, viewer_url, subtests):
    """One load for both (31 Dec 2026; it was a load each, and a third for the link). The page is opened from a
    ?colour=orbit link, which must open coloured by orbit with that choice ticked in the Colour pane (the former
    test_a_tracker_link_opens_with_its_colour; the server's side is tests/app/test_callback_viewer.py). Space junk mode
    then shows every type and status, so type has three colours; orbit is checked as the link left it, then type is
    chosen in the page as a visitor does."""
    page.goto(viewer_url + "/sat_visualisation?colour=orbit", wait_until="domcontentloaded")
    wait_until(page, "() => !!(window.sattrackViewer && (window.sattrackViewer.ready || window.sattrackViewer.error))")
    assert page.evaluate("window.sattrackViewer.error") is None
    with subtests.test(check="a ?colour=orbit link opens coloured by orbit, its choice ticked"):
        wait_until(page, "() => window.sattrackViewer.legend && window.sattrackViewer.legend.mode === 'orbit'", 20)
        open_tab(page, "colour")
        expect(page.locator("#colour-by-orbit")).to_have_attribute("aria-checked", "true")
    open_tab(page, "filter")
    page.get_by_label("Space junk mode").check()   # every type and status, so type has three colours
    wait_until(page, "() => window.sattrackViewer.filterChanges > 0")
    with subtests.test(mode="orbit", chosen="by the link"):
        legend_counts_the_shown(page)
        check_valued(page, "orbit")
    with subtests.test(mode="type", chosen="in the page"):
        choose_colour(page, "type")
        check_valued(page, "type")
    assert page.errors == []


RANKED_MODES = [("owner", "owner_country", "Other owners"),
                ("operator", "current_operator_group_name", "Other operators"),   # today's (D-120)
                ("constellation", "satellite_constellation_name", "Other or none"),
                ("system", "primary_satellite_system_name", "Other or none")]


def check_ranked(page, mode, field, other, where):
    """The key names the six largest among the shown objects, largest first, with their counts and the rest under
    `other`; every shown dot takes its group's colour; the key names its source."""
    df = shown_records(page)
    counts = df[field].dropna().value_counts()
    key = legend(page)
    named = [k for k in key if k != other]
    assert len(named) == min(6, len(counts)), (mode, where, key)
    assert [key[k] for k in named] == sorted(counts.values, reverse=True)[:len(named)], (mode, where, key)   # largest first
    for k in named:
        assert key[k] == counts[k], (mode, where, k, key)
    assert key.get(other, 0) == len(df) - sum(key[k] for k in named), (mode, where, key)
    colour_of = {k: TOKEN[RANKED[i]] for i, k in enumerate(named)}
    want = [colour_of.get(v, TOKEN["--st-cat-other"]) for v in df[field]]
    assert colours_of(page, df.satcat_id) == want, f"coloured by {mode}, {where}: every dot by its group"
    # the key names its source; CelesTrak's groups are credited wherever shown (D-047)
    expect(page.locator("#sattrack-key")).to_contain_text("CelesTrak" if mode in ("constellation", "system") else "GCAT")
    return df


def test_owner_and_constellation_colour_the_six_largest_shown(page, viewer_url, subtests):
    """One load for the four colourings that rank (31 Dec 2026; it was a load each): each is chosen in the page, checked
    against the sample, and then recounted after a filter change, as before for every one of them. The filter change
    alternates so that no colouring needs a reload: LEO only for the first, back to the opening filters (Clear all) for
    the next, and so on. After each change the whole key and every dot are checked again (it was the key's total
    only), once the key's counts add up to the objects matched (was a fixed 1.5 s)."""
    open_viewer(page, viewer_url)
    leo_only = False
    for mode, field, other in RANKED_MODES:
        with subtests.test(mode=mode, filters="LEO only" if leo_only else "as opened"):
            choose_colour(page, mode)
            legend_counts_the_shown(page)
            check_ranked(page, mode, field, other, "as chosen")
        # The six are recounted when the filters change: with LEO only, the key's counts are LEO's
        with subtests.test(mode=mode, recounted="back to the opening filters" if leo_only else "LEO only"):
            changes = page.evaluate("window.sattrackViewer.filterChanges")
            # the pointer still rests where the last press was: a definition bubble it opened must close when the pointer
            # leaves, or it would cover the rail's button (seen in the PR checks, 31 Dec 2026)
            page.mouse.move(2, 2)
            expect(page.locator(".tooltip.show")).to_have_count(0, timeout=TIMEOUT)
            open_tab(page, "filter")
            if leo_only:
                page.locator("#filter-clear-all").click()
                wait_until(page, f"""() => window.sattrackViewer.filterChanges > {changes} &&
                    !JSON.stringify(window.sattrackViewer.filters).includes('"value":["LEO"]')""")
            else:
                for orbit in ("MEO", "GSO", "GEO", "VHEO"):
                    page.locator("#orbit-filter-checkbox").get_by_text(orbit, exact=True).click()
                # quick clicks can be applied as fewer changes (a newer spec replaces one on its way): wait for LEO only
                wait_until(page, f"""() => window.sattrackViewer.filterChanges > {changes} &&
                    JSON.stringify(window.sattrackViewer.filters).includes('"value":["LEO"]')""")
            leo_only = not leo_only
            legend_counts_the_shown(page)
            shown = check_ranked(page, mode, field, other, "after the filter change")
            assert (shown.orbit_class == "LEO").all() == leo_only, (mode, leo_only)
            assert sum(legend(page).values()) == len(shown)
    assert page.errors == []


def phone(browser):
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    pg = context.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    return context, pg


def test_phone_rail_and_sheet(browser, viewer_url):
    """Look refresh (owner, 12 Dec 2026): on a phone the tool rail stays a column at the left edge and replaces the old
    bar; Filter opens the drawer as a sheet at the bottom of the screen, tall enough to show its first group (owner,
    phone review 13 Dec 2026: at least 55% of the screen, as test_phone_sheet_fits.py asserts at six sizes); More makes
    it taller (at least 85%), Close closes it; Colour opens it on the Colour pane and a choice recolours the globe."""
    context, pg = phone(browser)
    try:
        open_viewer(pg, viewer_url)
        for key in ("filter", "colour", "find"):
            tab = pg.locator(f"#panel-tab-{key}")
            expect(tab).to_be_visible()
            b = tab.bounding_box()
            assert b["width"] >= 40 and b["height"] >= 40, (key, b)   # finger-sized, as elsewhere in these tests
        expect(pg.locator(".st-panel-col")).to_be_hidden()
        # D-052 (owner, 27 Nov 2026: opening Filters on a phone waited for the server): the button works in the browser,
        # so nothing is asked of the server from the tap until the sheet has opened and grown (from test_journeys.py, D-145)
        sent = []
        listen = lambda r: sent.append(r.url) if "_dash-update-component" in r.url else None
        pg.on("request", listen)
        pg.locator("#panel-tab-filter").tap()
        sheet = pg.locator(".st-panel-col")
        expect(sheet).to_be_visible(timeout=TIMEOUT)
        expect(pg.locator("#panel-pane-filter")).to_be_visible()
        expect(pg.locator("#panel-tab-filter")).to_have_attribute("aria-expanded", "true")
        expect(pg.locator("#filter-count")).to_be_visible()
        small = sheet.bounding_box()
        assert abs(small["y"] + small["height"] - 844) <= 1 and small["height"] >= min(0.55 * 844, 844 - 9) - 1, small
        pg.locator("#drawer-size").tap()
        expect(pg.locator("#drawer-size")).to_be_visible()
        settle(pg, SHEET_HEIGHT, timeout_ms=1000)   # the sheet has stopped growing (was a fixed 300 ms)
        tall = sheet.bounding_box()
        assert tall["height"] > small["height"] and tall["height"] >= min(0.85 * 844, 844 - 9) - 1, tall
        assert sent == [], f"opening Filters called the server: {sent}"
        pg.remove_listener("request", listen)
        # Close closes it; Colour opens it on the Colour pane
        pg.locator("#sheet-done").tap()
        expect(sheet).to_be_hidden(timeout=TIMEOUT)
        pg.locator("#panel-tab-colour").tap()
        expect(pg.locator("#panel-pane-colour")).to_be_visible(timeout=TIMEOUT)
        pg.locator("#colour-by-orbit").tap()
        wait_until(pg, "() => window.sattrackViewer.legend.mode === 'orbit'")
        expect(pg.locator("#sattrack-key")).to_contain_text("Coloured by orbit")
        # pressing the open pane's button again closes the drawer
        pg.locator("#panel-tab-colour").tap()
        expect(sheet).to_be_hidden(timeout=TIMEOUT)
        # after the sheet has been opened, grown and closed; the site sweep sees the page only as it opens
        assert pg.evaluate("document.documentElement.scrollWidth") <= 390
        assert pg.errors == []
    finally:
        context.close()


def drag(pg, x, y, dy, steps=12):
    """A finger dragged up the screen (raw touch events, which Chromium turns into scrolling)."""
    cdp = pg.context.new_cdp_session(pg)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    for i in range(1, steps + 1):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y + dy * i / steps}]})
        pg.wait_for_timeout(16)
    # the finger rests before it lifts, so no fling follows: headless Chromium swallows the next tap to stop a fling
    pg.wait_for_timeout(150)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y + dy}]})
    pg.wait_for_timeout(50)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    pg.wait_for_timeout(700)


def settle_scroll(pg, selector):
    """Wait until the element has stopped scrolling (its scrollTop the same twice, 150 ms apart)."""
    last = None
    for _ in range(20):
        now = pg.evaluate(f"document.querySelector('{selector}').scrollTop")
        if now == last:
            return
        last = now
        pg.wait_for_timeout(150)


def test_phone_sheet_and_full_screen_drawer_scroll_by_touch(browser, viewer_url):
    """Owner, 5 Dec 2026: the full-screen drawer didn't scroll on a phone (the sheet inside it held the swipe). In full
    screen the rail's Filter opens the bottom sheet with the filters showing (no fold to open); one box only, and the
    sheet's head stays at the top while the sheet scrolls."""
    context, pg = phone(browser)
    try:
        open_viewer(pg, viewer_url)
        # the rail's Filter opens the sheet; More makes it tall enough to have something to scroll (look refresh)
        pg.locator("#panel-tab-filter").tap()
        sheet = pg.locator(".st-panel-col")
        expect(sheet).to_be_visible(timeout=TIMEOUT)
        pg.locator("#drawer-size").tap()
        settle(pg, SHEET_HEIGHT, timeout_ms=1000)   # the sheet has stopped growing (was a fixed 300 ms)
        box = sheet.bounding_box()
        drag(pg, 200, box["y"] + box["height"] * 0.8, -250)
        assert pg.evaluate("document.querySelector('.st-panel-col').scrollTop") > 0
        settle_scroll(pg, ".st-panel-col")   # a tap during the fling only stops it (as on a real phone)
        pg.locator("#sheet-done").tap()
        expect(sheet).to_be_hidden(timeout=TIMEOUT)
        pg.locator("#sattrack-fullscreen").tap()
        wait_until(pg, "() => window.sattrackViewer.fullWindow === true")
        pg.locator("#panel-tab-filter").tap()   # the rail opens the drawer in full screen too
        drawer = pg.locator(".st-panel-col")
        expect(drawer).to_be_visible(timeout=TIMEOUT)
        expect(pg.locator("#panel-pane-filter")).to_be_visible()
        # it opens with the filters showing (no fold to open) and as one box only (from test_selection.py's
        # test_full_screen_on_a_phone_opens_the_drawer_unfolded, which opened this same drawer on a load of its own)
        expect(pg.locator("#type-filter-checkbox")).to_be_visible()
        margin = pg.evaluate("getComputedStyle(document.querySelector('.st-panel')).marginBottom")
        assert margin == "0px", f"the full-screen drawer is one box: the panel's bottom margin is {margin}"
        pg.locator("#drawer-size").tap()
        settle(pg, SHEET_HEIGHT, timeout_ms=1000)   # the sheet has stopped growing (was a fixed 300 ms)
        r = drawer.bounding_box()
        # In real full screen headless Chromium takes touch scrolling only in the top 600 px of the window (its default
        # 800 x 600 screen; measured 13 Dec 2026: a drag from y 595 scrolls the sheet, from y 605 nothing does), so the
        # finger starts inside the sheet's body above that line; outside full screen the drag above starts lower.
        assert r["y"] + 60 < 590, r
        drag(pg, r["x"] + 100, 590, -150)
        assert pg.evaluate("document.querySelector('.st-panel-col').scrollTop") > 0
        # the sheet's head (its name, More and Close) stays at the top while the sheet is scrolled (same source)
        head, col = pg.locator("#drawer-head").bounding_box(), pg.locator(".st-panel-col").bounding_box()
        assert abs(head["y"] - col["y"]) < 3, ("the sheet's head scrolled away in full screen", head, col)
        expect(pg.locator("#sheet-done")).to_be_visible()
        assert pg.errors == []
    finally:
        context.close()



def test_colour_by_operator_and_the_operator_filter_agree_on_todays_operator(page, viewer_url):
    """Owner, 24 Dec 2026: "yes, switch colour by operator to today's operator". For a working satellite that changed
    hands (operator at launch differs from today's), the Operator filter picked on today's operator keeps it, and
    Colour by operator puts it under that same name in the key, never under the operator at launch; its details card
    names that operator too, with "Launched by" the one at launch."""
    df = records()
    moved = df[(df.object_type == "PAYLOAD") & (df.operational_status == "Active")
               & df.current_operator_group_name.notna() & df.operator_group_name.notna()
               & (df.current_operator_group_name != df.operator_group_name)]
    assert len(moved), "the sample has satellites that changed hands"
    sat = moved.iloc[0]
    today, launch = sat.current_operator_group_name, sat.operator_group_name
    from urllib.parse import quote
    page.goto(f"{viewer_url}/sat_visualisation?operator={quote(today)}&colour=operator", wait_until="domcontentloaded")
    wait_until(page, "() => !!(window.sattrackViewer && window.sattrackViewer.ready)")
    wait_until(page, "() => window.sattrackViewer.legend && window.sattrackViewer.legend.mode === 'operator'")
    shown = shown_records(page)
    assert int(sat.satcat_id) in set(shown.satcat_id)
    assert set(shown.current_operator_group_name) == {today}
    entries = page.evaluate("window.sattrackViewer.legend.entries")
    key = {e["label"]: e for e in entries}
    assert today in key and launch not in key and key[today]["count"] == len(shown)
    assert [c.lower() for c in colours_of(page, [int(sat.satcat_id)])] == [key[today]["colour"].lower()]
    # and its details card names the same operator, with the one at launch underneath (owner, 24 Dec 2026)
    page.evaluate(f"window.sattrackViewer.selectSatcat({int(sat.satcat_id)}, {{fly: false}})")
    wait_until(page, "() => window.sattrackViewer.selection && window.sattrackViewer.selection.detail")
    expect(page.locator("#sattrack-select .sattrack-select-desc")).to_contain_text(today)
    orgs = page.locator("#sattrack-select-sec-organisations")
    if orgs.get_attribute("open") is None:
        orgs.locator("summary").click()
    operator = orgs.locator("dt", has_text=re.compile(r"^Operator$")).locator("xpath=following-sibling::dd[1]")
    expect(operator).to_have_text(f"{today} Launched by {launch}")
    assert page.errors == []
