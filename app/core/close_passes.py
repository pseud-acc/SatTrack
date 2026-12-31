"""Events > Close passes (the owner's pick of 28 Dec 2026, close-passes round 3 version A: why it matters first, every
pass by height over the Earth or on the globe, the three pairs, a replay under the pass pressed).

page(doc) -> the page's HTML (class names already carry the "x-" prefix the Explore fragments use), or None when the
close_passes dataset is not published or holds no passes. The server writes the heading, its sentence, the three framing
notes (why it matters, how we find them, how sure we are), "Why use this page" and the folded "How this is worked out"
panel, with their figures from the dataset (figures()); static/viewer/close_passes.js fills the slot between them from
/data/close_passes.json: the picture, the pairs, the filters, the replay and the list. The land outline the replay draws
when the Earth picture can't load comes with the page (script#cp-land, Natural Earth 1:110m, the same file the Explore
maps use).
"""
import html
import json
import statistics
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


def _history_html():
    """The panel's account of past passes (D-111 section 4's accepted wording, D-119's ± for re-screens), in plain
    words: what Predicted and Re-screened mean, why a pass may have no re-screen, and the days with re-screens only."""
    return ("<p><b>Past passes: Predicted and Re-screened.</b> Choose Last day, Last 7 days, Last 30 days or your own "
            "dates to see passes that have happened. Each shows the best figure SatTrack has, with a small tag after "
            "its time.</p>"
            "<p><b>Predicted:</b> worked out ahead of time from the public element sets SatTrack collected from "
            "Space-Track, by the last run before the pass. It stays a prediction after the moment has passed.</p>"
            "<p><b>Re-screened:</b> worked out again about a day later, from the element sets SatTrack had by then, most "
            "of them dated after the pass. SatTrack collects element sets every 6 hours, so a more precise set made in "
            "the meantime, or the operator's own orbit data, could show a different distance. A re-screen is still worked out "
            "from public element sets: a better estimate, not a measurement of what happened. A distance in amber means "
            "the pass turned out farther apart than 1 km; its card shows what was predicted.</p>"
            "<p><b>Uncertainty on a re-screen</b> is measured for re-screens: SatTrack ran 2025's element sets backwards "
            "to earlier moments, as a re-screen does, and measured how far out they were. Most are much smaller than a "
            "prediction's.</p>"
            "<p><b>Not every pass has a re-screen.</b> The re-screen comes about 18 hours after each pass, so the most "
            "recent passes show their prediction until then. A few are never re-screened: an object's element set was "
            "too old, it left the catalogue or low orbit, or SatTrack's runs stopped for a while. Each card says "
            "which.</p>"
            "<p><b>Before 18 Dec 2026</b> no predictions were kept, so those days show re-screened passes only.</p>")


def _when(iso):
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return f"{d.day} {MON[d.month - 1]} {d.year}, {d.hour:02d}:{d.minute:02d} UTC"


def info(ident, inner_html):
    """A source behind a small ⓘ button (owner rule: sources as bubbles, not visible lines). The button is shown by
    static/viewer/close_passes.js, which also folds the source away; with no script the source is a plain line."""
    return (f'<button type="button" class="x-cp-info" id="{ident}-info" aria-expanded="false" aria-controls="{ident}-pop" '
            f'aria-label="Sources" hidden>\u24d8</button><span class="x-cp-pop" id="{ident}-pop">{inner_html}</span>')



# The two crashes people know, by the catalogue's names for their pieces (Space-Track object names)
WRECKS = ("FENGYUN 1C DEB", "COSMOS 2251 DEB", "IRIDIUM 33 DEB")


def wreck_counts(records):
    """How many catalogued pieces of each wreck are still in orbit (the objects dataset's records)."""
    out = dict.fromkeys(WRECKS, 0)
    for r in records:
        if r.get("object_name") in out:
            out[r["object_name"]] += 1
    return out


