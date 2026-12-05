"""E2E: the filter panel's tabs and the phones' sheet (roadmap 3.17), and "Colour by" with its key (roadmap 3.13),
D-072, in headless Chromium on the sample.

- Filter / Colour / Find show one pane at a time without a server request; the count and chips stay above them; the
  Filter tab's badge counts the changed filters.
- Each "Colour by" choice recolours the dots: every shown object's colour and the key's counts are checked against
  the sample's records with plain pandas (independent of the viewer's code). Owner and constellation colour the six
  largest among the shown objects and grey the rest.
- A tracker link with ?colour=orbit opens coloured by orbit.
- Phones: a bar with the count, the colour button and Filters; the panel opens as a sheet over the bottom of the
  screen, leaving the top of the globe in view; Done closes it; no sideways scroll.
"""
import re
from pathlib import Path

import pandas as pd
import pytest
from playwright.sync_api import expect

from tests.e2e.test_viewer import open_viewer, sample_records, wait_until

REPO_ROOT = Path(__file__).resolve().parents[2]
TIMEOUT = 20_000
TOKENS = dict(re.findall(r"(--st-[a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\b",
                         (REPO_ROOT / "assets" / "03_tokens.css").read_text(encoding="utf-8")))
TOKEN = {k: v.lower() for k, v in TOKENS.items()}

ORBIT_COLOUR = {"LEO": "--st-cat-1", "MEO": "--st-cat-2", "GSO": "--st-cat-6", "GEO": "--st-cat-3",
                "VHEO": "--st-cat-5"}
TYPE_COLOUR = {"PAYLOAD": "--st-payload", "ROCKET BODY": "--st-rocket", "DEBRIS": "--st-debris"}
RANKED = ["--st-cat-1", "--st-cat-2", "--st-cat-3", "--st-cat-4", "--st-cat-5", "--st-cat-6"]


def records():
    return pd.DataFrame.from_records(sample_records()["records"])


def shown_records(page):
    """The sample's records the globe's filters match now (its mask), from the viewer's matched ids."""
    ids = set(page.evaluate("[...window.sattrackViewer.matchedIds()]"))
    df = records()
    return df[df.satcat_id.isin(ids)]


def choose_colour(page, value):
    page.locator("#panel-tab-colour").click()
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
        expect(page.locator("#filter-count")).to_be_visible()
        expect(page.locator("#chip-status")).to_be_visible()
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


def test_status_is_the_default_colouring_with_its_key(page, viewer_url):
    """D-050 stays the default: Active red, Inactive grey; the key on the globe and in the Colour tab agree."""
    open_viewer(page, viewer_url)
    wait_until(page, "() => window.sattrackViewer.legend && window.sattrackViewer.legend.mode === 'status'")
    df = shown_records(page)
    assert legend(page)["Active"] == int((df.operational_status == "Active").sum())
    sample = df.head(40)
    want = [TOKEN["--st-active"] if s == "Active" else TOKEN["--st-inactive"] for s in sample.operational_status]
    assert colours_of(page, sample.satcat_id) == want
    expect(page.locator("#sattrack-key")).to_contain_text("Coloured by status")
    page.locator("#panel-tab-colour").click()
    expect(page.locator("#colour-key")).to_contain_text("Active")


@pytest.mark.parametrize("mode", ["type", "orbit"])
def test_type_and_orbit_colour_every_dot_by_its_value(page, viewer_url, mode):
    open_viewer(page, viewer_url)
    page.get_by_label("Space junk mode").check()   # every type and status, so type has three colours
    wait_until(page, "() => window.sattrackViewer.filterChanges > 0")
    choose_colour(page, mode)
    df = shown_records(page)
    field, palette = ("object_type", TYPE_COLOUR) if mode == "type" else ("orbit_class", ORBIT_COLOUR)
    want = [TOKEN[palette[v]] if v in palette else TOKEN["--st-cat-other"] for v in df[field]]
    assert colours_of(page, df.satcat_id) == want
    counts = df[field].value_counts()
    names = {"PAYLOAD": "Payloads", "ROCKET BODY": "Rocket bodies", "DEBRIS": "Debris"} if mode == "type" else {}
    key = legend(page)
    for value, n in counts.items():
        assert key[names.get(value, value)] == n
    expect(page.locator("#sattrack-key")).to_contain_text(f"Coloured by {mode}")
    assert page.errors == []


@pytest.mark.parametrize("mode,field,other", [("owner", "owner_country", "Other owners"),
                                              ("operator", "operator_group_name", "Other operators"),   # D-073
                                              ("constellation", "satellite_constellation_name", "Other or none"),
                                              ("system", "primary_satellite_system_name", "Other or none")])
