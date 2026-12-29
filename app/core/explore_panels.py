"""The Over time tabs of Orbits, Space junk, Re-entries in numbers, Constellations and Satellite systems (D-109; the
owner's final picks of 25 Dec 2026, mock "SatTrack Over time: five pages", rounds 1 to 6 and the final review).

Each page's figures are counted here, in Python, from the published datasets, and every sentence is worked out from
them; the browser (assets/09_explore_panels.js) only draws. The pieces:

* chart(spec): one or more panels on one year axis (stacked areas or columns as counts or shares, lines, a mirror of
  added against came down, a totals strip), one hover line through all of them, and a key under the chart that reads
  out the year pointed at (the latest year otherwise): each number in one place (owner, round 3). Numbered break-up
  marks open a bubble on hover, focus or tap (owner, final note).
* views(items): measure chips above views stacked in one grid cell, so a switch moves nothing (owner, round 3). Every
  text of a view describes the set its chip names (W5, owner 25 Dec 2026).
* spark(...): a small chart whose caption reads out the year pointed at.
* info(...): a caveat behind a small ⓘ (hover, focus, tap; Esc closes), used where the Now and Over time tabs count
  different sets (owner, 25 Dec 2026: keep both values, say why they differ).

Sources: history_yearly (GCAT's catalogue history, D-086) for Orbits and Space junk, debris_breakups for the numbered
break-ups, reentry_summary and reentry_launch_cohorts (D-064) for Re-entries in numbers, fleet_yearly (D-086 as built)
for Constellations and Satellite systems. Without its dataset a page has no Over time tab (explore_ui.page).

A share is drawn from the first year its total reaches SHARE_MIN, so the first few objects of 1957 to 1960 do not
swing it from 0 to 100% (owner's review, 25 Dec 2026); the rule is stated under "How this is counted".
"""
from __future__ import annotations

import html
import json

from app.core import explore_over_time as ot
from app.core import explore_ui as ui
from app.core.fleet_menu import fleet_slug, slugify

esc = html.escape
SHARE_MIN = 50
CAT = [f"var(--st-cat-{k})" for k in range(1, 9)]
OTHER = "var(--st-cat-other)"
KIND = {"w": "var(--w)", "i": "var(--i)", "r": "var(--r)", "d": "var(--d)"}
BANDS = ("LEO", "MEO", "GSO", "GEO", "VHEO")
BAND_NAME = {"LEO": "Low Earth orbit", "MEO": "Medium Earth orbit", "GSO": "Geosynchronous orbit",
             "GEO": "Geostationary orbit", "VHEO": "Very high Earth orbit"}
# Orbits: the Now page's band colours. Space junk's share by band: a set clear of the debris (purple), rocket body
# (orange) and inactive (grey) colours on the same card (one colour meaning per page, owner's review)
BAND_COLOUR = {"LEO": "var(--leo)", "MEO": "var(--meo)", "GEO": "var(--geo)", "GSO": CAT[2], "VHEO": CAT[5]}
JUNK_BAND_COLOUR = {"LEO": CAT[0], "MEO": CAT[4], "GSO": CAT[3], "GEO": CAT[1], "VHEO": CAT[5]}
ALL_KINDS = ("payload_working", "payload_inactive", "rocket_stage", "debris", "component")
JUNK_KINDS = ("payload_inactive", "rocket_stage", "debris", "component")
GCAT_NOTE = ("These figures count GCAT's catalogue: everything recorded in Earth orbit at the end of each year, including "
             "objects with no public orbit. The Now tab counts the objects with a current public orbit from Space-Track, "
             "the same set as the globe, so its figures differ.")
POINT = " Point at or tap a year."


# ---------------------------------------------------------------------------------------------------------- pieces
def chart(spec: dict, aria: str) -> str:
    """A panels chart: the figures in data-pn, the SVG the browser draws into, the bubble and the key."""
    return (f'<div class="pn-chart" data-pn="{esc(json.dumps(spec, separators=(",", ":")))}">'
            f'<div class="pn-wrap"><svg class="pn-svg" role="img" tabindex="0" aria-label="{esc(aria)}"></svg>'
            f'<div class="pn-tip" role="status" hidden></div></div><div class="pn-key" aria-live="polite"></div></div>')


