"""The prediction-error test bench and the per-pass distance range (D-099): scripts/analysis/prediction_error.py and
scripts/close_pass_error.py, and their use in scripts/screen_close_passes.py.

Expected values come from independent code: the sgp4 library's own OMM reader and plain numpy for positions, and
geometry worked out by hand for the encounter-plane ranges, never the scripts' own helpers.
"""
from __future__ import annotations

import csv
import gzip
import importlib.util
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import numpy as np
import pytest
from jsonschema import Draft202012Validator
from sgp4 import omm
from sgp4.api import Satrec, jday

PIPELINE = Path(__file__).resolve().parents[2]
REPO = PIPELINE.parent
SAMPLE = REPO / "tests" / "app_data" / "objects.json.gz"
CONTRACT = REPO / "app" / "contracts" / "close_passes.schema.json"
TABLE = PIPELINE / "reference" / "prediction_error.csv"
sys.path.insert(0, str(PIPELINE / "scripts"))
sys.path.insert(0, str(PIPELINE / "scripts" / "analysis"))

import close_pass_error as cpe  # noqa: E402

_spec = importlib.util.spec_from_file_location("prediction_error", PIPELINE / "scripts" / "analysis" / "prediction_error.py")
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)
_spec2 = importlib.util.spec_from_file_location("screen_close_passes", PIPELINE / "scripts" / "screen_close_passes.py")
screen_mod = sys.modules.get("screen_close_passes")
if screen_mod is None:
    screen_mod = importlib.util.module_from_spec(_spec2)
    sys.modules["screen_close_passes"] = screen_mod
    _spec2.loader.exec_module(screen_mod)

ISS = {"NORAD_CAT_ID": 25544, "EPOCH": datetime(2025, 3, 1, 12, 0, 0), "MEAN_MOTION": 15.50103472,
       "ECCENTRICITY": 0.0006703, "INCLINATION": 51.6416, "RA_OF_ASC_NODE": 247.4627, "ARG_OF_PERICENTER": 130.536,
       "MEAN_ANOMALY": 325.0288, "BSTAR": -1.1606e-05, "MEAN_MOTION_DOT": -2.182e-05, "MEAN_MOTION_DDOT": 0.0}


def _sgp4_omm(row):
    """A Satrec from python-sgp4's own OMM reader (independent of the bench's satrec())."""
    s = Satrec()
    omm.initialize(s, {"EPOCH": row["EPOCH"].strftime("%Y-%m-%dT%H:%M:%S.%f"), "NORAD_CAT_ID": str(row["NORAD_CAT_ID"]),
                       "MEAN_MOTION": str(row["MEAN_MOTION"]), "ECCENTRICITY": str(row["ECCENTRICITY"]),
                       "INCLINATION": str(row["INCLINATION"]), "RA_OF_ASC_NODE": str(row["RA_OF_ASC_NODE"]),
                       "ARG_OF_PERICENTER": str(row["ARG_OF_PERICENTER"]), "MEAN_ANOMALY": str(row["MEAN_ANOMALY"]),
                       "BSTAR": str(row["BSTAR"]), "MEAN_MOTION_DOT": str(row["MEAN_MOTION_DOT"]),
                       "MEAN_MOTION_DDOT": str(row["MEAN_MOTION_DDOT"]), "CLASSIFICATION_TYPE": "U",
                       "OBJECT_ID": "1998-067A", "EPHEMERIS_TYPE": "0", "ELEMENT_SET_NO": "999", "REV_AT_EPOCH": "0"})
    return s


def _pos(sat, t):
    jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6)
    e, r, v = sat.sgp4(jd, fr)
    assert e == 0
    return np.array(r), np.array(v)


# ---- the classification and buckets -------------------------------------------------------------------------------

