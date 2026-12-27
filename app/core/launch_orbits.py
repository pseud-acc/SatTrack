"""Where an upcoming launch is likely heading (D-130): estimated from where satellites launched from the same site in the
past year fly now, by rule, from the app's own datasets (objects and object_detail). Always called an estimate.

The rule: launches of the past year within SAME_KM of the pad, taken in this order until at least FEW are found:
  1. of the same constellation, when the mission's name starts with it (the newest LAST of them);
  2. on the same rocket family, to the same kind of orbit, constellations left out;
  3. any rocket, to the same kind of orbit, constellations left out.
Two kinds need no past flights (owner, 27 Dec 2026): a launch towards geostationary orbit shows the ring where its satellite
ends up; one to an orbit over the poles with no estimate shows a typical one, since the tilt is well known and only the
height isn't, and is said to be typical.
The rest is only for launches to low Earth orbit. A flight to a space station (LL2's "Resupply") takes the station's own orbit. Crewed,
test and Moon flights are never estimated: what flew before says nothing about them. With fewer than FEW, no estimate.

Checked on the launches of 2026 against the year before each (26 Dec 2026): rule 1 within 100 km of the height 98% of the
time, rule 2 82%. When fewer than 80% of the launches used agree, the page draws several and says they went different ways.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import median

SAME_KM, FEW, LAST = 60, 3, 10
LOW = {"LEO", "SSO", "PO"}
RING = {"GTO", "GEO"}
TYPICAL = {"SSO": [97.8, 600], "PO": [90.0, 600]}   # tilt and height; 97.8 degrees keeps an orbit 600 km up Sun-synchronous
CREWED = {"Human Exploration", "Tourism"}
AWAY = {"Lunar Exploration", "Robotic Exploration", "Planetary Science"}   # may park in low orbit first; it isn't where they're going
NEVER = CREWED | AWAY | {"Test Flight", "Mission Extension"}
STATIONS = {"CN": 48274}   # a supply flight from China goes to Tiangong; from anywhere else, to the ISS
ISS = 25544


def km(la, lo, lb, lp):
    a, b, d = math.radians(la), math.radians(lb), math.radians(lp - lo)
    return 6371 * 2 * math.asin(min(1, math.sqrt(math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(d / 2) ** 2)))


def height(minutes):
    """Mean height in km from the time one lap takes (Kepler's third law)."""
    return (398600.4418 * (minutes * 60 / (2 * math.pi)) ** 2) ** (1 / 3) - 6378.137


def past_launches(objects, details):
    """One entry per launch with payloads still in orbit: its day, site, rocket, and its payloads' middle height and tilt."""
    if not details:
        return []
    at = {d["satcat_id"]: d for d in details}
    groups = defaultdict(list)
    for o in objects:
        d = at.get(o["satcat_id"])
        if (o.get("object_type") == "PAYLOAD" and d and d.get("launch_datetime") and d.get("site_latitude") is not None
                and d.get("site_longitude") is not None and o.get("orbital_period") and o.get("object_id")):
            groups[o["object_id"][:8]].append((o, d))
    out = []
    for rows in groups.values():
        o, d = rows[0]
        most = lambda key: Counter(r[0].get(key) for r in rows).most_common(1)[0][0]  # noqa: E731
        out.append({"day": d["launch_datetime"][:10], "lat": d["site_latitude"], "lon": d["site_longitude"],
                    "rocket": o.get("launch_vehicle_brand"), "fleet": most("satellite_constellation_name"), "class": most("orbit_class"),
                    "height": median(height(r[0]["orbital_period"]) for r in rows), "tilt": median(r[0]["inclination"] for r in rows)})
    return sorted(out, key=lambda x: x["day"])


def stations(objects):
    """{satcat_id: (tilt, height)} of the ISS and Tiangong, as they fly now."""
    want = {ISS, *STATIONS.values()}
    return {o["satcat_id"]: (o["inclination"], height(o["orbital_period"])) for o in objects
            if o["satcat_id"] in want and o.get("orbital_period")}


def estimate(rec, past, homes, at):
    """{"kind": "station" | "one" | "many" | "ring" | "typical", "orbits": [[tilt, height]], "low", "high", "height", "n", "fleet"} for an LL2
    record, or None."""
    lat, lon, kind = rec.get("ll2_pad_latitude"), rec.get("ll2_pad_longitude"), rec.get("ll2_mission_type")
    if lat is None or lon is None:
        return None
    if kind == "Resupply":
        home = STATIONS.get((rec.get("ll2_country_code") or "")[:2], ISS)
        if home not in homes:
            return None
        tilt, high = homes[home]
        return {"kind": "station", "station": "Tiangong" if home != ISS else "the International Space Station",
                "orbits": [[round(tilt, 1), round(high)]], "height": round(high)}
    if rec.get("ll2_orbit_code") in RING:
        return {"kind": "ring", "orbits": []}
    if rec.get("ll2_orbit_code") not in LOW or kind in NEVER:
        return None
    typical = TYPICAL.get(rec["ll2_orbit_code"])
    since = (at - timedelta(days=365)).date().isoformat()
    near = [x for x in past if since <= x["day"] <= at.date().isoformat() and km(lat, lon, x["lat"], x["lon"]) < SAME_KM]
    polar = rec["ll2_orbit_code"] in ("SSO", "PO")
    alike = [x for x in near if not x["fleet"] and x["class"] == "LEO" and (not polar or 96 <= x["tilt"] <= 100.5)]
    mission, rocket = (rec.get("ll2_mission_name") or "").lower(), (rec.get("ll2_rocket_full_name") or "").lower()
    own = [x for x in near if x["fleet"] and mission.startswith(x["fleet"].lower())]
    found, fleet = own[-LAST:], own[-1]["fleet"] if own else None
    if len(found) < FEW:
        fleet, found = None, [x for x in alike if x["rocket"] and rocket.startswith(x["rocket"].lower())]
    if len(found) < FEW:
        found = alike
    if len(found) < FEW:
        return {"kind": "typical", "orbits": [typical]} if typical else None
    tilt, high = median(x["tilt"] for x in found), median(x["height"] for x in found)
    agree = sum(abs(x["tilt"] - tilt) <= 3 and abs(x["height"] - high) <= 100 for x in found) >= 0.8 * len(found)
    pairs = [[round(tilt, 1), round(high)]] if agree else [[round(x["tilt"], 1), round(x["height"])] for x in found[-8:]]
    return {"kind": "one" if agree else "many", "orbits": pairs, "height": round(high), "n": len(found), "fleet": fleet,
            "low": round(min(x["height"] for x in found)), "high": round(max(x["height"] for x in found))}


def why_none(purpose, orbit_code):
    """Why a launch has no path on the globe, in a sentence for its details (owner, 27 Dec 2026, asked why some have one
    and others don't)."""
    if purpose in CREWED:
        return "No path is drawn, as past flights don’t tell us where a crewed one will go."
    if purpose == "Test Flight":
        return "No path is drawn, as past flights don’t tell us where a test flight will go."
    if purpose in NEVER or orbit_code not in LOW:
        return "No path is drawn, as we only estimate low orbits around the Earth."
    return "No path is drawn, as too few similar rockets have flown from here in the past year."


def south(lat, lon, tilt=0):
    """True when launches from here set off southwards over open sea: always from California and Japan; to an orbit over the
    poles, from everywhere but the far north (45 degrees and up) and the coast by the equator in South America."""
    if tilt > 90:
        return not (lat > 45 or (abs(lat) < 10 and lon < -30))
    return lon < -100 or (lat > 30 and lon > 120)
