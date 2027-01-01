"""Re-entry forecasts in Explore › Re-entries (roadmap 7.5, D-077; the owner's choices of 5 Dec 2026 on the prototype).

The data is the `reentry_predictions` dataset (D-076): Space-Track's TIP messages, one record per message, for every
object forecast in the last 10 days. Forecasts(doc, objects) groups them by object at start-up; the pages are drawn
per request, because what they say depends on the time ("in 6 h", "due", "came down"):

    /re-entries/numbers              Re-entries in numbers (D-123, D-147; its old addresses redirect there)
    /re-entries          every forecast: the map, the timeline, the table, the objects that just came down
    /re-entries/<id>     one object: its latest forecast, its map, how the forecast narrowed, every message
    /re-entries/past       the D-075 view (app/core/explore_reentries.py), unchanged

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
from app.core.topic_tabs import topic_tabs
from app.core.reentry_records import plain_name

esc = html.escape
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
BASE = "/re-entries"   # the subject; under it Coming down soon (SOON), Re-entered objects (PAST), In numbers (NUMBERS) and one page per object
SOON = BASE + "/soon"   # /re-entries itself is the subject's own page (app/core/reentries_entry.py)
PAST = BASE + "/past"
# Re-entries in numbers is the subject's third tab (D-147); it was under History (D-123) and both old addresses redirect
NUMBERS = "/re-entries/numbers"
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


LOW_KM, LOW_HOURS = 240, 48   # "very low": under this height, from an orbit no older than this


def mean_height(elements):
    """The orbit's mean height above the ground, km, from how many times a day it goes round."""
    turns = elements["mean_motion"] * 2 * math.pi / 86400
    return (398600.4418 / turns ** 2) ** (1 / 3) - 6378.137


def very_low(objects, forecast, at):
    """The tracked objects under LOW_KM that Space-Track has sent no message about, lowest first: not a forecast, since one with
    working engines can stay up."""
    out = []
    for r in objects:
        if r["satcat_id"] in forecast or not r.get("mean_motion") or r["mean_motion"] < 15.5:   # slower than that is higher up
            continue
        km, seen = mean_height(r), _time(r.get("epoch"))
        if km < LOW_KM and seen and (at is None or at - seen <= timedelta(hours=LOW_HOURS)):
            out.append({"id": r["satcat_id"], "name": plain_name(r["satcat_id"], r.get("object_name")), "type": TYPE.get(r.get("object_type"), "u"),
                        "km": round(km), "seen": seen, "launched": r.get("launch_year"), "fleet": r.get("satellite_constellation_name")})
    return sorted(out, key=lambda r: (r["km"], r["id"]))


def east_west(lon):
    """Space-Track's longitude (degrees east, 0 to 360) as degrees east or west of Greenwich."""
    return (lon + 180) % 360 - 180


