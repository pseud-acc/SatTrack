"""The home page's "Right now" cards (front-page refresh, the owner's pick B · Balanced with the split hero L1,
17 Dec 2026).

Each card is one Events feature: a date, one big figure, a plain one-line headline, a link to the feature's page and
its source and method one tap away. A card exists only when the app holds the feature's data AND draws its page, so a
card never shows a made-up figure or leads nowhere (the no-dead-controls rule):

- Re-entries: with the Re-entries view (D-075). The figure is the objects forecast to come down soon (Space-Track's
  decay messages, D-077) when there are any, else the objects that came down in the last 12 months (GCAT).
- Close passes: with the close_passes dataset (the pipeline's screen, D-097/D-098) AND the Close passes page drawn
  from it (explore_html["close-passes"], PR #185). The figure is the passes still to come in the screened window,
  split by pair type as the Close passes page splits them (a rocket body counts with debris).

- Orbit changes: with the recent-manoeuvres file (the pipeline's D-102 product, read only while SATTRACK_ORBIT_CHANGES
  is on, app/core/orbit_history.py) AND the Orbit changes page drawn (explore_html["orbit-changes"], PR #196). The
  figure is the likely manoeuvres whose new orbit was first seen in the 7 days before the file was made, as the page's
  "Last 7 days" counts them.
"""
from datetime import datetime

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


def pair_kind(a_type, b_type):
    """'sat-sat', 'sat-debris' or 'debris-debris': a payload is a satellite; a rocket body, debris or an unknown type
    counts with debris (the Close passes page's three table sections)."""
    sats = (a_type == "PAYLOAD") + (b_type == "PAYLOAD")
    return ("debris-debris", "sat-debris", "sat-sat")[sats]


def close_pass_summary(doc):
    """What the home card needs from the close_passes document, worked out once at start-up: each pass's closest
    moment and pair type, the window and the run's date. None without a usable document."""
    if not doc or not isinstance(doc.get("records"), list):
        return None
    passes = []
    for r in doc["records"]:
        t = utc(r.get("closest_utc"))
        try:
            miss = float(r.get("miss_km"))
        except (TypeError, ValueError):
            miss = None
        try:
            kind = pair_kind((r.get("a") or {}).get("object_type"), (r.get("b") or {}).get("object_type"))
        except AttributeError:
            continue
        if t is not None:
            passes.append((t, kind, miss))
    passes.sort()
    try:
        km = float(doc.get("threshold_km"))
    except (TypeError, ValueError):
        km = None
    return {"passes": passes, "threshold_km": km, "window_hours": doc.get("window_hours"),
            "run": day(doc.get("generated_at") or doc.get("window_start"))}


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


def reentry_card(data, at, soon):
    """The Re-entries card, or None without the Re-entries view."""
    if "reentries" not in data.get("explore_html", {}) or not data.get("reentry_recent_count"):
        return None
    recent = int(data["reentry_recent_count"])
    when = day(data.get("tle_metadata"))
    src = ("Forecasts: Space-Track's decay and re-entry messages (TIP), via Space-Track.org. History: GCAT "
           "(J. McDowell, planet4589.org), CC BY 4.0. A forecast is a window, not a moment, and most objects burn up "
           "on the way down.")
    if soon:
        return {"key": "reentries", "pic": "reentry", "kicker": "Re-entries" + (f" · {when}" if when else ""),
                "figure": soon, "headline": ("object" if soon == 1 else "objects") + " forecast to come down soon",
                "sub": f"{recent:,} objects came down in the last 12 months.",
                "go": "See re-entries", "href": "/events/reentries/soon", "src": src}
    return {"key": "reentries", "pic": "reentry", "kicker": "Re-entries" + (f" · {when}" if when else ""),
            "figure": recent, "headline": "objects came down in the last 12 months",
            "sub": "See how, when and where they came back down.",
            "go": "See re-entries", "href": "/events/reentries", "src": src}


def close_pass_card(data, at):
    """The Close passes card, or None unless the dataset is held and its page is drawn."""
    summary = data.get("close_pass_summary")
    if not summary or "close-passes" not in data.get("explore_html", {}):
        return None
    ahead = [kind for t, kind, _ in summary["passes"] if t >= at]
    if not ahead:
        return None
    n = {k: ahead.count(k) for k in ("sat-sat", "sat-debris", "debris-debris")}
    hours = summary.get("window_hours")
    span = f"in the next {hours:g} hours" if isinstance(hours, (int, float)) else "in the screened window"
    return {"key": "close-passes", "pic": "pass", "kicker": "Close passes" + (f" · {summary['run']}" if summary["run"] else ""),
            "figure": len(ahead), "headline": f"passes under {_km(summary['threshold_km'])} still to come",
            "sub": f"{n['sat-sat']:,} satellite × satellite, {n['sat-debris']:,} with debris or a rocket body, "
                   f"{n['debris-debris']:,} debris × debris, {span} of SatTrack's latest screen.",
            "go": "See close passes", "href": "/events/close-passes",
            "src": ("SatTrack's own screen of Space-Track's public element sets (SGP4), every pair of objects. Public "
                    "orbit data is typically off by 600 m to 3 km in low orbit (NASA Conjunction Assessment Handbook, "
                    "Vol. 2), so this is a screening, not a collision prediction. Orbits: USSPACECOM via Space-Track.org; "
                    "public element sets must not be used for conjunction assessment.")}


