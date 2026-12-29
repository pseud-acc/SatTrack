"""
PREVIEW ONLY (menu trial, 12 Dec 2026): the top bar's "Fleets" menu, purpose first and then the named fleets.

Nothing here is hand-written. The fleets are the objects dataset's own groupings (satellite_constellation_name and
satellite_system_names, which the pipeline takes from CelesTrak, D-047). A fleet's purpose is the mission category
most of its working satellites carry (mission_category_labels, GCAT's categories), the same rule the Explore pages
use for a constellation's and a system's "mission" (app/core/explore_data.py). The count is the fleet's working
satellites, which is what the tracker shows when the fleet's link is opened (status "Active" is the opening filter).

Each fleet links to the tracker's existing filter link (?constellation= / ?system=, layout_sat_visualisations.preset_from).
"""
import re
from collections import Counter, defaultdict
from urllib.parse import quote

from app.core.explore_data import kind

MIN_WORKING = 10   # fleets with fewer working satellites are left to the Explore pages' full lists
HOSTED = "Hosted systems"


def hosted_systems(records):
    """PREVIEW round 4 (owner, 12 Dec 2026): the satellite systems that are payloads carried on other operators'
    satellites (SARSAT's search-and-rescue receivers on GPS, Galileo, GOES and others; the SBAS payloads on
    communications satellites). The rule is the data's own: a system named in satellite_system_names that is no
    object's primary_satellite_system_name. The pipeline sets a satellite's primary system to the one it belongs to
    as a member and never to one it only hosts (flag_primary_system = 1 - flag_hosted_system,
    int__xsrc__satellite_system_membership), so a system that is nobody's primary is hosted on every satellite that
    carries it. No names are written here."""
    named, primary = set(), set()
    for r in records:
        named.update(r.get("satellite_system_names") or [])
        if r.get("primary_satellite_system_name"):
            primary.add(r["primary_satellite_system_name"])
    return named - primary


def slugify(name: str) -> str:
    """'Search & Rescue (SARSAT)' -> 'search-rescue-sarsat'; letters and digits only, joined by single hyphens."""
    return "-".join(re.findall(r"[a-z0-9]+", (name or "").lower())) or "fleet"


def fleet_slug(kind_: str, name: str, constellation_slugs) -> str:
    """A constellation's or system's address under /fleets (D-120): its name as a slug; a system whose slug a
    constellation already has takes "-system" (none today), so the rule never depends on order."""
    slug = slugify(name)
    return f"{slug}-system" if kind_ == "system" and slug in constellation_slugs else slug


def build_fleets(records, split_hosted=False):
    """[{"purpose": label, "working": n, "fleets": [{"name", "field", "working", "href"}]}], the purposes and the
    fleets in each by working satellites, largest first (ties by name). split_hosted (preview round 4): hosted
    systems (hosted_systems) leave the purpose groups for a last group of their own, marked "hosted": True."""
    hosted = hosted_systems(records) if split_hosted else set()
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
    constellation_slugs = {slugify(name) for field, name in members if field == "constellation"}
    for (field, name), rows in members.items():
        if len(rows) < MIN_WORKING:
            continue
        labels = Counter(label for r in rows for label in r.get("mission_category_labels") or [])
        purpose = min(labels, key=lambda k: (-labels[k], k)) if labels else "Other"
        if field == "system" and name in hosted:
            purpose = HOSTED
        groups[purpose].append({"name": name, "field": field, "working": len(rows), "inactive": inactive[(field, name)],
                                # the fleet's page in the Fleets section (owner, 23 Dec 2026: "Yes, but have a see on
                                # globe button in easy reach"); the page opens the tracker from its top
                                "href": f"/fleets/{fleet_slug(field, name, constellation_slugs)}",
                                "globe": f"/sat_visualisation?{field}={quote(name)}"})
    out = [{"purpose": purpose, "working": sum(f["working"] for f in fleets),
            "fleets": sorted(fleets, key=lambda f: (-f["working"], f["name"]))} for purpose, fleets in groups.items()]
    for g in out:
        g["hosted"] = g["purpose"] == HOSTED
    return sorted(out, key=lambda g: (g["hosted"], -g["working"], g["purpose"]))   # the purposes first, hosted last


def build_stations(records):
    """The Fleets menu's "Space stations" link: the objects CelesTrak lists as space stations (flag_space_station),
    working and inactive payloads counted as for a fleet; the link is the tracker's "Space stations only" filter."""
    kinds = Counter(kind(r) for r in records if r.get("flag_space_station") == 1)
    return {"working": kinds["w"], "inactive": kinds["i"], "href": "/sat_visualisation?stations=1"}
