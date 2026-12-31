"""The Explore pages' Over time tab (D-109; app/core/explore_over_time.py) on the sample's history_yearly dataset.

Expected values are worked out here with plain pandas over tests/app_data/history_yearly.json.gz, never with the
module's helpers: the yearly series per owner, the "All others" remainder, the totals, the peak, the six owners named
(the rule written out again), the part-year label, the findings and the figures row. Then the pane's HTML (the key,
the payload the browser draws from, the credit, escaping), failing closed without the dataset, and the component's
reuse by another page.
"""
import gzip
import html
import json
import re

import pandas as pd
import pytest

from _support import APP_DATA_DIR

IN_ORBIT = ("in_orbit_end_of_year", ("payload_working", "payload_inactive"))
LAUNCHED = ("entered_orbit", ("payload",))


@pytest.fixture(scope="module")
def doc():
    return json.loads(gzip.decompress((APP_DATA_DIR / "history_yearly.json.gz").read_bytes()))


@pytest.fixture(scope="module")
def frame(doc):
    return pd.DataFrame(doc["records"])


@pytest.fixture(scope="module")
def built(doc):
    from app.core import explore_over_time as ot
    return ot.build(ot.index(doc), ot.COUNTRIES)


def years_of(frame):
    return list(range(1957, int(frame["year"].max()) + 1))


def wide(frame, measure, breakdown="owner_state"):
    """owner x year table of one measure (pandas pivot; missing records are 0)."""
    name, kinds = measure
    rows = frame[(frame.measure == name) & (frame.breakdown == breakdown) & frame.object_kind.isin(kinds)]
    return rows.pivot_table(index="group_name", columns="year", values="object_count", aggfunc="sum", fill_value=0) \
        .reindex(columns=years_of(frame), fill_value=0)


def totals(frame, measure):
    name, kinds = measure
    rows = frame[(frame.measure == name) & (frame.breakdown == "all") & frame.object_kind.isin(kinds)]
    return rows.groupby("year").object_count.sum().reindex(years_of(frame), fill_value=0)


def expected_groups(table, k=6):
    """The rule, written out: owners first or second at any decade end (1960, 1970, ... and the latest year), then the
    largest in the latest year, k in all (six unless the page names more), ordered by the latest year (ties by name)."""
    last = table.columns[-1]
    ends = [y for y in table.columns if y >= 1960 and y % 10 == 0] + ([last] if last % 10 else [])
    leaders = set()
    for y in ends:
        col = table[y][table[y] > 0]
        leaders |= set(sorted(col.index, key=lambda g: (-col[g], g))[:2])
    order = sorted(table.index, key=lambda g: (-table.loc[g, last], g))
    chosen = [g for g in order if g in leaders][:k]
    chosen += [g for g in order if g not in chosen and table.loc[g, last] > 0][:k - len(chosen)]
    return sorted(chosen, key=lambda g: (-table.loc[g, last], g))


def test_the_six_owners_follow_the_rule(frame, built):
    table = wide(frame, IN_ORBIT)
    assert built["groups"] == expected_groups(table)
    # the sample's: the USSR is kept under its own name, owner at launch (D-109)
    assert "USSR" in built["groups"] and "Russian Federation" in built["groups"]
    assert built["labels"][built["groups"].index("Russian Federation")] == "Russia"


@pytest.mark.parametrize("j, measure", [(0, IN_ORBIT), (1, LAUNCHED)])
def test_series_totals_and_others_per_year(frame, built, j, measure):
    table, total = wide(frame, measure), totals(frame, measure)
    m = built["measures"][j]
    for k, g in enumerate(built["groups"]):
        assert m["series"][k] == [int(v) for v in table.loc[g]], g
    assert m["total"] == [int(v) for v in total]
    named = table.loc[built["groups"]].sum()
    assert m["others"] and m["series"][-1] == [int(v) for v in (total - named).clip(lower=0)]
    # every year from 1957 is a point of its own (no smoothing, no decades): one value per year
    assert len(m["total"]) == len(years_of(frame)) and m["i0"] == 0
    peak_year = int(total[total == total.max()].index.max())
    assert m["peak"] == {"year": peak_year, "count": int(total.max())}
    assert m["latest"] == {"year": years_of(frame)[-1], "count": int(total.iloc[-1])}


def test_the_latest_year_is_a_part_year_from_the_data_s_own_date(doc, built):
    from app.core import explore_over_time as ot
    stamp = pd.Timestamp(doc["generated_at"])
    assert built["part"] == f"(to {stamp.day} {stamp.strftime('%b')})" == "(to 21 Dec)"
    later = dict(doc, generated_at="2027-01-03T06:00:00")   # published after its last year: that year is complete
    assert ot.part_year(ot.index(later)) == ""
    assert ot.part_year(ot.index(dict(doc, generated_at="not a date"))) == ""


def runs(table):
    """[(owner, first, last)] of the owner with the most each year (pandas idxmax over the years with any count)."""
    out = []
    for y in table.columns:
        col = table[y]
        if col.max() <= 0:
            continue
        top = sorted(col[col == col.max()].index)[0]
        if out and out[-1][0] == top:
            out[-1] = (top, out[-1][1], y)
        else:
            out.append((top, y, y))
    return out


