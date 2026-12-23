"""Close passes: a deterministic SGP4 screen of the app's objects records (Events > Close passes, D-097).

In the scheduled run since D-097's pipeline step (owner, 16 Dec 2026: "a - every run", the next 24 hours, each run
replacing the last; every pair, debris x debris included). run_pipeline.py calls `--stage` after both dbt units are
published and before the swap: the stage reads the objects dataset's records from the build database (the same
analysis the app export uses, so it screens exactly what the app shows), screens the next WINDOW_HOURS hours in
parallel, and writes the passes to the warehouse tables screen.close_pass and screen.close_pass_run in one transaction.
On any failure, or when the screen runs past its time budget, the tables are left as they were, so the previous run's
screen (copied from the live database) is kept: fail closed, last good data. scripts/export_app_csvs.py then publishes
the stored screen as the optional `close_passes` dataset, the last good one included (the app refuses a reload that
drops a dataset it serves, so a published screen is never left out because it is old).
The owner's eleven close-approach decisions (the "Close approaches: how to calculate them" review, 15 Dec 2026) are
still open, so every rule below that one of them settles is marked PROVISIONAL and the dataset says "provisional".

The element sets come from one place, `records_from_db` (the objects analysis: Space-Track GP). A more accurate source
for some objects (SupGP, operator ephemerides: a separate assessment) would be added there, per object, and named in
the dataset's `element_source`; the screen itself only needs a Satrec per object.

What it does, from the objects records alone (Space-Track's OMM element fields and the catalogue facts):
1. Every object in low Earth orbit (perigee below 2,000 km) whose element set is no older than MAX_SET_AGE_DAYS at the
   window start is run through SGP4 (python-sgp4, the model the element sets are defined for) every STEP_S seconds.
2. At each step, objects are binned into a 3D grid whose cell is the farthest apart two objects can be and still come
   within THRESHOLD_KM of each other before the next step (THRESHOLD_KM + the fastest relative speed x STEP_S / 2), so
   only objects in the same or neighbouring cells are compared: nothing that could pass inside the threshold is missed.
3. Each candidate's closest moment is first estimated in a straight line, then refined with SGP4 itself (Newton steps
   on the relative position and velocity) to a fraction of a millisecond.
4. Kept: pairs closer than THRESHOLD_KM, passing faster than MIN_RELATIVE_SPEED (slower pairs are docked modules or
   satellites flying in formation, not crossings), and not two members of the same constellation (PROVISIONAL:
   decision 10, as CelesTrak's SOCRATES skips same-fleet pairs). Scope "all" (the scheduled run's, owner 16 Dec 2026)
   keeps any two objects; scope "working" keeps only pairs with at least one working payload.
5. Written per pass: the time, the miss distance, the relative speed and, for each object, its catalogue facts, its
   height, latitude and longitude, its direction over the ground (for the K3 crossing ticks) and its Earth-fixed
   position and velocity at the closest moment (for the to-scale close-up). Ages of the element sets at the pass are
   written so the page can say how old the prediction is.

Positions are SGP4's TEME frame turned into Earth-fixed coordinates with the Greenwich sidereal angle (polar motion
left out: metres). Heights use a sphere of 6,371 km, as the app's globe and the round 19 mock do.

Run (needs numpy and sgp4; the pipeline's and the app's environments have both):
    python pipeline/scripts/screen_close_passes.py --stage [--db FILE] [--run-id ID]     # the pipeline step
    python pipeline/scripts/screen_close_passes.py OBJECTS.json(.gz|.br) OUT_DIR --start 2026-12-15T00:00:00Z \\
        [--hours 72] [--scope working|all] [--workers N]                               # a local preview file
The preview form writes OUT_DIR/close_passes.json.gz (and .json.br when the brotli package is installed).
"""
import argparse
import gzip
import json
import math
import multiprocessing
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import numpy as np
from sgp4.api import WGS72, Satrec, SatrecArray, jday

# close_pass_error.py sits beside this file; the export loads this module from its file path, so put the folder on
# sys.path before importing it.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import close_pass_error as cpe  # noqa: E402

# PROVISIONAL (decisions 5, 10 and 11): 1 km, the distance at which Space-Track itself sends operators a conjunction
# message for near-Earth objects (within 3 days and 1 km; NASA CARA / Space-Track conjunction handbook 2020, as quoted in
# the close-approach review of 15 Dec 2026). The mock's 10 km gave about 3,200 passes an hour on the whole catalogue
# (13 Dec 2026 element sets), far too many to show or to mean anything.
THRESHOLD_KM = 1.0
STEP_S = 5.0
MAX_REL_SPEED = 16.0           # km/s: two objects in LEO cannot meet faster (head-on at the lowest orbits is ~15.8)
MIN_RELATIVE_SPEED = 1.0       # km/s: slower pairs are docked or in formation (the round 18 screen's rule)
MAX_SET_AGE_DAYS = 10.0        # older element sets are left out: SGP4 drifts fast in LEO
LEO_PERIGEE_KM = 2000.0
RE_SPHERE = 6371.0             # km, the globe's sphere, for heights
RE_WGS72 = 6378.135
MU = 398600.8                  # WGS72, as SGP4
OMEGA_E = 7.292115146706979e-5 # rad/s
CHUNK = 60                     # time steps per SGP4 call
SCHEMA = 1
DISTANCE_RANGE_FIELDS = ("distance_min_p68_km", "distance_max_p68_km", "distance_min_p95_km", "distance_max_p95_km")
_ERROR_TABLE = None


