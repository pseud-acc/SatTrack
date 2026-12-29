"""Re-entry forecasts in Explore › Re-entries (roadmap 7.5, D-077; the owner's choices of 5 Dec 2026 on the prototype).

The data is the `reentry_predictions` dataset (D-076): Space-Track's TIP messages, one record per message, for every
object forecast in the last 10 days. Forecasts(doc, objects) groups them by object at start-up; the pages are drawn
per request, because what they say depends on the time ("in 6 h", "due", "came down"):

    /explore/reentries              Re-entries in numbers, under History (D-123; its old Events address redirects there)
    /events/reentries/soon          every forecast: the map, the timeline, the table, the objects that just came down
    /events/reentries/soon/<id>     one object: its latest forecast, its map, how the forecast narrowed, every message
    /events/reentries/history       the D-075 view (app/core/explore_reentries.py), unchanged

Rules, each from the first real messages (5 Dec 2026, 157 messages of 42 objects; D-077):
- Came down: the object's latest message was generated after its own predicted time (Space-Track's example and every
  real final message are written this way; their windows run from 1 to 120 minutes, so the window is not the test).
- Due: the latest forecast's window has passed and there is no such message. Kept, marked "awaiting confirmation",
  while the object is still in Space-Track's element sets (owner: "Keep them"); left out once it is not.
- Longitude: degrees east from 0 to 360, as Space-Track gives it. Settled from the data: 30 of the 33 messages whose
  object had an element set within 24 hours lie within 1° of the object's own ground track read that way, none read
  as degrees west. Shown as E/W of Greenwich.
- DIRECTION is shown as Space-Track gives it and is not used to draw anything: it matched the direction of travel at
  the forecast point for only 10 of those 30.
- The latitude band is ± the message's inclination (geometry, not a Space-Track field). The path is SatTrack's own
  SGP4 calculation from the object's latest element set, drawn only while the object has one, and labelled as such.

Class names are unprefixed here and prefixed "x-" on the way out, as every Explore view's.
"""
import html
import json
import math
from datetime import datetime, timedelta
from pathlib import Path

from app.core.explore_reentries import MH, MW, SOUTH, _land, proj

esc = html.escape
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
BASE = "/events" + "/reentries"   # the Events re-entry pages live under it (no page at BASE itself since D-123)
# Re-entries in numbers is an aggregate, so it lives under History (owner, 24 Dec 2026: "shouldnt this be in the explore
# page? Since it's an aggregated view of data?" ... "Yes - move it asap"; D-123); its old Events address redirects there
NUMBERS = "/explore/reentries"
TYPE = {"PAYLOAD": "p", "ROCKET BODY": "r", "DEBRIS": "d"}          # Space-Track's object type -> colour class
TYPE_NAME = {"p": "Payload", "r": "Rocket body", "d": "Debris", "u": "Type not given"}
NARROW_MINUTES = 45        # under this the window is about half an orbit: the path is drawn at full strength
PATH_ORBITS = 3            # the path covers the window, at most this many orbits either side of the forecast time
DOWN_DAYS = 2              # "Just came down": final messages of the last 2 days (set when the data was collected once a day; every six hours since 10 Dec 2026)
OVERVIEW_ROWS = 2          # the overview's list, one fewer when the "came down" line is shown: the Coming down soon panel
                           # then stands as tall as History beside it (owner, 5 Dec 2026)
NORTH = 84


def now():
    """The time the pages are drawn for (UTC). Tests replace this module's `datetime`."""
    return datetime.utcnow()


def _time(value):
    return datetime.fromisoformat(value[:19]) if value else None


def f_time(t):
    return f"{t.day} {MON[t.month - 1]}, {t:%H:%M}"


def f_window(w):
    if w is None:
        return "window not given"
    return f"±{round(w / 60)} h" if w >= 120 else f"±{w} min"


def f_window_words(w):
    if w is None:
        return "window not given"
    if w >= 120:
        return f"give or take {round(w / 60)} hours"
    return f"give or take {w} minute{'' if w == 1 else 's'}"


def f_rel(t, at):
    h = (t - at).total_seconds() / 3600
    if abs(h) < 1:
        m = round(abs(h) * 60)
        return f"in {m} min" if h >= 0 else f"{m} min ago"
    if abs(h) < 48:
        return f"in {round(h)} h" if h >= 0 else f"{round(-h)} h ago"
    return f"in {round(h / 24)} days" if h >= 0 else f"{round(-h / 24)} days ago"


def f_next(t, at):
    """The next forecast's time in words: "in 5 h", or "was due 20 min ago" once its predicted time has passed but
    its window hasn't (the object is still forecast, not yet due)."""
    return f_rel(t, at) if t >= at else f"was due {f_rel(t, at)}"


def f_next_stat(t, at, window):
    """The "to the next" figure and its label. Before the predicted time: "5 h" / "to the next, ±13 h". After it,
    inside the window: "20 min ago" / "since the next was due, ±13 h" (never strip "in " out of "20 min ago")."""
    if t >= at:
        return f_rel(t, at).removeprefix("in "), f"to the next, {f_window(window)}"
    return f_rel(t, at), f"since the next was due, {f_window(window)}"


def east_west(lon):
    """Space-Track's longitude (degrees east, 0 to 360) as degrees east or west of Greenwich."""
    return (lon + 180) % 360 - 180


def f_place(lat, lon):
    if lat is None or lon is None:
        return "not given"
    lon = east_west(lon)
    return f"{abs(lat):.1f}° {'S' if lat < 0 else 'N'}, {abs(lon):.1f}° {'W' if lon < 0 else 'E'}"


