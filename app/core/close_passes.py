"""Events > Close passes (design rounds 19 and 22, the owner's picks of 16 Dec 2026: crossing lines, the to-scale replay, D1).

page(doc) -> the page's HTML (class names already carry the "x-" prefix the Explore fragments use), or None when the
close_passes dataset is not published or holds no passes. The page is a heading, a one-line lede, a slot that
static/viewer/close_passes.js fills from /data/close_passes.json (design round 22: the globe with its filter rail,
key and card, the band, the table) and a folded "How this is worked out" panel. The land outline the replay draws
when the Earth picture can't load comes with the page (script#cp-land, Natural Earth 1:110m, the same file the
Explore maps use).

PROVISIONAL: the dataset is built by pipeline/scripts/screen_close_passes.py, which is not in the scheduled run until
the owner's close-approach decisions are made; without the dataset the page and its menu entry do not exist.
"""
import html
import json
from datetime import datetime
from pathlib import Path

from app.helper.helper__app_data import OLD_ORBIT_CODES, ORBIT_NAMES

esc = html.escape
SLOT = 'data-cesium=""'          # filled per request with the self-hosted Cesium's address (run_app.py)
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def land_rings(topo, digits=1):
    """Every land ring of a TopoJSON world (lon, lat pairs, rounded), grouped by polygon: [[ring, hole, ...], ...]."""
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((round(x * sx + tx, digits), round(y * sy + ty, digits)))
        arcs.append(pts)

    def ring(r):
        pts = []
        for i in r:
            a = arcs[i] if i >= 0 else arcs[~i][::-1]
            pts.extend(a if not pts else a[1:])
        out = [pts[0]]
        for q in pts[1:]:
            if q != out[-1]:
                out.append(q)
        return [list(q) for q in out]

    polys = []
    for g in topo["objects"]["countries"]["geometries"]:
        for poly in ([g["arcs"]] if g["type"] == "Polygon" else g["arcs"]):
            rings = [ring(r) for r in poly]
            rings = [r for r in rings if len(r) >= 4]
            if rings:
                polys.append(rings)
    return polys


def _when(iso):
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return f"{d.day} {MON[d.month - 1]} {d.year}, {d.hour:02d}:{d.minute:02d} UTC"