def test_findings_are_computed_from_the_data(frame, built):
    up, launched = built["measures"]
    leader, since, _ = runs(wide(frame, IN_ORBIT))[-1]
    prev, a, b = runs(wide(frame, IN_ORBIT))[-2]
    assert (leader, prev) == ("United States", "USSR")
    assert up["title"] == f"The United States has had the most satellites in orbit since {since}; the USSR had the most from {a} to {b}"
    leader, since, _ = runs(wide(frame, LAUNCHED))[-1]
    prev, a, b = runs(wide(frame, LAUNCHED))[-2]
    assert (leader, prev) == ("United States", "Russian Federation")
    assert launched["title"] == (f"The United States has launched the most satellites every year since {since}; "
                                 f"Russia launched the most {'in ' + str(a) if a == b else f'from {a} to {b}'}")
    # small charts: who peaked before the latest year (the sample: only the USSR), and the biggest single year
    table = wide(frame, IN_ORBIT).loc[built["groups"]]
    peaked = [g for g in built["groups"] if table.loc[g].max() > table.loc[g].iloc[-1]]
    assert peaked == ["USSR"]
    ussr = table.loc["USSR"]
    assert up["grow_title"] == (f"The USSR peaked at {int(ussr.max()):,} in {int(ussr.idxmax())}; "
                                "the other five have more in orbit now than ever")
    lt = wide(frame, LAUNCHED)
    who = lt.max(axis=1).idxmax()
    assert who == "United States"
    assert launched["grow_title"] == (f"The {who} launched {int(lt.loc[who].max()):,} satellites in {int(lt.loc[who].idxmax())}, "
                                      "the most by any owner in one year")


def test_figures_row(frame, built):
    from app.core import explore_over_time as ot
    head = ot._countries_figures(built, ot.COUNTRIES)
    up, la = wide(frame, IN_ORBIT), wide(frame, LAUNCHED)
    ever = set(la.index[la.sum(axis=1) > 0]) | set(up.index[up.sum(axis=1) > 0])
    now = up.index[up.iloc[:, -1] > 0]
    nums = re.findall(r"<b>([\d,]+)</b>", head)
    assert nums[:2] == [f"{len(ever):,}", f"{len(now):,}"]
    # the owner whose share fell most from everything ever launched to what is in orbit now
    share_ever = la.sum(axis=1) / totals(frame, LAUNCHED).sum()
    share_now = up.iloc[:, -1].reindex(share_ever.index, fill_value=0) / totals(frame, IN_ORBIT).iloc[-1]
    drop = (share_ever - share_now).idxmax()
    assert drop == "USSR"
    assert f"but <b>{round(100 * share_now[drop])}%</b> of those in orbit now." in head
    assert head.count("The USSR accounts for") == 1


def test_the_pane_s_key_payload_and_credit(doc, built):
    from app.core import explore_over_time as ot
    pane = ot.render(ot.COUNTRIES, built, ot.index(doc))
    payload = json.loads(html.unescape(re.search(r'data-ot="([^"]+)"', pane).group(1)))
    assert payload["years"] == built["years"] and payload["part"] == "(to 21 Dec)"
    assert payload["labels"] == built["labels"] + ["All others"]
    assert [m["key"] for m in payload["measures"]] == ["up", "launched"]
    assert payload["measures"][0]["series"] == built["measures"][0]["series"]
    # the key: name, count and share in the latest year, for every group and All others
    up = built["measures"][0]
    key = re.search(r'<div class="ot-key" data-m="up">(.*?)</div>', pane).group(1)
    tot = up["total"][-1]
    for label, row in zip(built["labels"] + ["All others"], up["series"]):
        assert f"{html.escape(label)} <b>{row[-1]:,}</b> {round(100 * row[-1] / tot)}%" in key, label
    # one chip per measure, the first pressed; the second measure's pieces start hidden
    assert re.findall(r'<button type="button" class="ot-chip" data-m="(\w+)"[^>]*aria-pressed="(\w+)">', pane) == [("up", "true"), ("launched", "false")]
    assert '<div class="ot-key" data-m="launched" hidden>' in pane and '<div class="ot-sm" data-m="launched" hidden>' in pane
    assert pane.count('class="ot-box"') == 12   # six small charts per measure
    # GCAT is credited (CC BY); the CelesTrak line is for constellation names, which this page does not show
    assert "Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0" in pane and "CelesTrak" not in pane
    assert "Published 21 December 2026" in pane


def test_names_from_the_data_are_escaped(doc):
    from app.core import explore_over_time as ot
    evil = '<img src=x onerror="alert(1)">'
    records = [dict(r, group_name=evil) if r["group_name"] == "Japan" else r for r in doc["records"]]
    pane = ot.render(ot.COUNTRIES, ot.build(ot.index(dict(doc, records=records)), ot.COUNTRIES))
    assert evil not in pane and html.escape(evil) in pane


def test_without_the_dataset_there_is_no_over_time_tab(doc):
    from app.core import explore_over_time as ot, explore_ui as ui
    assert ui.OVER_TIME["countries"] is ot.draw_countries
    assert ot.index(None) is None and ot.index({"dataset": "history_summary", "records": []}) is None
    assert ot.index(dict(doc, records=[])) is None
    assert ot.draw_countries({}) == "" and ot.draw_countries({"history_yearly": None}) == ""
    broken = {"history_yearly": {"cells": {}, "years": "nope"}}
    assert ot.draw_countries(broken) == ""   # a fault leaves the page without the tab, never a broken page
    page = ui.page("countries", {}, "C", "C", "F", "", "<p>now</p>")
    assert "Over time" not in page and "<button" not in page


def test_draw_explore_reads_the_dataset_and_fails_closed(doc):
    from app.core.state import draw_explore
    objects = json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))["records"]
    details = json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))["records"]
    with_it = draw_explore(objects, details, None, {"history_yearly": doc, "history_summary": None})
    assert 'id="tab-countries-over"' in with_it["countries"] and 'class="x-ot"' in with_it["countries"]
    without = draw_explore(objects, details, None, None)
    assert 'id="tab-countries-over"' not in without["countries"] and 'class="x-ot"' not in without["countries"]
    # Space junk's tab is drawn from the same dataset (app/core/explore_panels.py); without it, Now is a label there
    assert "tab-junk-over" in with_it["junk"] and "tab-junk-over" not in without["junk"]