class Forecasts:
    """The dataset grouped by object: {satcat_id: object}, each with its messages oldest first and its latest."""

    def __init__(self, doc, objects=None):
        self.generated_at = _time(doc.get("generated_at"))
        self.caution = doc.get("caution") or ""
        self.attribution = list(doc.get("attribution") or [])
        by = {}
        for r in doc.get("records") or []:
            issued, due = _time(r.get("message_epoch")), _time(r.get("predicted_decay_epoch"))
            if issued is None or due is None:   # a message that cannot be placed in time says nothing the pages can show
                continue
            by.setdefault(r["satcat_id"], []).append({
                "id": r["tip_message_id"], "issued": issued, "due": due, "window": r.get("decay_window_minutes"),
                "lat": r.get("predicted_latitude"), "lon": r.get("predicted_longitude"), "dir": r.get("decay_direction"),
                "next": r.get("next_report_hours"), "inc": r.get("tip_inclination"), "hi": r.get("flag_high_interest") == 1,
                "latest": r.get("flag_latest_message") == 1, "name": r.get("object_name"), "type": r.get("object_type")})
        elements = {r["satcat_id"]: r for r in (objects or []) if r["satcat_id"] in by}
        self.objects = {}
        for sid, msgs in by.items():
            msgs.sort(key=lambda m: (m["issued"], m["id"]))
            last = next((m for m in reversed(msgs) if m["latest"]), msgs[-1])
            inc = last["inc"]
            self.objects[sid] = {
                "id": sid, "msgs": msgs, "last": last, "hi": last["hi"],
                # Space-Track's name and type are in the dataset while the object is in the element sets (D-076)
                "tracked": last["name"] is not None, "name": last["name"] or f"Object {sid}",
                "type": TYPE.get(last["type"], "u"), "inc": inc,
                "band": None if inc is None else min(inc, 180 - inc), "elements": elements.get(sid), "satrec": None}

    def __len__(self):
        return len(self.objects)

    def get(self, satcat_id):
        return self.objects.get(satcat_id)

    # ---- states
    @staticmethod
    def state(o, at):
        """down (came down), due, gone (due and no longer in the element sets), narrow or wide."""
        m = o["last"]
        if m["issued"] > m["due"]:
            return "down"
        if at > m["due"] + timedelta(minutes=m["window"] or 0):
            return "due" if o["tracked"] else "gone"
        return "narrow" if m["window"] is not None and m["window"] <= NARROW_MINUTES else "wide"

    def soon(self, at):
        """Objects whose forecast is still open: soonest first. The one list every page counts (late() has the rest)."""
        return sorted((o for o in self.objects.values() if self.state(o, at) in ("wide", "narrow")),
                      key=lambda o: (o["last"]["due"], o["id"]))

    def late(self, at):
        """Objects past their forecast window with no final message, still in the element sets (owner, 5 Dec 2026: "Keep
        them"): newest first. Listed apart from the open forecasts, so none is counted or named as the next one down."""
        return sorted((o for o in self.objects.values() if self.state(o, at) == "due"),
                      key=lambda o: (o["last"]["due"], o["id"]), reverse=True)

    @staticmethod
    def next_down(soon, at):
        """The next one down: the first whose predicted time is still ahead, else the first still inside its window."""
        return next((o for o in soon if o["last"]["due"] >= at), soon[0] if soon else None)

    @staticmethod
    def seen_after(o):
        """When the object was still tracked after its window closed (its element set's epoch), or None if we hold no
        orbit that late: then nothing says whether it is still up."""
        m = o["last"]
        try:
            seen = _time((o["elements"] or {}).get("epoch"))
        except (TypeError, ValueError):
            return None
        return seen if seen and seen > m["due"] + timedelta(minutes=m["window"] or 0) else None

    def downs(self, at):
        """Objects whose final message says they came down in the last DOWN_DAYS days: newest first."""
        since = at - timedelta(days=DOWN_DAYS)
        return sorted((o for o in self.objects.values() if self.state(o, at) == "down" and o["last"]["due"] >= since),
                      key=lambda o: (o["last"]["due"], o["id"]), reverse=True)

    # ---- the path (SatTrack's calculation)
    def path(self, o, at):
        """[(minutes from the forecast time, lon, lat)] every 30 s, or [] without an element set. Covers the window, at
        most PATH_ORBITS orbits either side; 10 minutes either side once the object has come down."""
        if not o["elements"]:
            return []
        from app.helper.helper__satellite_position import OMM_FIELDS_OBJECTS, _build_satrec, teme2geodetic
        import numpy as np
        from sgp4.api import jday
        if o["satrec"] is None:
            try:
                o["satrec"] = _build_satrec(o["elements"], "omm", OMM_FIELDS_OBJECTS)
            except (KeyError, TypeError, ValueError):
                o["elements"] = None
                return []
        m = o["last"]
        period = o["elements"].get("orbital_period") or 90.0
        span = 10.0 if self.state(o, at) == "down" else max(5.0, min(m["window"] or 0, PATH_ORBITS * period))
        steps = int(span * 2)
        times = [m["due"] + timedelta(seconds=30 * k) for k in range(-steps, steps + 1)]
        parts = np.array([(t.year, t.month, t.day, t.hour, t.minute, t.second) for t in times])
        jd, fr = jday(parts[:, 0], parts[:, 1], parts[:, 2], parts[:, 3], parts[:, 4], parts[:, 5])
        err, r, _ = o["satrec"].sgp4_array(jd, fr)
        lat, lon, _ = teme2geodetic(r[:, 0], r[:, 1], r[:, 2], times)
        return [(k / 2, float(lon[i]), float(lat[i])) for i, k in enumerate(range(-steps, steps + 1))
                if err[i] == 0 and math.isfinite(lat[i]) and math.isfinite(lon[i])]


# ---------------------------------------------------------------- words
def badge(state):
    return {"due": '<span class="fx-badge fx-b-due">Due · awaiting confirmation</span>',
            "gone": '<span class="fx-badge fx-b-due">No longer tracked</span>',
            "down": '<span class="fx-badge fx-b-down">Came down</span>',
            "narrow": f'<span class="fx-badge fx-b-narrow">Under ±{NARROW_MINUTES} min</span>'}.get(state, "")


