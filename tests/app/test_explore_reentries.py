"""The Re-entries Explore view (roadmap 7.5b, D-075): app/core/explore_reentries.py.

Expected figures are counted here from the sample's re-entry datasets with plain pandas, not with the view's helpers:
totals and per-year counts by type (GCAT's parts, class C, counted as debris), the last 12 months, the median time in
orbit per type, the located re-entries, the share still in orbit for the latest decade. Also: GCAT's shorthand read
for the page, the switches (each changes its panel's data-rx-* attribute; tested in the browser in
tests/e2e/test_explore_reentries.py), unlinked table rows, the credit, and that the view and its menu entry are left
out without reentry_summary while the other views still draw.
"""
import gzip
import json
import re

import pandas as pd
import pytest

from tests.app.conftest import APP_DATA_DIR


def records(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))["records"]


@pytest.fixture(scope="module")
def frames():
    recent = pd.DataFrame(records("reentries_recent"))
    summary = pd.DataFrame(records("reentry_summary"))
    cohorts = pd.DataFrame(records("reentry_launch_cohorts"))
    for df in (recent, summary, cohorts):
        df["kind"] = df["sat_type_class"].replace({"C": "D"})
    return recent, summary, cohorts


@pytest.fixture(scope="module")
def built():
    from app.core.explore_reentries import build
    return build(records("reentries_recent"), records("reentry_summary"), records("reentry_launch_cohorts"))


def fragment(client):
    r = client.get("/explore/fragment/reentries")
    assert r.status_code == 200
    return r.get_data(as_text=True)


def num(v):
    return f"{int(v):,}"


def test_figures_match_the_datasets(built, frames):
    recent, summary, cohorts = frames
    assert built["total"] == summary["object_count"].sum()
    by_year = summary.groupby(["descent_year", "kind"])["object_count"].sum()
    for (year, kind), count in by_year.items():
        assert built["by_year"][year].get(kind) == count, (year, kind)
    assert not any("C" in v for v in built["by_year"].values())   # parts are debris
    assert built["recent_count"] == len(recent)
    for kind, days in recent.dropna(subset=["days_from_launch_to_descent"]).groupby("kind")["days_from_launch_to_descent"]:
        assert built["medians"][kind] == days.median(), kind
    assert len(built["located"]) == recent["descent_longitude"].notna().sum()
    latest = cohorts["launch_decade"].max()
    c = cohorts[cohorts["launch_decade"] == latest][["object_count", "in_orbit_count"]].sum()
    assert built["decades"][latest]["in_orbit_count"] == c["in_orbit_count"]


def test_the_page_states_the_figures(client, frames):
    recent, summary, cohorts = frames
    text = fragment(client)
    assert f'<div class="x-sv">{num(len(recent))}</div>' in text
    assert f'<div class="x-sv">{num(summary["object_count"].sum())}</div>' in text
    latest = cohorts["launch_decade"].max()
    c = cohorts[cohorts["launch_decade"] == latest][["object_count", "in_orbit_count"]].sum()
    assert f'{100 * c["in_orbit_count"] / c["object_count"]:.0f}%' in text
    first = summary["descent_year"].min()
    assert f"have come down since {first}" in text


def test_medians_are_labelled_with_a_colon_and_explained(client):
    text = fragment(client)
    labels = re.findall(r'<text class="x-rx-mlabel"[^>]*>([^<]+)</text>', text)
    assert labels and all(l.startswith("median: ") for l in labels)            # owner, 5 Dec: "median: XX"
    assert "Median: half came down sooner, half later" in text                    # the key
    assert re.search(r'data-tip="[^"]+: median: [^"|]+\|Half came down sooner, half later', text)   # the hover card


@pytest.mark.parametrize("gcat, plain", [
    ("Sep from P at t1, destroyed in C's atmosphere at t2 after natural decay", "Destroyed in Earth's atmosphere after natural decay"),
    ("Sep from P at t1, destroyed in C's atmosphere at t2 via active deorbit maneuver",
     "Destroyed in Earth's atmosphere via active deorbit maneuver"),
    ("Sep from P at t1, landed or splashed down on C's surface at t2", "Landed or splashed down on Earth's surface"),
    ("Intact on reaching Earth surface but actually destroyed on or immediately after impact",
     "Intact on reaching Earth surface but actually destroyed on or immediately after impact"),
    (None, ""),
])
def test_gcats_shorthand_is_read_for_the_page(gcat, plain):
    """GCAT's own words, with only its shorthand resolved (P, C, t1, t2): nothing else is reworded."""
    from app.core.explore_reentries import plain as read
    assert read(gcat) == plain


def test_each_way_of_coming_down_shows_gcats_wording(client, frames):
    _, summary, _ = frames
    text = fragment(client)
    for interp in summary["reentry_status_interpretation"].unique():
        if summary.loc[summary["reentry_status_interpretation"] == interp, "object_count"].sum():
            assert f'<p class="x-rx-gcat">GCAT: “{html_escape(interp)}”</p>' in text   # printed, not hover-only


def test_switches_start_on_their_first_choice(client):
    text = fragment(client)
    for key, first in (("how", "all"), ("map", "type"), ("type", "all")):
        assert f'data-rx-{key}="{first}"' in text
        buttons = re.findall(rf'<button type="button" data-rx-key="{key}" data-rx-val="([^"]+)" aria-pressed="(\w+)"', text)
        assert buttons[0] == (first, "true") and all(p == "false" for _, p in buttons[1:]), key


