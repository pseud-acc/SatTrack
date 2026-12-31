"""The Explore landing page: the lifecycle of everything put in orbit since 1957 (D-109; History mock round 3, kept
through round 6).

figures(yearly_doc, summary_doc) counts what the page states from the two optional history datasets (history_yearly,
history_summary: #208, #209, D-086), once at start-up. render(agg, hist) draws the page as an HTML fragment like the
other Explore views (app/core/explore_render.py prefixes its class names with "x-"): a title and one finding, the main
chart (objects in orbit at the end of each year by kind, and everything come down so far), four stage counts, and
the views grouped by stage, each with one fact comparing since 1957 with now. No Data control until the data
workbench exists (owner, 22 Dec 2026). assets/09_explore_landing.js adds the
chart's year card (pointer, tap and arrow keys); the fragment carries no script.

Either dataset may be missing (they are optional, D-064): the page then keeps what it can count and leaves the rest
out. Without history_yearly there is no chart, and "working now" and "left in orbit" are the tracked catalogue's counts
(agg["totals"], the figures the Now pages use); a figure that cannot be counted is never shown.
"""
import html
import json

from app.helper.helper__app_data import ORBIT_NAMES

esc = html.escape

# The line icons: the same 24 px stroke style as the Explore views' icons (explore_render.ICON). One per view, and
# one per stage.
ICON = {
    "countries": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
    "launches": '<path d="M12 2c4 3 5 8 5 12H7c0-4 1-9 5-12z"/><circle cx="12" cy="9.500" r="1.800"/><path d="M7 14l-3 4h4M17 14l3 4h-4M10 18v3M14 18v3"/>',
    "orbits": '<circle cx="12" cy="12" r="3.500"/><ellipse cx="12" cy="12" rx="10" ry="5" transform="rotate(-25 12 12)"/><circle cx="20.300" cy="6.600" r="1.300"/>',
    "constellations": '<circle cx="5" cy="6" r="1.600"/><circle cx="12" cy="4" r="1.600"/><circle cx="19" cy="7" r="1.600"/><circle cx="7" cy="14" r="1.600"/><circle cx="15" cy="13" r="1.600"/><circle cx="11" cy="20" r="1.600"/><path d="M6.500 6l4-1.500M13.500 4.500l4 2M5.500 7.500l1 5M8.500 14l5-.700M16 11.500l2.500-3M8 15.500l2.500 3.500M14.500 14.500l-3 4.500"/>',
    "systems": '<rect x="9" y="9" width="6" height="6" rx="1"/><path d="M2.500 9.500h4.500v5H2.500zM17 9.500h4.500v5H17zM7 12h2M15 12h2M12 9V6.500M10.500 5h3M12 15v2.500"/><path d="M8.500 20.500a5 5 0 0 1 7 0"/>',
    "missions": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.300"/>',
    "junk": '<path d="M4 6l4-2 2 3.500-3.500 2zM14 4.500l5 1-1.500 4-3.500-1zM11 12l3.500 1.500-1.500 3.500-3-2zM4.500 15l3 1-1 3.500-3-1zM17 14.500l3.500 2-2 3-2.500-1.500z"/>',
    "reentries": '<path d="M2.500 21a13 13 0 0 1 19 0"/><path d="M5 3.500c6.500.5 11 5 11.500 12M14 13.500l2.500 2.500 2.500-2.500"/>',
    "fleets": '<path d="M3 17.500a13 13 0 0 1 18 0"/><circle cx="5" cy="13" r="1.600"/><circle cx="12" cy="10.500" r="1.600"/><circle cx="19" cy="13" r="1.600"/>',
    "stations": '<path d="M2 12h20"/><rect x="3.500" y="7" width="3" height="10" rx="0.500"/><rect x="17.500" y="7" width="3" height="10" rx="0.500"/><rect x="9.500" y="9.500" width="5" height="5" rx="1"/>',
    "close": '<path d="M3 18.500L21 5.500M3 7l18 9.500"/><circle cx="8.500" cy="14.500" r="1.600"/><circle cx="15.500" cy="13.600" r="1.600"/>',
    "changes": '<path d="M2.500 19c3.500-3.500 6-4 9.500-4M12 8.500c3.500 0 6 .5 9.500 4"/><path d="M12 15V5M9 8l3-3 3 3"/>',
    "history": '<path d="M3 20h18M3 20V4"/><path d="M5.500 9c3 0 3.500 3 6.500 3s3-5 5.500-5 2 2 3.500 2"/>',
    "working": '<rect x="9" y="9" width="6" height="6" rx="1"/><path d="M2.500 9.500h4.500v5H2.500zM17 9.500h4.500v5H17zM7 12h2M15 12h2M12 9V6.500M10.500 5h3"/>',
}

