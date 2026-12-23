"""The Explore landing page: the lifecycle since 1957 (D-109; app/core/explore_landing.py), on the sample data.

Scope: every figure the page states, against plain pandas over the sample's history_yearly and history_summary
datasets (read directly, never through the app); the chart's data, notes and drawing; the fall-backs when either
history dataset is missing or unreadable (optional datasets: the page keeps what it can count and never shows a
figure it could not); escaping; the landing served by the app. The links are checked by test_explore.py's
test_every_link_in_a_view_leads_somewhere (the summary is one of its views).
"""
import gzip
import html
import json
import re

import pandas as pd
import pytest

from _support import APP_DATA_DIR

ORBIT_NAMES = {"LEO": "Low Earth orbit", "MEO": "Medium Earth orbit", "GSO": "Geosynchronous orbit",
               "GEO": "Geostationary orbit", "VHEO": "Very high Earth orbit"}


def doc(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))


def visible(text):
    text = re.sub(r'data-lc="[^"]*"', "", text)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def plain(text):
    """Text with the tags taken out in place (so "<b>1,000</b>;" reads "1,000;"), spaces collapsed."""
    text = re.sub(r'data-lc="[^"]*"', "", text)
    text = re.sub(r"</?b>", "", text)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def pct(part, whole):
    x = part / whole
    return "<1%" if 0 < x < 0.005 else f"{round(100 * x)}%"


@pytest.fixture(scope="module")
def yearly():
    return pd.DataFrame(doc("history_yearly")["records"])


@pytest.fixture(scope="module")
def summary():
    return pd.DataFrame(doc("history_summary")["records"])


@pytest.fixture(scope="module")
def inputs():
    objects = doc("objects")["records"]
    details = doc("object_detail")["records"]
    reentry = {n: doc(n)["records"] for n in ("reentries_recent", "reentry_summary", "reentry_launch_cohorts")}
    return objects, details, reentry


def draw(inputs, history):
    from app.core.state import draw_explore
    objects, details, reentry = inputs
    return draw_explore(objects, details, reentry, history)["summary"]


@pytest.fixture(scope="module")
def page(inputs):
    return draw(inputs, {"history_yearly": doc("history_yearly"), "history_summary": doc("history_summary")})