def test_another_page_reuses_the_component_with_a_spec(doc, frame):
    """A later page (Orbits, Missions, ...) is a PageSpec: a breakdown and its measures. Here the orbit classes."""
    from app.core import explore_over_time as ot
    spec = ot.PageSpec(view="orbits", breakdown="orbit_class", measures=(ot.SATELLITES_IN_ORBIT,))
    got = ot.build(ot.index(doc), spec)
    table = wide(frame, IN_ORBIT, "orbit_class")
    assert got["groups"] == expected_groups(table)
    assert got["measures"][0]["series"][0] == [int(v) for v in table.loc[got["groups"][0]]]
    pane = ot.render(spec, got)
    assert 'id="ot-orbits"' in pane and 'class="ot-chip"' not in pane   # one measure: no lone chip


def test_the_figures_row_uses_line_icons_not_rings(built):
    """Owner: no ring or circle designs. The figures row marks "since 1957" and "now" with the Explore line icons (a
    globe, a satellite), and the component's stylesheet draws no circles."""
    from _support import REPO_ROOT
    from app.core import explore_over_time as ot
    head = ot._countries_figures(built, ot.COUNTRIES)
    icons = re.findall(r'<svg class="ico ot-fico ot-(past|now)" viewBox="0 0 24 24" aria-hidden="true">(.*?)</svg>', head)
    assert [(tone, body) for tone, body in icons] == [("past", ot.ICON["globe"]), ("now", ot.ICON["satellite"])]
    assert "<i " not in head
    css = (REPO_ROOT / "assets" / "08_explore_over_time.css").read_text(encoding="utf-8")
    assert "50%" not in css and "border-radius: 999" not in css.replace("var(--st-r-pill)", "")


# ---------------------------------------------------------------------------------------------------------- Missions
# Satellites by purpose group (D-088's nine purposes). Missions names eight (owner, 22 Dec 2026: Weather and Human
# spaceflight are of key interest); the purpose "Other" is never named: it is in All others.
PURPOSE = "purpose_group"


@pytest.fixture(scope="module")
def missions(doc):
    from app.core import explore_over_time as ot
    return ot.build(ot.index(doc), ot.MISSIONS)


def purposes(frame, measure):
    return wide(frame, measure, PURPOSE).drop(index="Other", errors="ignore")


def test_missions_name_eight_purposes_by_the_rule_and_never_other(frame, missions):
    table = purposes(frame, IN_ORBIT)
    assert "Other" in set(frame[frame.breakdown == PURPOSE].group_name)   # the sample has the catch-all group
    assert missions["groups"] == expected_groups(table, 8)
    assert missions["groups"] == ["Communications", "Earth observation", "Technology", "Defence", "Navigation", "Science",
                                  "Weather", "Human spaceflight"]
    assert missions["labels"] == missions["groups"]
    for m in missions["measures"]:
        assert "Other" not in m["all_groups"]


@pytest.mark.parametrize("j, measure", [(0, IN_ORBIT), (1, LAUNCHED)])
def test_missions_series_totals_and_others(frame, missions, j, measure):
    table, total = wide(frame, measure, PURPOSE), totals(frame, measure)
    m = missions["measures"][j]
    for k, g in enumerate(missions["groups"]):
        assert m["series"][k] == [int(v) for v in table.loc[g]], g
    assert m["total"] == [int(v) for v in total]
    # All others: the total minus the eight named, so it holds Other and any payload with no mission category
    rest = total - table.loc[missions["groups"]].sum()
    assert m["others"] and m["series"][-1] == [int(v) for v in rest.clip(lower=0)]
    assert [g for g in table.index if g not in missions["groups"]] == ["Other"]
    assert (rest >= table.loc["Other"]).all()
    # Human spaceflight, the smallest (about ten in orbit), is still a series of its own with its real figures
    hs = missions["groups"].index("Human spaceflight")
    assert m["series"][hs] == [int(v) for v in table.loc["Human spaceflight"]] and max(m["series"][hs]) > 0


def test_missions_findings_are_computed_from_the_data(frame, missions):
    up, launched = missions["measures"]
    r = runs(purposes(frame, IN_ORBIT))
    (prev, a, b), (leader, since, _) = r[-2], r[-1]
    assert (leader, prev) == ("Communications", "Science")
    assert up["title"] == (f"Communications satellites have been the largest group in orbit since {since}; "
                           f"science satellites were the largest from {a} to {b}")
    r = runs(purposes(frame, LAUNCHED))
    (prev, a, b), (leader, since, _) = r[-2], r[-1]
    assert (leader, prev) == ("Communications", "Earth observation")
    span = f"in {a}" if a == b else f"from {a} to {b}"
    assert launched["title"] == (f"Communications satellites have been the largest group launched every year since {since}; "
                                 f"Earth observation satellites were the largest {span}")
    # small charts: in the sample only Human spaceflight had more in orbit before the latest year
    table = purposes(frame, IN_ORBIT).loc[missions["groups"]]
    peaked = [g for g in missions["groups"] if table.loc[g].max() > table.loc[g].iloc[-1]]
    assert peaked == ["Human spaceflight"]
    hs = table.loc["Human spaceflight"]
    assert up["grow_title"] == (f"Crewed spacecraft and space stations peaked at {int(hs.max()):,} in {int(hs.idxmax())}; "
                                "the other seven have more in orbit now than ever")
    lt = purposes(frame, LAUNCHED)
    who = lt.max(axis=1).idxmax()
    assert launched["grow_title"] == (f"{who} satellites had the biggest year of any purpose in {int(lt.loc[who].idxmax())}: "
                                      f"{int(lt.loc[who].max()):,} launched")


