"""Explore > Orbits, the Now tab (D-109, the owner's picks of 22 Dec 2026).

Today's to-scale Earth drawing and its colours, each band's working-satellite number in its band's colour, with the
right-hand labels kept clear of the curved geostationary arc; today's working-satellites-by-altitude chart, cleaned up;
and every tracked object by orbit band as grouped bars (one bar per kind). Finding sentences are computed here.

Returns HTML with unprefixed class names (app/core/explore_render.render() prefixes them "x-").
"""
from __future__ import annotations

import math

from app.core import explore_ui as ui
from app.helper.helper__app_data import ORBIT_CLASSES, ORBIT_NAMES

LOW, MED, GSYN, GSTAT, VHIGH = ORBIT_CLASSES   # the data's orbit_class codes (D-067)
esc, n = ui.esc, ui.n
KEYS = "wird"
EARTH_KM, GEO_KM = 6371, 35786
# how a band reads inside a sentence ("Outside low orbit and the geostationary ring, ...")
PHRASE = {LOW: "low orbit", MED: "medium Earth orbit", GSYN: "the geosynchronous orbits", GSTAT: "the geostationary ring",
          VHIGH: "very high orbits"}
# font sizes of the drawing's text in viewBox units, as the stylesheets set them (wide: assets/08_explore.css; narrow:
# assets/08_explore_countries_orbits.css)
FS = {"olab": (17, 15), "osub": (14, 14), "onum": (26, 21)}


def arc_x(radius: float, cy: float, y: float) -> float:
    """The x of a circle centred on (0, cy) at height y: where the geostationary arc is at that height."""
    return math.sqrt(max(radius * radius - (y - cy) ** 2, 0.0))


def clear_of_arc(radius: float, cy: float, baseline: float, size: float, margin: float = 12) -> float:
    """The x at which right-aligned text on this baseline ends, `margin` short of the arc along the text's whole height
    (the arc bends left away from the middle, so the line's edge farthest from the middle decides)."""
    edge = baseline - 0.8 * size if baseline < cy else baseline + 0.25 * size
    return arc_x(radius, cy, edge) - margin


def nice_step(top: float, ticks: int = 5) -> int:
    """An even tick step (1, 2 or 5 times a power of ten) giving at most `ticks` steps up to `top`."""
    if top <= 0:
        return 1
    raw = top / ticks
    p = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 5, 10):
        if m * p >= raw:
            return max(int(m * p), 1)
    return int(10 * p)