# The kinds the chart stacks, bottom to top: (key, label, colour class). GCAT's components (parts shed at launch, such
# as fairings and adapters) are counted with debris, as the tracker's debris kind counts them.
KINDS = (("w", "working satellites"), ("i", "inactive satellites"), ("r", "rocket stages"), ("d", "debris"))
DOWN_LABEL = "came down so far"

# Key years, each a short, checkable fact (owner's list, History round 3). The year with the most orbital launches is
# added from the data (figures()["launch_peak"]), never typed in.
NOTES = {
    1957: "Sputnik 1, the first satellite",
    1961: "Yuri Gagarin, the first person in orbit",
    1969: "Apollo 11, the first Moon landing",
    1978: "Navstar 1, the first GPS satellite",
    1991: "The Soviet Union ends",
    1998: "Zarya, the first module of the ISS",
    2007: "China's anti-satellite test destroys Fengyun 1C",
    2009: "Iridium 33 and Kosmos 2251 collide",
    2019: "The first Starlink batch is launched",
}
# The two notes written on the wide chart itself (the mock's); the rest are in the year card
MARKED = (1991, 2019)

# Operators share the Missions page, "Missions and operators" (D-114); the old Operators address redirects there
VIEW_HREF = {"launches": "/launches/left-in-orbit", "countries": "/in-orbit/countries",
             "missions": "/in-orbit/missions", "orbits": "/in-orbit/orbits", "constellations": "/in-orbit/constellations",
             "systems": "/in-orbit/systems", "junk": "/in-orbit/junk", "reentries": "/re-entries/numbers"}
VIEW_NAME = {"launches": "Launches", "countries": "Countries", "missions": "Missions and operators",
             "orbits": "Orbits", "constellations": "Constellations", "systems": "Satellite systems",
             "junk": "Space junk", "reentries": "Re-entries"}
STAGES = (("up", "Going up", "how often things are launched, and from where", ("launches",)),
          ("work", "At work", "who owns and runs them, what for, and where they fly",
           ("countries", "missions", "orbits", "constellations", "systems")),
          ("left", "Left in orbit", "what stays up when the work is done", ("junk",)),
          ("down", "Came down", "how, when and where things come back", ("reentries",)))
# What joined the page with the menu by topic (D-147): rows whose figures depend on the time or on data loaded after
# the page is drawn, so run_app.py puts them in as the page is sent (live_rows)
FLEETS_SLOT, NOW_SLOT = "<!--in-orbit-fleets-->", "<!--in-orbit-now-->"
TRACKER_WORKING = "/sat_visualisation?status=Active"


def n(v):
    return f"{int(v):,}"


def pct(part, whole):
    if not whole:
        return None
    x = part / whole
    return "<1%" if 0 < x < 0.005 else f"{round(100 * x)}%"


def _records(doc, name):
    if not isinstance(doc, dict) or doc.get("dataset") != name or not isinstance(doc.get("records"), list):
        return None
    return doc["records"] or None


# ---------------------------------------------------------------------------------------------------------- figures
def figures(yearly_doc, summary_doc):
    """What the landing page states, from the history datasets' documents (either may be None). None when neither
    can be read. Every key is present; a figure the data cannot give is None."""
    yearly = _records(yearly_doc, "history_yearly")
    summary = _records(summary_doc, "history_summary")
    if not yearly and not summary:
        return None
    out = {"years": None, "rows": None, "last_year": None, "ever": None, "ever_source": None, "in_orbit": None,
           "working": None, "left": None, "came_down": None, "launches": None, "launch_peak": None,
           "owners_ever": None, "owners_now": None, "missions": None, "orbits": None,
           "constellations": None, "systems": None, "junk": None, "came_down_year": None, "no_public_orbit": None,
           "attribution": []}
    for doc in (yearly_doc, summary_doc):
        for line in (doc or {}).get("attribution") or []:
            if line not in out["attribution"]:
                out["attribution"].append(line)
    if summary:
        out["ever"] = sum(r["object_count"] for r in summary)
        out["ever_source"] = "catalogued"
        out["came_down"] = sum(r["object_count"] for r in summary if r["orbit_end_kind"] == "came_down_to_earth")
        out["no_public_orbit"] = _no_public_orbit(summary)
    if yearly:
        _yearly(yearly, out)
    return out