def test_buckets_bands_and_classes():
    assert [cpe.age_bucket(h) for h in (0, 5.9, 6, 30, 263.9)] == ["0_6", "0_6", "6_12", "24_48", "120_264"]
    assert cpe.age_bucket(264) is None and cpe.age_bucket(None) is None
    assert cpe.height_band(400, 420) == "lt450" and cpe.height_band(540, 560) == "450_650"
    assert cpe.height_band(700, 900) == "650_1000" and cpe.height_band(1100, 1300) == "1000_2000"
    assert cpe.height_band(300, 35000) == "eccentric" and cpe.height_band(20000, 20200) is None
    assert cpe.object_class("PAYLOAD", "Active", "Starlink") == "starlink"
    assert cpe.object_class("PAYLOAD", "Active", "OneWeb") == "payload_active"
    assert cpe.object_class("PAYLOAD", "Inactive", None) == "payload_inactive"
    assert cpe.object_class("ROCKET BODY", "Inactive", None) == "rocket_body"
    assert cpe.object_class("DEBRIS", None, None) == "debris" and cpe.object_class("UNKNOWN", None, None) == "unknown"


# Written out by hand (D-119), not from the module's edges: signed age (moment minus the set's epoch) -> bucket.
SIGNED_AGES = [(0.0, "0_6"), (1e-9, "0_6"), (-1e-9, "after_0_6"), (-0.5, "after_0_6"), (-5.999, "after_0_6"),
               (-6.0, "after_6_12"), (-11.9, "after_6_12"), (-12.0, "after_12_24"), (-18.0, "after_12_24"),
               (-24.0, "after_24_48"), (-47.99, "after_24_48"), (-48.0, "after_48_72"), (-71.99, "after_48_72"),
               (-72.0, None), (-500.0, None), (263.99, "120_264"), (264.0, None)]


@pytest.mark.parametrize("age_h, bucket", SIGNED_AGES)
def test_signed_ages_pick_the_right_bucket(age_h, bucket):
    assert cpe.age_bucket(age_h) == bucket


@pytest.mark.parametrize("set_after_h, bucket", [(-30.0, "24_48"), (0.0, "0_6"), (3.0, "after_0_6"), (20.0, "after_12_24"),
                                                 (30.0, "after_24_48"), (80.0, None)])
def test_the_screen_takes_the_bucket_from_the_signed_age(set_after_h, bucket):
    """screen_close_passes passes moment minus epoch: a set dated after the pass (a re-screen, D-111 E1) gets a backward
    bucket and, where measured, a figure; a set dated before it the forward bucket, as before."""
    recs = json.loads(gzip.decompress(SAMPLE.read_bytes()))["records"]
    r = next(x for x in recs if x.get("object_type") == "DEBRIS"
             and cpe.height_band(*cpe.perigee_apogee(x["mean_motion"], x["eccentricity"])) == "650_1000")
    epoch = datetime.fromisoformat(r["epoch"].replace("Z", "")).replace(tzinfo=timezone.utc)
    when = epoch - timedelta(hours=set_after_h)
    (cls, band, got), row = screen_mod._obj_error(r, (when - epoch).total_seconds() / 3600.0)
    assert (cls, band, got) == ("debris", "650_1000", bucket)
    assert (row is not None) == (bucket is not None)     # debris at 650-1,000 km is measured in every bucket


# ---- the bench --------------------------------------------------------------------------------------------------

def test_ric_errors_match_sgp4_directly():
    """The bench's error between two element sets equals the sgp4 library's positions differenced with numpy."""
    later = dict(ISS, EPOCH=ISS["EPOCH"] + timedelta(hours=30), MEAN_ANOMALY=(ISS["MEAN_ANOMALY"] + 0.01) % 360)
    t = later["EPOCH"]
    got = bench.ric_errors(bench.satrec(ISS), bench.satrec(later), t)
    r1, _ = _pos(_sgp4_omm(ISS), t)
    r2, v2 = _pos(_sgp4_omm(later), t)
    d = r1 - r2
    assert math.isclose(float(np.linalg.norm(got)), float(np.linalg.norm(d)), rel_tol=1e-9, abs_tol=1e-9)
    radial = float(d @ (r2 / np.linalg.norm(r2)))
    cross = float(d @ (np.cross(r2, v2) / np.linalg.norm(np.cross(r2, v2))))
    assert math.isclose(got[0], radial, abs_tol=1e-9) and math.isclose(got[2], cross, abs_tol=1e-9)


