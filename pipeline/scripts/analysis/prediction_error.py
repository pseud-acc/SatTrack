"""Test bench: how far a source's predicted positions are from a reference, by object class, height band and age (D-099).

Method: pairwise differencing (Osweiler 2006; described for CelesTrak's SOCRATES by Kelso & Alfano 2005). Each
sampled element set of the SOURCE is run forward with SGP4 to the epochs of later REFERENCE points of the same object,
and the difference is split into radial, in-track and cross-track parts in the reference point's own orbit frame.
Today both are Space-Track GP sets from SatTrack's orbit-history store (D-087): the reference is the later set at its
own epoch, where a set is most accurate.

Backwards (D-119, method 2): a re-screen (D-111) runs a set dated AFTER the pass back to it. The same method, mirrored:
each sampled source set is run backwards to the epochs of EARLIER sets of the same object (the nearest earlier set in
each "hours after" bucket: 0-6, 6-12, 12-24, 24-48, 48-72), against that earlier set at its own epoch. Those rows
carry a negative age and the buckets after_0_6 ... after_48_72. The forward rows are unchanged from method 1.

Limits, stated in D-099:
- A later GP set is not the truth: its own error at epoch (ESA: about 0.1 / 0.5 / 0.1 km radial / in-track /
  cross-track, 1-sigma, LEO; Flohrer et al. 2009) is inside every figure, and errors the two sets share are missed.
- Object class is today's catalogue status, not the status in the measured year.
- Only objects in today's catalogue are sampled, so the lowest, fastest-decaying objects of the year are under-counted.
- Comparisons that span a manoeuvre are kept: a prediction made before a burn really is that far out.

Pluggable: a source gives element sets per object; a reference gives the points to compare against. A SupGP source or
an operator-ephemeris reference is a new class with the same two methods (D-091, the accuracy research of 16 Dec 2026).

Deterministic: objects are drawn by a fixed hash of the catalogue number within each class x band; each object's
source sets are an even stride through the year; each source set is compared with the first later reference point in
each age bucket. Same store and arguments, same table.

Run (pipeline environment: numpy, sgp4, duckdb):
    python pipeline/scripts/analysis/prediction_error.py --store DIR --objects OBJECTS.json(.gz|.br) --year 2025 \\
        --out prediction_error.csv [--objects-per-cell 60] [--sources-per-object 40]
        [--forward-only] [--forward-from METHOD1.csv --measured-out BOTH.csv]
To use a new table, upload it and change its pin (docs/DATA_HYGIENE.md). The table in use (D-119) was made with --forward-from the method-1 table: its forward cells are method 1's numbers
as they were (the store has gained sets since, so re-measuring would move them slightly), its backward cells this run's.
"""
import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import sys
import time
from datetime import datetime, timezone

import duckdb
import numpy as np
from sgp4.api import WGS72, Satrec

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import close_pass_error as cpe  # noqa: E402

METHOD_VERSION = 2      # 1: forward only (D-099); 2: forward unchanged + backward buckets (D-119)
SALT = "sattrack-prediction-error-v1"
_EPOCH0 = datetime(1949, 12, 31, tzinfo=timezone.utc)
ELEMENT_COLUMNS = ("NORAD_CAT_ID", "EPOCH", "MEAN_MOTION", "ECCENTRICITY", "INCLINATION", "RA_OF_ASC_NODE",
                   "ARG_OF_PERICENTER", "MEAN_ANOMALY", "BSTAR", "MEAN_MOTION_DOT", "MEAN_MOTION_DDOT")
QUANTILES = (("p50", 0.50), ("p68", 0.68), ("p95", 0.95))


def satrec(row):
    """A Satrec from one store row, as python-sgp4's OMM reader (sgp4.omm.initialize) does."""
    s = Satrec()
    ep = row["EPOCH"].replace(tzinfo=timezone.utc)
    s.sgp4init(WGS72, "i", int(row["NORAD_CAT_ID"]) if int(row["NORAD_CAT_ID"]) < 340000 else 0,
               (ep - _EPOCH0).total_seconds() / 86400.0, float(row["BSTAR"]),
               float(row["MEAN_MOTION_DOT"]) / (1036800.0 / math.pi),
               float(row["MEAN_MOTION_DDOT"]) / (2985984000.0 / 2.0 / math.pi), float(row["ECCENTRICITY"]),
               math.radians(float(row["ARG_OF_PERICENTER"])), math.radians(float(row["INCLINATION"])),
               math.radians(float(row["MEAN_ANOMALY"])), float(row["MEAN_MOTION"]) / 720.0 * math.pi,
               math.radians(float(row["RA_OF_ASC_NODE"])))
    return s