def _no_public_orbit(summary):
    """(count, top owner or None) of working satellites with no public orbit from Space-Track, from history_summary's
    working_public_orbit_counts (#216); the owner only when it holds more than half of them. None when the field is
    absent or empty (files from before it): the note is then left out."""
    entries = [e for r in summary for e in (r.get("working_public_orbit_counts") or [])]
    total = sum(e["object_count"] for e in entries
                if e["breakdown"] == "all" and e["group_name"] == "all" and e["flag_space_track_orbit"] == 0)
    if not entries or not total:
        return None
    owners = {}
    for e in entries:
        if e["breakdown"] == "owner_state" and e["flag_space_track_orbit"] == 0:
            owners[e["group_name"]] = owners.get(e["group_name"], 0) + e["object_count"]
    top = max(owners.items(), key=lambda kv: (kv[1], kv[0]), default=None)
    return total, (top[0] if top and top[1] > total / 2 else None)


# Owner names that read with "the" in a sentence ("mostly the United States")
THE = ("United ", "Russian Federation", "Netherlands", "Philippines", "European ", "Soviet Union", "Czech Republic",
       "Republic of ", "People's Republic", "Islamic Republic", "Democratic Republic", "Holy See", "Gambia", "Bahamas")


def with_article(name):
    return ("the " + name) if name.startswith(THE) or (name.isupper() and len(name) <= 6) else name


def no_orbit_note(npo):
    """'including about 600 with no public orbit, mostly owned by the United States' (the count to the nearest 100)."""
    count, owner = npo
    rounded = int(count / 100 + 0.5) * 100
    amount = f"about {n(rounded)}" if rounded else n(count)
    return (f"including {amount} with no public orbit, "
            + (f"mostly owned by {with_article(owner)}" if owner else "owned by several countries"))