def test_the_recent_table_is_newest_first_and_unlinked(client, frames):
    recent, _, _ = frames
    text = fragment(client)
    table = text[text.index('<table class="x-rx-table">'):text.index("</table>")]
    rows = re.findall(r'<tr class="x-rx-row[^>]*>', table)
    assert len(rows) == len(recent)                                               # every one is in the page (owner, 5 Dec)
    assert sum("hidden" not in r for r in rows) == min(40, len(recent))           # the first page shows without JavaScript
    names = re.findall(r"<td data-l=\"Name\"><b>([^<]+)</b>", table)
    newest = recent.sort_values(["descent_date", "jcat"], ascending=False)["gcat_name"].tolist()
    assert [html_unescape(n) for n in names] == newest
    assert "<a " not in table                                                     # owner, 5 Dec: unlinked


def html_escape(s):
    import html
    return html.escape(s)


def html_unescape(s):
    import html
    return html.unescape(s)


def test_the_view_credits_gcat_and_links_only_to_the_events_page(client):
    text = fragment(client)
    assert "GCAT (J. McDowell, planet4589.org), CC BY 4.0" in text
    view = text[:text.index('<section class="x-pagefaq"')] if 'x-pagefaq' in text else text   # the page's own questions follow
    assert re.findall(r'href="([^"]+)"', view) == ["/events"]   # the crumbs: the view lives at /events/reentries (D-115)


def test_without_the_summary_there_is_no_view_and_no_menu_entry():
    from app.core.state import draw_explore, get_app_data
    objects = json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))["records"]
    details = json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))["records"]
    views = draw_explore(objects, details, {"reentries_recent": records("reentries_recent"), "reentry_summary": None})
    assert "reentries" not in views and "summary" in views and "junk" in views
    assert "/events/reentries" not in views["summary"]
    full = draw_explore(objects, details, {name: records(name) for name in
                                           ("reentries_recent", "reentry_summary", "reentry_launch_cohorts")})
    assert "reentries" in full and "/events/reentries" in full["summary"]


def test_without_the_recent_list_the_view_keeps_the_history():
    from app.core.explore_reentries import build, render
    world = json.loads((APP_DATA_DIR.parents[1] / "app" / "core" / "data" / "world_110m.json").read_text("utf-8"))
    text = render(build(None, records("reentry_summary"), None), world)
    assert "Re-entries" in text and "rx-bar" in text and "x-rx-table" not in text and "rx-map" not in text
    assert 'data-rx-key="how"' not in text                                          # no switch without a second period


def test_the_debris_question_quotes_the_last_12_months(client, frames):
    recent, _, _ = frames
    text = client.get("/explore/fragment/faq").get_data(as_text=True)
    assert f"{num(len(recent))} tracked objects came down in the last 12 months" in text
    assert 'href="/events/reentries"' in text


def test_the_explore_card_previews_with_pictures_not_bars(client, frames):
    """Owner, 5 Dec 2026: "needs an icon/preview figure. Never use basic bar charts". The card shows how they came
    down as three pictures with GCAT's names and all-time counts."""
    _, summary, _ = frames
    text = client.get("/explore/fragment/summary").get_data(as_text=True)
    card = text[text.index('<a class="x-card" href="/events/reentries">'):]
    card = card[:card.index("</a>")]
    assert "<rect" not in card.replace('<rect x="9.500" y="18"', "") and "x-spark" not in card
    for code, name in (("R", "Reentered"), ("L", "Landed"), ("D", "Deorbited")):
        count = int(summary.loc[summary["reentry_status_code"] == code, "object_count"].sum())
        assert f"<b>{count:,}</b><small>{name}</small>" in card


def test_gcats_wording_needs_no_hover_and_each_share_is_shown(client, built):
    """Owner, 5 Dec 2026: hover/tap does not work on phones, so GCAT's wording is printed under each description; the
    shares stay clearly visible beside the counts."""
    text = fragment(client)
    assert not re.search(r'<p class="x-rx-def"[^>]*data-tip', text)
    for k, count in built["how_all"].items():
        if k in ("R", "L", "D"):
            p = 100 * count / built["total"]
            pct = "&lt;0.1%" if p < 0.05 else f"{p:.1f}%"
            assert (f'<span class="x-rx-pct">{pct}</span><span class="x-rx-n">{count:,} object{"" if count == 1 else "s"}</span>'
                    in text), k


def test_the_list_filters_by_how_they_came_down_with_counts(client, frames):
    """Owner, 5 Dec 2026: the full list, with a filter on "How". Each way of coming down has a button with its count
    over the last 12 months; each row carries its type and way so the browser can filter (tests/e2e)."""
    recent, summary, _ = frames
    text = fragment(client)
    names = dict(zip(summary["reentry_status_code"], summary["reentry_status_name"]))
    cls = {"R": "re", "L": "la", "D": "de", "LF": "fl"}
    for code, count in recent["reentry_status_code"].value_counts().items():
        assert f'data-rx-key="status" data-rx-val="{cls[code]}" aria-pressed="false">{names[code]} <b>{count:,}</b>' in text
    how_buttons = re.findall(r'<button type="button" data-rx-key="status"[^>]*>(.*?)</button>', text)
    assert how_buttons and not any("x-sw" in b for b in how_buttons)            # colour in the list means type only
    assert f"Showing {min(40, len(recent))} of {len(recent):,}, newest first" in text
    assert re.search(r'<tr class="x-rx-row x-rx-k-p" data-k="p" data-h="(re|la|de|fl)"', text)