def when_text(o, state, at):
    m = o["last"]
    if state == "down":
        return f"Came down {f_time(m['due'])} UTC"
    if state in ("due", "gone"):
        return "Due"
    return "Any time now" if m["due"] < at else f_rel(m["due"], at)   # past the predicted time, inside the window


def where_text(o, state, has_path):
    m = o["last"]
    if state == "down":
        return (f"Space-Track's final message: it reached 10 km above {f_place(m['lat'], m['lon'])} at "
                f"{f_time(m['due'])} UTC, {f_window(m['window'])}.")
    if state == "due":
        return ("Past its forecast window with no confirmation yet. Space-Track confirms with a final message, or the "
                "object drops out of its orbit data.")
    if state == "gone":
        return ("Past its forecast window, and no longer in Space-Track's orbit data. Space-Track has not published a "
                "final message for it.")
    band = o["band"]
    if state == "narrow":
        lead = "The window is under half an orbit, so the place narrows"
        return lead + (": the line is the stretch of path it flies in that time." if has_path else ".")
    tail = ""
    if has_path:
        orbits = round((m["window"] or 0) / ((o["elements"] or {}).get("orbital_period") or 90.0))
        tail = (f" The window spans about {orbits} orbits; the line shows the {PATH_ORBITS} either side of the forecast "
                "time, brightest closest to it." if orbits > PATH_ORBITS else
                " The line is the path it flies during the window, brightest closest to the forecast time.")
    if band is None:
        return "Space-Track gives no inclination for it, so no band is drawn." + tail
    if band >= 80:
        return "Could come down almost anywhere: its orbit passes over nearly every latitude." + tail
    return f"Could come down anywhere between {band:.1f}° S and {band:.1f}° N (shaded), the latitudes its orbit passes over." + tail


def sat_line(o, state):
    """The one line for the satellite page: "Around 7 Dec, 03:00 UTC, give or take 9 hours"."""
    m = o["last"]
    if state == "down":
        return f"Came down {f_time(m['due'])} UTC (Space-Track's final message)"
    if state in ("due", "gone"):
        return "Due: its forecast window has passed; awaiting confirmation"
    return f"Around {f_time(m['due'])} UTC, {f_window_words(m['window'])}"


def _hi(o):
    return '<span class="fx-hi" title="Space-Track marks this object as high interest">●</span>' if o["hi"] else ""


def _chip(o):
    return f'<i class="sw fx-{o["type"]}"></i>'


def _link(o):
    return f'{BASE}/soon/{o["id"]}'


# ---------------------------------------------------------------- map (Equal Earth, as the History view's)
_LAND = None


def _land_path():
    global _LAND
    if _LAND is None:
        topo = json.loads((Path(__file__).parent / "data" / "world_110m.json").read_text(encoding="utf-8"))
        _LAND = _land(topo)
    return _LAND


def _pts(points):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


OUTLINE = "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in [proj(-180, a) for a in range(NORTH, SOUTH - 1, -3)]
                         + [proj(180, a) for a in range(SOUTH, NORTH + 1, 3)]) + "Z"


def band_svg(o):
    """The latitudes the orbit passes over: a faint tint with dashed edges, following the map's curved sides."""
    if o["band"] is None:
        return ""
    north, south = min(o["band"], NORTH), max(-o["band"], SOUTH)
    top = [proj(lon, north) for lon in range(-180, 181, 4)]
    bottom = [proj(lon, south) for lon in range(180, -181, -4)]
    right = [proj(180, north - (north - south) * k / 20) for k in range(1, 20)]
    left = [proj(-180, south + (north - south) * k / 20) for k in range(1, 20)]
    return (f'<polygon class="fx-band" points="{_pts(top + right + bottom + left)}"/>'
            f'<polyline class="fx-edge" points="{_pts(top)}"/><polyline class="fx-edge" points="{_pts(bottom)}"/>')


def path_svg(points, bold):
    """The path as short runs, each fainter the further it is from the forecast time (one strength when bold)."""
    if len(points) < 2:
        return ""
    span = max(abs(points[0][0]), abs(points[-1][0]), 1e-9)
    out, run, run_t = [], [], []

    def flush():
        if len(run) > 1:
            mid = sum(run_t) / len(run_t)
            op = 0.9 if bold else max(0.12, 0.6 * (1 - min(1, abs(mid) / span)) ** 1.5)
            out.append(f'<polyline class="fx-path{" fx-bold" if bold else ""}" opacity="{op:.2f}" points="{_pts(run)}"/>')

    prev_x = prev_t = None
    for t, lon, lat in points:
        x, y = proj(lon, lat)
        wrapped = prev_x is not None and abs(x - prev_x) > MW / 2
        gap = prev_t is not None and t - prev_t > 1.01     # a failed propagation step
        if wrapped or gap or len(run) >= 17:
            flush()
            last = None if (wrapped or gap) else (run[-1], run_t[-1])
            run, run_t = ([last[0]], [last[1]]) if last else ([], [])
        run.append((x, y))
        run_t.append(t)
        prev_x, prev_t = x, t
    flush()
    return "".join(out)


def _dot_xy(o):
    m = o["last"]
    return None if m["lat"] is None or m["lon"] is None else proj(east_west(m["lon"]), m["lat"])


def layer_svg(F, o, state, at, on=False, own=False):
    """One object's band, path and ringed 10 km point. own: the object's own map (the dot in the forecast colour)."""
    points = F.path(o, at)
    xy = _dot_xy(o)
    ring = (f'<circle class="fx-ring" cx="{xy[0]:.1f}" cy="{xy[1]:.1f}" r="15"/>'
            f'<circle class="fx-dot {"fx-own" if own else "fx-" + o["type"]}" cx="{xy[0]:.1f}" cy="{xy[1]:.1f}" r="7"/>' if xy else "")
    bold = state in ("narrow", "down")
    return (f'<g class="fx-layer{" fx-on" if on else ""}" data-fx-obj="{o["id"]}">' + ("" if state == "down" else band_svg(o))
            + path_svg(points, bold) + ring + "</g>"), bool(points)


