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


# ---- Missions and operators (D-114): who runs the working satellites, by kind of operator, against what they do
# GCAT's ownership classes as the four kinds of operator, in the order the page shows them (and breaks ties by)
KIND_OF_CLASS = {"Business (commercial)": "com", "Civil": "civ", "Defense": "def", "Amateur/academic/non-profit": "aca"}
OPERATOR_KINDS = ("com", "civ", "def", "aca")
TOP_PER_KIND = {"com": 6, "civ": 3, "def": 4, "aca": 2}   # operators named in each group; the rest share one row
NAMED_MISSIONS = 11   # mission columns named; any further missions share the column OTHER_MISSIONS
WEATHER, OTHER_MISSIONS = "Weather", "Other missions"
MIX_NAMED = 7   # missions with a part and a card of their own in the page's summary; the smaller ones share the last


def mission_column(label: str) -> str:
    """A GCAT mission category's column: its two meteorology categories (imaging, radio occultation) are one, Weather."""
    return WEATHER if label.startswith("Meteorology") else label


def main_kind(classes: Counter) -> str:
    """An operator's kind: the ownership class most of its working satellites carry; a tie goes to the kind first in
    OPERATOR_KINDS, and an operator none of whose satellites carries a class is commercial (as the Operators page was)."""
    return max(OPERATOR_KINDS, key=lambda k: (classes[k], -OPERATOR_KINDS.index(k)))


def mission_grid(objects: list[dict], det) -> dict:
    """The Missions and operators grid (D-114), counted from working satellites with an operator on record.

    Each operator is counted, with all its working satellites, under its main kind (main_kind), so the four kinds add
    up to the total. A satellite with two jobs counts in both columns, once each (its categories as a set of columns).
    Columns: the NAMED_MISSIONS largest by satellites, then OTHER_MISSIONS for the rest, if any.
    Returns {"columns": [{"key", "total"}], "other": [GCAT categories in OTHER_MISSIONS], "groups": [{"k", "nops",
    "sats", "rows": [{"name", "n", "cells"}], "rest": {"nops", "n", "cells"} or None}], "total", "nops",
    "unassigned": working satellites with no operator, "max": the largest single cell, "mix": the summary's missions,
    largest first, [{"keys": [columns], "sats", "nops"}]}. The mix names the MIX_NAMED largest columns; the last entry
    joins the rest, each satellite and operator once however many of those missions it has."""
    sats, unassigned = [], 0
    for r in objects:
        if kind(r) != "w":
            continue
        name = operator_of(det[r["satcat_id"]])
        if not name:
            unassigned += 1
            continue
        sats.append((name, r["ownership_class_labels"] or [], {mission_column(m) for m in r["mission_category_labels"] or [] if m},
                     set(r["mission_category_labels"] or [])))
    by_column = Counter(c for _, _, cols, _ in sats for c in cols)
    ranked = sorted(by_column, key=lambda c: (-by_column[c], c))
    named = ranked[:NAMED_MISSIONS]
    merged = set(ranked[NAMED_MISSIONS:])
    count, classes, cells = Counter(), defaultdict(Counter), defaultdict(Counter)
    for name, labels, cols, _ in sats:
        count[name] += 1
        classes[name].update(KIND_OF_CLASS[c] for c in labels if c in KIND_OF_CLASS)
        cells[name].update({c if c in named else OTHER_MISSIONS for c in cols})
    totals = Counter()
    for name in cells:
        totals.update(cells[name])
    columns = [{"key": c, "total": totals[c]} for c in named] + (
        [{"key": OTHER_MISSIONS, "total": totals[OTHER_MISSIONS]}] if merged else [])
    groups = []
    for k in OPERATOR_KINDS:
        ops = sorted((name for name in count if main_kind(classes[name]) == k), key=lambda name: (-count[name], name))
        if not ops:
            continue
        top, rest = ops[:TOP_PER_KIND[k]], ops[TOP_PER_KIND[k]:]
        rest_cells = Counter()
        for name in rest:
            rest_cells.update(cells[name])
        groups.append({"k": k, "nops": len(ops), "sats": sum(count[name] for name in ops),
                       "rows": [{"name": name, "n": count[name], "cells": dict(cells[name])} for name in top],
                       "rest": {"nops": len(rest), "n": sum(count[name] for name in rest), "cells": dict(rest_cells)}
                       if rest else None})
    drawn = [v for g in groups for row in g["rows"] + ([g["rest"]] if g["rest"] else []) for v in row["cells"].values()]
    other = sorted({m for _, _, _, raw in sats for m in raw if m and mission_column(m) in merged})
    shown = [c["key"] for c in columns]
    parts = [[c] for c in shown[:MIX_NAMED]] + ([shown[MIX_NAMED:]] if shown[MIX_NAMED:] else [])
    mix = []
    for keys in parts:
        has = [name for name, _, cols, _ in sats if {c if c in named else OTHER_MISSIONS for c in cols} & set(keys)]
        mix.append({"keys": keys, "sats": len(has), "nops": len(set(has))})
    return {"columns": columns, "other": other, "groups": groups, "total": len(sats), "nops": len(count),
            "unassigned": unassigned, "max": max(drawn, default=0), "mix": mix}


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
    agg["mission_grid"] = mission_grid(objects, det)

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
