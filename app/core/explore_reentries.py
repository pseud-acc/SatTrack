"""The Re-entries Explore view (roadmap 7.5b, D-075; owner's choices of 5 Dec 2026 on the mock-up).

build(recent, summary, cohorts) -> the figures, or None without reentry_summary. Each argument is a dataset's records
(D-064: reentries_recent, reentry_summary, reentry_launch_cohorts) or None when that dataset was not published; the
sections that need a missing one are left out. render(R, topo) -> the view's HTML with unprefixed class names
(app/core/explore_render.render prefixes them, as every view's).

Owner's choices: GCAT's parts (type class C: fairings, adapters) are counted as debris, as on the globe; every year
since the first re-entry; how they came down for all time and the last 12 months, with a switch; time in orbit as
every object of the last 12 months with a labelled median ("median: 4.1 years"); the map, with a switch to colour by
type or by how they came down; the most recent re-entries, unlinked (re-entered objects are not in the tracker).
Every figure is counted from the datasets; the only words not from GCAT are this page's own labels.
"""
import html
import math
import os
import re
from collections import Counter, defaultdict
from datetime import datetime

esc = html.escape
TYPES = [("P", "Payloads"), ("R", "Rocket bodies"), ("D", "Debris")]
ONE = {"P": "Payload", "R": "Rocket body", "D": "Debris"}
HOW = [("R", "re"), ("L", "la"), ("D", "de"), ("LF", "fl")]   # GCAT status code -> colour class, in the key's order
RECENT_ROWS = 40
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def n(v):
    return f"{v:,}"


def preview():
    """PREVIEW ONLY (look refresh round 5): the design preview's versions of the two re-entry pages."""
    return os.environ.get("SATTRACK_DESIGN_PREVIEW") == "1"


def kind(code):
    """GCAT's broad type class, with its parts (C) counted as debris, as the globe counts them (owner, 5 Dec 2026)."""
    return "D" if code == "C" else code


def plain(interpretation):
    """GCAT's interpretation of a status code (phases.html) with its shorthand read for an object that came down on
    its own: "Sep from P at t1, destroyed in C's atmosphere at t2 after natural decay" -> "Destroyed in Earth's
    atmosphere after natural decay". C is the world it came down on, Earth for every record here."""
    t = re.sub(r"^Sep from P at t1, ", "", interpretation or "").replace(" at t2", "").replace("C's", "Earth's")
    return t[:1].upper() + t[1:] if t else ""


def span(days):
    if days is None:
        return "not known"
    if days < 60:
        return f"{days:.0f} day{'' if round(days) == 1 else 's'}"
    if days < 730:
        return f"{days / 30.44:.0f} months"
    return f"{days / 365.25:.1f} years"


def median(values):
    v = sorted(values)
    m = len(v) // 2
    return None if not v else (v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2)


def when(r):
    """The descent date as precisely as GCAT gives it; GCAT's "?" kept as a marked uncertainty."""
    p = r.get("descent_date_precision") or "day"
    unsure = p.endswith("?")
    p = p.rstrip("?")
    d = datetime.fromisoformat(r["descent_date"])
    s = {"year": f"{d.year}", "month": f"{MON[d.month - 1]} {d.year}"}.get(p, f"{d.day} {MON[d.month - 1]} {d.year}")
    if p in ("minute", "second"):
        s += f", {d:%H:%M} UTC"
    return s, unsure


def build(recent, summary, cohorts):
    if not summary:
        return None
    by_year = defaultdict(Counter)
    how_all = Counter()
    interp = {}
    for r in summary:
        by_year[r["descent_year"]][kind(r["sat_type_class"])] += r["object_count"]
        how_all[r["reentry_status_code"]] += r["object_count"]
        interp.setdefault(r["reentry_status_code"], (r["reentry_status_name"], r.get("reentry_status_interpretation")))
    R = {"by_year": {y: dict(c) for y, c in sorted(by_year.items())}, "how_all": dict(how_all), "interp": interp,
         "total": sum(how_all.values()), "first_year": min(by_year), "last_year": max(by_year)}
    if recent:
        recs = [dict(r, sat_type_class=kind(r["sat_type_class"])) for r in recent]
        for r in recs:
            interp.setdefault(r["reentry_status_code"], (r["reentry_status_name"], r.get("reentry_status_interpretation")))
        days = defaultdict(list)
        for r in recs:
            if r["days_from_launch_to_descent"] is not None:
                days[r["sat_type_class"]].append(r["days_from_launch_to_descent"])
        fam = Counter(r.get("satellite_program_family") for r in recs if r.get("satellite_program_family"))
        R.update(recent=recs, recent_count=len(recs), how_recent=dict(Counter(r["reentry_status_code"] for r in recs)),
                 days={k: v for k, v in days.items()}, medians={k: median(v) for k, v in days.items()},
                 top_family=fam.most_common(1)[0] if fam else None,
                 located=[r for r in recs if r["descent_longitude"] is not None and r["descent_latitude"] is not None],
                 newest=sorted(recs, key=lambda r: (r["descent_date"], r["jcat"]), reverse=True))
    if cohorts:
        dec = defaultdict(Counter)
        for r in cohorts:
            for k in ("object_count", "in_orbit_count", "descended_to_earth_count", "other_end_count"):
                dec[r["launch_decade"]][k] += r[k]
        R["decades"] = {d: dict(c) for d, c in sorted(dec.items())}
    return R