def _yearly(records, out):
    # {(measure, breakdown, group, kind): {year: count}}
    cell = {}
    for r in records:
        cell.setdefault((r["measure"], r["breakdown"], r["group_name"], r["object_kind"]), {})[r["year"]] = r["object_count"]
    years_seen = [r["year"] for r in records if r["measure"] == "in_orbit_end_of_year" and r["breakdown"] == "all"]
    if not years_seen:
        return
    first, last = 1957, max(years_seen)
    years = list(range(first, last + 1))

    def series(measure, breakdown, group, kind):
        got = cell.get((measure, breakdown, group, kind), {})
        return [got.get(y, 0) for y in years]

    def total(measure, breakdown, group, kinds, year=None):
        return sum((cell.get((measure, breakdown, group, k), {}).get(year, 0) if year is not None
                    else sum(cell.get((measure, breakdown, group, k), {}).values())) for k in kinds)

    def groups(breakdown):
        return sorted({g for (m, b, g, k) in cell if b == breakdown})

    w = series("in_orbit_end_of_year", "all", "all", "payload_working")
    i = series("in_orbit_end_of_year", "all", "all", "payload_inactive")
    r = series("in_orbit_end_of_year", "all", "all", "rocket_stage")
    d = [a + b for a, b in zip(series("in_orbit_end_of_year", "all", "all", "debris"),
                               series("in_orbit_end_of_year", "all", "all", "component"))]
    down_each = [sum(x) for x in zip(*(series("came_down", "all", "all", k)
                                        for k in ("payload", "rocket_stage", "debris", "component")))]
    down, run = [], 0
    for v in down_each:
        run += v
        down.append(run)
    out["years"], out["last_year"] = years, last
    out["rows"] = [[w[j], i[j], r[j], d[j], down[j]] for j in range(len(years))]
    out["working"] = w[-1]
    out["left"] = i[-1] + r[-1] + d[-1]
    out["in_orbit"] = w[-1] + out["left"]
    out["came_down"] = down[-1]   # the same objects as history_summary's came_down_to_earth, counted by year
    if out["ever"] is None:   # without history_summary: everything that entered orbit, by year
        out["ever"] = total("entered_orbit", "all", "all", ("payload", "rocket_stage", "debris", "component"))
        out["ever_source"] = "entered"
    # the last full year's descents (the current year is still running)
    if len(years) > 1:
        out["came_down_year"] = (years[-2], down_each[-2])

    # Going up: GCAT launch-log launches to orbit
    launches = series("orbital_launches", "all", "all", "orbital_launch")
    if any(launches):
        peak = max(range(len(years)), key=lambda j: (launches[j], years[j]))
        out["launches"] = sum(launches)
        out["launch_peak"] = (years[peak], launches[peak])

    pay_ever = total("entered_orbit", "all", "all", ("payload",))
    pay_now = w[-1] + i[-1]
    up_kinds = ("payload_working", "payload_inactive", "rocket_stage", "debris", "component")
    all_ever = total("entered_orbit", "all", "all", ("payload", "rocket_stage", "debris", "component"))

    # Countries: owners (at launch) of a payload since 1957, and of one in orbit now
    owners = groups("owner_state")
    ever_owners = [g for g in owners if total("entered_orbit", "owner_state", g, ("payload",))]
    now_owners = [g for g in owners if total("in_orbit_end_of_year", "owner_state", g, ("payload_working", "payload_inactive"), last)]
    if ever_owners:
        out["owners_ever"], out["owners_now"] = len(ever_owners), len(now_owners)

    def largest_now(breakdown, now_kinds, ever_kinds, ever_whole, now_whole):
        best = max(groups(breakdown), default=None,
                   key=lambda g: (total("in_orbit_end_of_year", breakdown, g, now_kinds, last), g))
        if best is None or not ever_whole or not now_whole:
            return None
        now = total("in_orbit_end_of_year", breakdown, best, now_kinds, last)
        if not now:
            return None
        return (best, pct(total("entered_orbit", breakdown, best, ever_kinds), ever_whole), pct(now, now_whole))

    out["missions"] = largest_now("purpose_group", ("payload_working", "payload_inactive"), ("payload",), pay_ever, pay_now)
    orb = largest_now("orbit_class", up_kinds, ("payload", "rocket_stage", "debris", "component"), all_ever,
                      out["in_orbit"])
    out["orbits"] = (ORBIT_NAMES.get(orb[0], orb[0]),) + orb[1:] if orb else None

    # Constellations: the share of satellites ever launched, and of working satellites now, in one
    cons = groups("constellation")
    c_ever = sum(total("entered_orbit", "constellation", g, ("payload",)) for g in cons)
    c_now = sum(total("in_orbit_end_of_year", "constellation", g, ("payload_working",), last) for g in cons)
    if c_ever and pay_ever and w[-1]:
        out["constellations"] = (pct(c_ever, pay_ever), pct(c_now, w[-1]))

    # Satellite systems: satellites launched for them since 1957, and working now
    sy = groups("satellite_system")
    s_ever = sum(total("entered_orbit", "satellite_system", g, ("payload",)) for g in sy)
    s_now = sum(total("in_orbit_end_of_year", "satellite_system", g, ("payload_working",), last) for g in sy)
    if s_ever:
        out["systems"] = (len(sy), s_ever, s_now)

    # Space junk (owner, 22 Dec 2026: so it cannot read as junk shrinking): what is up now against its peak year, its
    # share of everything in orbit, and how much working satellites grew since that peak
    junk = [i[j] + r[j] + d[j] for j in range(len(years))]
    if out["in_orbit"] and max(junk):
        p = max(range(len(years)), key=lambda j: (junk[j], -years[j]))
        out["junk"] = {"latest": junk[-1], "peak_year": years[p], "peak": junk[p], "share": junk[-1] / out["in_orbit"],
                       "working_peak": w[p], "working_latest": w[-1]}


# ---------------------------------------------------------------------------------------------------------- drawing
def share_words(x):
    """A share in words where a simple fraction is close (within 3 points), else a percentage. Above a half up to 55%
    reads "just over half" (owner, 22 Dec 2026, site-wide; the same rule as explore_ui.share_of)."""
    if 0.5 < x <= 0.55:
        return "just over half"
    for frac, word in ((1 / 4, "a quarter"), (1 / 3, "a third"), (1 / 2, "half"), (2 / 3, "two thirds"),
                       (3 / 4, "three quarters")):
        if abs(x - frac) <= 0.03:
            return word
    return f"{round(100 * x)}%"


def fold(k):
    """A growth factor in words: "5-fold", or "more than 5-fold" when it is not close to a whole number."""
    whole = int(k)
    return f"{whole}-fold" if k - whole < 0.05 else f"more than {whole}-fold"


def junk_fact(jk):
    """The Space junk row: junk still up against its peak year, its share of what is in orbit, and (when working
    satellites at least doubled since that peak) why that share is lower than it was."""
    b = lambda v: f"<b>{v}</b>"
    latest, peak, py = jk["latest"], jk["peak"], jk["peak_year"]
    if latest >= peak:
        line = f"{b(n(latest))} pieces of junk are still up, the most ever; they're {b(share_words(jk['share']))} of what's in orbit"
        return line
    where = "close to" if latest >= 0.9 * peak else "down from"
    line = (f"{b(n(latest))} pieces of junk are still up, {where} the {py} peak of {b(n(peak))}; they're "
            f"{b(share_words(jk['share']))} of what's in orbit")
    if jk["working_peak"] and jk["working_latest"] >= 2 * jk["working_peak"]:
        line += f" only because working satellites grew {b(fold(jk['working_latest'] / jk['working_peak']))} since {py}"
    return line