def views(view: str, items: list[tuple[str, str, str]]) -> str:
    """Chips above views stacked in one cell: (key, chip label, view HTML). One view: no chip (no lone control)."""
    if len(items) == 1:
        return f'<div class="pn-views"><div class="pn-stack"><div class="pn-v" data-v="{items[0][0]}">{items[0][2]}</div></div></div>'
    chips = "".join(f'<button type="button" class="ot-chip pn-chip" data-v="{k}" id="pn-{view}-{k}" '
                    f'aria-pressed="{"true" if j == 0 else "false"}">{esc(label)}</button>' for j, (k, label, _) in enumerate(items))
    body = "".join(f'<div class="pn-v{"" if j == 0 else " pn-off"}" data-v="{k}"{"" if j == 0 else " aria-hidden=\"true\""}>{h}</div>'
                   for j, (k, _, h) in enumerate(items))
    return (f'<div class="pn-views"><div class="ot-chips pn-chips" role="group" aria-label="Show">{chips}</div>'
            f'<div class="pn-stack">{body}</div></div>')


def panel(title: str, body: str, pid: str = "") -> str:
    ident = f' id="{pid}"' if pid else ""
    return f'<section class="panel pn-panel"{ident}><div class="phead"><h2>{title}</h2></div>{body}</section>'


def cap(text: str) -> str:
    return f'<p class="cap">{text}</p>' if text else ""


def peak_cap(v: list[int], years: list[int], now: str = "now") -> str:
    pk = max(range(len(v)), key=lambda i: (v[i], i))
    if pk == len(v) - 1 or v[pk] == v[-1]:
        return f"highest {now}: {ui.n(v[-1])}"
    return f"peak {ui.n(v[pk])} in {years[pk]}; {ui.n(v[-1])} {now}"


def spark(name: str, v: list[int], colour: str, years: list[int], part: str, i0: int = 0, now: str = "now") -> str:
    text = peak_cap(v, years, now)
    data = {"v": v, "years": years, "i0": i0, "c": colour, "cap": text, "part": part}
    return (f'<div class="ot-box"><strong><i class="pn-sw" style="background:{colour}"></i>{esc(name)}</strong>'
            f'<svg class="pn-spark" data-sp="{esc(json.dumps(data, separators=(",", ":")))}" tabindex="0" role="img" '
            f'aria-label="{esc(name)}: {esc(text)}"></svg><span class="pn-sc">{esc(text)}</span></div>')


def info(ident: str, text: str, label: str = "Why this count differs") -> str:
    """A caveat behind a small ⓘ. The button is shown by the page script; without it the text is a plain line."""
    return (f'<button type="button" class="pn-info" id="{ident}-info" aria-expanded="false" aria-controls="{ident}-pop" '
            f'aria-label="{esc(label)}" hidden>ⓘ</button><span class="pn-pop" id="{ident}-pop" role="note">{esc(text)}</span>')


def tied(word: str, bubble: str, after: str = "") -> str:
    """A word, its ⓘ and the punctuation after it kept on one line (a line never starts with the ⓘ or a comma)."""
    return f'<span class="pn-nb">{word}{bubble}{after}</span>' if bubble else f"{word}{after}"


def first_at(total: list[int], least: int = SHARE_MIN) -> int:
    return next((i for i, t in enumerate(total) if t >= least), 0)


def times(a: int, b: int) -> str:
    return f"{a / b:.1f}" if b else "0"


# ---------------------------------------------------------------------------------------------------------- data
def cells(idx: dict, measure: str, breakdown: str, group: str, kinds) -> list[int]:
    """One series from history_yearly: the counts per year of `kinds` summed (a missing record is 0)."""
    got = [idx["cells"].get((measure, breakdown, group, k), {}) for k in kinds]
    return [sum(g.get(y, 0) for g in got) for y in idx["years"]]


def caveat_texts(over_n: int, now_n: int, noun: str) -> tuple[str, str]:
    """The two bubbles where the tabs count different sets: (Over time's, Now's), with both numbers."""
    over = (f"Counts everything recorded in orbit (GCAT), including objects with no public orbit: {ui.n(over_n)} {noun}. "
            f"The Now tab counts only those with a current public orbit (Space-Track): {ui.n(now_n)}.")
    now = (f"Counts {noun} with a current public orbit (Space-Track), the same set as the globe: {ui.n(now_n)}. "
           f"The Over time tab counts everything recorded in orbit (GCAT): {ui.n(over_n)}.")
    return over, now


# ---------------------------------------------------------------------------------------------------------- Orbits
def orbits_figures(idx: dict) -> dict:
    """Both chip sets: {"all"|"working": {"bands": {code: series}, "total", "other"}}."""
    out = {}
    for key, kinds in (("all", ALL_KINDS), ("working", ("payload_working",))):
        bands = {b: cells(idx, "in_orbit_end_of_year", "orbit_class", b, kinds) for b in BANDS}
        total = cells(idx, "in_orbit_end_of_year", "all", "all", kinds)
        other = [max(0, t - sum(bands[b][i] for b in BANDS)) for i, t in enumerate(total)]
        out[key] = {"bands": bands, "total": total, "other": other}
    return out


