"""Events > Close passes (design round 19, the owner's picks of 16 Dec 2026: K3 crossing ticks, V1 close-up).

page(doc) -> the page's HTML (class names already carry the "x-" prefix the Explore fragments use), or None when the
close_passes dataset is not published or holds no passes. The page is a heading, a folded About panel and a slot that
static/viewer/close_passes.js fills from /data/close_passes.json: the globe, the filters, the card and the table. The
land outline the close-up draws behind the two objects comes with the page (script#cp-land, Natural Earth 1:110m, the
same file the Explore maps use).

PROVISIONAL: the dataset is built by pipeline/scripts/screen_close_passes.py, which is not in the scheduled run until
the owner's close-approach decisions are made; without the dataset the page and its menu entry do not exist.
"""
import html
import json
from datetime import datetime
from pathlib import Path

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
    land = json.dumps(land_rings(topo), separators=(",", ":")).replace("</", "<\\/")
    cite = " · ".join(esc(a) for a in doc.get("attribution") or [])
    return ('<div class="x-frame"><div class="x-page x-cp-page">'
            '<div class="x-crumbs">Events <span>/</span> Close passes</div>'
            '<h1 class="x-ptitle">Close passes</h1>'
            '<p class="x-plede x-cp-lede">Where two objects in orbit are predicted to pass within '
            f'{esc(thr_txt)} of each other in the {doc.get("window_hours", 72):g} hour{"" if doc.get("window_hours", 72) == 1 else "s"} from {esc(_when(doc["window_start"]))}: '
            "SatTrack's own check of the public element sets. Each pass is two short ticks crossing where it happens, one along "
            "each object's direction of travel.</p>"
            '<details class="x-cp-about" id="cp-about"><summary><b>About close passes</b>'
            f'<span>{n:,} passes · what the ticks show · how sure this is · sources</span></summary><div class="x-cp-in">'
            '<p class="x-cp-warn"><b>Screening only, not collision predictions.</b> Public element sets must not be used for '
            "conjunction (collision) assessment. A day or two ahead, a position predicted from one is typically off by "
            "hundreds of metres to tens of kilometres, depending on the object, so a predicted distance under a kilometre "
            "can really be much larger, or smaller. Satellite operators get better data and can move their satellites.</p>"
            "<p><b>What the ticks show.</b> Each tick lies along one object's direction of travel over the ground at the "
            "closest moment. A wide cross is a near head-on meeting; a narrow one is one object catching the other up. "
            "Thick ticks: the gap is bigger than the likely error. Thin ticks: the likely error is bigger than the gap. "
            "Past passes are faded: they are our last prediction before the moment, not a measurement.</p>"
            "<p><b>How it is worked out.</b> Every object in low Earth orbit is moved forward with SGP4, the model its element "
            f"set is made for, every {doc.get('step_s', 5):g} seconds; pairs that come within {esc(thr_txt)} are refined to "
            "their closest moment. Pairs passing slower than 1 km/s (docked or flying in formation) are left out, as are "
            "two members of the same constellation, and passes need at least one working satellite.</p>"
            "<p><b>How sure is the distance?</b> Each card gives the likely error of the two predictions, from SatTrack's own "
            "measurement of how far 2025's public element sets were out a day or two ahead, by kind of object and height. "
            "Where the combined error is at most half the gap, the distance is called meaningful.</p>"
            '<p class="x-cp-prov"><b>Provisional.</b> The distance cut-off, which pairs are screened and the meaningful-distance '
            "rule are being decided; this page may change.</p>"
            f'<p class="x-srcline">{cite}. Positions: python-sgp4 (Brandon Rhodes, MIT). Globe: CesiumJS (Apache-2.0); imagery '
            "and land outline: Natural Earth (public domain); ISS length: NASA.</p></div></details>"
            f'<div class="x-cp-ev" id="cp-ev" {SLOT}><div class="x-cp-wait">Loading the close passes…</div>'
            f'<script type="application/json" id="cp-land">{land}</script></div>'
            "</div></div>")