def error_table():
    """The measured prediction-error table (D-099), loaded once per process: ({cell: row}, version)."""
    global _ERROR_TABLE
    if _ERROR_TABLE is None:
        _ERROR_TABLE = cpe.load_table()
    return _ERROR_TABLE
# The scheduled run's step (owner, 16 Dec 2026: "a - every run": the next 24 hours, each run replacing the last; every
# pair, debris x debris included).
WINDOW_HOURS = 24.0
STAGE_SCOPE = "all"
ELEMENT_SOURCE = "spacetrack_gp"   # where every object's element set comes from (the objects analysis: Space-Track GP)
# Parallel slices of the window, one process each. GitHub's standard Linux runner has 4 cores; more workers than cores
# only adds memory (each holds its slice's SGP4 positions: about 85 MB per worker on the full catalogue).
DEFAULT_WORKERS = 4
# The stage's time budget: past it the screen is stopped and the last good screen is kept (fail closed), so a slow
# screen can never hold up a run's publish by more than this. Measured 16 Dec 2026: see D-097.
STAGE_BUDGET_S = 1200
DB_SCHEMA = "screen"           # warehouse schema of the stored screen; not dbt-managed, not raw_* (left by orphan cleanup)
ATTRIBUTION = ["Orbital data: USSPACECOM via Space-Track.org",
               "Catalogue facts: GCAT (J. McDowell, planet4589.org), CC BY 4.0",
               "Constellation groups: CelesTrak (Dr T.S. Kelso)"]
CAUTION = ("Public element sets must not be used for conjunction (collision) assessment. These close passes are "
           "SatTrack's own screening of them, not collision predictions.")
_EPOCH0 = datetime(1949, 12, 31, tzinfo=timezone.utc)


def parse_epoch(text):
    """An OMM epoch ('2026-12-13T06:26:49.585344', UTC, no zone) as an aware datetime."""
    return datetime.fromisoformat(text.replace("Z", "")).replace(tzinfo=timezone.utc)


def satrec_from_omm(r):
    """A Satrec from one objects-dataset record, exactly as python-sgp4's own OMM reader (sgp4.omm.initialize) does."""
    s = Satrec()
    epoch = (parse_epoch(r["epoch"]) - _EPOCH0).total_seconds() / 86400.0
    s.sgp4init(WGS72, "i", int(r["satcat_id"]) if int(r["satcat_id"]) < 340000 else 0, epoch, float(r["bstar"]),
               float(r["mean_motion_dot"]) / (1036800.0 / math.pi), float(r["mean_motion_ddot"]) / (2985984000.0 / 2.0 / math.pi),
               float(r["eccentricity"]), math.radians(float(r["arg_of_pericenter"])), math.radians(float(r["inclination"])),
               math.radians(float(r["mean_anomaly"])), float(r["mean_motion"]) / 720.0 * math.pi,
               math.radians(float(r["ra_of_asc_node"])))
    return s


def perigee_apogee(r):
    n = float(r["mean_motion"]) * 2 * math.pi / 86400.0
    a = (MU / n ** 2) ** (1 / 3)
    e = float(r["eccentricity"])
    return a * (1 - e) - RE_WGS72, a * (1 + e) - RE_WGS72


def gmst(jd_ut1):
    """Greenwich mean sidereal angle, radians (IAU 1982, as Vallado's teme-to-ecef)."""
    t = (jd_ut1 - 2451545.0) / 36525.0
    g = 67310.54841 + (876600.0 * 3600 + 8640184.812866) * t + 0.093104 * t * t - 6.2e-6 * t ** 3
    return math.radians((g % 86400.0) / 240.0)


def teme_to_ecef(r, v, jd):
    th = gmst(jd)
    c, s = math.cos(th), math.sin(th)
    re = np.array([c * r[0] + s * r[1], -s * r[0] + c * r[1], r[2]])
    ve = np.array([c * v[0] + s * v[1], -s * v[0] + c * v[1], v[2]]) - np.cross([0.0, 0.0, OMEGA_E], re)
    return re, ve


def ground_facts(re, ve):
    """Latitude, longitude (degrees), height over the sphere (km) and direction over the ground (degrees from north,
    clockwise) of an Earth-fixed position and velocity."""
    x, y, z = re
    rr = float(np.linalg.norm(re))
    lat, lon = math.asin(z / rr), math.atan2(y, x)
    east = np.array([-math.sin(lon), math.cos(lon), 0.0])
    north = np.array([-math.sin(lat) * math.cos(lon), -math.sin(lat) * math.sin(lon), math.cos(lat)])
    heading = math.degrees(math.atan2(float(ve @ east), float(ve @ north))) % 360.0
    return math.degrees(lat), math.degrees(lon), rr - RE_SPHERE, heading


