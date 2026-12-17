"""Close passes: a deterministic SGP4 screen of the app's objects dataset (Events > Close passes, round 19 V1).

NOT WIRED INTO run_pipeline.py. The owner's eleven close-approach decisions (the "Close approaches: how to calculate
them" review, 15 Dec 2026) are open, decision 1 among them (whether a list built from public element sets is shown at
all). Until they are made this script only builds the dataset for a local preview; every rule below that one of those
decisions settles is marked PROVISIONAL.

What it does, from the objects dataset alone (records with Space-Track's OMM element fields and the catalogue facts):
1. Every object in low Earth orbit (perigee below 2,000 km) whose element set is no older than MAX_SET_AGE_DAYS at the
   window start is run through SGP4 (python-sgp4, the model the element sets are defined for) every STEP_S seconds.
2. At each step, objects are binned into a 3D grid whose cell is the farthest apart two objects can be and still come
   within THRESHOLD_KM of each other before the next step (THRESHOLD_KM + the fastest relative speed x STEP_S / 2), so
   only objects in the same or neighbouring cells are compared: nothing that could pass inside the threshold is missed.
3. Each candidate's closest moment is first estimated in a straight line, then refined with SGP4 itself (Newton steps
   on the relative position and velocity) to a fraction of a millisecond.
4. Kept: pairs closer than THRESHOLD_KM, passing faster than MIN_RELATIVE_SPEED (slower pairs are docked modules or
   satellites flying in formation, not crossings), with at least one working payload, and not two members of the same
   constellation (PROVISIONAL: decision 10's recommended scope, as CelesTrak's SOCRATES skips same-fleet pairs).
5. Written per pass: the time, the miss distance, the relative speed and, for each object, its catalogue facts, its
   height, latitude and longitude, its direction over the ground (for the K3 crossing ticks) and its Earth-fixed
   position and velocity at the closest moment (for the to-scale close-up). Ages of the element sets at the pass are
   written so the page can say how old the prediction is.

Positions are SGP4's TEME frame turned into Earth-fixed coordinates with the Greenwich sidereal angle (polar motion
left out: metres). Heights use a sphere of 6,371 km, as the app's globe and the round 19 mock do.

Run (needs numpy and sgp4; the app's environment has both):
    python pipeline/scripts/screen_close_passes.py OBJECTS.json(.gz|.br) OUT_DIR --start 2026-12-15T00:00:00Z [--hours 72] [--scope all]
Writes OUT_DIR/close_passes.json.gz (and .json.br when the brotli package is installed).
"""
import argparse
import gzip
import json
import math
import sys
import time
from datetime import datetime, timedelta, timezone

import numpy as np
from sgp4.api import WGS72, Satrec, SatrecArray, jday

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


def screen(records, start, hours, threshold_km=THRESHOLD_KM, step_s=STEP_S, log=print, scope="working"):
    """Close passes among `records` (objects-dataset records) between `start` (aware datetime) and `hours` later."""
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
        age = (start - parse_epoch(r["epoch"])).total_seconds() / 86400.0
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


def _obj(r, re, ve, when):
    lat, lon, hgt, heading = ground_facts(re, ve)
    age_h = (when - parse_epoch(r["epoch"])).total_seconds() / 3600.0
    return {"satcat_id": int(r["satcat_id"]), "object_name": r.get("object_name"), "object_type": r.get("object_type"),
            "operational_status": r.get("operational_status"), "owner_country": r.get("owner_country"),
            "operator_group_name": r.get("operator_group_name"),
            "satellite_constellation_name": r.get("satellite_constellation_name"),
            "flag_space_station": int(r.get("flag_space_station") or 0), "launch_year": r.get("launch_year"),
            "orbit_class": r.get("orbit_class"),
            "epoch": r["epoch"][:19] + "Z", "set_age_h": round(age_h, 1), "height_km": round(hgt, 2),
            "latitude": round(lat, 3), "longitude": round(lon, 3), "ground_heading_deg": round(heading, 1) % 360.0,
            "position_ecef_km": [round(float(x), 4) for x in re], "velocity_ecef_km_s": [round(float(x), 6) for x in ve]}


def _record(a, b, start, jd0, t, miss, vrel, ra, va, rb, vb):
    when = start + timedelta(seconds=t)
    jd = jd0 + t / 86400.0
    rea, vea = teme_to_ecef(ra, va, jd)
    reb, veb = teme_to_ecef(rb, vb, jd)
    return {"closest_utc": when.strftime("%Y-%m-%dT%H:%M:%S.") + f"{when.microsecond // 1000:03d}Z",
            "miss_km": round(miss, 4), "relative_speed_km_s": round(vrel, 4),
            "a": _obj(a, rea, vea, when), "b": _obj(b, reb, veb, when)}


def document(passes, screened, start, hours, run_id, generated_at, scope="working"):
    return {"dataset": "close_passes", "schema": SCHEMA, "count": len(passes), "generated_at": generated_at,
            "run_id": run_id, "key": ["closest_utc", "a.satcat_id", "b.satcat_id"],
            "window_start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "window_hours": hours,
            "threshold_km": THRESHOLD_KM, "step_s": STEP_S, "min_relative_speed_km_s": MIN_RELATIVE_SPEED,
            "objects_screened": screened, "scope": scope, "status": "provisional",
            "attribution": ATTRIBUTION, "caution": CAUTION, "records": passes}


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
    ap.add_argument("objects")
    ap.add_argument("out_dir")
    ap.add_argument("--start", required=True, help="window start, UTC, e.g. 2026-12-15T00:00:00Z")
    ap.add_argument("--hours", type=float, default=72.0)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--scope", choices=SCOPES, default="working",
                    help="working: at least one working payload (default); all: any two objects (preview only)")
    a = ap.parse_args(argv)
    start = datetime.fromisoformat(a.start.replace("Z", "+00:00"))
    doc = _read(a.objects)
    passes, screened = screen(doc["records"], start, a.hours, scope=a.scope)
    out = document(passes, screened, start, a.hours, a.run_id or doc.get("run_id"),
                   datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00"), a.scope)
    body = json.dumps(out, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    import os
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


if __name__ == "__main__":
    sys.exit(main())