@pytest.fixture()
def tiny_store(tmp_path):
    """A two-object store for 2025: sets every 8 hours over 5 days, with one padded duplicate without a checksum."""
    rows = []
    for k in range(16):
        for norad, dma in ((25544, 0.002), (99001, 0.0)):
            rows.append(dict(ISS, NORAD_CAT_ID=norad, EPOCH=ISS["EPOCH"] + timedelta(hours=8 * k),
                             MEAN_ANOMALY=(ISS["MEAN_ANOMALY"] + 2.0 * k + dma * k * k) % 360, GP_ID=1000 + k,
                             flag_without_checksum=False))
    dup = dict(rows[0], MEAN_ANOMALY=10.0, GP_ID=5, flag_without_checksum=True)   # must lose to the checked set
    rows.append(dup)
    folder = tmp_path / "spacetrack_gp_history" / "year=2025" / "month=03"
    folder.mkdir(parents=True)
    con = duckdb.connect()
    con.execute("create table t (NORAD_CAT_ID integer, EPOCH timestamp, MEAN_MOTION double, ECCENTRICITY double, "
                "INCLINATION double, RA_OF_ASC_NODE double, ARG_OF_PERICENTER double, MEAN_ANOMALY double, "
                "BSTAR double, MEAN_MOTION_DOT double, MEAN_MOTION_DDOT double, GP_ID bigint, "
                "flag_without_checksum boolean)")
    cols = list(ISS) + ["GP_ID", "flag_without_checksum"]
    con.executemany(f"insert into t values ({', '.join('?' * len(cols))})", [[r[c] for c in cols] for r in rows])
    con.execute(f"copy t to '{(folder / 'part.parquet').as_posix()}' (format parquet)")
    return tmp_path, rows


def test_the_bench_reads_the_store_and_measures_what_sgp4_gives(tiny_store):
    store, rows = tiny_store
    src = bench.GpStoreSource(str(store), 2025)
    sets = src.element_sets([25544, 99001])
    assert [len(sets[n]) for n in (25544, 99001)] == [16, 16]
    assert sets[25544][0]["MEAN_ANOMALY"] == pytest.approx(ISS["MEAN_ANOMALY"])   # the checked set won
    got = bench.measure(src, bench.GpStoreReference(), {25544: "payload_active", 99001: "debris"}, 4, log=lambda *_: None)
    # independently: each chosen source set against the first later set in each age bucket, via sgp4 + numpy
    expect = []
    for n in (25544, 99001):
        mine = sorted((r for r in rows if r["NORAD_CAT_ID"] == n and not r["flag_without_checksum"]), key=lambda r: r["EPOCH"])
        idx = sorted({int(round(x)) for x in np.linspace(0, len(mine) - 2, 4)})
        for i in idx:
            seen = set()
            for j in range(i + 1, len(mine)):
                age = (mine[j]["EPOCH"] - mine[i]["EPOCH"]).total_seconds() / 3600
                edges = [0, 6, 12, 24, 48, 72, 120, 264]
                b = next((f"{lo}_{hi}" for lo, hi in zip(edges, edges[1:]) if age < hi), None)
                if b is None or b in seen:
                    continue
                seen.add(b)
                r1, _ = _pos(_sgp4_omm(mine[i]), mine[j]["EPOCH"])
                r2, _ = _pos(_sgp4_omm(mine[j]), mine[j]["EPOCH"])
                expect.append((n, b, float(np.linalg.norm(r1 - r2))))
    assert len(got) == len(expect)
    got_tot = sorted((g[0], g[3], math.sqrt(g[5] ** 2 + g[6] ** 2 + g[7] ** 2)) for g in got)
    exp_tot = sorted((e[0], e[1], e[2]) for e in expect)
    assert [g[:2] for g in got_tot] == [e[:2] for e in exp_tot]
    for g, e in zip(got_tot, exp_tot):   # metres apart over ~1,000 km: the two Satrec readers' epoch rounding only
        assert g[2] == pytest.approx(e[2], rel=1e-7, abs=1e-6)
    assert {g[1] for g in got if g[0] == 99001} == {"debris"}