def icon(key, cls):
    return f'<svg class="lico {cls}" viewBox="0 0 24 24" aria-hidden="true">{ICON[key]}</svg>'


def _chart(hist, narrow):
    """The main chart as SVG: above the ground line, objects in orbit at the end of each year by kind; below it,
    everything that has come down so far. Real yearly figures joined by straight lines."""
    years, rows = hist["years"], hist["rows"]
    N = len(years)
    W, H, L, R, T, B = (360, 300, 8, 8, 30, 26) if narrow else (1000, 440, 46, 150, 28, 28)
    up = [sum(row[:4]) for row in rows]
    dn = [row[4] for row in rows]
    mu, md = max(max(up), 1), max(max(dn), 1)
    k = (H - T - B) / (mu + md)
    mid = T + mu * k
    x = lambda j: L + (W - L - R) * j / max(N - 1, 1)
    out = [f'<svg class="lc-svg {"narrow" if narrow else "wide"}" viewBox="0 0 {W} {H}" data-x0="{L}" data-x1="{W - R}" '
           f'aria-hidden="true">']
    base = [0] * N
    labels = []
    for c, (key, name) in enumerate(KINDS):
        top = [b + row[c] for b, row in zip(base, rows)]
        pts = " ".join(f"{x(j):.1f},{mid - top[j] * k:.1f}" for j in range(N))
        back = " ".join(f"{x(j):.1f},{mid - base[j] * k:.1f}" for j in reversed(range(N)))
        out.append(f'<polygon class="lc-a {key}" points="{pts} {back}"/>')
        labels.append([name, rows[-1][c], mid - (base[-1] + top[-1]) / 2 * k])
        base = top
    pts = " ".join(f"{x(j):.1f},{mid + dn[j] * k:.1f}" for j in range(N))
    out.append(f'<polygon class="lc-a down" points="{x(0):.1f},{mid:.1f} {pts} {x(N - 1):.1f},{mid:.1f}"/>')
    out.append(f'<line class="lc-ground" x1="{L}" x2="{W - R}" y1="{mid:.1f}" y2="{mid:.1f}"/>')
    if not narrow:
        labels.sort(key=lambda t: t[2])
        for a in range(1, len(labels)):
            labels[a][2] = max(labels[a][2], labels[a - 1][2] + 34)
        for name, v, y in labels:
            out.append(f'<text class="lc-lb" x="{W - R + 10}" y="{y:.1f}">{n(v)}</text>'
                       f'<text class="lc-lbm" x="{W - R + 10}" y="{y + 15:.1f}">{name}</text>')
        yd = mid + dn[-1] * k
        out.append(f'<text class="lc-lb" x="{W - R + 10}" y="{yd - 12:.1f}">{n(dn[-1])}</text>'
                   f'<text class="lc-lbm" x="{W - R + 10}" y="{yd + 3:.1f}">came down</text>')
        out.append(f'<text class="lc-lbm" x="{L + 4}" y="{mid - 8:.1f}">in orbit</text>'
                   f'<text class="lc-lbm" x="{L + 4}" y="{mid + 18:.1f}">came down, so far</text>')
        for yr in MARKED:
            if yr in years:
                j = years.index(yr)
                px, py = x(j), mid - up[j] * k
                out.append(f'<line class="lc-mark" x1="{px:.1f}" x2="{px:.1f}" y1="{py - 4:.1f}" y2="{py - 46:.1f}"/>'
                           f'<text class="lc-lb" x="{px - 4:.1f}" y="{py - 62:.1f}" text-anchor="end">{yr}</text>'
                           f'<text class="lc-lbm" x="{px - 4:.1f}" y="{py - 48:.1f}" text-anchor="end">{esc(NOTES[yr])}</text>')
    else:
        out.append(f'<text class="lc-lb" x="{L + 2}" y="{T - 12}">{n(up[-1])} <tspan class="lc-lbm">in orbit now</tspan></text>'
                   f'<text class="lc-lb" x="{L + 2}" y="{H - B - 8}">{n(dn[-1])} <tspan class="lc-lbm">came down</tspan></text>')
    ticks = [y for y in years if y % (20 if narrow else 10) == 0]
    out.extend(f'<text class="lc-ax" x="{x(years.index(y)):.1f}" y="{H - 8}" text-anchor="middle">{y}</text>' for y in ticks)
    out.append(f'<line class="lc-guide" x1="0" x2="0" y1="{T}" y2="{H - B}" visibility="hidden"/>')
    out.append("</svg>")
    return "".join(out)