def test_missions_figures_row(frame, missions):
    from app.core import explore_over_time as ot
    head = ot._missions_figures(missions, ot.MISSIONS)
    ever_all, now_all = int(totals(frame, LAUNCHED).sum()), int(totals(frame, IN_ORBIT).iloc[-1])
    assert re.findall(r"<b>([\d,]+)</b>", head)[:2] == [f"{ever_all:,}", f"{now_all:,}"]
    assert "satellites launched since 1957" in head and "in orbit now, working or not" in head
    # the purpose whose share of the satellites in orbit rose most over ten years: one set of satellites at two dates
    up, year = purposes(frame, IN_ORBIT), years_of(frame)[-1] - 10
    then, now = up[year] / int(totals(frame, IN_ORBIT)[year]), up.iloc[:, -1] / now_all
    top = (now - then).idxmax()
    assert top == "Communications"
    assert head.endswith(f"<p>Communications satellites are <b>{round(100 * now[top])}%</b> of those in orbit now, up from "
                         f"<b>{round(100 * then[top])}%</b> at the end of {year}.</p></div>")
    icons = re.findall(r'class="ico ot-fico ot-(past|now)"', head)
    assert icons == ["past", "now"] and "<i " not in head


def test_missions_pane_key_icons_method_and_credit(doc, frame, missions):
    from app.core import explore_over_time as ot
    pane = ot.render(ot.MISSIONS, missions, ot.index(doc))
    assert 'id="ot-missions"' in pane and 'id="ot-missions-up"' in pane and 'id="ot-missions-launched"' in pane
    up = missions["measures"][0]
    key = re.search(r'<div class="ot-key" data-m="up">(.*?)</div>', pane).group(1)
    tot = up["total"][-1]
    for label, row in zip(missions["labels"] + ["All others"], up["series"]):
        x = row[-1] / tot
        entry = f"{label} <b>{row[-1]:,}</b> {'<1' if 0 < x < 0.005 else round(100 * x)}%"
        assert (entry in key) == (row[-1] > 0), label   # only what the latest year has: All others (0) is left out
    assert "All others" not in key and " <b>0</b> 0%" not in pane
    # every named purpose has its line icon in the key and on its small chart; All others keeps the swatch
    assert key.count('class="ico ot-ico') == 8 and '<i class="ot-sw ot-co">' not in key
    assert pane.count('class="ot-box"') == 16 and pane.count("<strong><svg") == 16
    # the seventh and eighth purposes take the two extra categorical colours
    assert 'class="ico ot-ico ot-c7"' in key and 'class="ico ot-ico ot-c8"' in key
    # the method names the folded purposes from the data, and says why Other is not named
    method = re.search(r'<details class="how"><summary>How this is counted</summary><p>(.*?)</p>', pane).group(1)
    assert "The eight purposes named" in method and "All others holds payloads GCAT files under" in method
    assert "SatTrack's group Other, kept out of the names" in method
    assert "Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0" in pane and "CelesTrak" not in pane
    assert ">Other<" not in pane and "Other <b>" not in pane


KINDS = {"Business (commercial)": "Commercial operators", "Civil": "Civil operators", "Defense": "Defence operators",
         "Amateur/academic/non-profit": "Academic and non-profit"}


@pytest.mark.parametrize("j, measure", [(0, IN_ORBIT), (1, LAUNCHED)])
def test_operator_types_over_time_match_the_data(doc, frame, j, measure):
    """The second set of charts (owner, 26 Dec 2026): the same satellites by GCAT's ownership class."""
    from app.core import explore_over_time as ot
    built = ot.build(ot.index(doc), ot.OPERATOR_KINDS)
    table, total = wide(frame, measure, "ownership_class"), totals(frame, measure)
    assert sorted(built["groups"]) == sorted(KINDS) and built["labels"] == [KINDS[g] for g in built["groups"]]
    m = built["measures"][j]
    for k, g in enumerate(built["groups"]):
        assert m["series"][k] == [int(v) for v in table.loc[g]], g
    assert m["total"] == [int(v) for v in total]
    rest = (total - table.loc[built["groups"]].sum()).clip(lower=0)
    assert (m["series"][-1] == [int(v) for v in rest]) if m["others"] else not rest.any()
    leader, since, _ = runs(table)[-1]
    assert leader == "Business (commercial)" and m["title"].startswith("Commercial operators have ") and f"since {since}" in m["title"]


def test_missions_switch_shows_one_set_of_charts_and_colours_never_clash(doc):
    from app.core import explore_over_time as ot
    html = ot.draw_missions({"history_yearly": ot.index(doc)})
    assert re.findall(r'data-by="([\w-]+)" data-breakdown="(\w+)" aria-controls="[\w-]+" aria-pressed="(\w+)">([^<]+)<', html) == [
        ("ot-missions", "purpose_group", "true", "By mission"), ("ot-operators", "ownership_class", "false", "By operator type")]
    assert re.search(r'id="ot-operators"[^>]*? hidden data-ot', html) and not re.search(r'id="ot-missions"[^>]*? hidden data-ot', html)
    # no mission uses the categories nearest the operator kinds' blue, orange and yellow (--com, --def, --aca)
    assert len(set(ot.MISSIONS.colours.values())) == 8 and not set(ot.MISSIONS.colours.values()) & {f"var(--st-cat-{k})" for k in (1, 2, 3)}