def orbits_now_total(A: dict, set_key: str) -> int:
    T = A["totals"]
    return sum(T.values()) if set_key == "all" else T["w"]


def draw_orbits(A: dict) -> str:
    idx = A.get("history_yearly")
    if not idx:
        return ""
    years, part = idx["years"], ot.part_year(idx)
    F, last = orbits_figures(idx), len(years) - 1
    i2000, i2019 = years.index(2000), years.index(2019)
    out = []
    for key, chip, noun, nouns, total_label in (("all", "Everything in orbit", "objects", "objects in orbit", "Total in orbit"),
                                                ("working", "Working satellites", "working satellites", "working satellites", "Total working")):
        f = F[key]
        order = sorted(BANDS, key=lambda b: (-f["bands"][b][-1], b))
        series = [{"n": BAND_NAME[b], "c": BAND_COLOUR[b], "v": f["bands"][b]} for b in order]
        if any(f["other"]):
            series.append({"n": "Band not on record", "c": OTHER, "v": f["other"]})
        tot, leo = f["total"], f["bands"]["LEO"]
        gain = leo[-1] - leo[i2019]
        i0 = first_at(tot)
        over_t, now_t = caveat_texts(tot[-1], orbits_now_total(A, key), nouns)
        figs = ot.figures_row([(ot.ICON["globe"], "past", ui.n(tot[i2000]), f"{nouns} at the end of 2000"),
                               (ot.ICON["satellite"], "now", tied(ui.n(tot[-1]), info(f"orbits-{key}-over", over_t)), f"{nouns} now")],
                              f"{esc(ui.sentence(nouns))} grew <b>{times(tot[-1], tot[i2000])} times</b> over since 2000.")
        rise = ("more than in all the years before" if gain > leo[i2019] else f"a {round(100 * gain / leo[i2019])}% rise") if leo[i2019] else ""
        spec = {"years": years, "part": part, "i0": i0, "R": 176,
                "panels": [{"type": "stack", "mode": "share", "title": "", "h": 240, "series": series},
                           {"type": "strip", "title": total_label, "h": 62, "hn": 50, "now": "now", "series": [{"n": total_label, "c": "var(--fg)", "v": tot}]}],
                "keyPanels": [0]}
        spec["panels"][0].update(totLabel=total_label, both=True)
        method = (f"Everything GCAT records in Earth orbit at the end of each year, in the orbit band GCAT gives for its working "
                  f"orbit, in SatTrack's five bands. Each year's share is of all {noun} in orbit at the end of the year; the "
                  f"strip under the chart is the total. A share is drawn from the first year the total reaches {SHARE_MIN}"
                  f" ({years[i0]}). {GCAT_NOTE}")
        bands = list(order)
        at_peak = [b for b in bands if f["bands"][b][-1] >= max(f["bands"][b])]
        earlier = [b for b in bands if b not in at_peak]
        grow_t = (f"{len(at_peak)} of {len(bands)} bands hold more {noun} now than ever; "
                  f"{ui.and_list([BAND_NAME[b].replace(' orbit', '') for b in earlier])} peaked earlier"
                  if earlier else f"Every band holds more {noun} now than ever")
        small = "".join(spark(BAND_NAME[b], f["bands"][b], BAND_COLOUR[b], years, part) for b in bands)
        body = (figs + panel(esc(f"Low Earth orbit gained {ui.n(gain)} {noun} since 2019"),
                             cap(esc(ui.sentence(rise) + f"; its share rose from {ot.share(leo[i2000], tot[i2000])} "
                                     f"in 2000 to {ot.share(leo[-1], tot[-1])}." + POINT))
                             + chart(spec, f"Share of {nouns} by orbit band, {years[i0]} to {years[-1]}") + ui.how(esc(method)),
                             pid=f"orbits-ot-{key}")
                + panel(esc(grow_t), cap(esc(f"{ui.sentence(noun)} in each band, each on its own scale.")) + f'<div class="ot-sm">{small}</div>'))
        out.append((key, chip, body))
    return f'<div class="pn" id="pn-orbits">{views("orbits", out)}<p class="srcline">{_credits(idx)}</p></div>'