def object_kind(o):
    """0 a working satellite, 1 a satellite not working, 2 a rocket body, 3 debris, 4 type not known: the page script's
    kindNo and the range query's (app/core/close_pass_query.py) follow the same rule."""
    kind = (o.get("object_type") or "").upper()
    if kind == "PAYLOAD":
        return 0 if o.get("operational_status") == "Active" else 1
    return {"ROCKET BODY": 2, "DEBRIS": 3}.get(kind, 4)


def figures(doc):
    """The figures in the page's own text, from the dataset's passes."""
    out = {"n": 0, "nobody": 0, "wreck": 0, "wreck_working": 0, "ww": 0, "ww_known": 0, "dd": 0, "dd_known": 0}
    speeds = []
    for r in doc["records"]:
        a, b = sorted((object_kind(r["a"]), object_kind(r["b"])))
        hi = r.get("distance_max_p68_km")
        known = hi is not None and r.get("distance_min_p68_km") is not None and hi - r["miss_km"] <= 5
        wreck = r["a"].get("object_name") in WRECKS or r["b"].get("object_name") in WRECKS
        out["n"] += 1
        out["nobody"] += a > 0 and b < 4          # neither can steer; a type not known is left out
        out["wreck"] += wreck
        out["wreck_working"] += wreck and a == 0
        out["ww"] += (a, b) == (0, 0)
        out["ww_known"] += (a, b) == (0, 0) and known
        out["dd"] += (a, b) == (3, 3)
        out["dd_known"] += (a, b) == (3, 3) and known
        if r.get("relative_speed_km_s"):
            speeds.append(r["relative_speed_km_s"])
    out["speed"] = round(statistics.median(speeds)) if speeds else None
    return out


def _plural(n, one, many):
    return one if n == 1 else many