# ---------------------------------------------------------------- map: Equal Earth, as the Countries view, to 75°S
MW = 1000.0
SC = MW / (2 * 2.7354)
SOUTH = -75   # many re-entries come down in the Southern Ocean; the Countries view stops at 58°S


def _raw(lon, lat):
    lam, phi = math.radians(lon), math.radians(lat)
    p2 = phi * phi
    p4 = p2 * p2
    return (lam * (0.8707 - 0.131979 * p2 + p4 * (-0.013791 + p4 * (0.003971 * p2 - 0.001529 * p4))),
            phi * (1.007226 + p2 * (0.015085 + p4 * (-0.044475 + 0.028874 * p2 - 0.005916 * p4))))


YTOP = _raw(0, 84)[1]
MH = (YTOP - _raw(0, SOUTH)[1]) * SC


def proj(lon, lat):
    x, y = _raw(lon, max(min(lat, 84), SOUTH))
    return MW / 2 + x * SC, (YTOP - y) * SC


def _land(topo):
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)

    def ring(r):
        pts = []
        for i in r:
            a = arcs[i] if i >= 0 else arcs[~i][::-1]
            pts.extend(a if not pts else a[1:])
        if max(q[0] for q in pts) - min(q[0] for q in pts) > 180:
            pts = [(180.0 if q[0] < 0 else q[0], q[1]) for q in pts]
        return "M" + "L".join(f"{px:.1f},{py:.1f}" for px, py in (proj(*p) for p in pts)) + "Z"
    return "".join(ring(r) for g in topo["objects"]["countries"]["geometries"] if g["properties"]["name"] != "Antarctica"
                   for poly in ([g["arcs"]] if g["type"] == "Polygon" else g["arcs"]) for r in poly)


# ---------------------------------------------------------------- the view
# The line above the title. With re-entry forecasts published this view is the History part of Explore › Re-entries,
# and app/core/explore_forecasts.py puts that section's tabs in this line's place (D-077).
CRUMBS = '<div class="crumbs"><a href="/explore">Explore</a> <span>/</span> Re-entries</div>'


NUMBERS_CRUMBS = '<div class="crumbs"><a href="/explore">Explore</a> <span>/</span> Re-entries in numbers</div>'
EVENTS_SLOT = "<!--rx-events-->"   # where the numbers page's links to the two Events pages go (explore_forecasts)
LIST_SLOT = "<!--rx-list-head-->"  # the list page's head (the Events pages' links), put in by explore_forecasts


def render(R, topo, part="all"):
    """part (look refresh, owner, 12 Dec 2026: Explore is aggregations, Events is dated records): "all" is the D-075
    view, as shown when no forecasts are published; "numbers" is its counts and charts only (Explore: Re-entries in
    numbers); "list" is its list of the last 12 months' re-entries only (Events: Re-entered objects)."""
    src = ('<p class="srcline">Re-entry history: GCAT (J. McDowell, planet4589.org), CC BY 4.0. Counts are objects in '
           "GCAT's standard catalogue (the Space-Track catalogue) that came down on their own; objects that came down "
           "attached to or inside another are left out. GCAT's parts (fairings, adapters) are counted as debris, as on "
           "the globe. Dates are given as precisely as GCAT records them.</p></div></div>")
    if part == "list" and preview():
        return _events_page(R, src)
    if part == "list":
        return ('<div class="frame"><div class="page">' + LIST_SLOT + '<h1 class="ptitle">Re-entered objects</h1>'
                '<p class="plede">Every object that came back down from orbit in the last 12 months, newest first, '
                "from GCAT's records.</p>" + (_table(R) if R.get("newest") else "") + src)
    out = ['<div class="frame"><div class="page">' + (NUMBERS_CRUMBS if part == "numbers" else CRUMBS) +
           f'<h1 class="ptitle">{"Re-entries in numbers" if part == "numbers" else "Re-entries"}</h1>'
           '<p class="plede">Objects that have come back down from orbit to Earth, '
           "from GCAT's records: when, how and after how long.</p>" + (EVENTS_SLOT if part == "numbers" else "")]
    stats = []
    if "recent_count" in R:
        stats.append((n(R["recent_count"]), f"objects came down in the last 12 months, about {R['recent_count'] / 365:.1f} a day"))
    stats.append((n(R["total"]), f"have come down since {R['first_year']}"))
    if "decades" in R:
        d = max(R["decades"])
        c = R["decades"][d]
        stats.append((f"{100 * c['in_orbit_count'] / max(c['object_count'], 1):.0f}%", f"of objects launched since {d} are still in orbit"))
    elif R.get("top_family"):
        stats.append((n(R["top_family"][1]), f"of the last 12 months' were from GCAT's {esc(R['top_family'][0])} programme"))
    out.append('<div class="stats">' + "".join(f'<div class="stat"><div class="sv">{v}</div><div class="sl">{l}</div></div>' for v, l in stats) + "</div>")
    out.append(_years(R))
    out.append(_how(R))
    if R.get("days"):
        out.append(_long(R))
    if "decades" in R:
        out.append(_cohorts(R))
    if R.get("located"):
        # round 5 (owner, 12 Dec 2026): the numbers page answers "over land or sea?" with an aggregate; the places
        # themselves, one mark each, are on the Events page's globe (_events_page)
        out.append(_where(R, topo) if part == "numbers" and preview() else _map(R, topo))
    if R.get("newest") and part == "all":
        out.append(_table(R))
    out.append(src)
    return "".join(out)


