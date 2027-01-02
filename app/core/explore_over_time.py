"""The Explore pages' Over time tab (D-109, History mock round 6, the owner's pick of 21 Dec 2026).

One component for every page. A page describes itself with a PageSpec (which breakdown of the history_yearly dataset
it shows, its measures, its words) and registers a draw function in explore_ui.OVER_TIME; this module does the rest:

* index(doc): the history_yearly document (#209; docs/app-data-contract.md) as {(measure, breakdown, group, kind):
  {year: count}}, read once at start-up (app/core/state.py draw_explore puts it in agg["history_yearly"]).
* build(idx, spec): the figures one page shows. For each measure: one series per year for each named group, an
  "All others" series (the dataset's "all" total minus the named groups: an object with no group is in the total but
  in no group), the yearly totals, the peak and the latest year, and the finding sentences, all from the data.
* render(spec, built): the pane's HTML. The drawing (stacked yearly shares, the labelled totals strip, the hover card,
  the small charts) is done in the browser by assets/09_explore_over_time.js from the figures in the pane's data-ot
  attribute, so the SVG text keeps its size on a phone; the titles, captions, key and figures are drawn here.

The round 6 look: every real year is drawn (straight joins, no smoothing, no decade bands), dashed decade lines, the
labels on the right with share and count, the totals strip marking the peak and the latest year, measure chips above
the chart (none when a page has one measure), one hover card per year (pointer, tap, or focus and the arrow keys), and boxed small charts per group. The
latest year is a part year when the data was published during it: it reads "2026 (to 21 Dec)", from the dataset's own
generated_at.

Groups (pick_groups): the six largest (PageSpec.groups: Missions names eight) in the latest year of the page's first measure, except that a group that led
or came second at the end of any decade since 1960 takes the place of the smallest of them; one colour each from the
tokens' categorical palette (--st-cat-1 to 6, and 7 and 8 for a page that names eight), the same group keeping its colour across measures. The rest are "All
others" (--st-cat-other), as are the groups a page folds (PageSpec.fold: a catch-all
such as the purpose "Other", which would read as a twin of All others). A rows measure (Measure.rows: Launches by
rocket) draws instead one row per group that led a year, then one Other row (leader_rows, _rows). Without the dataset, or if it cannot be read, a page has no Over time tab (explore_ui.page).
"""
from __future__ import annotations

import datetime as dt
import html
import json
from dataclasses import dataclass, field
from typing import Callable

from app.core import explore_ui as ui

esc = html.escape
OTHERS = "All others"
FIRST_YEAR = 1957
GROUPS = 6   # the default: one per categorical colour --st-cat-1 to 6 (a page may name up to 8: --st-cat-7, -8)
NUM_WORD = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}


@dataclass(frozen=True)
class Measure:
    """One chip: which records it sums and the words it uses. Templates take {leader} {since} {prev} {span} (the
    lead), {names} {count} (the small charts' peaks), {who} {n} {year} (a flow's record year)."""
    key: str
    chip: str
    measure: str
    kinds: tuple[str, ...]
    unit: str            # "satellites in orbit at the end of the year"
    total: str           # "Total in orbit": the strip's label and the hover card's last row
    flow: bool           # True: counted within each year (launched); False: a level at each year end (in orbit)
    lead: str            # "{leader} has had the most satellites in orbit since {since}"
    lead_prev: str       # "{prev} had the most {span}" (span: "from 1976 to 2006" or "in 1957")
    lead_always: str     # "{leader} has had the most satellites in orbit every year since {since}"
    grow_title: str      # small charts: "{names}; the other {count} ..." (stock; names "the USSR peaked at 1,170 in 1991")
                         #               "{who} launched {n} satellites in {year}, the most by any owner in one year" (flow)
    grow_all_high: str = ""   # stock only: every group is at its highest now
    noun_now: str = "now"     # the strip's latest label for a level ("20,389 now")
    rows: bool = False        # True: one row per yearly leader plus Other rockets (leader_rows), not stacked shares
    breakdown: str = ""       # a rows measure's own breakdown (e.g. "launch_vehicle_brand"); "" means the page's


@dataclass(frozen=True)
class PageSpec:
    view: str
    breakdown: str
    measures: tuple[Measure, ...]
    label: Callable[[str], str] = lambda name: name                       # short name on the chart and key
    sentence_name: Callable[[str, bool], str] = lambda name, start: name   # a name as a sentence uses it
    figures: Callable[[dict, "PageSpec"], str] | None = None              # the pane's figures row
    method: str | Callable[[dict], str] = ""                              # "How this is counted" (or built -> text)
    credit: Callable[[str], bool] = lambda line: True                     # which attribution lines to show
    icons: dict = field(default_factory=dict)                             # group -> 24 px line icon path (optional)
    groups: int = GROUPS            # how many groups the page names (at most 8, one per categorical colour)
    holds: str = "are"              # "Communications satellites are 79%", "Commercial operators have 75%"
    colours: dict = field(default_factory=dict)   # group -> CSS colour, for a group with a colour of its own on the page
    fold: frozenset = frozenset()   # groups never named or counted as leaders: a catch-all such as "Other" (in All others)


# ---------------------------------------------------------------------------------------------------------- data
def index(doc) -> dict | None:
    """The history_yearly document as cells, or None when it is missing, unreadable or empty."""
    if not isinstance(doc, dict) or doc.get("dataset") != "history_yearly" or not isinstance(doc.get("records"), list):
        return None
    cells: dict = {}
    for r in doc["records"]:
        cells.setdefault((r["measure"], r["breakdown"], r["group_name"], r["object_kind"]), {})[int(r["year"])] = int(r["object_count"])
    if not cells:
        return None
    # Year ends stop at the year of the latest launch; an object that comes down in a newer year gives that year a row, with
    # no year end beside it (January 2027: every line fell to 0). Such a year isn't one of the charts' years yet.
    last = max((y for (measure, *_), got in cells.items() if measure == "in_orbit_end_of_year" for y in got),
               default=max(y for got in cells.values() for y in got))
    as_of = None
    try:
        as_of = dt.datetime.fromisoformat(str(doc.get("generated_at"))[:19]).date()
    except ValueError:
        pass
    return {"cells": cells, "years": list(range(FIRST_YEAR, last + 1)), "as_of": as_of,
            "attribution": [line for line in doc.get("attribution") or [] if isinstance(line, str)]}