def test_missions_over_time_is_registered_and_fails_closed(doc):
    from app.core import explore_over_time as ot, explore_ui as ui
    assert ui.OVER_TIME["missions"] is ot.draw_missions
    assert ot.draw_missions({}) == "" and ot.draw_missions({"history_yearly": {"cells": {}, "years": "nope"}}) == ""
    assert 'id="ot-missions"' in ot.draw_missions({"history_yearly": ot.index(doc)})


def test_draw_explore_gives_missions_its_over_time_tab(doc):
    from app.core.state import draw_explore
    objects = json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))["records"]
    details = json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))["records"]
    with_it = draw_explore(objects, details, None, {"history_yearly": doc, "history_summary": None})
    assert 'id="tab-missions-over"' in with_it["missions"] and 'id="ot-missions"' in with_it["missions"]
    without = draw_explore(objects, details, None, None)
    assert 'id="tab-missions-over"' not in without["missions"]


def test_a_folded_group_is_never_named_or_a_leader(doc):
    """PageSpec.fold, generic: folding a group that would be named moves it into All others and out of the findings."""
    from app.core import explore_over_time as ot
    spec = ot.PageSpec(view="t", breakdown=PURPOSE, measures=(ot.MISSION_SATELLITES_IN_ORBIT,), fold=frozenset({"Communications"}))
    got = ot.build(ot.index(doc), spec)
    assert "Communications" not in got["groups"] and "Communications" not in got["measures"][0]["title"]
    assert len(got["groups"]) == 6 and got["measures"][0]["others"]


def test_the_group_count_is_per_page(doc, frame):
    """PageSpec.groups: Countries keeps six; a page may name up to eight (one per categorical colour)."""
    from app.core import explore_over_time as ot
    assert ot.COUNTRIES.groups == 6 and ot.MISSIONS.groups == 8
    for k in (6, 8):
        spec = ot.PageSpec(view="t", breakdown="owner_state", measures=(ot.SATELLITES_IN_ORBIT,), groups=k)
        got = ot.build(ot.index(doc), spec)
        assert got["groups"] == expected_groups(wide(frame, IN_ORBIT), k)


def test_the_stylesheet_colours_eight_groups():
    from _support import REPO_ROOT
    css = (REPO_ROOT / "assets" / "08_explore_over_time.css").read_text(encoding="utf-8")
    for k in range(1, 9):
        assert f"--ot-c{k}: var(--st-cat-{k})" in css and f".x-frame .x-ot-c{k} {{ --c: var(--ot-c{k}); }}" in css


def test_a_group_with_nothing_in_the_latest_year_leaves_the_key_but_keeps_its_band_and_small_chart(frame, built):
    """Owner, 22 Dec 2026 ("should only show actual data"): the USSR launched nothing in the latest year, so the
    Launched key has no "USSR 0 0%"; its yearly series (the band and the hover card's earlier years) and its small chart
    stay, as real history."""
    from app.core import explore_over_time as ot
    lt = wide(frame, LAUNCHED)
    assert int(lt.loc["USSR"].iloc[-1]) == 0 and int(lt.loc["USSR"].max()) > 0
    pane = ot.render(ot.COUNTRIES, built)
    key = re.search(r'<div class="ot-key" data-m="launched" hidden>(.*?)</div>', pane).group(1)
    assert "USSR" not in key and "<b>0</b>" not in key and key.count("<span>") == 6
    i = built["groups"].index("USSR")
    assert built["measures"][1]["series"][i] == [int(v) for v in lt.loc["USSR"]]
    small = re.search(r'<div class="ot-sm" data-m="launched" hidden>(.*?)</div></section>', pane).group(1)
    assert "<strong>USSR</strong>" in small and small.count('class="ot-box"') == 6
    # the In orbit key, where every group has satellites now, is unchanged: all six and All others
    assert re.search(r'<div class="ot-key" data-m="up">(.*?)</div>', pane).group(1).count("<span>") == 7


# ---------------------------------------------------------------------------------------------------- Launches
# By country launched from (stacked shares) and By rocket (the owner's pick B, 22 Dec 2026: a row per yearly leader,
# then Other rockets).
LAUNCHES = ("orbital_launches", ("orbital_launch",))
SITE = "launch_site_country"
SHORT = {"Russian Federation": "Russia"}   # the page's short name (explore_ui.OWNER_SHORT), written out here


@pytest.fixture(scope="module")
def launches(doc):
    from app.core import explore_over_time as ot
    return ot.build(ot.index(doc), ot.LAUNCHES)


def test_launches_names_six_countries_launched_from_and_counts_every_year(frame, launches):
    """The country each launch site lies in, with the decade-leader rule; the totals are the dataset's own 'all'
    launches, and All others is the rest."""
    table, total = wide(frame, LAUNCHES, SITE), totals(frame, LAUNCHES)
    assert [m["key"] for m in launches["measures"]] == ["country", "rocket"]
    m = launches["measures"][0]
    assert launches["groups"] == expected_groups(table)
    assert launches["labels"] == [SHORT.get(g, g) for g in launches["groups"]]
    for k, g in enumerate(launches["groups"]):
        assert m["series"][k] == [int(v) for v in table.loc[g]], g
    assert m["total"] == [int(v) for v in total] and m["flow"] is True
    assert m["others"] and m["series"][-1] == [int(v) for v in (total - table.loc[launches["groups"]].sum()).clip(lower=0)]
    peak_year = int(total[total == total.max()].index.max())
    assert m["peak"] == {"year": peak_year, "count": int(total.max())}
    # every launch is counted once: the groups add up to the total in every year of the sample
    assert [int(v) for v in table.sum()] == m["total"]


def test_launches_names_from_the_sample(launches):
    assert {"United States", "China", "Russian Federation", "Kazakhstan"} <= set(launches["groups"])
    assert "Russia" in launches["labels"] and "Russian Federation" not in launches["labels"]