def _framing(doc, f, wrecks, hours, thr_txt):
    """One card of three tabs above the picture: why it matters, how we find them, how sure we are, each with its own
    longer read (owner, 28 Dec 2026: three columns side by side were cluttered). Without scripts all three are shown."""
    up = wrecks or {}
    crash, strike = up.get(WRECKS[1], 0) + up.get(WRECKS[2], 0), up.get(WRECKS[0], 0)
    why = ("In 2009 a dead satellite hit a working one" + (f", and <b>{crash:,}</b> pieces are still up there" if crash else "")
           + ". China blew up its own satellite in 2007" + (f" and left <b>{strike:,}</b> more" if strike else "") + "."
           + (f" Those pieces are in <b>{f['wreck']:,}</b> of the passes in this {hours:g}-hour forecast." if f["wreck"] else ""))
    screened = doc.get("objects_screened")
    how = ("We take the latest public orbits for " + (f"<b>{screened:,}</b> objects" if screened else "every object")
           + f" in low orbit, move them forward {hours:g} {_plural(hours, "hour", "hours")}, and keep every pair that comes within {esc(thr_txt)}. "
             "Satellites of the same fleet passing each other aren\u2019t counted.")
    sure = ("Each distance has a \u00b1, its typical error. A pass at 300 m \u00b1200 m is a surer close one than 50 m \u00b15 km, so "
            "the list starts with passes that stay close <b>even with the \u00b1 added</b>. It isn\u2019t a collision warning.")
    button = lambda ident, text, extra="": f'<button type="button" class="x-cp-tl" id="{ident}"{extra} hidden>{text}</button>'
    known = (f"<p>Only <b>{f['ww_known']:,} of {f['ww']:,}</b> passes between two working satellites are known to \u00b15 km, against "
             f"<b>{f['dd_known']:,} of {f['dd']:,}</b> between two pieces of debris. Working satellites keep adjusting their "
             "orbits.</p>") if f["ww"] and f["dd"] and f["ww_known"] / f["ww"] < f["dd_known"] / f["dd"] else ""
    crashes = ("<h3>10 February 2009, over northern Siberia</h3><p>Iridium 33, a working phone satellite, met Cosmos 2251, a dead "
               "Russian one, at a height of 790 km. It was the first accidental high-speed crash between two whole satellites.</p>"
               "<h3>11 January 2007, a deliberate strike</h3><p>A missile destroyed China\u2019s own old weather satellite, "
               "Fengyun-1C. "
               + (f"With the pieces from 2009, its debris meets a working satellite in <b>{f['wreck_working']:,}</b> of the passes in this "
                  "forecast." if f["wreck_working"] else "Its pieces are still something to dodge.")
               + info("cp-crash", "NASA Orbital Debris Quarterly News, volumes 11 (2007) and 13 (2009). Pieces still in orbit: counted from "
                                  "the Space-Track catalogue.") + "</p>")
    tested = ("<h3>We test our own error</h3><p>We took a year of old orbits, predicted ahead, and compared with where "
              "later orbits put each object: over a million checks. The \u00b1 is a typical error and not a limit. The smallest ones are "
              "probably too small.</p>" + (f"<h3>Some pairs are harder than others</h3>{known}" if known else ""))
    longer = lambda k, text: button(f"cp-more-{k}", text, f' aria-expanded="false" aria-controls="cp-long-{k}" data-more="{text}"')
    tabs = [("why", "Why it matters", why, (button("cp-wreck", f"Show those {f['wreck']:,} passes") if f["wreck"] else "")
             + longer("why", "Read about both crashes"), crashes),
            ("how", "How we find them", how, '<a class="x-cp-tl" id="cp-how" href="#cp-about">How the method works in full</a>', ""),
            ("sure", "How sure we are", sure, button("cp-closest", "See the closest") + longer("sure", "How we test this"), tested)]
    return ('<section class="x-cp-fr" id="cp-fr"><div class="x-cp-tabs" role="tablist" aria-label="About close passes">'
            + "".join(f'<button type="button" role="tab" id="cp-tab-{k}" aria-controls="cp-note-{k}" aria-selected="{"false" if i else "true"}"'
                      f'{" tabindex=-1" if i else ""}>{title}</button>' for i, (k, title, *_) in enumerate(tabs))
            + '</div><div class="x-cp-notes">'
            + "".join(f'<div class="x-cp-note{"" if i else " x-on"}" role="tabpanel" id="cp-note-{k}" aria-labelledby="cp-tab-{k}"><h2>{title}</h2><p>{text}</p>'
                      f'<div class="x-cp-acts">{acts}</div>' + (f'<div class="x-cp-long" id="cp-long-{k}">{long}</div>' if long else "") + "</div>"
                      for i, (k, title, text, acts, long) in enumerate(tabs))
            + "</div></section>")


def _why_use():
    return ('<section class="x-cp-use"><h2>Why use this page</h2><div>'
            "<div><h3>Every distance has its error</h3><p>Give both when you quote a pass, and call it a prediction from public "
            "orbits. The copied text says so.</p>"
            '<button type="button" class="x-cp-tl" id="cp-copy" hidden>Copy the headline with its source</button></div>'
            "<div><h3>You can go back and check</h3><p>Predictions since 18 December 2026 are kept, so a figure you quote today can "
            'still be looked up later.</p><a class="x-cp-tl" href="/data/close_passes.json" download="sattrack-close-passes.json">'
            "This run\u2019s data (JSON)</a></div>"
            "<div><h3>You can see who\u2019s involved</h3><p>Every object has its type, owner and launch year here, and its own page.</p>"
            '<a class="x-cp-tl" id="cp-method" href="#cp-about">How the method works in full</a></div></div></section>')


