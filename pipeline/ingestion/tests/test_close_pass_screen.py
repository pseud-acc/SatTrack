"""The close-pass screen as a pipeline step (scripts/screen_close_passes.py, D-097): the screen checked against brute
force, the parallel slices against one serial screen, the stored screen's round trip and contract, and the stage's
fail-closed behaviour (any failure or a blown time budget keeps the last good stored screen).

Expected results come from independent code: every pair of the sample's low-orbit objects run through the sgp4 library
directly (its own OMM reader) every second, never through the script's grid or refinement.
"""
from __future__ import annotations

import gzip
import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import numpy as np
import pytest
from jsonschema import Draft202012Validator
from sgp4 import omm
from sgp4.api import Satrec, SatrecArray, jday

PIPELINE = Path(__file__).resolve().parents[2]
REPO = PIPELINE.parent
SAMPLE = REPO / "tests" / "app_data" / "objects.json.gz"
CONTRACT = REPO / "app" / "contracts" / "close_passes.schema.json"
sys.path.insert(0, str(PIPELINE / "ingestion"))
sys.path.insert(0, str(PIPELINE / "scripts"))

# Loaded under its own name: the parallel screen's worker processes import it by that name.
_spec = importlib.util.spec_from_file_location("screen_close_passes", PIPELINE / "scripts" / "screen_close_passes.py")
screen_mod = importlib.util.module_from_spec(_spec)
sys.modules["screen_close_passes"] = screen_mod
_spec.loader.exec_module(screen_mod)

THRESHOLD = 60.0        # km: wide, so the small sample has passes to compare
HOURS = 2.0
QUIET = {"log": lambda *_: None}


@pytest.fixture(scope="module")
def sample():
    recs = json.loads(gzip.decompress(SAMPLE.read_bytes()))["records"]
    start = max(datetime.fromisoformat(r["epoch"]).replace(tzinfo=timezone.utc) for r in recs) + timedelta(hours=1)
    return recs, start.replace(minute=0, second=0, microsecond=0)


@pytest.fixture(scope="module")
def serial(sample):
    recs, start = sample
    return screen_mod.screen(recs, start, HOURS, threshold_km=THRESHOLD, scope="all", **QUIET)


def _omm_satrec(r):
    """A Satrec built by python-sgp4's own OMM reader, from the record's fields as strings."""
    s = Satrec()
    omm.initialize(s, {"EPOCH": r["epoch"] if "." in r["epoch"] else r["epoch"] + ".000000",
                       "NORAD_CAT_ID": str(r["satcat_id"]), "MEAN_MOTION": str(r["mean_motion"]),
                       "ECCENTRICITY": str(r["eccentricity"]), "INCLINATION": str(r["inclination"]),
                       "RA_OF_ASC_NODE": str(r["ra_of_asc_node"]), "ARG_OF_PERICENTER": str(r["arg_of_pericenter"]),
                       "MEAN_ANOMALY": str(r["mean_anomaly"]), "BSTAR": str(r["bstar"]),
                       "MEAN_MOTION_DOT": str(r["mean_motion_dot"]), "MEAN_MOTION_DDOT": str(r["mean_motion_ddot"]),
                       "CLASSIFICATION_TYPE": "U", "OBJECT_ID": "2000-001A", "EPHEMERIS_TYPE": "0",
                       "ELEMENT_SET_NO": "999", "REV_AT_EPOCH": "0"})
    return s