class Forecasts:
    """The dataset grouped by object: {satcat_id: object}, each with its messages oldest first and its latest."""

    def __init__(self, doc, objects=None, messages=None, facts=None):
        """doc: reentry_predictions, the last 10 days' messages. messages: reentry_messages' records, every message of each object
        with one in the last 12 months, so an object's page outlives its place in doc (D-138). facts: {satcat_id: its
        reentry_objects record}, which name an object once it has left the element sets."""
        self.generated_at = _time(doc.get("generated_at"))
        self.caution = doc.get("caution") or ""
        self.attribution = list(doc.get("attribution") or [])
        self.facts = facts or {}
        by, seen, current = {}, set(), set()
        for r in [*(doc.get("records") or []), *(messages or [])]:   # doc first: its records also carry the name and type
            issued, due = _time(r.get("message_epoch")), _time(r.get("predicted_decay_epoch"))
            if issued is None or due is None or r["tip_message_id"] in seen:   # without a time it says nothing the pages can show
                continue
            seen.add(r["tip_message_id"])
            if "object_name" in r:
                current.add(r["satcat_id"])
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
            inc, f = last["inc"], self.facts.get(sid) or {}
            self.objects[sid] = {
                "id": sid, "msgs": msgs, "last": last, "hi": last["hi"], "current": sid in current,
                # Space-Track's name and type are in the dataset while the object is in the element sets (D-076)
                "tracked": last["name"] is not None or (sid not in current and sid in elements),
                "name": plain_name(sid, last["name"] or f.get("gcat_name")),
                "type": TYPE.get(last["type"]) or {"P": "p", "R": "r", "C": "d", "D": "d"}.get(f.get("sat_type_class"), "u"), "inc": inc,
                "band": None if inc is None else min(inc, 180 - inc), "elements": elements.get(sid), "satrec": None}
        self.low = very_low(objects or [], current, self.generated_at)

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
        return sorted((o for o in self.objects.values() if o["current"] and self.state(o, at) in ("wide", "narrow")),
                      key=lambda o: (o["last"]["due"], o["id"]))

    def late(self, at):
        """Objects past their forecast window with no final message, still in the element sets (owner, 5 Dec 2026: "Keep
        them"): newest first. Listed apart from the open forecasts, so none is counted or named as the next one down."""
        return sorted((o for o in self.objects.values() if o["current"] and self.state(o, at) == "due"),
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

    def downs(self, at, at_least=0):
        """Objects whose final message says they came down in the last DOWN_DAYS days, newest first; with at_least, the falls
        before those as well until there are that many (each is shown with its date)."""
        since = at - timedelta(days=DOWN_DAYS)
        fell = sorted((o for o in self.objects.values() if o["current"] and self.state(o, at) == "down"),
                      key=lambda o: (o["last"]["due"], o["id"]), reverse=True)
        return [o for i, o in enumerate(fell) if o["last"]["due"] >= since or i < at_least]

    # ---- the path (SatTrack's calculation)
    def path(self, o, at):
        """[(minutes from the forecast time, lon, lat)] every 30 s, or [] without an element set. Covers the window, at
        most PATH_ORBITS orbits either side; 10 minutes either side once the object has come down."""
        if not self.propagator(o):
            return []
        m = o["last"]
        period = o["elements"].get("orbital_period") or 90.0
        span = 10.0 if self.state(o, at) == "down" else max(5.0, min(m["window"] or 0, PATH_ORBITS * period))
        return self.track(o, m["due"], span, 0.5)

    @staticmethod
    def propagator(o):
        """Whether the object has an element set to work its path out from (its propagator is made on first use)."""
        if not o["elements"]:
            return False
        from app.helper.helper__satellite_position import OMM_FIELDS_OBJECTS, _build_satrec
        if o["satrec"] is None:
            try:
                o["satrec"] = _build_satrec(o["elements"], "omm", OMM_FIELDS_OBJECTS)
            except (KeyError, TypeError, ValueError):
                o["elements"] = None
        return o["satrec"] is not None

    def track(self, o, centre, span, step, start=None):
        """[(minutes from `centre`, lon, lat)] every `step` minutes from `start` (default -span) to +span."""
        from app.helper.helper__satellite_position import teme2geodetic
        import numpy as np
        from sgp4.api import jday
        first = -int(span / step) if start is None else math.ceil(start / step)
        steps = range(first, int(span / step) + 1)
        times = [centre + timedelta(minutes=step * k) for k in steps]
        if not times:
            return []
        parts = np.array([(t.year, t.month, t.day, t.hour, t.minute, t.second) for t in times])
        jd, fr = jday(parts[:, 0], parts[:, 1], parts[:, 2], parts[:, 3], parts[:, 4], parts[:, 5])
        err, r, _ = o["satrec"].sgp4_array(jd, fr)
        lat, lon, _ = teme2geodetic(r[:, 0], r[:, 1], r[:, 2], times)
        return [(k * step, float(lon[i]), float(lat[i])) for i, k in enumerate(steps)
                if err[i] == 0 and math.isfinite(lat[i]) and math.isfinite(lon[i])]


# ---------------------------------------------------------------- words
def when_text(o, state, at):
    m = o["last"]
    if state == "down":
        return f"Came down {f_time(m['due'])} UTC"
    if state in ("due", "gone"):
        return "Due"
    return "Any time now" if m["due"] < at else f_rel(m["due"], at)   # past the predicted time, inside the window


def sat_line(o, state):
    """The one line for the satellite page: "Around 7 Dec, 03:00 UTC, ±9 h"."""
    m = o["last"]
    if state == "down":
        return f"Came down {f_time(m['due'])} UTC (Space-Track's final message)"
    if state in ("due", "gone"):
        return "Due: its forecast window has passed; awaiting confirmation"
    return f"Around {f_time(m['due'])} UTC, {f_window(m['window'])}"


def _hi(o):
    return '<span class="fx-hi" title="Space-Track marks this object as high interest">●</span>' if o["hi"] else ""


def _chip(o):
    return f'<i class="sw fx-{o["type"]}"></i>'


def _link(o):
    return f'{BASE}/{o["id"]}'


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


def map_svg(inner, label):
    """One map. The land outline is about 100 kB, so a page holds it once (land_defs) and every map refers to it."""
    return (f'<svg class="fx-map" viewBox="0 0 {MW:.0f} {MH:.0f}" role="img" aria-label="{esc(label)}">'
            f'<path class="rx-ocean" d="{OUTLINE}"/><use class="rx-land" href="#fx-land"/>{inner}</svg>')


def land_defs():
    return f'<svg class="fx-defs" width="0" height="0" aria-hidden="true"><defs><path id="fx-land" d="{_land_path()}"/></defs></svg>'


# ---------------------------------------------------------------- page parts
def tabs(active=None):
    """The head of every re-entry page: where it sits, and the subject's three pages (D-138, D-147)."""
    return crumbs(active) + topic_tabs("reentries", active)


def crumbs(active=None):
    """"Re-entries / Coming down soon": the subject's own page first, then the tab this page is (or is under)."""
    from app.core.topic_tabs import SUBJECTS
    here = next((label for key, label, _ in SUBJECTS["reentries"][1] if key == active), None)
    return f'<div class="crumbs"><a href="{BASE}">Re-entries</a>' + (f" <span>/</span> {esc(here)}" if here else "") + "</div>"


def numbers_note(records):
    """On Re-entries in numbers: that its totals are GCAT's alone, and how many more falls the other pages count already."""
    waiting = len(records.pending) if records is not None else 0
    if not waiting:
        return ""
    one = waiting == 1
    return (f'<p class="cap" id="rx-waiting">The totals on this page are GCAT’s alone. Space-Track has confirmed {waiting} more recent '
            f'fall{"" if one else "s"} that GCAT hasn’t listed yet, and Re-entered objects counts {"it" if one else "them"} already.</p>')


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
            f'SatTrack\'s latest data{stamp}. <a href="{PAST}">See past re-entries</a></div>')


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
        left.append(f'<a class="cta" id="fx-go-soon" href="{SOON}">Coming down soon</a>')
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
                 f'and the full list, from GCAT.</p><a class="cta" id="fx-go-history" href="{PAST}">History</a></div>')
    out += left + right + ["</div>", cite(F) if soon or downs else "", "</div></div>"]
    return "".join(out)


