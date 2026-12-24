"""The home page's "The story in numbers" (owner's pick W1, 20 Dec 2026, under the split hero of D-103): three
picture cards in story order, History, Now and Next. Each has its tense, one big figure, one sentence that makes the
comparison, up to three small linked figures and one button.

Every figure and sentence is worked out here from the app's data; a card, a sentence or a small figure the data can't
give is left out, never typed in, and every link goes to a page the app draws (the no-dead-controls rule):

- History: the history_summary dataset (the pipeline's lifecycle mart, D-086: GCAT's whole catalogue since 1957).
- Now: the objects dataset (every object in orbit), the catalogue summary's working satellites and, while the Orbit
  changes page is drawn, the likely manoeuvres of the last 7 days (D-092, D-102).
- Next: Space-Track's re-entry forecasts (D-077) and the passes still to come in SatTrack's latest close-pass screen
  (D-097/D-098), each only while its page is drawn.
"""
from datetime import datetime, timedelta
from math import ceil

MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def day(value):
    """'15 Nov 2026' from a datetime, an ISO string ('2026-11-15T12:49:39Z') or the app's 'dd/mm/yyyy, HH:MM:SS'
    stamp; None when it can't be read."""
    if isinstance(value, datetime):
        d = value
    else:
        text = str(value or "").strip()
        try:
            if "/" in text:
                d = datetime.strptime(text.split(",")[0].strip(), "%d/%m/%Y")
            else:
                d = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    return f"{d.day} {MON[d.month - 1]} {d.year}"


def utc(text):
    """A naive UTC datetime from an ISO string with or without 'Z' or an offset; None when it can't be read."""
    try:
        d = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (d - d.utcoffset()).replace(tzinfo=None) if d.tzinfo is not None else d


def close_pass_summary(doc):
    """What the Next card needs from the close_passes document, worked out once at start-up: each pass's closest
    moment and miss distance (soonest first), the threshold and the end of the screened window. None without a usable
    document."""
    if not doc or not isinstance(doc.get("records"), list):
        return None
    passes = []
    for r in doc["records"]:
        t = utc(r.get("closest_utc")) if isinstance(r, dict) else None
        if t is None:
            continue
        try:
            miss = float(r.get("miss_km"))
        except (TypeError, ValueError):
            miss = None
        passes.append((t, miss))
    passes.sort(key=lambda p: p[0])
    try:
        km = float(doc.get("threshold_km"))
    except (TypeError, ValueError):
        km = None
    start, hours = utc(doc.get("window_start")), doc.get("window_hours")
    end = start + timedelta(hours=hours) if start is not None and isinstance(hours, (int, float)) else None
    return {"passes": passes, "threshold_km": km, "window_end": end,
            "window_hours": hours if isinstance(hours, (int, float)) and hours > 0 else None}


def orbit_change_summary(doc):
    """What the home card needs from the recent-manoeuvres document, worked out once at start-up: each manoeuvre's
    window end and satellite, the file's time and its run date. None without a usable document."""
    if not doc or not isinstance(doc.get("records"), list):
        return None
    made = utc(doc.get("generated_at"))
    if made is None:
        return None
    events = [(t, r.get("satcat_id")) for r in doc["records"] if isinstance(r, dict)
              for t in [utc(r.get("window_end"))] if t is not None]
    return {"events": events, "generated_at": made, "run": day(doc.get("generated_at"))}


def _km(km):
    if km is None:
        return "the threshold"
    return f"{int(km * 1000):,} m" if km < 1 else f"{km:g} km"


def orbit_changes_this_week(data):
    """The likely manoeuvres whose new orbit was first seen in the 7 days before the recent-manoeuvres file was made,
    as the Orbit changes page's "Last 7 days" counts them; None unless the file is held, its page is drawn and the
    week has any."""
    summary = data.get("orbit_change_summary")
    if not summary or "orbit-changes" not in data.get("explore_html", {}):
        return None
    since = summary["generated_at"] - timedelta(days=7)
    return sum(1 for t, _ in summary["events"] if since <= t <= summary["generated_at"]) or None


# ---- "The story in numbers" (owner's pick W1, 20 Dec 2026): History, Now and Next, each one big figure, one sentence
# that makes the comparison, up to three small figures and a button. Every figure is worked out from the data; a card,
# a sentence or a small figure the data can't give is left out, so nothing is made up and no link leads nowhere.
def home_figures(records):
    """{key: value} for the Now card, worked out once at start-up from the objects dataset (every object in orbit)."""
    out = {"tracked": len(records) or None, "debris": None, "starlink_share": None}
    out["debris"] = sum(1 for r in records if r.get("object_type") == "DEBRIS") or None
    star = sum(1 for r in records if r.get("satellite_constellation_name") == "Starlink")
    if records and star:
        out["starlink_share"] = star / len(records)
    return out