def map_svg(inner, label):
    """One map. The land outline is about 100 kB, so a page holds it once (land_defs) and every map refers to it."""
    return (f'<svg class="fx-map" viewBox="0 0 {MW:.0f} {MH:.0f}" role="img" aria-label="{esc(label)}">'
            f'<path class="rx-ocean" d="{OUTLINE}"/><use class="rx-land" href="#fx-land"/>{inner}</svg>')


def land_defs():
    return f'<svg class="fx-defs" width="0" height="0" aria-hidden="true"><defs><path id="fx-land" d="{_land_path()}"/></defs></svg>'


# ---------------------------------------------------------------- page parts
def tabs(active):
    """The head of the two Events pages (owner, 12 Dec 2026): the dated records, Coming down soon and Re-entered
    objects, with a plain link to the aggregate page, Re-entries in numbers. "Events" in the crumbs opens /events (D-115)."""
    items = (("soon", "Coming down soon", BASE + "/soon"), ("history", "Re-entered objects", BASE + "/history"))
    # round 5 (owner, 12 Dec 2026: "on the events page - for reentries, there should be a link to reentries in
    # numbers"): the two event pages as two equal tabs, and the numbers page as a link of its own, with words
    # that say what it is, at the right of the same line (under the tabs on a phone)
    return ('<div class="crumbs"><a href="/events">Events</a> <span>/</span> Re-entries</div><div class="fx-head">'
            '<nav class="fx-tabs fx-tabs2" aria-label="Re-entry events">'
            + "".join(f'<a href="{href}"{" class=\"fx-on\" aria-current=\"page\"" if key == active else ""}>{label}</a>'
                      for key, label, href in items)
            + f'</nav><a class="fx-numlink" id="fx-to-numbers" href="{NUMBERS}"><span><b>Re-entries in numbers</b>'
              '<small>Totals, trends, land or sea</small></span><i aria-hidden="true">›</i></a></div>')


def events_links(F, history, at):
    """The numbers page's plain links to the two Events pages, each with its count."""
    soon = len(F.soon(at))
    past = f'{history["count"]:,} in the last 12 months' if history else "the last 12 months"
    # round 5 (owner, 12 Dec 2026: "the links to the events are somewhat hidden, made it easier to select"): two
    # link cards under the page's opening lines, each the whole width of its column and at least 64 px tall
    return ('<div class="rx-golinks" id="rx-events"><span class="rx-gohead">The events themselves</span>'
            f'<a class="rx-golink" id="rx-go-soon" href="{BASE}/soon"><span><b>Coming down soon</b>'
            f'<small>{soon} forecast{"" if soon == 1 else "s"} open, from Space-Track</small></span><i aria-hidden="true">›</i></a>'
            f'<a class="rx-golink" id="rx-go-list" href="{BASE}/history"><span><b>Re-entered objects</b>'
            f'<small>{past}, on a globe and in a list</small></span><i aria-hidden="true">›</i></a></div>')


def cite(F):
    stamp = f", data of {f_time(F.generated_at)} UTC" if F.generated_at else ""
    return (f'<p class="srcline" id="fx-cite">{esc(". ".join(F.attribution) or "Re-entry forecasts: USSPACECOM via Space-Track.org (TIP messages)")}'
            f'{stamp}. SatTrack collects the forecasts every six hours, so the newest may be up to six hours old. '
            "The band and the path are SatTrack's own drawing from the orbit, not part of Space-Track's forecast.</p>")


def caveat(F):
    return f'<p class="fx-caveat" id="fx-caution">Space-Track: “{esc(F.caution)}”</p>' if F.caution else ""


def empty(F):
    stamp = f" ({f_time(F.generated_at)} UTC)" if F.generated_at else ""
    return (f'<div class="fx-empty" id="fx-none"><b>No forecasts right now.</b> Space-Track had no open re-entry forecasts in '
            f'SatTrack\'s latest data{stamp}. <a href="{BASE}/history">See past re-entries</a></div>')


def history_figures(recent):
    """What the overview says about the History half, counted from reentries_recent: the count, a day, by type, and
    GCAT's largest programme family. None without the dataset."""
    if not recent:
        return None
    from collections import Counter
    kinds = Counter("D" if r["sat_type_class"] == "C" else r["sat_type_class"] for r in recent)
    fam = Counter(r.get("satellite_program_family") for r in recent if r.get("satellite_program_family"))
    # places (look refresh round 5): GCAT's place for each object that has one, by SATCAT number, for tip_match()
    places = {r["satcat_id"]: (r["descent_latitude"], r["descent_longitude"]) for r in recent
              if r.get("satcat_id") and r.get("descent_latitude") is not None and r.get("descent_longitude") is not None}
    out = {"count": len(recent), "kinds": dict(kinds), "top": fam.most_common(1)[0] if fam else None}
    out["places"] = places
    return out


def tip_match(F, history):
    """PREVIEW round 5: one sentence on where GCAT's places come from, measured from the two datasets in use: how many
    objects are in both GCAT's list and Space-Track's final re-entry messages, how many of those places agree to the
    degree, and the time windows those messages give. "" when no object is in both."""
    places = (history or {}).get("places") or {}
    both = [(o["last"], places[sid]) for sid, o in F.objects.items()
            if sid in places and o["last"]["issued"] > o["last"]["due"] and o["last"]["lat"] is not None and o["last"]["lon"] is not None]
    if not both:
        return ""
    same = sum(1 for m, (lat, lon) in both if abs(m["lat"] - lat) <= 1 and abs((east_west(m["lon"]) - lon + 180) % 360 - 180) <= 1)
    windows = sorted(m["window"] for m, _ in both if m["window"] is not None)
    k = len(both)
    agree = (("both match" if k == 2 else f"all {k} match") if same == k else f"{same} match") if k > 1 else ("it matches" if same else "it does not match")
    span = "" if not windows else (f", timed to within {windows[0]} minute{'' if windows[0] == 1 else 's'} either way" if windows[0] == windows[-1]
                                   else f", timed to within {windows[0]} to {windows[-1]} minutes either way")
    return (f"For the {k} object{'' if k == 1 else 's'} that {'is' if k == 1 else 'are'} also in the Space-Track re-entry messages SatTrack holds, {agree} "
            f"the final message's point to the degree: the point above which the object passed 10 km height{span}.")