def test_the_bench_measures_backwards_what_sgp4_gives(tiny_store):
    """Backward (D-119): each chosen source set (an even stride over sets 1..k-1) run back to the nearest EARLIER set in
    each 'hours after' bucket, against that set at its own epoch. Worked out independently with sgp4 + numpy."""
    store, rows = tiny_store
    src = bench.GpStoreSource(str(store), 2025)
    classes = {25544: "payload_active", 99001: "debris"}
    got = bench.measure(src, bench.GpStoreReference(), classes, 4, log=lambda *_: None, directions=("backward",))
    expect = []
    for n in (25544, 99001):
        mine = sorted((r for r in rows if r["NORAD_CAT_ID"] == n and not r["flag_without_checksum"]), key=lambda r: r["EPOCH"])
        idx = sorted({int(round(x)) for x in np.linspace(1, len(mine) - 1, 4)})
        for i in idx:
            seen = set()
            for j in range(i - 1, -1, -1):
                after = (mine[i]["EPOCH"] - mine[j]["EPOCH"]).total_seconds() / 3600
                edges = [0, 6, 12, 24, 48, 72]
                b = next((f"after_{lo}_{hi}" for lo, hi in zip(edges, edges[1:]) if after < hi), None)
                if b is None or b in seen:
                    continue
                seen.add(b)
                r1, _ = _pos(_sgp4_omm(mine[i]), mine[j]["EPOCH"])
                r2, _ = _pos(_sgp4_omm(mine[j]), mine[j]["EPOCH"])
                expect.append((n, b, -after, float(np.linalg.norm(r1 - r2))))
    assert expect and len(got) == len(expect)
    got_tot = sorted((g[0], g[3], round(g[4], 6), math.sqrt(g[5] ** 2 + g[6] ** 2 + g[7] ** 2)) for g in got)
    exp_tot = sorted((e[0], e[1], round(e[2], 6), e[3]) for e in expect)
    assert [g[:3] for g in got_tot] == [e[:3] for e in exp_tot]
    for g, e in zip(got_tot, exp_tot):
        assert g[3] == pytest.approx(e[3], rel=1e-7, abs=1e-6)
    assert all(g[4] < 0 for g in got)
    # sets every 8 h over 5 days: 0-6 h is never reached, 6-12 / 12-24 / 24-48 / 48-72 are
    assert {g[3] for g in got} == {"after_6_12", "after_12_24", "after_24_48", "after_48_72"}


def test_adding_backward_leaves_the_forward_rows_as_they_were(tiny_store):
    store, _ = tiny_store
    src, ref = bench.GpStoreSource(str(store), 2025), bench.GpStoreReference()
    classes = {25544: "payload_active", 99001: "debris"}
    fwd = bench.measure(src, ref, classes, 6, log=lambda *_: None)
    both = bench.measure(src, ref, classes, 6, log=lambda *_: None, directions=bench.DIRECTIONS)
    assert [r for r in both if r[4] >= 0] == fwd
    a, b = bench.summarise(fwd), bench.summarise(both)
    assert [r for r in b if r["age_bucket"] in cpe.FORWARD_BUCKETS] == a