def drawing(oc: dict, narrow: bool = False) -> str:
    """Earth and the orbit bands to scale (today's drawing and colours, D-059)."""
    w, h, k = (380, 250, 0.00875) if narrow else (1000, 300, 0.0212)
    cy = h / 2
    R = lambda alt: (EARTH_KM + alt) * k
    ring = R(GEO_KM)
    cid = "oclipn" if narrow else "oclip"
    fs = {key: v[1 if narrow else 0] for key, v in FS.items()}
    out = [f'<svg class="chart orbit {"narrow" if narrow else "wide"}" viewBox="0 0 {w} {h}" role="img" aria-label="Earth and the orbit bands, drawn to scale">',
           f'<defs><clipPath id="{cid}"><rect width="{w}" height="{h}"/></clipPath></defs><g clip-path="url(#{cid})">',
           f'<circle class="band meo" cx="0" cy="{cy}" r="{ring:.1f}"/>',
           f'<circle class="band leo" cx="0" cy="{cy}" r="{R(2000):.1f}"/>',
           f'<circle class="earth" cx="0" cy="{cy}" r="{R(0):.1f}"/>',
           f'<circle class="ring" cx="0" cy="{cy}" r="{ring:.1f}"/></g>',
           f'<text class="earthlabel" x="{R(0) / 2:.0f}" y="{cy + 5}" text-anchor="middle">{"" if narrow else "Earth"}</text>']
    y_lab, y_sub, y_num, y_cap = 34, 54, h - 44, h - 20

    def lab(key, x, title, sub, count, anchor="start"):
        xs = {"olab": x, "osub": x, "onum": x, "cap": x}
        if anchor == "end":   # the right-hand labels: each line ends short of the arc at its own height
            xs = {"olab": clear_of_arc(ring, cy, y_lab, fs["olab"]), "osub": clear_of_arc(ring, cy, y_sub, fs["osub"]),
                  "onum": clear_of_arc(ring, cy, y_num, fs["onum"]), "cap": clear_of_arc(ring, cy, y_cap, fs["osub"])}
        out.append(f'<text class="olab {key}" x="{xs["olab"]:.0f}" y="{y_lab}" text-anchor="{anchor}">{title}</text>'
                   f'<text class="osub" x="{xs["osub"]:.0f}" y="{y_sub}" text-anchor="{anchor}">{sub}</text>'
                   f'<text class="onum {key}" x="{xs["onum"]:.0f}" y="{y_num}" text-anchor="{anchor}">{n(count)}</text>'
                   f'<text class="osub" x="{xs["cap"]:.0f}" y="{y_cap}" text-anchor="{anchor}">{"working" if narrow else "working satellites"}</text>')
    geo_w = oc[GSTAT]["w"] + oc[GSYN]["w"]
    if narrow:
        lab("leo", 6, "Low", "to 2,000 km", oc[LOW]["w"])
        lab("meo", R(9000), "Medium", "to 34,700 km", oc[MED]["w"], "middle")
        lab("geo", 0, "Geosynchronous ring", "35,786 km", geo_w, "end")
    else:
        lab("leo", R(0) + 6, "Low Earth orbit", "up to 2,000 km", oc[LOW]["w"])
        lab("meo", R(12000), "Medium Earth orbit", "2,000 to 34,700 km", oc[MED]["w"])
        lab("geo", 0, "Geostationary and geosynchronous", "35,786 km", geo_w, "end")
    for alt, name in ((420, "ISS"), (20200, "GPS")) if narrow else ((420, "ISS, 420 km"), (20200, "GPS, 20,200 km")):
        x = R(alt)
        out.append(f'<circle class="pin" cx="{x:.1f}" cy="{cy}" r="4"/><text class="note" x="{x + 8:.1f}" y="{cy + 22}">{name}</text>')
    out.append("</svg>")
    return "".join(out)


def drawing_finding(oc: dict, working: int) -> str:
    leo = oc[LOW]["w"]
    share = leo / working if working else 0
    held = ("almost every working satellite" if share >= 0.9 else "most working satellites" if share > 0.5
            else ui.share_of(leo, working, "working satellites"))
    return f"Low Earth orbit is a thin shell, but it holds {held}"


def _bin_km(a: dict, i: float) -> float:
    return a["lo"] * (a["hi"] / a["lo"]) ** (i / len(a["bins"]))


def altitude_finding(a: dict) -> str:
    bins = a["bins"]
    if not any(bins):
        return "Working satellites by altitude"
    peak = bins.index(max(bins))
    top = a.get("peak_constellation")
    if top and top["name"] == "Starlink" and 2 * top["n"] > bins[peak]:
        return "Starlink's shells are the busiest place in space"
    span = f"{n(int(round(_bin_km(a, peak), -1)))} to {n(int(round(_bin_km(a, peak + 1), -1)))} km"
    if top and 2 * top["n"] > bins[peak]:
        return f"{esc(top['name'])}, at {span}, is the busiest place in space"
    return f"The busiest altitude is {span}, with {n(bins[peak])} working satellites"