def _key(extra=""):
    return '<div class="legend">' + "".join(f'<span><i class="sw rx-{k.lower()}"></i>{lab}</span>' for k, lab in TYPES) + extra + "</div>"


def _year_svg(R, narrow):
    w, h, L, Rm, T, B = (380, 260, 40, 6, 14, 24) if narrow else (1000, 320, 52, 10, 18, 28)
    years = list(range(R["first_year"], R["last_year"] + 1))
    tot = {y: sum(R["by_year"].get(y, {}).values()) for y in years}
    top = max(500, math.ceil(max(tot.values()) / 500) * 500)
    bw = (w - L - Rm) / len(years)
    sy = lambda v: T + (h - T - B) * (1 - v / top)
    out = [f'<svg class="chart {"narrow" if narrow else "wide"}" viewBox="0 0 {w} {h}" role="img" '
           f'aria-label="Objects that came down each year since {R["first_year"]}, by type">']
    for v in range(0, top + 1, 500 if top <= 3000 else 1000):
        out.append(f'<line class="grid" x1="{L}" x2="{w - Rm}" y1="{sy(v):.1f}" y2="{sy(v):.1f}"/>'
                   f'<text class="tick" x="{L - 6}" y="{sy(v) + 4:.1f}" text-anchor="end">{n(v)}</text>')
    for i, y in enumerate(years):
        x = L + i * bw
        c = R["by_year"].get(y, {})
        acc = 0
        for k, _ in TYPES:
            v = c.get(k, 0)
            if v:
                out.append(f'<rect class="rx-bar rx-{k.lower()}{" rx-sofar" if y == R["last_year"] else ""}" x="{x + bw * .12:.1f}" '
                           f'y="{sy(acc + v):.1f}" width="{bw * .76:.1f}" height="{sy(acc) - sy(acc + v):.1f}"/>')
                acc += v
        tip = f"{y}{' so far' if y == R['last_year'] else ''}|{n(acc)} came down|" + " · ".join(f"{n(c[k])} {lab.lower()}" for k, lab in TYPES if c.get(k))
        out.append(f'<rect class="hit" x="{x:.1f}" y="{T}" width="{bw:.1f}" height="{h - T - B}" data-tip="{esc(tip)}"/>')
        if y % (20 if narrow else 10) == 0:
            out.append(f'<text class="tick" x="{x + bw / 2:.1f}" y="{h - 8}" text-anchor="middle">{y}</text>')
    peak = max(years, key=lambda y: tot[y])
    xp = L + (years.index(peak) + .5) * bw
    out.append(f'<text class="note" x="{xp - 8:.1f}" y="{sy(tot[peak]) - 6:.1f}" text-anchor="end">{peak}: {n(tot[peak])}</text>')
    return "".join(out) + "</svg>"


def _years(R):
    last_full = R["last_year"] - 1
    base = last_full - 5
    a, b = sum(R["by_year"].get(base, {}).values()), sum(R["by_year"].get(last_full, {}).values())
    head = (f"{b / a:.1f} times as many came down in {last_full} as in {base}" if a and b / a >= 1.5 else "Re-entries each year")
    return (f'<div class="panel"><div class="phead"><h2>{head}</h2>{_key("<span class=\"lt\">Paler: this year so far</span>")}</div>'
            + _year_svg(R, False) + _year_svg(R, True)
            + f'<p class="hint">Objects that came down each year since {R["first_year"]}, by type. Hover or tap a year for its figures.</p></div>')


def _how_block(counts, total, interp, cls):
    segs = "".join(f'<span class="rx-seg rx-{c}" style="flex:{counts[k]}" data-tip="{esc(interp.get(k, (k, ""))[0])}|{n(counts[k])} objects|'
                   f'{100 * counts[k] / total:.1f}%"></span>' for k, c in HOW if counts.get(k))
    # The share sits beside the count, in full-strength text; GCAT's exact wording is printed under the plain reading
    # in smaller, quieter text, not in a hover card (phones have no hover; owner, 5 Dec 2026). The wording is left out
    # when the published file predates it.
    def gcat(k):
        w = interp.get(k, ("", ""))[1]
        return f'<p class="rx-gcat">GCAT: “{esc(w)}”</p>' if w else ""
    def share(v):
        p = 100 * v / max(total, 1)
        return "<0.1%" if 0 < p < 0.05 else f"{p:.1f}%"
    # The share leads, large and white; the count follows, smaller and grey, with its unit (owner, 5 Dec 2026)
    tiles = "".join(f'<div class="rx-tile"><i class="sw rx-{c}"></i><div><div class="rx-count"><span class="rx-pct">{esc(share(counts[k]))}</span>'
                    f'<span class="rx-n">{n(counts[k])} object{"" if counts[k] == 1 else "s"}</span></div>'
                    f'<div class="rx-name">{esc(interp.get(k, (k, ""))[0])}</div>'
                    f'<p class="rx-def">{esc(plain(interp.get(k, ("", ""))[1]))}</p>{gcat(k)}</div></div>'
                    for k, c in HOW if counts.get(k))
    return f'<div class="rx-{cls}"><div class="rx-sbar">{segs}</div><div class="rx-tiles">{tiles}</div></div>'


