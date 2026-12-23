"""The figures behind the Explore views (D-059): counted once at start-up from the objects and
object_detail records, like app/core/catalogue_summary.py. Pure functions over plain records.

Every object is one of four kinds: a working satellite (an active payload), an inactive satellite (any other payload),
a rocket body, or debris (everything else, including objects not yet identified).
"""
from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict

from app.helper.helper__app_data import ORBIT_CLASSES   # the filter's classes, in its order (D-067)

KINDS = "wird"   # working, inactive, rocket body, debris


def kind(record: dict) -> str:
    if record["object_type"] == "PAYLOAD":
        return "w" if record["operational_status"] == "Active" else "i"
    return "r" if record["object_type"] == "ROCKET BODY" else "d"


def operator_of(detail: dict) -> str | None:
    """An object's operator as one name per organisation: the pipeline's operator_group_name (D-061: GCAT's phases and
    sites of one organisation under one name), or operator_name in a data set published before that field."""
    return detail.get("operator_group_name") or detail.get("operator_name")


def _group(objects, key, multi=False):
    groups = defaultdict(Counter)
    for r in objects:
        keys = key(r)
        for k in (keys if multi else [keys]):
            if k:
                groups[k][kind(r)] += 1
    return [{"name": k, "w": v["w"], "i": v["i"], "r": v["r"], "d": v["d"], "t": sum(v.values())} for k, v in groups.items()]


