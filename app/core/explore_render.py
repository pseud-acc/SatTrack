"""Draws the Explore views as HTML fragments (D-059, the owner's choices of 29 Nov 2026).

Ported from the generator of the mockups the owner chose from, so the pages are what was agreed. Its figures and
links are tested (tests/app/test_explore.py); restyling it to the repo's conventions is recorded follow-up work.

render(agg, topo) -> {view: html}. agg is app/core/explore_data.build_explore()'s result; topo is the world outline
(app/core/data/world_110m.json: world-atlas 2.0.2 countries-110m, from Natural Earth, public domain). Every name is
escaped; class names are prefixed "x-" afterwards so they cannot meet Bootstrap's.
"""
import html, math, re
from collections import Counter as C_
from urllib.parse import quote as _q

from app.core import explore_ui as ui
from app.helper.helper__app_data import ORBIT_CLASSES, ORBIT_NAMES

LOW, MED, GSYN, GSTAT, VHIGH = ORBIT_CLASSES   # the data's orbit_class codes (D-067)

TR = "/sat_visualisation"
CARD = {"Countries": "/explore/countries", "Launches": "/explore/launches", "Orbits": "/explore/orbits",
        "Constellations": "/explore/constellations", "Satellite systems": "/explore/systems",
        "Missions and operators": "/explore/missions", "Space junk": "/explore/junk", "Re-entries": "/events/reentries"}


def flt(**kw):
    """A tracker link that opens with these filters set (run_app.py reads them)."""
    return html.escape(TR + "?" + "&".join(f"{k}={_q(str(v))}" for k, v in kw.items()))


def ha(row):
    return f' href="{row["href"]}"' if row.get("href") else ""


def _prefix(fragment):
    return re.sub(r'class="([^"]*)"', lambda m: 'class="' + " ".join("x-" + c for c in m.group(1).split()) + '"', fragment)