def neighbour_pairs(pos, cell):
    """Index pairs (i < j) of objects in the same or neighbouring grid cells of size `cell` (km)."""
    ijk = np.floor(pos / cell).astype(np.int64)
    ijk -= ijk.min(axis=0)
    m = int(ijk.max()) + 3
    key = ((ijk[:, 0] + 1) * m + (ijk[:, 1] + 1)) * m + (ijk[:, 2] + 1)
    order = np.argsort(key, kind="stable")
    skey = key[order]
    out_i, out_j = [], []
    # the cell itself and 13 of its 26 neighbours: each unordered pair of cells once
    offs = [(0, 0, 0)] + [(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)
                          if (a, b, c) > (0, 0, 0)]
    for a, b, c in offs:
        nk = key + (a * m + b) * m + c
        lo = np.searchsorted(skey, nk, "left")
        hi = np.searchsorted(skey, nk, "right")
        cnt = hi - lo
        if not cnt.any():
            continue
        src = np.repeat(np.arange(len(pos)), cnt)
        start = np.repeat(lo - np.concatenate(([0], np.cumsum(cnt)[:-1])), cnt)
        dst = order[np.arange(cnt.sum()) + start]
        if (a, b, c) == (0, 0, 0):
            keep = src < dst
            src, dst = src[keep], dst[keep]
        out_i.append(src)
        out_j.append(dst)
    if not out_i:
        return np.empty(0, np.int64), np.empty(0, np.int64)
    i, j = np.concatenate(out_i), np.concatenate(out_j)
    swap = i > j
    i[swap], j[swap] = j[swap], i[swap]
    return i, j


def refine(sa, sb, jd0, t0):
    """The closest moment of two satellites near t0 (seconds after jd0), by Newton steps on SGP4's own positions."""
    t = t0
    for _ in range(8):
        jd, fr = jd0, t / 86400.0
        ea, ra, va = sa.sgp4(jd, fr)
        eb, rb, vb = sb.sgp4(jd, fr)
        if ea or eb:
            return None
        dr, dv = np.subtract(rb, ra), np.subtract(vb, va)
        step = -float(dr @ dv) / max(float(dv @ dv), 1e-12)
        t += max(-STEP_S, min(STEP_S, step))
        if abs(step) < 1e-5:
            break
    jd, fr = jd0, t / 86400.0
    ea, ra, va = sa.sgp4(jd, fr)
    eb, rb, vb = sb.sgp4(jd, fr)
    if ea or eb:
        return None
    return t, np.array(ra), np.array(va), np.array(rb), np.array(vb)


def is_payload(r):
    return (r.get("object_type") or "").upper() == "PAYLOAD"


def is_working(r):
    return (r.get("operational_status") or "") == "Active"


SCOPES = ("working", "all")


def keep_pair(a, b, scope="working"):
    """PROVISIONAL scope (decision 10, recommended answer): at least one working payload ("working"), or any two objects
    ("all": the preview of the round-22 table's debris x debris group, owner 16 Dec 2026); never two members of the same
    constellation (CelesTrak's group name, as the app shows it)."""
    if scope == "working" and not ((is_payload(a) and is_working(a)) or (is_payload(b) and is_working(b))):
        return False
    ca, cb = a.get("satellite_constellation_name"), b.get("satellite_constellation_name")
    return not (ca and ca == cb)


def screen(records, start, hours, threshold_km=THRESHOLD_KM, step_s=STEP_S, log=print, scope="working", age_at=None):
    """Close passes among `records` (objects-dataset records) between `start` (aware datetime) and `hours` later.
    Element-set ages are judged at `age_at` (default `start`; screen_parallel passes the whole window's start, so every
    slice screens the same objects)."""
    t_run = time.time()
    rows = []
    for r in records:
        if r.get("epoch") is None or r.get("mean_motion") in (None, 0):
            continue
        try:
            per, apo = perigee_apogee(r)
        except (TypeError, ValueError, ZeroDivisionError):
            continue
        if per >= LEO_PERIGEE_KM:
            continue
        age = ((age_at or start) - parse_epoch(r["epoch"])).total_seconds() / 86400.0
        if age > MAX_SET_AGE_DAYS:
            continue
        rows.append((r, per, apo))
    log(f"objects screened: {len(rows):,} in LEO with element sets at most {MAX_SET_AGE_DAYS:g} days old")
    if len(rows) < 2:
        return [], len(rows)
    recs = [r for r, _, _ in rows]
    sats = [satrec_from_omm(r) for r in recs]
    arr = SatrecArray(sats)
    jd0, fr0 = jday(start.year, start.month, start.day, start.hour, start.minute, start.second + start.microsecond / 1e6)
    jd0 += fr0
    nsteps = int(round(hours * 3600 / step_s)) + 1   # one step past the end: each step covers half a step either side
    cell = threshold_km + MAX_REL_SPEED * step_s / 2
    found = {}
    for c0 in range(0, nsteps, CHUNK):
        ks = np.arange(c0, min(nsteps, c0 + CHUNK))
        fr = ks * step_s / 86400.0
        e, r, v = arr.sgp4(np.full_like(fr, jd0), fr)
        for kk, k in enumerate(ks):
            ok = e[:, kk] == 0
            idx = np.nonzero(ok)[0]
            if len(idx) < 2:   # nothing to pair (e.g. every element set too old for this window)
                continue
            pos, vel = r[idx, kk], v[idx, kk]
            i, j = neighbour_pairs(pos, cell)
            if not len(i):
                continue
            dr, dv = pos[j] - pos[i], vel[j] - vel[i]
            dv2 = (dv * dv).sum(1)
            ts = np.clip(-(dr * dv).sum(1) / np.maximum(dv2, 1e-12), -step_s / 2, step_s / 2)
            dm = np.linalg.norm(dr + dv * ts[:, None], axis=1)
            hit = (dm < threshold_km * 1.5) & (dv2 >= MIN_RELATIVE_SPEED ** 2)
            for a_, b_, t_ in zip(idx[i[hit]], idx[j[hit]], ts[hit]):
                key = (int(a_), int(b_))
                tt = float(k * step_s + t_)
                prev = found.get(key)
                # one encounter per pair per orbit: a pair seen again within 10 minutes is the same pass
                if prev and any(abs(tt - x) < 600 for x in prev):
                    continue
                found.setdefault(key, []).append(tt)
        if c0 % (CHUNK * 60) == 0:
            log(f"  step {c0:,}/{nsteps:,}: {sum(len(x) for x in found.values()):,} candidates, {time.time() - t_run:.0f} s")
    passes = []
    for (ia, ib), times in found.items():
        a, b = recs[ia], recs[ib]
        if not keep_pair(a, b, scope):
            continue
        for t0 in times:
            got = refine(sats[ia], sats[ib], jd0, t0)
            if got is None:
                continue
            t, ra, va, rb, vb = got
            if not (0 <= t < hours * 3600):
                continue
            miss = float(np.linalg.norm(rb - ra))
            vrel = float(np.linalg.norm(vb - va))
            if miss >= threshold_km or vrel < MIN_RELATIVE_SPEED:
                continue
            passes.append(_record(a, b, start, jd0, t, miss, vrel, ra, va, rb, vb))
    passes.sort(key=lambda p: (p["closest_utc"], p["a"]["satcat_id"], p["b"]["satcat_id"]))
    log(f"close passes kept: {len(passes):,} ({time.time() - t_run:.0f} s)")
    return passes, len(rows)