def _credits(idx: dict) -> str:
    return esc("; ".join(line for line in idx.get("attribution") or [] if "CelesTrak" not in line) or
               "Catalogue history: GCAT (J. McDowell, planet4589.org), CC BY 4.0")


# ---------------------------------------------------------------------------------------------------------- Space junk
BREAKUPS = 7   # the numbered break-ups: the seven that left the most catalogued pieces


def breakups(doc) -> list[dict]:
    """The biggest break-ups from debris_breakups, numbered in year order (one number per year), or [] without it."""
    recs = (doc or {}).get("records") if isinstance(doc, dict) else None
    if not isinstance(recs, list) or not recs:
        return []
    top = sorted(recs, key=lambda r: (-int(r["debris_pieces"]), r["launch_cospar_id"], int(r["separation_year"])))[:BREAKUPS]
    top.sort(key=lambda r: (int(r["separation_year"]), -int(r["debris_pieces"])))
    years = sorted({int(r["separation_year"]) for r in top})
    for r in top:
        r["n"] = years.index(int(r["separation_year"])) + 1
    return top


def junk_figures(idx: dict) -> dict:
    j = {"d": cells(idx, "in_orbit_end_of_year", "all", "all", ("debris", "component")),
         "r": cells(idx, "in_orbit_end_of_year", "all", "all", ("rocket_stage",)),
         "i": cells(idx, "in_orbit_end_of_year", "all", "all", ("payload_inactive",)),
         "added": cells(idx, "entered_orbit", "all", "all", ("debris", "component")),
         "down": cells(idx, "came_down", "all", "all", ("debris", "component"))}
    j["total"] = [a + b + c for a, b, c in zip(j["d"], j["r"], j["i"])]
    share, junk_band = {}, {}
    for b in BANDS:
        everything = cells(idx, "in_orbit_end_of_year", "orbit_class", b, ALL_KINDS)
        junk = cells(idx, "in_orbit_end_of_year", "orbit_class", b, JUNK_KINDS)
        junk_band[b] = junk
        share[b] = [round(100 * jv / t, 2) if t >= SHARE_MIN else None for jv, t in zip(junk, everything)]
    j["share"], j["band"] = share, junk_band
    return j


def junk_now_total(A: dict) -> int:
    T = A["totals"]
    return T["i"] + T["r"] + T["d"]