def part_year(idx: dict) -> str:
    """'(to 21 Dec)' when the data was published during its latest year, else ''."""
    as_of, last = idx.get("as_of"), idx["years"][-1]
    return f"(to {as_of.day} {as_of.strftime('%b')})" if as_of and as_of.year == last else ""


def series(idx: dict, m: Measure, breakdown: str) -> tuple[dict[str, list[int]], list[int]]:
    """({group: [count per year]}, [total per year]) for one measure: the groups of the breakdown and the dataset's
    own total (breakdown 'all'). A missing record is 0 (the dataset leaves zero counts out)."""
    years, cells = idx["years"], idx["cells"]
    groups: dict[str, list[int]] = {}
    for (meas, b, g, k), got in cells.items():
        if meas == m.measure and b == breakdown and k in m.kinds:
            row = groups.setdefault(g, [0] * len(years))
            for i, y in enumerate(years):
                row[i] += got.get(y, 0)
    total = [sum(cells.get((m.measure, "all", "all", k), {}).get(y, 0) for k in m.kinds) for y in years]
    return groups, total


def decade_ends(years: list[int]) -> list[int]:
    return [y for y in range(1960, years[-1] + 1, 10) if y in years] + ([years[-1]] if years[-1] % 10 else [])


def pick_groups(groups: dict[str, list[int]], years: list[int], k: int = GROUPS) -> list[str]:
    """The groups a page names: the k largest in the latest year, except that a group that led or came second at the
    end of a decade (or in the latest year) takes the place of the smallest of them. Ordered largest first in the
    latest year; ties by name. Deterministic."""
    latest = lambda g: (-groups[g][-1], g)
    leaders = set()
    for y in decade_ends(years):
        i = years.index(y)
        ranked = sorted((g for g in groups if groups[g][i] > 0), key=lambda g: (-groups[g][i], g))
        leaders.update(ranked[:2])
    chosen = sorted(leaders, key=latest)[:k]
    for g in sorted(groups, key=latest):
        if len(chosen) >= k:
            break
        if g not in chosen and groups[g][-1] > 0:
            chosen.append(g)
    return sorted(chosen, key=latest)


def leader_runs(groups: dict[str, list[int]], years: list[int]) -> list[tuple[str, int, int]]:
    """[(group, first year, last year)] of who had the largest count, year by year (ties by name), over the years with
    any count."""
    runs: list[tuple[str, int, int]] = []
    for i, y in enumerate(years):
        top = min((g for g in groups if groups[g][i] > 0), key=lambda g: (-groups[g][i], g), default=None)
        if top is None:
            continue
        if runs and runs[-1][0] == top and runs[-1][2] == years[i - 1]:
            runs[-1] = (top, runs[-1][1], y)
        else:
            runs.append((top, y, y))
    return runs


def _span(a: int, b: int) -> str:
    return f"in {a}" if a == b else f"from {a} to {b}"


def lead_finding(spec: PageSpec, m: Measure, groups: dict[str, list[int]], years: list[int]) -> str:
    runs = leader_runs(groups, years)
    if not runs:
        return ""
    leader, since, _ = runs[-1]
    if len(runs) == 1:
        return ui.sentence(m.lead_always.format(leader=spec.sentence_name(leader, True), since=since))
    prev, a, b = runs[-2]
    return ui.sentence(m.lead.format(leader=spec.sentence_name(leader, True), since=since)
                       + "; " + m.lead_prev.format(prev=spec.sentence_name(prev, False), span=_span(a, b)))


def grow_finding(spec: PageSpec, m: Measure, named: list[str], groups: dict[str, list[int]], years: list[int]) -> str:
    if m.flow:   # the largest count any group had in one year
        who, i = max(((g, i) for g in groups for i in range(len(years))), key=lambda gi: (groups[gi[0]][gi[1]], -gi[1], gi[0]))
        return ui.sentence(m.grow_title.format(who=spec.sentence_name(who, True), n=ui.n(groups[who][i]), year=years[i]))
    peaked = [g for g in named if max(groups[g]) > groups[g][-1]]
    if not peaked:
        return ui.sentence(m.grow_all_high.format(count=NUM_WORD.get(len(named), str(len(named)))))
    peak_of = lambda g: (ui.n(max(groups[g])), years[groups[g].index(max(groups[g]))])
    if len(peaked) == 1:   # "the USSR peaked at 1,170 in 1991"
        names = "{} peaked at {} in {}".format(spec.sentence_name(peaked[0], False), *peak_of(peaked[0]))
    else:                  # "the USSR (1,170 in 1991) and Russia (900 in 2000) peaked earlier"
        names = ui.and_list(["{} ({} in {})".format(spec.sentence_name(g, False), *peak_of(g)) for g in peaked]) + " peaked earlier"
    rest = len(named) - len(peaked)
    text = m.grow_title.format(names=names, count=NUM_WORD.get(rest, str(rest)))
    if not rest:
        text = text.split(";")[0]
    return ui.sentence(text)


OTHER_ROCKETS = "Other rockets"


def year_leaders(groups: dict[str, list[int]], years: list[int]) -> list[str | None]:
    """The group with the most in each year (ties by name), or None in a year with none."""
    return [min((g for g in groups if groups[g][i] > 0), key=lambda g: (-groups[g][i], g), default=None)
            for i in range(len(years))]


def _years(k: int) -> str:
    return f"{k} year{'' if k == 1 else 's'}"