def lifecycle_figures(records):
    """{key: value} for the History card from the history_summary dataset (the pipeline's lifecycle mart, D-086: every
    object of GCAT's catalogue since Sputnik 1, by broad type and how its time in orbit ended); None without it.
    catalogued: every record's objects; payloads: type P; came_down: orbit_end_kind came_down_to_earth (on their own or
    attached); starlink_share: CelesTrak's Starlink among payloads; first_year: the earliest launch date's year."""
    if not records:
        return None
    count = lambda rows: sum(int(r.get("object_count") or 0) for r in rows)
    pay = [r for r in records if r.get("sat_type_class") == "P"]
    star = sum(int(c.get("object_count") or 0) for r in pay for c in r.get("constellation_object_counts") or []
               if c.get("celestrak_constellation_name") == "Starlink")
    firsts = [r["first_launch_date"] for r in records if r.get("first_launch_date")]
    return {"catalogued": count(records) or None, "payloads": count(pay) or None,
            "came_down": count(r for r in records if r.get("orbit_end_kind") == "came_down_to_earth") or None,
            "starlink_share": star / count(pay) if star and count(pay) else None,
            "first_year": int(min(firsts)[:4]) if firsts else None}


def one_in(share):
    """'1 in 3' style words for a share (0 < share < 1), or 'more than half' / 'half'; None for a share too small to
    say plainly (under 1 in 20)."""
    if share is None or share <= 0:
        return None
    if share > 0.55:
        return "more than half"
    if share >= 0.45:
        return "half"
    n = round(1 / share)
    return f"1 in {n}" if n <= 20 else None


def _n(v):
    return f"{int(v):,}"


def _when(t, at):
    """'10:42 UTC' today, 'Mon 10:42 UTC' within a week, else '21 Dec, 10:42 UTC'."""
    days = (t.date() - at.date()).days
    hm = t.strftime("%H:%M")
    if days == 0:
        return f"{hm} UTC"
    if 0 < days < 7:
        return f"{t.strftime('%a')} {hm} UTC"
    return f"{t.day} {MON[t.month - 1]}, {hm} UTC"


def countdown(t, at):
    """How long until `t` (not before `at`), as the Next card's countdown row says it: under an hour in minutes
    ("in 40 min", at least 1 and at most 59), under 48 hours in hours ("in 5 h", 1 to 47), else in days ("in 2 days",
    at least 2). Each rounds to the nearest unit and is held inside its band, so a boundary never reads "in 60 min" or
    "in 48 h". None for a time already past: a forecast already due is never counted down."""
    s = (t - at).total_seconds()
    if s < 0:
        return None
    if s < 3600:
        return f"in {min(59, max(1, round(s / 60)))} min"
    if s < 48 * 3600:
        return f"in {min(47, max(1, round(s / 3600)))} h"
    return f"in {max(2, round(s / 86400))} days"


def _dist(km):
    return f"{round(km * 1000):,} m" if km < 1 else f"{km:.1f} km"


def history_card(data):
    """History: whole-history figures from the pipeline's lifecycle summary (decision D-086). None until the app
    holds that dataset. The button opens the Explore landing (the lifecycle landing of PR #211)."""
    h = data.get("lifecycle_figures")
    if not h or not h.get("catalogued"):
        return None
    drawn = data.get("explore_html", {})
    small = []
    if h.get("payloads"):
        small.append({"icon": "rocket", "figure": _n(h["payloads"]), "words": "payloads launched", "href": "/explore/launches"})
    if h.get("came_down") and "reentries" in drawn:
        small.append({"icon": "down", "figure": _n(h["came_down"]), "words": "back down to Earth",
                      "href": "/events/reentries/history"})
    if h.get("starlink_share"):
        small.append({"icon": "starlink", "figure": f"{round(100 * h['starlink_share'])}%",
                      "words": "of all satellites were Starlinks", "href": "/explore/constellations"})   # payloads (type P) since 1957
    words = one_in(h["came_down"] / h["catalogued"]) if h.get("came_down") else None
    return {"key": "history", "tense": "History", "when": f"since {h['first_year']}" if h.get("first_year") else None,
            "art": "launch", "figure": _n(h["catalogued"]), "label": "objects catalogued since Sputnik 1",
            "say": [f"{words[0].upper()}{words[1:]} of them have already ", ("come back down", True), "."] if words else None,
            "small": small, "go": "See the whole story", "href": "/explore",
            "sources": ["GCAT"] + (["CelesTrak"] if h.get("starlink_share") else [])}