def test_keep_forward_copies_method_1_numbers_and_refuses_another_table(tmp_path):
    cols = ["object_class", "height_band", "age_bucket", "n_pairs", "n_objects", "total_p50_km"]
    v1 = "m1-s-vs-r-2025-o5-s4"
    old = tmp_path / "m1.csv"
    with open(old, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["table_version"] + cols)
        w.writerow([v1, "debris", "lt450", "0_6", "60", "9", "0.0151"])
    measured = [{"object_class": "debris", "height_band": "lt450", "age_bucket": "0_6", "n_pairs": 99, "n_objects": 9,
                 "total_p50_km": 7.0},
                {"object_class": "debris", "height_band": "lt450", "age_bucket": "after_6_12", "n_pairs": 70,
                 "n_objects": 8, "total_p50_km": 0.5}]
    got = bench.keep_forward(str(old), measured, "s", "r", 2025, 5, 4)
    assert got[0]["total_p50_km"] == "0.0151" and got[0]["n_pairs"] == "60"   # method 1's text, not re-measured
    assert got[1]["age_bucket"] == "after_6_12" and got[1]["total_p50_km"] == 0.5
    with pytest.raises(SystemExit):
        bench.keep_forward(str(old), measured, "s", "r", 2025, 250, 60)       # another sample: refused


def test_the_bench_is_deterministic_and_its_table_is_well_formed(tiny_store, tmp_path):
    store, _ = tiny_store
    src, ref = bench.GpStoreSource(str(store), 2025), bench.GpStoreReference()
    classes = {25544: "payload_active", 99001: "debris"}
    a = bench.summarise(bench.measure(src, ref, classes, 6, log=lambda *_: None))
    b = bench.summarise(bench.measure(src, ref, classes, 6, log=lambda *_: None))
    assert a == b
    out = tmp_path / "t.csv"
    bench.write_table(str(out), a, {"table_version": "test", "method_version": 1, "source": "s", "reference": "r",
                                    "year": 2025})
    rows = list(csv.DictReader(open(out, encoding="utf-8")))
    assert rows and all(float(r["total_p50_km"]) <= float(r["total_p68_km"]) <= float(r["total_p95_km"]) for r in rows)


def test_sampling_is_a_fixed_hash_draw():
    recs = json.loads(gzip.decompress(SAMPLE.read_bytes()))["records"]
    assert bench.sample_objects(recs, 3) == bench.sample_objects(list(reversed(recs)), 3)


# ---- the committed table ------------------------------------------------------------------------------------------

# The method-1 table's forward numbers (D-099, 17 Dec 2026): sha256 of its columns from object_class on (header
# included, LF line ends), as `git show 0e6738a:pipeline/reference/prediction_error.csv | cut -d, -f6- | sha256sum`. D-119 keeps them as they were, so the live
# forward screen's ranges do not move.
M1_FORWARD_SHA256 = "625cf2ef4e36ec95dcfb5b774bf1f1a4fec25fd55ce5da909d144d370a703696"
TABLE_VERSION = "m2-spacetrack_gp-vs-spacetrack_gp_at_epoch-2025-o250-s60"


def test_the_committed_tables_forward_rows_are_method_1s_unchanged():
    import hashlib
    lines = TABLE.read_text(encoding="utf-8").splitlines()     # line ends as checked out do not matter
    i = lines[0].split(",").index("object_class")
    kept = [lines[0]] + [ln for ln in lines[1:] if not ln.split(",")[i + 2].startswith("after_")]
    text = "".join(",".join(ln.split(",")[i:]) + "\n" for ln in kept)
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == M1_FORWARD_SHA256


def test_the_committed_table_names_its_version_and_has_backward_cells():
    rows = list(csv.DictReader(open(TABLE, encoding="utf-8")))
    assert {r["table_version"] for r in rows} == {TABLE_VERSION}
    assert {r["method_version"] for r in rows} == {"2"}
    assert TABLE_VERSION == bench.table_version(2, "spacetrack_gp", "spacetrack_gp_at_epoch", 2025, 250, 60)
    cells, version = cpe.load_table(str(TABLE))
    assert version == TABLE_VERSION
    back = {k for k in cells if k[2].startswith("after_")}
    assert {k[2] for k in back} == {"after_0_6", "after_6_12", "after_12_24", "after_24_48", "after_48_72"}
    # every class measured forwards in a band is measured backwards there too
    assert {k[:2] for k in back} == {k[:2] for k in cells if not k[2].startswith("after_")}