def jd_parts(t):
    """Julian date split (whole, fraction) of an aware or naive-UTC datetime."""
    t = t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t
    d = (t - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400.0 + 2451545.0
    w = math.floor(d)
    return w, d - w


class GpStoreSource:
    """Space-Track GP element sets from the orbit-history Parquet store (D-087), one row per (object, epoch). Where a
    set appears more than once (the archive's padded sets without a checksum beside a checked one: D-087 decision 13),
    the checked set wins, then the newest GP_ID."""
    name = "spacetrack_gp"

    def __init__(self, store, year):
        self.glob = os.path.join(store, "*", f"year={year}", "*", "*.parquet").replace("\\", "/")
        self.year = year

    def element_sets(self, norads):
        con = duckdb.connect()
        con.execute("set threads = 2")
        con.execute("create temp table ids (id integer)")
        con.executemany("insert into ids values (?)", [(int(n),) for n in norads])
        cols = ", ".join(ELEMENT_COLUMNS)
        rows = con.execute(
            f"""with s as (
                  select {cols}, flag_without_checksum, GP_ID
                  from read_parquet(?, hive_partitioning = 1, union_by_name = 1)
                  where NORAD_CAT_ID in (select id from ids) and year = ?
                    and MEAN_MOTION > 0 and ECCENTRICITY < 1)
                select {cols} from s
                qualify row_number() over (partition by NORAD_CAT_ID, EPOCH
                                           order by coalesce(flag_without_checksum, false), GP_ID desc) = 1
                order by NORAD_CAT_ID, EPOCH""", [self.glob, self.year]).fetchall()
        con.close()
        out = {}
        for r in rows:
            out.setdefault(int(r[0]), []).append(dict(zip(ELEMENT_COLUMNS, r)))
        return out


class GpStoreReference:
    """Reference points from later GP sets of the same object: each set's own position at its own epoch."""
    name = "spacetrack_gp_at_epoch"

    def points_after(self, sets, i):
        """(age hours, epoch, Satrec of the reference, row) for the first later set in each age bucket after set i."""
        t0 = sets[i]["EPOCH"]
        seen, out = set(), []
        for j in range(i + 1, len(sets)):
            age = (sets[j]["EPOCH"] - t0).total_seconds() / 3600.0
            b = cpe.age_bucket(age)
            if b is None:
                if age >= cpe.AGE_EDGES_H[-1]:
                    break
                continue
            if b in seen:
                continue
            seen.add(b)
            out.append((age, sets[j]["EPOCH"], sets[j]))
        return out

    def points_before(self, sets, i):
        """(signed age hours, epoch, row) for the nearest EARLIER set in each 'hours after' bucket before set i: set i
        is then dated that long after the reference moment (a re-screen's case, D-119). The age is negative."""
        t0 = sets[i]["EPOCH"]
        seen, out = set(), []
        for j in range(i - 1, -1, -1):
            age = (sets[j]["EPOCH"] - t0).total_seconds() / 3600.0
            b = cpe.age_bucket(age) if age < 0 else None
            if b is None:
                if -age >= cpe.AFTER_EDGES_H[-1]:
                    break
                continue
            if b in seen:
                continue
            seen.add(b)
            out.append((age, sets[j]["EPOCH"], sets[j]))
        return out


def stable_rank(norad):
    return hashlib.sha256(f"{SALT}:{int(norad)}".encode()).hexdigest()


def read_objects(path):
    raw = open(path, "rb").read()
    if path.endswith(".gz"):
        raw = gzip.decompress(raw)
    elif path.endswith(".br"):
        import brotli
        raw = brotli.decompress(raw)
    doc = json.loads(raw)
    return doc["records"] if isinstance(doc, dict) else doc


def sample_objects(records, per_cell):
    """{norad: class}, drawn by a fixed hash within each class x today's height band (low Earth orbit only)."""
    cells = {}
    for r in records:
        try:
            per, apo = cpe.perigee_apogee(r["mean_motion"], r["eccentricity"])
        except (TypeError, ValueError, ZeroDivisionError, KeyError):
            continue
        band = cpe.height_band(per, apo)
        if band is None:
            continue
        cls = cpe.object_class(r.get("object_type"), r.get("operational_status"), r.get("satellite_constellation_name"))
        cells.setdefault((cls, band), []).append(int(r["satcat_id"]))
    chosen = {}
    for key in sorted(cells):
        ids = sorted(cells[key], key=stable_rank)[:per_cell]
        for n in ids:
            chosen[n] = key[0]
    return chosen


def ric_errors(src, ref_sat, t):
    """Radial, in-track, cross-track (km) of the source's position minus the reference's, at time t, in the
    reference's orbit frame; None when SGP4 fails for either."""
    jd, fr = jd_parts(t)
    e1, r1, _ = src.sgp4(jd, fr)
    e2, r2, v2 = ref_sat.sgp4(jd, fr)
    if e1 or e2:
        return None
    r2, v2 = np.array(r2), np.array(v2)
    b = cpe._ric_basis(r2, v2)
    return b.T @ (np.array(r1) - r2)


DIRECTIONS = ("forward", "backward")


def measure(source, reference, classes, sources_per_object, batch=150, log=print, directions=("forward",)):
    """Comparison rows: (norad, class, band at the source set, age bucket, age_h, radial, in-track, cross-track).
    Forward rows first, exactly as method 1 made them; then, with "backward" in `directions`, the backward rows
    (negative age_h). Objects are read `batch` at a time, so memory stays flat however many are sampled."""
    rows, n_obj = [], 0
    ids = sorted(classes)
    for b0 in range(0, len(ids), batch):
        sets_by_obj = source.element_sets(ids[b0:b0 + batch])
        n_obj += len(sets_by_obj)
        for d in directions:
            rows.extend(_measure_batch(sets_by_obj, reference, classes, sources_per_object, d))
    log(f"comparisons: {len(rows):,} from {n_obj:,} objects ({', '.join(directions)})")
    return rows


def _measure_batch(sets_by_obj, reference, classes, sources_per_object, direction="forward"):
    """Forward: an even stride over sets 0..k-2, each against later sets (method 1, unchanged). Backward: the mirror,
    an even stride over sets 1..k-1, each against earlier sets."""
    if direction not in DIRECTIONS:
        raise ValueError(direction)
    rows = []
    for n in sorted(sets_by_obj):
        sets = sets_by_obj[n]
        if len(sets) < 2:
            continue
        k = len(sets)
        if direction == "forward":
            idx = sorted({int(round(x)) for x in np.linspace(0, k - 2, min(sources_per_object, k - 1))})
            points = reference.points_after
        else:
            idx = sorted({int(round(x)) for x in np.linspace(1, k - 1, min(sources_per_object, k - 1))})
            points = reference.points_before
        for i in idx:
            s = sets[i]
            per, apo = cpe.perigee_apogee(s["MEAN_MOTION"], s["ECCENTRICITY"])
            band = cpe.height_band(per, apo)
            if band is None:
                continue
            try:
                src = satrec(s)
            except (ValueError, ZeroDivisionError):
                continue
            for age, t, refrow in points(sets, i):
                try:
                    err = ric_errors(src, satrec(refrow), t)
                except (ValueError, ZeroDivisionError):
                    err = None
                if err is None:
                    continue
                rows.append((n, classes[n], band, cpe.age_bucket(age), age, float(err[0]), float(err[1]), float(err[2])))
    return rows


def summarise(rows):
    """One row per class x band x age bucket: counts and the 50th/68th/95th percentiles of the total error and of the
    size of each axis's error (km)."""
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh, lineterminator="\n").writerows(rows)
    con = duckdb.connect()
    con.execute("create table c as select * from read_csv(?, header = false, columns = {'norad': 'INTEGER', "
                "'object_class': 'VARCHAR', 'height_band': 'VARCHAR', 'age_bucket': 'VARCHAR', 'age_h': 'DOUBLE', "
                "'radial': 'DOUBLE', 'intrack': 'DOUBLE', 'crosstrack': 'DOUBLE'})", [tmp.replace("\\", "/")])
    os.unlink(tmp)
    q = []
    for axis, expr in (("total", "sqrt(radial*radial + intrack*intrack + crosstrack*crosstrack)"),
                       ("radial", "abs(radial)"), ("intrack", "abs(intrack)"), ("crosstrack", "abs(crosstrack)")):
        for name, p in QUANTILES:
            q.append(f"round(quantile_cont({expr}, {p}), 4) as {axis}_{name}_km")
    order = {b: i for i, b in enumerate(cpe.FORWARD_BUCKETS + cpe.BACKWARD_BUCKETS)}
    out = con.execute(f"""select object_class, height_band, age_bucket, count(*) as n_pairs,
                                 count(distinct norad) as n_objects, {', '.join(q)}
                          from c group by all""").fetchall()
    cols = [d[0] for d in con.description]
    con.close()
    res = [dict(zip(cols, r)) for r in out]
    res.sort(key=lambda r: (r["object_class"], r["height_band"], order.get(r["age_bucket"], 99)))
    return res