def render(A, topo):
    esc = html.escape
    n = lambda v: f"{v:,}"
    # ---------------------------------------------------------------- map (Equal Earth)
    W = 1000.0
    SC = W / (2 * 2.7354)


    def raw(lon, lat):
        lam, phi = math.radians(lon), math.radians(lat)
        p2 = phi * phi; p4 = p2 * p2
        x = lam * (0.8707 - 0.131979 * p2 + p4 * (-0.013791 + p4 * (0.003971 * p2 - 0.001529 * p4)))
        y = phi * (1.007226 + p2 * (0.015085 + p4 * (-0.044475 + 0.028874 * p2 - 0.005916 * p4)))
        return x, y


    YTOP = raw(0, 84)[1]
    H = (YTOP - raw(0, -58)[1]) * SC


    def proj(lon, lat):
        x, y = raw(lon, max(lat, -58))
        return W / 2 + x * SC, (YTOP - y) * SC


    sx, sy = topo["transform"]["scale"]; tx, ty = topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0; pts = []
        for dx, dy in arc:
            x += dx; y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)


    def ring_path(ring):
        pts = []
        for i in ring:
            a = arcs[i] if i >= 0 else arcs[~i][::-1]
            pts.extend(a if not pts else a[1:])
        lons = [q[0] for q in pts]
        if max(lons) - min(lons) > 180:
            pts = [(180.0 if q[0] < 0 else q[0], q[1]) for q in pts]
        return "M" + "L".join(f"{px:.1f},{py:.1f}" for px, py in (proj(*p) for p in pts)) + "Z"


    shapes = {}
    for g in topo["objects"]["countries"]["geometries"]:
        if g["properties"]["name"] == "Antarctica":
            continue
        polys = [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]
        shapes[g["properties"]["name"]] = "".join(ring_path(r) for poly in polys for r in poly)

    ALIAS = {"United States": "United States of America", "Russian Federation": "Russia", "Türkiye": "Turkey",
             "Korea, Republic of": "South Korea", "Republic of Korea": "South Korea", "Czech Republic": "Czechia"}
    byname = {}
    offmap = []
    for c in A["countries"]:
        key = ALIAS.get(c["name"], c["name"])
        if key in shapes:
            byname[key] = c
        else:
            offmap.append(c)
    BINS = [(1000, "b4", "1,000 or more"), (100, "b3", "100 to 999"), (10, "b2", "10 to 99"), (1, "b1", "1 to 9")]


    def bin_of(v):
        for lo, cls, _ in BINS:
            if v >= lo:
                return cls
        return "b0"


    def choropleth(tips=True):
        out = [f'<svg class="map" viewBox="0 0 {W:.0f} {H:.0f}" role="img" aria-label="World map shaded by working satellites per owner country">']
        for name, dpath in shapes.items():
            c = byname.get(name)
            w = c["w"] if c else 0
            tip = (f' data-tip="{esc(name)}|{n(w)} working|{n(c["i"])} inactive · {n(c["r"])} rocket bodies · {n(c["d"])} debris"'
                   if c and tips else (f' data-tip="{esc(name)}|No objects on record"' if tips else ""))
            out.append(f'<path class="land {bin_of(w)}" d="{dpath}"{tip}/>')
        out.append("</svg>")
        return "".join(out)


    LAND = "".join(shapes.values())


    def site_map(labels=True, top=None):
        out = [f'<svg class="map" viewBox="0 0 {W:.0f} {H:.0f}" role="img" aria-label="World map of launch sites, sized by objects still in orbit">',
               f'<path class="land b0" d="{LAND}"/>']
        sites = A["sites"][:top] if top else A["sites"]
        mx = sites[0]["n"]
        placed = []; labs = []
        for s in sorted(sites, key=lambda s: -s["n"]):
            x, y = proj(s["lon"], s["lat"])
            r = max(3.0, 34 * math.sqrt(s["n"] / mx))
            tip = f' data-tip="{esc(s["name"])}, {esc(s["country"] or "")}|{n(s["n"])} objects in orbit|{n(s["w"])} working satellites"' if labels else ""
            out.append(f'<circle class="site" cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"{tip}/>')
            if labels and len(placed) < 7 and all(abs(x - px) > 90 or abs(y - py) > 60 for px, py in placed):
                placed.append((x, y))
                below = y - r - 6 < 18
                labs.append(f'<text class="maplabel" x="{x:.1f}" y="{(y + r + 18) if below else (y - r - 6):.1f}" text-anchor="middle">{esc(s["name"])}</text>')
        out.extend(labs)
        out.append("</svg>")
        return "".join(out)


    # ---------------------------------------------------------------- bars
    SEG = [("w", "Working satellites"), ("i", "Inactive satellites"), ("r", "Rocket bodies"), ("d", "Debris")]


    def legend(keys):
        return '<div class="legend">' + "".join(f'<span><i class="sw {k}"></i>{lab}</span>' for k, lab in SEG if k in keys) + "</div>"


    def bar_rows(rows, keys, mx, total_key="t", tag=None):
        out = []
        for r in rows:
            tot = r[total_key] if total_key in r else sum(r[k] for k in keys)
            segs = "".join(f'<span class="seg {k}" style="width:{100 * r[k] / mx:.2f}%"></span>' for k in keys if r.get(k))
            tip = esc(r["name"]) + "|" + "|".join(f"{n(r[k])} {lab.lower()}" for k, lab in SEG if k in keys)
            t = f'<span class="tagc">{esc(tag(r))}</span>' if tag else ""
            out.append(f'<a class="brow"{ha(r)} data-tip="{tip}"><span class="bname">{esc(r["name"])}{t}</span>'
                       f'<span class="btrack">{segs}</span><span class="bval">{n(tot)}</span></a>')
        return "".join(out)


    def table(rows, keys, first="Name", limit=12):
        head = "".join(f"<th>{lab}</th>" for k, lab in SEG if k in keys)
        body = "".join("<tr><td>" + esc(r["name"]) + "</td>" + "".join(f'<td class="num">{n(r[k])}</td>' for k, _ in SEG if k in keys) + "</tr>"
                       for r in rows[:limit])
        return (f'<details class="astable"><summary>View as a table</summary><div class="tscroll"><table><thead><tr><th>{first}</th>{head}</tr></thead>'
                f'<tbody>{body}</tbody></table></div></details>')


    def stats(items):
        return '<div class="stats">' + "".join(f'<div class="stat"><div class="sv">{v}</div><div class="sl">{l}</div></div>' for v, l in items) + "</div>"


    def globe_note(what):
        return f'<p class="hint">Select any {what} to see its objects on the globe.</p>' if what in ("band", "mission", "constellation") else ""


    # ---------------------------------------------------------------- charts in SVG
    def years_chart(narrow=False):
        rows = [r for r in A["years"] if r["name"]]
        y0, y1 = 1958, int(rows[-1]["name"])
        by = {int(r["name"]): r for r in rows}
        mx = max(r["t"] for r in rows)
        top = 3000 if mx <= 3000 else math.ceil(mx / 1000) * 1000
        w, h, l, b, t = (380, 250, 38, 24, 10) if narrow else (1000, 320, 44, 26, 10)
        cw = (w - l - 6) / (y1 - y0 + 1)
        out = [f'<svg class="chart {"narrow" if narrow else "wide"}" viewBox="0 0 {w} {h}" role="img" aria-label="Objects in orbit today by the year they were launched">']
        step = 1000
        for v in range(0, top + 1, step):
            y = h - b - (h - b - t) * v / top
            out.append(f'<line class="grid" x1="{l}" x2="{w}" y1="{y:.1f}" y2="{y:.1f}"/><text class="tick" x="{l - 6}" y="{y + 4:.1f}" text-anchor="end">{n(v)}</text>')
        for yr in range(y0, y1 + 1):
            r = by.get(yr)
            x = l + (yr - y0) * cw
            if yr % (20 if narrow else 10) == 0:
                out.append(f'<text class="tick" x="{x + cw / 2:.1f}" y="{h - 8}" text-anchor="middle">{yr}</text>')
            if not r:
                continue
            yb = h - b
            tip = f'{yr}|{n(r["t"])} objects still in orbit|' + " · ".join(f"{n(r[k])} {lab.lower()}" for k, lab in SEG)
            for k, _ in SEG:
                if r[k]:
                    hh = (h - b - t) * r[k] / top
                    out.append(f'<rect class="seg {k}" x="{x + 1:.1f}" y="{yb - hh:.1f}" width="{max(cw - (1 if narrow else 2), 1):.1f}" height="{max(hh - 1, 0.6):.1f}"/>')
                    yb -= hh
            out.append(f'<rect class="hit" x="{x:.1f}" y="{t}" width="{cw:.1f}" height="{h - b - t}" data-tip="{tip}"/>')
        out.append("</svg>")
        return "".join(out)


    def alt_chart(narrow=False):
        a = A["alt"]; bins = a["bins"]; lo, hi = a["lo"], a["hi"]
        w, h, l, b, t = (380, 260, 40, 28, 22) if narrow else (1000, 300, 44, 30, 26)
        xs = lambda km: l + (w - l - 8) * math.log(km / lo) / math.log(hi / lo)
        mx = max(bins)
        step = 2000 if mx > 2000 else max(math.ceil(mx / 4), 1)
        top = math.ceil(max(mx, 1) / step) * step
        out = [f'<svg class="chart {"narrow" if narrow else "wide"}" viewBox="0 0 {w} {h}" role="img" aria-label="Working satellites by altitude">']
        for v in range(0, top + 1, step):
            y = h - b - (h - b - t) * v / top
            out.append(f'<line class="grid" x1="{l}" x2="{w}" y1="{y:.1f}" y2="{y:.1f}"/><text class="tick" x="{l - 6}" y="{y + 4:.1f}" text-anchor="end">{n(v)}</text>')
        for km in ((200, 1000, 5000, 35786) if narrow else (200, 500, 1000, 2000, 5000, 10000, 20000, 35786)):
            out.append(f'<text class="tick" x="{xs(km):.1f}" y="{h - 9}" text-anchor="middle">{n(km)} km</text>')
        nb = len(bins)
        for i, v in enumerate(bins):
            k0, k1 = lo * (hi / lo) ** (i / nb), lo * (hi / lo) ** ((i + 1) / nb)
            x0, x1 = xs(k0), xs(k1)
            hh = (h - b - t) * v / top
            if v:
                out.append(f'<rect class="seg w" x="{x0 + 1:.1f}" y="{h - b - max(hh, 1.2):.1f}" width="{max(x1 - x0 - (1 if narrow else 2), 1):.1f}" height="{max(hh, 1.2):.1f}"/>')
            out.append(f'<rect class="hit" x="{x0:.1f}" y="{t}" width="{x1 - x0:.1f}" height="{h - b - t}" data-tip="{n(round(k0, -1))} to {n(round(k1, -1))} km|{n(v)} working satellites"/>')
        for km, lab, dy, end in ((550, "Starlink shells", 0, 0), (1200, "OneWeb", 150, 0), (20200, "Navigation" if narrow else "GPS and other navigation", 190 if not narrow else 160, 1), (35786, "Geostationary ring", 150 if not narrow else 120, 1)):
            if narrow and km == 1200: dy = 110
            x = xs(km)
            out.append(f'<line class="mark" x1="{x:.1f}" x2="{x:.1f}" y1="{t + dy + 2}" y2="{h - b}"/>'
                       f'<text class="note" x="{x - 6 if end else x + 6:.1f}" y="{t + dy + 12}" text-anchor="{"end" if end else "start"}">{lab}</text>')
        out.append("</svg>")
        return "".join(out)


    def orbit_diagram(narrow=False):
        oc = {r["name"]: r for r in A["orbits"]}
        w, h, k = (380, 250, 0.00875) if narrow else (1000, 300, 0.0212)
        cy = h / 2
        R = lambda alt: (6371 + alt) * k
        cid = "oclipn" if narrow else "oclip"
        out = [f'<svg class="chart orbit {"narrow" if narrow else "wide"}" viewBox="0 0 {w} {h}" role="img" aria-label="Earth and the orbit bands, drawn to scale">',
               f'<defs><clipPath id="{cid}"><rect width="{w}" height="{h}"/></clipPath></defs><g clip-path="url(#{cid})">',
               f'<circle class="band meo" cx="0" cy="{cy}" r="{R(35786):.1f}"/>',
               f'<circle class="band leo" cx="0" cy="{cy}" r="{R(2000):.1f}"/>',
               f'<circle class="earth" cx="0" cy="{cy}" r="{R(0):.1f}"/>',
               f'<circle class="ring" cx="0" cy="{cy}" r="{R(35786):.1f}"/></g>',
               f'<text class="earthlabel" x="{R(0) / 2:.0f}" y="{cy + 5}" text-anchor="middle">{"" if narrow else "Earth"}</text>']

        def lab(x, title, sub, count, anchor="start"):
            key = {"L": "leo", "M": "meo", "G": "geo"}[title[0]]
            out.append(f'<text class="olab {key}" x="{x:.0f}" y="34" text-anchor="{anchor}">{title}</text>'
                       f'<text class="osub" x="{x:.0f}" y="54" text-anchor="{anchor}">{sub}</text>'
                       f'<text class="onum" x="{x:.0f}" y="{h - 40}" text-anchor="{anchor}">{n(count)}</text>'
                       f'<text class="osub" x="{x:.0f}" y="{h - 20}" text-anchor="{anchor}">{"working" if narrow else "working satellites"}</text>')
        if narrow:
            lab(6, "Low", "to 2,000 km", oc[LOW]["w"])
            lab(R(16000), "Medium", "to 34,700 km", oc[MED]["w"], "middle")
            lab(R(35786) - 8, "Geosynchronous ring", "35,786 km", oc[GSTAT]["w"] + oc[GSYN]["w"], "end")
        else:
            lab(R(0) + 6, "Low Earth orbit", "up to 2,000 km", oc[LOW]["w"])
            lab(R(12000), "Medium Earth orbit", "2,000 to 34,700 km", oc[MED]["w"])
            lab(R(35786) - 12, "Geostationary and geosynchronous", "35,786 km", oc[GSTAT]["w"] + oc[GSYN]["w"], "end")
        for alt, name in ((420, "ISS"), (20200, "GPS")) if narrow else ((420, "ISS, 420 km"), (20200, "GPS, 20,200 km")):
            x = R(alt)
            out.append(f'<circle class="pin" cx="{x:.1f}" cy="{cy}" r="4"/><text class="note" x="{x + 8:.1f}" y="{cy + 22}">{name}</text>')
        out.append("</svg>")
        return "".join(out), oc


    ICON = {  # 24 px line icons, drawn for this page
        "Communications": '<circle cx="9" cy="15" r="2"/><path d="M4.5 15a4.5 4.5 0 0 1 4.5-4.5M1.5 15A7.5 7.5 0 0 1 9 7.5M13 6l5 5M12 12l5.5-5.5a2 2 0 0 1 3 3L15 15"/>',
        "Imaging (optical)": '<rect x="3" y="7" width="18" height="12" rx="2"/><circle cx="12" cy="13" r="3.5"/><path d="M8 7l1.5-2.5h5L16 7"/>',
        "Imaging (radar)": '<path d="M12 20a8 8 0 1 1 8-8"/><path d="M12 16a4 4 0 1 1 4-4"/><path d="M12 12l7 7"/><circle cx="12" cy="12" r="1"/>',
        "Navigation": '<path d="M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/>',
        "Technology and training": '<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4a2 2 0 0 0 1.8-3l-5-9V3"/><path d="M7.5 15h9"/>',
        "Signals intelligence": '<path d="M12 21V11"/><circle cx="12" cy="9" r="2"/><path d="M7.5 13.5a6.5 6.5 0 0 1 0-9M16.5 4.5a6.5 6.5 0 0 1 0 9M4.5 16a10.5 10.5 0 0 1 0-14M19.5 2a10.5 10.5 0 0 1 0 14"/>',
        "Meteorology": '<path d="M7 18a4.5 4.5 0 0 1-.5-9 6 6 0 0 1 11.6 1.5A3.8 3.8 0 0 1 17.5 18z"/>',
        "Scientific studies": '<circle cx="12" cy="12" r="1.6"/><ellipse cx="12" cy="12" rx="10" ry="4"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(120 12 12)"/>',
        "Earth observing science": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
        "Astronomy": '<path d="M4 15l11-6 2 3.5-11 6zM15 9l3-1.6 2 3.5-3 1.6M10 16.500l2 4.500M9 21h6"/>',
        "Missile early warning": '<path d="M12 3l9.500 16.500h-19z"/><path d="M12 10v4.500M12 17v.5"/>',
        "Spaceship": '<path d="M12 2c4 3 5 8 5 12H7c0-4 1-9 5-12z"/><circle cx="12" cy="9.500" r="1.800"/><path d="M7 14l-3 4h4M17 14l3 4h-4M10 18v3M14 18v3"/>',
    }


    def icon(name, cls="ico"):
        key = "Meteorology" if name.startswith("Meteorology") or name == "Weather" else name
        body = ICON.get(key, '<circle cx="12" cy="12" r="8"/>')
        return f'<svg class="{cls}" viewBox="0 0 24 24" aria-hidden="true">{body}</svg>'


    def with_table(panel_html, table_html):
        """A panel with its "View as a table" fold last, after the caption and the method."""
        return panel_html[:-len("</section>")] + table_html + "</section>"


    def icon_svg(body):
        return f'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">{body}</svg>'


    # ---------------------------------------------------------------- page chrome
    def frame(pid, active, body):
        return f'<div class="frame"><div class="page">{body}</div></div>'


    def crumbs(name):
        return f'<div class="crumbs"><a href="/explore">Explore</a> <span>/</span> {name}</div>'


    T = A["totals"]
    junk = T["i"] + T["r"] + T["d"]

    # ---------------------------------------------------------------- 1 home

    # ---------------------------------------------------------------- 2 explore summary


    miss = A["missions"]
    CI_ALL = A["constellation_info"]
    orbit_svg, oc = orbit_diagram()
    orbit_svg += orbit_diagram(True)[0]
    CICON = {  # one per summary card, same 24 px line style as the mission icons
        "Countries": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
        "Launches": '<path d="M12 2c4 3 5 8 5 12H7c0-4 1-9 5-12z"/><circle cx="12" cy="9.500" r="1.800"/><path d="M7 14l-3 4h4M17 14l3 4h-4M10 18v3M14 18v3"/>',
        "Orbits": '<circle cx="12" cy="12" r="3.500"/><ellipse cx="12" cy="12" rx="10" ry="5" transform="rotate(-25 12 12)"/><circle cx="20.300" cy="6.600" r="1.300"/>',
        "Constellations": '<circle cx="5" cy="6" r="1.600"/><circle cx="12" cy="4" r="1.600"/><circle cx="19" cy="7" r="1.600"/><circle cx="7" cy="14" r="1.600"/><circle cx="15" cy="13" r="1.600"/><circle cx="11" cy="20" r="1.600"/><path d="M6.500 6l4-1.500M13.500 4.500l4 2M5.500 7.500l1 5M8.500 14l5-.700M16 11.500l2.500-3M8 15.500l2.500 3.500M14.500 14.500l-3 4.500"/>',
        "Satellite systems": '<rect x="9" y="9" width="6" height="6" rx="1"/><path d="M2.500 9.500h4.500v5H2.500zM17 9.500h4.500v5H17zM7 12h2M15 12h2M12 9V6.500M10.500 5h3M12 15v2.500"/><path d="M8.500 20.500a5 5 0 0 1 7 0"/>',
        "Operators": '<path d="M4 21V7l8-4v18M12 9l8 3v9M2.500 21h19M7 9.500v.5M7 13v.5M7 16.500v.5M16 14.500v.5M16 17.500v.5"/>',
        "Missions": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.300"/>',
        "Space junk": '<path d="M4 6l4-2 2 3.500-3.500 2zM14 4.500l5 1-1.500 4-3.500-1zM11 12l3.500 1.500-1.500 3.500-3-2zM4.500 15l3 1-1 3.500-3-1zM17 14.500l3.500 2-2 3-2.500-1.500z"/>',
    }
    JK = {
        "i": '<rect x="9" y="9" width="6" height="6" rx="1"/><path d="M2.500 9.500h4.500v5H2.500zM17 9.500h4.500v5H17zM7 12h2M15 12h2M12 9V6.500M10.500 5h3"/><path d="M4 20L20 4" stroke-dasharray="2 2.500"/>',
        "r": '<path d="M9 3.500h6v13H9zM9 7.500h6M9 16.500l-2 4h10l-2-4M11 20.500v-2M13 20.500v-2"/>',
        "d": CICON["Space junk"],
    }
    junkvis = '<div class="junkicons">' + "".join(
        f'<span><svg class="ico k{k}" viewBox="0 0 24 24" aria-hidden="true">{JK[k]}</svg><b>{n(T[k])}</b><small>{lab}</small></span>'
        for k, lab in (("i", "Inactive satellites"), ("r", "Rocket bodies"), ("d", "Debris"))) + "</div>"

    cards = [
        ("Countries", f'{sum(1 for c in A["countries"] if c["w"])}', "countries and organisations own a working satellite", choropleth(tips=False)),
        ("Launches", f'{len(A["sites"])}', "launch sites put today's objects in orbit", site_map(labels=False)),
        ("Orbits", n(oc[LOW]["w"]), "working satellites are in low Earth orbit", "@@ORBITS@@"),
        ("Constellations", f'{len(A["constellations"])}', "constellations, from Starlink to Orbcomm", "@@CONS@@"),
        ("Satellite systems", f'{len(A["systems"])}', "systems, including GPS, Galileo and Beidou", "@@SYS@@"),
        # Operators share the Missions page (D-114)
        ("Missions and operators", f'{len(miss)}', f'kinds of mission, led by communications; {n(A["operator_count"])} operators',
         '<div class="miniicons">' + "".join(f'<span title="{esc(m["name"])}">{icon(m["name"])}</span>' for m in [x for i, x in enumerate(miss) if not (x["name"].startswith("Meteorology") and any(y["name"].startswith("Meteorology") for y in miss[:i]))][:8]) + "</div>"),
        ("Space junk", n(junk), "inactive satellites, rocket bodies and pieces of debris", junkvis),
    ]
    RX = A.get("reentries")
    if RX:   # the Re-entries view (D-075), when the re-entry datasets are published: how they came down, as pictures
        cards.append(("Re-entries", n(RX["recent_count"]) if "recent_count" in RX else n(RX["total"]),
                      # <!--fx-soon-->: the fragment route puts "N coming down soon" here when there are forecasts (D-077)
                      ("objects came down in the last 12 months" if "recent_count" in RX else "objects have come down") + "<!--fx-soon-->", "@@RX@@"))
    NUM = {7: "Seven", 8: "Eight", 9: "Nine"}
    lede = (f"{NUM.get(len(cards), len(cards))} views of what is in orbit today and of what has come down. Every figure is "
            "counted from the data SatTrack publishes." if RX else
            f"{NUM.get(len(cards), len(cards))} views of what is in orbit today. Every figure is counted from the same data as the globe.")
    summary = frame("explore", "explore",
                    '<h1 class="ptitle">Explore the catalogue</h1><p class="plede">' + lede + '</p>'
                    '<div class="cards">' + "".join(
                        f'<a class="card" href="{CARD[t]}"><div class="cvis">{vis}</div><div class="ctitle">{t}<span class="arrow">→</span></div>'
                        f'<div class="cfig"><strong>{fig}</strong> {line}</div></a>' for t, fig, line, vis in cards) + "</div>")

    # ---------------------------------------------------------------- 3 countries
    cs = A["countries"]
    with_w = sum(1 for c in cs if c["w"])
    us = cs[0]
    maplegend = ('<div class="legend maplegend"><span class="lt">Working satellites</span>' +
                 "".join(f'<span><i class="sw {cls}"></i>{lab}</span>' for _, cls, lab in reversed(BINS)) + '<span><i class="sw b0"></i>None</span></div>')
    short = lambda nm: nm.split(" (")[-1].rstrip(")") if "(" in nm else nm
    merged = {}
    for c in offmap:
        if c["name"]:
            m = merged.setdefault(short(c["name"]), {"w": 0, "t": 0}); m["w"] += c["w"]; m["t"] += c["t"]
    off = "".join(f'<span class="chip" data-tip="{esc(k)}|{n(v["w"])} working|{n(v["t"])} objects in all">{esc(k)} <b>{n(v["t"])}</b></span>'
                  for k, v in sorted(merged.items(), key=lambda kv: -kv[1]["t"])[:8])

    # ---------------------------------------------------------------- 4 launches
    vs = A["vehicles"]
    st = A["sites"]

    # ---------------------------------------------------------------- 5 orbits
    orows = [dict(oc[k], name=ORBIT_NAMES[k], href=flt(orbit=k, status="All", types="all")) for k in ORBIT_CLASSES]
    he = A.get("highly_elliptical", {})
    he_t = sum(he.get(k, 0) for k in "wird")
    leo_w = oc[LOW]["w"]
    orbits_finding = (esc(ui.sentence(ui.share_of(leo_w, T["w"], "working satellites"))) + " fly within 2,000 km of the ground")
    orbits = frame("orbits", "explore", ui.page(
                   "orbits", A, "Orbits", "Where satellites fly", orbits_finding, flt(status="All", types="all", view="list"),
                   f'<div class="panel"><div class="phead"><h2>The orbit bands, to scale</h2></div>{orbit_svg}'
                   f'<p class="hint">Geostationary and geosynchronous satellites share one ring: they fly at the same height. '
                   f'Geostationary ones stay over one spot on the equator; the others drift or swing north and south. '
                   f'{n(oc[GSTAT]["t"])} geostationary and {n(oc[GSYN]["t"])} geosynchronous objects; the bars below count them separately.</p>'
                   f'<p class="hint">{n(he_t)} objects, {n(he.get("w", 0))} of them working satellites, fly highly elliptical orbits: '
                   f'they come close at one end and swing far out at the other, so they cross these bands. They are counted by their period.</p></div>'
                   + f'<div class="panel"><div class="phead"><h2>Working satellites by altitude</h2></div>{alt_chart()}{alt_chart(True)}'
                   '<p class="hint">Altitude is the average of each orbit\'s highest and lowest points. The altitude axis is stretched so the low orbits can be read.</p></div>'
                   + f'<div class="panel"><div class="phead"><h2>Everything in each band</h2>{legend("wird")}</div><div class="bars">{bar_rows(orows, "wird", orows[0]["t"])}</div>'
                   + globe_note("band") + table(orows, "wird", "Orbit") + "</div>"
                   '<p class="srcline">Orbit bands as SatTrack applies them; definitions and sources in the FAQ.</p>',
                   sub=f'{n(leo_w)} of {n(T["w"])} working satellites. Almost every working satellite stays close to the Earth.'))

    # ---------------------------------------------------------------- 6 missions: drawn with the operators, below (D-114)

    # ---------------------------------------------------------------- 7 constellations and operators
    cn = A["constellations"]
    own = A["ownership"]

    # ---------------------------------------------------------------- 8 FAQ


    # ================================================================ round 2 (owner's notes, 29 Nov)


    def retitle(text, pairs):
        for a, b in pairs:
            assert a in text, a
            text = text.replace(a, b)
        return text


    # ---- rockets: a line-up sized by objects still in orbit (area in proportion)
    STYLE = {"Falcon": "fairing", "Chang Zheng": "boost2", "Kosmos": "plain", "Delta": "strap", "Proton": "flare", "Tsiklon": "plain",
             "Soyuz": "cone", "Ariane": "boost2tall", "Atlas": "fairing strap", "Titan": "boost2tall", "Zenit": "plain"}


    def rocket(hpx, style):
        """A rocket outline hpx tall; drawn in a 100-unit-tall box and scaled."""
        f = "fairing" in style
        bw = 5.0
        body = (f"M{-bw},0 L{-bw},-70 L{-bw - 1.6},-74 L{-bw - 1.6},-88 Q{-bw - 1.6},-96 0,-100 Q{bw + 1.6},-96 {bw + 1.6},-88 L{bw + 1.6},-74 L{bw},-70 L{bw},0 Z"
                if f else f"M{-bw},0 L{-bw},-84 Q{-bw},-95 0,-100 Q{bw},-95 {bw},-84 L{bw},0 Z")
        extra = f'<path d="M{-bw},-46 L{bw},-46"/>'
        def booster(x, h, w=3.6):
            return f'<path d="M{x - w / 2},0 L{x - w / 2},{-h + 5} Q{x - w / 2},{-h} {x},{-h - 2} Q{x + w / 2},{-h} {x + w / 2},{-h + 5} L{x + w / 2},0 Z"/>'
        if "boost2tall" in style:
            extra += booster(-bw - 2.6, 58, 4.4) + booster(bw + 2.6, 58, 4.4)
        elif "boost2" in style:
            extra += booster(-bw - 2.2, 34) + booster(bw + 2.2, 34)
        if "strap" in style:
            extra += booster(-bw - 1.6, 20, 2.4) + booster(bw + 1.6, 20, 2.4)
        if "cone" in style:
            extra += f'<path d="M{-bw},-44 L{-bw - 6},0 L{-bw},0 Z"/><path d="M{bw},-44 L{bw + 6},0 L{bw},0 Z"/>'
        if "flare" in style:
            extra += f'<path d="M{-bw},-30 L{-bw - 4},-24 L{-bw - 4},0 L{-bw},0 Z"/><path d="M{bw},-30 L{bw + 4},-24 L{bw + 4},0 L{bw},0 Z"/>'
        k = hpx / 100
        wpx = max(26 * k, 8)
        return (f'<svg class="rocket" width="{wpx:.1f}" height="{hpx:.1f}" viewBox="-13 -102 26 104" aria-hidden="true">'
                f'<path class="rbody" d="{body}"/>{extra}</svg>')


    def rocket_lineup(rows, top=10, hmax=190):
        mx = rows[0]["t"]
        out = ['<div class="lineup">']
        for r in rows[:top]:
            h = max(hmax * math.sqrt(r["t"] / mx), 18)
            share = "".join(f'<span class="seg {k}" style="width:{100 * r[k] / r["t"]:.1f}%"></span>' for k, _ in SEG if r[k])
            tip = esc(r["name"]) + f'|{n(r["t"])} objects still in orbit|' + " · ".join(f"{n(r[k])} {lab.lower()}" for k, lab in SEG)
            out.append(f'<a class="lu" href="{flt(launchvehicle=r["name"], status="All", types="all")}" data-tip="{tip}"><span class="lu-art">{rocket(h, STYLE.get(r["name"], "plain"))}</span>'
                       f'<span class="lu-num">{n(r["t"])}</span><span class="lu-name">{esc(r["name"])}</span><span class="thinbar">{share}</span></a>')
        out.append("</div>")
        return "".join(out)


    vw = max(vs, key=lambda v: (v["w"], v["t"])) if vs else {"name": "", "w": 0}
    launches_finding = f'{ui.pct(vw["w"], T["w"])}% of working satellites flew on a {esc(vw["name"])} rocket'

    # ---- Launches, cleaned up (D-109, owner's picks of 22 Dec 2026): the rocket drawings exactly as before; the site
    # map with filled circles and labels that never overlap; the launch-year chart with even ticks and two notes

    def place_labels(cands, fs, blocked, limit, bounds=None):
        """Greedy labels: each site (largest first) takes the first spot (above, below, right, left of its circle)
        (or above or below, run inwards, near an edge) whose box stays inside the map and clear of the labels already placed and of the other large circles; a
        label that fits nowhere is dropped, never overlapped. Boxes are estimated from the font size."""
        boxes, out = [], []
        for name, x, y, r in cands:
            if len(out) >= limit:
                break
            w, h = len(name) * fs * 0.56, fs
            spots = ((x, y - r - fs * 0.35, "middle"), (x, y + r + fs * 0.95, "middle"),
                     (x + r + fs * 0.3, y + fs * 0.35, "start"), (x - r - fs * 0.3, y + fs * 0.35, "end"),
                     # near a map edge: above or below, run inwards from the circle's side
                     (x - r, y - r - fs * 0.35, "start"), (x + r, y - r - fs * 0.35, "end"),
                     (x - r, y + r + fs * 0.95, "start"), (x + r, y + r + fs * 0.95, "end"))
            for tx, ty, anchor in spots:
                x0 = tx - w / 2 if anchor == "middle" else (tx if anchor == "start" else tx - w)
                box = (x0 - 2, ty - h * 0.8 - 2, x0 + w + 2, ty + h * 0.2 + 2)
                bx0, by0, bx1, by1 = bounds or (0, 0, W, H)
                if box[0] < bx0 or box[2] > bx1 or box[1] < by0 or box[3] > by1:
                    continue
                clash = lambda b: not (box[2] < b[0] or b[2] < box[0] or box[3] < b[1] or b[3] < box[1])
                if any(clash(b) for b in boxes) or any(clash(b) for nm, b in blocked if nm != name):
                    continue
                boxes.append(box)
                out.append((name, tx, ty, anchor))
                break
        return out

    # The phone copy of the site map shows only the busy band, North America to East Asia with Kourou (owner, 22 Dec
    # 2026), so its labels can be 12 px or more on a 390 px screen; sites outside it are listed under the map.
    CROP_LON, CROP_LAT = (-130.0, 150.0), (-12.0, 68.0)
    PHONE_PX = 334   # the map's width on a 390 px phone, inside the page and panel padding

    def crop_box():
        pts = [proj(lon, lat) for lon in range(int(CROP_LON[0]), int(CROP_LON[1]) + 1, 5)
               for lat in (CROP_LAT[0], CROP_LAT[1], 0.0)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        pad = 34   # room for the largest circle and a label line beyond the band's edge sites
        return max(min(xs) - pad, 0), max(min(ys) - 2 * pad, 0), min(max(xs) + pad, W), min(max(ys) + pad, H)

    def site_map_page(narrow=False):
        """The launch-site map: one filled circle per site, area in proportion to its objects still in orbit, with a
        hover card each; the main sites labelled. The phone copy is cropped to the busy band, with larger labels."""
        sites = A["sites"]
        mx = sites[0]["n"] if sites else 1
        total = A["tracked"]
        x0, y0, x1, y1 = crop_box() if narrow else (0.0, 0.0, W, H)
        inside = lambda s: (not narrow) or (CROP_LON[0] <= s["lon"] <= CROP_LON[1] and CROP_LAT[0] <= s["lat"] <= CROP_LAT[1])
        fs = math.ceil(13 * (x1 - x0) / PHONE_PX) if narrow else 14
        svg = [f'<svg class="map" viewBox="{x0:.0f} {y0:.0f} {x1 - x0:.0f} {y1 - y0:.0f}" role="img" '
               'aria-label="World map of launch sites, each circle sized by the objects it put in orbit that are still there">',
               f'<path class="land b0" d="{LAND}"/>']
        pts, off = [], []
        for s in sites:
            name = ui.normal_case(s["name"])
            where = f', {s["country"]}' if s.get("country") else ""
            tip = f'{name}{where}|{n(s["n"])} objects still in orbit, {ui.pct(s["n"], total)}% of all|{n(s["w"])} working satellites'
            if not inside(s):
                off.append(f'<span class="offsite" data-tip="{esc(tip)}">{esc(name)} <b>{n(s["n"])}</b></span>')
                continue
            x, y = proj(s["lon"], s["lat"])
            r = max(2.5, 30 * math.sqrt(s["n"] / mx))
            pts.append((name, x, y, r))
            svg.append(f'<circle class="lsite" cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" data-tip="{esc(tip)}"/>')
        blocked = [(nm, (x - r, y - r, x + r, y + r)) for nm, x, y, r in pts if r >= 8]
        style = f' style="font-size:{fs}px;stroke-width:{fs / 5:.1f}px"' if narrow else ""
        for name, tx, ty, anchor in place_labels(pts, fs, blocked, 6 if narrow else 9, (x0, y0, x1, y1)):
            svg.append(f'<text class="sitelabel" x="{tx:.1f}" y="{ty:.1f}" text-anchor="{anchor}"{style}>{esc(name)}</text>')
        svg.append("</svg>")
        offlist = (f'<p class="offsites"><span class="lt">Outside this view:</span> {" ".join(off)}</p>' if off else "")
        return f'<div class="sitemap {"narrow" if narrow else "wide"}">{"".join(svg)}{offlist}</div>'

    ycount = [r for r in A["years"] if r["name"]]
    ytotal = sum(r["t"] for r in ycount)
    since2020 = sum(r["t"] for r in ycount if int(r["name"]) >= 2020)
    # the strip's own figure (owner, 22 Dec 2026): working satellites launched since 2020, a share shown nowhere else
    wdated = sum(r["w"] for r in ycount)
    w2020 = sum(r["w"] for r in ycount if int(r["name"]) >= 2020)

    def fengyun_note(rows):
        """The 1999 spike is Fengyun 1C's debris (launched 1999, broken up in 2007): noted only while 1999 is the
        tallest year before 2015 and carries debris, so the note always points at a visible peak."""
        by = {int(r["name"]): r for r in rows}
        early = [r for r in rows if int(r["name"]) < 2015]
        return 1999 in by and by[1999]["d"] > 0 and int(max(early, key=lambda r: r["t"])["name"]) == 1999

    def years_chart_clean(first_starlink, narrow=False):
        rows = ycount
        if not rows:
            return ""
        y0, y1 = int(rows[0]["name"]), int(rows[-1]["name"])
        by = {int(r["name"]): r for r in rows}
        mx = max(r["t"] for r in rows)
        step = next((s for s in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000) if mx / s <= 5), 20000)
        top = max(math.ceil(mx / step), 1) * step
        w, h, l, b, t = (380, 250, 40, 24, 16) if narrow else (1000, 320, 48, 28, 20)
        cw = (w - l - 6) / (y1 - y0 + 1)
        sy = lambda v: h - b - (h - b - t) * v / top
        out = [f'<svg class="chart {"narrow" if narrow else "wide"}" viewBox="0 0 {w} {h}" role="img" '
               'aria-label="Objects in orbit today by the year they were launched">']
        for v in range(0, top + 1, step):
            out.append(f'<line class="grid faint" x1="{l}" x2="{w}" y1="{sy(v):.1f}" y2="{sy(v):.1f}"/>'
                       f'<text class="tick" x="{l - 6}" y="{sy(v) + 4:.1f}" text-anchor="end">{n(v)}</text>')
        for yr in range(y0, y1 + 1):
            x = l + (yr - y0) * cw
            if yr % (20 if narrow else 10) == 0:
                out.append(f'<text class="tick" x="{x + cw / 2:.1f}" y="{h - 7}" text-anchor="middle">{yr}</text>')
            r = by.get(yr)
            if not r:
                continue
            yb = sy(0)
            for k, _ in SEG:
                if r[k]:
                    hh = sy(0) - sy(r[k])
                    out.append(f'<rect class="seg {k}" x="{x + .5:.1f}" y="{yb - hh:.1f}" width="{max(cw - 1, .8):.1f}" height="{max(hh, .6):.1f}"/>')
                    yb -= hh
            tip = f"Launched in {yr}|" + "|".join(f"{n(r[k])} {lab.lower()}" for k, lab in SEG) + f"|{n(r['t'])} still in orbit in all"
            out.append(f'<rect class="hit" x="{x:.1f}" y="{t}" width="{cw:.1f}" height="{h - b - t}" data-tip="{esc(tip)}"/>')
        notes = []
        fs = 13
        span_of = lambda x_end, text: (x_end - len(text) * fs * 0.55, x_end)
        years_under = lambda x0, x1: [by[yr]["t"] for yr in by if x0 - cw <= l + (yr - y0) * cw <= x1]
        feng = None
        if fengyun_note(rows):
            text = "Fengyun 1C break-up" if narrow else "Fengyun 1C, broken up in 2007"
            xc = l + (1999 - y0 + .5) * cw
            half = len(text) * fs * 0.275
            fy = sy(max(years_under(xc - half, xc + half))) - 7
            feng = (xc - half, xc + half, fy)
            notes.append(f'<text class="note ynote" x="{xc:.1f}" y="{fy:.1f}" text-anchor="middle">{text}</text>')
        if first_starlink and y0 <= first_starlink <= y1:
            # right-aligned just before the first Starlink year, above every bar it spans and clear of the other note
            text = f"First Starlink, {first_starlink}" if narrow else f"First Starlink launches, {first_starlink}"
            x_end = l + (first_starlink - y0) * cw - 4
            x0, x1 = span_of(x_end, text)
            ny = sy(max(years_under(x0, x1) or [0])) - 8
            if feng and not (x1 < feng[0] or feng[1] < x0) and ny > feng[2] - fs - 4:
                ny = feng[2] - fs - 4
            notes.append(f'<text class="note ynote" x="{x_end:.1f}" y="{max(ny, fs):.1f}" text-anchor="end">{text}</text>')
        out.extend(notes)
        out.append("</svg>")
        return "".join(out)

    first_starlink = min((int(y) for y in (A["constellation_info"].get("Starlink", {}).get("years") or {})), default=None)
    top_vehicle = vs[0] if vs else {"name": "", "t": 0, "w": 0, "i": 0, "r": 0, "d": 0}
    work_share = top_vehicle["w"] / max(top_vehicle["t"], 1)
    if work_share >= 0.9:
        mostly = "almost all of it working satellites"
    elif work_share >= 0.5:
        mostly = "most of it working satellites"
    else:
        k = max("ird", key=lambda key: top_vehicle[key])
        mostly = "most of it " + dict(SEG)[k].lower()
    rockets_title = f'{esc(top_vehicle["name"])} left the most in orbit, {mostly}'
    st_sorted = sorted(st, key=lambda s: -s["n"])
    if len(st_sorted) >= 2:
        pair = st_sorted[0]["n"] + st_sorted[1]["n"]
        sites_title = (f'{esc(ui.normal_case(st_sorted[0]["name"]))} and {esc(ui.normal_case(st_sorted[1]["name"]))} launched '
                       f'{ui.pct(pair, A["tracked"])}% of what\'s still up')
    elif st_sorted:
        sites_title = f'{esc(ui.normal_case(st_sorted[0]["name"]))} launched {ui.pct(st_sorted[0]["n"], A["tracked"])}% of what\'s still up'
    else:
        sites_title = "Launch sites"
    no_site = A["tracked"] - sum(s["n"] for s in st)
    years_title = f"{ui.pct(since2020, ytotal)}% of what's in orbit today went up since 2020"
    years_how = ("Debris counts in the launch year of the object it came from"
                 + (", which is why 1999 stands out: the Fengyun 1C weather satellite went up that year and was broken up "
                    "in 2007." if fengyun_note(ycount) else ".")
                 + f" Objects with no launch on record ({n(A['no_launch'])}) are left out.")
    launches = frame("launches", "explore", ui.page(
                     "launches", A, "Launches", "Launch sites and vehicles", launches_finding, flt(status="All", types="all", view="list"),
                     ui.figures([(icon_svg(CICON["Launches"]), "w", n(A["launches"]), "launches", "have left something in orbit"),
                                 (icon_svg(ICON["Navigation"]), "w", str(len(st)), "launch sites", "with objects still up"),
                                 (icon_svg(CICON["Satellite systems"]), "w", f"{ui.pct(w2020, wdated)}%", "of working satellites",
                                  "went up since 2020")])
                     + with_table(ui.panel(rockets_title, rocket_lineup(vs), ui.kind_chips("wird"),
                                "Rockets sized by the objects they left in orbit (by area); the strip under each shows what those objects are.",
                                "Each rocket's area, not its height, is in proportion to its objects still in orbit. Outlines are "
                                "indicative of each family, not drawn to its real dimensions. Rocket families are GCAT's.",
                                pid="launch-rockets"), table(vs, "wird", "Rocket family", 13))
                     + ui.panel(sites_title, site_map_page() + site_map_page(True), "",
                                "Circle area shows the objects each site put in orbit that are still there. Point at a circle for its figures.",
                                f"Shares are of all {n(A['tracked'])} tracked objects. Launch sites and their places are GCAT's; "
                                f"{n(no_site)} objects have no launch site on record and are not drawn.", pid="launch-sites")
                     + ui.panel(years_title, years_chart_clean(first_starlink) + years_chart_clean(first_starlink, True), ui.kind_chips("wird"),
                                "Objects still in orbit, by the year they were launched. Point at a year for its figures.",
                                years_how, pid="launch-years")
                     + f'<p class="srcline">Launch site and vehicle from GCAT. {n(A["no_launch"])} objects have no launch on record.</p>',
                     sub=f'{n(vw["w"])} of {n(T["w"])}. The launch sites and rockets behind the objects in orbit today; objects that have re-entered are not counted.'))


    # ---- headings, plainer
    orbits = retitle(orbits, [("Where satellites fly", "Orbits and altitudes"), ("Everything in each band", "All tracked objects by orbit"),
                              ("The orbit bands, to scale", "Orbit regions, to scale")])

    # ---- lopsided scales: three more ways, on the owner figures
    def squarify(items, x, y, w, h):
        """Squarified treemap (Bruls et al.): returns (item, x, y, w, h)."""
        out = []; items = list(items); total = sum(v for _, v in items)
        scale = w * h / total
        areas = [(k, v * scale) for k, v in items]

        def worst(row, side):
            ssum = sum(a for _, a in row); mxa = max(a for _, a in row); mna = min(a for _, a in row)
            return max(side * side * mxa / (ssum * ssum), ssum * ssum / (side * side * mna))
        while areas:
            side = min(w, h); row = [areas[0]]; i = 1
            while i < len(areas) and worst(row + [areas[i]], side) <= worst(row, side):
                row.append(areas[i]); i += 1
            ssum = sum(a for _, a in row); thick = ssum / side
            off = 0
            for k, a in row:
                ln = a / thick
                out.append((k, x + off, y, ln, thick) if w >= h and False else ((k, x, y + off, thick, ln) if w >= h else (k, x + off, y, ln, thick)))
                off += ln
            if w >= h:
                x += thick; w -= thick
            else:
                y += thick; h -= thick
            areas = areas[i:]
        return out


    def units(rows, top=8, per=100):
        out = [f'<div class="units"><div class="legend">{legend("wird")[20:-6]}<span class="lt">One square is {per} objects; a hollow square is fewer than {per // 2}</span></div>']
        for r in rows[:top]:
            sq = "".join(f'<i class="u {k}"></i>' * round(r[k] / per) for k, _ in SEG)
            if not sq:
                sq = '<i class="u hollow"></i>'
            out.append(f'<div class="urow"><span class="bname">{esc(r["name"])}</span><span class="usq">{sq}</span><span class="bval">{n(r["t"])}</span></div>')
        out.append("</div>")
        return "".join(out)


    named = [c for c in cs if c["name"]]


    # ================================================================ round 3 (owner's notes, 29 Nov)

    OSHORT = {"United States": "US", "Russian Federation": "Russia", "United Kingdom": "UK", "European Space Agency": "ESA", "South Korea": "S. Korea",
              "International Telecommunications Satellite Organization (Intelsat)": "Intelsat", "Société Européenne Des Satellites": "SES",
              "European Telecommunications Satellite Organization (Eutelsat)": "Eutelsat", "Germany": "DE", "Italy": "IT", "Japan": "Japan", "France": "France", "India": "India"}


    def nested_tree(items, W_, H_, cls, other_label):
        """Area chart: one block per item, split inside into its coloured parts. Every block carries a label."""
        by = {it["name"]: it for it in items}
        out = [f'<div class="tree {cls}" style="aspect-ratio:{W_}/{H_}">']
        for k, x, y, w, h in squarify([(it["name"], it["t"]) for it in items], 0, 0, W_, H_):
            it = by[k]
            inner = "".join(
                f'<i class="sub {pk}" style="left:{100 * (px - x) / w:.2f}%;top:{100 * (py - y) / h:.2f}%;width:{100 * pw / w:.2f}%;height:{100 * ph / h:.2f}%"></i>'
                for pk, px, py, pw, ph in squarify([(pk, pv) for pk, pv in it["parts"] if pv], x, y, w, h))
            full, short = it.get("label", it["name"]), it.get("short", it["name"])
            fits = lambda t: len(t) * 7.0 + 20 < w
            name = full if fits(full) else (short if fits(short) else short[:max(int((w - 18) / 7.0), 2)])
            num = f'<span>{n(it["t"])}</span>' if h > 40 and w > 44 else ""
            out.append(f'<a{ha(it)} class="cell" data-tip="{esc(it["tip"])}" style="left:{100 * x / W_:.2f}%;top:{100 * y / H_:.2f}%;width:{100 * w / W_:.2f}%;height:{100 * h / H_:.2f}%">'
                       f'<span class="subs">{inner}</span><span class="clab"><b>{esc(name)}</b>{num}</span></a>')
        out.append("</div>")
        return "".join(out)


    def owner_items(rows, top):
        head, rest = rows[:top], rows[top:]
        mk = lambda nm, r, lab=None, short=None: {"name": nm, "label": lab or nm, "short": short or OSHORT.get(nm, nm), "t": r["t"],
                                                  "parts": [(k, r[k]) for k, _ in SEG], "href": (flt(owner=nm, status="All", types="all") if "name" in r else ""),
                                                  "tip": f'{nm}|{n(r["t"])} objects|' + " · ".join(f"{n(r[k])} {lab_.lower()}" for k, lab_ in SEG)}
        items = [mk(r["name"], r, OSHORT.get(r["name"]) if len(r["name"]) > 22 else None) for r in head]
        o = {k: sum(r[k] for r in rest) for k in "wirdt"}
        items.append(mk(f"{len(rest)} other owners", o, short="Other"))
        for i, it in enumerate(items):
            it["parts"] = [(f"ramp{min(i, 7)}" if i < len(items) - 1 else "oth", it["t"])]
        return items


    countries_finding = esc(ui.owner_label(us["name"], start=True) + " owns "
                            + ui.share_of(us["t"], A["tracked"], "objects in orbit", half="everything in orbit"))
    countries = frame("countries", "explore", ui.page(
                      "countries", A, "Countries", "Ownership by country", countries_finding, flt(status="All", types="all", view="list"),
                      stats([(str(with_w), "countries and organisations own a working satellite"),
                               (f'{100 * us["w"] / T["w"]:.0f}%', "of working satellites are owned in the United States"),
                               (n(sum(c["r"] + c["d"] for c in cs[:3])), "rocket bodies and debris belong to the three largest owners")])
                      + f'<div class="panel"><div class="phead"><h2>Working satellites by owner</h2>{maplegend}</div>{choropleth()}'
                      f'<div class="offmap"><span class="lt">Not on the map: former states and organisations</span>{off}</div></div>'
                      + '<div class="panel"><div class="phead"><h2>All tracked objects by owner</h2></div>'
                      + nested_tree(owner_items(named, 6), 1000, 420, "wide", "other") + nested_tree(owner_items(named, 6), 380, 480, "narrow", "other")
                      + '<p class="hint">Each block is one owner, sized by everything it has in orbit. Select a block to see that owner on the globe.</p></div>'
                      + '<div class="panel"><div class="phead"><h2>What each owner has in orbit</h2></div>' + units(named, 10)
                      + table(cs, "wird", "Owner", 14) + "</div>"
                      '<p class="srcline">Owner from Space-Track.org and GCAT. An object with several owners is counted under the first on record.</p>',
                      sub=f'{n(us["t"])} of {n(A["tracked"])} objects. Objects by the country or organisation on record as their owner.'))

    # ---- Missions and operators (D-114, the owner's pick "B2" of 22 Dec 2026), the Missions page's Now view; it replaces
    # the Operators page. A figures strip (working satellites; the four kinds of operator), then a grid: mission names
    # over their columns, operators in rows grouped by kind, one dot per cell sized by its satellites, coloured by kind.
    # Counting (explore_data.mission_grid): each operator under its main kind, so the strip adds up to the group rows.
    TNAME = {"com": "Commercial", "civ": "Civil", "def": "Defence", "aca": "Academic and non-profit"}
    TICON = {
        "com": '<rect x="4" y="8" width="16" height="12" rx="1.5"/><path d="M9 8V5.500h6V8M4 13h16M11 13v2h2v-2"/>',
        "civ": '<path d="M3 9.500L12 4l9 5.500zM5 20h14M6.500 10v7M10.200 10v7M13.800 10v7M17.500 10v7M4 17.500h16"/>',
        "def": '<path d="M12 3l7.500 3v5.500c0 4.500-3.200 8-7.500 9.500-4.300-1.500-7.500-5-7.500-9.500V6z"/><path d="M9 12l2.200 2.200L15.200 10"/>',
        "aca": '<path d="M2.500 9.500L12 5l9.500 4.500L12 14zM6.500 11.500v4.500c1.500 1.500 3.500 2.200 5.500 2.200s4-.7 5.500-2.200v-4.500M21.500 9.500v5.500"/>',
    }
    ticon = lambda k, cls="ico": f'<svg class="{cls} t-{k}" viewBox="0 0 24 24" aria-hidden="true">{TICON[k]}</svg>'
    KINDS4 = ("com", "civ", "def", "aca")
    MG = A["mission_grid"]
    by_kind = {g["k"]: g for g in MG["groups"]}
    plural = lambda v, word: f"{n(v)} {word}{'' if v == 1 else 's'}"
    # shorter column names for GCAT's mission categories (presentation only)
    SHORT = {"Imaging (optical)": "Optical imaging", "Imaging (radar)": "Radar imaging", "Technology and training": "Technology",
             "Scientific studies": "Science", "Earth observing science": "Earth science", "Missile early warning": "Missile warning"}
    col_label = lambda c: SHORT.get(c, c)
    OTHER_ICON = '<circle cx="5.5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="18.5" cy="12" r="1.6"/>'
    SAT_ICON = ('<rect x="9" y="9" width="6" height="6" rx="1"/><path d="M2.500 9.500h4.500v5H2.500zM17 9.500h4.500v5H17zM7 12h2'
                'M15 12h2M12 9V6.500M10.500 5h3"/>')
    col_icon = lambda c: icon_svg(OTHER_ICON) if c == "Other missions" else icon(c)
    mg_total = MG["total"]
    # The summary (the owner's pick "S2", 23 Dec 2026): the total, one strip split by kind (each kind at least
    # MIN_SLIVER of its length, so a small kind stays visible; its figures on hover, tap or focus), then a card per kind
    # edged in its colour, leading with its share
    MIN_SLIVER = 0.012
    kind_sats = {k: by_kind[k]["sats"] if k in by_kind else 0 for k in KINDS4}
    kind_ops = {k: by_kind[k]["nops"] if k in by_kind else 0 for k in KINDS4}
    kind_tip = {k: f'{TNAME[k]}|{ui.pct(kind_sats[k], mg_total)}% of working satellites|{plural(kind_sats[k], "satellite")}, '
                   f'{plural(kind_ops[k], "operator")}' for k in KINDS4}
    mg_strip = (
        f'<div class="mgsum"><p class="mgsum-tot"><b>{n(mg_total)}</b> <span>working satellites, run by '
        f'{plural(MG["nops"], "operator")}</span></p>'
        '<div class="mgstrip" role="group" aria-label="Working satellites by kind of operator">'
        + "".join(f'<span class="mgseg seg-{k}" style="flex-grow:{max(kind_sats[k], mg_total * MIN_SLIVER):.1f}" tabindex="0" '
                  f'role="img" aria-label="{esc(kind_tip[k].replace("|", ", "))}" data-tip="{esc(kind_tip[k])}"></span>'
                  for k in KINDS4 if kind_sats[k])
        + '</div><div class="mgkinds">'
        + "".join(f'<div class="mgkind k-{k}"><p class="mgk-name">{ticon(k)}<span>{TNAME[k]}</span></p>'
                  f'<p class="mgk-pct">{ui.pct(kind_sats[k], mg_total)}%</p>'
                  f'<p class="mgk-sub">{plural(kind_sats[k], "satellite")}, {plural(kind_ops[k], "operator")}</p></div>'
                  for k in KINDS4)
        + "</div></div>")
    mx = max(MG["max"], 1)
    cols = MG["columns"]

    def mg_dot(v, k, who, c, rest=False):
        """One cell: a dot of radius 3 + 17 (v / largest cell)^0.35 px, and on a phone (the CSS shows the other circle)
        2 + 6 (v / largest cell)^0.35 px. The whole cell is the target: focusable, its figures on hover, tap or focus."""
        if not v:
            return "<td></td>"
        tip = f"{who}|{plural(v, 'working satellite')}|Mission: {col_label(c)}"
        f = (v / mx) ** 0.35
        dash = " mg-dash" if rest else ""
        return (f'<td class="mg-cell" tabindex="0" aria-label="{esc(tip.replace("|", ", "))}" data-tip="{esc(tip)}">'
                f'<svg class="mgdot" viewBox="-21 -21 42 42" width="42" height="42" aria-hidden="true">'
                f'<circle r="{3 + 17 * f:.1f}" class="mg-{k} mg-wide{dash}" vector-effect="non-scaling-stroke"/>'
                f'<circle r="{(2 + 6 * f) * 42 / 16:.1f}" class="mg-{k} mg-narrow{dash}" vector-effect="non-scaling-stroke"/>'
                f'</svg></td>')

    if MG["groups"]:
        rows_html = []
        for g in MG["groups"]:
            k = g["k"]
            rows_html.append(f'<tr class="mg-gh"><th colspan="{len(cols) + 1}" scope="rowgroup"><span>{ticon(k)}<b>{TNAME[k]}</b>'
                             f'<em>{plural(g["nops"], "operator")} run{"s" if g["nops"] == 1 else ""} '
                             f'{plural(g["sats"], "satellite")}</em></span></th></tr>')
            for row in g["rows"]:
                rows_html.append(f'<tr><th scope="row" class="mg-nm">{esc(row["name"])} <em>{n(row["n"])}</em></th>'
                                 + "".join(mg_dot(row["cells"].get(c["key"], 0), k, row["name"], c["key"]) for c in cols) + "</tr>")
            if g["rest"]:
                rest = g["rest"]
                who = f'{n(rest["nops"])} other {TNAME[k].lower()} operator{"" if rest["nops"] == 1 else "s"}'
                rows_html.append(f'<tr class="mg-others"><th scope="row" class="mg-nm">{n(rest["nops"])} other{"" if rest["nops"] == 1 else "s"} '
                                 f'<em>{n(rest["n"])}</em></th>'
                                 + "".join(mg_dot(rest["cells"].get(c["key"], 0), k, who, c["key"], True) for c in cols) + "</tr>")
        rows_html.append('<tr class="mg-ct"><th scope="row" class="mg-nm">All operators</th>'
                         + "".join(f'<td><span class="mg-tot">{n(c["total"])}</span></td>' for c in cols) + "</tr>")
        grid = (f'<div class="mgscroll"><table class="mgrid" style="--mg-cols:{len(cols)}">'
                '<caption class="mg-cap">Working satellites by operator and mission</caption>'
                '<thead><tr><th class="mg-nm" scope="col">Operator, working satellites</th>'
                + "".join(f'<th scope="col"><span class="mg-ph">{col_icon(c["key"])}<span>{esc(col_label(c["key"]))}</span></span></th>'
                          for c in cols)
                + "</tr></thead><tbody>" + "".join(rows_html) + "</tbody></table></div>")
    else:
        grid = '<p class="cap">No working satellite has an operator on record.</p>'
    tops = sorted((row for g in MG["groups"] for row in g["rows"]), key=lambda row: (-row["n"], row["name"]))
    top_op = tops[0] if tops else {"name": "No operator", "n": 0}
    grid_title = (f'{esc(top_op["name"])} runs {ui.share_of(top_op["n"], mg_total, "working satellites")}; the other '
                  f'{plural(max(MG["nops"] - 1, 0), "operator")} share the rest')
    other_note = (f' Other missions joins the mission categories with the fewest satellites ({esc(ui.and_list(MG["other"]))}).'
                  if MG["other"] else "")
    unassigned_note = (f' {plural(MG["unassigned"], "working satellite")} with no operator on record '
                       f'{"is" if MG["unassigned"] == 1 else "are"} left out.' if MG["unassigned"] else "")
    mg_method = ("Working satellites are payloads with the status Active. Operator, ownership class and mission categories "
                 "are GCAT's. Each operator is counted under its main kind: the ownership class most of its working "
                 "satellites carry (a tie goes to the first of commercial, civil, defence, and academic and non-profit). "
                 "All of its satellites count there, so the four kinds above add up to the working satellites, and each "
                 "group's row matches its figure. A satellite with two jobs counts in both columns, so a row's dots can add "
                 "up to more than its satellites. Weather joins GCAT's two meteorology categories, imaging and radio "
                 f"occultation.{other_note} In the strip under the total each kind is drawn at least {round(100 * MIN_SLIVER, 1)}% of its length, so a small kind stays visible; the cards give the true shares. Dashed dots are the rest of that kind's operators together. A dot's size "
                 "grows with its count, up to the largest cell." + unassigned_note)
    lead = miss[0] if miss else {"name": "Communications", "w": 0, "i": 0}
    lead_kind = max(MG["groups"], key=lambda g: (g["sats"], -KINDS4.index(g["k"]))) if MG["groups"] else None
    missions_finding = esc(ui.sentence(ui.share_of(lead["w"], T["w"], "working satellites")) + f' are built for {lead["name"].lower()}'
                           + (f', and {ui.share_of(lead_kind["sats"], mg_total, "working satellites")} are run by '
                              f'{TNAME[lead_kind["k"]].lower()} operators' if lead_kind else ""))
    missions = frame("missions", "explore", ui.page(
                     "missions", A, "Missions and operators", "Missions and operators", missions_finding, flt(view="list"),
                     mg_strip
                     + with_table(ui.panel(grid_title, grid, "",
                                           "A bigger dot means more working satellites; dashed dots are the rest of that kind "
                                           "together. Point at, tap or tab to a dot for its figures.",
                                           mg_method, pid="missions-grid"), table(miss, "wi", "Mission", len(miss)))
                     + '<p class="srcline">Operator, ownership class and mission categories from GCAT (J. McDowell, planet4589.org). '
                       'An organisation GCAT lists under several names, over time or by site, is shown as one operator.</p>',
                     sub=f'{n(lead["w"])} of {n(T["w"])}. What the working satellites do, and who runs them.'))

    # ---- constellations: one card each, satellites as dots around the Earth
    def swarm(count_w, count_i, per=10, gap=4.6):
        dots = ["w"] * round(count_w / per) + ["i"] * round(count_i / per)
        if not dots:
            dots = ["part"]
        pts = []; r = 13.0; i = 0
        while i < len(dots):
            r += gap
            m = int(2 * math.pi * r / gap)
            take = min(m, len(dots) - i)
            for j in range(take):
                a = 2 * math.pi * j / (m if take == m else take) - math.pi / 2 + (r % 2)
                pts.append((r * math.cos(a), r * math.sin(a), dots[i + j]))
            i += take
        R = r + 4
        body = "".join(f'<circle class="dot {k}" cx="{x:.1f}" cy="{y:.1f}" r="1.5"/>' for x, y, k in pts)
        return (f'<svg class="swarm" width="{2 * R:.0f}" height="{2 * R:.0f}" viewBox="{-R:.1f} {-R:.1f} {2 * R:.1f} {2 * R:.1f}" aria-hidden="true">'
                f'<circle class="earthdot" r="9"/>{body}</svg>')


    def spark(years):
        if not years:
            return ""
        y0, y1 = 1997, 2026
        mx = max(years.values())
        bw = 100 / (y1 - y0 + 1)
        bars = "".join(f'<rect x="{(int(y) - y0) * bw + .3:.2f}" y="{22 - 20 * v / mx:.2f}" width="{bw - .6:.2f}" height="{max(20 * v / mx, .8):.2f}" '
                       f'data-tip="{y}|{n(v)} launched"/>'
                       for y, v in years.items() if y0 <= int(y) <= y1)
        return f'<svg class="spark" viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true">{bars}</svg>'


    CI = A["constellation_info"]
    MSHORT = {"Communications": "Communications", "Imaging (optical)": "Imaging", "Imaging (radar)": "Radar imaging"}


    def ccard(c, lead=False):
        info = CI[c["name"]]
        m = info["mission"] or "Communications"
        facts = (f'<div class="cfacts"><span>{icon(m)}{MSHORT.get(m, m)}</span><span>{esc(ORBIT_NAMES.get(info["orbit"], info["orbit"]) + ", " if info.get("orbit") else "")}{n(int(round(info["alt"], -1)))}\u00a0km</span><span>{esc(info["operator"] or "")}</span></div>')
        yrs = info["years"]
        first = min(int(y) for y in yrs) if yrs else ""
        inact = f' · {n(c["i"])} inactive' if c["i"] else ""
        return (f'<a class="ccard {"lead" if lead else ""}" href="{flt(constellation=c["name"])}"><div class="cc-art">{swarm(c["w"], c["i"])}</div><div class="cc-body">'
                f'<div class="cc-name">{esc(c["name"])}</div><div class="cc-num">{n(c["w"])}<small> working{inact}</small></div>{facts}'
                f'<div class="cc-spark">{spark(yrs)}<div class="cc-axis"><span>1997</span><span>2026</span></div>'
                f'<div class="cc-cap">Launched per year, since {first}</div></div></div></a>')


    cons_finding = (esc(ui.sentence(ui.share_of(cn[0]["w"], T["w"], "working satellites")) + f' belong to {cn[0]["name"]}') if cn else
                    "No constellation on record")
    # Cleaned up only (owner, 22 Dec 2026: "existing is perfect"): one figures strip that does not repeat the finding,
    # the dot key in the cards' header beside a computed title, the method under "How this is counted"
    in_cons = sum(c["w"] for c in cn)
    if len(cn) >= 2 and cn[1]["w"] and cn[0]["w"] >= 2 * cn[1]["w"]:
        cons_title = (f'{esc(cn[0]["name"])} has {cn[0]["w"] / cn[1]["w"]:.0f} times as many working satellites as '
                      f'{esc(cn[1]["name"])}, the next largest')
    elif len(cn) >= 2:
        cons_title = f'{esc(cn[0]["name"])} and {esc(cn[1]["name"])} are the two largest constellations'
    else:
        cons_title = f'{esc(cn[0]["name"])} is the only constellation on record' if cn else "Constellations"
    cons_key = ('<div class="legend"><span><i class="sw w dotsw"></i>One dot is 10 working satellites</span><span><i class="sw i dotsw"></i>'
                '10 inactive, still in orbit</span><span><i class="sw dotsw hollow"></i>Fewer than 10</span></div>')
    constellations = frame("constellations", "explore", ui.page(
                           "constellations", A, "Constellations", "Satellite constellations", cons_finding, flt(view="list"),
                           ui.figures([(icon_svg(CICON["Constellations"]), "w", str(len(cn)), "constellations", "on record"),
                                       (icon_svg(CICON["Satellite systems"]), "w", n(in_cons), "working satellites belong to one",
                                        f"{ui.pct(in_cons, T['w'])}% of all working satellites")])
                           + f'<section class="cgroup" id="cons-cards"><div class="phead"><h2>{cons_title}</h2>{cons_key}</div>'
                           + (ccard(cn[0], True) + '<div class="ccards">' + "".join(ccard(c) for c in cn[1:]) + "</div>" if cn else "")
                           + ui.caption("Select a constellation to see its satellites on the globe.")
                           + ui.how("Orbit class and altitude are those of the working satellites: the most common class, and the middle "
                                    "altitude. The bars under each card count its satellites launched each year, working or not.")
                           + table(cn, "wi", "Constellation") + "</section>"
                           + '<p class="srcline">Constellation membership from CelesTrak; mission, operator and launch dates from GCAT.</p>',
                           sub="A constellation is a group of near-identical satellites run together to cover the Earth."))


    # ---------------------------------------------------------------- satellite systems (29 Nov: like the constellations)
    SI = A.get("system_info", {})
    # Geosynchronous and geostationary share one ring and colour: the same height (owner, 30 Nov 2026)
    OCOL = {LOW: "leo", MED: "meo", GSYN: "geo", GSTAT: "geo", VHIGH: "heo"}
    ORAD = {LOW: 20.0, MED: 36.0, GSYN: 52.0, GSTAT: 52.0, VHIGH: 64.0}
    OSHORT = {LOW: "low Earth", MED: "medium Earth", GSYN: "geosynchronous", GSTAT: "geostationary", VHIGH: "very high Earth"}

    def system_rings(orbs):
        """One dot per working satellite, on the ring of its orbit band (not to scale)."""
        per = {}
        for k, v in orbs.items():
            per[ORAD.get(k, 64.0)] = per.get(ORAD.get(k, 64.0), []) + [OCOL.get(k, "heo")] * v
        guides = "".join(f'<circle class="sring" r="{r:.0f}"/>' for r in (20, 36, 52))
        dots = []
        for r0, kinds in sorted(per.items()):
            i, r = 0, r0
            while i < len(kinds):
                cap = max(int(2 * math.pi * r / 4.0), 1)
                take = min(cap, len(kinds) - i)
                for j in range(take):
                    a = 2 * math.pi * j / take - math.pi / 2
                    dots.append(f'<circle class="sdot {kinds[i + j]}" cx="{r * math.cos(a):.1f}" cy="{r * math.sin(a):.1f}" r="1.7"/>')
                i += take
                r += 4.4
        return (f'<svg class="sysring" width="150" height="150" viewBox="-75 -75 150 150" aria-hidden="true">{guides}'
                f'<circle class="earthdot" r="9"/>{"".join(dots)}</svg>')


    def scard(s):
        info = SI.get(s["name"], {})
        m = info.get("mission")
        orbs = info.get("orbits") or {}
        where = "".join(f'<span class="otag {OCOL.get(k, "heo")}">{v} {OSHORT.get(k, k)}</span>'
                          for k, v in sorted(orbs.items(), key=lambda kv: -kv[1]))
        owners = [ui.OWNER_SHORT.get(c, c) for c in (info.get("countries") or [])]
        more = len(owners) - 2
        who = esc(ui.and_list(owners[:2] + [f"{more} more"]) if more > 0 else (ui.and_list(owners) if owners else ""))
        inact = f' · {n(s["i"])} inactive' if s["i"] else ""
        span = f'{info["first"]} to {info["latest"]}' if info.get("first") and info["first"] != info.get("latest") else str(info.get("first") or "")
        rows = [("For", (icon(m) + esc(MSHORT.get(m, m))) if m else ""), ("Owner", who), ("Orbit", where),
                ("Launched", span), ("Includes", esc(", ".join(info.get("constellations") or [])))]
        facts = "".join(f'<div class="srow"><dt>{k}</dt><dd>{v}</dd></div>' for k, v in rows if v)
        return (f'<a class="ccard scard" href="{flt(system=s["name"])}"><div class="cc-art">{system_rings(orbs)}</div><div class="cc-body">'
                f'<div class="cc-name">{esc(s["name"])}</div><div class="cc-num">{n(s["w"])}<small> working{inact}</small></div>'
                f'<dl class="sfacts">{facts}</dl></div></a>')


    sy = A["systems"]
    by_mission = {}
    for s in sy:
        by_mission.setdefault(SI.get(s["name"], {}).get("mission") or "Other", []).append(s)
    groups = sorted(by_mission.items(), key=lambda kv: (-len(kv[1]), -sum(s["w"] for s in kv[1]), kv[0]))
    # Small clean-up (D-109; the cards and their orbit pictures kept by the owner's choice): group headings name the
    # purpose as the cards do, each with its count; one header row states which purpose has the most systems
    sys_sections = "".join(
        f'<h3 class="syshead" id="sys-{re.sub(r"[^a-z]+", "-", m.lower()).strip("-")}">{icon(m)}<span>{esc(MSHORT.get(m, m))}</span>'
        f'<small>{len(rows)} system{"s" if len(rows) != 1 else ""}</small></h3>'
        f'<div class="ccards scards">{"".join(scard(s) for s in rows)}</div>'
        for m, rows in sorted(by_mission.items(), key=lambda kv: -sum(s["w"] for s in kv[1])))
    sys_finding = (f'{esc(sy[0]["name"])} is the largest satellite system, with {n(sy[0]["w"])} working satellites' if sy else
                   "No satellite system on record")
    if groups:
        gm, grows = groups[0]
        sys_title = f'{len(grows)} of the {len(sy)} systems are for {esc(MSHORT.get(gm, gm).lower())}'
    else:
        sys_title = "Satellite systems"
    sys_key = ('<div class="legend"><span class="lt">One dot is one working satellite, on the ring of its orbit:</span>'
               '<span><i class="sw dotsw leo"></i>Low Earth</span><span><i class="sw dotsw meo"></i>Medium Earth</span>'
               '<span><i class="sw dotsw geo"></i>Geostationary or geosynchronous</span></div>')
    systems = frame("systems", "explore", ui.page(
                    "systems", A, "Satellite systems", "Satellite systems", sys_finding, flt(view="list"),
                    f'<section class="cgroup" id="sys-cards"><div class="phead"><h2>{sys_title}</h2>{sys_key}</div>'
                    + sys_sections
                    + ui.caption("Select a system to see its satellites on the globe.")
                    + ui.how("A satellite can belong to more than one system, so the systems add up to more than their satellites. "
                             "Purpose is the most common mission of a system's working satellites; owner, the two most common "
                             "owners. Rings are not to scale.")
                    + table(sy, "wi", "Satellite system", limit=40) + "</section>"
                    + '<p class="srcline">System membership from CelesTrak; purpose, owner and launch years from GCAT; orbit class from the latest orbit data (USSPACECOM via Space-Track.org).</p>',
                    sub="A satellite system is different satellites working together on one service, such as navigation or weather. A satellite can belong to more than one."))

    # ---------------------------------------------------------------- space junk
    KICON = {
        "i": '<rect x="9" y="9" width="6" height="6" rx="1"/><path d="M2.500 9.500h4.500v5H2.500zM17 9.500h4.500v5H17zM7 12h2M15 12h2M12 9V6.500M10.500 5h3"/><path d="M4 20L20 4" stroke-dasharray="2 2.500"/>',
        "r": '<path d="M9 3.500h6v13H9zM9 7.500h6M9 16.500l-2 4h10l-2-4M11 20.500v-2M13 20.500v-2"/>',
        "d": '<path d="M4 6l4-2 2 3.500-3.500 2zM14 4.500l5 1-1.500 4-3.500-1zM11 12l3.500 1.500-1.500 3.500-3-2zM4.500 15l3 1-1 3.500-3-1zM17 14.500l3.500 2-2 3-2.500-1.500z"/>',
    }
    KDEF = {"i": "Satellites that have stopped working and are still in orbit.",
            "r": "Used rocket stages left in orbit after delivering their satellites.",
            "d": "Fragments from break-ups and collisions, and parts shed during missions."}

    def kicon(k, cls="ico huge"):
        return f'<svg class="{cls} k{k}" viewBox="0 0 24 24" aria-hidden="true">{KICON[k]}</svg>'

    # Space junk, Now (D-109, the owner's pick of 22 Dec 2026): one figures strip, then three panels of counted squares
    jk = lambda r: r.get("i", 0) + r.get("r", 0) + r.get("d", 0)
    jstrip = ui.figures([(kicon(k, "ico"), k, n(T[k]), lab, f"{ui.pct(T[k], junk)}% of junk") for k, lab in SEG if k != "w"])
    jorb = [dict(oc[k], name=k, label=ORBIT_NAMES[k], href=flt(orbit=k, status="Inactive", types="all")) for k in ORBIT_CLASSES]
    jband = max(jorb, key=jk)
    lname = jband["label"][0].lower() + jband["label"][1:]
    busiest = max(ORBIT_CLASSES, key=lambda k: oc[k]["w"])
    band_title = (f'{ui.pct(jk(jband), junk)}% of junk is in {lname}'
                  + (", where the working satellites are" if jband["name"] == busiest and oc[busiest]["w"] else ""))
    band_panel = ui.panel(esc(band_title), ui.square_rows(jorb, "ird", 100), ui.kind_chips("ird"),
                          "One square is 100 objects. Point at a row for its figures; select one to see it on the globe.",
                          " ".join(f"{lab}: {KDEF[k][0].lower()}{KDEF[k][1:]}" for k, lab in SEG if k != "w")
                          + " Orbit bands as SatTrack applies them; definitions in the FAQ.", pid="junk-bands")
    dsrc = A.get("debris_sources", [])
    if dsrc:
        top_src = dsrc[0]
        src_title = ("One weather satellite, destroyed in a 2007 test, left the most debris still up"
                     if top_src["name"].strip().upper() == "FENGYUN 1C" else
                     f'{ui.normal_case(top_src["name"])} left the most debris still up: {n(top_src["d"])} pieces')
        src_panel = ui.panel(esc(src_title),
                             ui.square_rows([{"name": r["name"], "label": ui.normal_case(r["name"]), "d": r["d"]} for r in dsrc], "d", 25,
                                            icon=kicon("d", "ico"), labels={"d": "pieces of debris"}),
                             cap=f"The {len(dsrc)} objects with the most tracked fragments. One square is 25 pieces.",
                             method=f'The catalogue names a fragment after the object it came from: {n(A.get("debris_named", 0))} of {n(T["d"])} '
                                    "pieces are named this way. Names are shown in normal case; the catalogue writes them in capitals.",
                             pid="junk-sources")
    else:
        src_panel = ""
    jall = sorted((r for r in A["countries"] if jk(r)), key=lambda r: (-jk(r), r["name"]))
    jown = [dict(r, label=ui.OWNER_SHORT.get(r["name"], r["name"]), href=flt(owner=r["name"], status="Inactive", types="all"))
            for r in jall[:8]]
    if len(jall) > 8:
        jown.append({"name": f"{len(jall) - 8} other owners", **{k: sum(r[k] for r in jall[8:]) for k in "ird"}})
    top3 = jall[:3]
    owner_title = (ui.and_list([ui.owner_label(r["name"], start=(i == 0)) for i, r in enumerate(top3)])
                   + f' own {ui.pct(sum(jk(r) for r in top3), junk)}% of space junk') if top3 else "No space junk on record"
    owner_panel = ui.panel(esc(owner_title), ui.square_rows(jown, "ird", 100), ui.kind_chips("ird"),
                           "One square is 100 objects. Point at a row for its figures; select an owner to see its junk on the globe.",
                           "An object is counted under the owner on record, which for debris is the owner of the object it came "
                           'from. <a href="/explore/countries">See all owners in the Countries view</a>', pid="junk-owners")
    junk_share = ui.share_of(junk, A["tracked"], "tracked objects", half="everything tracked")
    junk_finding = esc(ui.sentence(junk_share) + (" is junk" if "half of" in junk_share else " are junk"))
    junkpage = frame("junk", "explore", ui.page(
                     "junk", A, "Space junk", "Space junk", junk_finding, flt(status="Inactive", types="all", view="list"),
                     jstrip + band_panel + src_panel + owner_panel
                     + '<p class="srcline">Object type from USSPACECOM via Space-Track.org; whether a satellite still works, and owners, from GCAT. Only tracked objects with published orbits are counted.</p>',
                     sub=f'{n(junk)} of {n(A["tracked"])} objects, sharing orbit with {n(T["w"])} working satellites. Space junk is objects in orbit that no longer serve a purpose.'))

    # the summary cards preview their own view (drawn here, once the views' helpers exist): picture, count, label
    # the Re-entries card's pictures (owner, 5 Dec 2026: an icon preview, never a bar chart): a streak burning up,
    # a capsule under its parachute, a path steered down to the Earth's limb
    RXICON = {"R": '<circle cx="16.500" cy="16.500" r="3"/><path d="M14.300 14.300L4 4M13 16.500L6.500 10M16.500 13L10 6.500"/>',
              "L": '<path d="M4 10.500a8 8 0 0 1 16 0z"/><path d="M4 10.500l6 7.500M20 10.500l-6 7.500M12 10.500v7.500"/><rect x="9.500" y="18" width="5" height="3.500" rx="1"/>',
              "D": '<path d="M2.500 21a13 13 0 0 1 19 0"/><path d="M5 3.500c6.500.5 11 5 11.500 12M14 13.500l2.500 2.500 2.500-2.500"/>'}

    def trio(items, cls=""):
        return f'<div class="junkicons {cls}">' + "".join(f"<span>{pic}<b>{num}</b><small>{esc(lab)}</small></span>" for pic, num, lab in items) + "</div>"

    def band(k):
        rings = "".join(f'<circle class="mo {b} {"on" if b == k else ""}" r="{r}"/>' for b, r in (("geo", 26), ("meo", 18), ("leo", 10)))
        return f'<svg class="miniorbit" viewBox="-30 -30 60 60" aria-hidden="true">{rings}<circle class="earthdot" r="5"/></svg>'

    short = lambda nm: nm.split(" (")[0] if len(nm) > 16 else nm
    summary = (summary
               .replace("@@ORBITS@@", trio([(band("leo"), n(oc[LOW]["w"]), "Low Earth"), (band("meo"), n(oc[MED]["w"]), "Medium Earth"),
                                            (band("geo"), n(oc[GSTAT]["w"] + oc[GSYN]["w"]), "Geo­synchronous ring")]))
               .replace("@@CONS@@", trio([(swarm(c["w"], c["i"], per=100), n(c["w"]), c["name"]) for c in cn[:3]], "pics"))
               .replace("@@SYS@@", trio([(system_rings(SI.get(x["name"], {}).get("orbits") or {}), n(x["w"]), short(x["name"])) for x in sy[:3]], "pics"))
               .replace("@@RX@@", trio([(f'<svg class="ico rx-{k}" viewBox="0 0 24 24" aria-hidden="true">{RXICON[k]}</svg>',
                                         n(RX["how_all"].get(k, 0)), RX["interp"].get(k, (k, ""))[0]) for k in ("R", "L", "D")]) if RX else "")
               )

    views = {"summary": summary, "countries": countries, "launches": launches, "orbits": orbits, "missions": missions,
             "constellations": constellations, "systems": systems, "junk": junkpage}
    if RX:
        from app.core.explore_reentries import render as render_reentries
        views["reentries"] = render_reentries(RX, topo)
        # the same view in two parts (owner, 12 Dec 2026), served when re-entry forecasts are published
        views["reentries_numbers"] = render_reentries(RX, topo, "numbers")
        views["reentries_list"] = render_reentries(RX, topo, "list")
    return {k: _prefix(v) for k, v in views.items()}
