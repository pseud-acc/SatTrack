"""Prediction error for close passes: the measured table, each object's error at a pass, and the pass's distance range.

D-099. The table (prediction_error.csv, kept in the bucket and put in DATA_DIR/reference before the run: D-136) is
written by scripts/analysis/prediction_error.py, the test bench: SGP4 on Space-Track GP element sets measured against later GP sets ("pairwise differencing", Osweiler
2006; the method CelesTrak's SOCRATES describes, Kelso & Alfano 2005). Each row is one object class x height band x
element-set age, with the spread of the error along the three axes of the object's own orbit:
radial (up), in-track (along the path) and cross-track (sideways).

How a pass gets its range (owner, 16 Dec 2026: no collision probability, "just provide an evaluation of how close two
objects will potentially get"):
1. Each object's error at the closest moment is looked up by its class, its height band and the age of its element
   set at that moment. The age is signed: a set dated after the moment (a re-screen, D-111) is run backwards and has
   its own measured buckets, by how long after the moment it is dated (D-119). A cell measured on too few comparisons
   gives no figure ("not measured"), never a guess.
2. The two objects' errors are treated as independent and added as covariances (the combined-covariance convention of
   conjunction analysis: Foster & Estes 1992, NASA JSC-25898; NASA CARA handbook), each first turned from its own
   orbit's axes into a common frame, using a level's spread on each axis as that axis's size.
3. The combined error is projected onto the encounter plane, the plane at right angles to the relative velocity at the
   closest moment (also standard: Foster & Estes 1992; Alfano 2005). Error along the relative velocity only moves the
   moment of the pass, not its distance, so a head-on pass, where both objects' large along-path errors line up with
   the relative velocity, gets a much narrower range than a total-error sum would give.
4. The range is the nearest and farthest the closest-approach point can be from the other object anywhere inside that
   ellipse: "could be as close as A, or as far as B". 0 when the ellipse reaches the other object.
Two levels are written: the 68th and the 95th percentile of the measured errors on each axis. Which one the page
shows is the owner's decision (D-099). Neither is a probability: the percentiles are of past prediction errors, and
the axes are combined as if independent and Gaussian, which the measured errors are not exactly.
"""
import csv
import math
import os

import numpy as np

DATA_DIR = os.environ.get("SATTRACK_DATA_DIR") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
TABLE_PATH = os.path.join(DATA_DIR, "reference", "prediction_error.csv")
LEVELS = ("p68", "p95")
MIN_PAIRS = 50          # a cell measured on fewer comparisons gives no figure
MIN_OBJECTS = 5         # ... or on fewer objects
AGE_EDGES_H = (0, 6, 12, 24, 48, 72, 120, 264)   # element-set age at the pass, hours (the screen keeps sets <= 10 days)
# A set dated AFTER the pass (a re-screen, D-111: the earliest set dated at or after the slice's end) is run backwards
# to it. Its "age" at the pass is negative; the bench measures that case by how long after the pass the set is dated
# (D-119), in these buckets, named after_<lo>_<hi> (hours after the moment). 72 h covers a re-screen after a 48-hour
# outage (D-111 catch-up).
AFTER_EDGES_H = (0, 6, 12, 24, 48, 72)
FORWARD_BUCKETS = tuple(f"{lo}_{hi}" for lo, hi in zip(AGE_EDGES_H, AGE_EDGES_H[1:]))
BACKWARD_BUCKETS = tuple(f"after_{lo}_{hi}" for lo, hi in zip(AFTER_EDGES_H, AFTER_EDGES_H[1:]))
BANDS = (("lt450", 0, 450), ("450_650", 450, 650), ("650_1000", 650, 1000), ("1000_2000", 1000, 2000))
RE_WGS72 = 6378.135
MU = 398600.8


def age_bucket(age_h):
    """The table's bucket for an element set's signed age at the moment, in hours (moment minus the set's epoch).
    0 or more (a set dated at or before the moment, run forwards): '0_6', '6_12', ... '120_264'.
    Negative (a set dated after the moment, run backwards, D-119): 'after_0_6', 'after_6_12', ... 'after_48_72', by
    how many hours after the moment the set is dated (lower edge included: dated exactly 6 h after is 'after_6_12').
    None outside the measured range (past 264 h before, or 72 h or more after)."""
    if age_h is None:
        return None
    if age_h < 0:
        after = -age_h
        for lo, hi in zip(AFTER_EDGES_H, AFTER_EDGES_H[1:]):
            if after < hi:
                return f"after_{lo}_{hi}"
        return None
    for lo, hi in zip(AGE_EDGES_H, AGE_EDGES_H[1:]):
        if age_h < hi:
            return f"{lo}_{hi}"
    return None


def height_band(perigee_km, apogee_km):
    """The band of an orbit by its mean height; 'eccentric' when it reaches 2,000 km or more from a low perigee; None
    above low Earth orbit (perigee at or over 2,000 km: the screen leaves those out)."""
    if perigee_km is None or apogee_km is None or perigee_km >= 2000:
        return None
    if apogee_km >= 2000:
        return "eccentric"
    mean = (perigee_km + apogee_km) / 2
    for name, lo, hi in BANDS:
        if mean < hi:
            return name
    return None


def perigee_apogee(mean_motion_rev_day, eccentricity):
    n = float(mean_motion_rev_day) * 2 * math.pi / 86400.0
    a = (MU / n ** 2) ** (1 / 3)
    e = float(eccentricity)
    return a * (1 - e) - RE_WGS72, a * (1 + e) - RE_WGS72