def orbit_change_card(data):
    """The Orbit changes card, or None unless the recent-manoeuvres file is held and its page is drawn."""
    from datetime import timedelta
    summary = data.get("orbit_change_summary")
    if not summary or "orbit-changes" not in data.get("explore_html", {}):
        return None
    since = summary["generated_at"] - timedelta(days=7)
    week = [sid for t, sid in summary["events"] if since <= t <= summary["generated_at"]]
    if not week:
        return None
    sats = len(set(week))
    return {"key": "orbit-changes", "pic": "trail", "kicker": "Orbit changes" + (f" · {summary['run']}" if summary["run"] else ""),
            "figure": len(week), "headline": "likely manoeuvres in the last 7 days",
            "sub": f"By {sats:,} satellite{'s' if sats != 1 else ''}: when each moved and by how much, on the globe.",
            "go": "See orbit changes", "href": "/events/orbit-changes",
            "src": ("SatTrack's own comparison of Space-Track's public element sets: a change is flagged when the next three "
                    "sets all differ from the three before by more than the satellite's usual noise times its orbit band's "
                    "threshold (decision D-092). Satellites only; slow, continuous raising is mostly missed, and each band's "
                    "measured false-alarm rate is on the page. Orbits: USSPACECOM via Space-Track.org.")}


def cards(data, at, soon):
    """The cards to show, in the menu's order (Re-entries, Close passes, Orbit changes); empty when the app has none."""
    return [c for c in (reentry_card(data, at, soon), close_pass_card(data, at), orbit_change_card(data)) if c]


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


def _dist(km):
    return f"{round(km * 1000):,} m" if km < 1 else f"{km:.1f} km"


def history_card(data):
    """History: whole-history figures from the pipeline's lifecycle summary (decision D-086). None until the app
    holds that dataset (the pipeline PR publishing it is separate)."""
    h = data.get("lifecycle_figures")
    if not h or not h.get("catalogued"):
        return None
    small = []
    if h.get("payloads"):
        small.append({"icon": "rocket", "figure": _n(h["payloads"]), "words": "payloads launched", "href": "/explore/launches"})
    if h.get("came_down"):
        small.append({"icon": "down", "figure": _n(h["came_down"]), "words": "back down to Earth",
                      "href": "/events/reentries/history"})
    if h.get("starlink_share"):
        small.append({"icon": "starlink", "figure": f"{round(100 * h['starlink_share'])}%",
                      "words": "Starlink share, all time", "href": "/explore/constellations"})
    share = h["came_down"] / h["catalogued"] if h.get("came_down") else None
    words = one_in(share)
    return {"key": "history", "tense": "History", "when": f"since {h.get('first_year') or 1957}", "art": "launch",
            "figure": _n(h["catalogued"]), "label": "objects catalogued since Sputnik 1",
            "say": [f"{words[0].upper()}{words[1:]} of them have already ", ("come back down", True), "."] if words else None,
            "small": small, "go": "Explore the record", "href": "/explore"}


def now_card(data):
    f = data.get("home_figures") or {}
    if not f.get("tracked"):
        return None
    summary = data.get("summary") or {}
    working = (summary.get("totals") or {}).get("working")
    small = []
    if working:
        small.append({"icon": "sat", "figure": _n(working), "words": "working satellites", "href": "/sat_visualisation"})
    if f.get("debris"):
        small.append({"icon": "debris", "figure": _n(f["debris"]), "words": "pieces of debris", "href": "/explore/junk"})
    oc = orbit_change_card(data)
    if oc:
        small.append({"icon": "move", "figure": _n(oc["figure"]), "words": "orbit changes this week",
                      "href": "/events/orbit-changes"})
    words = one_in(f.get("starlink_share"))
    return {"key": "now", "tense": "Now", "when": "live", "art": "orbit",
            "figure": _n(f["tracked"]), "label": "objects in orbit right now",
            "say": [(words, True), " of them " + ("is a Starlink." if words.startswith("1 in") else "are Starlinks.")]
            if words else None,
            "small": small, "go": "Open the tracker", "href": "/sat_visualisation"}


