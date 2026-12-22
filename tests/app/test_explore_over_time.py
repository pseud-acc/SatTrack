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


def expected_groups(table):
    """The rule, written out: owners first or second at any decade end (1960, 1970, ... and the latest year), then the
    largest in the latest year, six in all, ordered by the latest year (ties by name)."""
    last = table.columns[-1]
    ends = [y for y in table.columns if y >= 1960 and y % 10 == 0] + ([last] if last % 10 else [])
    leaders = set()
    for y in ends:
        col = table[y][table[y] > 0]
        leaders |= set(sorted(col.index, key=lambda g: (-col[g], g))[:2])
    order = sorted(table.index, key=lambda g: (-table.loc[g, last], g))
    chosen = [g for g in order if g in leaders][:6]
    chosen += [g for g in order if g not in chosen and table.loc[g, last] > 0][:6 - len(chosen)]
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
    # the other pages have no Over time yet: Now stays a label there
    assert "tab-junk-over" not in with_it["junk"]


def test_another_page_reuses_the_component_with_a_spec(doc, frame):
    """A later page (Orbits, Missions, ...) is a PageSpec: a breakdown and its measures. Here the orbit classes."""
    from app.core import explore_over_time as ot
    spec = ot.PageSpec(view="orbits", breakdown="orbit_class", measures=(ot.SATELLITES_IN_ORBIT,))
    got = ot.build(ot.index(doc), spec)
    table = wide(frame, IN_ORBIT, "orbit_class")
    assert got["groups"] == expected_groups(table)
    assert got["measures"][0]["series"][0] == [int(v) for v in table.loc[got["groups"][0]]]
    pane = ot.render(spec, got)
    assert 'id="ot-orbits"' in pane and pane.count('class="ot-chip"') == 1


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


# ---------------------------------------------------------------------------------------------------- Launches
LAUNCHES = ("orbital_launches", ("orbital_launch",))
SHORT = {"Russian Federation": "Russia"}   # the page's short name (explore_ui.OWNER_SHORT), written out here


@pytest.fixture(scope="module")
def launches(doc):
    from app.core import explore_over_time as ot
    return ot.build(ot.index(doc), ot.LAUNCHES)


def latest_six(table):
    """By rocket (owner, 22 Dec 2026): today's six largest, no decade-leader exception."""
    last = table.columns[-1]
    return sorted((g for g in table.index if table.loc[g, last] > 0), key=lambda g: (-table.loc[g, last], g))[:6]


@pytest.mark.parametrize("j, breakdown", [(0, "launch_site_country"), (1, "launch_vehicle_brand")])
def test_launches_each_chip_names_its_own_six_and_counts_every_year(frame, launches, j, breakdown):
    """Each chip splits by its own breakdown (country launched from; rocket), so each picks its own six: by country
    with the decade-leader rule, by rocket today's six largest; the totals are the dataset's own 'all' launches, and
    All others is the rest."""
    table, total = wide(frame, LAUNCHES, breakdown), totals(frame, LAUNCHES)
    m = launches["measures"][j]
    assert m["groups"] == (expected_groups(table) if j == 0 else latest_six(table))
    assert m["labels"] == [SHORT.get(g, g) for g in m["groups"]]
    for k, g in enumerate(m["groups"]):
        assert m["series"][k] == [int(v) for v in table.loc[g]], g
    assert m["total"] == [int(v) for v in total] and m["flow"] is True
    assert m["others"] and m["series"][-1] == [int(v) for v in (total - table.loc[m["groups"]].sum()).clip(lower=0)]
    peak_year = int(total[total == total.max()].index.max())
    assert m["peak"] == {"year": peak_year, "count": int(total.max())}
    # every launch is counted once: the groups of each breakdown add up to the total in every year of the sample
    assert [int(v) for v in table.sum()] == m["total"]


def test_launches_names_from_the_sample(launches):
    by_country, by_rocket = launches["measures"]
    assert launches["groups"] == by_country["groups"]   # the page's own groups are its first chip's
    assert {"United States", "China", "Russian Federation", "Kazakhstan"} <= set(by_country["groups"])
    assert "Russia" in by_country["labels"] and "Russian Federation" not in by_country["labels"]
    assert {"Falcon", "Chang Zheng", "Soyuz", "Electron"} <= set(by_rocket["groups"])
    assert not {"Kosmos", "Molniya", "Voskhod"} & set(by_rocket["groups"])   # past leaders: in All others, listed
    assert not set(by_country["groups"]) & set(by_rocket["groups"])