def page(doc, topo=None):
    """The page, or None without passes. topo: the world outline (app/core/data/world_110m.json); read here if None."""
    if not doc or doc.get("dataset") != "close_passes" or not doc.get("records"):
        return None
    if topo is None:
        topo = json.loads((Path(__file__).parent / "data" / "world_110m.json").read_text(encoding="utf-8"))
    n = len(doc["records"])
    thr = doc.get("threshold_km", 1.0)
    thr_txt = f"{thr * 1000:.0f} m" if thr < 1 else f"{thr:g} km"
    hours = doc.get("window_hours", 72)
    every = doc.get("scope", "working") == "all"
    land = json.dumps(land_rings(topo), separators=(",", ":")).replace("</", "<\\/")
    cite = " · ".join(esc(a) for a in doc.get("attribution") or [])
    table = doc.get("error_table")
    # the orbit classes' full names, as the tracker's orbit filter shows them (NASA Earth Observatory's names, GCAT's
    # classes; app/helper/helper__app_data.py), with the code from before D-067 read as its new one
    orbits = json.dumps({"names": ORBIT_NAMES, "old": OLD_ORBIT_CODES}, separators=(",", ":")).replace("</", "<\\/")
    return ('<div class="x-frame"><div class="x-page x-cp-page">'
            '<div class="x-crumbs"><a href="/events">Events</a> <span>/</span> Close passes</div>'
            '<h1 class="x-ptitle">Close passes</h1>'
            f'<p class="x-plede x-cp-lede">{n:,} passes within {esc(thr_txt)} in the {hours:g} hour{"" if hours == 1 else "s"} from '
            f"{esc(_when(doc['window_start']))}. Screening of public element sets, not collision predictions.</p>"
            f'<div class="x-cp-ev" id="cp-ev" {SLOT}><div class="x-cp-wait">Loading the close passes…</div>'
            f'<script type="application/json" id="cp-land">{land}</script>'
            f'<script type="application/json" id="cp-orbits">{orbits}</script></div>'
            '<details class="x-cp-about" id="cp-about"><summary><b>How this is worked out, and the sources</b></summary><div class="x-cp-in">'
            '<p class="x-cp-warn"><b>Screening only, not collision predictions.</b> Public element sets must not be used for '
            "conjunction (collision) assessment. A day or two ahead, a position predicted from one is typically off by "
            "hundreds of metres to tens of kilometres, depending on the object, so a predicted distance under a kilometre "
            "can really be much larger, or smaller. Satellite operators get better data and can move their satellites.</p>"
            "<p><b>The crossing lines.</b> Each line lies along one object's direction of travel over the ground at the "
            "closest moment, coloured by its type: blue for a satellite, orange for a rocket body, violet for debris (grey if the type is not known). A wide cross is a near head-on "
            "meeting; a narrow one is one object catching the other up. Past passes are faded: they are our last "
            "prediction before the moment, not a measurement.</p>"
            "<p><b>How it is worked out.</b> Every object in low Earth orbit is moved forward with SGP4, the model its element "
            f"set is made for, every {doc.get('step_s', 5):g} seconds; pairs that come within {esc(thr_txt)} are refined to "
            "their closest moment. Pairs passing slower than 1 km/s (docked or flying in formation) are left out, as are "
            "two members of the same constellation"
            + (". Every kind of object is screened, debris against debris too." if every else ", and passes need at least one working satellite.")
            + "</p>"
            "<p><b>Speeds and orbits.</b> “Passing at”, in the replay's top corner, is how fast the two objects pass each other at the "
            "closest moment. Each object's speed is its speed in space at that moment (its Earth-fixed velocity with the "
            "Earth's turning added back). Its orbit class is the tracker's: SatTrack sets it from the Space-Track period, "
            "inclination and eccentricity with GCAT's boundaries, named as NASA Earth Observatory names them.</p>"
            "<p><b>Uncertainty (±).</b> Each pass shows the predicted closest distance and, beside it, its typical "
            "error: “±2.4 km” means the two could be up to about 2.4 km farther apart, or closer, than predicted. "
            "SatTrack measured how far 2025's public element sets were out when moved forward with SGP4 to the time of a "
            "later element set for the same object, by kind of object, height and how old the element set is (over 1.2 "
            "million comparisons). Each object's error at the pass is looked up in that table, and the two are combined "
            "in the directions that change the distance, not the timing. The ± is the 68% level: a typical error, not a "
            "limit and not a chance of a collision. Passes with an object of a kind or height not measured show “not "
            "measured”.</p>"
            "<p><b>How far off public element sets are.</b> NASA's Conjunction Assessment Handbook gives 600 m to 3 km for "
            "low Earth orbit above 500 km, up to three days ahead; SatTrack's measurement agrees at one to three days. "
            "Under a day ahead SatTrack's figures are smaller than NASA's: the later element set it compares against shares "
            "part of the earlier one's error, so the smallest ± figures are likely too small.</p>"
            "<p><b>The uncertainty filter</b> keeps passes whose ± is no larger than the choice. It opens at ±5 km; "
            "“Any” shows every pass, the not measured ones too.</p>"
            + (f'<p class="x-cp-prov">Error table: {esc(table)}.</p>' if table else "")
            + '<p class="x-cp-prov"><b>Decided (owner, 17 Dec 2026):</b> screening only, 1 km cut-off, every pair, no '
            "chance of a collision ever shown. The table and the method may be updated as better sources are measured.</p>"
            f'<p class="x-srcline">{cite}. Positions: python-sgp4 (Brandon Rhodes, MIT). Globe: CesiumJS (Apache-2.0); imagery '
            "and land outline: Natural Earth (public domain).</p></div></details>"
            "</div></div>")