@pytest.fixture(scope="module")
def expected(yearly, summary):
    """Every figure the page states, worked out here with plain pandas."""
    last = int(yearly["year"].max())
    years = list(range(1957, last + 1))
    io = yearly[(yearly.measure == "in_orbit_end_of_year") & (yearly.breakdown == "all")]
    kind = io.pivot_table(index="year", columns="object_kind", values="object_count", aggfunc="sum").reindex(years).fillna(0)
    down = yearly[(yearly.measure == "came_down") & (yearly.breakdown == "all")].groupby("year")["object_count"].sum()
    down = down.reindex(years).fillna(0)
    rows = pd.DataFrame({"w": kind["payload_working"], "i": kind["payload_inactive"], "r": kind["rocket_stage"],
                         "d": kind["debris"] + kind["component"], "c": down.cumsum()}).astype(int)
    entered = yearly[yearly.measure == "entered_orbit"]
    now = yearly[(yearly.measure == "in_orbit_end_of_year") & (yearly.year == last)]
    pay_ever = entered[(entered.breakdown == "all") & (entered.object_kind == "payload")]["object_count"].sum()
    w, i, r, d = (int(rows.loc[last, k]) for k in "wird")
    e = {"last": last, "rows": rows, "ever": int(summary["object_count"].sum()), "working": w, "left": i + r + d,
         "in_orbit": w + i + r + d, "came_down": int(rows.loc[last, "c"]),
         "came_down_summary": int(summary.loc[summary.orbit_end_kind == "came_down_to_earth", "object_count"].sum()),
         "came_down_last_full": (last - 1, int(down.loc[last - 1]))}
    launches = yearly[yearly.measure == "orbital_launches"]
    launches = launches[launches.breakdown == "all"].set_index("year")["object_count"]
    e["launches"] = int(launches.sum())
    e["peak"] = (int(launches.idxmax()), int(launches.max()))
    own_ever = entered[(entered.breakdown == "owner_state") & (entered.object_kind == "payload")]["group_name"].nunique()
    own_now = now[(now.breakdown == "owner_state") & now.object_kind.isin(["payload_working", "payload_inactive"])]
    e["owners"] = (own_ever, own_now["group_name"].nunique())

    def top_share(breakdown, now_kinds, ever_kinds, ever_whole, now_whole):
        n = now[(now.breakdown == breakdown) & now.object_kind.isin(now_kinds)].groupby("group_name")["object_count"].sum()
        name = n.idxmax()
        ev = entered[(entered.breakdown == breakdown) & (entered.group_name == name) & entered.object_kind.isin(ever_kinds)]
        return name, pct(ev["object_count"].sum(), ever_whole), pct(n.max(), now_whole)

    all_kinds = ["payload", "rocket_stage", "debris", "component"]
    all_ever = entered[(entered.breakdown == "all") & entered.object_kind.isin(all_kinds)]["object_count"].sum()
    e["missions"] = top_share("purpose_group", ["payload_working", "payload_inactive"], ["payload"], pay_ever, w + i)
    e["operators"] = top_share("operator_group", ["payload_working"], ["payload"], pay_ever, w)
    name, a, b = top_share("orbit_class", ["payload_working", "payload_inactive", "rocket_stage", "debris", "component"],
                           all_kinds, all_ever, w + i + r + d)
    e["orbits"] = (ORBIT_NAMES[name], a, b)
    c_ever = entered[(entered.breakdown == "constellation") & (entered.object_kind == "payload")]["object_count"].sum()
    c_now = now[(now.breakdown == "constellation") & (now.object_kind == "payload_working")]["object_count"].sum()
    e["constellations"] = (pct(c_ever, pay_ever), pct(c_now, w))
    s_ever = entered[(entered.breakdown == "satellite_system") & (entered.object_kind == "payload")]
    s_now = now[(now.breakdown == "satellite_system") & (now.object_kind == "payload_working")]
    e["systems"] = (yearly[yearly.breakdown == "satellite_system"]["group_name"].nunique(), int(s_ever["object_count"].sum()),
                    int(s_now["object_count"].sum()))
    junk = rows.i + rows.r + rows.d
    peak_year = int(junk.idxmax())
    e["junk"] = {"latest": i + r + d, "peak_year": peak_year, "peak": int(junk.max()), "share": (i + r + d) / (w + i + r + d),
                 "working_peak": int(rows.loc[peak_year, "w"]), "working_latest": w}
    return e


# ---- the figures ------------------------------------------------------------------------------------------------

def test_the_finding_and_the_four_stage_counts(page, expected):
    text = visible(page)
    e = expected
    assert e["came_down"] == e["came_down_summary"]   # the two datasets agree on what came down
    assert (f"Since Sputnik 1, {e['ever']:,} objects have been catalogued in orbit. {e['in_orbit']:,} are still up, "
            f"{e['working']:,} of them working satellites; {e['came_down']:,} have come back down.") in text
    for key, figure, label in (("ever", e["ever"], "put in orbit since 1957"), ("working", e["working"], "working now"),
                               ("left", e["left"], "left in orbit, out of use"), ("down", e["came_down"], "came back down")):
        block = page[page.index(f'id="explore-stage-{key}"'):]
        assert f"> {figure:,} {label}" in "> " + visible(block[block.index(">") + 1:block.index("</a>")]), key


def test_each_view_row_states_its_change_since_1957(page, expected):
    text = visible(page)
    e = expected
    for line in (
            f"Launches {e['launches']:,} orbital launches since 1957; {e['peak'][1]:,} in {e['peak'][0]}, the most in a year",
            f"Countries {e['owners'][0]} countries and organisations have owned a satellite since 1957; "
            f"{e['owners'][1]} have one in orbit now",
            "Operators {}: {} of all satellites ever launched, {} of those working now".format(*e["operators"]),
            "Missions {} is {} of all satellites ever launched and {} of those up now".format(*e["missions"]),
            "Orbits {}: {} of everything put in orbit since 1957, {} of what is up now".format(*e["orbits"]),
            "Constellations {} of all satellites ever launched belong to a constellation; {} of those working now do"
            .format(*e["constellations"]),
            "Satellite systems {1:,} satellites launched for {0} systems since 1957; {2:,} work now".format(*e["systems"]),
            f"Re-entries {e['came_down']:,} of {e['ever']:,} objects have come down; {e['came_down_last_full'][1]:,} in "
            f"{e['came_down_last_full'][0]}"):
        assert line in text, line