def test_the_committed_table_is_well_formed():
    rows = list(csv.DictReader(open(TABLE, encoding="utf-8")))
    assert len({r["table_version"] for r in rows}) == 1
    keys = [(r["object_class"], r["height_band"], r["age_bucket"]) for r in rows]
    assert len(keys) == len(set(keys))
    for r in rows:
        assert r["age_bucket"] in {"0_6", "6_12", "12_24", "24_48", "48_72", "72_120", "120_264", "after_0_6",
                                   "after_6_12", "after_12_24", "after_24_48", "after_48_72"}
        for axis in ("total", "radial", "intrack", "crosstrack"):
            assert 0 <= float(r[f"{axis}_p50_km"]) <= float(r[f"{axis}_p68_km"]) <= float(r[f"{axis}_p95_km"])
    cells, version = cpe.load_table(str(TABLE))
    assert version == rows[0]["table_version"] and cells


# ---- the encounter-plane range, against geometry worked out by hand ------------------------------------------------

def _row(radial=0.0, intrack=0.0, cross=0.0):
    return {f"{ax}_{lv}_km": val for ax, val in (("radial", radial), ("intrack", intrack), ("crosstrack", cross))
            for lv in cpe.LEVELS}


def test_head_on_in_track_error_only_moves_the_moment_not_the_distance():
    """Two objects head-on: their in-track errors lie along the relative velocity, so the distance range is the miss."""
    r = 7000.0
    ra, va = np.array([r, 0, 0.0]), np.array([0, 7.5, 0.0])
    rb, vb = np.array([r, 0, 0.5]), np.array([0, -7.5, 0.0])
    near, far = cpe.distance_range(rb - ra, ra, va, rb, vb, _row(intrack=5.0), _row(intrack=5.0), "p68")
    assert near == pytest.approx(0.5, abs=1e-6) and far == pytest.approx(0.5, abs=1e-6)


def test_crossing_at_right_angles_turns_half_the_in_track_error_into_the_plane():
    """A along x, B along y, miss along z: A's in-track error s lies at 45 degrees to the relative velocity, so on the
    encounter plane it is a segment of half-length s/sqrt(2) at right angles to the miss: nearest = d, farthest =
    sqrt(d^2 + s^2/2)."""
    d, s = 0.4, 3.0
    ra = np.array([0.0, 0, 7000.0])
    va = np.array([7.5, 0, 0.0])          # radial is +z, in-track is +x, cross-track is -y
    rb, vb = ra + np.array([0, 0, d]), np.array([0, 7.5, 0.0])
    near, far = cpe.distance_range(rb - ra, ra, va, rb, vb, _row(intrack=s), _row(), "p68")
    assert near == pytest.approx(d, abs=1e-4) and far == pytest.approx(math.sqrt(d * d + s * s / 2), rel=1e-4)


def test_radial_error_along_the_miss_shrinks_and_widens_the_distance():
    ra, va = np.array([7000.0, 0, 0]), np.array([0, 7.5, 0.0])
    rb, vb = np.array([7000.8, 0, 0]), np.array([0, 0, 7.5])
    near, far = cpe.distance_range(rb - ra, ra, va, rb, vb, _row(radial=0.3), _row(), "p68")
    assert near == pytest.approx(0.5, abs=1e-4) and far == pytest.approx(1.1, abs=1e-4)
    near, far = cpe.distance_range(rb - ra, ra, va, rb, vb, _row(radial=2.0), _row(), "p68")
    assert near == 0.0 and far == pytest.approx(2.8, abs=1e-4)


def test_an_unmeasured_object_gives_no_range():
    ra, va = np.array([7000.0, 0, 0]), np.array([0, 7.5, 0.0])
    assert cpe.distance_range([0, 0, 1.0], ra, va, ra + [0, 0, 1.0], [0, 0, 7.5], None, _row(), "p68") is None