def _brute(recs, start, hours, threshold):
    """Every pass by brute force: positions every second, each pair's local distance minima refined by sampling every
    millisecond either side. Scope 'all' (any two objects, never two of one constellation), as the pipeline screens."""
    keep = []
    for r in recs:
        per, _ = screen_mod.perigee_apogee(r)
        age = (start - datetime.fromisoformat(r["epoch"]).replace(tzinfo=timezone.utc)).total_seconds() / 86400
        if per < 2000 and age <= screen_mod.MAX_SET_AGE_DAYS:
            keep.append(r)
    sats = [_omm_satrec(r) for r in keep]
    jd0, fr0 = jday(start.year, start.month, start.day, start.hour, start.minute, start.second)
    ts = np.arange(0, hours * 3600 + 1, 1.0)
    e, r, _ = SatrecArray(sats).sgp4(np.full(ts.shape, jd0), fr0 + ts / 86400)
    found = set()
    for i in range(len(keep)):
        d = np.linalg.norm(r[i + 1:] - r[i][None], axis=2)
        d[(e[i + 1:] != 0) | (e[i][None] != 0)] = np.inf
        for jj, k in zip(*np.nonzero((d[:, 1:-1] <= d[:, :-2]) & (d[:, 1:-1] <= d[:, 2:]) & (d[:, 1:-1] < threshold * 1.2))):
            j, k = i + 1 + jj, k + 1
            fine = ts[k] + np.arange(-1.0, 1.0, 0.001)
            _, ra, va = sats[i].sgp4_array(np.full(fine.shape, jd0), fr0 + fine / 86400)
            _, rb, vb = sats[j].sgp4_array(np.full(fine.shape, jd0), fr0 + fine / 86400)
            dd = np.linalg.norm(rb - ra, axis=1)
            m = int(np.argmin(dd))
            vrel = float(np.linalg.norm(vb[m] - va[m]))
            ca, cb = keep[i].get("satellite_constellation_name"), keep[j].get("satellite_constellation_name")
            if dd[m] < threshold and vrel >= screen_mod.MIN_RELATIVE_SPEED and 0 <= fine[m] < hours * 3600 \
                    and not (ca and ca == cb):
                a, b = sorted((keep[i]["satcat_id"], keep[j]["satcat_id"]))
                found.add((a, b, round(float(fine[m]), 3), float(dd[m])))
    return found


def _key(p, start):
    t = (datetime.fromisoformat(p["closest_utc"].replace("Z", "+00:00")) - start).total_seconds()
    a, b = sorted((p["a"]["satcat_id"], p["b"]["satcat_id"]))
    return a, b, t, p["miss_km"]


def test_the_screen_finds_every_pass_brute_force_finds(sample, serial):
    recs, start = sample
    got = [_key(p, start) for p in serial[0]]
    want = _brute(recs, start, HOURS, THRESHOLD)
    assert want, "the sample should have passes inside the wide threshold"
    for a, b, t, miss in want:
        near = [g for g in got if g[0] == a and g[1] == b and abs(g[2] - t) < 1.5]
        assert near, f"missed {a}-{b} at +{t}s, {miss:.3f} km"
        assert abs(near[0][3] - miss) < 0.005, (a, b, near[0], t, miss)
    assert len(got) == len(want)


def test_parallel_slices_give_the_serial_screen(sample, serial):
    recs, start = sample
    got = screen_mod.screen_parallel(recs, start, HOURS, workers=4, threshold_km=THRESHOLD, scope="all", **QUIET)
    assert got == serial


def test_a_pass_on_a_slice_boundary_is_kept_once(sample, serial):
    """Slices whose boundary falls one second after a known pass: the pass is found by both neighbours (each looks one
    step past its end) and kept by exactly one."""
    recs, start = sample
    p = serial[0][0]
    when = datetime.fromisoformat(p["closest_utc"].replace("Z", "+00:00"))
    s2 = when - timedelta(minutes=30) + timedelta(seconds=1)     # two 30-minute slices: the boundary at when + 1 s
    got, _ = screen_mod.screen_parallel(recs, s2, 1.0, workers=2, threshold_km=THRESHOLD, scope="all", **QUIET)
    same = [q for q in got if (q["a"]["satcat_id"], q["b"]["satcat_id"]) == (p["a"]["satcat_id"], p["b"]["satcat_id"])
            and abs((datetime.fromisoformat(q["closest_utc"].replace("Z", "+00:00")) - when).total_seconds()) < 1]
    assert len(same) == 1
    assert abs(same[0]["miss_km"] - p["miss_km"]) < 1e-4


def test_element_set_ages_are_judged_at_the_window_start_in_every_slice(sample):
    """An object whose set turns MAX_SET_AGE_DAYS old during the window is screened in every slice or none: the same
    object count as one serial screen."""
    recs, start = sample
    newest = max(datetime.fromisoformat(r["epoch"]).replace(tzinfo=timezone.utc) for r in recs)
    s = newest + timedelta(days=screen_mod.MAX_SET_AGE_DAYS) - timedelta(hours=1)   # newest sets age out mid-window
    serial = screen_mod.screen(recs, s, 2.0, threshold_km=THRESHOLD, scope="all", **QUIET)
    par = screen_mod.screen_parallel(recs, s, 2.0, workers=2, threshold_km=THRESHOLD, scope="all", **QUIET)
    assert par == serial