def test_launches_findings_are_computed_from_the_data(frame, launches):
    by_country, by_rocket = launches["measures"]
    span = lambda a, b: f"in {a}" if a == b else f"from {a} to {b}"
    the = lambda g: {"United States": "the United States"}.get(g, SHORT.get(g, g))
    table = wide(frame, LAUNCHES, "launch_site_country")
    (leader, since, _), (prev, a, b) = runs(table)[-1], runs(table)[-2]
    assert by_country["title"] == (f"{the(leader)[:1].upper() + the(leader)[1:]} has hosted the most launches every year since "
                                   f"{since}; {the(prev)} hosted the most {span(a, b)}")
    who = table.max(axis=1).idxmax()
    first = the(who)[:1].upper() + the(who)[1:]
    assert by_country["grow_title"] == (f"{first} hosted {int(table.loc[who].max()):,} launches in "
                                        f"{int(table.loc[who].idxmax())}, the most from any country in one year")
    table = wide(frame, LAUNCHES, "launch_vehicle_brand")
    (leader, since, _), (prev, a, b) = runs(table)[-1], runs(table)[-2]
    assert by_rocket["title"] == (f"{leader} rockets have made the most launches every year since {since}; "
                                  f"{prev} rockets made the most {span(a, b)}")
    who = table.max(axis=1).idxmax()
    assert by_rocket["grow_title"] == (f"{who} rockets made {int(table.loc[who].max()):,} launches in "
                                       f"{int(table.loc[who].idxmax())}, the most by any rocket in one year")
    # the sample's story, as the page reads it
    assert by_country["title"].startswith("The United States has hosted the most launches")
    assert by_rocket["title"].startswith("Falcon rockets have made the most launches")


def test_launches_figures_row(frame, launches):
    from app.core import explore_over_time as ot
    head = ot._launches_figures(launches, ot.LAUNCHES)
    table = wide(frame, LAUNCHES, "launch_site_country").drop(index="At sea")   # a place, not a country
    last = table.columns[-1]
    ever, now = table.index[table.sum(axis=1) > 0], table.index[table[last] > 0]
    assert re.findall(r"<b>([\d,]+)</b>", head)[:2] == [f"{len(ever):,}", f"{len(now):,}"]
    assert f"countries and territories have hosted an orbital launch since 1957" in head
    assert f"hosted one in {last} so far" in head   # the sample's latest year is a part year
    total = totals(frame, LAUNCHES)
    share_ever, share_now = table.sum(axis=1) / total.sum(), table[last] / total.iloc[-1]
    drop = (share_ever - share_now).idxmax()
    assert drop == "Russian Federation"
    assert head.count("Russia hosted <b>") == 1
    assert f"but <b>{round(100 * share_now[drop])}%</b> of those in {last} so far." in head
    icons = re.findall(r'<svg class="ico ot-fico ot-(past|now)" viewBox="0 0 24 24" aria-hidden="true">(.*?)</svg>', head)
    assert icons == [("past", ot.ICON["globe"]), ("now", ot.ICON["rocket"])]


def test_launches_pane_chips_keys_payload_method_and_credit(doc, launches):
    from app.core import explore_over_time as ot
    pane = ot.render(ot.LAUNCHES, launches, ot.index(doc))
    assert re.findall(r'<button type="button" class="ot-chip" data-m="(\w+)" id="([\w-]+)" aria-pressed="(\w+)">([^<]+)</button>', pane) == [
        ("country", "ot-launches-country", "true", "By country launched from"), ("rocket", "ot-launches-rocket", "false", "By rocket")]
    payload = json.loads(html.unescape(re.search(r'data-ot="([^"]+)"', pane).group(1)))
    for m, got in zip(launches["measures"], payload["measures"]):
        assert got["labels"] == m["labels"] + ["All others"] and got["series"] == m["series"]
    # each chip's key names its own groups with their latest-year count and share
    for m in launches["measures"]:
        key = re.search(rf'<div class="ot-key" data-m="{m["key"]}"[^>]*>(.*?)</div>', pane).group(1)
        tot = m["total"][-1]
        for label, row in zip(m["labels"] + ["All others"], m["series"]):
            assert f"{html.escape(label)} <b>{row[-1]:,}</b> {ot.share(row[-1], tot)}" in key, label
        small = re.search(rf'<div class="ot-sm" data-m="{m["key"]}"[^>]*>(.*?)</div></div>', pane).group(1)
        assert all(f"<strong>{html.escape(label)}</strong>" in small for label in m["labels"])
    assert pane.count('class="ot-box"') == 12
    how = re.search(r"<details.*?</details>", pane, re.S).group(0)
    assert "launch site lies in today, not the country or company that launched it" in how
    assert "Kazakhstan" in how and "At sea" in how and "All others" in how
    assert "Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0" in pane and "CelesTrak" not in pane
    assert "Published 21 December 2026" in pane


