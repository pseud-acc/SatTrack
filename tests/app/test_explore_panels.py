"""The Over time tabs of Orbits, Space junk, Re-entries in numbers, Constellations and Satellite systems
(app/core/explore_panels.py; the owner's final picks of 25 Dec 2026).

Expected values are worked out here with plain pandas over the sample's datasets (history_yearly, fleet_yearly,
reentry_summary, objects), never with the module's helpers: every series the browser draws, each title's and
caption's numbers, the named constellations (the rule written out again), the break-up marks, and the ⓘ caveats'
two numbers against the two tabs' figures. Every text of a chip's view describes that chip's set (owner, 25 Dec 2026:
"shouldn't this also filter down to working satellites when filter is clicked?"). Then failing closed without a
dataset, escaping, and the fragments over HTTP.
"""
import gzip
import html
import json
import re

import pandas as pd
import pytest

from _support import APP_DATA_DIR

BANDS = ["LEO", "MEO", "GSO", "GEO", "VHEO"]
BAND_NAME = {"LEO": "Low Earth orbit", "MEO": "Medium Earth orbit", "GSO": "Geosynchronous orbit",
             "GEO": "Geostationary orbit", "VHEO": "Very high Earth orbit"}
EVERYTHING = ("payload_working", "payload_inactive", "rocket_stage", "debris", "component")
JUNK = ("payload_inactive", "rocket_stage", "debris", "component")


def doc(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))


@pytest.fixture(scope="module")
def hy():
    return pd.DataFrame(doc("history_yearly")["records"])


@pytest.fixture(scope="module")
def years(hy):
    return list(range(1957, int(hy["year"].max()) + 1))


@pytest.fixture(scope="module")
def fy():
    return pd.DataFrame(doc("fleet_yearly")["records"])


@pytest.fixture(scope="module")
def objects():
    return pd.DataFrame(doc("objects")["records"])


@pytest.fixture(scope="module")
def now_kinds(objects):
    """The Now tab's kinds, stated here: working and inactive payloads, rocket bodies, everything else debris."""
    payload, active = objects["object_type"] == "PAYLOAD", objects["operational_status"] == "Active"
    return pd.Series("d", index=objects.index).mask(objects["object_type"] == "ROCKET BODY", "r").mask(
        payload & ~active, "i").mask(payload & active, "w")


BREAKUPS = {"dataset": "debris_breakups", "generated_at": "2026-12-21T21:10:03", "records": [
    {"launch_cospar_id": "1999-025", "separation_year": 2007, "parent_jcat": "S25730", "parent_name": "Fengyun 1C",
     "parent_owner_state": "China", "debris_pieces": 3532, "debris_pieces_in_orbit": 2721},
    {"launch_cospar_id": "1993-036", "separation_year": 2009, "parent_jcat": "S22675", "parent_name": "Kosmos 2251",
     "parent_owner_state": "USSR", "debris_pieces": 1715, "debris_pieces_in_orbit": 502},
    {"launch_cospar_id": "1997-051", "separation_year": 2009, "parent_jcat": "S24946", "parent_name": "Iridium 33",
     "parent_owner_state": "United States", "debris_pieces": 657, "debris_pieces_in_orbit": 255},
    {"launch_cospar_id": "1982-092", "separation_year": 2021, "parent_jcat": "S13552", "parent_name": "Kosmos <1408>",
     "parent_owner_state": "Russian Federation", "debris_pieces": 1807, "debris_pieces_in_orbit": 0},
    {"launch_cospar_id": "1960-001", "separation_year": 1961, "parent_jcat": "S00001", "parent_name": "Small one",
     "parent_owner_state": "United States", "debris_pieces": 60, "debris_pieces_in_orbit": 0}]}


@pytest.fixture(scope="module")
def agg():
    from app.core import explore_over_time as ot
    from app.core.explore_data import build_explore
    from app.core.fleet_pages import yearly_index
    A = build_explore(doc("objects")["records"], doc("object_detail")["records"])
    A["history_yearly"] = ot.index(doc("history_yearly"))
    d = doc("fleet_yearly")
    A["fleet_yearly"] = yearly_index(dict(d, records=[r for r in d["records"] if r["fleet_kind"] in ("constellation", "satellite_system")]))
    A["debris_breakups"] = BREAKUPS
    return A


def series(hy, years, measure, breakdown, group, kinds):
    rows = hy[(hy.measure == measure) & (hy.breakdown == breakdown) & (hy.group_name == group) & hy.object_kind.isin(kinds)]
    return [int(v) for v in rows.groupby("year").object_count.sum().reindex(years, fill_value=0)]