def _obj_error(r, age_h):
    """The object's measured prediction error at the pass (D-099): its cell's keys and row, or a None row."""
    try:
        per, apo = cpe.perigee_apogee(r["mean_motion"], r["eccentricity"])
    except (TypeError, ValueError, ZeroDivisionError, KeyError):
        per = apo = None
    return cpe.object_error(error_table()[0], r, per, apo, age_h)


def _obj(r, re, ve, when):
    lat, lon, hgt, heading = ground_facts(re, ve)
    age_h = (when - parse_epoch(r["epoch"])).total_seconds() / 3600.0
    (cls, band, bucket), err = _obj_error(r, age_h)
    return {"satcat_id": int(r["satcat_id"]), "object_name": r.get("object_name"), "object_type": r.get("object_type"),
            "operational_status": r.get("operational_status"), "owner_country": r.get("owner_country"),
            "operator_group_name": r.get("operator_group_name"),
            "satellite_constellation_name": r.get("satellite_constellation_name"),
            "flag_space_station": int(r.get("flag_space_station") or 0), "launch_year": r.get("launch_year"),
            "orbit_class": r.get("orbit_class"),
            "epoch": r["epoch"][:19] + "Z", "set_age_h": round(age_h, 1), "height_km": round(hgt, 2),
            "latitude": round(lat, 3), "longitude": round(lon, 3), "ground_heading_deg": round(heading, 1) % 360.0,
            "position_ecef_km": [round(float(x), 4) for x in re], "velocity_ecef_km_s": [round(float(x), 6) for x in ve],
            "error_class": cls, "error_height_band": band, "error_age_bucket": bucket,
            "error_p50_km": err["total_p50_km"] if err else None, "error_p95_km": err["total_p95_km"] if err else None}


def _record(a, b, start, jd0, t, miss, vrel, ra, va, rb, vb):
    when = start + timedelta(seconds=t)
    jd = jd0 + t / 86400.0
    rea, vea = teme_to_ecef(ra, va, jd)
    reb, veb = teme_to_ecef(rb, vb, jd)
    rec = {"closest_utc": when.strftime("%Y-%m-%dT%H:%M:%S.") + f"{when.microsecond // 1000:03d}Z",
           "miss_km": round(miss, 4), "relative_speed_km_s": round(vrel, 4),
           "a": _obj(a, rea, vea, when), "b": _obj(b, reb, veb, when)}
    rec.update(_distance_range(a, b, when, ra, va, rb, vb))
    return rec


def _distance_range(a, b, when, ra, va, rb, vb):
    """The pass's distance range at the 68th and 95th percentile levels (D-099), in SGP4's inertial frame; None
    values when either object is not measured."""
    _, ea = _obj_error(a, (when - parse_epoch(a["epoch"])).total_seconds() / 3600.0)
    _, eb = _obj_error(b, (when - parse_epoch(b["epoch"])).total_seconds() / 3600.0)
    out = dict.fromkeys(DISTANCE_RANGE_FIELDS)
    for level in cpe.LEVELS:
        got = cpe.distance_range(np.subtract(rb, ra), ra, va, rb, vb, ea, eb, level)
        if got is not None:
            out[f"distance_min_{level}_km"], out[f"distance_max_{level}_km"] = round(got[0], 4), round(got[1], 4)
    return out