def draw_junk(A: dict) -> str:
    idx = A.get("history_yearly")
    if not idx:
        return ""
    years, part = idx["years"], ot.part_year(idx)
    j = junk_figures(idx)
    tot = j["total"]
    leo_share = j["share"]["LEO"]
    leo_now = leo_share[-1]
    bks = breakups(A.get("debris_breakups"))
    notes = []
    for y in sorted({int(r["separation_year"]) for r in bks}):
        rs = [r for r in bks if int(r["separation_year"]) == y]
        notes.append({"y": y, "n": rs[0]["n"], "t": "; ".join(f"{r['parent_name']}: {ui.n(int(r['debris_pieces']))} pieces" for r in rs),
                      "lines": [f"{r['parent_name']}" + (f" · {ui.owner_label(r['parent_owner_state'])}" if r.get("parent_owner_state") else "")
                                + f": {ui.n(int(r['debris_pieces']))} pieces, {ui.n(int(r['debris_pieces_in_orbit']))} still in orbit" for r in rs]})
    order = sorted(BANDS, key=lambda b: (-(j["share"][b][-1] or 0), b))
    band_lines = [{"n": BAND_NAME[b], "c": JUNK_BAND_COLOUR[b], "v": j["share"][b], "thick": b == "LEO"} for b in order if any(v is not None for v in j["share"][b])]
    spec = {"years": years, "part": part, "i0": 0, "R": 168, "notes": notes,
            "panels": [{"type": "stack", "title": "Junk in orbit, by kind", "short": "In orbit", "h": 170, "totLabel": "Junk in orbit",
                        "series": [{"n": "Debris", "c": KIND["d"], "v": j["d"]}, {"n": "Rocket bodies", "c": KIND["r"], "v": j["r"]},
                                   {"n": "Inactive satellites", "c": KIND["i"], "v": j["i"]}]},
                       {"type": "mirror", "title": "Debris added (up) and came down (down) each year", "tn": "Debris added and came down",
                        "short": "Debris that year", "h": 110,
                        "series": [{"n": "Added", "c": KIND["d"], "v": j["added"]}, {"n": "Came down", "c": KIND["i"], "v": j["down"]}]},
                       {"type": "lines", "title": "Share of each orbit band that is junk", "short": "Junk share", "h": 130, "pct": True, "series": band_lines}]}
    over_t, _ = caveat_texts(tot[-1], junk_now_total(A), "junk objects")
    title = (f"Junk grew to {ui.n(tot[-1])} {tied('objects', info('junk-over', over_t), ';')} "
             f"{ot.share(j['band']['LEO'][-1], tot[-1])} of it is in low Earth orbit")
    lead = (f"Each numbered break-up adds a year of debris at once, which takes years to come down; working satellites have "
            f"cut junk to {round(leo_now)}% of low Earth orbit." if bks and leo_now is not None else
            (f"Working satellites have cut junk to {round(leo_now)}% of low Earth orbit." if leo_now is not None else ""))
    method = ("Junk is inactive satellites, rocket bodies and debris in Earth orbit at the end of each year; GCAT's parts "
              "(fairings, adapters) count as debris, as on the globe. Debris counts from the year it broke off, so a "
              "break-up's pieces appear in the year it happened. The numbered marks are the break-ups that left the most "
              "catalogued pieces: debris from one launch that broke off in one year, named after its parent as GCAT records "
              f"it. The three charts share one year axis. The share by band counts every object in the band at the year end; "
              f"a band is drawn from the first year it holds {SHARE_MIN} objects. {GCAT_NOTE}")
    rows = "".join(f'<div class="pn-bk"><span class="pn-nn">{r["n"]}</span><span><b>{int(r["separation_year"])} · {esc(r["parent_name"])}</b>'
                   + (f' <span class="small">· {esc(ui.owner_label(r["parent_owner_state"]))}</span>' if r.get("parent_owner_state") else "")
                   + f'</span><span class="pn-bv">{ui.n(int(r["debris_pieces"]))} pieces<small>{ui.n(int(r["debris_pieces_in_orbit"]))} still in orbit</small></span></div>'
                   for r in bks)
    out = panel(title, cap(esc(lead + POINT)) + chart(spec, "Junk in orbit by kind, debris added and came down each year, and the junk "
                                                     "share of each orbit band, on one year axis") + ui.how(esc(method)), pid="junk-ot")
    if bks:
        out += panel("The biggest break-ups", cap("Catalogued pieces from one object in one year, and how many are still in orbit. "
                                                  "The numbers match the marks on the chart.") + rows, pid="junk-breakups")
    return f'<div class="pn" id="pn-junk">{out}<p class="srcline">{_credits(idx)}</p></div>'


# ---------------------------------------------------------------------------------------------------------- Re-entries
RX_KINDS = (("P", "Payloads", KIND["w"]), ("R", "Rocket bodies", KIND["r"]), ("D", "Debris", KIND["d"]))
# the ways of coming down: no blue (Payloads is blue on the same page)
RX_WAYS = (("R", "Re-entered the atmosphere", "Re-entered", CAT[3], 120), ("D", "Deorbited (steered down)", "Deorbited", CAT[1], 80),
           ("L", "Landed", "Landed", CAT[4], 90))


def reentry_figures(R: dict) -> dict:
    years = list(range(R["first_year"], R["last_year"] + 1))
    by = R["by_year"]
    kinds = {k: [by.get(y, {}).get(k, 0) for y in years] for k, _, _ in RX_KINDS}
    hy = R.get("how_by_year") or {}
    ways = {"R": [hy.get(y, {}).get("R", 0) for y in years], "D": [hy.get(y, {}).get("D", 0) for y in years],
            "L": [hy.get(y, {}).get("L", 0) + hy.get(y, {}).get("LF", 0) for y in years]}
    total = [sum(kinds[k][i] for k in kinds) for i in range(len(years))]
    return {"years": years, "kinds": kinds, "ways": ways, "total": total}