def payloads(text):
    return [json.loads(html.unescape(m)) for m in re.findall(r'data-pn="([^"]*)"', text)]


def view_of(text, key):
    """One chip's view: from its opening tag to the next view (or the end of the text)."""
    start = re.search(r'<div class="pn-v[^"]*" data-v="' + key + '"', text).start()
    nxt = text.find('<div class="pn-v', start + 1)
    return text[start:nxt if nxt > 0 else len(text)]


def words(fragment):
    """The text a reader sees (tags out, entities decoded), the hidden ⓘ bubbles left out."""
    fragment = re.sub(r'<button type="button" class="pn-info".*?</button><span class="pn-pop"[^>]*>.*?</span>', "", fragment)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def numbers(text):
    return {int(m.replace(",", "")) for m in re.findall(r"\d[\d,]*", text)}


def share(a, b):
    x = a / b if b else 0
    return "<1%" if 0 < x < 0.005 else f"{round(100 * x)}%"


# ------------------------------------------------------------------------------------------------- Orbits
@pytest.mark.parametrize("key,kinds,noun", [("all", EVERYTHING, "objects"), ("working", ("payload_working",), "working satellites")])
def test_orbits_each_chip_draws_and_states_its_own_set(agg, hy, years, now_kinds, key, kinds, noun):
    from app.core.explore_panels import draw_orbits
    text = draw_orbits(agg)
    v = view_of(text, key)
    bands = {b: series(hy, years, "in_orbit_end_of_year", "orbit_class", b, kinds) for b in BANDS}
    total = series(hy, years, "in_orbit_end_of_year", "all", "all", kinds)
    spec = payloads(v)[0]
    got = {s["n"]: s["v"] for s in spec["panels"][0]["series"]}
    for b in BANDS:
        assert got[BAND_NAME[b]] == bands[b]
    other = [t - sum(bands[b][i] for b in BANDS) for i, t in enumerate(total)]
    assert got.get("Band not on record", [0] * len(years)) == [max(0, o) for o in other]
    assert spec["panels"][1]["series"][0]["v"] == total
    assert spec["i0"] == next(i for i, t in enumerate(total) if t >= 50)
    i2000, i2019 = years.index(2000), years.index(2019)
    leo = bands["LEO"]
    said = words(v)
    # the titles, the caption and the figures row: worked out from this chip's set only (W5)
    assert f"Low Earth orbit gained {leo[-1] - leo[i2019]:,} {noun} since 2019" in said
    assert f"its share rose from {share(leo[i2000], total[i2000])} in 2000 to {share(leo[-1], total[-1])}" in said
    assert f"{total[i2000]:,}" in said and f"{total[-1]:,}" in said
    assert f"grew {total[-1] / total[i2000]:.1f} times over since 2000" in said
    at_peak = [b for b in BANDS if bands[b][-1] >= max(bands[b])]
    if len(at_peak) == len(BANDS):
        assert f"Every band holds more {noun} now than ever" in said
    else:
        assert f"{len(at_peak)} of {len(BANDS)} bands hold more {noun} now than ever" in said
    # no number in the chip's sentences comes from the other chip's set
    expect = {leo[-1] - leo[i2019], total[i2000], total[-1], len(at_peak), len(BANDS), 2000, 2019}
    heads = " ".join(words(m) for m in re.findall(r"<h2>(.*?)</h2>", v)) + " " + words(re.search(r'class="ot-ab">(.*?)</p></div>', v).group(1))
    ratio = {int(c) for c in re.findall(r"\d+", f"{total[-1] / total[i2000]:.1f}")}
    assert numbers(heads) - ratio <= expect
    # the ⓘ beside the total quotes both tabs' figures for this set
    pop = html.unescape(re.search(r'<span class="pn-pop" id="orbits-' + key + r'-over-pop"[^>]*>(.*?)</span>', v).group(1))
    now_n = len(now_kinds) if key == "all" else int((now_kinds == "w").sum())
    assert f"{total[-1]:,}" in pop and f"{now_n:,}" in pop


def test_orbits_chips_are_two_and_switch_views_in_one_cell(agg):
    from app.core.explore_panels import draw_orbits
    text = draw_orbits(agg)
    assert re.findall(r'<button type="button" class="ot-chip pn-chip" data-v="(\w+)" id="pn-orbits-\w+" aria-pressed="(\w+)">([^<]+)</button>', text) \
        == [("all", "true", "Everything in orbit"), ("working", "false", "Working satellites")]
    assert '<div class="pn-v pn-off" data-v="working" aria-hidden="true">' in text and '<div class="pn-v" data-v="all">' in text