def soon_count(F, at=None):
    return len(F.soon(at or now())) if F else 0


# ---------------------------------------------------------------- overview
def render_overview(F, history, at):
    soon, downs = F.soon(at), F.downs(at)
    out = ['<div class="frame"><div class="page fx-page" id="fx-overview">', tabs("overview"),
           '<h1 class="ptitle">Re-entries</h1><p class="plede">What has come back down from orbit, and what Space-Track '
           "forecasts will come down next.</p><div class=\"fx-two\">"]
    left = ['<div class="panel" id="fx-ov-soon"><div class="phead"><h2>Coming down soon</h2></div>']
    if soon:
        nxt = F.next_down(soon, at)
        days = max(1, math.ceil(max((o["last"]["due"] - at).total_seconds() for o in soon) / 86400))
        lead = f'<b>{len(soon)} object{"" if len(soon) == 1 else "s"}</b> forecast to come down in the next {days} day{"" if days == 1 else "s"}'
        if nxt:
            lead += f'; the next {f_next(nxt["last"]["due"], at)}, {f_window(nxt["last"]["window"])}'
        left.append(f'<p class="fx-lead">{lead}.</p><ul class="fx-short">')
        for o in soon[:OVERVIEW_ROWS - (1 if downs else 0)]:
            st = F.state(o, at)
            left.append(f'<li><a href="{_link(o)}">{_chip(o)}<span>{esc(o["name"])}</span>{_hi(o)}</a>'
                        f'<span class="fx-when{" fx-due" if st == "due" else ""}">{when_text(o, st, at)}'
                        f'{"" if st == "due" else " <small>" + f_window(o["last"]["window"]) + "</small>"}</span></li>')
        left.append("</ul>")
    else:
        left.append(empty(F))
    if downs:
        left.append(f'<p class="fx-downline"><span class="fx-badge fx-b-down">{len(downs)}</span> came down in the last {DOWN_DAYS} days, '
                    "with Space-Track's final position</p>")
    if soon or downs:
        left.append(f'<a class="cta" id="fx-go-soon" href="{BASE}/soon">Coming down soon</a>')
    left.append("</div>")
    right = ['<div class="panel" id="fx-ov-history"><div class="phead"><h2>History</h2></div>']
    if history:
        c = history["count"]
        lead = f'<b>{c:,} objects</b> came down in the last 12 months, about {c / 365:.0f} a day.'
        if history["top"]:
            name, k = history["top"]
            lead += f" GCAT's {esc(name)} programme accounts for {k:,} of them ({100 * k / c:.0f}%)."
        right.append(f'<p class="fx-lead">{lead}</p><div class="legend">'
                     + "".join(f'<span><i class="sw rx-{k.lower()}"></i>{lab} <b>{history["kinds"].get(k, 0):,}</b></span>'
                               for k, lab in (("P", "Payloads"), ("R", "Rocket bodies"), ("D", "Debris"))) + "</div>")
    right.append('<p class="hint">Re-entries each year since 1957, how they came down, how long they stayed up, where, '
                 f'and the full list, from GCAT.</p><a class="cta" id="fx-go-history" href="{BASE}/history">History</a></div>')
    out += left + right + ["</div>", cite(F) if soon or downs else "", "</div></div>"]
    return "".join(out)


# ---------------------------------------------------------------- coming down soon
def _timeline(F, soon, at, first=0):
    hours = max((o["last"]["due"] - at).total_seconds() / 3600 for o in soon)
    days = min(max(4, math.ceil(hours / 24)), 10)
    span, lead = days * 24.0, 8.0
    pos = lambda h: max(0.0, min(100.0, (h + lead) / (span + lead) * 100))
    ticks = "".join(f'<i style="left:{pos(d * 24):.2f}%">{"now" if d == 0 else f"+{d} d"}</i>' for d in range(0, days + 1, 1 if days <= 5 else 2))
    rows = []
    for i, o in enumerate(soon):
        m, st = o["last"], F.state(o, at)
        h = (m["due"] - at).total_seconds() / 3600
        w = (m["window"] or 0) / 60
        a, b = pos(h - w), pos(h + w)
        rows.append(
            f'<button type="button" class="fx-row" data-fx-pick="{o["id"]}" aria-pressed="{"true" if i == first else "false"}">'
            f'<span class="fx-nm">{_chip(o)}<span>{esc(o["name"])}</span>{_hi(o)}</span>'
            f'<span class="fx-trk"><i class="fx-now" style="left:{pos(0):.2f}%"></i>'
            f'<i class="fx-win fx-{o["type"]}" style="left:{a:.2f}%;width:{max(0.8, b - a):.2f}%"></i>'
            f'<i class="fx-pt fx-{o["type"]}" style="left:{pos(h):.2f}%"></i></span>'
            f'<span class="fx-when{" fx-due" if st == "due" else ""}">{when_text(o, st, at)} <small>{f_window(m["window"])}</small></span></button>')
    return (f'<div class="fx-strip"><div class="fx-axis"><span></span><span class="fx-ticks">{ticks}</span><span></span></div>'
            + "".join(rows) + "</div>"), days