def leader_rows(idx: dict, m: Measure, years: list[int]) -> dict | None:
    """A rows measure (Launches by rocket, the owner's pick B of 22 Dec 2026): one row per group that had the most in
    at least one year, worked out from the data each time (never a hand list), ordered by the year each first led,
    the most recent first; then one Other row with every count of every group that never led (and any count with no
    group on record: the dataset's total minus the leaders), so the rows add up to the total in every year."""
    groups, total = series(idx, m, m.breakdown)
    if not groups or not any(total):
        return None
    lead = year_leaders(groups, years)
    first: dict[str, int] = {}
    for i, g in enumerate(lead):
        if g is not None:
            first.setdefault(g, years[i])
    order = sorted(first, key=lambda g: (-first[g], g))
    leaders = [{"name": g, "series": groups[g], "led": [lead[i] == g for i in range(len(years))],
                "count": sum(groups[g]), "led_years": sum(1 for x in lead if x == g), "first": first[g]} for g in order]
    rest = sorted(g for g in groups if g not in first)
    other = [max(0, t - sum(groups[g][i] for g in order)) for i, t in enumerate(total)]
    unknown = [max(0, t - sum(groups[g][i] for g in groups)) for i, t in enumerate(total)]
    others = {"series": other, "unknown": unknown, "count": sum(other),
              "rockets": [sum(1 for g in rest if groups[g][i] > 0) for i in range(len(years))],
              "rockets_ever": sum(1 for g in rest if any(groups[g]))}
    # the finding: the rocket that led in the most years, and who leads now and since when
    best = min(leaders, key=lambda r: (-r["led_years"], r["name"]))
    runs = leader_runs(groups, years)
    now, since, _ = runs[-1]
    so_far = " so far" if part_year(idx) else ""
    head = f"made the most launches in {_years(best['led_years'])}, more than any other rocket"
    if best["name"] == now:
        tail = f"including {since}{so_far}" if since == years[-1] else f"and every year since {since}"
        title = f"{now} has {head}, {tail}"
    else:
        tail = f"has the most in {since}{so_far}" if since == years[-1] else f"has made the most every year since {since}"
        title = f"{best['name']} {head}; {now} {tail}"
    return {"key": m.key, "chip": m.chip, "rows": True, "unit": m.unit, "total": total, "leaders": leaders,
            "others_row": others, "scale": max([max(r["series"]) for r in leaders] + [max(other)]),
            "title": ui.sentence(title), "one_year": [r["name"] for r in leaders if r["led_years"] == 1]}


def build(idx: dict | None, spec: PageSpec) -> dict | None:
    """Everything one page's Over time pane shows, or None when the data cannot give it."""
    if not idx:
        return None
    years = idx["years"]
    keep = lambda groups: {g: row for g, row in groups.items() if g not in spec.fold}
    first_groups, first_total = series(idx, spec.measures[0], spec.breakdown)
    first_groups = keep(first_groups)
    if not first_groups or not any(first_total):
        return None
    named = pick_groups(first_groups, years, spec.groups)
    out = {"years": years, "part": part_year(idx), "groups": named, "labels": [spec.label(g) for g in named],
           "as_of": idx["as_of"].isoformat() if idx.get("as_of") else None, "measures": []}
    for m in spec.measures:
        if m.rows:
            got = leader_rows(idx, m, years)
            if got:
                out["measures"].append(got)
            continue
        groups, total = series(idx, m, spec.breakdown)
        groups = keep(groups)
        rows = [groups.get(g, [0] * len(years)) for g in named]
        others = [max(0, t - sum(r[i] for r in rows)) for i, t in enumerate(total)]
        i0 = next((i for i, t in enumerate(total) if t > 0), 0)
        peak = max(range(len(years)), key=lambda i: (total[i], i))
        out["measures"].append({
            "key": m.key, "chip": m.chip, "unit": m.unit, "total_label": m.total, "flow": m.flow, "now": m.noun_now,
            "series": rows + ([others] if any(others) else []), "others": any(others), "total": total, "i0": i0,
            "peak": {"year": years[peak], "count": total[peak]}, "latest": {"year": years[-1], "count": total[-1]},
            "title": lead_finding(spec, m, groups, years), "grow_title": grow_finding(spec, m, named, groups, years),
            "all_groups": groups})
    return out


def share(part: int, whole: int) -> str:
    if not whole:
        return "0%"
    x = part / whole
    return "<1%" if 0 < x < 0.005 else f"{round(100 * x)}%"


# ---------------------------------------------------------------------------------------------------------- HTML
def _payload(built: dict) -> str:
    """The figures the browser draws from (no all_groups: the drawing needs the named groups only)."""
    keep = ("key", "chip", "unit", "total_label", "flow", "now", "series", "others", "total", "i0", "peak", "latest")
    return json.dumps({"years": built["years"], "part": built["part"], "labels": built["labels"] + [OTHERS],
                       "measures": [{k: m[k] for k in keep} for m in built["measures"] if not m.get("rows")]}, separators=(",", ":"))


def _colour(i: int, others: bool) -> str:
    return "ot-co" if others else f"ot-c{i + 1}"


def _key(built: dict, m: dict, spec: PageSpec) -> str:
    last = len(built["years"]) - 1
    tot = m["total"][last]
    names = built["labels"] + ([OTHERS] if m["others"] else [])
    out = []
    for i, (label, row) in enumerate(zip(names, m["series"])):
        if not row[last]:   # only what the latest year has: no "0 0%" (owner, 22 Dec 2026); its band and small chart stay
            continue
        is_other = m["others"] and i == len(m["series"]) - 1
        group = None if is_other else built["groups"][i]
        icon = spec.icons.get(group) if group else None
        mark = (f'<svg class="ico ot-ico {_colour(i, is_other)}" viewBox="0 0 24 24" aria-hidden="true">{icon}</svg>' if icon
                else f'<i class="ot-sw {_colour(i, is_other)}"></i>')
        out.append(f'<span>{mark}{esc(label)} <b>{ui.n(row[last])}</b> {share(row[last], tot)}</span>')
    return "".join(out)


def _small(built: dict, m: dict, spec: PageSpec) -> str:
    years, last = built["years"], built["years"][-1]
    out = []
    for i, (group, label) in enumerate(zip(built["groups"], built["labels"])):
        row = m["series"][i]
        top = max(row)
        top_year = years[row.index(top)] if top else last
        now = row[-1]
        so_far = f"so far in {last}" if built["part"] else f"in {last}"
        if top_year == last or top == now:
            cap = f"highest: {ui.n(now)} {so_far}" if m["flow"] else f"highest {m['now']}: {ui.n(now)}"
        else:
            cap = f"peak {ui.n(top)} in {top_year}; {ui.n(now)} " + (so_far if m["flow"] else m["now"])
        icon = spec.icons.get(group)
        mark = f'<svg class="ico ot-ico {_colour(i, False)}" viewBox="0 0 24 24" aria-hidden="true">{icon}</svg>' if icon else ""
        out.append(f'<div class="ot-box"><strong>{mark}{esc(label)}</strong>'
                   f'<svg class="ot-spark" data-g="{i}" tabindex="0" role="img" aria-label="{esc(label)}: {esc(cap)}"></svg>'
                   f'<span class="ot-sc">{esc(cap)}</span></div>')
    return "".join(out)


def _year_label(built: dict, i: int) -> str:
    years = built["years"]
    return f"{years[i]} {built['part']}" if i == len(years) - 1 and built["part"] else str(years[i])