def test_launches_registers_and_fails_closed(doc):
    from app.core import explore_over_time as ot, explore_ui as ui
    assert ui.OVER_TIME["launches"] is ot.draw_launches
    assert ot.draw_launches({}) == "" and ot.draw_launches({"history_yearly": None}) == ""
    assert ot.draw_launches({"history_yearly": {"cells": {}, "years": "nope"}}) == ""
    no_launches = [r for r in doc["records"] if r["measure"] != "orbital_launches"]
    assert ot.draw_launches({"history_yearly": ot.index(dict(doc, records=no_launches))}) == ""
    assert 'id="ot-launches"' in ot.draw_launches({"history_yearly": ot.index(doc)})


def test_draw_explore_gives_launches_its_over_time_tab(doc):
    from app.core.state import draw_explore
    objects = json.loads(gzip.decompress((APP_DATA_DIR / "objects.json.gz").read_bytes()))["records"]
    details = json.loads(gzip.decompress((APP_DATA_DIR / "object_detail.json.gz").read_bytes()))["records"]
    with_it = draw_explore(objects, details, None, {"history_yearly": doc, "history_summary": None})
    assert 'id="tab-launches-over"' in with_it["launches"] and 'id="ot-launches" ' in with_it["launches"] and 'class="x-ot"' in with_it["launches"]
    without = draw_explore(objects, details, None, None)
    assert 'id="tab-launches-over"' not in without["launches"]


def test_a_measure_on_the_page_s_breakdown_shares_its_groups(built):
    """The shared change for Launches (Measure.breakdown) leaves a page whose chips share one breakdown as it was:
    Countries' two chips name the same six, in the same colours, and the payload's labels agree."""
    up, launched = built["measures"]
    assert up["groups"] == launched["groups"] == built["groups"]
    assert up["labels"] == launched["labels"] == built["labels"]


def test_launches_by_rocket_lists_the_past_leaders_inside_all_others(frame, launches):
    """The rockets in All others that once made the most launches in a year, each with its years (runs worked out here
    with pandas), as the note under the key; and per year the year's leader when it is in All others, for the card."""
    m = launches["measures"][1]
    table = wide(frame, LAUNCHES, "launch_vehicle_brand")
    spans = {}
    for g, a, b in runs(table):
        if g not in m["groups"]:
            spans.setdefault(g, []).append(str(a) if a == b else f"{a}–{b}")
    assert {"Kosmos", "Voskhod", "Proton"} <= set(spans)
    items = [f"{g} ({s[0] if len(s) == 1 else ', '.join(s[:-1]) + ' and ' + s[-1]})" for g, s in spans.items()]
    assert m["note"] == (f"All others includes {len(spans)} rockets that once made the most launches in a year: "
                         + ", ".join(items[:-1]) + " and " + items[-1] + ".")
    for i, y in enumerate(table.columns):
        col = table[y]
        top = sorted(col[col == col.max()].index)[0] if col.max() > 0 else None
        assert m["others_top"][i] == ([top, int(col[top])] if top is not None and top not in m["groups"] else None), y
    assert m["others_top"][table.columns.get_loc(1970)] == ["Kosmos", int(table.loc["Kosmos", 1970])]
    # by country, and on Countries, every yearly leader is named: no note, nothing for the card
    assert launches["measures"][0]["note"] == "" and launches["measures"][0]["others_top"] is None


def test_the_leader_title_names_a_past_leader_inside_all_others(doc, frame):
    """The lead finding comes from every rocket, named or not: cut the sample at 1993 and Kosmos, in All others then,
    is still the one that "made the most in 1976"."""
    from app.core import explore_over_time as ot
    cut = dict(doc, records=[r for r in doc["records"] if r["year"] <= 1993])
    m = ot.build(ot.index(cut), ot.LAUNCHES)["measures"][1]
    table = wide(frame[frame.year <= 1993], LAUNCHES, "launch_vehicle_brand")
    (leader, since, _), (prev, a, b) = runs(table)[-1], runs(table)[-2]
    assert prev == "Kosmos" and prev not in m["groups"]
    assert m["title"] == (f"{leader} rockets have made the most launches every year since {since}; "
                          f"{prev} rockets made the most {'in ' + str(a) if a == b else f'from {a} to {b}'}")


def test_launches_pane_shows_the_note_and_the_card_figures(doc, launches):
    from app.core import explore_over_time as ot
    pane = ot.render(ot.LAUNCHES, launches, ot.index(doc))
    note = launches["measures"][1]["note"]
    assert f'<p class="cap ot-cap ot-onote" data-m="rocket" hidden>{html.escape(note)}</p>' in pane
    assert 'ot-onote" data-m="country"' not in pane
    payload = json.loads(html.unescape(re.search(r'data-ot="([^"]+)"', pane).group(1)))
    assert payload["measures"][1]["others_top"] == launches["measures"][1]["others_top"]
    assert payload["measures"][0]["others_top"] is None
    countries = ot.render(ot.COUNTRIES, ot.build(ot.index(doc), ot.COUNTRIES), ot.index(doc))
    assert "ot-onote" not in countries
