"""
PREVIEW ONLY (menu trial, 12 Dec 2026): the top bar's "Fleets" menu, purpose first and then the named fleets.

Nothing here is hand-written. The fleets are the objects dataset's own groupings (satellite_constellation_name and
satellite_system_names, which the pipeline takes from CelesTrak, D-047). A fleet's purpose is the mission category
most of its working satellites carry (mission_category_labels, GCAT's categories), the same rule the Explore pages
use for a constellation's and a system's "mission" (app/core/explore_data.py). The count is the fleet's working
satellites, which is what the tracker shows when the fleet's link is opened (status "Active" is the opening filter).

Each fleet links to the tracker's existing filter link (?constellation= / ?system=, layout_sat_visualisations.preset_from).
"""
from collections import Counter, defaultdict
from urllib.parse import quote

from app.core.explore_data import kind

MIN_WORKING = 10   # fleets with fewer working satellites are left to the Explore pages' full lists


def build_fleets(records):
    """[{"purpose": label, "working": n, "fleets": [{"name", "field", "working", "href"}]}], the purposes and the
    fleets in each by working satellites, largest first (ties by name)."""
    members, inactive = defaultdict(list), Counter()
    for r in records:
        k = kind(r)
        if k not in ("w", "i"):
            continue
        keys = [("system", system) for system in r.get("satellite_system_names") or []]
        if r.get("satellite_constellation_name"):
            keys.append(("constellation", r["satellite_constellation_name"]))
        for key in keys:
            if k == "w":
                members[key].append(r)
            else:
                inactive[key] += 1   # payloads no longer working: the menu's quiet second figure
    groups = defaultdict(list)
    for (field, name), rows in members.items():
        if len(rows) < MIN_WORKING:
            continue
        labels = Counter(label for r in rows for label in r.get("mission_category_labels") or [])
        purpose = min(labels, key=lambda k: (-labels[k], k)) if labels else "Other"
        groups[purpose].append({"name": name, "field": field, "working": len(rows), "inactive": inactive[(field, name)],
                                "href": f"/sat_visualisation?{field}={quote(name)}"})
    out = [{"purpose": purpose, "working": sum(f["working"] for f in fleets),
            "fleets": sorted(fleets, key=lambda f: (-f["working"], f["name"]))} for purpose, fleets in groups.items()]
    return sorted(out, key=lambda g: (-g["working"], g["purpose"]))


def build_stations(records):
    """The Fleets menu's "Space stations" link: the objects CelesTrak lists as space stations (flag_space_station),
    working and inactive payloads counted as for a fleet; the link is the tracker's "Space stations only" filter."""
    kinds = Counter(kind(r) for r in records if r.get("flag_space_station") == 1)
    return {"working": kinds["w"], "inactive": kinds["i"], "href": "/sat_visualisation?stations=1"}