def altitude_chart(a: dict, narrow: bool = False) -> str:
    """Working satellites by mean altitude on a log axis (today's chart): even ticks, a faint grid, four notes."""
    bins, lo, hi = a["bins"], a["lo"], a["hi"]
    w, h, l, b, t = (380, 260, 40, 28, 22) if narrow else (1000, 300, 48, 30, 26)
    xs = lambda km: l + (w - l - 8) * math.log(km / lo) / math.log(hi / lo)
    mx = max(max(bins), 1)
    step = nice_step(mx, 4 if narrow else 5)
    top = math.ceil(mx / step) * step
    ys = lambda v: h - b - (h - b - t) * v / top
    out = [f'<svg class="chart altc {"narrow" if narrow else "wide"}" viewBox="0 0 {w} {h}" role="img" aria-label="Working satellites by altitude">']
    for v in range(0, top + 1, step):
        out.append(f'<line class="fgrid" x1="{l}" x2="{w - 8}" y1="{ys(v):.1f}" y2="{ys(v):.1f}"/>'
                   f'<text class="tick" x="{l - 6}" y="{ys(v) + 4:.1f}" text-anchor="end">{n(v)}</text>')
    for km in ((500, 2000, 10000, 35786) if narrow else (200, 500, 1000, 2000, 5000, 10000, 20000, 35786)):
        out.append(f'<text class="tick" x="{xs(km):.1f}" y="{h - 9}" text-anchor="middle">{n(km)} km</text>')
    for i, v in enumerate(bins):
        k0, k1 = _bin_km(a, i), _bin_km(a, i + 1)
        x0, x1 = xs(k0), xs(k1)
        if v:
            hh = max((h - b - t) * v / top, 1.2)
            out.append(f'<rect class="seg w" x="{x0 + 0.8:.1f}" y="{h - b - hh:.1f}" width="{max(x1 - x0 - 1.6, 1):.1f}" height="{hh:.1f}" rx="1"/>')
        out.append(f'<rect class="hit" x="{x0:.1f}" y="{t}" width="{x1 - x0:.1f}" height="{h - b - t}" '
                   f'data-tip="{n(int(round(k0, -1)))} to {n(int(round(k1, -1)))} km|{n(v)} working satellites"/>')
    peak = bins.index(max(bins))
    pc = a.get("peak_constellation")
    starlink_peak = bool(pc and pc["name"] == "Starlink")
    starlink_km = _bin_km(a, peak + 0.5) if starlink_peak else 550
    notes = ((starlink_km, "Starlink shells", 0, 0), (1200, "OneWeb", 110 if narrow else 150, 0),
             (20200, "Navigation", 160 if narrow else 190, 1), (GEO_KM, "Geostationary", 120 if narrow else 150, 1))
    for km, label, dy, end in notes:
        x = xs(km)
        # the Starlink note sits at the busiest bar's top: its text starts clear of that bar's right edge
        tx = xs(_bin_km(a, peak + 1)) + 5 if km == starlink_km and starlink_peak else (x - 6 if end else x + 6)
        out.append(f'<line class="mark" x1="{x:.1f}" x2="{x:.1f}" y1="{t + dy + 2}" y2="{h - b}"/>'
                   f'<text class="note" x="{tx:.1f}" y="{t + dy + 12}" text-anchor="{"end" if end else "start"}">{label}</text>')
    out.append("</svg>")
    return "".join(out)


def bands_finding(oc: dict) -> str:
    """Where junk (inactive satellites, rocket bodies and debris) outnumbers working satellites."""
    held = [c for c in ORBIT_CLASSES if oc[c]["t"] and oc[c]["w"] >= oc[c]["i"] + oc[c]["r"] + oc[c]["d"]]
    occupied = [c for c in ORBIT_CLASSES if oc[c]["t"]]
    if not held:
        return "Junk outnumbers working satellites in every orbit band"
    if held == occupied:
        return "Working satellites outnumber junk in every orbit band"
    return f"Outside {ui.and_list([PHRASE[c] for c in held])}, junk outnumbers working satellites"