def page(doc, topo=None, history=False, wrecks=None):
    """The page, or None without passes. topo: the world outline (app/core/data/world_110m.json); read here if None.
    history: past passes are published (the close_pass_history_index dataset, D-111), so the panel explains the
    Predicted and Re-screened labels. wrecks: wreck_counts() of the catalogue; without it the page gives no such count."""
    if not doc or doc.get("dataset") != "close_passes" or not doc.get("records"):
        return None
    if topo is None:
        topo = json.loads((Path(__file__).parent / "data" / "world_110m.json").read_text(encoding="utf-8"))
    n = len(doc["records"])
    f = figures(doc)
    thr = doc.get("threshold_km", 1.0)
    thr_txt = f"{thr * 1000:.0f} m" if thr < 1 else f"{thr:g} km"
    hours = doc.get("window_hours", 72)
    every = doc.get("scope", "working") == "all"
    land = json.dumps(land_rings(topo), separators=(",", ":")).replace("</", "<\\/")
    cite = " · ".join(esc(a) for a in doc.get("attribution") or [])
    # the orbit classes' full names, as the tracker's orbit filter shows them (NASA Earth Observatory's names, GCAT's
    # classes; app/helper/helper__app_data.py), with the code from before D-067 read as its new one
    orbits = json.dumps({"names": ORBIT_NAMES, "old": OLD_ORBIT_CODES}, separators=(",", ":")).replace("</", "<\\/")
    return ('<div class="x-frame"><div class="x-page x-cp-page x-cp3">'
            '<div class="x-crumbs"><a href="/in-orbit">In orbit</a> <span>/</span> Close passes</div>'
            f'<div class="x-cp-hb"><h1 class="x-ptitle">{n:,} close {_plural(n, "pass", "passes")} in {"one day" if hours == 24 else "one hour" if hours == 1 else f"{hours:g} hours"}</h1>'
            f'<p class="x-cp-lede">Each is two objects crossing within {esc(thr_txt)} of each other'
            + (f", typically at <b>{f['speed']} km a second</b>" if f["speed"] else "") + "."
            + (f" In <b>{f['nobody']:,}</b> of them both are dead, or debris, so nobody can steer out of the way." if f["nobody"] else "")
            + f" Predicted for the {hours:g} {_plural(hours, "hour", "hours")} from {esc(_when(doc['window_start']))}.</p></div>"
            + _framing(doc, f, wrecks, hours, thr_txt)
            + f'<div class="x-cp-ev" id="cp-ev" {SLOT}><div class="x-cp-wait">Loading the close passes…</div>'
            f'<script type="application/json" id="cp-land">{land}</script>'
            f'<script type="application/json" id="cp-orbits">{orbits}</script></div>'
            + _why_use() +
            '<details class="x-cp-about" id="cp-about"><summary><b>How this is worked out, and the sources</b></summary><div class="x-cp-in">'
            '<p class="x-cp-warn"><b>Screening only, not collision predictions.</b> Public element sets must not be used for '
            "conjunction (collision) assessment. A day or two ahead, a position predicted from one is typically off by "
            "hundreds of metres to tens of kilometres, depending on the object, so a predicted distance under a kilometre "
            "can really be much larger, or smaller. Satellite operators get better data and can move their satellites.</p>"
            "<p><b>By height.</b> Each pass is drawn at its real height above the ground, from the South Pole on the left to the "
            "North Pole on the right. The Earth below is a drawing: it is not to the same scale.</p>"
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
            "part of the earlier one's error, so the smallest ± figures are likely too small."
            + info("cp-nasa", "NASA Spacecraft Conjunction Assessment and Collision Avoidance Best Practices "
                   "Handbook.") + "</p>"
            "<p><b>The uncertainty filter</b> keeps passes whose ± is no larger than the choice. It opens on "
            "“Any”, which shows every pass, the not measured ones too.</p>"
            + (_history_html() if history else "")
            + f"<p><b>A screen, not a collision forecast.</b> SatTrack lists every pair passing within {esc(thr_txt)} and "
            "never gives a chance of a collision. The error figures and the method may be improved as better sources are "
            "measured.</p>"
            + '<p class="x-cp-src">Sources' + info("cp-src", f"{cite}. Positions: python-sgp4 (Brandon Rhodes, MIT). Globe: "
                                                   "CesiumJS (Apache-2.0); imagery and land outline: Natural Earth (public "
                                                   "domain).") + "</p></div></details>"
            "</div></div>")