def _rows(built: dict, m: dict) -> str:
    """A rows measure's drawing (pick B): one row per leader, then Other rockets. Each row is an HTML label (it wraps,
    so a long name never runs out of its column; above the row on a phone) and a small SVG stretched to the row's width
    (no text inside, so nothing is distorted): launches per year as a faint filled shape on one shared square-root
    scale, the years the rocket led in full colour, faint decade lines, and one cell per year with a value that carries
    the shared Explore tooltip (data-tip) and an accessible label. One tab stop per row (the latest year with a value);
    the arrow keys move between years and rows (assets/09_explore_over_time.js)."""
    years, N = built["years"], len(built["years"])
    total, scale = m["total"], max(m["scale"], 1)
    hy = lambda v: 100 - 92 * (v / scale) ** 0.5   # a square-root scale: small years still show
    decades = [y for y in range(1960, years[-1] + 1, 10) if y in years]
    grid = "".join(f'<line class="ot-rg" x1="{years.index(y) + .5}" x2="{years.index(y) + .5}" y1="0" y2="100" '
                   f'vector-effect="non-scaling-stroke"/>' for y in decades)
    safe = lambda text: str(text).replace("|", "/")   # the tooltip splits its lines on "|"

    def row(name, values, led, colour, label, sub, tip_line, aria):
        shape = (f"M0.5,100" + "".join(f"L{i + .5},{hy(v):.2f}" for i, v in enumerate(values)) + f"L{N - .5},100Z")
        full = "".join(f"M{i},100V{hy(v):.2f}H{i + 1.02:.2f}V100Z" for i, v in enumerate(values) if led[i])
        last = max((i for i, v in enumerate(values) if v), default=None)
        cells = []
        for i, v in enumerate(values):
            if not v:
                continue
            head, line = f"{safe(name)}, {_year_label(built, i)}", tip_line(i, v)
            tip = f"{head}|{line}" + ("|the most that year" if led[i] else "")
            words = f"{name}, {_year_label(built, i)}: {line}" + (", the most that year" if led[i] else "")
            cells.append(f'<rect class="ot-rh" x="{i}" y="0" width="1" height="100" data-y="{years[i]}" '
                         f'tabindex="{0 if i == last else -1}" role="img" aria-label="{esc(words)}" data-tip="{esc(tip)}"/>')
        return (f'<div class="ot-rr" data-r="{esc(name)}"><div class="ot-rl"><b>{esc(label)}</b> <span>{esc(sub)}</span></div>'
                f'<svg class="ot-rs {colour}" viewBox="0 0 {N} 100" preserveAspectRatio="none" role="group" '
                f'aria-label="{esc(aria)}">{grid}<path class="ot-rf" d="{shape}"/>'
                + (f'<path class="ot-rled" d="{full}"/>' if full else "") + "".join(cells) + "</svg></div>")

    out = []
    for k, r in enumerate(m["leaders"]):
        sub = f"{ui.n(r['count'])} launches, led {r['led_years']} yr"
        line = lambda i, v: f"{ui.n(v)} of {ui.n(total[i])} launches ({share(v, total[i])})"
        out.append(row(r["name"], r["series"], r["led"], f"ot-c{k % 8 + 1}", r["name"], sub, line,
                       f"{r['name']}: {ui.n(r['count'])} launches, {years[0]} to {_year_label(built, N - 1)}; "
                       f"made the most in {_years(r['led_years'])}, first in {r['first']}"))
    o = m["others_row"]
    plural = lambda k: f"{k} other rocket{'' if k == 1 else 's'}"

    def other_line(i, v):
        if o["unknown"][i]:
            return f"{ui.n(v)} launches: {ui.n(v - o['unknown'][i])} by {plural(o['rockets'][i])}, {ui.n(o['unknown'][i])} with no rocket on record"
        return f"{ui.n(v)} launches by {plural(o['rockets'][i])}"
    sub = f"{ui.n(o['count'])} launches by {o['rockets_ever']} rockets"
    out.append(row(OTHER_ROCKETS, o["series"], [False] * N, "ot-co ot-ro", OTHER_ROCKETS, sub, other_line,
                   f"Other rockets: {sub}, none of which ever made the most launches in a year"))
    ticks = "".join(f'<i{' class="ot-rodd"' if y % 20 else ""} style="left:{100 * (years.index(y) + .5) / N:.2f}%">{y}</i>'
                    for y in decades)
    return ("".join(out) + f'<div class="ot-rr ot-rax" aria-hidden="true"><span></span><div class="ot-rt">{ticks}</div></div>')