def nasa_check(rows):
    """The sanity check against NASA's published band (CA Handbook Vol. 2, App. E: public TLE errors "from 600 m to
    3 km", epoch to 72 h, LEO above 500 km): percentiles of the total error over every forward comparison in the
    circular bands above 450 km (450_650, 650_1000, 1000_2000; the nearest our bands come to "above 500 km") up to 72 h,
    all classes pooled, and per age bucket. Backward rows (negative age) are left out: NASA's band is for predictions."""
    keep = [r for r in rows if r[2] in ("450_650", "650_1000", "1000_2000") and 0 <= r[4] < 72]
    if not keep:
        return {}
    tot = lambda rs: np.sqrt(np.array([x[5] ** 2 + x[6] ** 2 + x[7] ** 2 for x in rs]))  # noqa: E731
    out = {"all_0_72": {k: round(float(np.quantile(tot(keep), p)), 3) for k, p in QUANTILES} | {"n": len(keep)}}
    ns = [r for r in keep if r[1] != "starlink"]
    if ns:
        out["all_0_72_without_starlink"] = {k: round(float(np.quantile(tot(ns), p)), 3) for k, p in QUANTILES} | {"n": len(ns)}
    for b in sorted({r[3] for r in keep}, key=lambda s: int(s.split("_")[0])):
        sub = [r for r in keep if r[3] == b]
        out[b] = {k: round(float(np.quantile(tot(sub), p)), 3) for k, p in QUANTILES} | {"n": len(sub)}
    return out