def test_owner_and_constellation_colour_the_six_largest_shown(page, viewer_url, mode, field, other):
    open_viewer(page, viewer_url)
    choose_colour(page, mode)
    df = shown_records(page)
    counts = df[field].dropna().value_counts()
    key = legend(page)
    named = [k for k in key if k != other]
    assert len(named) == min(6, len(counts))
    assert [key[k] for k in named] == sorted(counts.values, reverse=True)[:len(named)]   # largest first
    for k in named:
        assert key[k] == counts[k]
    assert key.get(other, 0) == len(df) - sum(key[k] for k in named)
    colour_of = {k: TOKEN[RANKED[i]] for i, k in enumerate(named)}
    want = [colour_of.get(v, TOKEN["--st-cat-other"]) for v in df[field]]
    assert colours_of(page, df.satcat_id) == want
    # the key names its source; CelesTrak's groups are credited wherever shown (D-047)
    expect(page.locator("#sattrack-key")).to_contain_text("CelesTrak" if mode in ("constellation", "system") else "GCAT")
    # The six are recounted when the filters change: with LEO only, the key's counts are LEO's
    changes = page.evaluate("window.sattrackViewer.filterChanges")
    for orbit in ("MEO", "GSO", "GEO", "VHEO"):
        page.locator("#panel-tab-filter").click()
        page.locator("#orbit-filter-checkbox").get_by_text(orbit, exact=True).click()
    # quick clicks can be applied as fewer changes (a newer spec replaces one on its way): wait for LEO only
    wait_until(page, f"""() => window.sattrackViewer.filterChanges > {changes} &&
        JSON.stringify(window.sattrackViewer.filters).includes('"value":["LEO"]')""")
    page.wait_for_timeout(1500)
    leo = shown_records(page)
    assert (leo.orbit_class == "LEO").all()
    assert sum(legend(page).values()) == len(leo)
    assert page.errors == []


def test_a_tracker_link_opens_with_its_colour(page, viewer_url):
    page.goto(viewer_url + "/sat_visualisation?colour=orbit", wait_until="domcontentloaded")
    wait_until(page, "() => window.sattrackViewer && window.sattrackViewer.ready")
    wait_until(page, "() => window.sattrackViewer.legend && window.sattrackViewer.legend.mode === 'orbit'")
    page.locator("#panel-tab-colour").click()
    expect(page.locator("#colour-by-orbit")).to_have_attribute("aria-checked", "true")


def phone(browser):
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    context.route(lambda u: not u.startswith("http://127.0.0.1"), lambda route: route.abort())
    pg = context.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    return context, pg


def test_phone_bar_and_sheet(browser, viewer_url):
    context, pg = phone(browser)
    try:
        open_viewer(pg, viewer_url)
        bar = pg.locator(".st-panel-head")
        expect(pg.locator("#filter-count-bar")).to_be_visible()
        expect(pg.locator("#bar-colour-btn")).to_be_visible()
        expect(pg.locator("#toggle-filters")).to_have_text("Filters")
        expect(pg.locator(".st-panel-title")).to_be_hidden()
        n = pg.locator("#filter-count .st-count-n").text_content()
        expect(pg.locator("#filter-count-bar .st-bar-n")).to_have_text(n)
        # Filters opens the sheet over the bottom of the screen; the bar and the top of the globe stay in view
        pg.locator("#toggle-filters").tap()
        sheet = pg.locator("#filter-collapse")
        expect(sheet).to_have_class(re.compile(r"\bshow\b"), timeout=TIMEOUT)
        box = sheet.bounding_box()
        assert box["y"] >= 844 * 0.42 - 1 and abs(box["y"] + box["height"] - 844) <= 1, box
        assert bar.bounding_box()["y"] + bar.bounding_box()["height"] <= box["y"]
        expect(pg.locator("#toggle-filters")).to_have_attribute("aria-expanded", "true")
        expect(pg.locator("#panel-pane-filter")).to_be_visible()
        # Done closes it; the colour button opens it on the Colour tab
        pg.locator("#sheet-done").tap()
        expect(sheet).not_to_have_class(re.compile(r"\bshow\b"), timeout=TIMEOUT)
        pg.locator("#bar-colour-btn").tap()
        expect(sheet).to_have_class(re.compile(r"\bshow\b"), timeout=TIMEOUT)
        expect(pg.locator("#panel-pane-colour")).to_be_visible()
        pg.locator("#colour-by-orbit").tap()
        wait_until(pg, "() => window.sattrackViewer.legend.mode === 'orbit'")
        expect(pg.locator("#bar-colour-label")).to_have_text("Orbit")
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
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    pg.wait_for_timeout(700)


def test_phone_sheet_and_full_screen_drawer_scroll_by_touch(browser, viewer_url):
    """Owner, 5 Dec 2026: the full-screen drawer didn't scroll on a phone (the sheet inside it held the swipe)."""
    context, pg = phone(browser)
    try:
        open_viewer(pg, viewer_url)
        pg.locator("#toggle-filters").tap()
        sheet = pg.locator("#filter-collapse")
        expect(sheet).to_have_class(re.compile(r"\bshow\b"), timeout=TIMEOUT)
        box = sheet.bounding_box()
        drag(pg, 200, box["y"] + box["height"] * 0.8, -250)
        assert pg.evaluate("document.getElementById('filter-collapse').scrollTop") > 0
        pg.locator("#sheet-done").tap()
        pg.locator("#sattrack-fullscreen").tap()
        wait_until(pg, "() => window.sattrackViewer.fullWindow === true")
        pg.locator("#sattrack-filters-drawer").tap()
        drawer = pg.locator(".st-panel-col")
        expect(drawer).to_be_visible(timeout=TIMEOUT)
        expect(pg.locator("#panel-pane-filter")).to_be_visible()
        r = drawer.bounding_box()
        drag(pg, r["x"] + 100, min(r["y"] + r["height"] * 0.6, 800), -250)
        assert pg.evaluate("document.querySelector('.st-panel-col').scrollTop") > 0
        assert pg.errors == []
    finally:
        context.close()