def render(spec: PageSpec, built: dict | None, idx: dict | None = None, shown: bool = True) -> str:
    """The Over time pane's HTML (unprefixed class names; explore_render prefixes them), or '' without figures.
    shown: False for a set of charts that starts hidden behind the page's switch (by_switch)."""
    if not built:
        return ""
    years = built["years"]
    span = f"{years[0]}–{years[-1]}"
    ms = built["measures"]
    shares = [m for m in ms if not m.get("rows")]   # stacked-share measures; a rows measure draws its own rows
    hide = lambda m: "" if m is ms[0] else " hidden"
    chips = "".join(f'<button type="button" class="ot-chip" data-m="{m["key"]}" id="ot-{spec.view}-{m["key"]}" '
                    f'aria-pressed="{"true" if j == 0 else "false"}">{esc(m["chip"])}</button>' for j, m in enumerate(ms))
    titles = "".join(f'<span data-m="{m["key"]}"{hide(m)}>{esc(m["title"])}</span>' for m in ms)
    part_note = f"; {years[-1]} runs to {built['part'][4:-1]}" if built["part"] else ""
    caps = "".join(f'<p class="cap ot-cap" data-m="{m["key"]}"{hide(m)}>' + (
        f'Launches each year, {span}, by every rocket that has made the most in a year (the most recent leader at the '
        f'top), in full colour for the years it led; Other rockets holds every other launch. One shared square-root '
        f'scale, so small years still show{esc(part_note)}. Point at, tap or focus a year; the arrow keys move between '
        f'years and rows.' if m.get("rows") else
        f'Each year’s share of {esc(m["unit"])}, {span}: the real figure for every year, joined by straight lines'
        f'{esc(part_note)}. The strip underneath is the total. Point at or tap any year, or focus the chart and use the '
        f'arrow keys.') + '</p>' for m in ms)
    keys = "".join(f'<div class="ot-key" data-m="{m["key"]}"{hide(m)}>{_key(built, m, spec)}</div>' for m in shares)
    grow_t = "".join(f'<span data-m="{m["key"]}"{hide(m)}>{esc(m["grow_title"])}</span>' for m in shares)
    grow_c = "".join(f'<p class="cap ot-cap" data-m="{m["key"]}"{hide(m)}>{esc(ui.sentence(m["unit"]))}, {span}, each on its own '
                     f'scale. Dashed lines mark each decade; point at or tap a chart for any year.</p>' for m in shares)
    small = "".join(f'<div class="ot-sm" data-m="{m["key"]}"{hide(m)}>{_small(built, m, spec)}</div>' for m in shares)
    rows = "".join(f'<div class="ot-rk" data-m="{m["key"]}" role="group" aria-label="{esc(m["chip"])}"{hide(m)}>{_rows(built, m)}</div>'
                   for m in ms if m.get("rows"))
    # with a rows measure, the stacked chart and the small charts show only for the stacked measures
    only = f' data-m="{" ".join(m["key"] for m in shares)}"' if rows else ""
    credits = [line for line in ((idx or {}).get("attribution") or []) if spec.credit(line)]
    src = "; ".join(esc(line) for line in credits)
    if built["as_of"]:
        d = dt.date.fromisoformat(built["as_of"])
        src += f"{'. ' if src else ''}Published {d.day} {d.strftime('%B %Y')}"
    head = spec.figures(built, spec) if spec.figures else ""
    method = spec.method(built) if callable(spec.method) else spec.method
    own = "".join(f"--ot-c{i + 1}:{spec.colours[g]};" for i, g in enumerate(built["groups"]) if g in spec.colours)
    style = f' style="{own}"' if own else ""
    return (f'<div class="ot" id="ot-{spec.view}"{style}{"" if shown else " hidden"} data-ot="{esc(_payload(built))}">{head}'
            f'<section class="panel ot-sec" id="ot-{spec.view}-chart"><div class="ot-mrow"><h2 class="ot-title">{titles}</h2>'
            + (f'<div class="ot-chips" role="group" aria-label="Measure">{chips}</div>' if len(ms) > 1 else "")   # no lone chip
            + f'</div>{caps}'
            f'<div class="ot-wrap"{only}><svg class="ot-svg" role="img" tabindex="0" aria-label="The chart"></svg>'
            f'<div class="ot-tip" role="status" aria-live="polite" hidden></div></div>{rows}{keys}'
            + (ui.how(method) if method else "") + "</section>"
            f'<section class="panel ot-grow" id="ot-{spec.view}-grow"{only}><div class="phead"><h2>{grow_t}</h2></div>{grow_c}{small}</section>'
            f'<p class="srcline">{src}.</p></div>')


# ---------------------------------------------------------------------------------------------------------- pages
SATELLITES_IN_ORBIT = Measure(
    key="up", chip="In orbit", measure="in_orbit_end_of_year", kinds=("payload_working", "payload_inactive"),
    unit="satellites in orbit at the end of the year", total="Total in orbit", flow=False,
    lead="{leader} has had the most satellites in orbit since {since}",
    lead_prev="{prev} had the most {span}",
    lead_always="{leader} has had the most satellites in orbit every year since {since}",
    grow_title="{names}; the other {count} have more in orbit now than ever",
    grow_all_high="All {count} have more satellites in orbit now than ever before")
SATELLITES_LAUNCHED = Measure(
    key="launched", chip="Launched each year", measure="entered_orbit", kinds=("payload",),
    unit="satellites launched each year", total="Total launched", flow=True,
    lead="{leader} has launched the most satellites every year since {since}",
    lead_prev="{prev} launched the most {span}",
    lead_always="{leader} has launched the most satellites every year since {since}",
    grow_title="{who} launched {n} satellites in {year}, the most by any owner in one year")


def _owner_short(name: str) -> str:
    return ui.OWNER_SHORT.get(name, name)


# The figures row's line icons: the same 24 px stroke style as the Explore views' icons (explore_render ICON). A page
# picks its own in its figures function; the tone ("past" or "now") colours the icon from the tokens.
ICON = {
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
    "satellite": ('<rect x="9" y="9" width="6" height="6" rx="1"/><path d="M2.500 9.500h4.500v5H2.500zM17 9.500h4.500v5H17zM7 12h2M15 12h2'
                  'M12 9V6.500M10.500 5h3"/>'),
    "rocket": ('<path d="M12 2c4 3 5 8 5 12H7c0-4 1-9 5-12z"/><circle cx="12" cy="9.500" r="1.800"/>'
               '<path d="M7 14l-3 4h4M17 14l3 4h-4M10 18v3M14 18v3"/>'),
}


def figures_row(items: list[tuple[str, str, str, str]], text: str = "") -> str:
    """The pane's figures row: (icon path, tone "past" or "now", number, label) per figure, then an optional finding
    sentence (HTML; callers escape names)."""
    figs = "".join(f'<div><svg class="ico ot-fico ot-{tone}" viewBox="0 0 24 24" aria-hidden="true">{icon}</svg>'
                   f'<b>{num}</b><span>{esc(label)}</span></div>' for icon, tone, num, label in items)
    return f'<div class="ot-ab">{figs}{f"<p>{text}</p>" if text else ""}</div>'


def _countries_figures(built: dict, spec: PageSpec) -> str:
    """Owners ever, owners with a satellite up now, and the owner whose share fell most from all satellites ever
    launched to those in orbit now."""
    up, launched = built["measures"][0], built["measures"][1]
    ever = {g: sum(row) for g, row in launched["all_groups"].items() if sum(row) > 0}
    now = {g: row[-1] for g, row in up["all_groups"].items() if row[-1] > 0}
    ever_all, now_all = sum(launched["total"]), up["total"][-1]
    owners = len(set(ever) | {g for g, row in up["all_groups"].items() if any(row)})
    drop = max(ever, key=lambda g: (ever[g] / ever_all - now.get(g, 0) / now_all, g), default=None) if ever_all and now_all else None
    text = ""
    if drop and ever[drop] / ever_all > now.get(drop, 0) / now_all:
        text = (f"{esc(spec.sentence_name(drop, True))} accounts for <b>{esc(ui.share_of(ever[drop], ever_all, 'satellites ever launched'))}</b>, "
                f"but <b>{share(now.get(drop, 0), now_all)}</b> of those in orbit now.")
    return figures_row([(ICON["globe"], "past", ui.n(owners), f"countries and organisations have owned a satellite since {built['years'][0]}"),
                        (ICON["satellite"], "now", ui.n(len(now)), "have one in orbit now")], text)