def grouped_bars(oc: dict, flt) -> str:
    """One row per band, one bar per kind, on one linear scale; a row opens the band in the tracker."""
    mx = max(max(oc[c][k] for k in KEYS) for c in ORBIT_CLASSES) or 1
    out = ['<div class="gbands">']
    for c in ORBIT_CLASSES:
        r = oc[c]
        tip = "|".join([ORBIT_NAMES[c]] + [f"{n(r[k])} {ui.KINDS[k].lower()}" for k in KEYS] + [f"{n(r['t'])} in all"])
        bars = "".join(f'<span class="gbar"><i class="gb {k}" style="width:{max(100 * r[k] / mx, 0.3):.2f}%"></i>'
                       f'<span class="gv">{n(r[k])}</span></span>' for k in KEYS)
        out.append(f'<a class="grow" id="band-{c}" href="{flt(orbit=c, status="All", types="all")}" data-tip="{esc(tip)}">'
                   f'<span class="gl"><b>{ORBIT_NAMES[c]}</b><span>{n(r["t"])} objects</span></span><span class="gbs">{bars}</span></a>')
    return "".join(out) + "</div>"


def page_parts(A: dict, flt) -> dict:
    """{finding, sub, now}: the page head's sentences (HTML) and the Now pane."""
    T = A["totals"]
    oc = {r["name"]: r for r in A["orbits"]}
    leo_w = oc[LOW]["w"]
    he = A.get("highly_elliptical", {})
    he_t = sum(he.get(k, 0) for k in KEYS)
    finding = esc(ui.sentence(ui.share_of(leo_w, T["w"], "working satellites"))) + " fly within 2,000 km of the ground"
    from app.core.explore_panels import now_caveat, tied   # why the Over time tab's total differs
    sub = f'{n(leo_w)} of {n(T["w"])} working {tied("satellites", now_caveat(A, "orbits"), ".")}'   # the figures only: the finding already says it (owner, 22 Dec)
    now = (ui.panel(drawing_finding(oc, T["w"]), drawing(oc) + drawing(oc, True),
                    cap="Drawn to scale from the Earth's centre. Each number counts the working satellites in that band.",
                    method=(f'Geostationary and geosynchronous satellites share one ring: they fly at the same height. '
                            f'Geostationary ones stay over one spot on the equator; the others drift or swing north and south. '
                            f'{n(oc[GSTAT]["t"])} geostationary and {n(oc[GSYN]["t"])} geosynchronous objects; the bars below count them separately. '
                            f'{n(he_t)} objects, {n(he.get("w", 0))} of them working satellites, fly highly elliptical orbits: '
                            f'they come close at one end and swing far out at the other, so they cross these bands. They are counted by their period.'),
                    pid="orbits-drawing")
           + ui.panel(altitude_finding(A["alt"]), altitude_chart(A["alt"]) + altitude_chart(A["alt"], True),
                      cap="Height is stretched so the low orbits can be read. Point at a bar for its figures.",
                      method=("Altitude is the average of each orbit's highest and lowest points, in 64 bands on a "
                              f"stretched (logarithmic) scale from {n(int(A['alt']['lo']))} to {n(int(A['alt']['hi']))} km. "
                              "The busiest band is named after the constellation most of its satellites belong to (CelesTrak's groups)."),
                      pid="orbits-altitude")
           + ui.panel(bands_finding(oc), grouped_bars(oc, flt), legend=ui.kind_chips(KEYS),
                      cap="Point at a band for its figures; select it to see its objects on the globe.",
                      method=("Junk here means inactive satellites, rocket bodies and debris together. Every bar is drawn "
                              "to the same scale. Orbit bands as SatTrack applies them; definitions and sources in the FAQ."),
                      pid="orbits-bands")
           + '<p class="srcline">Orbits from USSPACECOM via Space-Track.org; whether a satellite works from GCAT '
             '(J. McDowell, planet4589.org). Constellation groups: CelesTrak (Dr T.S. Kelso).</p>')
    return {"finding": finding, "sub": sub, "now": now}