def _how(R):
    has_recent = "how_recent" in R
    switch = ('<span class="rx-switch" role="group" aria-label="Period"><button type="button" data-rx-key="how" data-rx-val="all" '
              'aria-pressed="true">All time</button><button type="button" data-rx-key="how" data-rx-val="recent" aria-pressed="false">'
              'Last 12 months</button></span>') if has_recent else ""
    body = _how_block(R["how_all"], R["total"], R["interp"], "how-all")
    if has_recent:
        body += _how_block(R["how_recent"], R["recent_count"], R["interp"], "how-recent")
    share = 100 * R["how_all"].get("R", 0) / max(R["total"], 1)
    return (f'<div class="panel rx-group" data-rx-how="all"><div class="phead"><h2>{share:.0f}% re-entered the atmosphere</h2>{switch}</div>'
            + body + '<p class="hint">How each object came down, in GCAT\'s words. Under each, GCAT\'s exact wording: P is the object it separated '
              'from, C the world it came down on, t1 and t2 the times.</p></div>')


def _log_x(days, L, W):
    lo, hi = 1, 60 * 365.25
    d = min(max(days, lo), hi)
    return L + W * (math.log10(d) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))


TICKS = [(1, "1 day"), (7, "1 week"), (30.44, "1 month"), (365.25, "1 year"), (3652.5, "10 years"), (18262.5, "50 years")]