COUNTRIES = PageSpec(
    view="countries", breakdown="owner_state", measures=(SATELLITES_IN_ORBIT, SATELLITES_LAUNCHED),
    label=_owner_short, sentence_name=lambda name, start: ui.owner_label(name, start), figures=_countries_figures,
    credit=lambda line: "GCAT" in line,
    method=("Satellites are payloads in GCAT, the catalogue J. McDowell keeps of everything launched since 1957, working "
            "or not. Each is counted under its owner when it was launched, so satellites launched for the Soviet Union stay "
            "under the USSR and Russia's count starts in 1991. In orbit counts each satellite at the end of every year from "
            "the year it reached orbit until the year before it came down; Launched each year counts it once, in the year "
            "it reached orbit. The six owners named are the six with the most satellites in orbit in the latest year, except "
            "that an owner that had the most or second most at the end of any decade takes the place of the smallest; every "
            "other owner, and satellites with no owner on record, are in All others."))


def draw_countries(agg: dict) -> str:
    idx = agg.get("history_yearly")
    try:
        return render(COUNTRIES, build(idx, COUNTRIES), idx)
    except (KeyError, TypeError, ValueError, ZeroDivisionError, IndexError) as error:   # fail closed: no Over time tab
        print(f" - Countries Over time not drawn ({type(error).__name__}: {error})")
        return ""


ui.OVER_TIME["countries"] = draw_countries


# Missions (D-109): satellites by purpose group, SatTrack's nine broad purposes from GCAT's mission categories (D-088),
# one per satellite (the first GCAT lists). "Other" (GCAT's support structures, deployers, re-entry vehicles and any
# code the rule does not name) is folded into All others: a named "Other" beside "All others" would read as the same.
MISSION_SATELLITES_IN_ORBIT = Measure(
    key="up", chip="In orbit", measure="in_orbit_end_of_year", kinds=("payload_working", "payload_inactive"),
    unit="satellites in orbit at the end of the year", total="Total in orbit", flow=False,
    lead="{leader} have been the largest group in orbit since {since}",
    lead_prev="{prev} were the largest {span}",
    lead_always="{leader} have been the largest group in orbit every year since {since}",
    grow_title="{names}; the other {count} have more in orbit now than ever",
    grow_all_high="All {count} purposes shown have more satellites in orbit now than ever before")
MISSION_SATELLITES_LAUNCHED = Measure(
    key="launched", chip="Launched each year", measure="entered_orbit", kinds=("payload",),
    unit="satellites launched each year", total="Total launched", flow=True,
    lead="{leader} have been the largest group launched every year since {since}",
    lead_prev="{prev} were the largest {span}",
    lead_always="{leader} have been the largest group launched every year since {since}",
    grow_title="{who} had the biggest year of any purpose in {year}: {n} launched")

# The purposes' line icons, the same drawings as the Missions Now page (explore_render ICON) and the round 6 mock.
MISSION_ICON = {
    "Communications": ('<circle cx="9" cy="15" r="2"/><path d="M4.5 15a4.5 4.5 0 0 1 4.5-4.5M1.5 15A7.5 7.5 0 0 1 9 7.5M13 6l5 5'
                       'M12 12l5.5-5.5a2 2 0 0 1 3 3L15 15"/>'),
    "Earth observation": '<rect x="3" y="7" width="18" height="12" rx="2"/><circle cx="12" cy="13" r="3.5"/><path d="M8 7l1.5-2.5h5L16 7"/>',
    "Navigation": '<path d="M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/>',
    "Technology": '<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4a2 2 0 0 0 1.8-3l-5-9V3"/><path d="M7.5 15h9"/>',
    "Defence": ('<path d="M12 21V11"/><circle cx="12" cy="9" r="2"/><path d="M7.5 13.5a6.5 6.5 0 0 1 0-9M16.5 4.5a6.5 6.5 0 0 1 0 9'
                'M4.5 16a10.5 10.5 0 0 1 0-14M19.5 2a10.5 10.5 0 0 1 0 14"/>'),
    "Weather": '<path d="M7 18a4.5 4.5 0 0 1-.5-9 6 6 0 0 1 11.6 1.5A3.8 3.8 0 0 1 17.5 18z"/>',
    "Science": ('<circle cx="12" cy="12" r="1.6"/><ellipse cx="12" cy="12" rx="10" ry="4"/><ellipse cx="12" cy="12" rx="10" ry="4" '
                'transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(120 12 12)"/>'),
    "Human spaceflight": ICON["rocket"],
}
MISSION_NOUN = {"Human spaceflight": "crewed spacecraft and space stations"}


def _mission_name(name: str, start: bool) -> str:
    """A purpose as a sentence uses it: "communications satellites", "Earth observation satellites"."""
    text = MISSION_NOUN.get(name) or f"{name if name.startswith('Earth') else name.lower()} satellites"
    return ui.sentence(text) if start else text


SINCE_YEARS = 10   # how far back the figures row's finding looks


def _missions_figures(built: dict, spec: PageSpec) -> str:
    """Satellites launched since 1957, satellites in orbit now, and the purpose (or kind of operator) whose share of those in
    orbit rose most over the last ten years (one set of satellites, two dates; owner, 26 Dec 2026)."""
    up, launched = built["measures"][0], built["measures"][1]
    ever_all, now_all = sum(launched["total"]), up["total"][-1]
    rows, text, back = up["all_groups"], "", len(built["years"]) - 1 - SINCE_YEARS
    then_all = up["total"][back] if back >= 0 else 0
    if then_all and now_all:
        rise = lambda g: rows[g][-1] / now_all - rows[g][back] / then_all
        top = max(rows, key=lambda g: (rise(g), g), default=None)
        if top and rise(top) > 0:
            text = (f"{esc(spec.sentence_name(top, True))} {spec.holds} <b>{share(rows[top][-1], now_all)}</b> of those in orbit now, up from "
                    f"<b>{share(rows[top][back], then_all)}</b> at the end of {built['years'][back]}.")
    return figures_row([(ICON["rocket"], "past", ui.n(ever_all), f"satellites launched since {built['years'][0]}"),
                        (ICON["satellite"], "now", ui.n(now_all), "in orbit now, working or not")], text)