def document(passes, screened, start, hours, run_id, generated_at, scope="working", element_source=ELEMENT_SOURCE,
             error_table_version=...):
    return {"dataset": "close_passes", "schema": SCHEMA, "count": len(passes), "generated_at": generated_at,
            "run_id": run_id, "key": ["closest_utc", "a.satcat_id", "b.satcat_id"],
            "window_start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "window_hours": hours,
            "threshold_km": THRESHOLD_KM, "step_s": STEP_S, "min_relative_speed_km_s": MIN_RELATIVE_SPEED,
            "objects_screened": screened, "scope": scope, "element_source": element_source, "status": "provisional",
            # the measured error table the ranges come from (D-099); None when there was none
            "error_table": error_table()[1] if error_table_version is ... else error_table_version,
            "attribution": ATTRIBUTION, "caution": CAUTION, "records": passes}


# ---- in parallel: the window cut into slices, one process each ----------------------------------------------------

def _slice_job(job):
    """One slice of the window, in a worker process. Each slice keeps only the passes whose refined closest moment falls
    inside it (screen() keeps 0 <= t < hours), and screen() also looks one step past the slice's end, so a pass at a
    boundary is found by both neighbours but kept by exactly one."""
    records, start, hours, threshold_km, step_s, scope, age_at = job
    passes, screened = screen(records, start, hours, threshold_km=threshold_km, step_s=step_s, scope=scope,
                              log=lambda *_: None, age_at=age_at)
    return passes, screened


def screen_parallel(records, start, hours, workers=DEFAULT_WORKERS, threshold_km=THRESHOLD_KM, step_s=STEP_S,
                    scope="working", budget_s=None, log=print, age_at=None):
    """screen() over `hours` from `start`, cut into `workers` equal slices run in separate processes. Gives the same
    passes as one screen() over the whole window (element-set ages are judged at `age_at`, default the window's
    start, in every slice; the re-screen judges them at its window's end, D-111). Raises TimeoutError past `budget_s`
    seconds (the workers are stopped)."""
    workers = max(1, int(workers))
    age_at = age_at or start
    if workers == 1:
        return screen(records, start, hours, threshold_km=threshold_km, step_s=step_s, scope=scope, log=log,
                      age_at=age_at)
    span = hours / workers
    jobs = [(records, start + timedelta(hours=span * k), span, threshold_km, step_s, scope, age_at)
            for k in range(workers)]
    t0 = time.time()
    # spawn, not fork: the same on Windows and Linux, and no copy of the parent's open DuckDB handles. A spawned worker
    # finds _slice_job by importing this module by name (or re-running it as the main script), so its folder must be on
    # sys.path (the workers inherit it); load it under the name "screen_close_passes" when importing it from a file.
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    ctx = multiprocessing.get_context("spawn")
    pool = ctx.Pool(workers)
    try:
        res = pool.map_async(_slice_job, jobs, chunksize=1)
        got = res.get(timeout=budget_s)
    except multiprocessing.TimeoutError:
        pool.terminate()
        raise TimeoutError(f"close-pass screen stopped after {budget_s} s (budget)") from None
    except BaseException:
        pool.terminate()
        raise
    else:
        pool.close()
    finally:
        pool.join()
    passes = [p for part, _ in got for p in part]
    passes.sort(key=lambda p: (p["closest_utc"], p["a"]["satcat_id"], p["b"]["satcat_id"]))
    log(f"close passes kept: {len(passes):,} from {workers} slices ({time.time() - t0:.0f} s)")
    return passes, got[0][1]


# ---- the pipeline step: objects records from the build database in, the stored screen out -------------------------

PASS_COLUMNS = {   # screen.close_pass: one row per pass, the dataset's record with its own field names (D-097)
    "closest_utc": "VARCHAR", "miss_km": "DOUBLE", "relative_speed_km_s": "DOUBLE",
    "a": None, "b": None,   # the object struct below
    **{k: "DOUBLE" for k in DISTANCE_RANGE_FIELDS},
}
OBJECT_STRUCT = ("STRUCT(satcat_id INTEGER, object_name VARCHAR, object_type VARCHAR, operational_status VARCHAR, "
                 "owner_country VARCHAR, operator_group_name VARCHAR, satellite_constellation_name VARCHAR, "
                 "flag_space_station INTEGER, launch_year INTEGER, orbit_class VARCHAR, epoch VARCHAR, set_age_h DOUBLE, height_km DOUBLE, "
                 "latitude DOUBLE, longitude DOUBLE, ground_heading_deg DOUBLE, position_ecef_km DOUBLE[], "
                 "velocity_ecef_km_s DOUBLE[], error_class VARCHAR, error_height_band VARCHAR, error_age_bucket VARCHAR, "
                 "error_p50_km DOUBLE, error_p95_km DOUBLE)")
RUN_FIELDS = ("run_id", "screened_at", "window_start", "window_hours", "threshold_km", "step_s",
              "min_relative_speed_km_s", "objects_screened", "scope", "element_source", "pass_count", "workers",
              "duration_s", "error_table_version", "element_pull_utc")

# Close-pass history (D-111 section 1): every run's forward passes are also APPENDED, in the same transaction, to
# screen.close_pass_prediction (one row per pass, the dataset's record plus who predicted it, from which pull and how
# far ahead), with one row per run in screen.close_pass_prediction_run (its window, so a run that found no passes
# still counts as having predicted its window). Nothing in them is updated; rows older than RETENTION_DAYS (by the
# pass's moment, or the run's window start) are deleted in the same transaction.
RETENTION_DAYS = 92
PREDICTION_COLUMNS = {"run_id": "VARCHAR", "element_pull_utc": "TIMESTAMP", "pass_key": "VARCHAR", "lead_h": "DOUBLE",
                      **PASS_COLUMNS}