def now_card(data):
    """Now: every object in orbit, from the objects dataset, with the working satellites, the debris and this week's
    orbit changes as small figures and Starlink's share as the sentence."""
    f = data.get("home_figures") or {}
    if not f.get("tracked"):
        return None
    working = ((data.get("summary") or {}).get("totals") or {}).get("working")
    small = []
    if working:
        small.append({"icon": "sat", "figure": _n(working), "words": "working satellites", "href": "/sat_visualisation"})
    if f.get("debris"):
        small.append({"icon": "debris", "figure": _n(f["debris"]), "words": "pieces of debris", "href": "/explore/junk"})
    moves = orbit_changes_this_week(data)
    if moves:
        small.append({"icon": "move", "figure": _n(moves), "words": "orbit changes this week",
                      "href": "/events/orbit-changes"})
    words = one_in(f.get("starlink_share"))
    return {"key": "now", "tense": "Now", "when": "live", "art": "orbit",
            "figure": _n(f["tracked"]), "label": "objects in orbit right now",
            "say": [(words, True), " of them " + ("is a Starlink." if words.startswith("1 in") else "are Starlinks.")]
            if words else None,
            "small": small, "go": "Open the tracker", "href": "/sat_visualisation",
            # the objects and their types: Space-Track's catalogue; working status: GCAT; Starlink: CelesTrak's groups
            "sources": ["Space-Track"] + (["GCAT"] if working else []) + (["CelesTrak"] if words else [])}


def next_card(data, at):
    """Next: the objects forecast to come down soon (as the Re-entries "Soon" list counts them) and the close passes
    still to come in SatTrack's latest screen; each only while its page is drawn. None when neither has any."""
    drawn = data.get("explore_html", {})
    forecasts = data.get("forecasts")
    soon = forecasts.soon(at) if forecasts and "reentries" in drawn else []
    cp = (data.get("close_pass_summary") or {}) if "close-passes" in drawn else {}
    ahead = [miss for t, miss in cp.get("passes", []) if t >= at]
    km, end = cp.get("threshold_km"), cp.get("window_end")
    small = []
    # the first forecast still in the future: soon() is soonest first, and one whose time has passed is not "next".
    # Its row counts down to it, with its UTC time beside the countdown and the object underneath (a stacked row:
    # owner's pick B, 22 Dec 2026). The time sits on the countdown's line because a 24-character name and its time
    # can't share one line of the narrowest card (188 + 69 px of text in a 224 px row)
    nxt = next((o for o in soon if o["last"]["due"] >= at), None)
    if nxt:
        small.append({"icon": "clock", "figure": countdown(nxt["last"]["due"], at), "at": _when(nxt["last"]["due"], at),
                      "words": "next down:", "name": nxt["name"], "stack": True,
                      "href": "/events/reentries/soon"})
    misses = [m for m in ahead if m is not None]
    if misses:
        small.append({"icon": "cross", "figure": _dist(min(misses)), "words": "closest pass still to come",
                      "href": "/events/close-passes"})
    # what is left of the screened window, so "in the next N hours" holds for every pass counted
    left = ceil((end - at).total_seconds() / 3600) if end is not None and end > at else None
    span = f"in the next {left} hour{'s' if left != 1 else ''}" if left else "in SatTrack's latest screen"
    within = f"within {_km(km)}" if km else "close"
    if soon:
        # the pairs still to come as a row ("1,113 pairs within 1 km, next 22 h"); the card's sentence no longer says
        # it (it would say the same twice) and gives the forecasts due within a day instead
        if ahead:
            small.append({"icon": "cross", "figure": _n(len(ahead)),
                          "words": f"pair{'s' if len(ahead) != 1 else ''} {within}" + (f", next {left} h" if left else ""),
                          "href": "/events/close-passes"})
        day_ = sum(1 for o in soon if at <= o["last"]["due"] < at + timedelta(hours=24))
        say = ([(_n(day_), True), f" of them {'is' if day_ == 1 else 'are'} due in the next 24 hours."] if day_
               else [("None", True), " of them is due in the next 24 hours."])
        return {"key": "next", "tense": "Next", "when": "soon", "art": "reentry", "figure": _n(len(soon)),
                "label": ("object" if len(soon) == 1 else "objects") + " forecast to come down soon",
                "say": say, "small": small, "href": "/events/reentries/soon",
                # the button opens the Events page (owner's pick "next-card-button=events", 22 Dec 2026; D-112); the
                # big figure still opens the "Soon" list it counts
                "go": "See all events", "go_href": "/events", "sources": ["Space-Track"]}
    if ahead:
        # the pairs are the big figure here, so they get no row of their own
        return {"key": "next", "tense": "Next", "when": "soon", "art": "reentry", "figure": _n(len(ahead)),
                "label": f"pair{'s' if len(ahead) != 1 else ''} pass{'es' if len(ahead) == 1 else ''} {within} of each "
                         f"other {span}", "say": None, "small": small,
                "href": "/events/close-passes", "go": "See all events", "go_href": "/events", "sources": ["Space-Track"]}
    return None