def test_the_charts_data_is_each_years_real_figures(page, expected):
    data = json.loads(html.unescape(re.search(r'data-lc="([^"]*)"', page).group(1)))
    rows = expected["rows"]
    assert data["first"] == 1957 and len(data["rows"]) == len(rows) == expected["last"] - 1956
    assert data["rows"] == rows[["w", "i", "r", "d", "c"]].values.tolist()
    assert data["labels"] == ["working satellites", "inactive satellites", "rocket stages", "debris"]


def test_key_years_carry_short_notes_and_the_record_year_comes_from_the_data(page, expected):
    data = json.loads(html.unescape(re.search(r'data-lc="([^"]*)"', page).group(1)))
    notes = data["notes"]
    for year in ("1957", "1961", "1969", "1978", "1991", "1998", "2007", "2009", "2019"):
        assert year in notes and len(notes[year]) <= 70, year
    assert "Sputnik 1" in notes["1957"] and "Iridium 33 and Kosmos 2251" in notes["2009"]
    py, pn = expected["peak"]
    assert f"the most orbital launches in a year ({pn:,})" in notes[str(py)]
    assert [y for y, t in notes.items() if "the most orbital launches" in t] == [str(py)]


def test_the_chart_is_areas_with_a_wide_and_a_narrow_drawing_and_no_bars(page):
    chart = page[page.index('id="explore-lifecycle"'):page.index('id="explore-lifecycle-card"')]
    assert chart.count('class="x-lc-svg x-wide"') == 1 and chart.count('class="x-lc-svg x-narrow"') == 1
    assert "<rect" not in chart and "<circle" not in chart   # no bars, rings or dots: real yearly areas
    assert chart.count('<polygon class="x-lc-a') == 10 and chart.count('class="x-lc-guide"') == 2
    assert 'tabindex="0"' in page[page.index('id="explore-lifecycle"') - 80:page.index('id="explore-lifecycle"') + 80]
    assert "arrow keys" in visible(page)


def test_the_credits_name_every_source(page):
    text = visible(page)
    assert "GCAT (J. McDowell, planet4589.org), CC BY 4.0" in text
    assert "Constellation groups: CelesTrak (Dr T.S. Kelso)" in text
    assert "USSPACECOM via Space-Track.org" in text


def test_there_is_no_data_control_until_the_workbench_exists(page):
    """Owner, 22 Dec 2026: no Data or "Open the data" control until the data workbench exists."""
    assert "explore-open-data" not in page and "Open the data" not in visible(page)
    assert "How this is counted" in visible(page)


# ---- fall-backs ---------------------------------------------------------------------------------------------------

def tracked(inputs):
    objects = inputs[0]
    payload = [o for o in objects if o["object_type"] == "PAYLOAD"]
    working = sum(1 for o in payload if o["operational_status"] == "Active")
    return working, len(objects) - working


@pytest.mark.parametrize("history", [None, {}, {"history_yearly": None, "history_summary": None},
                                     {"history_yearly": {"dataset": "objects", "records": []}, "history_summary": "junk"}])
def test_without_the_history_the_landing_keeps_the_tracked_catalogue(inputs, history):
    text_html = draw(inputs, history)
    text = visible(text_html)
    working, left = tracked(inputs)
    assert "explore-lifecycle" not in text_html and "since 1957" not in text and "How this is counted" not in text
    assert f"{working:,} working satellites tracked now" in text
    assert f"{left:,} inactive satellites, rocket bodies and debris tracked now" in text
    assert "explore-stage-ever" not in text_html and "explore-stage-down" not in text_html
    rows = re.findall(r'id="explore-view-([a-z]+)"', text_html)
    assert rows == ["launches", "countries", "operators", "missions", "orbits", "constellations", "systems", "junk", "reentries"]
    assert "Open the data" not in text and "None" not in text


def test_with_only_the_summary_there_is_no_chart_and_no_mixed_counts(inputs, summary):
    text_html = draw(inputs, {"history_summary": doc("history_summary")})
    text = visible(text_html)
    working, _ = tracked(inputs)
    ever = int(summary["object_count"].sum())
    down = int(summary.loc[summary.orbit_end_kind == "came_down_to_earth", "object_count"].sum())
    assert "explore-lifecycle" not in text_html
    assert f"{ever:,} put in orbit since 1957" in text and f"{down:,} came back down" in text
    assert f"{working:,} working satellites tracked now" in text
    assert f"{down:,} of {ever:,} objects have come down" in text