def draw_reentries(R: dict) -> str:
    if not R or not R.get("by_year") or not R.get("how_by_year"):
        return ""
    from app.core import explore_reentries
    F = reentry_figures(R)
    years, part, tot = F["years"], R.get("part", ""), F["total"]
    full = len(years) - 2 if part else len(years) - 1   # the latest whole year
    base = full - 5
    title = (f"{tot[full] / tot[base]:.1f} times as many came down in {years[full]} as in {years[base]}" if tot[base]
             else f"{ui.n(sum(tot))} objects have come down since {years[0]}")
    series = [{"n": name, "c": c, "v": F["kinds"][k]} for k, name, c in RX_KINDS]
    by_kind = chart({"years": years, "part": part, "i0": 0, "R": 130,
                     "panels": [{"type": "stack", "title": "", "h": 240, "totLabel": "Came down", "series": series}]},
                    f"Objects that came down each year, {years[0]} to {years[-1]}, by kind")
    small = "".join(spark(name, F["kinds"][k], c, years, part, now=f"in {years[-1]}") for k, name, c in RX_KINDS)
    w = F["ways"]
    land, dor = w["L"], w["D"]
    lpk = max(range(len(years)), key=lambda i: (land[i], -i))
    dpk = max(range(len(years)), key=lambda i: (dor[i], i))
    ways = chart({"years": years, "part": part, "i0": 0, "R": 40,
                  "panels": [{"type": "bars", "title": t, "short": s, "h": h, "series": [{"n": s, "c": c, "v": w[k]}]} for k, t, s, c, h in RX_WAYS]},
                 "Objects that came down each year, by how they came down")
    reentered = sum(w["R"])
    parts = [
        '<p class="small pn-order">What came down, then how it came down, then what is still up from each decade.</p>',
        panel(esc(title), cap(esc(POINT.strip())) + by_kind + ui.how(esc(
            f"Objects that came down each year, {years[0]} to {years[-1]}, by GCAT's type; parts (fairings, adapters) count "
            f"as debris, as on the globe" + (f"; {years[-1]} runs {part[1:-1]}" if part else "") + ".")), pid="reentries-ot-kind"),
        panel("Each kind on its own scale", f'<div class="ot-sm">{small}</div>', pid="reentries-ot-small"),
        panel(esc(f"{ot.share(reentered, sum(tot))} came down by re-entering the atmosphere"),
              cap(esc(f"{ui.n(sum(land))} landed, the most in one year {ui.n(land[lpk])} in {years[lpk]}; {ui.n(sum(dor))} were "
                      f"steered down, the most {ui.n(dor[dpk])} in {years[dpk]}.")) + ways
              + ui.how(esc("Each way of coming down has its own scale, so the small ones show. The way is GCAT's re-entry status: "
                           "re-entered (burned up or fell uncontrolled), deorbited (steered down on purpose) and landed "
                           "(recovered on the ground; a failed landing counts here).")), pid="reentries-ot-how"),
    ]
    if "decades" in R:
        parts.append(explore_reentries._cohorts(R))
    return f'<div class="pn" id="pn-reentries">{"".join(parts)}</div>'


# ---------------------------------------------------------------------------------------------------------- fleets
def fleet_series(fy: dict, kind: str, field: int) -> dict[str, list[int]]:
    """{fleet name: [value per year]} for one fleet_kind; field: 0 entered, 1 came down, 2 in orbit, 3 working."""
    years = fy["years"]
    return {name: [got.get(y, (0, 0, 0, 0))[field] for y in years] for (k, name), got in fy["cells"].items() if k == kind}


def fleet_part(fy: dict) -> str:
    as_of, last = fy.get("as_of"), fy["years"][-1]
    return f"(to {as_of.day} {as_of.strftime('%b')})" if as_of and as_of.year == last else ""


def runs(groups: dict[str, list[int]], years: list[int], i0: int) -> list[list]:
    """[[leader, first year, last year], ...]: who had the most each year, ties to the first name."""
    out = []
    for i in range(i0, len(years)):
        top = None
        for g in sorted(groups):
            v = groups[g][i] or 0
            if v > 0 and (top is None or v > (groups[top][i] or 0)):
                top = g
        if top is None:
            continue
        if out and out[-1][0] == top and out[-1][2] == years[i - 1]:
            out[-1][2] = years[i]
        else:
            out.append([top, years[i], years[i]])
    return out


def _span(a: int, b: int) -> str:
    return f"in {a}" if a == b else f"from {a} to {b}"


def constellation_figures(fy: dict) -> dict:
    up = fleet_series(fy, "constellation", 2)
    years = fy["years"]
    total = [sum(v[i] for v in up.values()) for i in range(len(years))]
    i0 = first_at(total)
    order = sorted(up, key=lambda n: (-up[n][-1], n))
    peak = lambda n: max((up[n][i] / total[i] for i in range(i0, len(years)) if total[i]), default=0)
    named = [n for n in order if n in order[:5] or peak(n) >= 0.2][:8]
    rest = [n for n in order if n not in named]
    return {"up": up, "total": total, "i0": i0, "order": order, "named": named, "rest": rest,
            "other": [sum(up[n][i] for n in rest) for i in range(len(years))]}