# ------------------------------------------------------------------------------------------------- Space junk
def test_junk_series_title_marks_and_breakups(agg, hy, years, now_kinds):
    from app.core.explore_panels import draw_junk
    text = draw_junk(agg)
    spec = payloads(text)[0]
    d = series(hy, years, "in_orbit_end_of_year", "all", "all", ("debris", "component"))
    r = series(hy, years, "in_orbit_end_of_year", "all", "all", ("rocket_stage",))
    i = series(hy, years, "in_orbit_end_of_year", "all", "all", ("payload_inactive",))
    assert [s["v"] for s in spec["panels"][0]["series"]] == [d, r, i]
    assert spec["panels"][1]["series"][0]["v"] == series(hy, years, "entered_orbit", "all", "all", ("debris", "component"))
    assert spec["panels"][1]["series"][1]["v"] == series(hy, years, "came_down", "all", "all", ("debris", "component"))
    total = [a + b + c for a, b, c in zip(d, r, i)]
    leo_junk = series(hy, years, "in_orbit_end_of_year", "orbit_class", "LEO", JUNK)
    leo_all = series(hy, years, "in_orbit_end_of_year", "orbit_class", "LEO", EVERYTHING)
    said = words(text)
    assert f"Junk grew to {total[-1]:,} objects; {share(leo_junk[-1], total[-1])} of it is in low Earth orbit" in said
    assert f"cut junk to {round(100 * leo_junk[-1] / leo_all[-1])}% of low Earth orbit" in said
    lines = {s["n"]: s["v"] for s in spec["panels"][2]["series"]}
    for b in BANDS:
        junk_b = series(hy, years, "in_orbit_end_of_year", "orbit_class", b, JUNK)
        all_b = series(hy, years, "in_orbit_end_of_year", "orbit_class", b, EVERYTHING)
        want = [round(100 * j / a, 2) if a >= 50 else None for j, a in zip(junk_b, all_b)]
        if any(w is not None for w in want):
            assert lines[BAND_NAME[b]] == want
    # the marks: the seven with most pieces (all five here), one number per year in year order, with owner and pieces
    notes = spec["notes"]
    assert [(n["y"], n["n"]) for n in notes] == [(1961, 1), (2007, 2), (2009, 3), (2021, 4)]
    assert [re.sub(r" · [^:]+", "", line) for line in notes[2]["lines"]] == ["Kosmos 2251: 1,715 pieces, 502 still in orbit",
                                                                              "Iridium 33: 657 pieces, 255 still in orbit"]
    assert all(" · " in line for n in notes for line in n["lines"])   # every one names its owner
    assert "Kosmos &lt;1408&gt;" in text and "Kosmos <1408>" not in text   # names from the data are escaped
    assert text.count('class="pn-bk"') == 5


def test_junk_without_breakups_has_no_marks_or_list(agg):
    from app.core.explore_panels import draw_junk
    text = draw_junk(dict(agg, debris_breakups=None))
    assert payloads(text)[0]["notes"] == [] and 'id="junk-breakups"' not in text and "numbered break-up" not in text


@pytest.mark.parametrize("view", ["junk", "orbits"])
def test_now_and_over_time_caveats_quote_the_two_tabs_figures(agg, hy, years, now_kinds, view):
    """Owner, 25 Dec 2026: keep both counts and say why they differ, behind an ⓘ beside the total on both tabs."""
    from app.core.explore_panels import draw_junk, draw_orbits, now_caveat
    if view == "junk":
        over_n = series(hy, years, "in_orbit_end_of_year", "all", "all", JUNK)[-1]
        now_n = int((now_kinds != "w").sum())
        over_html = draw_junk(agg)
        over_pop = re.search(r'id="junk-over-pop"[^>]*>(.*?)</span>', over_html).group(1)
    else:
        over_n = series(hy, years, "in_orbit_end_of_year", "all", "all", ("payload_working",))[-1]
        now_n = int((now_kinds == "w").sum())
        over_pop = re.search(r'id="orbits-working-over-pop"[^>]*>(.*?)</span>', draw_orbits(agg)).group(1)
    now_pop = re.search(r'<span class="pn-pop"[^>]*>(.*?)</span>', now_caveat(agg, view)).group(1)
    for pop in (over_pop, now_pop):
        assert numbers(html.unescape(pop)) == {over_n, now_n}
    assert "Space-Track" in now_pop and "GCAT" in now_pop