def _strip_svg(R, narrow):
    w, h, L, Rm, T, B = (380, 290, 8, 8, 6, 26) if narrow else (1000, 300, 110, 20, 8, 28)
    rows = [k for k, _ in TYPES if R["days"].get(k)]
    rh = (h - T - B) / len(rows)
    out = [f'<svg class="chart {"narrow" if narrow else "wide"}" viewBox="0 0 {w} {h}" role="img" '
           'aria-label="Every object that came down in the last 12 months, by time from launch to coming down, with the median for each type">']
    for d, lab in TICKS:
        if narrow and lab in ("1 week", "10 years"):
            continue
        x = _log_x(d, L, w - L - Rm)
        out.append(f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="{T}" y2="{h - B}"/><text class="tick" x="{x:.1f}" y="{h - 9}" text-anchor="middle">{lab}</text>')
    jitter = 0
    for i, k in enumerate(rows):
        y0 = T + i * rh
        if not narrow:
            # row names in their type's colour, so each matches its dots and the key (owner, 5 Dec 2026)
            out.append(f'<text class="tick rx-rowlab rx-lab-{k.lower()}" x="{L - 12}" y="{y0 + rh / 2 + 4:.1f}" text-anchor="end">{dict(TYPES)[k]}</text>')
        for r in R["recent"]:
            if r["sat_type_class"] != k or r["days_from_launch_to_descent"] is None:
                continue
            jitter = (jitter * 1103515245 + 12345) % 2147483648   # a fixed sequence, so the page is the same each time
            y = y0 + rh * (.25 + .65 * jitter / 2147483648)
            x = _log_x(r["days_from_launch_to_descent"], L, w - L - Rm)
            tip = "" if narrow else f' data-tip="{esc(r["gcat_name"])}|{ONE[k]} · {span(r["days_from_launch_to_descent"])} in orbit"'
            out.append(f'<circle class="rx-dot rx-{k.lower()}" cx="{x:.0f}" cy="{y:.0f}" r="{2.2 if narrow else 2.6}"{tip}/>')
        m = R["medians"][k]
        mx = _log_x(m, L, w - L - Rm)
        label = f"median: {span(m)}"
        anchor, lx = ("end", mx - 6) if mx > w - Rm - 130 else ("start", mx + 6)
        out.append(f'<line class="rx-median" x1="{mx:.1f}" x2="{mx:.1f}" y1="{y0 + 2:.1f}" y2="{y0 + rh - 2:.1f}"/>'
                   f'<rect class="hit" x="{mx - 7:.1f}" y="{y0:.1f}" width="14" height="{rh:.1f}" '
                   f'data-tip="{dict(TYPES)[k]}: {label}|Half came down sooner, half later|{n(len(R["days"][k]))} objects"/>'
                   f'<text class="rx-mlabel" x="{lx:.1f}" y="{y0 + 15:.1f}" text-anchor="{anchor}">{label}</text>')
        if narrow:
            out.append(f'<text class="tick rx-rowlab rx-lab-{k.lower()}" x="{L}" y="{y0 + 15:.1f}">{dict(TYPES)[k]}</text>')
    return "".join(out) + "</svg>"


def _long(R):
    med = R["medians"]
    head = (f"Half of the rocket bodies came down within {span(med['R'])}; half of the debris stayed up more than {span(med['D'])}"
            if "R" in med and "D" in med else "How long they stayed up")
    return (f'<div class="panel"><div class="phead"><h2>{head}</h2>{_key("<span><i class=\"rx-keyline\"></i>Median: half came down sooner, half later</span>")}</div>'
            + _strip_svg(R, False) + _strip_svg(R, True)
            + f'<p class="hint">Time from launch to coming down for each of the {n(R["recent_count"])} objects that came down in the '
              "last 12 months. The scale is logarithmic: each step is ten times longer.</p></div>")


def _cohorts(R):
    rows = []
    for d, c in R["decades"].items():
        tot = max(c["object_count"], 1)
        rows.append(f'<div class="rx-crow" data-tip="Launched in the {d}s|{n(c["object_count"])} objects|{n(c["in_orbit_count"])} still in orbit · '
                    f'{n(c["descended_to_earth_count"])} came down · {n(c["other_end_count"])} ended another way">'
                    f'<span class="rx-cname">{d}s</span><span class="rx-ctrack"><span class="rx-cs rx-up" style="flex:{c["in_orbit_count"]}"></span>'
                    f'<span class="rx-cs rx-down" style="flex:{c["descended_to_earth_count"]}"></span><span class="rx-cs rx-oth" style="flex:{c["other_end_count"]}"></span></span>'
                    f'<span class="rx-cval">{100 * c["in_orbit_count"] / tot:.0f}%</span></div>')
    d = max(R["decades"])
    c = R["decades"][d]
    return (f'<div class="panel"><div class="phead"><h2>{100 * c["in_orbit_count"] / max(c["object_count"], 1):.0f}% of what was launched since {d} is still in orbit</h2>'
            '<div class="legend"><span><i class="sw rx-up"></i>Still in orbit</span><span><i class="sw rx-down"></i>Came down to Earth</span>'
            '<span><i class="sw rx-oth"></i>Ended another way (GCAT)</span></div></div><div class="rx-crows">' + "".join(rows) + "</div>"
            f'<p class="hint">Everything launched in each decade, and where it is now. Since {d}: {n(c["in_orbit_count"])} of {n(c["object_count"])} objects are still up.</p></div>')


def _map(R, topo):
    pins = []
    for r in sorted(R["located"], key=lambda r: "PRD".index(r["sat_type_class"])):
        x, y = proj(r["descent_longitude"], r["descent_latitude"])
        how = dict(HOW).get(r["reentry_status_code"], "re")
        unsure = r.get("flag_descent_location_uncertain") == 1
        date, _ = when(r)
        tip = f'{esc(r["gcat_name"])}|{ONE[r["sat_type_class"]]} · {esc(r["reentry_status_name"].lower())}|{date}' + ("|GCAT marks this place as uncertain" if unsure else "")
        pins.append(f'<circle class="rx-pin rx-t-{r["sat_type_class"].lower()} rx-h-{how}{" rx-unsure" if unsure else ""}" cx="{x:.1f}" cy="{y:.1f}" r="5" data-tip="{tip}"/>')
    outline = "M" + "L".join(f"{px:.1f},{py:.1f}" for px, py in [proj(-180, a) for a in range(84, SOUTH - 1, -3)] + [proj(180, a) for a in range(SOUTH, 85, 3)]) + "Z"
    loc = R["located"]
    by_type = "".join(f'<span class="rx-ktype"><i class="sw rx-{k.lower()}"></i>{lab} {n(sum(1 for r in loc if r["sat_type_class"] == k))}</span>'
                      for k, lab in TYPES if any(r["sat_type_class"] == k for r in loc))
    by_how = "".join(f'<span class="rx-khow"><i class="sw rx-{c}"></i>{esc(R["interp"].get(k, (k, ""))[0])} {n(sum(1 for r in loc if r["reentry_status_code"] == k))}</span>'
                     for k, c in HOW if any(r["reentry_status_code"] == k for r in loc))
    share = 100 * len(loc) / max(R["recent_count"], 1)
    return ('<div class="panel rx-group" data-rx-map="type"><div class="phead"><h2>Where they came down in the last 12 months</h2>'
            '<span class="rx-switch" role="group" aria-label="Colour the map by"><button type="button" data-rx-key="map" data-rx-val="type" aria-pressed="true">Type</button>'
            '<button type="button" data-rx-key="map" data-rx-val="how" aria-pressed="false">How they came down</button></span></div>'
            f'<div class="legend">{by_type}{by_how}<span><i class="rx-kdot"></i>Place as GCAT records it</span><span><i class="rx-kring"></i>Place GCAT marks as uncertain</span></div>'
            f'<svg class="rx-map" viewBox="0 0 {MW:.0f} {MH:.0f}" role="img" aria-label="Where objects came down in the last 12 months, where GCAT records it">'
            f'<path class="rx-ocean" d="{outline}"/><path class="rx-land" d="{_land(topo)}"/>' + "".join(pins) + "</svg>"
            f'<p class="hint">Only the {n(len(loc))} objects whose place GCAT records ({share:.0f}% of the last 12 months).</p></div>')


def _table(R, events=False):
    """events (preview round 5): the Events page's table. Its rows carry the date and the place for the page's globe
    and period filter, a place is a button that shows it on the globe, and the type filter sits in the page's bar."""
    rows = []
    for i, r in enumerate(R["newest"]):
        k = r["sat_type_class"]
        h = dict(HOW).get(r["reentry_status_code"], "re")
        date, unsure = when(r)
        where = '<span class="rx-muted">Not known</span>'
        extra = f' id="rx-row-{i}" data-t="{r["descent_date"][:10]}"' if events else ""
        if r["descent_longitude"] is not None and r["descent_latitude"] is not None:
            lat, lon = r["descent_latitude"], r["descent_longitude"]
            where = f'{abs(lat):.0f}°{"N" if lat >= 0 else "S"} {abs(lon):.0f}°{"E" if lon >= 0 else "W"}'
            if events:
                where = f'<button type="button" class="rx-goto" title="Show this place on the globe">{where}</button>'
                extra += (f' data-lon="{lon:.2f}" data-lat="{lat:.2f}" data-u="{1 if r.get("flag_descent_location_uncertain") == 1 else 0}"'
                          f' data-n="{esc(r["gcat_name"])}" data-w="{esc(date)}" data-how="{esc(r["reentry_status_name"])}"')
            if r.get("flag_descent_location_uncertain") == 1:
                where += ' <span class="rx-unsure" title="GCAT marks this place as uncertain">?</span>'
        # every row is in the page; beyond the first RECENT_ROWS they start hidden, and assets/09_explore.js shows
        # the rows the filters select, a page at a time ("Show more")
        rows.append(f'<tr class="rx-row rx-k-{k.lower()}" data-k="{k.lower()}" data-h="{h}"{extra}{" hidden" if i >= RECENT_ROWS else ""}><td data-l="Name"><b>{esc(r["gcat_name"])}</b><small>{esc(r["cospar_id"] or "")}</small></td>'
                    # each value in one span, so the phone layout (label beside value) keeps it on one line
                    f'<td data-l="Type"><span><i class="sw rx-{k.lower()}"></i> {ONE[k]}</span></td><td data-l="How"><span>{esc(r["reentry_status_name"])}</span></td>'
                    f'<td data-l="When" class="rx-nw"><span>{date}{" <span class=\"rx-unsure\" title=\"GCAT marks this date as uncertain\">?</span>" if unsure else ""}</span></td>'
                    f'<td data-l="Time in orbit" class="rx-num"><span>{span(r["days_from_launch_to_descent"])}</span></td><td data-l="Where" class="rx-nw"><span>{where}</span></td></tr>')
    types = Counter(r["sat_type_class"] for r in R["recent"])
    hows = Counter(dict(HOW).get(r["reentry_status_code"], "re") for r in R["recent"])
    names = {c: R["interp"].get(k, (k, ""))[0] for k, c in HOW}
    type_chips = ('<span class="rx-switch rx-chips" role="group" aria-label="Type"><button type="button" data-rx-key="type" data-rx-val="all" aria-pressed="true">All types</button>'
                  + "".join(f'<button type="button" data-rx-key="type" data-rx-val="{k.lower()}" aria-pressed="false"><i class="sw rx-{k.lower()}"></i> {lab}</button>'
                            for k, lab in TYPES if types.get(k)) + "</span>")
    how_chips = ('<span class="rx-switch rx-chips" role="group" aria-label="How they came down"><button type="button" data-rx-key="status" data-rx-val="all" aria-pressed="true">Any way</button>'
                 # plain text: in the list colour means object type only, as in its rows (owner, 5 Dec 2026)
                 + "".join(f'<button type="button" data-rx-key="status" data-rx-val="{c}" aria-pressed="false">{esc(names[c])} <b>{n(hows[c])}</b></button>'
                           for _, c in HOW if hows.get(c)) + "</span>")
    shown = min(RECENT_ROWS, len(rows))
    if events:
        return {"type_chips": type_chips.replace("rx-switch rx-chips", "rx-switch rx-eq rx-eq4"),
                "table": ('<div class="panel" id="rx-ev-list"><div class="phead"><h2>Every re-entry of the last 12 months</h2></div>'
                          f'<div class="rx-field"><span class="rx-flabel">How it came down</span>{how_chips.replace("rx-switch rx-chips", "rx-switch rx-eq rx-eq4")}</div>'
                          '<div class="tscroll"><table class="rx-table"><thead><tr><th>Name</th><th>Type</th><th>How</th><th>When</th><th class="rx-num">Time in orbit</th>'
                          '<th>Where</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>"
                          f'<p class="rx-listinfo"><span class="rx-shown" aria-live="polite">Showing {n(shown)} of {n(len(rows))}, newest first</span>'
                          f'<button type="button" class="rx-more"{" hidden" if shown >= len(rows) else ""}>Show more</button></p>'
                          '<p class="hint"><span class="rx-unsure">?</span> GCAT marks the date or place as uncertain. A place is a button: it shows '
                          'that object on the globe above. Objects that have come down are not in the tracker.</p></div>')}
    return ('<div class="panel rx-group rx-list" data-rx-type="all" data-rx-status="all"><div class="phead"><h2>Every re-entry of the last 12 months</h2></div>'
            f'<div class="rx-filters">{type_chips}{how_chips}</div>'
            '<div class="tscroll"><table class="rx-table"><thead><tr><th>Name</th><th>Type</th><th>How</th><th>When</th><th class="rx-num">Time in orbit</th>'
            '<th>Where</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>"
            f'<p class="rx-listinfo"><span class="rx-shown" aria-live="polite">Showing {n(shown)} of {n(len(rows))}, newest first</span>'
            f'<button type="button" class="rx-more"{" hidden" if shown >= len(rows) else ""}>Show more</button></p>'
            '<p class="hint"><span class="rx-unsure">?</span> GCAT marks the date or place as uncertain. Objects that have come down are '
            'not in the tracker.</p></div>')


# ---------------------------------------------------------------- PREVIEW round 5 (owner, 12 Dec 2026)
GLOBE_SLOT = 'data-cesium=""'   # explore_forecasts.fragment writes the self-hosted Cesium's address here


def _events_page(R, src):
    """Events > Re-entered objects: the event records, one mark each on a globe that turns like the tracker's, and the
    table under it. One filter bar (type, period) outside the globe drives both; the table keeps "how it came down".
    The globe is drawn in the browser (static/viewer/reentry_globe.js) from the table's own rows."""
    if not R.get("newest"):
        return ('<div class="frame"><div class="page">' + LIST_SLOT + '<h1 class="ptitle">Re-entered objects</h1>' + src)
    t = _table(R, events=True)
    loc = R.get("located") or []
    key = "".join(f'<span><i class="sw rx-{k.lower()}"></i>{lab}</span>' for k, lab in TYPES if any(r["sat_type_class"] == k for r in R["recent"]))
    period = ('<span class="rx-switch rx-eq rx-eq3" role="group" aria-label="Period">'
              '<button type="button" data-rx-key="period" data-rx-val="all" aria-pressed="true">12 months</button>'
              '<button type="button" data-rx-key="period" data-rx-val="92" aria-pressed="false">3 months</button>'
              '<button type="button" data-rx-key="period" data-rx-val="31" aria-pressed="false">30 days</button></span>')
    last = max(r["descent_date"] for r in R["recent"])[:10]
    return ('<div class="frame"><div class="page">' + LIST_SLOT + '<h1 class="ptitle">Re-entered objects</h1>'
            '<p class="plede">Every object that came back down from orbit in the last 12 months, from GCAT\'s records: '
            'where each came down, where GCAT records a place, and the full list.</p>'
            f'<div class="rx-group rx-list rx-ev" id="rx-ev" data-rx-type="all" data-rx-status="all" data-rx-period="all" data-rx-last="{last}">'
            '<div class="rx-evbar" id="rx-ev-bar">'
            f'<div class="rx-field"><span class="rx-flabel">Type</span>{t["type_chips"]}</div>'
            f'<div class="rx-field"><span class="rx-flabel">Period</span>{period}</div></div>'
            '<div class="panel" id="rx-ev-globe"><div class="phead"><h2>Where they came down</h2>'
            '<span class="rx-gtools" role="group" aria-label="Globe tools">'
            '<button type="button" class="rx-gtool" data-rx-globe="in" title="Zoom in" aria-label="Zoom in">+</button>'
            '<button type="button" class="rx-gtool" data-rx-globe="out" title="Zoom out" aria-label="Zoom out">&minus;</button>'
            '<button type="button" class="rx-gtool rx-gtool-text" data-rx-globe="reset">Reset view</button></span></div>'
            f'<div class="rx-globe" id="rx-globe" {GLOBE_SLOT}><div class="rx-gwait">Loading the globe…</div></div>'
            '<div class="rx-ginfo" id="rx-ginfo" aria-live="polite"><span class="rx-muted">Turn the globe by dragging it. Select a mark to see the object.</span></div>'
            f'<div class="legend">{key}<span><i class="rx-kdot"></i>Place as GCAT records it</span><span><i class="rx-kring"></i>Place GCAT marks as uncertain</span></div>'
            f'<p class="hint" id="rx-gcount">{n(len(loc))} of the {n(R["recent_count"])} objects have a place in GCAT\'s records; the others are in the list only.</p>'
            '<p class="hint">A place is where GCAT records the object coming down, to the nearest degree. It is a point on the object\'s '
            'way down, not where any pieces landed. Day and night on the globe are as they are now.</p></div>'
            + t["table"] + "</div>"
            + src.replace("</div></div>", '<p class="srcline">Globe: CesiumJS (Apache-2.0); imagery: Natural Earth (public domain); '
                          'sky: NASA/Goddard Space Flight Center Scientific Visualization Studio, Deep Star Maps 2020.</p></div></div>', 1))


TIP_SLOT = "<!--rx-tip-match-->"   # explore_forecasts.fragment says here how GCAT's places compare with Space-Track's messages
CELL = MW / 30                     # the density map's cells: squares on an equal-area map, so each covers the same area


def _where(R, topo):
    """Explore > Re-entries in numbers: do objects come down over land or sea? The split measured against the land
    outline the maps draw (app/core/reentry_places.py), the sea's share of the Earth's surface from the same outline
    for comparison, a tilted map of how many came down in each equal-area cell, and what the places can and cannot
    support, in plain words. No single events here: those are on the Events page's globe."""
    from app.core.reentry_places import measure
    M = measure(R["located"], R["recent_count"], topo)
    pct = lambda v, of: f"{100 * v / max(of, 1):.0f}%"
    cells = defaultdict(list)
    for r in R["located"]:
        x, y = proj(r["descent_longitude"], r["descent_latitude"])
        cells[(int(x // CELL), int(y // CELL))].append(r)
    step = lambda c: 1 if c == 1 else 2 if c <= 3 else 3 if c <= 7 else 4
    rects = []
    for (i, j), rs in sorted(cells.items()):
        c = len(rs)
        lat = sum(r["descent_latitude"] for r in rs) / c
        ang = [math.radians(r["descent_longitude"]) for r in rs]
        lon = math.degrees(math.atan2(sum(math.sin(a) for a in ang), sum(math.cos(a) for a in ang)))
        kinds = Counter(r["sat_type_class"] for r in rs)
        tip = (f'{n(c)} object{"" if c == 1 else "s"} came down here|Around {abs(lat):.0f}°{"N" if lat >= 0 else "S"} {abs(lon):.0f}°{"E" if lon >= 0 else "W"}|'
               + " · ".join(f"{n(kinds[k])} {lab.lower() if kinds[k] != 1 else ONE[k].lower()}" for k, lab in TYPES if kinds.get(k)))
        rects.append(f'<rect class="rx-cell rx-c{step(c)}" x="{i * CELL + 1:.1f}" y="{j * CELL + 1:.1f}" width="{CELL - 2:.1f}" height="{CELL - 2:.1f}" rx="3" data-tip="{esc(tip)}"/>')
    outline = "M" + "L".join(f"{px:.1f},{py:.1f}" for px, py in [proj(-180, a) for a in range(84, SOUTH - 1, -3)] + [proj(180, a) for a in range(SOUTH, 85, 3)]) + "Z"
    svg = (f'<svg class="rx-dens" viewBox="0 0 {MW:.0f} {MH + 22:.0f}" role="img" aria-label="Map of how many objects came down in each '
           f'equal-area cell in the last 12 months: {n(M["sea"])} over sea, {n(M["land"])} over land">'
           f'<defs><path id="rx-landp" d="{_land(topo)}"/><clipPath id="rx-clip"><path d="{outline}"/></clipPath></defs>'
           f'<path class="rx-slab" d="{outline}" transform="translate(0,16)"/><path class="rx-ocean" d="{outline}"/>'
           '<use class="rx-dland" href="#rx-landp"/><g clip-path="url(#rx-clip)">' + "".join(rects) + '</g><use class="rx-coast" href="#rx-landp"/></svg>')
    stats = (f'<div class="stat"><div class="sv">{pct(M["sea"], M["n"])}</div><div class="sl">came down over the sea: {n(M["sea"])} of the {n(M["n"])} objects with a recorded place</div></div>'
             f'<div class="stat"><div class="sv">{pct(M["land"], M["n"])}</div><div class="sl">came down over land: {n(M["land"])} objects</div></div>'
             f'<div class="stat rx-ref"><div class="sv">{100 * M["earth_sea"]:.0f}%</div><div class="sl">of the Earth\'s surface is sea, for comparison (measured from the same land outline)</div></div>')
    fam = M["top_family"]
    rows = "".join(f'<tr><td data-l="Type"><span><i class="sw rx-{k.lower()}"></i> {lab}</span></td><td data-l="With a place" class="rx-num"><span>{n(v["n"])}</span></td>'
                   f'<td data-l="Over sea" class="rx-num"><span>{n(v["sea"])} ({pct(v["sea"], v["n"])})</span></td><td data-l="Over land" class="rx-num"><span>{n(v["land"])} ({pct(v["land"], v["n"])})</span></td>'
                   f'<td data-l="Near a coast" class="rx-num"><span>{n(v["near"])}</span></td></tr>' for k, lab in TYPES for v in [M["by_type"].get(k)] if v)
    rows += (f'<tr class="rx-total"><td data-l="Type"><span>All</span></td><td data-l="With a place" class="rx-num"><span>{n(M["n"])}</span></td>'
             f'<td data-l="Over sea" class="rx-num"><span>{n(M["sea"])} ({pct(M["sea"], M["n"])})</span></td><td data-l="Over land" class="rx-num"><span>{n(M["land"])} ({pct(M["land"], M["n"])})</span></td>'
             f'<td data-l="Near a coast" class="rx-num"><span>{n(M["near"])}</span></td></tr>')
    km = f'{M["coast_km"]:.0f}'
    caveats = [
        f'<li><b>Only {pct(M["n"], M["total"])} have a place.</b> GCAT records where {n(M["n"])} of the {n(M["total"])} objects came down; for the rest it gives none.'
        + (f' {n(fam[1])} of the {n(M["n"])} are from GCAT\'s {esc(fam[0])} programme, so this is mostly a picture of where those came down.' if fam and fam[1] > M["n"] / 3 else "") + "</li>",
        '<li><b>A place is a point on the object\'s way down, not where pieces landed.</b> GCAT gives it to the nearest degree. ' + TIP_SLOT
        + f' An object in a low orbit covers about {M["speed"]:g} km a second, so a minute either way is about {km} km along its path.</li>',
        f'<li><b>{n(M["near"])} of the {n(M["n"])} places ({pct(M["near"], M["n"])}) are within about {km} km of a coast</b>, so for those land or sea could go either way. '
        f'Leaving them out, {n(M["clear_sea"])} were clearly over the sea and {n(M["clear_land"])} clearly over land.</li>',
        f'<li><b>The fair comparison is a little higher than {100 * M["earth_sea"]:.0f}%.</b> Orbits do not pass over every latitude equally. At the latitudes where these objects came down, '
        f'{100 * M["sea_at_their_latitudes"]:.0f}% of the surface is sea.</li>',
    ]
    return ('<div class="panel rx-where" id="rx-where"><div class="phead">'
            f'<h2>{pct(M["sea"], M["n"])} came down over the sea, where a place is recorded</h2><span class="lt">Last 12 months</span></div>'
            f'<div class="stats rx-lsstats">{stats}</div>'
            f'<div class="rx-tilt">{svg}</div>'
            '<div class="legend rx-dkey"><span>Objects that came down in each cell:</span><span><i class="sw rx-c1"></i>1</span><span><i class="sw rx-c2"></i>2 to 3</span>'
            '<span><i class="sw rx-c3"></i>4 to 7</span><span><i class="sw rx-c4"></i>8 or more</span><span class="lt">Every cell covers the same area of the Earth. Hover or tap a cell for its figures.</span></div>'
            '<div class="rx-sure"><h3>How sure is this?</h3><ul>' + "".join(caveats) + "</ul></div>"
            '<div class="tscroll"><table class="rx-table rx-lstable"><thead><tr><th>Type</th><th class="rx-num">With a place</th><th class="rx-num">Over sea</th>'
            f'<th class="rx-num">Over land</th><th class="rx-num">Within {km} km of a coast</th></tr></thead><tbody>{rows}</tbody></table></div>'
            '<p class="hint">Places: GCAT (J. McDowell), satcat Dest. Land outline: Natural Earth, 1:110 million (public domain), Antarctica included. '
            f'<a href="/explore/reentries/history" id="rx-where-globe">See each of the {n(M["n"])} places on a globe</a></p></div>')