def object_class(object_type, operational_status, constellation):
    """The class the table is measured by, from the catalogue's facts (today's, as the app shows them)."""
    t = (object_type or "").upper()
    if t == "PAYLOAD":
        if (operational_status or "") == "Active":
            return "starlink" if (constellation or "").lower().startswith("starlink") else "payload_active"
        return "payload_inactive"
    if t == "ROCKET BODY":
        return "rocket_body"
    if t == "DEBRIS":
        return "debris"
    return "unknown"


def load_table(path=None):
    """{(class, band, age_bucket): row} from the measured table, keeping only cells with enough comparisons; and the
    table's version string. ({}, None) when the file is missing: every object is then 'not measured'."""
    path = path or TABLE_PATH
    if not os.path.exists(path):
        return {}, None
    cells, version = {}, None
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            version = row["table_version"]
            if int(row["n_pairs"]) < MIN_PAIRS or int(row["n_objects"]) < MIN_OBJECTS:
                continue
            cells[(row["object_class"], row["height_band"], row["age_bucket"])] = {
                k: float(row[k]) for k in row if k.startswith(("total_", "radial_", "intrack_", "crosstrack_"))}
    return cells, version


def object_error(cells, record, perigee_km, apogee_km, age_h):
    """The object's cell keys and its row (None when not measured)."""
    key = (object_class(record.get("object_type"), record.get("operational_status"),
                        record.get("satellite_constellation_name")),
           height_band(perigee_km, apogee_km), age_bucket(age_h))
    return key, cells.get(key)


def _ric_basis(r, v):
    """Columns: radial, in-track, cross-track unit vectors of a position and velocity."""
    rr = r / np.linalg.norm(r)
    c = np.cross(r, v)
    c = c / np.linalg.norm(c)
    i = np.cross(c, rr)
    return np.column_stack([rr, i, c])


def distance_range(miss_vec, ra, va, rb, vb, row_a, row_b, level):
    """(nearest, farthest) km the closest-approach point can be, inside the level's combined error ellipse on the
    encounter plane. None when either object is not measured. Inputs in one inertial frame (km, km/s)."""
    if row_a is None or row_b is None:
        return None
    cov = np.zeros((3, 3))
    for r, v, row in ((ra, va, row_a), (rb, vb, row_b)):
        s = np.array([row[f"radial_{level}_km"], row[f"intrack_{level}_km"], row[f"crosstrack_{level}_km"]])
        b = _ric_basis(np.asarray(r, float), np.asarray(v, float))
        cov += b @ np.diag(s ** 2) @ b.T
    m = np.asarray(miss_vec, float)
    vrel = np.asarray(vb, float) - np.asarray(va, float)
    d = float(np.linalg.norm(m))
    u = vrel / np.linalg.norm(vrel)
    e1 = m - (m @ u) * u                      # the miss direction in the plane (m is at right angles to vrel at TCA)
    if np.linalg.norm(e1) < 1e-12:            # a dead-centre pass: any in-plane direction
        e1 = np.cross(u, [1.0, 0.0, 0.0]) if abs(u[0]) < 0.9 else np.cross(u, [0.0, 1.0, 0.0])
    e1 = e1 / np.linalg.norm(e1)
    e2 = np.cross(u, e1)
    p = np.column_stack([e1, e2])
    c2 = p.T @ cov @ p
    c2 = (c2 + c2.T) / 2
    centre = np.array([float(m @ e1), float(m @ e2)])
    w, q = np.linalg.eigh(c2)
    w = np.clip(w, 0.0, None)
    axes = q * np.sqrt(w)[None, :]            # columns: the ellipse's two semi-axes
    if w[0] <= 1e-12 * max(w[1], 1e-300):     # flat: a segment along the long axis
        a = axes[:, 1]
        aa = float(a @ a)
        t = 0.0 if aa == 0 else max(-1.0, min(1.0, -float(centre @ a) / aa))
        near = float(np.linalg.norm(centre + t * a))
        far = max(float(np.linalg.norm(centre + a)), float(np.linalg.norm(centre - a)))
        return near, far
    if float(centre @ np.linalg.solve(c2, centre)) <= 1.0:
        near = 0.0
    else:
        near = _extreme(centre, axes, min)
    return near, _extreme(centre, axes, max)


def _extreme(centre, axes, pick):
    """Nearest (pick=min) or farthest (pick=max) distance from the origin to the ellipse's edge: sampled every half
    degree, then the best sample refined by golden-section search (to well under a metre)."""
    dist = lambda t: float(np.linalg.norm(centre + axes @ np.array([math.cos(t), math.sin(t)])))  # noqa: E731
    th = np.linspace(0.0, 2 * math.pi, 721)[:-1]
    vals = np.linalg.norm(centre[None, :] + (axes @ np.vstack([np.cos(th), np.sin(th)])).T, axis=1)
    k = int(np.argmin(vals) if pick is min else np.argmax(vals))
    lo, hi = th[k] - math.pi / 360, th[k] + math.pi / 360
    sign = 1.0 if pick is min else -1.0
    g = (math.sqrt(5) - 1) / 2
    for _ in range(40):
        x1, x2 = hi - g * (hi - lo), lo + g * (hi - lo)
        if sign * dist(x1) <= sign * dist(x2):
            hi = x2
        else:
            lo = x1
    return pick(dist((lo + hi) / 2), float(vals[k]))