def test_the_now_tabs_show_the_caveat_beside_the_total(client):
    for view in ("junk", "orbits"):
        page = client.get(f"/explore/fragment/{view}").get_data(as_text=True)
        head = re.search(r'<p class="x-finding"[^>]*>(.*?)</p>', page, re.S).group(1)
        assert f'id="{view}-now-info"' in head and 'aria-controls="' + view + '-now-pop"' in head


# ------------------------------------------------------------------------------------------------- Re-entries
def test_reentries_over_time_series_titles_and_the_now_tab_without_the_moved_charts(agg):
    from app.core import explore_reentries as er
    from app.core.explore_panels import draw_reentries
    s = pd.DataFrame(doc("reentry_summary")["records"])
    s["kind"] = s["sat_type_class"].replace({"C": "D"})
    ys = list(range(int(s.descent_year.min()), int(s.descent_year.max()) + 1))
    R = er.build(doc("reentries_recent")["records"], doc("reentry_summary")["records"], doc("reentry_launch_cohorts")["records"])
    R["part"] = "(to 21 Dec)"   # as state.draw_explore sets it from history_yearly: the latest year is not over
    text = draw_reentries(R)
    kinds_spec, ways_spec = payloads(text)
    for k, got in zip("PRD", kinds_spec["panels"][0]["series"]):
        assert got["v"] == [int(v) for v in s[s.kind == k].groupby("descent_year").object_count.sum().reindex(ys, fill_value=0)]
    way = lambda codes: [int(v) for v in s[s.reentry_status_code.isin(codes)].groupby("descent_year").object_count.sum().reindex(ys, fill_value=0)]
    assert [p["series"][0]["v"] for p in ways_spec["panels"]] == [way(["R"]), way(["D"]), way(["L", "LF"])]
    tot = [int(v) for v in s.groupby("descent_year").object_count.sum().reindex(ys, fill_value=0)]
    full, base = len(ys) - 2, len(ys) - 7
    said = words(text)
    assert f"{tot[full] / tot[base]:.1f} times as many came down in {ys[full]} as in {ys[base]}" in said
    assert f"{share(sum(way(['R'])), sum(tot))} came down by re-entering the atmosphere" in said
    land = way(["L", "LF"])
    assert f"{sum(land):,} landed, the most in one year {max(land):,} in {ys[land.index(max(land))]}" in said
    assert "What came down, then how it came down, then what is still up from each decade." in said
    # the by-year and by-decade charts are on Over time only (D-109)
    from app.core.explore_reentries import _cohorts, _years
    assert _cohorts(R) in text
    assert _years(R) not in text


def test_the_reentries_now_tab_no_longer_repeats_the_moved_charts(client):
    page = client.get("/explore/fragment/reentries/overview").get_data(as_text=True)
    now = page[page.index('id="pane-reentries-now"'):page.index('id="pane-reentries-over"')]
    over = page[page.index('id="pane-reentries-over"'):]
    assert "x-cohort" not in now or now.count("x-cohort") < over.count("x-cohort")
    assert 'id="reentries-ot-kind"' in over and 'id="reentries-ot-how"' in over


# ------------------------------------------------------------------------------------------------- Constellations
def test_constellations_counts_shares_named_rule_and_title(agg, fy):
    from app.core.explore_panels import draw_constellations
    c = fy[fy.fleet_kind == "constellation"]
    ys = list(range(1957, int(fy.year.max()) + 1))
    up = c.pivot_table(index="fleet_name", columns="year", values="in_orbit_end_of_year", aggfunc="sum", fill_value=0).reindex(columns=ys, fill_value=0)
    tot = up.sum()
    i0 = next(i for i, y in enumerate(ys) if tot[y] >= 50)
    order = sorted(up.index, key=lambda n: (-up.loc[n, ys[-1]], n))
    peak = {n: max(up.loc[n, y] / tot[y] for y in ys[i0:] if tot[y]) for n in order}
    named = [n for n in order if n in order[:5] or peak[n] >= 0.2][:8]
    text = draw_constellations(agg)
    spec = payloads(text)[0]
    got = spec["panels"][0]["series"]
    assert [s["n"] for s in got if s["n"] != "Other"] == named
    for s in got:
        want = [int(v) for v in (up.loc[s["n"]] if s["n"] != "Other" else up.loc[[n for n in order if n not in named]].sum())]
        assert s["v"] == want
    assert spec["i0"] == i0
    paged = set(pd.DataFrame(doc("objects")["records"]).satellite_constellation_name.dropna())
    for x in got:   # a link only where the fleet has its page (a constellation of today's catalogue)
        want = "/fleets/" + "-".join(re.findall(r"[a-z0-9]+", x["n"].lower())) if x["n"] in paged else None
        assert x.get("href") == want, x["n"]
    leader = max(order, key=lambda n: (up.loc[n, ys[-1]], -order.index(n)))
    base = ys.index(2019) if tot[2019] else i0
    said = words(text)
    assert (f"Constellation satellites grew {round(tot[ys[-1]] / tot[ys[base]])} times over since {ys[base]}; "
            f"{leader} has {round(100 * up.loc[leader, ys[-1]] / tot[ys[-1]])}%") in said