def test_launches_findings_are_computed_from_the_data(frame, launches):
    m = launches["measures"][0]
    span = lambda a, b: f"in {a}" if a == b else f"from {a} to {b}"
    the = lambda g: {"United States": "the United States"}.get(g, SHORT.get(g, g))
    table = wide(frame, LAUNCHES, SITE)
    (leader, since, _), (prev, a, b) = runs(table)[-1], runs(table)[-2]
    assert m["title"] == (f"{the(leader)[:1].upper() + the(leader)[1:]} has hosted the most launches every year since "
                          f"{since}; {the(prev)} hosted the most {span(a, b)}")
    who = table.max(axis=1).idxmax()
    first = the(who)[:1].upper() + the(who)[1:]
    assert m["grow_title"] == (f"{first} hosted {int(table.loc[who].max()):,} launches in "
                               f"{int(table.loc[who].idxmax())}, the most from any country in one year")
    assert m["title"].startswith("The United States has hosted the most launches")   # the sample's story


def test_launches_figures_row(frame, launches):
    from app.core import explore_over_time as ot
    head = ot._launches_figures(launches, ot.LAUNCHES)
    table = wide(frame, LAUNCHES, SITE)
    assert "At sea" not in table.index   # sea sites take their operator's country (D-113)
    last = table.columns[-1]
    ever, now = table.index[table.sum(axis=1) > 0], table.index[table[last] > 0]
    assert re.findall(r"<b>([\d,]+)</b>", head)[:2] == [f"{len(ever):,}", f"{len(now):,}"]
    assert "countries and territories have hosted an orbital launch since 1957" in head
    assert f"hosted one in {last} so far" in head   # the sample's latest year is a part year
    total = totals(frame, LAUNCHES)
    share_ever, share_now = table.sum(axis=1) / total.sum(), table[last] / total.iloc[-1]
    drop = (share_ever - share_now).idxmax()
    assert drop == "Russian Federation"
    assert head.count("Russia hosted <b>") == 1
    assert f"but <b>{round(100 * share_now[drop])}%</b> of those in {last} so far." in head
    icons = re.findall(r'<svg class="ico ot-fico ot-(past|now)" viewBox="0 0 24 24" aria-hidden="true">(.*?)</svg>', head)
    assert icons == [("past", ot.ICON["globe"]), ("now", ot.ICON["rocket"])]


def test_launches_pane_has_two_chips_keys_method_and_credit(doc, launches):
    """Two measures, so the chip row is back: By country launched from (pressed) and By rocket. The stacked chart's
    key lists only groups with launches in the latest year; the payload the browser draws from holds the stacked
    measure only (By rocket is drawn in the HTML)."""
    from app.core import explore_over_time as ot
    pane = ot.render(ot.LAUNCHES, launches, ot.index(doc))
    chips = re.findall(r'<button type="button" class="ot-chip" data-m="(\w+)" id="ot-launches-\w+" aria-pressed="(\w+)">([^<]+)</button>', pane)
    assert chips == [("country", "true", "By country launched from"), ("rocket", "false", "By rocket")]
    assert '<div class="ot-chips" role="group" aria-label="Measure">' in pane
    payload = json.loads(html.unescape(re.search(r'data-ot="([^"]+)"', pane).group(1)))
    m = launches["measures"][0]
    assert [g["key"] for g in payload["measures"]] == ["country"] and payload["measures"][0]["series"] == m["series"]
    key = re.search(r'<div class="ot-key" data-m="country">(.*?)</div>', pane).group(1)
    tot = m["total"][-1]
    for label, row in zip(launches["labels"] + ["All others"], m["series"]):
        assert (f"{html.escape(label)} <b>{row[-1]:,}</b> {ot.share(row[-1], tot)}" in key) == (row[-1] > 0), label
    small = re.search(r'<div class="ot-sm" data-m="country">(.*?)</div></section>', pane).group(1)
    assert all(f"<strong>{html.escape(label)}</strong>" in small for label in launches["labels"])
    assert pane.count('class="ot-box"') == 6
    # the stacked chart and the small charts belong to By country; the rows to By rocket (hidden until chosen)
    assert '<div class="ot-wrap" data-m="country">' in pane and 'class="panel ot-grow" id="ot-launches-grow" data-m="country"' in pane
    assert '<div class="ot-rk" data-m="rocket" role="group" aria-label="By rocket" hidden>' in pane
    assert pane.count('class="ot-key"') == 1 and pane.count('class="ot-sm"') == 1
    how = re.search(r"<details.*?</details>", pane, re.S).group(0)
    assert "launch site lies in today, not the country or company that launched it" in how
    assert "Kazakhstan" in how and "All others" in how and "At sea" not in how
    assert "counts under the country of the organisation that runs the site" in how
    assert "Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0" in pane and "CelesTrak" not in pane
    assert "Published 21 December 2026" in pane


def test_a_page_with_two_measures_keeps_its_chips(built):
    from app.core import explore_over_time as ot
    pane = ot.render(ot.COUNTRIES, built)
    assert pane.count('class="ot-chip"') == 2 and '<div class="ot-chips" role="group" aria-label="Measure">' in pane


def test_launches_registers_and_fails_closed(doc):
    from app.core import explore_over_time as ot, explore_ui as ui
    assert "launches" not in ui.OVER_TIME   # a view of Launches > Every launch since D-143, not a tab of /explore/launches
    assert ot.draw_launches({}) == "" and ot.draw_launches({"history_yearly": None}) == ""
    assert ot.draw_launches({"history_yearly": {"cells": {}, "years": "nope"}}) == ""
    no_launches = [r for r in doc["records"] if r["measure"] != "orbital_launches"]
    assert ot.draw_launches({"history_yearly": ot.index(dict(doc, records=no_launches))}) == ""
    assert 'id="ot-launches"' in ot.draw_launches({"history_yearly": ot.index(doc)})