PREDICTION_RUN_COLUMNS = {"run_id": "VARCHAR", "window_start": "TIMESTAMP", "window_hours": "DOUBLE",
                          "element_pull_utc": "TIMESTAMP", "pass_count": "INTEGER", "objects_screened": "INTEGER",
                          "screen_rules_version": "VARCHAR", "error_table_version": "VARCHAR"}


def screen_rules_version(scope=STAGE_SCOPE):
    """The screen's rules as one string, for the history's method versions (D-111 section 6)."""
    return (f"s1-threshold_{THRESHOLD_KM:g}km-step_{STEP_S:g}s-min_speed_{MIN_RELATIVE_SPEED:g}km_s-"
            f"max_set_age_{MAX_SET_AGE_DAYS:g}d-leo_perigee_{LEO_PERIGEE_KM:g}km-scope_{scope}-no_same_constellation")


def parse_utc(text):
    """A record's closest_utc ('2026-12-22T17:03:41.123Z') as an aware datetime."""
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def pass_key(p):
    """D-111: the closest moment rounded to the whole second (UTC) + the lower catalogue number + the higher one, e.g.
    '2026-12-22T17:03:41Z|25544|48274'. Unique within a run (the screen keeps one pass per pair per 10 minutes)."""
    t = parse_utc(p["closest_utc"])
    t = (t + timedelta(microseconds=500_000)).replace(microsecond=0)   # half a second up: to the nearest second
    lo, hi = sorted((int(p["a"]["satcat_id"]), int(p["b"]["satcat_id"])))
    return f"{t:%Y-%m-%dT%H:%M:%SZ}|{lo}|{hi}"


def type_spec(columns):
    """A DuckDB column list and read_json `columns` spec for a {name: type} mapping (None = the object struct)."""
    cols = ", ".join(f"{k} {OBJECT_STRUCT if v is None else v}" for k, v in columns.items())
    spec = "{" + ", ".join(f"'{k}': '{OBJECT_STRUCT if v is None else v}'" for k, v in columns.items()) + "}"
    return cols, spec


def insert_rows(con, table, columns, rows):
    """Append `rows` (dicts) to `table` through a JSON lines file read with the declared types: typed columns, no
    per-row inserts. Times are written as ISO text (TIMESTAMP columns: UTC, no zone)."""
    import tempfile
    if not rows:
        return
    _, spec = type_spec(columns)
    fd, path = tempfile.mkstemp(suffix=".jsonl")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for p in rows:
                fh.write(json.dumps({k: _json_value(p.get(k)) for k in columns}, ensure_ascii=False,
                                    allow_nan=False) + "\n")
        con.execute(f"insert into {table} select * from read_json(?, format = 'newline_delimited', "
                    f"columns = {spec})", [path.replace(chr(92), "/")])
    finally:
        os.unlink(path)


def _json_value(v):
    if isinstance(v, datetime):
        return _utc_naive(v).isoformat()
    return v


def ensure_prediction_tables(con):
    con.execute(f"create schema if not exists {DB_SCHEMA}")
    con.execute(f"create table if not exists {DB_SCHEMA}.close_pass_prediction ({type_spec(PREDICTION_COLUMNS)[0]})")
    con.execute(f"create table if not exists {DB_SCHEMA}.close_pass_prediction_run "
                f"({type_spec(PREDICTION_RUN_COLUMNS)[0]})")


def prediction_rows(passes, run):
    """screen.close_pass_prediction rows for one run's passes."""
    pull = run.get("element_pull_utc")
    out = []
    for p in passes:
        lead = None if pull is None else round((parse_utc(p["closest_utc"]) - pull).total_seconds() / 3600.0, 3)
        out.append({**p, "run_id": run["run_id"], "element_pull_utc": pull, "pass_key": pass_key(p), "lead_h": lead})
    return out