def late_panel(late):
    """The objects past their forecast window with no final message: what was forecast, and whether they are still up."""
    if not late:
        return ""
    rows = []
    for o in late:
        m, seen = o["last"], Forecasts.seen_after(o)
        now_text = f"Still in orbit on {f_time(seen)}" if seen else "No word yet"
        rows.append(f'<tr><td data-l="Object"><a href="{_link(o)}">{esc(o["name"])}</a>{_hi(o)}</td>'
                    f'<td data-l="Type"><span>{_chip(o)} {TYPE_NAME[o["type"]]}</span></td>'
                    f'<td data-l="Was forecast (UTC)" class="rx-nw"><span>{f_time(m["due"])}</span></td>'
                    f'<td data-l="Window"><span>{f_window(m["window"])}</span></td>'
                    f'<td data-l="Since then (UTC)" class="rx-nw"><span>{now_text}</span></td></tr>')
    n = len(late)
    return ('<div class="panel" id="fx-late"><div class="phead"><h2>Past their forecast time</h2>'
            f'<span class="lt">{n} object{"" if n == 1 else "s"}, not counted above</span></div>'
            '<p class="hint">Their forecast window has closed and Space-Track hasn\'t confirmed a re-entry. "Still in orbit" means '
            'a newer orbit has been published since it closed, so they stayed up longer than forecast.</p>'
            '<div class="tscroll"><table class="rx-table fx-table"><thead><tr><th>Object</th><th>Type</th><th>Was forecast (UTC)</th>'
            '<th>Window</th><th>Since then (UTC)</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div></div>")


def render_soon(F, at):
    soon, downs, late = F.soon(at), F.downs(at), F.late(at)
    out = ['<div class="frame"><div class="page fx-page" id="fx-soon">', land_defs(), tabs("soon")]
    if not soon and not downs and not late:
        return "".join(out + ['<h1 class="ptitle">Coming down soon</h1>', empty(F), "</div></div>"])
    nxt = F.next_down(soon, at)
    n = len(soon)
    title = (f'{n} open forecast{"" if n == 1 else "s"}' + (f'; the next {f_next(nxt["last"]["due"], at)}' if nxt else "")) if soon else "Coming down soon"
    out.append(f'<h1 class="ptitle">{title}</h1><p class="plede">Objects Space-Track forecasts will re-enter the atmosphere, '
               "from its TIP (Tracking and Impact Prediction) messages.</p>")
    if soon:
        out.append('<div class="stats">'
                   f'<div class="stat"><div class="sv">{n}</div><div class="sl">object{"" if n == 1 else "s"} with an open forecast</div></div>'
                   f'<div class="stat"><div class="sv">{sum(1 for o in soon if o["hi"])}</div><div class="sl">marked high interest by Space-Track <span class="fx-hi">●</span></div></div>'
                   + (('<div class="stat"><div class="sv">{}</div><div class="sl">{}</div></div>'.format(*f_next_stat(nxt["last"]["due"], at, nxt["last"]["window"]))) if nxt else "")
                   + "</div>")
    if downs:
        cards = []
        for o in downs:
            m = o["last"]
            layer, _ = layer_svg(F, o, "down", at, on=True, own=True)
            cards.append(f'<a class="fx-down" href="{_link(o)}"><span class="fx-dname">{_chip(o)}<b>{esc(o["name"])}</b></span>'
                         f'<span class="fx-dwhen">{f_time(m["due"])} UTC {f_window(m["window"])} · final message</span>'
                         + map_svg(layer, f"Where {o['name']} reached 10 km, from Space-Track's final message") + "</a>")
        out.append(f'<div class="panel" id="fx-downs"><div class="phead"><h2>Just came down</h2><span class="lt">Final messages of the last {DOWN_DAYS} days</span></div>'
                   f'<div class="fx-downs">{"".join(cards)}</div></div>')
    if soon:
        layers, infos, dots = [], [], []
        first = soon.index(nxt) if nxt else 0   # the map opens on the next forecast, not on one that is overdue
        for i, o in enumerate(soon):
            st = F.state(o, at)
            layer, has_path = layer_svg(F, o, st, at, on=i == first)
            layers.append(layer)
            m = o["last"]
            infos.append(f'<div class="fx-info{" fx-on" if i == first else ""}" data-fx-obj="{o["id"]}">{_chip(o)}<b>{esc(o["name"])}</b>{_hi(o)} · '
                         + ("due, awaiting confirmation" if st == "due" else f'{f_time(m["due"])} UTC, {f_window(m["window"])}')
                         + f' <a href="{_link(o)}">Open its forecast</a><p class="hint">{where_text(o, st, has_path)}</p></div>')
            xy = _dot_xy(o)
            if xy:
                dots.append(f'<circle class="fx-dot fx-pick fx-{o["type"]}{" fx-sel" if i == first else ""}" cx="{xy[0]:.1f}" cy="{xy[1]:.1f}" r="7" '
                            f'data-fx-pick="{o["id"]}" tabindex="0" role="button" aria-label="{esc(o["name"])}" '
                            f'data-tip="{esc(o["name"])}|{TYPE_NAME[o["type"]]}|{f_time(m["due"])} UTC, {f_window(m["window"])}"/>')
        strip, days = _timeline(F, soon, at, first)
        key = "".join(f'<span><i class="sw fx-{k}"></i>{TYPE_NAME[k]}</span>' for k in ("p", "r", "d", "u") if any(o["type"] == k for o in soon))
        out.append('<div class="fx-group">'
                   f'<div class="panel" id="fx-where"><div class="phead"><h2>Where they could come down</h2><div class="legend">{key}</div></div>'
                   + map_svg("".join(dots) + "".join(layers), "World map of Space-Track's 10 km point for every forecast object")
                   + "".join(infos)
                   + '<p class="hint">Dots: Space-Track\'s 10 km point for each object, coloured by type. Select a dot, or a row below, '
                     "to see that object's band and path. The path is worked out by SatTrack from the orbit.</p></div>"
                   f'<div class="panel" id="fx-timeline"><div class="phead"><h2>The next {days} days</h2></div>{strip}'
                   '<p class="hint">Bars are Space-Track\'s ± window; colour is object type; <span class="fx-hi">●</span> high interest. '
                   "Select a row to show it on the map.</p></div></div>")
        rows = []
        for o in soon:
            m, st = o["last"], F.state(o, at)
            due = " fx-due" if st == "due" else ""
            rows.append(f'<tr><td data-l="Object"><a href="{_link(o)}">{esc(o["name"])}</a>{_hi(o)}</td>'
                        f'<td data-l="Type"><span>{_chip(o)} {TYPE_NAME[o["type"]]}</span></td>'
                        f'<td data-l="Forecast (UTC)" class="rx-nw{due}"><span>{f_time(m["due"])}{" · due" if st == "due" else ""}</span></td>'
                        f'<td data-l="Window"><span>{f_window(m["window"])}</span></td><td data-l="Message (UTC)" class="rx-nw"><span>{f_time(m["issued"])}</span></td>'
                        f'<td data-l="Next report"><span>{str(m["next"]) + " h" if m["next"] else "—"}</span></td>'
                        f'<td data-l="At 10 km over" class="rx-nw"><span>{f_place(m["lat"], m["lon"])}</span></td></tr>')
        out.append('<div class="panel" id="fx-every"><div class="phead"><h2>Every open forecast</h2></div><div class="tscroll"><table class="rx-table fx-table"><thead><tr>'
                   "<th>Object</th><th>Type</th><th>Forecast (UTC)</th><th>Window</th><th>Message (UTC)</th><th>Next report</th><th>At 10 km over</th>"
                   "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div></div>")
    out += [late_panel(late), caveat(F), cite(F), "</div></div>"]
    return "".join(out)


# ---------------------------------------------------------------- one object
def funnel_svg(o, state, at, narrow):
    msgs = o["msgs"]
    w, left, right, top, bottom = (360, 86, 54, 8, 26) if narrow else (560, 104, 60, 8, 26)
    rh = 30
    h = top + bottom + rh * len(msgs)
    cap = lambda m: timedelta(minutes=min(m["window"] or 0, 720))
    t0 = min(m["issued"] for m in msgs)
    t1 = max(max(m["due"] + cap(m) for m in msgs), at + timedelta(hours=2) if state != "down" else msgs[-1]["issued"])
    t0 -= (t1 - t0) * 0.03
    total = (t1 - t0).total_seconds() or 1.0
    x = lambda t: left + max(0.0, min(1.0, (t - t0).total_seconds() / total)) * (w - left - right)
    out = [f'<svg class="chart fx-funnel {"narrow" if narrow else "wide"}" viewBox="0 0 {w} {h}" role="img" '
           f'aria-label="How Space-Track\'s forecast for {esc(o["name"])} narrowed, message by message">']
    day = datetime(t0.year, t0.month, t0.day) + timedelta(days=1)
    days = []
    while day <= t1:
        days.append(day)
        day += timedelta(days=1)
    every = max(1, math.ceil(len(days) / (4 if narrow else 7)))
    for i, d in enumerate(days):
        out.append(f'<line class="grid" x1="{x(d):.1f}" x2="{x(d):.1f}" y1="{top}" y2="{h - bottom}"/>')
        if i % every == 0:
            out.append(f'<text class="tick" x="{x(d):.1f}" y="{h - 8}" text-anchor="middle">{d.day} {MON[d.month - 1]}</text>')
    if state != "down":
        out.append(f'<line class="fx-nowline" x1="{x(at):.1f}" x2="{x(at):.1f}" y1="{top}" y2="{h - bottom}"/>')
    for i, m in enumerate(msgs):
        y = top + i * rh + rh / 2
        win = timedelta(minutes=m["window"] or 0)
        a, b = x(m["due"] - win), x(m["due"] + win)
        out.append(f'<text class="tick" x="{left - 8}" y="{y + 4:.1f}" text-anchor="end">{f_time(m["issued"])}</text>'
                   f'<line class="fx-issued" x1="{x(m["issued"]):.1f}" x2="{x(m["issued"]):.1f}" y1="{y - 6:.1f}" y2="{y + 6:.1f}"/>'
                   f'<rect class="fx-fwin" x="{a:.1f}" y="{y - 5:.1f}" width="{max(2.0, b - a):.1f}" height="10" rx="5"/>'
                   f'<circle class="fx-fdot" cx="{x(m["due"]):.1f}" cy="{y:.1f}" r="4.5"/>'
                   f'<text class="fx-flabel" x="{min(b + 6, w - right + 4):.1f}" y="{y + 4:.1f}">{f_window(m["window"])}</text>')
    return "".join(out) + "</svg>"


def render_object(F, o, at):
    m, st = o["last"], F.state(o, at)
    layer, has_path = layer_svg(F, o, st, at, on=True, own=True)
    if st == "down":
        big = f"Came down {f_time(m['due'])} UTC"
    elif st in ("due", "gone"):
        big = "Due: window passed"
    else:
        big = f"{f_time(m['due'])} UTC, {f_window(m['window'])}"
    sub = ("" if st in ("down", "due", "gone") else f_rel(m["due"], at) + " · ") + f"latest message {f_time(m['issued'])} UTC"
    if m["next"] and st not in ("down", "gone"):
        sub += f" · next report due {m['next']} h after it"
    inc = f" · inclination {o['inc']:.1f}°" if o["inc"] is not None else ""
    key = ["Ringed dot: Space-Track's 10 km point."]
    if st != "down" and o["band"] is not None:
        key.append("Shaded: the latitudes its orbit passes over.")
    if has_path:
        key.append("Line: its path, worked out by SatTrack from the orbit.")
    actions = (f'<a class="chip" id="fx-open-globe" href="/sat_visualisation#v=1&amp;sat={o["id"]}">Show it on the globe</a>'
               f'<a class="chip" id="fx-open-page" href="/satellite/{o["id"]}">Satellite page</a>' if o["tracked"] else "")
    rows = "".join(
        f'<tr><td data-l="Issued (UTC)" class="rx-nw"><span>{f_time(x["issued"])}</span></td><td data-l="Forecast (UTC)" class="rx-nw"><span>{f_time(x["due"])}</span></td>'
        f'<td data-l="Window"><span>{f_window(x["window"])}</span></td><td data-l="At 10 km over" class="rx-nw"><span>{f_place(x["lat"], x["lon"])}</span></td>'
        f'<td data-l="Direction"><span>{esc(x["dir"] or "—")}</span></td><td data-l="Next report"><span>{str(x["next"]) + " h" if x["next"] else "—"}</span></td></tr>'
        for x in reversed(o["msgs"]))
    n = len(o["msgs"])
    return "".join([
        '<div class="frame"><div class="page fx-page" id="fx-object">', land_defs(), tabs("soon"),
        f'<a class="fx-back" href="{BASE}/soon">‹ All forecasts</a>',
        f'<h1 class="ptitle" id="fx-name">{_chip(o)}{esc(o["name"])}{" <span class=\"fx-hi\">● High interest</span>" if o["hi"] else ""}{badge(st)}</h1>',
        f'<p class="plede">{TYPE_NAME[o["type"]]} · SATCAT {o["id"]}{inc} · {n} message{"" if n == 1 else "s"} from Space-Track</p>',
        '<div class="fx-two"><div class="panel">',
        f'<div class="fx-big" id="fx-big">{big}</div><p class="fx-sub">{sub}</p><p class="fx-where">{where_text(o, st, has_path)}</p>',
        map_svg(layer, f"Where {o['name']} could come down"), f'<p class="hint">{" ".join(key)}</p>',
        f'<div class="fx-actions">{actions}</div></div>',
        '<div class="panel"><div class="phead"><h2>How the forecast narrowed</h2></div>',
        funnel_svg(o, st, at, False), funnel_svg(o, st, at, True),
        f'<p class="hint">Tick: when the message was issued · dot: forecast · bar: ± window{"" if st == "down" else " · green line: now"}</p></div></div>',
        '<div class="panel" id="fx-messages"><div class="phead"><h2>Every message</h2></div><div class="tscroll"><table class="rx-table fx-table"><thead><tr>'
        "<th>Issued (UTC)</th><th>Forecast (UTC)</th><th>Window</th><th>At 10 km over</th><th>Direction</th><th>Next report</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div>"
        '<p class="hint">Each row is a Space-Track message, as issued. Direction is Space-Track\'s field; the map does not use it.</p></div>',
        caveat(F), cite(F), "</div></div>"])


def render_unknown(F):
    return "".join(['<div class="frame"><div class="page fx-page" id="fx-object">', tabs("soon"),
                    f'<h1 class="ptitle">No forecast for this object</h1><p class="plede">Space-Track has no re-entry forecast for it in '
                    f'SatTrack\'s latest data. <a href="{BASE}/soon">All forecasts</a></p></div></div>'])


# ---------------------------------------------------------------- the fragments and the satellite page's line
def fragment(F, sub, history_html, history, at=None, numbers_html=None, list_html=None):
    """The view for /events/reentries/<sub>, prefixed; None for an address that is not one. history_html: the D-075
    view as drawn at start-up (already prefixed); history: history_figures()."""
    from app.core.explore_reentries import CRUMBS
    from app.core.explore_render import _prefix
    at = at or now()
    sub = (sub or "").strip("/")
    from app.core.explore_reentries import EVENTS_SLOT, LIST_SLOT
    if sub in ("", "overview"):
        # Explore: Re-entries in numbers, the aggregate half of the D-075 view (owner, 12 Dec 2026); the old overview
        # (render_overview) is shown only if that half was not drawn
        if numbers_html:
            from app.core.explore_reentries import TIP_SLOT
            return (numbers_html.replace(EVENTS_SLOT, _prefix(events_links(F, history, at)), 1)
                    .replace(TIP_SLOT, esc(tip_match(F, history))))
        return _prefix(render_overview(F, history, at))
    if sub == "soon":
        return _prefix(render_soon(F, at))
    if sub == "history":   # Events: Re-entered objects, the list half
        if list_html:
            from app.core.explore_reentries import GLOBE_SLOT
            from app.core.viewer import viewer_state, VENDOR_URL
            manifest = viewer_state()["manifest"]   # the self-hosted Cesium the tracker uses; "" when it is not there
            cesium = next((f"{VENDOR_URL}{p['dest']}/" for p in (manifest or {}).get("packages", []) if p["name"] == "cesium"), "")
            return (list_html.replace(LIST_SLOT, _prefix(tabs("history")), 1)
                    .replace(GLOBE_SLOT, f'data-cesium="{esc(cesium)}"', 1))
        return history_html.replace(_prefix(CRUMBS), _prefix(tabs("history")), 1)
    if sub.startswith("soon/") and sub[5:].isdigit():
        o = F.get(int(sub[5:]))
        return _prefix(render_object(F, o, at) if o else render_unknown(F))
    return None


def satellite_section(F, satcat_id, at=None):
    """The satellite page's "Re-entry forecast" section for an object with a forecast open, due or just confirmed
    (already prefixed, as that page writes its classes); "" otherwise."""
    o = F.get(satcat_id) if F else None
    if not o:
        return ""
    at = at or now()
    st = F.state(o, at)
    if st == "gone" or (st == "down" and o["last"]["due"] < at - timedelta(days=DOWN_DAYS)):
        return ""
    return ('<section class="x-panel x-sat-sec x-fx-sat" id="sat-sec-forecast"><div class="x-phead"><h2>Re-entry forecast</h2></div>'
            f'<dl class="x-sat-dl"><dt>Coming down</dt><dd id="sat-forecast">{esc(sat_line(o, st))}</dd></dl>'
            f'<p class="x-srcline">Space-Track forecast of {f_time(o["last"]["issued"])} UTC (USSPACECOM via Space-Track.org, TIP message). '
            f'<a href="{_link(o)}" id="sat-forecast-link">The full forecast</a></p></section>')