def test_draw_explore_draws_who_launched_the_most_apart_from_the_launches_page(doc):
    from app.core.state import draw_explore
    objects = json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))["records"]
    details = json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))["records"]
    with_it = draw_explore(objects, details, None, {"history_yearly": doc, "history_summary": None})
    assert 'id="ot-launches" ' in with_it["launches-countries"] and 'class="x-ot"' in with_it["launches-countries"]
    assert "tab-launches-over" not in with_it["launches"] and 'id="ot-launches" ' not in with_it["launches"]
    without = draw_explore(objects, details, None, None)
    assert "launches-countries" not in without and "st-topics" in without["launches"]


# ------------------------------------------------------------------------------------------- Launches: By rocket
# The owner's pick B (22 Dec 2026): one row per rocket that made the most launches in at least one year, ordered by
# the year it first led (most recent at the top), then "Other rockets" with every other launch. Expected values from
# plain pandas over the sample's launch_vehicle_brand records.
BRAND = "launch_vehicle_brand"


def brand_leaders(frame):
    """{year: leader}: the rocket with the most launches each year, ties by name (pandas sort, then the first row)."""
    rows = frame[(frame.measure == "orbital_launches") & (frame.breakdown == BRAND) & (frame.object_count > 0)]
    top = rows.sort_values(["year", "object_count", "group_name"], ascending=[True, False, True]).groupby("year").head(1)
    return dict(zip(top.year.astype(int), top.group_name))


def rocket(launches):
    return next(m for m in launches["measures"] if m["key"] == "rocket")


def test_by_rocket_rows_are_the_years_leaders_in_the_order_they_first_led(frame, launches):
    lead = brand_leaders(frame)
    first = {}
    for year in sorted(lead):
        first.setdefault(lead[year], year)
    expected = sorted(first, key=lambda g: -first[g])
    m = rocket(launches)
    assert m["rows"] is True and m["chip"] == "By rocket"
    assert [r["name"] for r in m["leaders"]] == expected
    # the sample's story: Falcon leads now, the oldest leaders at the foot (no hand list: this is what the data says)
    assert expected[0] == "Falcon" and expected[-2:] == ["Jupiter", "Sputnik"] and "Soyuz" in expected
    table = wide(frame, LAUNCHES, BRAND)
    for r in m["leaders"]:
        g = r["name"]
        assert r["series"] == [int(v) for v in table.loc[g]], g
        assert r["count"] == int(table.loc[g].sum())
        assert r["led_years"] == sum(1 for y in lead if lead[y] == g)
        assert r["first"] == first[g]
        assert [y for y, on in zip(years_of(frame), r["led"]) if on] == sorted(y for y in lead if lead[y] == g)


def test_other_rockets_is_the_total_minus_the_leaders(frame, launches):
    m = rocket(launches)
    table, total = wide(frame, LAUNCHES, BRAND), totals(frame, LAUNCHES)
    leaders = sorted(set(brand_leaders(frame).values()))
    rest = table.drop(index=leaders)
    o = m["others_row"]
    assert o["series"] == [int(v) for v in (total - table.loc[leaders].sum())]
    assert o["count"] == int(total.sum() - table.loc[leaders].sum().sum())
    assert o["rockets"] == [int(v) for v in (rest > 0).sum()]
    assert o["rockets_ever"] == int((rest.sum(axis=1) > 0).sum())
    # the rows add up to every launch, every year
    sums = [sum(r["series"][i] for r in m["leaders"]) + o["series"][i] for i in range(len(total))]
    assert sums == [int(v) for v in total] == m["total"]
    assert m["scale"] == max(int(table.loc[leaders].max().max()), max(o["series"]))


def test_by_rocket_title_is_worked_out_from_the_data(frame, launches):
    lead = brand_leaders(frame)
    counts = pd.Series(lead).value_counts()
    best = sorted(counts.index, key=lambda g: (-counts[g], g))[0]
    last = max(lead)
    now = lead[last]
    since = last
    while since - 1 in lead and lead[since - 1] == now:
        since -= 1
    assert rocket(launches)["title"] == (f"{best} made the most launches in {counts[best]} years, more than any other rocket; "
                                         f"{now} has made the most every year since {since}")
    assert (best, now) == ("Soyuz", "Falcon")   # the sample's story