def test_the_budget_stops_the_workers_and_raises(sample):
    recs, start = sample
    with pytest.raises(TimeoutError):
        screen_mod.screen_parallel(recs, start, 24.0, workers=2, threshold_km=THRESHOLD, scope="all", budget_s=0.5,
                                   **QUIET)


# ---- the stored screen -------------------------------------------------------------------------------------------

def _run(start, passes, **kw):
    run = {"run_id": "run_test", "screened_at": start, "window_start": start, "window_hours": HOURS,
           "threshold_km": THRESHOLD, "step_s": screen_mod.STEP_S, "min_relative_speed_km_s": screen_mod.MIN_RELATIVE_SPEED,
           "objects_screened": 140, "scope": "all", "element_source": "spacetrack_gp", "pass_count": len(passes),
           "workers": 4, "duration_s": 1.0}
    run.update(kw)
    return run


def test_the_stored_screen_round_trips_and_meets_the_contract(tmp_path, sample, serial):
    recs, start = sample
    passes = serial[0]
    with duckdb.connect(str(tmp_path / "w.duckdb")) as con:
        screen_mod.store(con, passes, _run(start, passes))
        doc = screen_mod.stored_document(con, "2026-12-16T00:00:00+00:00")
    # every published record is labelled a prediction (D-111); otherwise exactly what was stored
    assert {r.pop("record_kind") for r in doc["records"]} == {"prediction"}
    assert doc["records"] == passes
    assert "element_pull_utc" not in doc   # no pull time recorded for this run: the optional field is left out
    assert (doc["count"], doc["scope"], doc["element_source"], doc["window_hours"], doc["threshold_km"]) == \
        (len(passes), "all", "spacetrack_gp", HOURS, THRESHOLD)
    assert doc["window_start"] == start.strftime("%Y-%m-%dT%H:%M:%SZ") and doc["run_id"] == "run_test"
    schema = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert not list(Draft202012Validator(schema).iter_errors(doc))


def test_no_stored_screen_gives_none_and_disagreeing_tables_are_refused(tmp_path, sample, serial):
    recs, start = sample
    with duckdb.connect(str(tmp_path / "w.duckdb")) as con:
        assert screen_mod.stored_document(con, "g") is None
        screen_mod.store(con, serial[0], _run(start, serial[0]))
        con.execute("delete from screen.close_pass where closest_utc = (select min(closest_utc) from screen.close_pass)")
        with pytest.raises(LookupError, match="the run recorded"):
            screen_mod.stored_document(con, "g")


def test_an_empty_screen_is_stored_and_published_with_no_records(tmp_path, sample):
    recs, start = sample
    with duckdb.connect(str(tmp_path / "w.duckdb")) as con:
        screen_mod.store(con, [], _run(start, []))
        doc = screen_mod.stored_document(con, "g")
    assert doc["records"] == [] and doc["count"] == 0


# ---- the stage: fail closed --------------------------------------------------------------------------------------

@pytest.fixture
def warehouse(tmp_path, sample, serial, monkeypatch):
    """A warehouse holding a previous run's stored screen; the stage reads the sample's records."""
    recs, start = sample
    db = tmp_path / "build.duckdb"
    with duckdb.connect(str(db)) as con:
        screen_mod.store(con, serial[0][:3], _run(start, serial[0][:3], run_id="run_previous"))
    monkeypatch.setattr(screen_mod, "records_from_db", lambda con, export_mod: recs)
    return db, start


def _stored(db):
    with duckdb.connect(str(db), read_only=True) as con:
        return (con.execute("select run_id, pass_count from screen.close_pass_run").fetchall(),
                con.execute("select count(*) from screen.close_pass").fetchone()[0])


def test_the_stage_replaces_the_stored_screen(warehouse, serial):
    db, start = warehouse
    stage = screen_mod.run_stage(db, "run_new", now=start, hours=HOURS, workers=2,
                                 screen_fn=lambda *a, **k: (serial[0], 140), **QUIET)
    assert stage["status"] == "ok" and stage["passes"] == len(serial[0])
    assert _stored(db) == ([("run_new", len(serial[0]))], len(serial[0]))