def draw_constellations(A: dict) -> str:
    fy = A.get("fleet_yearly")
    if not fy:
        return ""
    years, part = fy["years"], fleet_part(fy)
    F = constellation_figures(fy)
    if not F["named"] or not F["total"][-1]:
        return ""
    up, tot, i0 = F["up"], F["total"], F["i0"]
    colour = {n: CAT[k % 8] for k, n in enumerate(F["order"])}
    paged = {c["name"] for c in A.get("constellations", []) if c.get("name")}   # a fleet page exists only for these
    series = [dict({"n": n, "c": colour[n], "v": up[n]}, **({"href": f"/fleets/{slugify(n)}"} if n in paged else {}))
              for n in F["named"]]
    if F["rest"]:
        series.append({"n": "Other", "c": OTHER, "v": F["other"]})
    r = runs(up, years, i0)
    leader, since = r[-1][0], r[-1][1]
    prev = r[-2] if len(r) > 1 else None
    base = years.index(2019) if 2019 in years and tot[years.index(2019)] else i0
    spec = {"years": years, "part": part, "i0": i0, "R": 150, "keyPanels": [0],
            "panels": [{"type": "bars", "both": True, "title": "Satellites in orbit", "h": 200, "totLabel": "All", "series": series},
                       {"type": "bars", "mode": "share", "title": "Share of all constellation satellites", "h": 130, "series": series, "nolabels": True}]}
    title = (f"Constellation satellites grew {round(tot[-1] / tot[base])} times over since {years[base]}; "
             f"{leader} has {round(100 * up[leader][-1] / tot[-1])}%")
    lead = f"{leader} has had the most since {since}" + (f"; {prev[0]} had the most {_span(prev[1], prev[2])}" if prev else "") + "."
    missing = sorted({c["name"] for c in A.get("constellations", []) if c.get("name")} - set(up))
    note = (cap(esc(f"{ui.and_list(missing)} {'have' if len(missing) > 1 else 'has'} no yearly history on record yet, so "
                    f"{'they are' if len(missing) > 1 else 'it is'} not shown.")) if missing else "")
    method = ("A constellation's satellites are the payloads of the programmes CelesTrak lists under it, carried back to "
              "every satellite of the programme. In orbit is the count at the end of each year"
              + (f"; {years[-1]} runs {part[1:-1]}" if part else "") + f". The charts start in {years[i0]}, the first year "
              f"constellations held {SHARE_MIN} satellites. The five largest now are named, and any other that ever held a "
              "fifth of the total (up to eight); each constellation's own growth is on its Fleets page.")
    body = panel(esc(title), cap(esc(lead + " Point at or tap a year for counts and shares.")) + chart(spec, "Constellation satellites "
                 "in orbit each year, as counts and as shares") + note + ui.how(esc(method)), pid="constellations-ot")
    return (f'<div class="pn" id="pn-constellations">{body}<p class="srcline">Catalogue history: GCAT (J. McDowell, '
            f'planet4589.org), CC BY 4.0. Constellation groups: CelesTrak (Dr T.S. Kelso).</p></div>')


PURPOSE_WORD = {"Imaging (optical)": "imaging", "Imaging (radar)": "radar imaging", "Meteorology (imaging)": "weather",
                "Communications": "communications"}   # one plain word each in the panel title
SYS_OTHER_COLOURS = (CAT[6], CAT[7], "var(--st-cat-9)", "var(--st-cat-10)", "var(--st-cat-11)")   # none shared with the navigation lines


def system_purpose(A: dict, name: str) -> str:
    return (A.get("system_info", {}).get(name, {}) or {}).get("mission") or "Other"


def short_name(name: str) -> str:
    """'Tracking and Data Relay Satellite System (TDRSS)' -> 'TDRSS'; other names as they are."""
    return name[name.rindex("(") + 1:-1] if name.endswith(")") and "(" in name else name