def test_by_rocket_rows_html_labels_tooltips_and_order(doc, frame, launches):
    from app.core import explore_over_time as ot
    pane = ot.render(ot.LAUNCHES, launches, ot.index(doc))
    rk = re.search(r'<div class="ot-rk" data-m="rocket"[^>]*>(.*?)</div><div class="ot-key"', pane, re.S).group(1)
    table, total = wide(frame, LAUNCHES, BRAND), totals(frame, LAUNCHES)
    lead = brand_leaders(frame)
    m = rocket(launches)
    names = re.findall(r'<div class="ot-rr" data-r="([^"]+)">', rk)
    assert names == [r["name"] for r in m["leaders"]] + ["Other rockets"]
    labels = re.findall(r'<div class="ot-rl"><b>([^<]+)</b> <span>([^<]+)</span></div>', rk)
    for (name, sub), r in zip(labels, m["leaders"]):
        g = r["name"]
        assert (name, sub) == (g, f"{int(table.loc[g].sum()):,} launches, led {sum(1 for y in lead if lead[y] == g)} yr")
    leaders = sorted(set(lead.values()))
    rest = table.drop(index=leaders)
    other_total = int(total.sum() - table.loc[leaders].sum().sum())
    assert labels[-1] == ("Other rockets", f"{other_total:,} launches by {int((rest.sum(axis=1) > 0).sum())} rockets")
    # a cell per year with a value, with the shared tooltip and an accessible label
    pct = lambda a, b: "<1%" if 0 < a / b < 0.005 else f"{round(100 * a / b)}%"
    year_label = lambda y: f"{y} (to 21 Dec)" if y == years_of(frame)[-1] else str(y)
    rows = re.split(r'<div class="ot-rr', rk)[1:-1]   # the last is the decade axis
    assert len(rows) == len(names) and all(r.count('<path class="ot-rf"') == 1 for r in rows)   # every row is drawn: one faint shape each
    soyuz = next(r for r in rows if 'data-r="Soyuz"' in r)
    cells = re.findall(r'data-y="(\d+)" tabindex="(-?\d)" role="img" aria-label="([^"]+)" data-tip="([^"]+)"', soyuz)
    assert [int(c[0]) for c in cells] == [int(y) for y in table.columns if table.loc["Soyuz", y] > 0]
    assert [c[1] for c in cells].count("0") == 1 and cells[-1][1] == "0"   # one tab stop per row: its latest year
    for y, _, aria, tip in cells:
        y = int(y)
        v, t = int(table.loc["Soyuz", y]), int(total[y])
        line = f"{v:,} of {t:,} launches ({pct(v, t)})"
        most = lead[y] == "Soyuz"
        assert html.unescape(tip) == f"Soyuz, {year_label(y)}|{line}" + ("|the most that year" if most else ""), y
        assert html.unescape(aria) == f"Soyuz, {year_label(y)}: {line}" + (", the most that year" if most else ""), y
    other = rows[-1]
    cells = re.findall(r'data-y="(\d+)" tabindex="-?\d" role="img" aria-label="([^"]+)" data-tip="([^"]+)"', other)
    for y, aria, tip in cells:
        y = int(y)
        n_launches = int(total[y] - table.loc[leaders, y].sum())
        k = int((rest[y] > 0).sum())
        assert html.unescape(tip) == f"Other rockets, {year_label(y)}|{n_launches:,} launches by {k} other rocket{'' if k == 1 else 's'}"
        assert html.unescape(aria) == f"Other rockets, {year_label(y)}: {n_launches:,} launches by {k} other rocket{'' if k == 1 else 's'}"
    # full colour only in the years a rocket led: one block per led year
    for row, r in zip(rows, m["leaders"]):
        assert row.count("V100Z") == sum(1 for y in lead if lead[y] == r["name"]), r["name"]
    assert "ot-rled" not in other and "ot-co ot-ro" in other
    # the palette tokens' classes in turn (at most eight), and the decade axis
    colours = re.findall(r'<svg class="ot-rs (ot-c\d)', rk)
    assert colours == [f"ot-c{k % 8 + 1}" for k in range(len(m["leaders"]))]
    assert re.findall(r'>(\d{4})</i>', rk) == [str(y) for y in range(1960, years_of(frame)[-1] + 1, 10)]


def test_by_rocket_method_and_caption(doc, frame, launches):
    from app.core import explore_over_time as ot
    pane = ot.render(ot.LAUNCHES, launches, ot.index(doc))
    how = html.unescape(re.search(r"<details.*?</details>", pane, re.S).group(0))
    assert "By rocket counts a launch under its rocket's brand, the family name SatTrack derives from GCAT's vehicle name" in how
    counts = pd.Series(brand_leaders(frame)).value_counts()
    one = [g for g in [r["name"] for r in rocket(launches)["leaders"]] if counts[g] == 1]
    assert f"even one that led for a single year ({' and '.join([', '.join(one[:-1]), one[-1]])} here)" in how
    assert "Other rockets holds every launch by the rockets that never made the most in a year" in how
    assert "each is counted once, in the year it lifted off" in how and "2026 runs to 21 Dec." in how
    cap = re.search(r'<p class="cap ot-cap" data-m="rocket" hidden>(.*?)</p>', pane).group(1)
    assert "square-root scale" in cap and "2026 runs to 21 Dec" in cap and "Other rockets" in cap


def test_by_rocket_escapes_names_and_survives_a_long_name(doc):
    """A 24-character brand with markup in it: escaped in the label, the tooltip and the accessible label; a "|"
    (the tooltip's line break) never splits a name."""
    from app.core import explore_over_time as ot
    worst = "<b>DB-PRECISION|FLIGHTWO"
    assert len(worst) == 24
    records = [dict(r, group_name=worst) if r["breakdown"] == BRAND and r["group_name"] == "Soyuz" else r for r in doc["records"]]
    pane = ot.render(ot.LAUNCHES, ot.build(ot.index(dict(doc, records=records)), ot.LAUNCHES), ot.index(doc))
    assert "<b>DB-" not in pane.replace("<b>&lt;b&gt;DB-", "")
    assert f"<b>{html.escape(worst)}</b>" in pane
    assert html.escape("<b>DB-PRECISION/FLIGHTWO, 1980|") in pane   # "|" in the name turned to "/" in the tip


def test_by_rocket_fails_closed_without_its_breakdown(doc):
    """Without launch_vehicle_brand records the page keeps By country launched from, alone and without chips."""
    from app.core import explore_over_time as ot
    records = [r for r in doc["records"] if r["breakdown"] != BRAND]
    built = ot.build(ot.index(dict(doc, records=records)), ot.LAUNCHES)
    assert [m["key"] for m in built["measures"]] == ["country"]
    pane = ot.render(ot.LAUNCHES, built)
    assert "ot-chip" not in pane and "ot-rk" not in pane and 'class="ot-wrap">' in pane
    assert "By rocket" not in re.search(r"<details.*?</details>", pane, re.S).group(0)