def chart(hist):
    """The chart block: the wide and narrow drawings (CSS shows one), the year card's host and its data."""
    years, rows = hist["years"], hist["rows"]
    notes = dict(NOTES)
    if hist.get("launch_peak"):
        py, pn = hist["launch_peak"]
        notes[py] = (notes[py] + "; " if py in notes else "") + f"the most orbital launches in a year ({n(pn)})"
    notes = {str(y): t for y, t in notes.items() if y in years}
    last = rows[-1]
    label = (f"Objects in Earth orbit at the end of each year from {years[0]} to {years[-1]}, by kind, and below the line "
             f"everything that has come down so far. In {years[-1]}: {n(last[0])} working satellites, {n(last[1])} "
             f"inactive satellites, {n(last[2])} rocket stages and {n(last[3])} pieces of debris in orbit; {n(last[4])} "
             "objects have come down. Use the left and right arrow keys to read each year.")
    data = {"first": years[0], "rows": rows, "notes": notes, "labels": [lab for _, lab in KINDS], "down": DOWN_LABEL}
    key = "".join(f'<span><i class="sw {k}"></i>{lab}</span>' for k, lab in KINDS) + \
          '<span><i class="sw down"></i>came down</span>'
    return (f'<div class="lc-chart" id="explore-lifecycle" tabindex="0" role="group" aria-label="{esc(label)}" '
            f'data-lc="{esc(json.dumps(data, separators=(",", ":")))}">'
            + _chart(hist, False) + _chart(hist, True)
            + '<div class="lc-card" id="explore-lifecycle-card" hidden aria-live="polite"></div></div>'
            + f'<div class="legend lc-key">{key}</div>'
            + '<p class="hint lc-how">Point at or tap any year for its figures; with the keyboard, select the chart and '
              'use the arrow keys.</p>')


def _stage_counts(hist, T, drawn):
    """The four stage counts: (icon, colour class, figure, label, href or None, id)."""
    items = []
    if hist and hist.get("ever"):
        items.append(("launches", "all", hist["ever"],
                      "put in orbit since 1957" if hist["ever_source"] == "catalogued" else "entered orbit since 1957",
                      VIEW_HREF["launches"], "ever"))
    from_history = bool(hist and hist.get("rows"))
    working = hist["working"] if from_history else T["w"]
    left = hist["left"] if from_history else T["i"] + T["r"] + T["d"]
    items.append(("working", "w", working, "working now" if from_history else "working satellites tracked now",
                  TRACKER_WORKING, "working"))
    items.append(("junk", "d", left, "left in orbit, out of use" if from_history
                  else "inactive satellites, rocket bodies and debris tracked now", VIEW_HREF["junk"], "left"))
    if hist and hist.get("came_down") is not None:
        items.append(("reentries", "down", hist["came_down"], "came back down",
                      VIEW_HREF["reentries"] if "reentries" in drawn else None, "down"))
    # no line under any figure, so the four sit level (owner, 24 Dec 2026: "remove the text below working now as it
    # means the numbers arent aligned"); the no-public-orbit note is in "How this is counted"
    out = []
    for ic, cls, v, lab, href, key in items:
        inner = f'{icon(ic, cls)}<b>{n(v)}</b><span>{esc(lab)}</span>'
        out.append(f'<a class="lstage {cls}" id="explore-stage-{key}" href="{href}">{inner}</a>' if href
                   else f'<div class="lstage {cls}" id="explore-stage-{key}">{inner}</div>')
    return '<div class="lstages">' + "".join(out) + "</div>"