def draw_systems(A: dict) -> str:
    fy = A.get("fleet_yearly")
    if not fy:
        return ""
    years, part = fy["years"], fleet_part(fy)
    wk, first = fleet_series(fy, "satellite_system", 3), fleet_series(fy, "satellite_system", 2)
    if not wk:
        return ""
    start = {n: next((i for i, v in enumerate(first[n]) if v > 0), len(years) - 1) for n in wk}
    nav = [n for n in wk if system_purpose(A, n) == "Navigation"]
    rest = [n for n in wk if n not in nav]
    cons = {slugify(c["name"]) for c in A.get("constellations", []) if c.get("name")}
    paged = {x["name"] for x in A.get("systems", []) if x.get("name")}   # a fleet page exists only for these

    def lines(names, colours):
        names = sorted(names, key=lambda n: (-wk[n][-1], n))
        return [{"n": short_name(n), "c": colours[k % len(colours)], "thick": k == 0,
                 **({"href": f"/fleets/{fleet_slug('system', n, cons)}"} if n in paged else {}),
                 "v": [None if i < start[n] else v for i, v in enumerate(wk[n])]} for k, n in enumerate(names)]
    i0 = min(next((i for i, v in enumerate(wk[n]) if v > 0), len(years) - 1) for n in wk)
    ten = len(years) - 11
    change = {n: wk[n][-1] - wk[n][ten] for n in wk}
    grew = max(wk, key=lambda n: (change[n], n))
    h1 = 220
    panels = []
    if nav:
        m1 = _nice(max(max(wk[n]) for n in nav))
        panels.append({"type": "lines", "title": "Navigation systems", "short": "Navigation", "h": h1, "hn": round(h1 * .8), "max": m1,
                       "series": lines(nav, CAT)})
    if rest:
        m1 = panels[0]["max"] if panels else _nice(max(max(wk[n]) for n in rest))
        # the same height per satellite in both panels; tall enough for every end label
        m2 = _nice(max(max(max(wk[n]) for n in rest), (len(rest) * 15 + 15) * m1 / h1))
        purposes = ui.and_list(sorted({PURPOSE_WORD.get(system_purpose(A, n), system_purpose(A, n).lower()) for n in rest}))
        panels.append({"type": "lines", "title": f"Other systems ({purposes})", "tn": "Other systems", "short": "Other",
                       "h": round(h1 * m2 / m1), "hn": round(h1 * .8 * m2 / m1), "max": m2, "series": lines(rest, SYS_OTHER_COLOURS)})
    spec = {"years": years, "part": part, "i0": i0, "R": 130, "panels": panels}
    title = f"{short_name(grew)} added {change[grew]} working satellites in ten years, to {ui.n(wk[grew][-1])}"
    missing = sorted({s["name"] for s in A.get("systems", []) if s.get("name")} - set(wk))
    method = ("A system's satellites are the payloads of the programme families of its members today, carried back to every "
              "satellite of the family, so retired satellites count. Working is the satellites GCAT says were still operating "
              f"on 31 December, {years[i0]} to {years[-1]}" + (f" ({years[-1]} runs {part[1:-1]})" if part else "") + ". Both "
              "panels use the same scale, one satellite the same height in each, so the systems compare directly; the names "
              "open each system's fleet page. Purpose is the most common mission of a system's working satellites."
              + (f" {ui.and_list(missing)} {'have' if len(missing) > 1 else 'has'} no yearly history on record, so "
                 f"{'they are' if len(missing) > 1 else 'it is'} not shown." if missing else ""))
    body = panel(esc(title), '<p class="pn-msg">How many working satellites each system keeps in orbit, and how that has changed.</p>'
                 + chart(spec, "Working satellites by system, navigation and other systems on one scale") + ui.how(esc(method)), pid="systems-ot")
    return (f'<div class="pn" id="pn-systems">{body}<p class="srcline">Catalogue history: GCAT (J. McDowell, planet4589.org), '
            f'CC BY 4.0. Satellite system groups: CelesTrak (Dr T.S. Kelso).</p></div>')


def _nice(v: float) -> int:
    """The axis top: the smallest of 1, 2, 3, 4, 5, 6, 8, 10 times a power of ten at or above v (as the browser's)."""
    import math
    p = 10 ** math.floor(math.log10(max(v, 1)))
    for m in (1, 2, 3, 4, 5, 6, 8, 10):
        if m * p >= v:
            return int(m * p)
    return int(10 * p)


# ---------------------------------------------------------------------------------------------------------- Now-tab caveats
def now_caveat(A: dict, view: str) -> str:
    """The ⓘ beside the Now tab's headline total where the Over time tab counts a different set ('' otherwise)."""
    idx = A.get("history_yearly")
    if not idx:
        return ""
    if view == "junk":
        over_n, now_n, noun = junk_figures(idx)["total"][-1], junk_now_total(A), "junk objects"
    elif view == "orbits":
        over_n, now_n, noun = orbits_figures(idx)["working"]["total"][-1], orbits_now_total(A, "working"), "working satellites"
    else:
        return ""
    if over_n == now_n:
        return ""
    return info(f"{view}-now", caveat_texts(over_n, now_n, noun)[1])


ui.OVER_TIME["orbits"] = draw_orbits
ui.OVER_TIME["junk"] = draw_junk
ui.OVER_TIME["reentries"] = draw_reentries
ui.OVER_TIME["constellations"] = draw_constellations
ui.OVER_TIME["systems"] = draw_systems