def test_with_only_the_yearly_counts_everything_entered_orbit(inputs, yearly):
    text_html = draw(inputs, {"history_yearly": doc("history_yearly")})
    entered = int(yearly[(yearly.measure == "entered_orbit") & (yearly.breakdown == "all")]["object_count"].sum())
    assert "explore-lifecycle" in text_html
    assert f"{entered:,} entered orbit since 1957" in visible(text_html)


def test_a_fault_in_the_history_leaves_the_landing_drawn(inputs, capsys):
    bad = doc("history_yearly")
    bad = {**bad, "records": [{k: v for k, v in r.items() if k != "object_count"} for r in bad["records"][:5]]}
    text_html = draw(inputs, {"history_yearly": bad})
    assert "explore-lifecycle" not in text_html and 'id="explore-view-junk"' in text_html
    assert "Explore landing without the history (KeyError" in capsys.readouterr().out


def test_names_from_the_data_are_escaped():
    from app.core.explore_landing import figures, render
    hostile = '<img src=x onerror=alert(1)>'
    records = [
        {"measure": "in_orbit_end_of_year", "breakdown": "all", "group_name": "all", "object_kind": "payload_working",
         "year": 2026, "object_count": 5},
        {"measure": "entered_orbit", "breakdown": "all", "group_name": "all", "object_kind": "payload", "year": 2026,
         "object_count": 5},
        {"measure": "in_orbit_end_of_year", "breakdown": "operator_group", "group_name": hostile,
         "object_kind": "payload_working", "year": 2026, "object_count": 5},
        {"measure": "entered_orbit", "breakdown": "operator_group", "group_name": hostile, "object_kind": "payload",
         "year": 2026, "object_count": 5}]
    hist = figures({"dataset": "history_yearly", "attribution": ["GCAT"], "records": records}, None)
    agg = {"totals": {"w": 1, "i": 1, "r": 1, "d": 1}, "tracked": 4, "countries": [], "operator_count": 1, "missions": [],
           "orbits": [], "constellations": [], "systems": [], "sites": []}
    out = render(agg, hist)
    assert hostile not in out and html.escape(hostile) in out


# ---- served by the app --------------------------------------------------------------------------------------------

def test_the_app_serves_the_landing_from_the_published_history(client, expected):
    text = client.get("/explore/fragment/summary").get_data(as_text=True)
    assert 'id="explore-lifecycle"' in text and "<script" not in text.lower()
    assert f"{expected['ever']:,} put in orbit since 1957" in visible(text)
    assert '<h1 class="x-ptitle">Everything put in orbit since 1957, and what became of it</h1>' in text


# ---- the Space junk row (owner, 22 Dec 2026: it must not read as junk shrinking) ----------------------------------

def test_the_junk_row_compares_with_its_peak_and_says_why_its_share_fell(page, expected):
    j = expected["junk"]
    # the sample's figures (history_yearly, junk = inactive + rocket stages + debris + components): 17,229 now; the peak
    # is 20,309 in 2021 (2020 had 18,259); working satellites 4,503 in 2021 -> 17,099
    assert (j["latest"], j["peak"], j["peak_year"], j["working_peak"], j["working_latest"]) == (17229, 20309, 2021, 4503, 17099)
    assert j["latest"] < 0.9 * j["peak"] and 0.5 < j["share"] <= 0.55 and 3.05 < j["working_latest"] / j["working_peak"] < 4
    assert ("Space junk 17,229 pieces of junk are still up, down from the 2021 peak of 20,309; they're just over half of "
            "what's in orbit only because working satellites grew more than 3-fold since 2021") in plain(page)


@pytest.mark.parametrize("jk, words", [
    ({"latest": 800, "peak": 1000, "peak_year": 1999, "share": 0.61, "working_peak": 100, "working_latest": 150},
     "800 pieces of junk are still up, down from the 1999 peak of 1,000; they're 61% of what's in orbit"),
    ({"latest": 950, "peak": 1000, "peak_year": 2010, "share": 0.34, "working_peak": 100, "working_latest": 300},
     "950 pieces of junk are still up, close to the 2010 peak of 1,000; they're a third of what's in orbit only because "
     "working satellites grew 3-fold since 2010"),
    ({"latest": 1200, "peak": 1200, "peak_year": 2026, "share": 0.74, "working_peak": 50, "working_latest": 50},
     "1,200 pieces of junk are still up, the most ever; they're three quarters of what's in orbit"),
])
def test_the_junk_row_wording_adapts_to_the_figures(jk, words):
    from app.core.explore_landing import junk_fact
    out = plain(junk_fact(jk))
    assert out == words
    assert "only because" not in out or jk["working_latest"] >= 2 * jk["working_peak"]