def build_explore(objects: list[dict], details: list[dict] | None) -> dict | None:
    """The aggregates app/core/explore_render.py draws, or None without object_detail (operators, launch sites and
    altitudes come from it)."""
    if not details:
        return None
    # every object is counted, as on the home page and the globe; one without a detail record just has no operator,
    # launch site or altitude
    blank = dict.fromkeys({k for r in details for k in r})
    det = defaultdict(lambda: blank, {r["satcat_id"]: r for r in details})
    by_total, by_working = (lambda x: (-x["t"], x["name"])), (lambda x: (-x["w"], x["name"]))
    agg = {"totals": dict(Counter(kind(r) for r in objects)), "tracked": len(objects)}
    for k in KINDS:
        agg["totals"].setdefault(k, 0)
    agg["countries"] = sorted(_group(objects, lambda r: r["owner_country"]), key=by_total)
    agg["vehicles"] = sorted(_group(objects, lambda r: r["launch_vehicle_brand"]), key=by_total)
    agg["constellations"] = sorted(_group(objects, lambda r: r["satellite_constellation_name"]), key=by_working)
    agg["systems"] = sorted(_group(objects, lambda r: r["satellite_system_names"], multi=True), key=by_working)
    agg["missions"] = sorted(_group(objects, lambda r: r["mission_category_labels"], multi=True), key=by_working)
    agg["orbits"] = sorted(_group(objects, lambda r: r["orbit_class"]), key=by_working)
    for code in ORBIT_CLASSES:   # every class is always present, so a view never has to ask whether one exists
        if not any(r["name"] == code for r in agg["orbits"]):
            agg["orbits"].append({"name": code, "w": 0, "i": 0, "r": 0, "d": 0, "t": 0})
    # Highly elliptical orbits cross the bands (D-067: a shape line, not a class): how many, of what kind
    agg["highly_elliptical"] = {k: sum(1 for r in objects if r.get("flag_highly_elliptical") == 1 and kind(r) == k)
                                for k in KINDS}
    agg["years"] = sorted(_group(objects, lambda r: r["launch_year"]), key=lambda x: x["name"])
    agg["ownership"] = sorted(_group(objects, lambda r: r["ownership_class_labels"], multi=True), key=by_working)

    ops, opclass = Counter(), defaultdict(Counter)
    for r in objects:
        if kind(r) == "w":
            name = operator_of(det[r["satcat_id"]])
            if name:
                ops[name] += 1
                for c in r["ownership_class_labels"]:
                    opclass[name][c] += 1
    agg["operators_all"] = [{"name": k, "w": v, "cls": (opclass[k].most_common(1) or [("", 0)])[0][0]}
                            for k, v in sorted(ops.items(), key=lambda kv: (-kv[1], kv[0]))]
    agg["operators"] = agg["operators_all"][:40]
    agg["operator_count"] = len(ops)

    sites = defaultdict(lambda: {"n": 0, "w": 0, "lat": [], "lon": [], "country": None})
    for r in objects:
        x = det[r["satcat_id"]]
        if x["site_name"] and x["site_latitude"] is not None and x["site_longitude"] is not None:
            s = sites[x["site_name"]]
            s["n"] += 1
            s["w"] += kind(r) == "w"
            s["lat"].append(x["site_latitude"])
            s["lon"].append(x["site_longitude"])
            s["country"] = r["site_location_country"]
    agg["sites"] = sorted(({"name": k, "n": v["n"], "w": v["w"], "lat": sum(v["lat"]) / len(v["lat"]),
                            "lon": sum(v["lon"]) / len(v["lon"]), "country": v["country"]} for k, v in sites.items()),
                          key=lambda x: (-x["n"], x["name"]))
    agg["launches"] = len({r["object_id"][:8] for r in objects if r["object_id"]})
    agg["no_launch"] = sum(r["launch_year"] is None for r in objects)

    lo, hi, nb = 150.0, 60000.0, 64   # working satellites by mean altitude, in 64 bins on a log axis
    bins, skipped = [0] * nb, 0
    in_bin = defaultdict(Counter)   # constellations of the working satellites in each bin (the busiest bin's is named)
    for r in objects:
        if kind(r) != "w":
            continue
        x = det[r["satcat_id"]]
        if x["apoapsis"] is None or x["periapsis"] is None:
            skipped += 1
            continue
        a = (x["apoapsis"] + x["periapsis"]) / 2
        if not lo <= a < hi:
            skipped += 1
            continue
        b = int(math.log(a / lo) / math.log(hi / lo) * nb)
        bins[b] += 1
        if r["satellite_constellation_name"]:
            in_bin[b][r["satellite_constellation_name"]] += 1
    peak = bins.index(max(bins))
    top = sorted(in_bin[peak].items(), key=lambda kv: (-kv[1], kv[0]))[:1]
    agg["alt"] = {"lo": lo, "hi": hi, "bins": bins, "skipped": skipped,
                  "peak_constellation": {"name": top[0][0], "n": top[0][1]} if top and max(bins) else None}

    info = {}
    for cname in {r["satellite_constellation_name"] for r in objects if r["satellite_constellation_name"]}:
        members = [r for r in objects if r["satellite_constellation_name"] == cname]
        working = [r for r in members if kind(r) == "w"] or members
        alts = [(det[r["satcat_id"]]["apoapsis"] + det[r["satcat_id"]]["periapsis"]) / 2 for r in working
                if det[r["satcat_id"]]["apoapsis"] is not None and det[r["satcat_id"]]["periapsis"] is not None]
        mission = Counter(m for r in working for m in r["mission_category_labels"]).most_common(1)
        operator = Counter(operator_of(det[r["satcat_id"]]) for r in working
                           if operator_of(det[r["satcat_id"]])).most_common(1)
        years = Counter(r["launch_year"] for r in members if r["launch_year"])
        orbit = Counter(r["orbit_class"] for r in working if r["orbit_class"]).most_common(1)
        info[cname] = {"alt": statistics.median(alts) if alts else 0, "mission": mission[0][0] if mission else None,
                       "orbit": orbit[0][0] if orbit else None,
                       "operator": operator[0][0] if operator else None,
                       "years": {str(k): v for k, v in sorted(years.items())}}
    agg["constellation_info"] = info
    present = {r["satcat_id"] for r in objects}
    agg["present"] = sorted(present & {25544, 48274, 20580, 25867})
    # satellite systems: what each is for, who owns it, where it flies (working members; all members if none work)
    sysinfo = {}
    for sname in {s for r in objects for s in r["satellite_system_names"]}:
        members = [r for r in objects if sname in r["satellite_system_names"]]
        working = [r for r in members if kind(r) == "w"]
        basis = working or members
        mission = Counter(m for r in basis for m in r["mission_category_labels"]).most_common(1)
        years = [r["launch_year"] for r in members if r["launch_year"]]
        sysinfo[sname] = {
            "mission": mission[0][0] if mission else None,
            "orbits": dict(Counter(r["orbit_class"] for r in working if r["orbit_class"])),
            "countries": [k for k, _ in Counter(r["owner_country"] for r in basis if r["owner_country"]).most_common(3)],
            "constellations": sorted({r["satellite_constellation_name"] for r in members if r["satellite_constellation_name"]}),
            "first": min(years) if years else None, "latest": max(years) if years else None}
    agg["system_info"] = sysinfo
    # space junk: where the debris came from (the catalogue names a fragment after its parent, "<NAME> DEB")
    parents = Counter(r["object_name"][:-4] for r in objects if kind(r) == "d" and (r["object_name"] or "").endswith(" DEB"))
    agg["debris_sources"] = [{"name": k, "d": v} for k, v in sorted(parents.items(), key=lambda kv: (-kv[1], kv[0]))[:8]]
    agg["debris_named"] = sum(parents.values())
    # figures the questions and answers quote (app/core/explore_faq.py)
    dated = [(det[r["satcat_id"]]["launch_datetime"], r["satcat_id"], r["object_name"]) for r in objects
             if r["object_type"] == "PAYLOAD" and det[r["satcat_id"]].get("launch_datetime")]
    agg["oldest"] = dict(zip(("launched", "satcat_id", "name"), min(dated))) if dated else None
    agg["still_transmitting"] = sum(1 for r in objects if det[r["satcat_id"]].get("flag_still_operating") == 0
                                    and det[r["satcat_id"]].get("flag_still_transmitting") == 1)
    agg["two_countries"] = sum(1 for r in objects if len(det[r["satcat_id"]].get("owner_country_codes") or []) > 1)
    agg["several_orgs"] = sum(1 for r in objects if len(det[r["satcat_id"]].get("owner_org_codes") or []) > 1)
    return agg
