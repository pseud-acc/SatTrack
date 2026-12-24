"""Visitor text carries no decision-log content: no decision numbers, no "Decided (owner, ...)" lines, no internal
table, model or run ids. Those belong in docs/decisions and the developer docs; the site says what was done and how,
in plain words, with its sources.

The checks cover what the server draws (Explore and Events views, the Orbit changes pages, the page per object, the
Dash pages) and the text the browser scripts write. Pages still being reworked in other pull requests are listed in
NOT_YET and are widened in as those land.
"""
import html
import json
import re
from pathlib import Path

import plotly
import pytest

from app.core import orbit_changes
from app.core.state import get_app_data

REPO = Path(__file__).resolve().parents[2]

# decision numbers, owner-decision lines, internal model and table ids (dbt layers, the close-pass error tables)
BANNED = re.compile(r"\bD-\d{3}\b|Decided \(owner|\bm\d-[a-z]|\bfct__|\bint__|\bstg__|\bsigned off\b")

# Drawn views not checked yet: their pages are being changed in open pull requests (widen when they merge). The
# fleet pages (/fleets/...) are not checked yet either, for the same reason.
NOT_YET = {"close-passes"}   # the close-pass history page PR rewrites its "How it's worked out"


def visible(text):
    """Text as a reader sees it, including folded panels and bubbles: tags out, entities decoded, spaces collapsed."""
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", text, flags=re.S)
    attrs = " ".join(re.findall(r'\s(?:title|aria-label|data-tip|placeholder|alt)="([^"]*)"', text))
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text) + " " + attrs).split())


def banned(text):
    return sorted({m.group(0) for m in BANNED.finditer(text)})


def test_the_pattern_catches_the_decision_log_lines():
    assert banned("Error table: m2-spacetrack_gp-vs-spacetrack_gp_at_epoch-2025-o250-s60.") == ["m2-s"]
    assert banned("Decided (owner, 17 Dec 2026): screening only") == ["Decided (owner"]
    assert banned("lifecycle data (D-086): a satellite") == ["D-086"]
    assert banned("rows of fct__satellite_lifecycle") == ["fct__"]
    # ordinary words that look alike are fine
    assert banned("The owner of a satellite; 25 km2-wide; GD-1234; Soyuz-2") == []


def test_drawn_views_have_no_decision_log_text(client):
    drawn = get_app_data()["data"]["explore_html"]
    assert drawn, "no views drawn from the sample"
    found = {}
    for view in sorted(set(drawn) - NOT_YET):
        r = client.get(f"/explore/fragment/{view}")
        if r.status_code == 200 and banned(visible(r.get_data(as_text=True))):
            found[view] = banned(visible(r.get_data(as_text=True)))
    assert found == {}


def test_reentry_pages_have_no_decision_log_text(client):
    for sub in ("overview", "soon", "history"):
        r = client.get(f"/explore/fragment/reentries/{sub}")
        if r.status_code == 200:
            assert banned(visible(r.get_data(as_text=True))) == [], sub


def test_orbit_changes_pages_have_no_decision_log_text(monkeypatch):
    monkeypatch.setenv("SATTRACK_ORBIT_CHANGES", "1")
    assert banned(visible(orbit_changes.about_html())) == []
    for view, text in orbit_changes.pages().items():
        assert banned(visible(text)) == [], view


def test_object_pages_have_no_decision_log_text(client):
    for sid in (25544, 20580):
        r = client.get(f"/satellite/{sid}")
        if r.status_code == 200:
            assert banned(visible(r.get_data(as_text=True))) == [], sid


@pytest.mark.parametrize("builder", ["create_sources_layout", "create_faq_layout", "create_about_layout"])
def test_dash_pages_have_no_decision_log_text(app_module, builder):
    from app.layouts import layout_pages
    layout = getattr(layout_pages, builder)()
    assert banned(json.dumps(layout, cls=plotly.utils.PlotlyJSONEncoder)) == []


def _strings_in_script(src):
    """A script's string and template literals (what it can write into the page), comments left out."""
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    src = re.sub(r"(?m)^\s*//.*$", " ", src)
    return re.findall(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|`(?:[^`\\]|\\.)*`', src)


SCRIPTS = sorted(p for p in (REPO / "static").rglob("*.js") if "vendor" not in p.parts)


@pytest.mark.parametrize("path", SCRIPTS, ids=lambda p: p.relative_to(REPO / "static").as_posix())
def test_browser_scripts_write_no_decision_log_text(path):
    strings = _strings_in_script(path.read_text(encoding="utf-8"))
    assert [s[:120] for s in strings if banned(s)] == []