def no_orbit(summary_records):
    """(all-owner count without a public orbit, {owner: count without}), read here from the dataset."""
    total, owners = 0, {}
    for r in summary_records:
        for e in r.get("working_public_orbit_counts") or []:
            if e["flag_space_track_orbit"] != 0:
                continue
            if e["breakdown"] == "all":
                total += e["object_count"]
            else:
                owners[e["group_name"]] = owners.get(e["group_name"], 0) + e["object_count"]
    return total, owners


def test_the_working_count_notes_those_with_no_public_orbit(page, expected):
    """Owner, 22 Dec 2026 (#216): beside "working now", how many have no public orbit and, if one owner has more
    than half of them, which. The sample: 598, of them 553 the United States."""
    total, owners = no_orbit(doc("history_summary")["records"])
    top, top_n = max(owners.items(), key=lambda kv: kv[1])
    assert (total, top, top_n) == (598, "United States", 553) and top_n > total / 2
    block = page[page.index('id="explore-stage-working"'):]
    block = block[:block.index("</a>")]
    assert visible(block).endswith(f"{expected['working']:,} working now including about 600 with no public orbit, "
                                   "mostly owned by the United States")
    text = visible(page)
    assert "GCAT counts" not in text            # the note replaces the fold's second figure
    assert text.count("Public orbits: USSPACECOM via Space-Track.org") == 1


@pytest.mark.parametrize("entries, note", [
    ([("all", "all", 0, 598), ("owner_state", "United States", 0, 553), ("owner_state", "Japan", 0, 12)],
     "including about 600 with no public orbit, mostly owned by the United States"),
    ([("all", "all", 0, 649), ("owner_state", "China", 0, 325), ("owner_state", "Japan", 0, 324)],
     "including about 600 with no public orbit, mostly owned by China"),
    ([("all", "all", 0, 650), ("owner_state", "China", 0, 325), ("owner_state", "Japan", 0, 325)],
     "including about 700 with no public orbit, owned by several countries"),            # exactly half is not "mostly"
    ([("all", "all", 0, 30), ("owner_state", "France", 0, 30), ("all", "all", 1, 900)],
     "including 30 with no public orbit, mostly owned by France"),
])
def test_the_note_rounds_to_the_nearest_100_and_names_an_owner_only_above_half(entries, note):
    from app.core.explore_landing import _no_public_orbit, no_orbit_note
    record = {"working_public_orbit_counts": [dict(zip(("breakdown", "group_name", "flag_space_track_orbit", "object_count"), e))
                                              for e in entries]}
    assert no_orbit_note(_no_public_orbit([record, {"working_public_orbit_counts": []}])) == note


def test_without_the_field_there_is_no_note_and_the_fold_keeps_both_counts(inputs, expected):
    """Files from before #216: no note, and the fold states GCAT's and the tracker's working counts instead."""
    old = doc("history_summary")
    old = {**old, "records": [{k: v for k, v in r.items() if k != "working_public_orbit_counts"} for r in old["records"]]}
    text_html = draw(inputs, {"history_yearly": doc("history_yearly"), "history_summary": old})
    working, _ = tracked(inputs)
    assert "explore-working-note" not in text_html and "no public orbit" not in visible(text_html)
    assert (f"GCAT counts {expected['working']:,} satellites as working now; the tracker, which shows only objects with "
            f"a public orbit from Space-Track, has {working:,}.") in visible(text_html)


@pytest.mark.parametrize("share, words", [(0.5, "half"), (0.48, "half"), (0.502, "just over half"), (0.55, "just over half"),
                                          (0.56, "56%"), (0.34, "a third"), (0.61, "61%"), (0.74, "three quarters")])
def test_share_words_follow_the_site_rule(share, words):
    """Owner, 22 Dec 2026: shares above a half up to 55% read "just over half", site-wide."""
    from app.core.explore_landing import share_words
    assert share_words(share) == words