def _facts(A, hist, T):
    """One fact per view: since 1957 against now where the history allows, else what is in orbit now."""
    h = hist or {}
    b = lambda v: f"<b>{v}</b>"
    f = {}
    if h.get("launches"):
        py, pn = h["launch_peak"]
        f["launches"] = f'{b(n(h["launches"]))} orbital launches since 1957; {b(n(pn))} in {py}, the most in a year'
    elif A.get("sites"):
        f["launches"] = f'{b(len(A["sites"]))} launch sites put today\'s objects in orbit'
    if h.get("owners_ever"):
        f["countries"] = (f'{b(h["owners_ever"])} countries and organisations have owned a satellite since 1957; '
                          f'{b(h["owners_now"])} have one in orbit now')
    else:
        f["countries"] = f'{b(sum(1 for c in A["countries"] if c["w"]))} countries and organisations own a working satellite'
    if h.get("missions"):
        name, a, z = h["missions"]
        f["missions"] = f'{esc(name)} is {b(a)} of all satellites ever launched and {b(z)} of those up now'
    else:
        f["missions"] = f'{b(len(A["missions"]))} kinds of mission'
    if h.get("orbits"):
        name, a, z = h["orbits"]
        f["orbits"] = f'{esc(name)}: {b(a)} of everything put in orbit since 1957, {b(z)} of what is up now'
    else:
        low = next((o for o in A["orbits"] if o["name"] == "LEO"), None)
        if low:
            f["orbits"] = f'{b(n(low["w"]))} working satellites are in low Earth orbit'
    if h.get("constellations"):
        a, z = h["constellations"]
        f["constellations"] = f'{b(a)} of all satellites ever launched belong to a constellation; {b(z)} of those working now do'
    else:
        f["constellations"] = f'{b(len(A["constellations"]))} constellations'
    if h.get("systems"):
        k, ever, now = h["systems"]
        f["systems"] = f'{b(n(ever))} satellites launched for {k} systems since 1957; {b(n(now))} work now'
    else:
        f["systems"] = f'{b(len(A["systems"]))} satellite systems'
    left = h["left"] if h.get("rows") else T["i"] + T["r"] + T["d"]
    if h.get("junk"):
        f["junk"] = junk_fact(h["junk"])
    else:
        f["junk"] = f'{b(n(left))} inactive satellites, rocket bodies and pieces of debris tracked now'
    RX = A.get("reentries")
    if h.get("came_down") is not None and h.get("ever"):
        line = f'{b(n(h["came_down"]))} of {b(n(h["ever"]))} objects have come down'
        if h.get("came_down_year"):
            yr, cnt = h["came_down_year"]
            line += f'; {b(n(cnt))} in {yr}'
        f["reentries"] = line
    elif RX:
        f["reentries"] = (f'{b(n(RX["recent_count"]))} objects came down in the last 12 months' if "recent_count" in RX
                          else f'{b(n(RX["total"]))} objects have come down')
    return f


def render(A, hist):
    """The landing page's fragment (class names not yet prefixed). A: explore_data.build_explore()'s result, with
    "reentries" set when the Re-entries view is drawn; hist: figures()'s result or None."""
    T = A["totals"]
    drawn = set(VIEW_HREF) - ({"reentries"} if not A.get("reentries") else set())
    h = hist or {}
    if h.get("ever") and h.get("in_orbit") is not None:
        title = "Everything put in orbit since 1957, and what became of it"
        lede = (f'Since Sputnik 1, <b>{n(h["ever"])}</b> objects have been catalogued in orbit. '
                f'<b>{n(h["in_orbit"])}</b> are still up, <b>{n(h["working"])}</b> of them working satellites; '
                f'<b>{n(h["came_down"])}</b> have come back down.')
    else:
        title = "Explore what is in orbit"
        lede = (f'<b>{n(A["tracked"])}</b> tracked objects are in orbit, <b>{n(T["w"])}</b> of them working satellites.'
                + (f' Since 1957, <b>{n(h["came_down"])}</b> objects have come back down.' if h.get("came_down") else ""))
    facts = _facts(A, hist, T)
    stages = []
    for sid, head, sub, views in STAGES:
        rows = [FLEETS_SLOT] if sid == "work" else []
        if sid == "left":
            stages.append(NOW_SLOT)
        for v in views:
            if v not in drawn or v not in facts:
                continue
            soon = "<!--fx-soon-->" if v == "reentries" else ""   # run_app.py: "N coming down soon" (D-077)
            rows.append(f'<a class="lrow" id="explore-view-{v}" href="{VIEW_HREF[v]}">{icon(v, sid)}'
                        f'<strong class="lname">{VIEW_NAME[v]}</strong><span class="lfact">{facts[v]}{soon}</span></a>')
        if rows:
            stages.append(f'<section class="lstage-group" id="explore-stage-group-{sid}"><h2 class="lhead">{head}'
                          f'<small>{sub}</small></h2><div class="lrows">{"".join(rows)}</div></section>')
    credits = list(h.get("attribution") or [])
    credits.append("Objects tracked now: USSPACECOM via Space-Track.org; owners and operators: GCAT "
                   "(J. McDowell, planet4589.org), CC BY 4.0")
    if h.get("rows") and h.get("no_public_orbit") and "Public orbits: USSPACECOM via Space-Track.org" not in credits:
        credits.insert(0, "Public orbits: USSPACECOM via Space-Track.org")
    # the no-public-orbit note (owner, 22 Dec 2026; no longer under the figure since 24 Dec), else both working counts
    tracked_note = ""
    if h.get("rows") and h.get("no_public_orbit"):
        note = no_orbit_note(h["no_public_orbit"])
        tracked_note = f" The working count {note.replace('including', 'includes', 1)}."
    elif h.get("rows"):
        tracked_note = (f" GCAT counts {n(h['working'])} satellites as working now; the tracker, which shows only "
                        f"objects with a public orbit from Space-Track, has {n(T['w'])}.")
    how = ("<details class=\"lhow\"><summary>How this is counted</summary><p>The history counts every object in GCAT's "
           "standard catalogue, which matches the US satellite catalogue, from GCAT's launch and descent dates. An object "
           "counts as in orbit on 31 December of each year from the year it entered orbit until it came down; the last "
           "year is counted to date. Debris is dated from the break-up that made it, and includes parts shed at launch. "
           "A satellite is working when GCAT lists it as still operating, so these counts can differ a little from the "
           "tracker's, which follow the latest orbit data." + tracked_note + " Junk is inactive satellites, rocket stages and "
           "debris. The comparisons count satellites by their owner at launch.</p></details>") if h.get("rows") else ""
    body = ('<h1 class="ptitle">' + title + '</h1><p class="plede">' + lede + "</p>"
            + (chart(hist) if h.get("rows") else "")
            + _stage_counts(hist, T, drawn)
            + "".join(stages)
            + how
            + '<p class="srcline">' + esc("; ".join(credits)) + ".</p>")
    return f'<div class="frame"><div class="page landing">{body}</div></div>'