def _missions_method(built: dict) -> str:
    up = built["measures"][0]["all_groups"]
    rest = sorted((g for g in up if g not in built["groups"]), key=lambda g: (-max(up[g]), g))
    named = NUM_WORD.get(len(built["groups"]), str(len(built["groups"])))
    lower = lambda g: g if g.startswith("Earth") else g.lower()
    others = (f"every other purpose is in All others (here {esc(ui.and_list([lower(g) for g in rest]))}), as are " if rest
              else "All others holds ")
    return ("Satellites are payloads in GCAT, the catalogue J. McDowell keeps of everything launched since 1957, working or "
            "not. SatTrack sorts GCAT's mission categories into nine broad purposes; a satellite with more than one category "
            "counts once, under the first GCAT lists. In orbit counts each satellite at the end of every year from the year it "
            "reached orbit until the year before it came down; Launched each year counts it once, in the year it reached orbit. "
            f"The {named} purposes named are those with the most satellites in orbit in the latest year, except that a purpose "
            f"that had the most or second most at the end of any decade takes the place of the smallest; {others}"
            "payloads GCAT files under support structures, deployers, re-entry vehicles and other odd jobs (SatTrack's group "
            "Other, kept out of the names so it is not confused with All others) and satellites with no mission category on "
            "record. The Now tab lists GCAT's finer categories, and a satellite with two jobs counts in both there.")


MISSIONS = PageSpec(
    view="missions", breakdown="purpose_group", measures=(MISSION_SATELLITES_IN_ORBIT, MISSION_SATELLITES_LAUNCHED),
    sentence_name=_mission_name, figures=_missions_figures, method=_missions_method, credit=lambda line: "GCAT" in line,
    icons=MISSION_ICON, groups=8, fold=frozenset({"Other"}),
    # the Now tab's colours for the same missions (assets/08_explore_more.css), none of them a kind of operator's (D-127)
    colours={"Communications": "var(--st-cat-10)", "Earth observation": "var(--st-cat-6)", "Technology": "var(--st-cat-9)",
             "Navigation": "var(--st-cat-4)", "Defence": "var(--st-cat-5)", "Science": "var(--st-cat-11)",
             "Weather": "var(--st-cat-8)", "Human spaceflight": "var(--st-cat-7)"})


# Kinds of operator (D-127): the same satellites by GCAT's ownership class, behind the switch, in the Now grid's names,
# icons and colours.
OPERATOR_KIND = {"Business (commercial)": "Commercial", "Civil": "Civil", "Defense": "Defence",
                 "Amateur/academic/non-profit": "Academic and non-profit"}
OPERATOR_ICON = {
    "Business (commercial)": '<rect x="4" y="8" width="16" height="12" rx="1.5"/><path d="M9 8V5.500h6V8M4 13h16M11 13v2h2v-2"/>',
    "Civil": '<path d="M3 9.500L12 4l9 5.500zM5 20h14M6.500 10v7M10.200 10v7M13.800 10v7M17.500 10v7M4 17.500h16"/>',
    "Defense": '<path d="M12 3l7.500 3v5.500c0 4.500-3.200 8-7.500 9.500-4.300-1.500-7.500-5-7.500-9.500V6z"/><path d="M9 12l2.200 2.200L15.200 10"/>',
    "Amateur/academic/non-profit": ('<path d="M2.500 9.500L12 5l9.500 4.500L12 14zM6.500 11.500v4.500c1.500 1.500 3.500 2.200 5.500 2.200s4-.7 '
                                    '5.500-2.200v-4.500M21.500 9.500v5.500"/>'),
}
KIND_SATELLITES_IN_ORBIT = Measure(
    key="up", chip="In orbit", measure="in_orbit_end_of_year", kinds=("payload_working", "payload_inactive"),
    unit="satellites in orbit at the end of the year", total="Total in orbit", flow=False,
    lead="{leader} have had the most satellites in orbit since {since}",
    lead_prev="{prev} had the most {span}",
    lead_always="{leader} have had the most satellites in orbit every year since {since}",
    grow_title="{names}; the other {count} have more in orbit now than ever",
    grow_all_high="All {count} kinds of operator have more satellites in orbit now than ever before")
KIND_SATELLITES_LAUNCHED = Measure(
    key="launched", chip="Launched each year", measure="entered_orbit", kinds=("payload",),
    unit="satellites launched each year", total="Total launched", flow=True,
    lead="{leader} have launched the most satellites every year since {since}",
    lead_prev="{prev} launched the most {span}",
    lead_always="{leader} have launched the most satellites every year since {since}",
    grow_title="{who} launched {n} satellites in {year}, the most by any kind of operator in one year")


def _kind_name(name: str, start: bool) -> str:
    """A kind of operator as a sentence uses it: "commercial operators", "academic and non-profit operators"."""
    text = f"{OPERATOR_KIND.get(name, name).lower()} operators"
    return ui.sentence(text) if start else text


def _kind_label(name: str) -> str:
    """"Defence operators", not "Defence": the missions have a Defence of their own."""
    kind = OPERATOR_KIND.get(name, name)
    return kind if " " in kind else f"{kind} operators"


OPERATOR_KINDS = PageSpec(
    view="operators", breakdown="ownership_class", measures=(KIND_SATELLITES_IN_ORBIT, KIND_SATELLITES_LAUNCHED),
    label=_kind_label, sentence_name=_kind_name, figures=_missions_figures, holds="have", credit=lambda line: "GCAT" in line,
    icons=OPERATOR_ICON, groups=4,
    colours={"Business (commercial)": "var(--com)", "Civil": "var(--civ)", "Defense": "var(--def)",
             "Amateur/academic/non-profit": "var(--aca)"},
    method=("The same satellites as By mission: payloads in GCAT, working or not. Each is counted under the "
            "ownership class GCAT gives it: business, civil, defense, or amateur, academic and non-profit. All others holds "
            "satellites with no class on record. The Now tab counts working satellites only, and puts all of an operator's "
            "satellites under its main kind, so its shares differ from these."))