def next_card(data, at):
    """Next: what is forecast to come down, and the close passes still to come in SatTrack's latest screen."""
    from app.core.explore_forecasts import Forecasts
    F = data.get("forecasts")
    soon = F.soon(at) if F and "reentries" in data.get("explore_html", {}) else []
    cp = data.get("close_pass_summary") if "close-passes" in data.get("explore_html", {}) else None
    ahead = [(t, miss) for t, _, miss in (cp or {}).get("passes", []) if t >= at]
    km = (cp or {}).get("threshold_km")
    hours = (cp or {}).get("window_hours")
    small = []
    # the next forecast still ahead (one whose window is open but whose time has passed is not "next")
    nxt = next((o for o in soon if Forecasts.state(o, at) != "due" and o["last"]["due"] >= at), None)
    if nxt:
        small.append({"icon": "clock", "figure": _when(nxt["last"]["due"], at), "words": f"next down: {nxt['name']}",
                      "href": "/events/reentries/soon"})
    misses = [m for _, m in ahead if m is not None]
    if misses:
        small.append({"icon": "cross", "figure": _dist(min(misses)), "words": "closest pass still to come",
                      "href": "/events/close-passes"})
    span = f"in the next {hours:g} hours" if isinstance(hours, (int, float)) else "in SatTrack's latest screen"
    within = f"within {_km(km)}" if km else "close"
    if soon:
        say = (["And ", (f"{len(ahead):,} pairs", True), f" pass {within} of each other {span}."] if ahead else None)
        return {"key": "next", "tense": "Next", "when": "soon", "art": "reentry", "figure": _n(len(soon)),
                "label": ("object" if len(soon) == 1 else "objects") + " forecast to come down soon",
                "say": say, "small": small, "go": "See what’s coming down", "href": "/events/reentries/soon"}
    if ahead:
        return {"key": "next", "tense": "Next", "when": "soon", "art": "reentry", "figure": _n(len(ahead)),
                "label": f"pairs pass {within} of each other {span}", "say": None, "small": small,
                "go": "See close passes", "href": "/events/close-passes"}
    return None


def story(data, at):
    """The cards in story order, History, Now, Next; each only when the data can fill it."""
    return [c for c in (history_card(data), now_card(data), next_card(data, at)) if c]


# ---- the home globe's points: every working satellite in low Earth orbit and the geosynchronous belt (owner, 17 Dec
# 2026: "show only LEO and GEO/GSO -> MEO makes it look messy"), all drawn alike (static/viewer/home_globe.js): the
# data's own orbit classes (D-067: by period, GCAT's edges and codes), as the tracker's orbit filter applies them.
HOME_ORBITS = ["LEO", "GSO", "GEO"]


# ---- the "Explore by kind" picture tiles (owner, 17 Dec 2026, in place of "Browse all satellites") -----------------
# Each opens the tracker on an existing filter link (layout_sat_visualisations.preset_from): ?stations=1 (CelesTrak's
# space stations, flag_space_station), ?constellation= (the largest CelesTrak constellation, from the Fleets menu,
# D-088) and ?purpose= (GCAT's mission categories, mission_category_labels, the purpose groups of roadmap 3.20). The
# purpose tiles name which GCAT categories they gather; the names on the tiles are plain words for casual visitors.
PURPOSE_TILES = (
    ("navigation", "Navigation", ("Navigation",)),
    ("weather", "Weather", ("Meteorology (imaging)", "Meteorology (radio occultation)")),
    ("imaging", "Earth imaging", ("Imaging (optical)", "Imaging (radar)")),
    ("science", "Science", ("Scientific studies", "Earth observing science", "Astronomy")),
)


def tiles(records, fleets, stations, purpose_options):
    """[{"key", "title", "href", "working"}]: the tiles the data can fill, each with the working satellites the tracker
    shows when it is opened (the tracker opens on working payloads in every orbit). A tile with none, or whose filter
    value the tracker doesn't offer, is left out, so none can lead to an empty or unfiltered tracker."""
    from urllib.parse import urlencode
    working = [r for r in records if r.get("object_type") == "PAYLOAD" and r.get("operational_status") == "Active"]
    out = []
    if stations and stations.get("working"):
        out.append({"key": "stations", "title": "Space stations", "href": stations["href"],
                    "working": stations["working"]})
    named = [f for g in fleets or [] if not g.get("hosted") for f in g["fleets"] if f["field"] == "constellation"]
    if named:
        big = max(named, key=lambda f: (f["working"], f["name"]))
        out.append({"key": "constellation", "title": big["name"], "href": big["href"], "working": big["working"]})
    offered = set(purpose_options or [])
    for key, title, labels in PURPOSE_TILES:
        labels = [label for label in labels if label in offered]
        n = sum(1 for r in working if set(r.get("mission_category_labels") or []) & set(labels))
        if labels and n:
            out.append({"key": key, "title": title, "working": n,
                        "href": "/sat_visualisation?" + urlencode([("purpose", label) for label in labels])})
    return out