# ---------------------------------------------------------------- the fragments and the satellite page's line
def fragment(F, sub, history_html, history, at=None, numbers_html=None, records=None, urls=None):
    """The view for /re-entries/<sub> (and Re-entries in numbers, sub "overview"), prefixed; None for an address that is
    not one. history_html: the D-075 view as drawn at start-up (already prefixed), shown while GCAT's records can't be read;
    history: history_figures(); records: reentry_records.Records; urls: {"list", "big"}, its files' addresses."""
    from app.core import reentry_pages as pages
    from app.core.explore_reentries import CRUMBS, EVENTS_SLOT, TIP_SLOT
    from app.core.explore_render import _prefix
    at = at or now()
    sub = (sub or "").strip("/")
    if sub in ("", "overview"):
        # Explore: Re-entries in numbers, the aggregate half of the D-075 view (owner, 12 Dec 2026); the old overview
        # (render_overview) is shown only if that half was not drawn
        if numbers_html:
            # the subject's tabs go straight after the crumbs, as on the other two pages
            return (numbers_html.replace("</div>", "</div>" + topic_tabs("reentries", "numbers"), 1)
                    .replace(EVENTS_SLOT, _prefix(numbers_note(records)), 1)
                    .replace(TIP_SLOT, esc(tip_match(F, history))))
        return _prefix(render_overview(F, history, at))
    if sub == "soon":
        return _prefix(pages.soon_page(F, at))
    if sub == "history":   # Events: Re-entered objects
        if records is None:
            return history_html.replace(_prefix(CRUMBS), _prefix(tabs("history")), 1)
        from app.core.viewer import viewer_state, VENDOR_URL
        manifest = viewer_state()["manifest"]   # the self-hosted Cesium the tracker uses; "" when it is not there
        cesium = next((f"{VENDOR_URL}{p['dest']}/" for p in (manifest or {}).get("packages", []) if p["name"] == "cesium"), "")
        return _prefix(pages.history_page(F, records, at, cesium, (urls or {}).get("list") or "", (urls or {}).get("big") or ""))
    one = sub.removeprefix("soon/")   # an object's page was under soon/ until D-138
    if one.isdigit():
        return _prefix(pages.object_page(F, records, int(one), at))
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