def by_switch(items: list[tuple[str, str, str]]) -> str:
    """The switch between a page's sets of charts, one shown at a time (owner, 26 Dec 2026: "Would mean less
    scrolling"): (id of the set, label, its breakdown in history_yearly) each; assets/09_explore_over_time.js."""
    return '<div class="ot-by" role="group" aria-label="Show satellites by">' + "".join(
        f'<button type="button" class="ot-chip" id="{key}-by" data-by="{key}" data-breakdown="{breakdown}" '
        f'aria-controls="{key}" aria-pressed="{"true" if i == 0 else "false"}">{esc(label)}</button>'
        for i, (key, label, breakdown) in enumerate(items)) + "</div>"


def draw_missions(agg: dict) -> str:
    idx = agg.get("history_yearly")
    try:
        missions = build(idx, MISSIONS)
        kinds = render(OPERATOR_KINDS, build(idx, OPERATOR_KINDS), idx, shown=False) if missions else ""
        switch = by_switch([("ot-missions", "By mission", MISSIONS.breakdown),
                            ("ot-operators", "By operator type", OPERATOR_KINDS.breakdown)]) if kinds else ""
        return switch + render(MISSIONS, missions, idx) + kinds
    except (KeyError, TypeError, ValueError, ZeroDivisionError, IndexError) as error:   # fail closed: no Over time tab
        print(f" - Missions Over time not drawn ({type(error).__name__}: {error})")
        return ""


ui.OVER_TIME["missions"] = draw_missions


# Launches (D-109): orbital launches each year from GCAT's launch log, by the country the launch site lies in (the
# first chip) and by rocket (the second). A flow: each launch counts once, in the year it lifted off. By rocket is the
# owner's pick B of 22 Dec 2026 ("Should show other rockets as well (in single bucket)"): one row per rocket that made
# the most launches in a year, then Other rockets (leader_rows), replacing the stacked chart whose big grey All others
# band did not say enough.
LAUNCHES_BY_COUNTRY = Measure(
    key="country", chip="By country launched from", measure="orbital_launches", kinds=("orbital_launch",),
    unit="orbital launches each year", total="Total launches", flow=True,
    lead="{leader} has hosted the most launches every year since {since}",
    lead_prev="{prev} hosted the most {span}",
    lead_always="{leader} has hosted the most launches every year since {since}",
    grow_title="{who} hosted {n} launches in {year}, the most from any country in one year")
LAUNCHES_BY_ROCKET = Measure(
    key="rocket", chip="By rocket", measure="orbital_launches", kinds=("orbital_launch",),
    unit="orbital launches each year", total="Total launches", flow=True, lead="", lead_prev="", lead_always="",
    grow_title="", rows=True, breakdown="launch_vehicle_brand")


def _launches_figures(built: dict, spec: PageSpec) -> str:
    """Countries (and territories) that have hosted an orbital launch since 1957, those that hosted one in the latest
    year, and the one whose share fell most from all launches since 1957 to the latest year's."""
    by = built["measures"][0]
    groups = by["all_groups"]   # sea sites count under their operator's country (D-113)
    ever = {g: sum(row) for g, row in groups.items() if sum(row) > 0}
    now = {g: row[-1] for g, row in groups.items() if row[-1] > 0}
    ever_all, now_all, first, last = sum(by["total"]), by["total"][-1], built["years"][0], built["years"][-1]
    so_far = " so far" if built["part"] else ""
    drop = max(ever, key=lambda g: (ever[g] / ever_all - now.get(g, 0) / now_all, g), default=None) if ever_all and now_all else None
    text = ""
    if drop and ever[drop] / ever_all > now.get(drop, 0) / now_all:
        noun = f"orbital launches since {first}"
        text = (f"{esc(spec.sentence_name(drop, True))} hosted <b>{esc(ui.share_of(ever[drop], ever_all, noun))}</b>, "
                f"but <b>{share(now.get(drop, 0), now_all)}</b> of those in {last}{so_far}.")
    return figures_row([(ICON["globe"], "past", ui.n(len(ever)), f"countries and territories have hosted an orbital launch since {first}"),
                        (ICON["rocket"], "now", ui.n(len(now)), f"hosted one in {last}{so_far}")], text)


def _launches_method(built: dict) -> str:
    by_site = ("Launches are the rockets that set off for orbit or beyond in GCAT's launch log, the record J. McDowell keeps of every launch "
               "since 1957, whether or not they got there; each is counted once, in the year it lifted off. By country launched from counts a launch under the "
               "country its launch site lies in today, not the country or company that launched it: launches from Baikonur "
               "count under Kazakhstan and those from Plesetsk under Russia, before 1991 as well as after, and launches from "
               "Kourou under French Guiana. A launch from a ship or sea platform counts under the country of the organisation "
               "that runs the site (Sea Launch's Pacific launches under the United States). The six named are the six with "
               "the most launches in the latest year, except that one that had the most or second most at the end of any "
               "decade takes the place of the smallest. Every other, and launches with no site on record, are in All others.")
    rocket = next((m for m in built["measures"] if m.get("rows")), None)
    if not rocket:
        return by_site
    years = built["years"]
    one = rocket["one_year"]
    single = (f", even one that led for a single year ({esc(ui.and_list(one))} here)" if one else "")
    part = f" {years[-1]} runs to {built['part'][4:-1]}." if built["part"] else ""
    return (by_site + " By rocket counts a launch under its rocket's brand, the family name SatTrack derives from GCAT's "
            "vehicle name (Falcon for Falcon 9, Chang Zheng for Chang Zheng 6A). Every rocket that made the most launches "
            f"in at least one year has a row{single}, worked out from the data each time; a tie goes to the name first in "
            "the alphabet. Other rockets holds every launch by the rockets that never made the most in a year, and any "
            f"launch with no rocket on record, so the rows add up to every launch.{part}")


LAUNCHES = PageSpec(
    view="launches", breakdown="launch_site_country", measures=(LAUNCHES_BY_COUNTRY, LAUNCHES_BY_ROCKET),
    label=_owner_short, sentence_name=lambda name, start: ui.owner_label(name, start), figures=_launches_figures,
    credit=lambda line: "GCAT" in line, method=_launches_method)


def draw_launches(agg: dict) -> str:
    idx = agg.get("history_yearly")
    try:
        return render(LAUNCHES, build(idx, LAUNCHES), idx)
    except (KeyError, TypeError, ValueError, ZeroDivisionError, IndexError) as error:   # fail closed: no Over time tab
        print(f" - Launches Over time not drawn ({type(error).__name__}: {error})")
        return ""


# Drawn on Launches > Every launch, as its second view, and not behind an Over time tab of its own (D-143; app/core/launch_pages.py)
