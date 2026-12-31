"""Figures and words shared by the front page (app/core/home_stories.py) and the In orbit page's rows (app/core/events_entry.py):
summaries of the close pass and orbit change files, the counts worked out once at start-up, and how times, distances and
shares are written. A figure the data can't give is None, so nothing is made up. Times are UTC.
"""
from datetime import datetime, timedelta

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


# ---- the figures the front page's stories use (app/core/home_stories.py) ----------------------------------------------
def home_figures(records):
    """{key: value} for the Now card, worked out once at start-up from the objects dataset (every object in orbit)."""
    out = {"tracked": len(records) or None, "starlink_share": None}
    active = [r.get("operational_status") == "Active" for r in records]
    out["working"] = sum(active) or None   # the globe's blue dots (app/core/home_globe_data.py)
    out["dead"] = sum(1 for r, a in zip(records, active) if r.get("object_type") == "PAYLOAD" and not a) or None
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