SOURCE_ORDER = ("Space-Track", "GCAT", "CelesTrak")


def sources(cards):
    """The publishers the shown cards' figures come from, once each, in a fixed order (the section heading's stamp)."""
    used = {name for c in cards for name in c.get("sources", [])}
    return [name for name in SOURCE_ORDER if name in used]


def story(data, at):
    """The cards in story order, History, Now, Next; each only when the data can fill it."""
    return [c for c in (history_card(data), now_card(data), next_card(data, at)) if c]


# ---- the home globe's points: every working satellite in low Earth orbit and the geosynchronous belt (owner, 17 Dec
# 2026: "show only LEO and GEO/GSO -> MEO makes it look messy"), all drawn alike (static/viewer/home_globe.js): the
# data's own orbit classes (D-067: by period, GCAT's edges and codes), as the tracker's orbit filter applies them.
HOME_ORBITS = ["LEO", "GSO", "GEO"]


# ---- home pick B (minimalist mocks, round 1, 23 Dec 2026; D-121): one row of four linked figures ---------------------
def figures_row(data, at):
    """The home page's row of four figures, each a link to its page, in the order Now, Next (coming down), Next (close
    passes), History; each only while the data gives it and its page is drawn: [{"key", "tense", "figure", "label",
    "line", "href", "sources"}]. Counted as the old story cards counted them (now_card, next_card, history_card)."""
    out = []
    f = data.get("home_figures") or {}
    if f.get("tracked"):
        out.append({"key": "now", "tense": "Now", "figure": _n(f["tracked"]), "label": "objects in orbit now",
                    "line": f"{_n(f['debris'])} of them debris" if f.get("debris") else None,
                    "href": "/sat_visualisation", "sources": ["Space-Track"]})
    drawn = data.get("explore_html", {})
    forecasts = data.get("forecasts")
    if forecasts is not None and "reentries" in drawn:
        soon = forecasts.soon(at)
        nxt = next((o for o in soon if o["last"]["due"] >= at), None)
        out.append({"key": "down", "tense": "Next", "figure": _n(len(soon)), "label": "coming down soon",
                    "line": f"Next: {nxt['name']}, about {_when(nxt['last']['due'], at)}" if nxt else None,
                    "name": nxt["name"] if nxt else None,
                    "href": "/events/reentries/soon", "sources": ["Space-Track"]})
    cp = data.get("close_pass_summary")
    if cp and "close-passes" in drawn:
        km, end = cp.get("threshold_km"), cp.get("window_end")
        left = ceil((end - at).total_seconds() / 3600) if end is not None and end > at else None
        within = f"close passes within {_km(km)}" if km else "close passes"
        # owner, 24 Dec 2026: "maybe it can just say '.. in the next 24 hours'"; no "screen" wording (it "adds bloat").
        # A short form for narrow cells.
        if left:   # the window still running: the pairs still to come in it
            ahead = [miss for t, miss in cp.get("passes", []) if t >= at]
            misses = [m for m in ahead if m is not None]
            # owner's pick, 24 Dec 2026: a fixed "next 24 hours" (every pass counted is due within it)
            label, short = f"{within} in the next 24 hours", f"{within}, next 24 h"
            line = f"closest {_dist(min(misses))}" if misses else None
        else:      # the window is over (stale data): its pairs and when it ended, never a bare 0
            ahead = cp.get("passes", [])
            hours = cp.get("window_hours")
            to = f"{end.day}\u00a0{end:%b}" if end is not None else None   # the date never splits across lines
            label = f"{within}, {hours:g}\u00a0h to\u00a0{to}" if hours and to else within
            short, line = None, None
        out.append({"key": "close", "tense": "Next", "figure": _n(len(ahead)), "label": label,
                    "short": short, "line": line, "href": "/events/close-passes", "sources": ["Space-Track"]})
    h = data.get("lifecycle_figures")
    if h and h.get("catalogued"):
        words = one_in(h["came_down"] / h["catalogued"]) if h.get("came_down") else None
        out.append({"key": "history", "tense": "History", "figure": _n(h["catalogued"]),
                    "label": f"objects catalogued since {h['first_year']}" if h.get("first_year") else "objects catalogued",
                    "line": f"{words[0].upper()}{words[1:]} have come back down" if words else None,
                    "href": "/explore", "sources": ["GCAT"]})
    return out
