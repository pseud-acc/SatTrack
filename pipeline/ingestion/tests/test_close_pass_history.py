"""Close-pass history (D-111, scripts/close_pass_history.py and the forward screen's prediction append).

Checked: the window plan (O3: lag, catch-up to 48 h in 24 h sub-windows, gaps, the two-budget-failures rule), the
element choice (E1, ties), the shown prediction and the pairing rule (600 s, one to one, nearest first, ties the
smaller distance), the re-screen stage on the committed sample end to end (re-screened passes against brute force with
the independently chosen sets, re-checks, why a pass is not re-screened, the flags), determinism, fail closed (an
error leaves every table as it was; the forward screen is never touched), sub-windows committing on their own, the
day files (open, then frozen and never rewritten) against their contract, and the index never dropping a day.

Expected values come from independent code: literal datetimes for the plans, plain min/max over the written sets for
E1, and python-sgp4's own OMM reader sampled every second (then every millisecond) for distances, never the script's
screen or refinement.
"""
from __future__ import annotations

import gzip
import importlib.util
import hashlib
import json
import random
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import brotli
import duckdb
import numpy as np
import pytest
from jsonschema import Draft202012Validator
from sgp4.api import SatrecArray, jday

PIPELINE = Path(__file__).resolve().parents[2]
REPO = PIPELINE.parent
SAMPLE = REPO / "tests" / "app_data" / "objects.json.gz"
sys.path.insert(0, str(PIPELINE / "ingestion"))
sys.path.insert(0, str(PIPELINE / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

_spec = importlib.util.spec_from_file_location("screen_close_passes", PIPELINE / "scripts" / "screen_close_passes.py")
scp = importlib.util.module_from_spec(_spec)
sys.modules["screen_close_passes"] = scp
_spec.loader.exec_module(scp)
_spec2 = importlib.util.spec_from_file_location("close_pass_history", PIPELINE / "scripts" / "close_pass_history.py")
cph = importlib.util.module_from_spec(_spec2)
sys.modules["close_pass_history"] = cph
_spec2.loader.exec_module(cph)

from test_close_pass_screen import _omm_satrec  # noqa: E402  (python-sgp4's own OMM reader)

UTC = timezone.utc
THRESHOLD = 60.0          # km: wide, so the small sample has passes (the stage's 1 km would find none in 341 objects)
WINDOW_H = 2.0
QUIET = lambda *_: None  # noqa: E731


def utc(*a):
    return datetime(*a, tzinfo=UTC)


# ---- the window plan ---------------------------------------------------------------------------------------------

def test_the_first_run_only_sets_the_coverage():
    plan = cph.plan_windows(utc(2026, 12, 22, 15, 18, 29), None, [])
    assert plan["first"] and plan["windows"] == [] and plan["end"] == utc(2026, 12, 21, 21, 18)


def test_a_normal_run_rescreens_from_the_coverage_to_18_hours_before_its_start_minute():
    plan = cph.plan_windows(utc(2026, 12, 22, 15, 18, 29), utc(2026, 12, 21, 15, 18), [])
    assert plan["windows"] == [(utc(2026, 12, 21, 15, 18), utc(2026, 12, 21, 21, 18))]
    assert plan["gap"] is None and plan["catch_up_h"] == 6.0


def test_nothing_is_due_when_the_coverage_is_already_there():
    plan = cph.plan_windows(utc(2026, 12, 22, 15, 18), utc(2026, 12, 21, 21, 18), [])
    assert plan["windows"] == [] and not plan["first"]


def test_a_catch_up_runs_as_24_hour_sub_windows_oldest_first():
    run = utc(2026, 12, 22, 15, 0)                 # the plan ends at 21 Dec 21:00
    plan = cph.plan_windows(run, utc(2026, 12, 19, 21), [])                       # 48 h due: two full sub-windows
    assert plan["windows"] == [(utc(2026, 12, 19, 21), utc(2026, 12, 20, 21)), (utc(2026, 12, 20, 21), utc(2026, 12, 21, 21))]
    assert plan["gap"] is None and plan["catch_up_h"] == 48.0
    plan = cph.plan_windows(run, utc(2026, 12, 20, 21), [])                       # 24 h due: one
    assert plan["windows"] == [(utc(2026, 12, 20, 21), utc(2026, 12, 21, 21))]
    plan = cph.plan_windows(utc(2026, 12, 22, 21, 0), utc(2026, 12, 20, 21), [])  # 30 h due: 24 + 6
    assert plan["windows"] == [(utc(2026, 12, 20, 21), utc(2026, 12, 21, 21)), (utc(2026, 12, 21, 21), utc(2026, 12, 22, 3))]


def test_more_than_48_hours_uncovered_rescreens_the_newest_48_and_records_the_rest_as_a_gap():
    plan = cph.plan_windows(utc(2026, 12, 25, 6, 0), utc(2026, 12, 20, 0, 0), [{"status": "skipped",
                                                                               "covered_until_before": None}])
    end = utc(2026, 12, 24, 12, 0)
    assert plan["windows"] == [(end - timedelta(hours=48), end - timedelta(hours=24)), (end - timedelta(hours=24), end)]
    assert plan["gap"][:3] == (utc(2026, 12, 20), end - timedelta(hours=48), "more_than_48_h_uncovered")
    assert plan["catch_up_h"] == 48.0


def test_two_budget_failures_in_a_row_rescreen_only_the_newest_6_hours():
    cu = utc(2026, 12, 20, 0, 0)
    stuck = [{"status": "budget", "covered_until_before": cu}] * 2
    plan = cph.plan_windows(utc(2026, 12, 22, 6, 0), cu, stuck)
    end = utc(2026, 12, 21, 12, 0)
    assert plan["windows"] == [(end - timedelta(hours=6), end)]
    assert plan["gap"][:3] == (cu, end - timedelta(hours=6), "budget_failed_twice")
    # one failure, or two at different coverage points, or an ok run in between: the normal plan
    for runs in ([stuck[0]], [stuck[0], {"status": "budget", "covered_until_before": cu - timedelta(hours=6)}],
                 [stuck[0], {"status": "ok", "covered_until_before": cu}, stuck[0]]):
        plan = cph.plan_windows(utc(2026, 12, 22, 6, 0), cu, runs)
        assert plan["windows"][0][0] == cu and plan["gap"] is None


# ---- element choice (E1) -----------------------------------------------------------------------------------------

def _c(h, gp):
    return {"epoch": utc(2026, 12, 21) + timedelta(hours=h), "gp_id": gp}


def test_e1_takes_the_earliest_set_at_or_after_the_window_end_ties_the_higher_gp_id():
    end = utc(2026, 12, 21, 6)
    cands = [_c(2, 1), _c(9, 5), _c(7, 3), _c(7, 4), _c(6, 2)]
    assert cph.choose_set(cands, end) == _c(6, 2)                       # at the end counts as after
    assert cph.choose_set([c for c in cands if c["gp_id"] != 2], end) == _c(7, 4)   # the tie: the higher GP_ID


def test_e1_falls_back_to_the_newest_set_ties_the_higher_gp_id_and_none_counts_lowest():
    end = utc(2026, 12, 22)
    assert cph.choose_set([_c(2, 1), _c(5, 3), _c(5, 4)], end) == _c(5, 4)
    assert cph.choose_set([_c(5, None), _c(5, 2)], end) == _c(5, 2)
    assert cph.choose_set([], end) is None


# ---- pass keys, the shown prediction, pairing --------------------------------------------------------------------

def _p(when, a, b, miss=0.5, run="r1", key=None):
    t = when if isinstance(when, str) else when.strftime("%Y-%m-%dT%H:%M:%S.") + f"{when.microsecond // 1000:03d}Z"
    p = {"closest_utc": t, "miss_km": miss, "a": {"satcat_id": a}, "b": {"satcat_id": b}, "run_id": run}
    p["pass_key"] = key or scp.pass_key(p)
    return p


def test_the_pass_key_rounds_to_the_whole_second_with_the_lower_catalogue_number_first():
    assert scp.pass_key(_p("2026-12-22T17:03:41.499Z", 48274, 25544)) == "2026-12-22T17:03:41Z|25544|48274"
    assert scp.pass_key(_p("2026-12-22T23:59:59.500Z", 25544, 48274)) == "2026-12-23T00:00:00Z|25544|48274"


def test_the_shown_prediction_is_the_last_run_that_covered_the_moment():
    runs = [{"run_id": "r1", "window_start": utc(2026, 12, 22, 0), "window_hours": 24.0},
            {"run_id": "r2", "window_start": utc(2026, 12, 22, 6), "window_hours": 24.0}]
    preds = [_p(utc(2026, 12, 22, 3), 1, 2, run="r1"),                     # only r1 covered it: shown
             _p(utc(2026, 12, 22, 8), 1, 3, run="r1"),                     # r2 covered it and found nothing: not shown
             _p(utc(2026, 12, 22, 9), 1, 4, run="r1"), _p(utc(2026, 12, 22, 9, 0, 5), 1, 4, run="r2"),   # r2's
             _p(utc(2026, 12, 22, 5, 59, 58), 5, 6, run="r1"), _p(utc(2026, 12, 22, 6, 0, 3), 5, 6, run="r2")]  # edge
    shown = cph.shown_predictions(preds, runs)
    assert [(p["run_id"], p["a"]["satcat_id"], p["b"]["satcat_id"]) for p in shown] == \
        [("r1", 1, 2), ("r2", 5, 6), ("r2", 1, 4)]


def test_pairing_is_one_to_one_nearest_first_within_600_s():
    t0 = utc(2026, 12, 22, 12)
    preds = [_p(t0, 1, 2, key="P1"), _p(t0 + timedelta(seconds=100), 1, 2, key="P2"), _p(t0, 3, 4, key="P3"),
             _p(t0, 5, 6, key="P4")]
    res = [_p(t0 + timedelta(seconds=90), 2, 1, key="S1"),       # nearest P2 (10 s), not P1 (90 s)
           _p(t0 + timedelta(seconds=-30), 1, 2, key="S2"),      # then P1 (30 s)
           _p(t0 + timedelta(seconds=601), 3, 4, key="S3"),      # over 600 s: not the same pass
           _p(t0 + timedelta(seconds=5), 5, 7, key="S4")]        # another pair
    pm, up, us = cph.match(preds, res)
    assert pm == {"P2": "S1", "P1": "S2"} and up == ["P3", "P4"] and us == ["S3", "S4"]


def test_pairing_ties_go_to_the_smaller_distance_and_the_input_order_does_not_matter():
    t0 = utc(2026, 12, 22, 12)
    preds = [_p(t0, 1, 2, key="P")]
    res = [_p(t0 + timedelta(seconds=20), 1, 2, miss=0.8, key="S_far"),
           _p(t0 - timedelta(seconds=20), 1, 2, miss=0.3, key="S_near")]
    for _ in range(5):
        random.shuffle(res)
        assert cph.match(preds, res)[0] == {"P": "S_near"}


# ---- the stage on the committed sample ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def sample():
    recs = json.loads(gzip.decompress(SAMPLE.read_bytes()))["records"]
    newest = max(datetime.fromisoformat(r["epoch"]).replace(tzinfo=UTC) for r in recs)
    t0 = (newest + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    return recs, t0


def _wide_screen(records, start, hours, **k):
    """The stage's screen with the wide test threshold (its own rules otherwise)."""
    return scp.screen(records, start, hours, threshold_km=THRESHOLD, scope="all", log=QUIET, age_at=k.get("age_at"))


@pytest.fixture(scope="module")
def predictions(sample):
    recs, t0 = sample
    passes, n = scp.screen(recs, t0, WINDOW_H, threshold_km=THRESHOLD, scope="all", log=QUIET)
    return passes, n


def _newer_sets(recs, ids, after):
    """Store rows: for each id, two new sets dated after `after` (the earlier one, at the same epoch with two GP_IDs,
    is the one E1 must take: the higher GP_ID), with a changed mean anomaly so its positions differ."""
    rows = []
    by = {r["satcat_id"]: r for r in recs}
    for k, sid in enumerate(ids):
        r = by[sid]
        for gp, dh, dm in ((900000 + 10 * k, 1.0, 1.0), (900001 + 10 * k, 1.0, 2.0), (900002 + 10 * k, 3.0, 0.5)):
            rows.append({"NORAD_CAT_ID": sid, "GP_ID": gp, "EPOCH": after + timedelta(hours=dh),
                         **{f: float(r[v]) for f, v in cph.ELEMENT_FIELDS.items()},
                         "MEAN_ANOMALY": (float(r["mean_anomaly"]) + dm) % 360.0})
    return rows


def _write_store(folder, rows, t0):
    path = folder / "orbit_history" / "spacetrack_gp" / f"year={t0:%Y}" / f"month={t0:%m}" / "run_test.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("create table s (NORAD_CAT_ID integer, GP_ID bigint, EPOCH timestamp, " +
                ", ".join(f"{k} double" for k in cph.ELEMENT_FIELDS) + ")")
    for r in rows:
        con.execute(f"insert into s values ({', '.join('?' * (3 + len(cph.ELEMENT_FIELDS)))})",
                    [r["NORAD_CAT_ID"], r["GP_ID"], r["EPOCH"].replace(tzinfo=None)] +
                    [r[k] for k in cph.ELEMENT_FIELDS])
    con.execute(f"copy s to '{path.as_posix()}' (format parquet)")
    con.close()


def _forward_run(t0, passes, run_id="run_fwd", hours=WINDOW_H):
    return {"run_id": run_id, "screened_at": t0, "window_start": t0, "window_hours": hours, "threshold_km": THRESHOLD,
            "step_s": scp.STEP_S, "min_relative_speed_km_s": scp.MIN_RELATIVE_SPEED, "objects_screened": 140,
            "scope": "all", "element_source": "spacetrack_gp", "pass_count": len(passes), "workers": 1,
            "duration_s": 1.0, "error_table_version": None, "element_pull_utc": t0 - timedelta(minutes=2)}


@pytest.fixture(scope="module")
def built(tmp_path_factory, sample, predictions):
    """A warehouse after: a forward screen at t0 (its predictions, plus three made up: a pair the re-screen won't find,
    an object no longer in the catalogue, an object whose set is too old), the re-screen's first run (coverage starts
    at t0) and a re-screen run 20 h after t0 (window t0 to t0 + 2 h) with newer sets for three objects."""
    recs, t0 = sample
    passes, _ = predictions
    assert len(passes) >= 6, "the sample should have passes inside the wide threshold"
    folder = tmp_path_factory.mktemp("hist")
    by = {r["satcat_id"]: r for r in recs}
    old = dict(by[passes[0]["b"]["satcat_id"]])
    stale_id = 99990
    stale = {**old, "satcat_id": stale_id, "epoch": (t0 - timedelta(days=20)).strftime("%Y-%m-%dT%H:%M:%S.%f")}
    records = recs + [stale]
    p_far = json.loads(json.dumps(passes[1]))
    others = sorted({r["satcat_id"] for r in recs} - {p_far["a"]["satcat_id"], p_far["b"]["satcat_id"]})
    leo = [s for s in others if cph.screenable(by[s], t0 + timedelta(hours=WINDOW_H)) is None]
    p_far["b"]["satcat_id"] = leo[0]                      # a pair the predictions never had: re-checked
    p_gone = json.loads(json.dumps(passes[2]))
    p_gone["b"]["satcat_id"] = 99991                      # not in the objects records any more
    p_stale = json.loads(json.dumps(passes[3]))
    p_stale["b"]["satcat_id"] = stale_id                  # its newest set is 20 days old at the window end
    forward = sorted(passes + [p_far, p_gone, p_stale], key=lambda p: (p["closest_utc"], p["a"]["satcat_id"]))
    newer_ids = sorted({passes[4]["a"]["satcat_id"], passes[5]["b"]["satcat_id"], passes[0]["a"]["satcat_id"]})
    we = t0 + timedelta(hours=WINDOW_H)
    store_rows = _newer_sets(recs, newer_ids, we)
    # one object gets a set 2 s newer than its record's, on the same orbit (mean anomaly moved on by 2 s): nothing after
    # the window end, so E1 takes this newest one; its passes stay matched, flagged "newer than the prediction"
    same = next(s for s in (passes[0]["b"]["satcat_id"], passes[1]["a"]["satcat_id"], passes[2]["a"]["satcat_id"])
                if s not in newer_ids)
    r = by[same]
    store_rows.append({"NORAD_CAT_ID": same, "GP_ID": 800000,
                       "EPOCH": datetime.fromisoformat(r["epoch"]) + timedelta(seconds=2),
                       **{f: float(r[v]) for f, v in cph.ELEMENT_FIELDS.items()},
                       "MEAN_ANOMALY": (float(r["mean_anomaly"]) + float(r["mean_motion"]) * 360 / 86400 * 2) % 360})
    _write_store(folder, store_rows, t0)
    db = folder / "build.duckdb"
    with duckdb.connect(str(db)) as con:
        scp.store(con, forward, _forward_run(t0, forward))
    env = {}
    first = cph.run_rescreen(db, "run_first", t0 + timedelta(hours=18), data_dir=folder, environ=env,
                             records_fn=lambda: records, screen_fn=_wide_screen, log=QUIET)
    assert first["status"] == "ok" and first["covered_until"] == t0.strftime("%Y-%m-%dT%H:%M:%SZ"), first
    before = folder / "before.duckdb"
    shutil.copyfile(db, before)
    stage = cph.run_rescreen(db, "run_re", t0 + timedelta(hours=18 + WINDOW_H), t0 + timedelta(hours=20),
                             workers=1, data_dir=folder, environ=env, records_fn=lambda: records,
                             screen_fn=_wide_screen, log=QUIET)
    return {"db": db, "before": before, "folder": folder, "stage": stage, "records": records, "t0": t0, "we": we,
            "forward": forward, "store_rows": store_rows, "newer_ids": newer_ids, "env": env,
            "p_far": p_far, "p_gone": p_gone, "p_stale": p_stale}


def _table(db, name, order="1"):
    with duckdb.connect(str(db), read_only=True) as con:
        cur = con.execute(f"select * from screen.{name} order by {order}")
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def _chosen_independently(b):
    """E1 by plain min/max over the rows written to the store and the records' own sets."""
    out = {}
    for r in b["records"]:
        own = (datetime.fromisoformat(r["epoch"]).replace(tzinfo=UTC), -1, None)
        sets = [(s["EPOCH"].replace(tzinfo=UTC), s["GP_ID"], s) for s in b["store_rows"]
                if s["NORAD_CAT_ID"] == r["satcat_id"]] + [own]
        after = [s for s in sets if s[0] >= b["we"]]
        pick = min(after, key=lambda s: (s[0], -s[1])) if after else max(sets, key=lambda s: (s[0], s[1]))
        rec = dict(r)
        if pick[2] is not None:
            rec.update({v: pick[2][k] for k, v in cph.ELEMENT_FIELDS.items()})
            rec["epoch"] = pick[0].strftime("%Y-%m-%dT%H:%M:%S.%f")
        out[r["satcat_id"]] = (rec, None if pick[1] == -1 else pick[1])
    return out


def _min_distance(ra, rb, t_center, half, step=1.0):
    """The smallest distance (km) of two records within +-half seconds of t_center, by python-sgp4 every `step` seconds,
    then every millisecond around the best second; (distance, moment)."""
    sa, sb = _omm_satrec(ra), _omm_satrec(rb)
    jd0, fr0 = jday(t_center.year, t_center.month, t_center.day, t_center.hour, t_center.minute,
                    t_center.second + t_center.microsecond / 1e6)
    ts = np.arange(-half, half + step / 2, step)
    _, r1, _ = sa.sgp4_array(np.full(ts.shape, jd0), fr0 + ts / 86400)
    _, r2, _ = sb.sgp4_array(np.full(ts.shape, jd0), fr0 + ts / 86400)
    d = np.linalg.norm(r2 - r1, axis=1)
    k = int(np.argmin(d))
    fine = ts[k] + np.arange(-step, step, 0.001)
    _, r1, _ = sa.sgp4_array(np.full(fine.shape, jd0), fr0 + fine / 86400)
    _, r2, _ = sb.sgp4_array(np.full(fine.shape, jd0), fr0 + fine / 86400)
    dd = np.linalg.norm(r2 - r1, axis=1)
    m = int(np.argmin(dd))
    return float(dd[m]), t_center + timedelta(seconds=float(fine[m])), k in (0, len(ts) - 1)


def test_the_stage_rescreens_the_window_and_advances_the_coverage(built):
    st = built["stage"]
    assert st["status"] == "ok", st
    assert [(w["window_start"], w["window_end"]) for w in st["sub_windows"]] == \
        [(built["t0"].strftime("%Y-%m-%dT%H:%M:%SZ"), built["we"].strftime("%Y-%m-%dT%H:%M:%SZ"))]
    cov = _table(built["db"], "rescreen_covered_until")
    assert [(c["covered_until"], c["updated_by_run_id"]) for c in cov] == [(built["we"].replace(tzinfo=None), "run_re")]
    runs = _table(built["db"], "close_pass_rescreen_run", "run_start, sub_window")
    assert [(r["rescreen_run_id"], r["status"]) for r in runs] == [("run_first", "started"), ("run_re", "ok")]
    assert runs[1]["element_rule_version"] == cph.ELEMENT_RULE_VERSION and runs[1]["lag_h"] == 18


def test_rescreened_passes_match_brute_force_with_the_independently_chosen_sets(built):
    """Every pass of the re-screened window, found with sgp4 directly from the sets E1 should choose (the screen is
    exhaustive: test_close_pass_screen.py checks it against brute force; here the inputs are what is checked)."""
    import test_close_pass_screen as tcs
    chosen = _chosen_independently(built)
    recs = [c[0] for c in chosen.values()]
    age_ok = [r for r in recs if cph.screenable(r, built["we"]) is None]
    want = tcs._brute(age_ok, built["t0"], WINDOW_H, THRESHOLD)
    rows = [r for r in _table(built["db"], "close_pass_rescreen") if r["found_by"] == "screen"]
    got = [(r["satcat_id_low"], r["satcat_id_high"],
            (scp.parse_utc(r["closest_utc"]) - built["t0"]).total_seconds(), r["miss_km"]) for r in rows]
    assert want and len(got) == len(want)
    for a, b, t, miss in want:
        near = [g for g in got if g[:2] == (a, b) and abs(g[2] - t) < 1.5]
        assert near and abs(near[0][3] - miss) < 0.005, (a, b, t, miss)
    for r in rows:   # the sets used and the flags
        for side in ("a", "b"):
            o = r[side]
            rec, gp = chosen[o["satcat_id"]]
            assert o["gp_id"] == gp and o["epoch"] == rec["epoch"][:19] + "Z"
            assert o["flag_set_after_pass"] == int(datetime.fromisoformat(rec["epoch"]).replace(tzinfo=UTC) >
                                                   scp.parse_utc(r["closest_utc"]))
    assert any(r["a"]["gp_id"] is not None or r["b"]["gp_id"] is not None for r in rows), "a newer set was used"


def test_unmatched_predictions_are_rechecked_or_say_why_not(built):
    rows = _table(built["db"], "close_pass_rescreen")
    rechecks = {r["prediction_pass_key"]: r for r in rows if r["found_by"] == "recheck"}
    gone, stale, far = (scp.pass_key(built[k]) for k in ("p_gone", "p_stale", "p_far"))
    assert (rechecks[gone]["outcome"], rechecks[gone]["reason"]) == ("not_rescreened", "catalogue_number_gone")
    assert (rechecks[stale]["outcome"], rechecks[stale]["reason"]) == ("not_rescreened", "no_set_within_10_days")
    chosen = _chosen_independently(built)
    screen_rows = [r for r in rows if r["found_by"] == "screen"]
    for p in built["forward"]:
        key = scp.pass_key(p)
        if key in (gone, stale):
            continue
        pair = tuple(sorted((p["a"]["satcat_id"], p["b"]["satcat_id"])))
        matched = [s for s in screen_rows if (s["satcat_id_low"], s["satcat_id_high"]) == pair and
                   abs((scp.parse_utc(s["closest_utc"]) - scp.parse_utc(p["closest_utc"])).total_seconds()) <= 600]
        if matched:
            assert key not in rechecks
            continue
        r = rechecks[key]   # every unmatched prediction was re-checked, its distance from sgp4 directly
        dist, when, edge = _min_distance(chosen[pair[0]][0], chosen[pair[1]][0], scp.parse_utc(p["closest_utc"]), 600)
        if edge:
            assert (r["outcome"], r["reason"]) == ("no_close_approach", "no_minimum_in_interval")
        elif dist > cph.RECHECK_MAX_KM:
            assert (r["outcome"], r["reason"]) == ("no_close_approach", "beyond_50_km")
        else:
            assert r["outcome"] in ("within_threshold", "farther") and abs(r["miss_km"] - dist) < 0.005
            assert abs((scp.parse_utc(r["closest_utc"]) - when).total_seconds()) < 0.01
    assert far in rechecks
    assert built["stage"]["sub_windows"][0]["not_rescreened"] == 2


def test_flag_newer_than_prediction_compares_with_the_predictions_sets(built):
    rows = [r for r in _table(built["db"], "close_pass_rescreen") if r["found_by"] == "screen" and r["prediction_pass_key"]]
    preds = {p["pass_key"]: p for p in _table(built["db"], "close_pass_prediction")}
    assert rows
    for r in rows:
        p = preds[r["prediction_pass_key"]]
        for side in ("a", "b"):
            sid = r[side]["satcat_id"]
            po = p["a"] if p["a"]["satcat_id"] == sid else p["b"]
            assert r[side]["flag_newer_than_prediction"] == int(r[side]["epoch"] > po["epoch"])
    assert {r[s]["flag_newer_than_prediction"] for r in rows for s in "ab"} == {0, 1}


def _dump(db):
    out = {}
    with duckdb.connect(str(db), read_only=True) as con:
        for (t,) in con.execute("select table_name from duckdb_tables() where schema_name = 'screen' order by 1").fetchall():
            cur = con.execute(f"select * from screen.{t}")
            cols = [d[0] for d in cur.description]
            rows = [tuple(v for c, v in zip(cols, r) if c != "duration_s") for r in cur.fetchall()]
            out[t] = sorted(rows, key=repr)
    return out


def test_the_same_inputs_give_the_same_rows(built, tmp_path):
    again = tmp_path / "again.duckdb"
    shutil.copyfile(built["before"], again)
    stage = cph.run_rescreen(again, "run_re", built["t0"] + timedelta(hours=18 + WINDOW_H),
                             built["t0"] + timedelta(hours=20), workers=1, data_dir=built["folder"], environ={},
                             records_fn=lambda: built["records"], screen_fn=_wide_screen, log=QUIET)
    assert stage["status"] == "ok"
    assert _dump(again) == _dump(built["db"])


@pytest.mark.parametrize("where", ["screen", "store"])
def test_an_error_leaves_every_table_as_it_was(built, tmp_path, monkeypatch, where):
    db = tmp_path / "w.duckdb"
    shutil.copyfile(built["before"], db)
    want = _dump(db)

    def boom(*a, **k):
        raise RuntimeError("SGP4 blew up")
    if where == "store":
        real = cph._insert

        def fail_on_run_row(con, table, columns, rows):
            if table.endswith("close_pass_rescreen_run"):
                raise RuntimeError("disk full")
            return real(con, table, columns, rows)
        monkeypatch.setattr(cph, "_insert", fail_on_run_row)
    stage = cph.run_rescreen(db, "run_re", built["t0"] + timedelta(hours=20), workers=1, data_dir=built["folder"],
                             environ={}, records_fn=lambda: built["records"],
                             screen_fn=boom if where == "screen" else _wide_screen, log=QUIET)
    assert stage["status"] == "warn" and ("SGP4 blew up" in stage["reason"] or "disk full" in stage["reason"])
    assert _dump(db) == want   # rows, run rows, coverage and the forward screen's tables all unchanged


def test_store_months_not_downloaded_skip_the_stage_without_moving_the_coverage(built, tmp_path):
    db = tmp_path / "w.duckdb"
    shutil.copyfile(built["before"], db)
    stage = cph.run_rescreen(db, "run_re", built["t0"] + timedelta(hours=20), workers=1, data_dir=tmp_path,
                             environ={"SATTRACK_S3_BUCKET": "b"}, records_fn=lambda: built["records"],
                             screen_fn=_wide_screen, log=QUIET)
    assert stage["status"] == "warn" and "not downloaded" in stage["reason"]
    after = _dump(db)
    assert after["rescreen_covered_until"] == _dump(built["before"])["rescreen_covered_until"]
    assert after["close_pass_rescreen"] == []
    assert [r["status"] for r in _table(db, "close_pass_rescreen_run", "run_start")][-1] == "skipped"


def test_each_sub_window_commits_on_its_own_and_a_budget_failure_keeps_the_ones_done(built, tmp_path):
    db = tmp_path / "w.duckdb"
    shutil.copyfile(built["before"], db)
    calls = []

    def first_only(records, start, hours, **k):
        calls.append(start)
        if len(calls) == 2:
            raise TimeoutError("close-pass screen stopped after 1 s (budget)")
        return [], 0
    t0 = built["t0"]
    run_start = t0 + timedelta(hours=18 + 30)            # 30 h due: 24 + 6
    stage = cph.run_rescreen(db, "run_long", run_start, workers=1, data_dir=built["folder"], environ={},
                             records_fn=lambda: built["records"], screen_fn=first_only, log=QUIET)
    assert stage["status"] == "warn" and stage["reason"].startswith("TimeoutError")
    assert calls == [t0, t0 + timedelta(hours=24)]
    assert _table(db, "rescreen_covered_until")[0]["covered_until"] == (t0 + timedelta(hours=24)).replace(tzinfo=None)
    runs = _table(db, "close_pass_rescreen_run", "run_start, sub_window")[-2:]
    assert [(r["sub_window"], r["status"]) for r in runs] == [(0, "ok"), (1, "budget")]
    # two budget failures in a row at the same coverage point: the next run re-screens only the newest 6 hours
    cph.run_rescreen(db, "run_long2", run_start + timedelta(hours=6), workers=1, data_dir=built["folder"], environ={},
                     records_fn=lambda: built["records"],
                     screen_fn=lambda *a, **k: (_ for _ in ()).throw(TimeoutError("budget")), log=QUIET)
    seen = []
    stage = cph.run_rescreen(db, "run_long3", run_start + timedelta(hours=12), workers=1, data_dir=built["folder"],
                             environ={}, records_fn=lambda: built["records"],
                             screen_fn=lambda records, start, hours, **k: seen.append((start, hours)) or ([], 0),
                             log=QUIET)
    end = run_start + timedelta(hours=12 - 18)
    assert stage["status"] == "ok" and seen == [(end - timedelta(hours=6), 6 + cph.MATCH_S / 3600)]
    gaps = _table(db, "close_pass_rescreen_gap")
    assert [(g["gap_start"], g["gap_end"], g["reason"]) for g in gaps] == \
        [((t0 + timedelta(hours=24)).replace(tzinfo=None), (end - timedelta(hours=6)).replace(tzinfo=None),
          "budget_failed_twice")]


def test_the_forward_screen_appends_its_predictions_in_its_own_transaction(sample, predictions, tmp_path):
    recs, t0 = sample
    passes, _ = predictions
    db = tmp_path / "w.duckdb"
    with duckdb.connect(str(db)) as con:
        scp.store(con, passes, _forward_run(t0, passes, "run_a"))
        scp.store(con, passes[:2], _forward_run(t0 + timedelta(hours=6), passes[:2], "run_b"))
        with pytest.raises(Exception):
            scp.store(con, passes, {**_forward_run(t0, passes, "run_c"), "pass_count": "x"})   # fails half way
    preds = _table(db, "close_pass_prediction", "run_id, closest_utc")
    assert [p["run_id"] for p in preds] == ["run_a"] * len(passes) + ["run_b"] * 2
    p = preds[0]
    assert p["pass_key"] == scp.pass_key(passes[0])
    assert p["lead_h"] == round((scp.parse_utc(passes[0]["closest_utc"]) - (t0 - timedelta(minutes=2))).total_seconds()
                                / 3600, 3)
    assert [r["run_id"] for r in _table(db, "close_pass_prediction_run", "window_start")] == ["run_a", "run_b"]
    assert [r[0] for r in duckdb.connect(str(db), read_only=True).execute(
        "select run_id from screen.close_pass_run").fetchall()] == ["run_b"]


def test_predictions_older_than_92_days_are_deleted(sample, predictions, tmp_path):
    recs, t0 = sample
    passes, _ = predictions
    db = tmp_path / "w.duckdb"
    with duckdb.connect(str(db)) as con:
        scp.store(con, passes, _forward_run(t0, passes, "run_old"))
        later = t0 + timedelta(days=92, hours=WINDOW_H + 1)
        scp.store(con, [], _forward_run(later, [], "run_new"))
    assert _table(db, "close_pass_prediction") == []
    assert [r["run_id"] for r in _table(db, "close_pass_prediction_run")] == ["run_new"]


# ---- day files and the index --------------------------------------------------------------------------------------

DAY_CONTRACT = Draft202012Validator(json.loads((REPO / "app" / "contracts" / "close_pass_history_day.schema.json")
                                               .read_text(encoding="utf-8")))


def _day_files(out):
    return {p.name: p for p in sorted(out.glob("*.json.*"))}


def _read(p):
    raw = p.read_bytes()
    return json.loads(brotli.decompress(raw) if p.name.endswith(".br") else gzip.decompress(raw))


def test_day_files_pair_each_prediction_with_its_rescreen_and_meet_the_contract(built, tmp_path):
    db = tmp_path / "w.duckdb"
    shutil.copyfile(built["db"], db)
    stage = cph.run_days(db, "run_re", tmp_path / "out", log=QUIET)
    assert stage["status"] == "ok", stage
    files = _day_files(tmp_path / "out")
    assert files and len(files) == 2 * len(stage["changed"])
    events = []
    for name, p in files.items():
        doc = _read(p)
        assert not list(DAY_CONTRACT.iter_errors(doc)), name
        assert _read(files[name.replace(".br", ".gz") if name.endswith(".br") else name]) == doc
        events += doc["records"]
    events = {e["event_id"]: e for e in events}
    shown = cph.shown_predictions(_table(db, "close_pass_prediction"), _table(db, "close_pass_prediction_run"))
    assert {p["pass_key"] for p in shown} <= set(events)          # every shown prediction is an event
    rows = _table(db, "close_pass_rescreen")
    for e in events.values():
        if e["predicted"] and e["rescreened"]:
            assert e["rescreen_state"] in ("rescreened", "not_rescreened")
        if e["predicted"] is None:
            assert e["rescreened"]["found_by"] == "screen" and e["event_id"] == e["rescreened"]["pass_key"]
    gone = events[scp.pass_key(built["p_gone"])]
    assert (gone["rescreen_state"], gone["rescreen_note"]) == ("not_rescreened", "catalogue_number_gone")
    assert sum(1 for r in rows if r["found_by"] == "screen") == \
        sum(1 for e in events.values() if e["rescreened"] and e["rescreened"]["found_by"] == "screen")
    doc = _read(next(iter(files.values())))
    assert doc["status"] == "open" and doc["attribution"][0] == "Orbital data: USSPACECOM via Space-Track.org"
    assert "conjunction" in doc["caution"] and doc["method"]["element_choice_rule"] == cph.ELEMENT_RULE_VERSION
    with duckdb.connect(str(db), read_only=True) as con:
        idx = cph.index_records(con)
    assert [r["day"] for r in idx] == sorted({f.split(".")[0] for f in files})
    for r in idx:
        import hashlib
        assert r["br_sha256"] == hashlib.sha256(files[f"{r['day']}.json.br"].read_bytes()).hexdigest()


def _events_by_state(out):
    return {e["rescreen_state"] for p in _day_files(out).values() for e in _read(p)["records"]}


def test_a_day_is_open_until_rescreened_then_frozen_and_never_rewritten(built, tmp_path):
    db = tmp_path / "w.duckdb"
    shutil.copyfile(built["db"], db)
    t0 = built["t0"]
    assert cph.run_days(db, "run_1", tmp_path / "o1", log=QUIET)["status"] == "ok"
    first = {r["day"]: r for r in _table(db, "close_pass_history_day")}
    assert set(r["status"] for r in first.values()) == {"open"}
    # unchanged inputs: nothing rewritten
    again = cph.run_days(db, "run_2", tmp_path / "o2", log=QUIET)
    assert again["changed"] == [] and _day_files(tmp_path / "o2") == {}
    # the re-screen covers the rest of the day(s) (an empty screen): every day frozen, written once
    day_end = datetime(t0.year, t0.month, t0.day, tzinfo=UTC) + timedelta(days=2)
    hours = (day_end - built["we"]).total_seconds() / 3600
    run_start = built["we"] + timedelta(hours=18 + hours)
    while True:
        st = cph.run_rescreen(db, "run_x" + run_start.strftime("%H%M%d"), run_start, workers=1,
                              data_dir=built["folder"], environ={}, records_fn=lambda: built["records"],
                              screen_fn=lambda *a, **k: ([], 0), log=QUIET)
        assert st["status"] == "ok", st
        with duckdb.connect(str(db), read_only=True) as con:
            if cph.covered_until(con) >= day_end:
                break
        run_start += timedelta(hours=24)
    froze = cph.run_days(db, "run_3", tmp_path / "o3", log=QUIET)
    rows = {r["day"]: r for r in _table(db, "close_pass_history_day")}
    assert set(r["status"] for r in rows.values()) == {"frozen"} and set(froze["frozen"]) == {str(d) for d in rows}
    assert all(r["frozen_by_run_id"] == "run_3" for r in rows.values())
    # a frozen day is never rebuilt, even when its rows change (a later re-screen appended for the same moments)
    with duckdb.connect(str(db)) as con:
        con.execute("delete from screen.close_pass_rescreen")
    later = cph.run_days(db, "run_4", tmp_path / "o4", log=QUIET)
    assert later["status"] == "ok" and later["changed"] == [] and _day_files(tmp_path / "o4") == {}
    assert {r["day"]: r for r in _table(db, "close_pass_history_day")} == rows


def test_the_index_never_drops_a_day(built, tmp_path):
    """Once a day is in the table it stays, even after the 92-day retention deletes every row it was built from."""
    db = tmp_path / "w.duckdb"
    shutil.copyfile(built["db"], db)
    cph.run_days(db, "run_1", tmp_path / "o1", log=QUIET)
    with duckdb.connect(str(db), read_only=True) as con:
        before = [r["day"] for r in cph.index_records(con)]
    with duckdb.connect(str(db)) as con:
        for t in ("close_pass_prediction", "close_pass_prediction_run", "close_pass_rescreen", "close_pass_rescreen_run"):
            con.execute(f"delete from screen.{t}")
    stage = cph.run_days(db, "run_2", tmp_path / "o2", log=QUIET)
    assert stage["status"] == "ok"
    with duckdb.connect(str(db), read_only=True) as con:
        assert [r["day"] for r in cph.index_records(con)] == before


def test_a_day_step_that_fails_records_nothing_and_writes_no_files(built, tmp_path, monkeypatch):
    db = tmp_path / "w.duckdb"
    shutil.copyfile(built["db"], db)
    monkeypatch.setattr(cph, "_encode", lambda doc: (_ for _ in ()).throw(MemoryError("no room")))
    stage = cph.run_days(db, "run_1", tmp_path / "o1", log=QUIET)
    assert stage["status"] == "warn" and "no room" in stage["reason"]
    assert not (tmp_path / "o1").exists() and _table(db, "close_pass_history_day") == []


def test_predictions_not_yet_rescreened_are_due_and_gaps_are_named(built, tmp_path):
    db = tmp_path / "w.duckdb"
    shutil.copyfile(built["before"], db)          # coverage at t0, nothing re-screened yet
    cph.run_days(db, "run_1", tmp_path / "o1", log=QUIET)
    assert _events_by_state(tmp_path / "o1") == {"due"}
    with duckdb.connect(str(db)) as con:          # a gap over the whole window, coverage past it
        t0, we = built["t0"], built["we"]
        cph._insert(con, "screen.close_pass_rescreen_gap", cph.GAP_COLUMNS,
                    [{"gap_start": t0, "gap_end": we, "recorded_by_run_id": "r", "reason": "more_than_48_h_uncovered",
                      "detail": "d"}])
        con.execute("update screen.rescreen_covered_until set covered_until = ?", [we.replace(tzinfo=None)])
    cph.run_days(db, "run_2", tmp_path / "o2", log=QUIET)
    docs = [_read(p) for p in _day_files(tmp_path / "o2").values()]
    assert {(e["rescreen_state"], e["rescreen_note"]) for d in docs for e in d["records"]} == \
        {("gap", "more_than_48_h_uncovered")}
    assert any(d["coverage"]["gaps"] for d in docs)


def test_the_cli_commands_run_end_to_end(built, tmp_path):
    """The commands run_pipeline.py runs, as separate processes (rescreen with nothing due: the stage reads the
    objects analysis of the fixture warehouse; days on the built warehouse)."""
    import subprocess
    db = tmp_path / "w.duckdb"
    shutil.copyfile(built["db"], db)
    out = tmp_path / "days"
    proc = subprocess.run([sys.executable, str(PIPELINE / "scripts" / "close_pass_history.py"), "days", "--db", str(db),
                           "--run-id", "run_cli", "--out", str(out)], capture_output=True, text=True, timeout=300)
    stage = json.loads(proc.stdout.strip().splitlines()[-1])
    assert proc.returncode == 0 and stage["stage"] == "screen:close_pass_history" and stage["status"] == "ok", proc.stderr
    assert _day_files(out)
    proc = subprocess.run([sys.executable, str(PIPELINE / "scripts" / "close_pass_history.py"), "rescreen", "--db",
                           str(db), "--run-id", "run_cli", "--run-start", (built["we"] + timedelta(hours=18)).isoformat()],
                          capture_output=True, text=True, timeout=300)
    stage = json.loads(proc.stdout.strip().splitlines()[-1])
    assert stage["stage"] == "screen:close_pass_rescreen" and stage["status"] == "ok" and stage["detail"] == "nothing due"


def test_run_pipeline_history_stages_warn_when_the_script_crashes(monkeypatch):
    import subprocess
    import types
    sys.modules.setdefault("requests", types.ModuleType("requests"))
    sys.path.insert(0, str(PIPELINE))
    import run_pipeline as rp
    monkeypatch.setattr(rp.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "Traceback ..."))
    st = rp.rescreen_close_passes("run_x", utc(2026, 12, 22, 15))
    assert st["stage"] == "screen:close_pass_rescreen" and st["status"] == "warn" and st["reason"].startswith("exit 1")
    st = rp.close_pass_history_days("run_x")
    assert st["stage"] == "screen:close_pass_history" and st["status"] == "warn"
    seen = {}

    def capture(cmd, **k):
        seen["cmd"] = cmd
        raise subprocess.TimeoutExpired(cmd, 1)
    monkeypatch.setattr(rp.subprocess, "run", capture)
    st = rp.rescreen_close_passes("run_x", utc(2026, 12, 22, 15), utc(2026, 12, 22, 14, 58))
    assert st["reason"].startswith("timed out") and seen["cmd"][-2:] == ["--element-pull-utc", "2026-12-22T14:58:00+00:00"]
    assert rp.RESCREEN_TIMEOUT_S == 1500 and cph.RESCREEN_BUDGET_S == 1200


def _freeze_all(built, db):
    """Re-screen (an empty screen) until the coverage passes the end of the second day."""
    t0 = built["t0"]
    day_end = datetime(t0.year, t0.month, t0.day, tzinfo=UTC) + timedelta(days=2)
    run_start = built["we"] + timedelta(hours=18 + (day_end - built["we"]).total_seconds() / 3600)
    while True:
        st = cph.run_rescreen(db, "run_x" + run_start.strftime("%H%M%d"), run_start, workers=1,
                              data_dir=built["folder"], environ={}, records_fn=lambda: built["records"],
                              screen_fn=lambda *a, **k: ([], 0), log=QUIET)
        assert st["status"] == "ok", st
        with duckdb.connect(str(db), read_only=True) as con:
            if cph.covered_until(con) >= day_end:
                return
        run_start += timedelta(hours=24)


def test_days_whose_files_never_reached_s3_are_written_out_again(built, tmp_path):
    """Owner, 23 Dec 2026: a held-back history publishes nothing; the next run catches up. Given the state script's
    record of what is in S3, the day step writes out again (same bytes, table unchanged) every day the record lacks
    or names other files for, frozen days included; a day the record has is left alone."""
    db = tmp_path / "w.duckdb"
    shutil.copyfile(built["db"], db)
    _freeze_all(built, db)
    cph.run_days(db, "run_1", tmp_path / "o1", log=QUIET)
    rows = {str(r["day"]): r for r in _table(db, "close_pass_history_day")}
    assert set(r["status"] for r in rows.values()) == {"frozen"} and len(rows) >= 2
    first, *rest = sorted(rows)
    published = {first: {"br_sha256": rows[first]["br_sha256"], "gz_sha256": rows[first]["gz_sha256"]}}
    published[rest[0]] = {"br_sha256": "0" * 64, "gz_sha256": "0" * 64}       # other files than the table's
    stage = cph.run_days(db, "run_2", tmp_path / "o2", log=QUIET, published=published)
    assert stage["status"] == "ok" and stage["changed"] == [] and stage["republished"] == rest
    out = tmp_path / "o2"
    assert sorted(p.name for p in out.iterdir()) == sorted(f"{d}.json.{e}" for d in rest for e in ("br", "gz"))
    for d in rest:
        assert hashlib.sha256((out / f"{d}.json.br").read_bytes()).hexdigest() == rows[d]["br_sha256"]
        assert hashlib.sha256((out / f"{d}.json.gz").read_bytes()).hexdigest() == rows[d]["gz_sha256"]
    assert {str(r["day"]): r for r in _table(db, "close_pass_history_day")} == rows
    # once the record has every day, nothing more is written; without a record (None), the old rule holds
    full = {d: {"br_sha256": r["br_sha256"], "gz_sha256": r["gz_sha256"]} for d, r in rows.items()}
    assert cph.run_days(db, "run_3", tmp_path / "o3", log=QUIET, published=full)["republished"] == []
    assert cph.run_days(db, "run_4", tmp_path / "o4", log=QUIET)["republished"] == []


def test_the_day_step_reads_the_published_record_from_the_data_dir(built, tmp_path):
    db = tmp_path / "w.duckdb"
    shutil.copyfile(built["db"], db)
    cph.run_days(db, "run_1", tmp_path / "o1", log=QUIET)
    record = tmp_path / "published.json"
    record.write_text(json.dumps({"schema": 1, "days": {}}), encoding="utf-8")
    assert cph.main(["days", "--db", str(db), "--run-id", "run_2", "--out", str(tmp_path / "o2"),
                     "--published", str(record)]) == 0
    days = {str(r["day"]) for r in _table(db, "close_pass_history_day")}
    assert {p.name.split(".")[0] for p in (tmp_path / "o2").iterdir()} == days