def _pipeline_imports():
    """The export's analysis reader and the warehouse connection (pipeline/ingestion and scripts/export_app_csvs.py)."""
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(os.path.dirname(here), "ingestion"))
    import importlib.util
    spec = importlib.util.spec_from_file_location("export_app_csvs", os.path.join(here, "export_app_csvs.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from sattrack_ingest.config import connect
    return mod, connect


def records_from_db(con, export_mod):
    """The objects dataset's records, from the same analysis (transform/analyses/app_export/app__objects.sql) the app
    export runs, on the given connection: the screen sees exactly the objects and element sets the app shows.
    Raises the export's MissingMart when the marts are not built yet. The one place element sets come from: a more
    accurate source for some objects would be merged in here."""
    sql = export_mod.resolve_refs(con, export_mod.load_analyses()["objects"])
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def window_start_for(now):
    """The window starts at the run's whole minute (UTC): deterministic for a given run time."""
    return now.astimezone(timezone.utc).replace(second=0, microsecond=0)


def _utc_naive(t):
    return t.astimezone(timezone.utc).replace(tzinfo=None) if t.tzinfo else t


def store(con, passes, run):
    """Replace screen.close_pass and screen.close_pass_run, and append the run's passes to the history's
    screen.close_pass_prediction (D-111), in one transaction (all or nothing): a failed forward screen appends
    nothing and keeps the last good screen."""
    cols, _ = type_spec(PASS_COLUMNS)
    con.execute("begin transaction")
    try:
        con.execute(f"create schema if not exists {DB_SCHEMA}")
        con.execute(f"create or replace table {DB_SCHEMA}.close_pass ({cols})")
        insert_rows(con, f"{DB_SCHEMA}.close_pass", PASS_COLUMNS, passes)
        # times in UTC as plain TIMESTAMPs (the warehouse's convention; TIMESTAMPTZ would need pytz to read back)
        con.execute(f"create or replace table {DB_SCHEMA}.close_pass_run (run_id VARCHAR, screened_at TIMESTAMP, "
                    "window_start TIMESTAMP, window_hours DOUBLE, threshold_km DOUBLE, step_s DOUBLE, "
                    "min_relative_speed_km_s DOUBLE, objects_screened INTEGER, scope VARCHAR, element_source VARCHAR, "
                    "pass_count INTEGER, workers INTEGER, duration_s DOUBLE, error_table_version VARCHAR, "
                    "element_pull_utc TIMESTAMP)")
        con.execute(f"insert into {DB_SCHEMA}.close_pass_run values ({', '.join('?' * len(RUN_FIELDS))})",
                    [_utc_naive(run[k]) if k in ("screened_at", "window_start", "element_pull_utc") and run.get(k)
                     else run.get(k) for k in RUN_FIELDS])
        n = con.execute(f"select count(*) from {DB_SCHEMA}.close_pass").fetchone()[0]
        if n != len(passes):
            raise RuntimeError(f"stored {n} passes, expected {len(passes)}")
        # the history (D-111 section 1): this run's predictions, appended, and the retention rule
        ensure_prediction_tables(con)
        if con.execute(f"select count(*) from {DB_SCHEMA}.close_pass_prediction_run where run_id = ?",
                       [run["run_id"]]).fetchone()[0]:
            raise RuntimeError(f"run {run['run_id']} has already appended its predictions")
        insert_rows(con, f"{DB_SCHEMA}.close_pass_prediction", PREDICTION_COLUMNS, prediction_rows(passes, run))
        insert_rows(con, f"{DB_SCHEMA}.close_pass_prediction_run", PREDICTION_RUN_COLUMNS, [{
            "run_id": run["run_id"], "window_start": run["window_start"], "window_hours": run["window_hours"],
            "element_pull_utc": run.get("element_pull_utc"), "pass_count": len(passes),
            "objects_screened": run.get("objects_screened"), "screen_rules_version": screen_rules_version(run["scope"]),
            "error_table_version": run.get("error_table_version")}])
        cutoff = run["window_start"] - timedelta(days=RETENTION_DAYS)
        con.execute(f"delete from {DB_SCHEMA}.close_pass_prediction where closest_utc < ?",
                    [cutoff.strftime("%Y-%m-%dT%H:%M:%S.000Z")])
        con.execute(f"delete from {DB_SCHEMA}.close_pass_prediction_run where window_start < ?", [_utc_naive(cutoff)])
        con.execute("commit")
    except BaseException:
        con.execute("rollback")
        raise


def stored_document(con, generated_at):
    """The stored screen as the close_passes dataset's envelope, or None when there is no stored screen. Raises
    LookupError when the stored tables don't agree (not one run row, or a pass count that doesn't match).

    A stored screen is published even when its window has ended (the stage failed on every run since): the app refuses
    a reload that drops a dataset it serves (app/core/data_reload.py), which would hold back every other file, so the
    last good screen stays published, its window_start and generated run saying how old it is."""
    have = con.execute("select count(*) from duckdb_tables() where database_name = current_database() "
                       f"and schema_name = '{DB_SCHEMA}' and table_name in ('close_pass', 'close_pass_run')").fetchone()[0]
    if have != 2:
        return None
    # a screen stored before D-099 has no error-table column (and its passes no range fields): read what is there
    have_cols = {r[0] for r in con.execute(f"describe {DB_SCHEMA}.close_pass_run").fetchall()}
    fields = [f for f in RUN_FIELDS if f in have_cols]
    row = con.execute(f"select {', '.join(fields)} from {DB_SCHEMA}.close_pass_run").fetchall()
    if len(row) != 1:
        raise LookupError(f"{DB_SCHEMA}.close_pass_run holds {len(row)} rows, expected 1")
    run = dict.fromkeys(RUN_FIELDS)
    run.update(zip(fields, row[0]))
    start = run["window_start"].replace(tzinfo=timezone.utc)
    cur = con.execute(f"select * from {DB_SCHEMA}.close_pass order by closest_utc, a.satcat_id, b.satcat_id")
    cols = [d[0] for d in cur.description]
    passes = [dict(zip(cols, r)) for r in cur.fetchall()]
    if len(passes) != run["pass_count"]:
        raise LookupError(f"{DB_SCHEMA}.close_pass holds {len(passes)} passes, the run recorded {run['pass_count']}")
    doc = document(passes, run["objects_screened"], start, run["window_hours"], run["run_id"], generated_at,
                   run["scope"], run["element_source"], error_table_version=run["error_table_version"])
    doc["threshold_km"], doc["step_s"] = run["threshold_km"], run["step_s"]
    doc["min_relative_speed_km_s"] = run["min_relative_speed_km_s"]
    # D-111 section 6: when the element sets were collected, and every record labelled a prediction (optional
    # fields: a screen stored before the history has no pull time and is published without it)
    if run.get("element_pull_utc") is not None:
        doc["element_pull_utc"] = run["element_pull_utc"].strftime("%Y-%m-%dT%H:%M:%SZ")
    for p in doc["records"]:
        p["record_kind"] = "prediction"
    return doc


def run_stage(db, run_id, now=None, hours=WINDOW_HOURS, workers=None, budget_s=STAGE_BUDGET_S, scope=STAGE_SCOPE,
              screen_fn=None, log=print, element_pull_utc=None):
    """The pipeline step. Returns a stage dict for the run log. Never raises: any failure, or the budget running out,
    leaves the stored screen as it was (the last good one) and returns status 'warn' with the reason."""
    t0 = time.time()
    now = now or datetime.now(timezone.utc)
    workers = workers or int(os.environ.get("SATTRACK_CLOSE_PASS_WORKERS") or min(DEFAULT_WORKERS, os.cpu_count() or 1))
    stage = {"stage": "screen:close_passes", "status": "ok"}
    try:
        export_mod, connect = _pipeline_imports()
        with connect(db, read_only=True) as con:
            records = records_from_db(con, export_mod)
        start = window_start_for(now)
        fn = screen_fn or screen_parallel
        passes, screened = fn(records, start, hours, workers=workers, scope=scope, budget_s=budget_s, log=log)
        run = {"run_id": run_id, "screened_at": now, "window_start": start, "window_hours": hours,
               "threshold_km": THRESHOLD_KM, "step_s": STEP_S, "min_relative_speed_km_s": MIN_RELATIVE_SPEED,
               "objects_screened": screened, "scope": scope, "element_source": ELEMENT_SOURCE,
               "pass_count": len(passes), "workers": workers, "duration_s": round(time.time() - t0, 1),
               "error_table_version": error_table()[1], "element_pull_utc": element_pull_utc}
        with connect(db) as con:
            store(con, passes, run)
        stage.update(passes=len(passes), objects_screened=screened, window_start=start.isoformat(),
                     window_hours=hours, workers=workers)
    except Exception as exc:  # noqa: BLE001 - reported; the last good screen is kept
        stage.update(status="warn", reason=f"{type(exc).__name__}: {str(exc)[:300]}", detail="kept the last good screen")
    stage["duration_s"] = round(time.time() - t0, 1)
    return stage


def _read(path):
    raw = open(path, "rb").read()
    if path.endswith(".gz"):
        raw = gzip.decompress(raw)
    elif path.endswith(".br"):
        import brotli
        raw = brotli.decompress(raw)
    return json.loads(raw)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stage", action="store_true",
                    help="the pipeline step: screen the build database's objects and store the result in it")
    ap.add_argument("--db", default=None, help="with --stage: the DuckDB file (default the run's build database)")
    ap.add_argument("objects", nargs="?")
    ap.add_argument("out_dir", nargs="?")
    ap.add_argument("--start", help="window start, UTC, e.g. 2026-12-15T00:00:00Z")
    ap.add_argument("--hours", type=float, default=None, help=f"window length (default 72; {WINDOW_HOURS:g} with --stage)")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--element-pull-utc", default=None,
                    help="with --stage: when this run's element sets were collected from Space-Track (UTC, ISO)")
    ap.add_argument("--scope", choices=SCOPES, default=None,
                    help=f"working: at least one working payload; all: any two objects (default working; "
                         f"{STAGE_SCOPE} with --stage)")
    ap.add_argument("--workers", type=int, default=None, help=f"parallel slices (default {DEFAULT_WORKERS} with "
                                                               "--stage, else 1)")
    a = ap.parse_args(argv)
    if a.stage:
        if a.db is None:
            _, _ = _pipeline_imports()
            from sattrack_ingest.config import BUILD_DB
            db = BUILD_DB
        else:
            db = a.db
        pull = parse_utc(a.element_pull_utc) if a.element_pull_utc else None
        stage = run_stage(db, a.run_id, hours=a.hours or WINDOW_HOURS, workers=a.workers, scope=a.scope or STAGE_SCOPE,
                          element_pull_utc=pull)
        print(json.dumps(stage))
        return 0 if stage["status"] == "ok" else 2
    if not (a.objects and a.out_dir and a.start):
        ap.error("give OBJECTS OUT_DIR --start, or --stage")
    start = datetime.fromisoformat(a.start.replace("Z", "+00:00"))
    doc = _read(a.objects)
    hours, scope = a.hours or 72.0, a.scope or "working"
    passes, screened = screen_parallel(doc["records"], start, hours, workers=a.workers or 1, scope=scope)
    out = document(passes, screened, start, hours, a.run_id or doc.get("run_id"),
                   datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00"), scope)
    body = json.dumps(out, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    os.makedirs(a.out_dir, exist_ok=True)
    with open(os.path.join(a.out_dir, "close_passes.json.gz"), "wb") as fh:
        fh.write(gzip.compress(body, 9, mtime=0))
    try:
        import brotli
        with open(os.path.join(a.out_dir, "close_passes.json.br"), "wb") as fh:
            fh.write(brotli.compress(body, quality=11))
    except ImportError:
        pass
    print(f"wrote {len(passes):,} close passes, {len(body):,} bytes uncompressed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