def test_a_failing_screen_keeps_the_last_good_one(warehouse):
    db, start = warehouse

    def boom(*a, **k):
        raise RuntimeError("SGP4 blew up")
    stage = screen_mod.run_stage(db, "run_new", now=start, hours=HOURS, screen_fn=boom, **QUIET)
    assert stage["status"] == "warn" and "SGP4 blew up" in stage["reason"]
    assert _stored(db) == ([("run_previous", 3)], 3)


def test_a_screen_past_its_budget_keeps_the_last_good_one(warehouse):
    db, start = warehouse
    stage = screen_mod.run_stage(db, "run_new", now=start, hours=24.0, workers=2, budget_s=0.5, **QUIET)
    assert stage["status"] == "warn" and stage["reason"].startswith("TimeoutError")
    assert _stored(db) == ([("run_previous", 3)], 3)


def test_a_store_that_fails_half_way_keeps_the_last_good_one(warehouse, monkeypatch, serial):
    db, start = warehouse
    real = screen_mod.store

    def store_then_fail(con, passes, run):
        return real(con, passes, {**run, "pass_count": "not a number"})   # the run row's insert fails
    monkeypatch.setattr(screen_mod, "store", store_then_fail)
    stage = screen_mod.run_stage(db, "run_new", now=start, hours=HOURS, screen_fn=lambda *a, **k: (serial[0], 140),
                                 **QUIET)
    assert stage["status"] == "warn"
    assert _stored(db) == ([("run_previous", 3)], 3)


def test_the_stage_reads_the_objects_analysis(tmp_path):
    """Without the records stub: the records come from the export's objects analysis on the build DB's marts."""
    import test_export_app_csvs as tx
    db = tx.build_db(tmp_path / "wh.duckdb", *tx.ISS, None, (), tx.GROUPINGS)
    seen = {}

    def capture(records, start, hours, **k):
        seen["ids"] = sorted(r["satcat_id"] for r in records)
        seen["fields"] = set(records[0])
        return [], len(records)
    stage = screen_mod.run_stage(db, "run_x", now=datetime(2026, 11, 18, 4, tzinfo=timezone.utc), screen_fn=capture,
                                 **QUIET)
    assert stage["status"] == "ok", stage
    assert seen["ids"] == sorted(r["satcat_id"] for r in tx.ISS[1])
    assert {"epoch", "mean_motion", "bstar", "object_type", "operational_status", "satellite_constellation_name"} <= seen["fields"]


def test_run_pipeline_stage_warns_when_the_script_crashes(monkeypatch):
    # run_pipeline imports the HTTP extractors, which need `requests`, not installed in the tests' environment (as in
    # test_drop_orphans.py)
    import types
    sys.modules.setdefault("requests", types.ModuleType("requests"))
    sys.path.insert(0, str(PIPELINE))
    import run_pipeline as rp
    monkeypatch.setattr(rp.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "Traceback ..."))
    stage = rp.screen_close_passes("run_x")
    assert stage["stage"] == "screen:close_passes" and stage["status"] == "warn" and stage["reason"].startswith("exit 1")

    def slow(*a, **k):
        raise subprocess.TimeoutExpired(a, 1)
    monkeypatch.setattr(rp.subprocess, "run", slow)
    assert rp.screen_close_passes("run_x")["reason"].startswith("timed out")


def test_the_stage_command_screens_and_stores_end_to_end(tmp_path):
    """The command run_pipeline.py runs, as a separate process with real worker processes, on a fixture warehouse."""
    import test_export_app_csvs as tx
    db = tx.build_db(tmp_path / "wh.duckdb", *tx.ISS, None, (), tx.GROUPINGS)
    proc = subprocess.run([sys.executable, str(PIPELINE / "scripts" / "screen_close_passes.py"), "--stage", "--db",
                           str(db), "--run-id", "run_cli", "--hours", "0.2", "--workers", "2"],
                          capture_output=True, text=True, timeout=300)
    stage = json.loads(proc.stdout.strip().splitlines()[-1])
    assert proc.returncode == 0 and stage["status"] == "ok", (stage, proc.stderr[-500:])
    assert stage["workers"] == 2 and stage["window_hours"] == 0.2
    with duckdb.connect(str(db), read_only=True) as con:
        assert con.execute("select run_id, window_hours, scope, element_source from screen.close_pass_run").fetchall() == \
            [("run_cli", 0.2, "all", "spacetrack_gp")]