def _row(key, stage, name, href, fact):
    return (f'<a class="lrow" id="explore-view-{key}" href="{esc(href)}">{icon(key, stage)}'
            f'<strong class="lname">{name}</strong><span class="lfact">{fact}</span></a>')


def live_rows(data, at):
    """{slot: HTML} for the rows of what joined In orbit with the menu by topic (D-147), in the page's own row style:
    Fleets and Space stations at the head of "At work", and a group of their own, "On the move", for Close passes, Orbit changes and Orbit history.
    Each row is drawn only while its page is, with a figure the app already holds: the Fleets section's own counts,
    the stations the tracker's filter shows, and the two figures the Events page gave (app/core/events_entry.py)."""
    from app.core import events_entry
    from app.core.explore_render import _prefix
    b = lambda v: f"<b>{v}</b>"
    work, now = [], []
    store = data.get("fleet_pages")
    if store is not None:
        groups = len(store.fleets)
        fact = f'{b(n(groups))} constellations and satellite systems'
        if store.operators:
            fact += f', and {b(n(len(store.operators)))} operators'
        work.append(_row("fleets", "work", "Fleets", "/fleets", fact + ", each with a page of its own"))
    stations = data.get("fleet_stations") or {}
    said = f'{b(n(stations["working"]))} working now, ' if stations.get("working") else ""
    work.append(_row("stations", "work", "Space stations", stations.get("href") or "/sat_visualisation?stations=1",
                     said + ("live on the globe" if said else "The ISS, Tiangong and the crews on board, live on the globe")))
    # a row for each page that is drawn, with its figure when the app holds one: a page is never left without its row
    drawn = data.get("explore_html", {})
    close = events_entry.close_passes_card(data, at)
    if "close-passes" in drawn:
        now.append(_row("close", "now", "Close passes", "/in-orbit/close-passes",
                        f'{b(close["figure"])} {esc(close["label"])}' if close else "Which satellites pass near each other, and how near"))
    moves = events_entry.orbit_changes_card(data)
    if "orbit-changes" in drawn:
        now.append(_row("changes", "now", "Orbit changes", "/in-orbit/orbit-changes",
                        f'{b(moves["figure"])} {esc(moves["label"])}' if moves else "Satellites that raised, lowered or moved their orbit"))
        if "orbit-history" in drawn:   # the second tab of Orbit changes, two presses from the bar this way
            now.append(_row("history", "now", "Orbit history", "/in-orbit/orbit-history", "One satellite’s height and orbit over time, and when it moved"))
    group = (f'<section class="lstage-group" id="explore-stage-group-now"><h2 class="lhead">On the move'
             f'<small>what is passing close, and which satellites have changed orbit</small></h2><div class="lrows">{"".join(now)}</div></section>') if now else ""
    return {FLEETS_SLOT: _prefix("".join(work)), NOW_SLOT: _prefix(group)}