def write_table(path, summary, meta):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fields = list(meta) + list(summary[0])
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in summary:
            w.writerow({**meta, **r})


def keep_forward(path, summary, source, reference, year, objects_per_cell, sources_per_object):
    """The forward cells of a method-1 table (the one the live screen uses) with their numbers as written, then this
    run's backward cells: so the forward ranges stay exactly as they were. The method-1 table must be of the same
    source, reference, year and sample; anything else is an error, not a silent mix."""
    want = table_version(1, source, reference, year, objects_per_cell, sources_per_object)
    with open(path, newline="", encoding="utf-8") as fh:
        old = list(csv.DictReader(fh))
    if not old or {r["table_version"] for r in old} != {want}:
        raise SystemExit(f"--forward-from: expected a table of version {want}")
    cols = list(summary[0])
    fwd = [{c: r[c] for c in cols} for r in old if r["age_bucket"] in cpe.FORWARD_BUCKETS]
    back = [r for r in summary if r["age_bucket"] in cpe.BACKWARD_BUCKETS]
    order = {b: i for i, b in enumerate(cpe.FORWARD_BUCKETS + cpe.BACKWARD_BUCKETS)}
    out = fwd + back
    out.sort(key=lambda r: (r["object_class"], r["height_band"], order[r["age_bucket"]]))
    return out


def table_version(method, source, reference, year, objects_per_cell, sources_per_object):
    """The table's version string: method, source, reference, year, sample (e.g.
    'm2-spacetrack_gp-vs-spacetrack_gp_at_epoch-2025-o250-s60')."""
    return f"m{method}-{source}-vs-{reference}-{year}-o{objects_per_cell}-s{sources_per_object}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--store", required=True, help="orbit-history store root (the folder holding source=... folders)")
    ap.add_argument("--objects", required=True, help="the app's objects dataset (catalogue facts for the classes)")
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--objects-per-cell", type=int, default=60)
    ap.add_argument("--sources-per-object", type=int, default=40)
    ap.add_argument("--forward-only", action="store_true",
                    help="method 1's table: no backward rows (for checking the forward rows are unchanged)")
    ap.add_argument("--forward-from", help="a method-1 table whose forward cells are kept as they are (numbers copied, "
                    "not re-measured); only the backward cells come from this run (D-119)")
    ap.add_argument("--measured-out", help="with --forward-from: also write this run's own table, both directions "
                    "measured, for comparing forward and backward on the same store")
    a = ap.parse_args(argv)
    t0 = time.time()
    classes = sample_objects(read_objects(a.objects), a.objects_per_cell)
    print(f"sampled {len(classes):,} objects")
    source, reference = GpStoreSource(a.store, a.year), GpStoreReference()
    directions = ("forward",) if a.forward_only else DIRECTIONS
    method = 1 if a.forward_only else METHOD_VERSION
    rows = measure(source, reference, classes, a.sources_per_object, directions=directions)
    summary = summarise(rows)
    if a.forward_from:
        if a.measured_out:
            write_table(a.measured_out, summary, {"table_version": "measured-" + table_version(
                method, source.name, reference.name, a.year, a.objects_per_cell, a.sources_per_object),
                "method_version": method, "source": source.name, "reference": reference.name, "year": a.year})
        summary = keep_forward(a.forward_from, summary, source.name, reference.name, a.year, a.objects_per_cell,
                               a.sources_per_object)
    meta = {"table_version": table_version(method, source.name, reference.name, a.year, a.objects_per_cell,
                                           a.sources_per_object),
            "method_version": method, "source": source.name, "reference": reference.name, "year": a.year}
    write_table(a.out, summary, meta)
    print("check against NASA's 600 m to 3 km (km):", json.dumps(nasa_check(rows)))
    print(f"wrote {len(summary)} cells to {a.out} in {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
