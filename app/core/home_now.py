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
            kind = pair_kind((r.get("a") or {}).get("object_type"), (r.get("b") or {}).get("object_type"))
        except AttributeError:
            continue
        if t is not None:
            passes.append((t, kind))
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
                "go": "See re-entries", "href": "/explore/reentries/soon", "src": src}
    return {"key": "reentries", "pic": "reentry", "kicker": "Re-entries" + (f" · {when}" if when else ""),
            "figure": recent, "headline": "objects came down in the last 12 months",
            "sub": "See how, when and where they came back down.",
            "go": "See re-entries", "href": "/explore/reentries", "src": src}


def close_pass_card(data, at):
    """The Close passes card, or None unless the dataset is held and its page is drawn."""
    summary = data.get("close_pass_summary")
    if not summary or "close-passes" not in data.get("explore_html", {}):
        return None
    ahead = [kind for t, kind in summary["passes"] if t >= at]
    if not ahead:
        return None
    n = {k: ahead.count(k) for k in ("sat-sat", "sat-debris", "debris-debris")}
    hours = summary.get("window_hours")
    span = f"in the next {hours:g} hours" if isinstance(hours, (int, float)) else "in the screened window"
    return {"key": "close-passes", "pic": "pass", "kicker": "Close passes" + (f" · {summary['run']}" if summary["run"] else ""),
            "figure": len(ahead), "headline": f"passes under {_km(summary['threshold_km'])} still to come",
            "sub": f"{n['sat-sat']:,} satellite × satellite, {n['sat-debris']:,} with debris or a rocket body, "
                   f"{n['debris-debris']:,} debris × debris, {span} of SatTrack's latest screen.",
            "go": "See close passes", "href": "/explore/close-passes",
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
            "go": "See orbit changes", "href": "/explore/orbit-changes",
            "src": ("SatTrack's own comparison of Space-Track's public element sets: a change is flagged when the next three "
                    "sets all differ from the three before by more than the satellite's usual noise times its orbit band's "
                    "threshold (decision D-092). Satellites only; slow, continuous raising is mostly missed, and each band's "
                    "measured false-alarm rate is on the page. Orbits: USSPACECOM via Space-Track.org.")}


def cards(data, at, soon):
    """The cards to show, in the menu's order (Re-entries, Close passes, Orbit changes); empty when the app has none."""
    return [c for c in (reentry_card(data, at, soon), close_pass_card(data, at), orbit_change_card(data)) if c]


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