# ---- in the screen ------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def screened():
    recs = json.loads(gzip.decompress(SAMPLE.read_bytes()))["records"]
    start = max(datetime.fromisoformat(r["epoch"]).replace(tzinfo=timezone.utc) for r in recs) + timedelta(hours=1)
    start = start.replace(minute=0, second=0, microsecond=0)
    passes, n = screen_mod.screen(recs, start, 2.0, threshold_km=60.0, scope="all", log=lambda *_: None)
    return passes, n, start


def test_the_screen_writes_ranges_that_meet_the_contract(screened):
    passes, n, start = screened
    assert passes
    doc = screen_mod.document(passes, n, start, 2.0, "r", "2026-12-17T00:00:00+00:00", "all")
    assert doc["error_table"] == cpe.load_table()[1]
    Draft202012Validator(json.loads(CONTRACT.read_text(encoding="utf-8"))).validate(doc)
    measured = [p for p in passes if p["distance_min_p68_km"] is not None]
    assert measured
    for p in measured:
        assert 0 <= p["distance_min_p95_km"] <= p["distance_min_p68_km"] <= p["miss_km"] + 1e-6
        assert p["miss_km"] - 1e-6 <= p["distance_max_p68_km"] <= p["distance_max_p95_km"]
        for side in ("a", "b"):
            assert p[side]["error_p50_km"] is not None and p[side]["error_age_bucket"] is not None


def test_without_the_table_every_object_is_not_measured(screened, monkeypatch):
    """A missing table degrades gracefully: the screen still runs, with no ranges and no per-object errors."""
    passes, n, start = screened
    monkeypatch.setattr(screen_mod, "_ERROR_TABLE", ({}, None))
    recs = json.loads(gzip.decompress(SAMPLE.read_bytes()))["records"]
    got, _ = screen_mod.screen(recs, start, 2.0, threshold_km=60.0, scope="all", log=lambda *_: None)
    assert len(got) == len(passes)
    assert all(p["distance_min_p68_km"] is None and p["a"]["error_p50_km"] is None for p in got)
    doc = screen_mod.document(got, n, start, 2.0, "r", "2026-12-17T00:00:00+00:00", "all")
    assert doc["error_table"] is None
    Draft202012Validator(json.loads(CONTRACT.read_text(encoding="utf-8"))).validate(doc)
    assert cpe.load_table("does/not/exist.csv") == ({}, None)


def test_a_screen_stored_before_the_ranges_is_still_published(tmp_path, screened):
    """The last good screen may be one stored before D-099 (no range columns, no error-table column): it is read and
    published as it is, and meets the contract."""
    passes, n, start = screened
    db = str(tmp_path / "w.duckdb")
    con = duckdb.connect(db)
    run = {"run_id": "old", "screened_at": start, "window_start": start, "window_hours": 2.0, "threshold_km": 60.0,
           "step_s": 5.0, "min_relative_speed_km_s": 1.0, "objects_screened": n, "scope": "all",
           "element_source": "spacetrack_gp", "pass_count": len(passes), "workers": 1, "duration_s": 1.0,
           "error_table_version": None}
    screen_mod.store(con, passes, run)
    # turn it into a pre-D-099 store: drop the new columns
    for c in screen_mod.DISTANCE_RANGE_FIELDS:
        con.execute(f"alter table screen.close_pass drop column {c}")
    con.execute("alter table screen.close_pass_run drop column error_table_version")
    con.execute("alter table screen.close_pass alter a type STRUCT(satcat_id INTEGER)")   # a minimal old object
    con.execute("alter table screen.close_pass alter b type STRUCT(satcat_id INTEGER)")
    doc = screen_mod.stored_document(con, "2026-12-17T00:00:00+00:00")
    con.close()
    assert doc["count"] == len(passes) and doc["error_table"] is None
    assert all("distance_min_p68_km" not in r for r in doc["records"])