# ------------------------------------------------------------------------------------------------- Systems
def test_systems_lines_same_scale_and_title(agg, fy):
    from app.core.explore_panels import draw_systems, system_purpose
    s = fy[fy.fleet_kind == "satellite_system"]
    ys = list(range(1957, int(fy.year.max()) + 1))
    wk = s.pivot_table(index="fleet_name", columns="year", values="working_end_of_year", aggfunc="sum", fill_value=0).reindex(columns=ys, fill_value=0)
    up = s.pivot_table(index="fleet_name", columns="year", values="in_orbit_end_of_year", aggfunc="sum", fill_value=0).reindex(columns=ys, fill_value=0)
    text = draw_systems(agg)
    spec = payloads(text)[0]
    drawn = {x["n"]: x["v"] for p in spec["panels"] for x in p["series"]}
    short = lambda n: n[n.rindex("(") + 1:-1] if n.endswith(")") and "(" in n else n
    for name in wk.index:
        first = next(i for i, y in enumerate(ys) if up.loc[name, y] > 0)
        assert drawn[short(name)] == [None if i < first else int(wk.loc[name, y]) for i, y in enumerate(ys)]
    nav = {short(n) for n in wk.index if system_purpose(agg, n) == "Navigation"}
    assert {x["n"] for x in spec["panels"][0]["series"]} == nav
    if len(spec["panels"]) == 2:   # one satellite is the same height in both panels
        a, b = spec["panels"]
        assert abs(a["h"] / a["max"] - b["h"] / b["max"]) < 0.02 * a["h"] / a["max"]
    change = {n: int(wk.loc[n, ys[-1]] - wk.loc[n, ys[-11]]) for n in wk.index}
    grew = max(change, key=lambda n: (change[n], n))
    assert f"{short(grew)} added {change[grew]} working satellites in ten years, to {int(wk.loc[grew, ys[-1]]):,}" in words(text)


# ------------------------------------------------------------------------------------------------- failing closed
def test_each_page_fails_closed_without_its_dataset(agg):
    from app.core import explore_panels as p, explore_ui as ui
    for view, fn in (("orbits", p.draw_orbits), ("junk", p.draw_junk), ("constellations", p.draw_constellations),
                     ("systems", p.draw_systems)):
        assert ui.OVER_TIME[view] is fn
        assert fn(dict(agg, history_yearly=None, fleet_yearly=None)) == ""
    assert ui.OVER_TIME["reentries"] is p.draw_reentries and p.draw_reentries(None) == "" and p.draw_reentries({"by_year": {1}}) == ""
    assert p.now_caveat(dict(agg, history_yearly=None), "junk") == ""


def test_fleet_names_from_the_data_are_escaped(agg):
    from app.core.explore_panels import draw_constellations
    fy = agg["fleet_yearly"]
    cells = {(k, "<b>Star</b>" if n == "Starlink" else n): v for (k, n), v in fy["cells"].items()}
    text = draw_constellations(dict(agg, fleet_yearly=dict(fy, cells=cells)))
    assert "<b>Star</b>" not in text and "&lt;b&gt;Star&lt;/b&gt;" in text


# ------------------------------------------------------------------------------------------------- over HTTP
@pytest.mark.parametrize("view", ["orbits", "junk", "reentries", "constellations", "systems"])
def test_each_fragment_has_its_over_time_tab_and_chart(client, view):
    page = client.get(f"/explore/fragment/{view}" + ("/overview" if view == "reentries" else "")).get_data(as_text=True)
    assert f'id="tab-{view}-over"' in page and f'id="pane-{view}-over"' in page
    over = page[page.index(f'id="pane-{view}-over"'):]
    assert 'class="x-pn-chart" data-pn="' in over and 'class="x-pn-svg"' in over and "How this is counted" in over
    for spec in payloads(over.replace('class="x-pn-chart" data-pn=', 'data-pn=')):
        assert spec["years"][0] >= 1957 and all(len(s["v"]) == len(spec["years"]) for p in spec["panels"] for s in p["series"])
