"""The site sweep's table (tests/e2e/sweep_pages.py, D-145) keeps up with the app: every page of the menus and the
sitemap has a line there, and every width a stylesheet's rules name is in its list of change points. These fail in
seconds, long before the browser tests would.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("sweep_pages", ROOT / "tests" / "e2e" / "sweep_pages.py")
sweep = importlib.util.module_from_spec(_spec)
sys.modules["sweep_pages"] = sweep   # dataclasses look their module up by name
_spec.loader.exec_module(sweep)

ADD = "Add it to FAMILIES in tests/e2e/sweep_pages.py (one line: its address, the rules that reach it)."
WIDTH = re.compile(r"(?:min|max)-width\s*:\s*([0-9.]+)px")


def listed(client):
    return client.get("/sitemap.xml").get_data(as_text=True), client.get("/llms.txt").get_data(as_text=True)


def test_every_page_of_the_menus_and_the_sitemap_is_in_the_sweep(client):
    """The sweep reads the same two lists from the running app, so a page with a family is visited. A page without one
    is a page nobody chose sizes for."""
    sitemap, llms = listed(client)
    swept, unknown = set(), []
    for section in sweep.SECTIONS:
        for server in sweep.servers(section):
            paths, unknown = sweep.pages(section, server, sitemap, llms)
            swept |= set(paths)
    assert unknown == [], f"Pages the site sweep has no line for: {unknown}. {ADD}"
    from app.core.page_intro import menu
    from app.core.satellite_page import site_paths
    with client.application.test_request_context("/"):
        wanted = set(site_paths()) | {to for _, href, items in menu() for to in [href] + [t for _, t in items] if to and to.startswith("/")}
    missing = sorted(wanted - swept)
    assert missing == [], f"Menu or sitemap pages the site sweep does not visit: {missing}. {ADD}"
    assert {"/", "/sat_visualisation", "/passes", "/events", "/events/launches", "/fleets", "/explore", "/data", "/about", "/privacy",
            "/radio"} <= swept
    assert sum(1 for p in swept if p.startswith("/satellite/")) == 1   # one satellite's page, the first the sitemap lists


def test_a_page_of_a_new_kind_is_named_not_skipped():
    paths, unknown = sweep.pages("front", "base_url", "<loc>https://www.sattrackapp.com/brand-new</loc>", "")
    assert unknown == ["/brand-new"] and "/brand-new" not in paths


def test_the_thousands_of_item_pages_are_visited_by_example(client):
    sitemap, llms = listed(client)
    for section in sweep.SECTIONS:
        for server in sweep.servers(section):
            paths, _ = sweep.pages(section, server, sitemap, llms)
            assert len(paths) < 40, (section, len(paths))   # one example of each kind, not every satellite
    for server, examples in sweep.EXAMPLES.items():
        for path in examples:
            assert sweep.family_for(path) is not None and sweep.family_for(path).server == server, path
    for kind in ("/events/launches/1958-bet", "/events/reentries/48572", "/fleets/starlink", "/fleets/operator/21at"):
        assert sweep.MANY.fullmatch(kind) and any(kind in e for e in sweep.EXAMPLES.values()), kind
        assert client.get(kind).status_code == 200, kind


def stylesheets():
    return sorted((ROOT / "assets").glob("*.css")) + [ROOT / "static" / "viewer" / "viewer.css", ROOT / "static" / "passes" / "passes.css"]


def test_every_width_a_stylesheet_names_is_a_change_point_in_the_table():
    """A new @media or @container width is a new layout: the table must say at which window width it starts, and the
    families it reaches then take it (rule 3 of D-145)."""
    missing = {}
    for path in stylesheets():
        if "bootstrap" in path.name:
            continue   # Bootstrap's own: the table's SHELL holds the one that reaches the pages (1200 px)
        text = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
        named = set()
        for rule in re.findall(r"@(?:media|container)[^{]*\{", text):
            if path.name == "viewer.css" and "timebar" in rule:
                continue   # the time bar's own container: see the table
            named |= {float(n) for n in WIDTH.findall(rule)}
        gone = sorted(named - {float(k) for k in sweep.STYLES.get(path.name, {})})
        if gone:
            missing[path.name] = gone
    assert not missing, f"Widths in stylesheet rules that tests/e2e/sweep_pages.py STYLES does not hold: {missing}"


def test_the_table_holds_no_width_a_stylesheet_has_dropped():
    names = {p.name: p for p in stylesheets()}
    for name, points in sweep.STYLES.items():
        text = names[name].read_text(encoding="utf-8")
        for n in points:
            assert re.search(rf"width\s*:\s*{re.escape(format(n, 'g'))}px", text), f"{name} no longer has a rule at {n} px: take it out of STYLES"


@pytest.mark.parametrize("family", sweep.FAMILIES, ids=lambda f: f.name)
def test_each_family_starts_at_320_px_and_has_a_size_in_every_layout(family):
    widths = family.widths()
    assert widths[0] == 320 == sweep.NARROWEST and widths == sorted(set(widths)) and set(sweep.SHELL) <= set(widths)
    assert all(b - a >= sweep.THIN for a, b in zip(widths[1:], widths[2:])), widths
    for lead in family.leads:
        assert re.fullmatch(family.match, lead), lead
    assert family.section in sweep.SECTIONS and family.server in sweep.EXAMPLES


def test_the_bar_is_swept_at_its_own_change_points_on_a_page_of_each_kind():
    for path in sweep.BAR_PAGES:
        widths = {w for w, _ in sweep.family_for(path).sizes(path)}
        assert set(sweep.BAR) <= widths and sweep.LANDSCAPE in sweep.family_for(path).sizes(path), path
    assert sweep.BAR == tuple(sorted({v for v in sweep.STYLES["04_shell.css"].values()}))


def test_a_known_failure_names_a_page_and_size_the_sweep_visits():
    for (path, size), why in sweep.KNOWN.items():
        family = sweep.family_for(path)
        assert family is not None and why.strip(), path
        assert size in {f"{w}x{h}" for w, h in family.sizes(path)}, (path, size)
