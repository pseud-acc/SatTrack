"""Close-pass history (D-111): the re-screen of the recent past and the published day files.

Two pipeline steps, each run by run_pipeline.py in its own process on the build database, after the forward screen
(stage 4a, scripts/screen_close_passes.py, which also appends every run's passes to screen.close_pass_prediction):

  python pipeline/scripts/close_pass_history.py rescreen --db FILE --run-id ID --run-start ISO [--element-pull-utc ISO]
  python pipeline/scripts/close_pass_history.py days --db FILE --run-id ID --out DIR

`rescreen` (stage `screen:close_pass_rescreen`, D-111 section 2, option O3 with element choice E1):
  * Window: from screen.rescreen_covered_until to RESCREEN_LAG_H hours before the run's start minute (normally 6 h).
    The first run only sets covered_until (history starts then; nothing earlier is re-screened).
  * Catch-up: up to RESCREEN_MAX_H hours, as consecutive sub-windows of at most SUB_WINDOW_H hours, oldest first,
    each in its own transaction (its rows, its run row, the new covered_until). Older uncovered time is recorded as a
    gap (screen.close_pass_rescreen_gap) and never filled by the scheduled run. After two budget failures in a row
    with coverage stuck at the same point, the run re-screens only the newest BUDGET_FALLBACK_H hours and records
    the rest as a gap.
  * Element sets (E1): per object, the earliest set dated at or after the sub-window's end, else its newest; ties the
    higher GP_ID. Candidates: the orbit history store's recent months (Space-Track's own sets: our capture
    `spacetrack_gp` and the yearly `spacetrack_gp_history`; SatChecker's copies are left out, D-096 keeps them to
    analyst views), this run's GP landing (raw_spacetrack.gp, with GP_IDs) and the objects records themselves. If
    the store's months were not downloaded the stage skips (coverage not advanced; the next run catches up).
  * The objects, catalogue facts and screen rules are the forward screen's (the objects analysis; LEO, sets at most
    10 days old judged at the sub-window's end, 1 km, 1 km/s, no same-constellation pairs, every pair).
  * Every last prediction (the one the page shows) in the sub-window that the re-screen does not match is re-checked
    for that pair alone, within +-RECHECK_HALF_S of the predicted moment, and kept up to RECHECK_MAX_KM; beyond that,
    or no minimum in the interval: "no close approach". An object that can't be re-screened is recorded with the
    reason (no element set within 10 days at the window end, catalogue number gone, not in low orbit).
  * Fail closed: any error leaves the rows, the run table and covered_until exactly as they were (a budget failure or
    a skip only adds its run row, which the budget rule reads). The forward screen is never touched.

`days` (stage `screen:close_pass_history`, D-111 sections 3 and 6): builds one file per UTC day of pass events (a
prediction and its re-screen paired: same unordered pair within MATCH_S seconds, one to one, nearest first, ties the
smaller re-screened distance), for every day not yet frozen, into OUT/YYYY-MM-DD.json.br and .json.gz, and records
each day in screen.close_pass_history_day (never deleted: the index dataset is published from it and never drops a
day). A day is `open` until the re-screen's coverage passes its end, then `frozen` and never rewritten. Only days
whose content changed are written. scripts/export_app_csvs.py publishes the index as the optional
`close_pass_history_index` dataset; infra/state/sattrack_state.py uploads the day files before the pointer.

Deterministic: windows, set choice, matching and ids depend only on the run's start minute, the stored tables and the
element sets; ties are broken by catalogue number and GP_ID. Same inputs, same rows (tests:
pipeline/ingestion/tests/test_close_pass_history.py).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import shutil
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import screen_close_passes as scp  # noqa: E402

RESCREEN_LAG_H = 18            # D-111 decision 1 (O3): 75-83% of objects have a set dated after the pass by then
RESCREEN_MAX_H = 48            # D-111 decision 8 (owner: "48 hours recovery time instead of 24")
SUB_WINDOW_H = 24              # a catch-up runs as sub-windows of at most this, oldest first
BUDGET_FALLBACK_H = 6          # after two budget failures in a row: only the newest 6 hours
RESCREEN_BUDGET_S = 1200       # D-111 section 7: the screen's budget (workers stopped past it)
MATCH_S = 600                  # D-111 section 3: same pass = same pair within 600 s
RECHECK_HALF_S = 600           # the re-check looks +-10 minutes around the predicted moment
RECHECK_MAX_KM = 50.0          # D-111 decision 4: re-checked distance kept up to 50 km
RETENTION_DAYS = scp.RETENTION_DAYS
STORE_SOURCES = ("spacetrack_gp_history", "spacetrack_gp")
ELEMENT_RULE_VERSION = ("e1-v1: per object the earliest element set dated at or after the window end, else the newest; "
                        "ties the higher GP_ID; Space-Track sets from the orbit history store and this run's pull")
MATCH_RULE_VERSION = "m1-v1: same unordered pair within 600 s, one to one, nearest moment first, ties smaller distance"
DB = scp.DB_SCHEMA
DAY_SCHEMA = 1
PUBLISHED_STATE = ".state/close_pass_history_published.json"   # under DATA_DIR: sattrack_state.py pull's copy
DAY_FILE_DIR = "app_close_pass_history"   # under DATA_DIR: what sattrack_state.py uploads to app/close_passes/history/
# The one-off backfill (D-111 "Backfill (owner, 23 Dec 2026)", scripts/close_pass_backfill.py): its re-screen rows and run
# rows carry run ids with this prefix, so the scheduled stage's budget rule and "latest attempt" never read them, and
# the day files label them "re-screened (backfill)". Its plan (the span it fills) holds those days open until done.
BACKFILL_RUN_PREFIX = "backfill_"
BACKFILL_PLAN_TABLE = "close_pass_backfill_plan"
RECOVERED_PREDICTION_TABLE = "close_pass_backfill_prediction_source"
ELEMENT_FIELDS = {"MEAN_MOTION": "mean_motion", "ECCENTRICITY": "eccentricity", "INCLINATION": "inclination",
                  "RA_OF_ASC_NODE": "ra_of_asc_node", "ARG_OF_PERICENTER": "arg_of_pericenter",
                  "MEAN_ANOMALY": "mean_anomaly", "BSTAR": "bstar", "MEAN_MOTION_DOT": "mean_motion_dot",
                  "MEAN_MOTION_DDOT": "mean_motion_ddot"}
CATALOGUE_FIELDS = ("satcat_id", "object_name", "object_type", "operational_status", "owner_country",
                    "operator_group_name", "satellite_constellation_name", "flag_space_station", "launch_year",
                    "orbit_class")
GEOMETRY_FIELDS = ("epoch", "set_age_h", "height_km", "latitude", "longitude", "ground_heading_deg",
                   "position_ecef_km", "velocity_ecef_km_s", "error_class", "error_height_band", "error_age_bucket",
                   "error_p50_km", "error_p95_km")

# The page's wording (D-111 section 4, accepted 22 Dec 2026), carried in every day file.
WORDING = {
    "predicted": ("Worked out ahead of time from the public element sets SatTrack collected from Space-Track at "
                  "{element_pull_utc} UTC. It stays a prediction after the moment has passed."),
    "rescreened": ("Worked out again about a day later, from the element sets SatTrack had by then, most of them dated "
                   "after the pass. SatTrack collects element sets every 6 hours, so a more precise set from in "
                   "between, or the operator's own orbit data, could show a different distance. A re-screen is still "
                   "SGP4 on public element sets: a better estimate, not a measurement of what happened."),
    "rescreened_backfill": ("Re-screened (backfill): worked out later, in a one-off backfill, by the same method as the "
                            "daily re-screen, with the element sets SatTrack had collected by about 18 hours after the "
                            "pass."),
    "no_predictions": ("SatTrack kept no predictions before 18 December 2026, so passes before then have a re-screen "
                       "only, worked out in the backfill."),
    "caution": ("Public element sets must not be used for conjunction (collision) assessment. These close passes are "
                "SatTrack's own screening of them, not collision predictions. Orbital data: USSPACECOM via "
                "Space-Track.org."),
}

# ---- tables (schema screen; not dbt-managed, not raw_*: orphan cleanup leaves them) ----------------------------------
RESCREEN_OBJECT_STRUCT = scp.OBJECT_STRUCT[:-1] + (", gp_id BIGINT, flag_set_after_pass INTEGER, "
                                                   "flag_newer_than_prediction INTEGER)")
RESCREEN_COLUMNS = {
    "rescreen_run_id": "VARCHAR", "sub_window": "INTEGER", "window_start": "TIMESTAMP", "window_end": "TIMESTAMP",
    "element_pull_utc": "TIMESTAMP", "pass_key": "VARCHAR", "satcat_id_low": "INTEGER", "satcat_id_high": "INTEGER",
    "found_by": "VARCHAR", "outcome": "VARCHAR", "reason": "VARCHAR", "prediction_pass_key": "VARCHAR",
    "prediction_run_id": "VARCHAR", "moment_utc": "VARCHAR",
    "closest_utc": "VARCHAR", "miss_km": "DOUBLE", "relative_speed_km_s": "DOUBLE",
    "a": RESCREEN_OBJECT_STRUCT, "b": RESCREEN_OBJECT_STRUCT,
    **{k: "DOUBLE" for k in scp.DISTANCE_RANGE_FIELDS},
}
RUN_COLUMNS = {
    "rescreen_run_id": "VARCHAR", "sub_window": "INTEGER", "run_start": "TIMESTAMP", "element_pull_utc": "TIMESTAMP",
    "status": "VARCHAR", "reason": "VARCHAR", "window_start": "TIMESTAMP", "window_end": "TIMESTAMP",
    "lag_h": "DOUBLE", "catch_up_h": "DOUBLE", "gap_start": "TIMESTAMP", "gap_end": "TIMESTAMP",
    "covered_until_before": "TIMESTAMP", "covered_until_after": "TIMESTAMP", "objects_screened": "INTEGER",
    "passes_found": "INTEGER", "rechecks": "INTEGER", "not_rescreened": "INTEGER",
    "share_set_after_window_end": "DOUBLE", "element_rule_version": "VARCHAR", "screen_rules_version": "VARCHAR",
    "error_table_version": "VARCHAR", "match_rule_version": "VARCHAR", "workers": "INTEGER", "duration_s": "DOUBLE",
}
GAP_COLUMNS = {"gap_start": "TIMESTAMP", "gap_end": "TIMESTAMP", "recorded_by_run_id": "VARCHAR", "reason": "VARCHAR",
               "detail": "VARCHAR"}
COVERED_COLUMNS = {"covered_until": "TIMESTAMP", "updated_by_run_id": "VARCHAR"}
DAY_COLUMNS = {
    "day": "DATE", "status": "VARCHAR", "events": "INTEGER", "predicted": "INTEGER", "rescreened": "INTEGER",
    "sat_sat": "INTEGER", "sat_deb": "INTEGER", "deb_deb": "INTEGER", "predicted_h": "DOUBLE",
    "rescreened_h": "DOUBLE", "gap_h": "DOUBLE", "content_sha256": "VARCHAR", "br_sha256": "VARCHAR",
    "br_bytes": "INTEGER", "gz_sha256": "VARCHAR", "gz_bytes": "INTEGER", "updated_by_run_id": "VARCHAR",
    "frozen_by_run_id": "VARCHAR",
}


def _ddl(columns):
    return ", ".join(f"{k} {v}" for k, v in columns.items())


def ensure_tables(con):
    con.execute(f"create schema if not exists {DB}")
    scp.ensure_prediction_tables(con)
    con.execute(f"create table if not exists {DB}.close_pass_rescreen ({_ddl(RESCREEN_COLUMNS)})")
    con.execute(f"create table if not exists {DB}.close_pass_rescreen_run ({_ddl(RUN_COLUMNS)})")
    con.execute(f"create table if not exists {DB}.close_pass_rescreen_gap ({_ddl(GAP_COLUMNS)})")
    con.execute(f"create table if not exists {DB}.rescreen_covered_until ({_ddl(COVERED_COLUMNS)})")
    con.execute(f"create table if not exists {DB}.close_pass_history_day ({_ddl(DAY_COLUMNS)})")


def _has_table(con, name):
    return con.execute("select count(*) from duckdb_tables() where database_name = current_database() "
                       "and schema_name = ? and table_name = ?", [DB, name]).fetchone()[0] > 0


def _aware(t):
    return None if t is None else (t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc))


def _naive(t):
    return None if t is None else scp._utc_naive(t)


def _iso(t):
    return None if t is None else _aware(t).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ms(t):
    t = _aware(t)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def _insert(con, table, columns, rows):
    """scp.insert_rows with this module's struct types."""
    if not rows:
        return
    import tempfile
    spec = "{" + ", ".join(f"'{k}': '{v}'" for k, v in columns.items()) + "}"
    fd, path = tempfile.mkstemp(suffix=".jsonl")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps({k: scp._json_value(r.get(k)) for k in columns}, ensure_ascii=False,
                                    allow_nan=False) + "\n")
        con.execute(f"insert into {table} select * from read_json(?, format = 'newline_delimited', columns = {spec})",
                    [path.replace(chr(92), "/")])
    finally:
        os.unlink(path)


def _rows(con, sql, params=()):
    cur = con.execute(sql, list(params))
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


# ---- the window plan (O3, catch-up, gaps, the budget rule) -----------------------------------------------------------

def run_start_minute(t):
    return _aware(t).replace(second=0, microsecond=0)


def plan_windows(run_start, covered_until, recent_runs):
    """The re-screen plan for a run starting at `run_start`: a dict with
      first: True when there is no coverage yet (covered_until is set to the plan's end; nothing is re-screened);
      end: run_start's minute minus RESCREEN_LAG_H;
      windows: [(start, end), ...] consecutive sub-windows of at most SUB_WINDOW_H hours, oldest first;
      gap: (start, end, reason, detail) or None; catch_up_h: hours planned.
    `recent_runs`: the latest rows of screen.close_pass_rescreen_run, newest first (status, covered_until_before)."""
    end = run_start_minute(run_start) - timedelta(hours=RESCREEN_LAG_H)
    out = {"first": False, "end": end, "windows": [], "gap": None, "catch_up_h": 0.0}
    if covered_until is None:
        out["first"] = True
        return out
    covered_until = _aware(covered_until)
    if end <= covered_until:
        return out
    start = covered_until
    attempts = [r for r in recent_runs if r["status"] in ("ok", "budget", "skipped")][:2]
    stuck = len(attempts) == 2 and all(r["status"] == "budget" and _aware(r["covered_until_before"]) == covered_until
                                       for r in attempts)
    if stuck and end - start > timedelta(hours=BUDGET_FALLBACK_H):
        start = end - timedelta(hours=BUDGET_FALLBACK_H)
        out["gap"] = (covered_until, start, "budget_failed_twice",
                      "the re-screen ran out of its time budget in two runs in a row; only the newest "
                      f"{BUDGET_FALLBACK_H} hours were re-screened")
    elif end - start > timedelta(hours=RESCREEN_MAX_H):
        start = end - timedelta(hours=RESCREEN_MAX_H)
        last = ", ".join(f"{r['status']}" for r in recent_runs[:4]) or "no re-screen runs"
        out["gap"] = (covered_until, start, "more_than_48_h_uncovered",
                      f"more than {RESCREEN_MAX_H} hours were not re-screened (runs skipped or the stage did not "
                      f"finish; latest re-screen runs: {last}); only the newest {RESCREEN_MAX_H} hours were re-screened")
    t = start
    while t < end:
        nxt = min(end, t + timedelta(hours=SUB_WINDOW_H))
        out["windows"].append((t, nxt))
        t = nxt
    out["catch_up_h"] = round((end - start).total_seconds() / 3600.0, 3)
    return out


# ---- element sets (E1) -------------------------------------------------------------------------------------------

def choose_set(candidates, window_end):
    """E1: of one object's candidate sets (dicts with `epoch` (aware) and `gp_id` (int or None)), the earliest dated at
    or after `window_end`, else the newest; ties the higher GP_ID (None counts lowest). None when there are none."""
    if not candidates:
        return None
    gp = lambda c: -1 if c.get("gp_id") is None else int(c["gp_id"])  # noqa: E731
    after = [c for c in candidates if c["epoch"] >= window_end]
    if after:
        return min(after, key=lambda c: (c["epoch"], -gp(c)))
    return max(candidates, key=lambda c: (c["epoch"], gp(c)))


def _month_list(first, last):
    out, y, m = [], first.year, first.month
    while (y, m) <= (last.year, last.month):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def store_files(store_dirs, months):
    """{(y, m): [parquet files]} of STORE_SOURCES in the given store folders."""
    out = {}
    for y, m in months:
        files = []
        for d in store_dirs:
            for src in STORE_SOURCES:
                files += sorted((Path(d) / src / f"year={y}" / f"month={m:02d}").glob("*.parquet"))
        out[(y, m)] = files
    return out


def store_dirs_for(data_dir, environ=os.environ):
    """(store folders, None) for the re-screen's element sets, or (None, reason) when the store's recent months were
    not downloaded: in a run with the bucket (GitHub), pipeline.yml's `orbit_history_monthly.py fetch --mode recent`
    writes orbit_history_cache/recent_plan.json only when its downloads succeeded; a laptop run reads the local store."""
    cache = Path(data_dir) / "orbit_history_cache"
    if (cache / "recent_plan.json").exists():
        return [cache / "store"], None
    if environ.get("SATTRACK_S3_BUCKET"):
        return None, "the orbit history store's recent months were not downloaded before the run (no recent plan)"
    return [Path(data_dir) / "orbit_history"], None


def check_store_months(files_by_month, run_start):
    """None when every month before the run's own month has store files, else the reason (the stage skips)."""
    missing = [f"{y}-{m:02d}" for (y, m), files in sorted(files_by_month.items())
               if not files and (y, m) != (run_start.year, run_start.month)]
    return f"no orbit history store files for {', '.join(missing)}" if missing else None


def candidate_sets(con, files, raw_table_exists, lo, hi):
    """Per satcat_id, at most two candidate sets (the earliest dated at or after each window end is chosen in Python;
    here every set with an epoch in [lo, hi] is read). Returns {satcat_id: [set dicts]} with Space-Track's element
    fields, epoch (aware) and gp_id. Duplicate GP_IDs (the store's write-once files may repeat one) are read once."""
    parts = []
    if files:
        paths = "[" + ", ".join("'" + Path(f).as_posix().replace("'", "''") + "'" for f in files) + "]"
        parts.append(f"select NORAD_CAT_ID::integer as satcat_id, GP_ID::bigint as gp_id, EPOCH::timestamp as epoch, "
                     + ", ".join(f"{k}::double as {k}" for k in ELEMENT_FIELDS)
                     + f" from read_parquet({paths}, union_by_name = true)")
    if raw_table_exists:
        parts.append("select try_cast(nullif(trim(NORAD_CAT_ID), '') as integer) as satcat_id, "
                     "try_cast(nullif(trim(GP_ID), '') as bigint) as gp_id, "
                     "try_cast(nullif(trim(EPOCH), '') as timestamp) as epoch, "
                     + ", ".join(f"try_cast(nullif(trim({k}), '') as double) as {k}" for k in ELEMENT_FIELDS)
                     + " from raw_spacetrack.gp")
    if not parts:
        return {}
    sql = (f"with u as ({' union all '.join(parts)}) "
           "select * from u where satcat_id is not null and epoch is not null and gp_id is not null "
           f"and epoch >= ? and epoch <= ? and {' and '.join(f'{k} is not null' for k in ELEMENT_FIELDS)} "
           "qualify row_number() over (partition by gp_id order by epoch) = 1 order by satcat_id, epoch, gp_id")
    out = {}
    for r in _rows(con, sql, [_naive(lo), _naive(hi)]):
        r["epoch"] = _aware(r["epoch"])
        out.setdefault(int(r["satcat_id"]), []).append(r)
    return out


def chosen_records(records, sets_by_id, window_end):
    """The objects records with each one's element fields replaced by its E1 set (the record's own set counts as a
    candidate, without a GP_ID, unless a store set has the same epoch). Adds gp_id."""
    out = []
    for r in records:
        cands = list(sets_by_id.get(int(r["satcat_id"]), []))
        if r.get("epoch") is not None:
            own = {"epoch": scp.parse_epoch(r["epoch"]), "gp_id": None,
                   **{k: r.get(v) for k, v in ELEMENT_FIELDS.items()}}
            if all(c["epoch"] != own["epoch"] for c in cands):
                cands.append(own)
        c = choose_set(cands, window_end)
        rec = dict(r)
        if c is None:
            rec["gp_id"] = None
            out.append(rec)
            continue
        rec["gp_id"] = c["gp_id"]
        rec["epoch"] = c["epoch"].strftime("%Y-%m-%dT%H:%M:%S.%f")
        for k, v in ELEMENT_FIELDS.items():
            rec[v] = c[k]
        out.append(rec)
    return out


def screenable(r, age_at):
    """None if the forward screen's object rules keep this record at `age_at`, else the reason it is left out."""
    if r.get("epoch") is None or r.get("mean_motion") in (None, 0):
        return "no_set_within_10_days"
    try:
        per, _ = scp.perigee_apogee(r)
    except (TypeError, ValueError, ZeroDivisionError):
        return "no_set_within_10_days"
    if per >= scp.LEO_PERIGEE_KM:
        return "not_in_low_orbit"
    if (age_at - scp.parse_epoch(r["epoch"])).total_seconds() / 86400.0 > scp.MAX_SET_AGE_DAYS:
        return "no_set_within_10_days"
    return None


# ---- predictions: the one the page shows, and pairing ----------------------------------------------------------------

def _t(p):
    return scp.parse_utc(p["closest_utc"])


def _pair(p):
    return tuple(sorted((int(p["a"]["satcat_id"]), int(p["b"]["satcat_id"]))))


def shown_predictions(predictions, runs):
    """The prediction shown for each past pass (D-111 section 1): a pass is shown from the run whose forward window
    covers its moment and that started last before it (any later-starting run that covers it replaces it). Of two
    shown predictions of the same pair within MATCH_S seconds (a pass at a run boundary, predicted by both), the later
    run's is kept. `runs`: rows of close_pass_prediction_run."""
    starts = {r["run_id"]: _aware(r["window_start"]) for r in runs}
    windows = sorted((_aware(r["window_start"]), _aware(r["window_start"]) + timedelta(hours=r["window_hours"]),
                      r["run_id"]) for r in runs)
    shown = []
    for p in predictions:
        t, own = _t(p), starts.get(p["run_id"])
        if own is None:
            continue
        if any(own < ws <= t < we for ws, we, _ in windows):
            continue    # a later run covered this moment: its prediction (or its finding nothing) is the last one
        shown.append(p)
    shown.sort(key=lambda p: (starts[p["run_id"]], _t(p), _pair(p)), reverse=True)   # later runs first
    kept, by_pair = [], {}
    for p in shown:
        if any(abs((_t(p) - _t(q)).total_seconds()) <= MATCH_S for q in by_pair.get(_pair(p), [])):
            continue
        by_pair.setdefault(_pair(p), []).append(p)
        kept.append(p)
    kept.sort(key=lambda p: (p["closest_utc"], _pair(p)))
    return kept


def match(predictions, rescreens):
    """One-to-one pairing (D-111 section 3): same unordered pair, closest moments within MATCH_S seconds, nearest
    moment first, ties the smaller re-screened distance (then the keys, so the result never depends on input order).
    Returns ({prediction pass_key: rescreen pass_key}, unmatched prediction keys, unmatched rescreen keys)."""
    by_pair = {}
    for s in rescreens:
        by_pair.setdefault(_pair(s), []).append(s)
    edges = []
    for p in predictions:
        for s in by_pair.get(_pair(p), []):
            dt = abs((_t(p) - _t(s)).total_seconds())
            if dt <= MATCH_S:
                edges.append((dt, s["miss_km"], p["pass_key"], s["pass_key"]))
    edges.sort()
    pm, sm = {}, set()
    for _, _, pk, sk in edges:
        if pk in pm or sk in sm:
            continue
        pm[pk] = sk
        sm.add(sk)
    return (pm, [p["pass_key"] for p in predictions if p["pass_key"] not in pm],
            [s["pass_key"] for s in rescreens if s["pass_key"] not in sm])


# ---- the re-check: one pair near its predicted moment ----------------------------------------------------------------

def recheck(ra, rb, start, jd0, t_pred_s):
    """The closest moment of one pair within +-RECHECK_HALF_S seconds of `t_pred_s` (seconds after `start`), with the
    chosen element sets: (record, None), or (None, reason) for 'beyond_50_km' or 'no_minimum_in_interval'."""
    sa, sb = scp.satrec_from_omm(ra), scp.satrec_from_omm(rb)
    ts = np.arange(t_pred_s - RECHECK_HALF_S, t_pred_s + RECHECK_HALF_S + 0.5, 1.0)
    e1, r1, _ = sa.sgp4_array(np.full(ts.shape, jd0), ts / 86400.0)
    e2, r2, _ = sb.sgp4_array(np.full(ts.shape, jd0), ts / 86400.0)
    d = np.linalg.norm(r2 - r1, axis=1)
    d[(e1 != 0) | (e2 != 0)] = np.inf
    k = int(np.argmin(d))
    if not np.isfinite(d[k]) or k == 0 or k == len(ts) - 1:
        return None, "no_minimum_in_interval"
    got = scp.refine(sa, sb, jd0, float(ts[k]))
    if got is None:
        return None, "no_minimum_in_interval"
    t, pa, va, pb, vb = got
    if abs(t - t_pred_s) > RECHECK_HALF_S:
        return None, "no_minimum_in_interval"
    miss = float(np.linalg.norm(pb - pa))
    if miss > RECHECK_MAX_KM:
        return None, "beyond_50_km"
    vrel = float(np.linalg.norm(vb - va))
    return scp._record(ra, rb, start, jd0, t, miss, vrel, pa, va, pb, vb), None


def _jd(start):
    jd0, fr0 = scp.jday(start.year, start.month, start.day, start.hour, start.minute,
                        start.second + start.microsecond / 1e6)
    return jd0 + fr0


def _obj_flags(obj, rec, when, pred_obj):
    """A re-screened object: the record's object facts plus gp_id and the two flags (D-111 section 2)."""
    out = dict(obj)
    out["gp_id"] = rec.get("gp_id")
    out["flag_set_after_pass"] = int(scp.parse_epoch(rec["epoch"]) > when)
    if pred_obj is None:
        out["flag_newer_than_prediction"] = None
    else:   # epochs as the records carry them, to the second (the same set gives 0)
        out["flag_newer_than_prediction"] = int(rec["epoch"][:19] > pred_obj["epoch"][:19])
    return out


def _pred_obj(pred, satcat_id):
    if pred is None:
        return None
    return pred["a"] if int(pred["a"]["satcat_id"]) == satcat_id else pred["b"]


# ---- the re-screen of one sub-window ---------------------------------------------------------------------------------

def rescreen_window(records, ws, we, predictions_in_window, previous_rows, workers, budget_s, screen_fn, log):
    """Screen [ws, we) (plus MATCH_S seconds past the end, for matching only) with the E1 records, pair the window's
    shown predictions, and re-check the unmatched ones. Returns (rows, counts). Raises TimeoutError past the budget."""
    hours = (we - ws).total_seconds() / 3600.0
    fn = screen_fn or scp.screen_parallel
    passes, screened = fn(records, ws, hours + MATCH_S / 3600.0, workers=workers, scope=scp.STAGE_SCOPE,
                          budget_s=budget_s, log=log, age_at=we)
    by_id = {int(r["satcat_id"]): r for r in records}
    for p in passes:
        p["pass_key"] = scp.pass_key(p)
    inside = [p for p in passes if _t(p) < we]
    margin = [p for p in passes if _t(p) >= we]
    pm, unmatched, _ = match(predictions_in_window, inside + margin + previous_rows)
    pred_by_key = {p["pass_key"]: p for p in predictions_in_window}
    matched_pred = {sk: pred_by_key[pk] for pk, sk in pm.items()}
    rows = []
    for p in inside:
        pred = matched_pred.get(p["pass_key"])
        when = _t(p)
        rec_a, rec_b = by_id[int(p["a"]["satcat_id"])], by_id[int(p["b"]["satcat_id"])]
        lo, hi = _pair(p)
        rows.append({**p, "found_by": "screen", "outcome": "within_threshold", "reason": None,
                     "prediction_pass_key": pred["pass_key"] if pred else None,
                     "prediction_run_id": pred["run_id"] if pred else None, "moment_utc": p["closest_utc"],
                     "satcat_id_low": lo, "satcat_id_high": hi,
                     "a": _obj_flags(p["a"], rec_a, when, _pred_obj(pred, int(p["a"]["satcat_id"]))),
                     "b": _obj_flags(p["b"], rec_b, when, _pred_obj(pred, int(p["b"]["satcat_id"])))})
    jd0 = _jd(ws)
    rechecks = not_rescreened = 0
    for pk in unmatched:
        pred = pred_by_key[pk]
        lo, hi = _pair(pred)
        base = {"found_by": "recheck", "prediction_pass_key": pk, "prediction_run_id": pred["run_id"],
                "moment_utc": pred["closest_utc"], "satcat_id_low": lo, "satcat_id_high": hi, "pass_key": pk,
                "closest_utc": None, "miss_km": None, "relative_speed_km_s": None, "a": None, "b": None}
        missing = [s for s in (lo, hi) if s not in by_id]
        why = "catalogue_number_gone" if missing else (screenable(by_id[lo], we) or screenable(by_id[hi], we))
        if why:
            rows.append({**base, "outcome": "not_rescreened", "reason": why})
            not_rescreened += 1
            continue
        ra, rb = by_id[int(pred["a"]["satcat_id"])], by_id[int(pred["b"]["satcat_id"])]
        got, why = recheck(ra, rb, ws, jd0, (_t(pred) - ws).total_seconds())
        rechecks += 1
        if got is None:
            rows.append({**base, "outcome": "no_close_approach", "reason": why})
            continue
        when = _t(got)
        got["pass_key"] = scp.pass_key(got)
        rows.append({**base, **got, "pass_key": got["pass_key"],
                     "outcome": "within_threshold" if got["miss_km"] < scp.THRESHOLD_KM else "farther", "reason": None,
                     "a": _obj_flags(got["a"], ra, when, _pred_obj(pred, int(ra["satcat_id"]))),
                     "b": _obj_flags(got["b"], rb, when, _pred_obj(pred, int(rb["satcat_id"])))})
    rows.sort(key=lambda r: (r["moment_utc"], r["satcat_id_low"], r["satcat_id_high"], r["found_by"]))
    screened_ids = [r for r in records if screenable(r, we) is None]
    share = (sum(scp.parse_epoch(r["epoch"]) >= we for r in screened_ids) / len(screened_ids)) if screened_ids else None
    return rows, {"objects_screened": screened, "passes_found": len(inside), "rechecks": rechecks,
                  "not_rescreened": not_rescreened, "share": None if share is None else round(share, 4)}


# ---- reading the stored history ---------------------------------------------------------------------------------------

def covered_until(con):
    if not _has_table(con, "rescreen_covered_until"):
        return None
    row = con.execute(f"select covered_until from {DB}.rescreen_covered_until").fetchall()
    if len(row) > 1:
        raise LookupError(f"{DB}.rescreen_covered_until holds {len(row)} rows, expected at most 1")
    return _aware(row[0][0]) if row else None


def recent_runs(con, n=6):
    if not _has_table(con, "close_pass_rescreen_run"):
        return []
    return _rows(con, f"select status, covered_until_before, rescreen_run_id from {DB}.close_pass_rescreen_run "
                      "where not starts_with(rescreen_run_id, ?) order by run_start desc, sub_window desc limit ?",
                 [BACKFILL_RUN_PREFIX, n])


def prediction_runs(con):
    if not _has_table(con, "close_pass_prediction_run"):
        return []
    return _rows(con, f"select * from {DB}.close_pass_prediction_run order by window_start, run_id")


def predictions_between(con, lo, hi):
    if not _has_table(con, "close_pass_prediction"):
        return []
    return _rows(con, f"select * from {DB}.close_pass_prediction where closest_utc >= ? and closest_utc < ? "
                      "order by closest_utc, pass_key, run_id", [_ms(lo), _ms(hi)])


def rescreen_rows_between(con, lo, hi):
    if not _has_table(con, "close_pass_rescreen"):
        return []
    return _rows(con, f"select * from {DB}.close_pass_rescreen where moment_utc >= ? and moment_utc < ? "
                      "order by moment_utc, satcat_id_low, satcat_id_high, found_by, rescreen_run_id", [_ms(lo), _ms(hi)])


def _shown_in(con, lo, hi):
    """The shown predictions with moments in [lo, hi) (read with a margin, so the boundary rule sees its neighbours)."""
    runs = prediction_runs(con)
    preds = predictions_between(con, lo - timedelta(seconds=MATCH_S), hi + timedelta(seconds=MATCH_S))
    return [p for p in shown_predictions(preds, runs) if lo <= _t(p) < hi]


# ---- the stage -----------------------------------------------------------------------------------------------------

def _run_row(**kw):
    row = dict.fromkeys(RUN_COLUMNS)
    row.update(element_rule_version=ELEMENT_RULE_VERSION, screen_rules_version=scp.screen_rules_version(),
               match_rule_version=MATCH_RULE_VERSION, lag_h=RESCREEN_LAG_H)
    row.update(kw)
    return row


def _record_run_only(con, row):
    """A run row on its own (a skip or a budget failure): nothing else changes."""
    con.execute("begin transaction")
    try:
        ensure_tables(con)
        _insert(con, f"{DB}.close_pass_rescreen_run", RUN_COLUMNS, [row])
        con.execute("commit")
    except BaseException:
        con.execute("rollback")
        raise


def _commit_window(con, rows, run_row, new_covered, gap, run_id):
    """One sub-window's transaction: its rows, its run row, the gap (first sub-window only), the new covered_until and
    the retention rule, all or nothing."""
    con.execute("begin transaction")
    try:
        ensure_tables(con)
        before = covered_until(con)
        if before is not None and _aware(run_row["covered_until_before"]) != before:
            raise RuntimeError("covered_until moved under the stage")
        _insert(con, f"{DB}.close_pass_rescreen", RESCREEN_COLUMNS, rows)
        if gap is not None:
            _insert(con, f"{DB}.close_pass_rescreen_gap", GAP_COLUMNS, [{
                "gap_start": gap[0], "gap_end": gap[1], "recorded_by_run_id": run_id, "reason": gap[2],
                "detail": gap[3]}])
        _insert(con, f"{DB}.close_pass_rescreen_run", RUN_COLUMNS, [run_row])
        con.execute(f"delete from {DB}.rescreen_covered_until")
        _insert(con, f"{DB}.rescreen_covered_until", COVERED_COLUMNS,
                [{"covered_until": new_covered, "updated_by_run_id": run_id}])
        cutoff = new_covered - timedelta(days=RETENTION_DAYS)
        con.execute(f"delete from {DB}.close_pass_rescreen where moment_utc < ?", [_ms(cutoff)])
        con.execute(f"delete from {DB}.close_pass_rescreen_run where window_end < ? or "
                    "(window_end is null and run_start < ?)", [_naive(cutoff), _naive(cutoff)])
        con.execute(f"delete from {DB}.close_pass_rescreen_gap where gap_end < ?", [_naive(cutoff)])
        n = con.execute(f"select count(*) from {DB}.close_pass_rescreen where rescreen_run_id = ? and sub_window = ?",
                        [run_id, run_row["sub_window"]]).fetchone()[0]
        if n != len(rows):
            raise RuntimeError(f"stored {n} re-screen rows, expected {len(rows)}")
        con.execute("commit")
    except BaseException:
        con.execute("rollback")
        raise


def _raw_gp_exists(con):
    return con.execute("select count(*) from duckdb_tables() where database_name = current_database() "
                       "and schema_name = 'raw_spacetrack' and table_name = 'gp'").fetchone()[0] > 0


def run_rescreen(db, run_id, run_start, element_pull_utc=None, workers=None, budget_s=RESCREEN_BUDGET_S,
                 data_dir=None, screen_fn=None, records_fn=None, log=print, environ=os.environ):
    """The pipeline step. Returns a stage dict for the run log. Never raises: an error leaves the stored history as it
    was and returns status 'warn' with the reason."""
    t0 = time.time()
    stage = {"stage": "screen:close_pass_rescreen", "status": "ok"}
    run_start = run_start_minute(run_start)
    workers = workers or int(environ.get("SATTRACK_CLOSE_PASS_WORKERS") or min(scp.DEFAULT_WORKERS, os.cpu_count() or 1))
    try:
        export_mod, connect = scp._pipeline_imports()
        if data_dir is None:
            from sattrack_ingest.config import DATA_DIR
            data_dir = DATA_DIR
        with connect(db) as con:
            cu = covered_until(con)
            plan = plan_windows(run_start, cu, recent_runs(con))
            common = dict(rescreen_run_id=run_id, run_start=run_start, element_pull_utc=element_pull_utc,
                          workers=workers, catch_up_h=plan["catch_up_h"])
            if plan["first"]:
                _commit_window(con, [], _run_row(**common, sub_window=0, status="started", covered_until_before=None,
                                                 covered_until_after=plan["end"],
                                                 reason="first run: history starts here", duration_s=0.0),
                               plan["end"], None, run_id)
                stage.update(detail="first run: coverage starts", covered_until=_iso(plan["end"]))
                stage["duration_s"] = round(time.time() - t0, 1)
                return stage
            if not plan["windows"]:
                stage.update(detail="nothing due", covered_until=_iso(cu))
                stage["duration_s"] = round(time.time() - t0, 1)
                return stage
            dirs, why = store_dirs_for(data_dir, environ)
            ws0, we_last = plan["windows"][0][0], plan["windows"][-1][1]
            files = store_files(dirs, _month_list(ws0 - timedelta(days=scp.MAX_SET_AGE_DAYS + 1), run_start)) if dirs else {}
            why = why or check_store_months(files, run_start)
            if why:
                _record_run_only(con, _run_row(**common, sub_window=0, status="skipped", reason=why,
                                               window_start=ws0, window_end=we_last, covered_until_before=cu,
                                               covered_until_after=cu, duration_s=round(time.time() - t0, 1)))
                stage.update(status="warn", reason=why, detail="re-screen skipped; the next run catches up")
                stage["duration_s"] = round(time.time() - t0, 1)
                return stage
            records = records_fn() if records_fn else scp.records_from_db(con, export_mod)
            sets = candidate_sets(con, [f for fs in files.values() for f in fs], _raw_gp_exists(con),
                                  ws0 - timedelta(days=scp.MAX_SET_AGE_DAYS + 1), run_start)
            done, total_rows = [], 0
            prev_cu = cu
            for k, (ws, we) in enumerate(plan["windows"]):
                t1 = time.time()
                remaining = None if budget_s is None else budget_s - (time.time() - t0)
                gap = plan["gap"] if k == 0 else None
                row = _run_row(**common, sub_window=k, window_start=ws, window_end=we, covered_until_before=prev_cu,
                               gap_start=gap[0] if gap else None, gap_end=gap[1] if gap else None)
                try:
                    if remaining is not None and remaining <= 0:
                        raise TimeoutError("close-pass re-screen: no budget left for this sub-window")
                    recs = chosen_records(records, sets, we)
                    preds = _shown_in(con, ws, we)
                    previous = [r for r in rescreen_rows_between(con, ws - timedelta(seconds=MATCH_S), ws)
                                if r["found_by"] == "screen"]
                    rows, counts = rescreen_window(recs, ws, we, preds, previous, workers, remaining, screen_fn, log)
                except TimeoutError as exc:
                    _record_run_only(con, {**row, "status": "budget", "reason": str(exc)[:300],
                                           "covered_until_after": prev_cu, "duration_s": round(time.time() - t1, 1)})
                    stage.update(status="warn", reason=f"TimeoutError: {exc}",
                                 detail=f"{len(done)} of {len(plan['windows'])} sub-windows re-screened; "
                                        "the next run carries on")
                    break
                for r in rows:
                    r.update(rescreen_run_id=run_id, sub_window=k, window_start=ws, window_end=we,
                             element_pull_utc=element_pull_utc)
                row.update(status="ok", covered_until_after=we, objects_screened=counts["objects_screened"],
                           passes_found=counts["passes_found"], rechecks=counts["rechecks"],
                           not_rescreened=counts["not_rescreened"], share_set_after_window_end=counts["share"],
                           error_table_version=scp.error_table()[1], duration_s=round(time.time() - t1, 1))
                _commit_window(con, rows, row, we, gap, run_id)
                prev_cu = we
                total_rows += len(rows)
                done.append({"window_start": _iso(ws), "window_end": _iso(we), **counts})
        stage.update(sub_windows=done, rows=total_rows, covered_until=_iso(prev_cu), workers=workers,
                     gap=None if plan["gap"] is None else {"start": _iso(plan["gap"][0]), "end": _iso(plan["gap"][1]),
                                                           "reason": plan["gap"][2]})
    except Exception as exc:  # noqa: BLE001 - reported; the stored history is as it was
        stage.update(status="warn", reason=f"{type(exc).__name__}: {str(exc)[:300]}",
                     detail="re-screen not stored; the next run catches up")
    stage["duration_s"] = round(time.time() - t0, 1)
    return stage


# ---- the backfill's footprint (scripts/close_pass_backfill.py) ------------------------------------------------------

def backfill_plan(con):
    """(plan_from, plan_until) of the one-off backfill, or None when there is none."""
    if not _has_table(con, BACKFILL_PLAN_TABLE):
        return None
    rows = con.execute(f"select plan_from, plan_until from {DB}.{BACKFILL_PLAN_TABLE}").fetchall()
    if len(rows) > 1:
        raise LookupError(f"{DB}.{BACKFILL_PLAN_TABLE} holds {len(rows)} rows, expected at most 1")
    return (_aware(rows[0][0]), _aware(rows[0][1])) if rows else None


def backfill_done_intervals(con):
    """The spans the backfill has finished: its ok re-screen windows and the gaps it recorded."""
    out = []
    if _has_table(con, "close_pass_rescreen_run"):
        out += [(_aware(a), _aware(b)) for a, b in con.execute(
            f"select window_start, window_end from {DB}.close_pass_rescreen_run where status = 'ok' "
            "and starts_with(rescreen_run_id, ?)", [BACKFILL_RUN_PREFIX]).fetchall()]
    if _has_table(con, "close_pass_rescreen_gap"):
        out += [(_aware(a), _aware(b)) for a, b in con.execute(
            f"select gap_start, gap_end from {DB}.close_pass_rescreen_gap where starts_with(recorded_by_run_id, ?)",
            [BACKFILL_RUN_PREFIX]).fetchall()]
    return out


def backfill_pending(con, lo, hi):
    """True when [lo, hi) overlaps the backfill's plan and the backfill has not finished that overlap: such a day stays
    open (never frozen) until the backfill has re-screened it or recorded it as a gap."""
    plan = backfill_plan(con)
    if plan is None:
        return False
    a, b = max(lo, plan[0]), min(hi, plan[1])
    if a >= b:
        return False
    need = round((b - a).total_seconds() / 3600.0, 3)
    return _intervals_hours(backfill_done_intervals(con), a, b) < need


def recovered_runs(con):
    """{run_id: generated_at} of the predictions the backfill recovered from earlier published files."""
    if not _has_table(con, RECOVERED_PREDICTION_TABLE):
        return {}
    return {r: g for r, g in con.execute(f"select run_id, generated_at from {DB}.{RECOVERED_PREDICTION_TABLE}").fetchall()}


# ---- day files (D-111 sections 3 and 6) ------------------------------------------------------------------------------

def _group(a, b):
    """The page's three groups (static/viewer/close_passes.js GROUPS): a satellite is a PAYLOAD."""
    n = sum((o.get("object_type") or "").upper() == "PAYLOAD" for o in (a, b))
    return ("deb_deb", "sat_deb", "sat_sat")[n]


def _catalogue(obj):
    return {k: obj.get(k) for k in CATALOGUE_FIELDS}


def _part_obj(obj, extra=()):
    return {k: obj.get(k) for k in GEOMETRY_FIELDS + tuple(extra)}


def _predicted_part(p, recovered=None):
    """`recovered`: {run_id: generated_at} of predictions the backfill recovered from earlier published files."""
    lo = _pair(p)[0]
    a, b = (p["a"], p["b"]) if int(p["a"]["satcat_id"]) == lo else (p["b"], p["a"])
    rec = (recovered or {}).get(p["run_id"], ...)
    return {"pass_key": p["pass_key"], "run_id": p["run_id"], "element_pull_utc": _iso(p.get("element_pull_utc")),
            "prediction_source": "stored_by_run" if rec is ... else "recovered_from_published_file",
            "generated_at": None if rec is ... else rec,
            "lead_h": p.get("lead_h"), "closest_utc": p["closest_utc"], "miss_km": p["miss_km"],
            "relative_speed_km_s": p["relative_speed_km_s"], **{k: p.get(k) for k in scp.DISTANCE_RANGE_FIELDS},
            "a": _part_obj(a), "b": _part_obj(b)}


def _rescreened_part(s):
    out = {"pass_key": s["pass_key"], "rescreen_run_id": s["rescreen_run_id"],
           "method": "backfill" if str(s["rescreen_run_id"]).startswith(BACKFILL_RUN_PREFIX) else "scheduled",
           "element_pull_utc": _iso(s.get("element_pull_utc")), "found_by": s["found_by"], "outcome": s["outcome"],
           "reason": s.get("reason"), "window_start": _iso(s["window_start"]), "window_end": _iso(s["window_end"]),
           "closest_utc": s.get("closest_utc"), "miss_km": s.get("miss_km"),
           "relative_speed_km_s": s.get("relative_speed_km_s"), **{k: s.get(k) for k in scp.DISTANCE_RANGE_FIELDS},
           "a": None, "b": None}
    if s.get("a") is not None:
        lo = s["satcat_id_low"]
        a, b = (s["a"], s["b"]) if int(s["a"]["satcat_id"]) == lo else (s["b"], s["a"])
        extra = ("gp_id", "flag_set_after_pass", "flag_newer_than_prediction")
        out["a"], out["b"] = _part_obj(a, extra), _part_obj(b, extra)
    return out


def _intervals_hours(intervals, lo, hi):
    """Hours of [lo, hi) covered by the union of intervals."""
    cut = sorted((max(a, lo), min(b, hi)) for a, b in intervals if b > lo and a < hi)
    total, cur_a, cur_b = 0.0, None, None
    for a, b in cut:
        if cur_b is None or a > cur_b:
            if cur_b is not None:
                total += (cur_b - cur_a).total_seconds()
            cur_a, cur_b = a, b
        else:
            cur_b = max(cur_b, b)
    if cur_b is not None:
        total += (cur_b - cur_a).total_seconds()
    return round(total / 3600.0, 3)


def _latest_rescreen_rows(rows, windows):
    """Of re-screen rows, those from the latest run covering their moment (a backfill or method change appends a later
    re-screen of a moment; the page shows the latest). `windows`: (start, end, run_start, run_id, sub_window) of ok runs."""
    out = []
    for r in rows:
        t = scp.parse_utc(r["moment_utc"])
        cover = [w for w in windows if w[0] <= t < w[1]]
        if not cover:
            continue
        best = max(cover, key=lambda w: (w[2], w[3], w[4]))
        if (best[3], best[4]) == (r["rescreen_run_id"], r["sub_window"]):
            out.append(r)
    return out


def build_events(con, lo, hi):
    """Pass events with moments in [lo, hi), each {event_id, closest_utc, group, a, b, predicted, rescreened,
    rescreen_state, rescreen_note}; matched over [lo - 1 h, hi + 1 h] so a pass on the edge pairs as in the middle."""
    span_lo, span_hi = lo - timedelta(hours=1), hi + timedelta(hours=1)
    preds = _shown_in(con, span_lo, span_hi)
    runs = _rows(con, f"select window_start, window_end, run_start, rescreen_run_id, sub_window "
                      f"from {DB}.close_pass_rescreen_run where status = 'ok'") if _has_table(con, "close_pass_rescreen_run") else []
    windows = [(_aware(r["window_start"]), _aware(r["window_end"]), _aware(r["run_start"]), r["rescreen_run_id"],
                r["sub_window"]) for r in runs]
    rs = _latest_rescreen_rows(rescreen_rows_between(con, span_lo, span_hi), windows)
    cu = covered_until(con)
    gaps = [(_aware(g["gap_start"]), _aware(g["gap_end"]), g["reason"])
            for g in (_rows(con, f"select * from {DB}.close_pass_rescreen_gap") if _has_table(con, "close_pass_rescreen_gap") else [])]
    by_pred = {r["prediction_pass_key"]: r for r in rs if r["found_by"] == "recheck"}
    screen_rows = [r for r in rs if r["found_by"] == "screen"]
    for r in screen_rows:
        r["a"]["satcat_id"], r["b"]["satcat_id"] = int(r["a"]["satcat_id"]), int(r["b"]["satcat_id"])
    recovered = recovered_runs(con)
    plan, done_iv = backfill_plan(con), backfill_done_intervals(con)
    pending = lambda t: plan is not None and plan[0] <= t < plan[1] and not any(a <= t < b for a, b in done_iv)  # noqa: E731
    free = [p for p in preds if p["pass_key"] not in by_pred]
    pm, _, unmatched_s = match(free, screen_rows)
    s_by_key = {r["pass_key"]: r for r in screen_rows}
    events = []
    for p in preds:
        s = by_pred.get(p["pass_key"]) or s_by_key.get(pm.get(p["pass_key"]))
        events.append((p, s))
    for sk in unmatched_s:
        events.append((None, s_by_key[sk]))
    out = []
    for p, s in events:
        moment = _t(p) if p else _t(s)
        if not (lo <= moment < hi):
            continue
        facts = p or s
        lo_id = _pair(facts)[0]
        a, b = (facts["a"], facts["b"]) if int(facts["a"]["satcat_id"]) == lo_id else (facts["b"], facts["a"])
        if s is not None:
            state, note = ("not_rescreened", s["reason"]) if s["outcome"] == "not_rescreened" else ("rescreened", None)
        elif pending(moment):
            state, note = "due", None     # the backfill has not reached this moment yet
        elif cu is None or moment >= cu:
            state, note = "due", None
        else:
            inside = [g for g in gaps if g[0] <= moment < g[1]]
            state, note = ("gap", inside[0][2]) if inside else ("not_rescreened", "not_found")
        out.append({"event_id": p["pass_key"] if p else s["pass_key"], "closest_utc": (p or s)["closest_utc"],
                    "group": _group(a, b), "a": _catalogue(a), "b": _catalogue(b),
                    "predicted": _predicted_part(p, recovered) if p else None,
                    "rescreened": _rescreened_part(s) if s else None,
                    "rescreen_state": state, "rescreen_note": note,
                    "rescreen_due_after_utc": _iso(moment + timedelta(hours=RESCREEN_LAG_H))
                    if state == "due" and not pending(moment) else None})
    out.sort(key=lambda e: (e["closest_utc"], e["event_id"]))
    return out


def day_document(con, day, status, events):
    lo = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    hi = lo + timedelta(days=1)
    pruns = prediction_runs(con)
    pred_iv = [(_aware(r["window_start"]), _aware(r["window_start"]) + timedelta(hours=r["window_hours"])) for r in pruns]
    rruns = _rows(con, f"select * from {DB}.close_pass_rescreen_run") if _has_table(con, "close_pass_rescreen_run") else []
    ok = [r for r in rruns if r["status"] == "ok"]
    res_iv = [(_aware(r["window_start"]), _aware(r["window_end"])) for r in ok]
    gaps = _rows(con, f"select * from {DB}.close_pass_rescreen_gap order by gap_start") \
        if _has_table(con, "close_pass_rescreen_gap") else []
    day_gaps = [{"start": _iso(max(_aware(g["gap_start"]), lo)), "end": _iso(min(_aware(g["gap_end"]), hi)),
                 "reason": g["reason"], "detail": g["detail"]}
                for g in gaps if _aware(g["gap_end"]) > lo and _aware(g["gap_start"]) < hi]
    cu = covered_until(con)
    scheduled = [r for r in rruns if not str(r["rescreen_run_id"]).startswith(BACKFILL_RUN_PREFIX)]
    latest = sorted(scheduled, key=lambda r: (_aware(r["run_start"]), r["sub_window"]))[-1:] if scheduled else []
    overlaps = lambda a, b: a < hi and b > lo  # noqa: E731
    errs = sorted({r["error_table_version"] for r, (a, b) in zip(pruns, pred_iv)
                   if r.get("error_table_version") and overlaps(a, b)} |
                  {r["error_table_version"] for r, (a, b) in zip(ok, res_iv)
                   if r.get("error_table_version") and overlaps(a, b)})
    groups = {"sat_sat": 0, "sat_deb": 0, "deb_deb": 0}
    for e in events:
        groups[e["group"]] += 1
    doc = {
        "dataset": "close_pass_history_day", "schema": DAY_SCHEMA, "day": day.isoformat(), "status": status,
        "count": len(events), "key": "event_id",
        "coverage": {
            "predicted_h": _intervals_hours(pred_iv, lo, hi),
            "rescreened_h": _intervals_hours(res_iv, lo, hi),
            "gap_h": _intervals_hours([(_aware(g["gap_start"]), _aware(g["gap_end"])) for g in gaps], lo, hi),
            "gaps": day_gaps,
            "rescreen_covered_until": _iso(cu),
            "rescreen_lag_h": RESCREEN_LAG_H,
            "latest_rescreen": ({"status": latest[0]["status"], "reason": latest[0]["reason"],
                                 "run_id": latest[0]["rescreen_run_id"]} if latest and status == "open" else None),
        },
        "counts": {"predicted": sum(e["predicted"] is not None for e in events),
                   "rescreened": sum(e["rescreen_state"] == "rescreened" for e in events), **groups},
        "method": {"screen_rules": scp.screen_rules_version(), "element_choice_rule": ELEMENT_RULE_VERSION,
                   "matching_rule": MATCH_RULE_VERSION, "error_tables": errs,
                   "threshold_km": scp.THRESHOLD_KM, "recheck_max_km": RECHECK_MAX_KM},
        "wording": WORDING, "attribution": scp.ATTRIBUTION, "caution": scp.CAUTION, "records": events,
    }
    return doc


def _encode(doc):
    body = json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    import brotli
    return body, brotli.compress(body, quality=11, lgwin=24), gzip.compress(body, compresslevel=9, mtime=0)


def _validator():
    from jsonschema import Draft202012Validator
    path = Path(_HERE).parents[1] / "app" / "contracts" / "close_pass_history_day.schema.json"
    return Draft202012Validator(json.loads(path.read_text(encoding="utf-8")))


def _unpublished(row, published):
    """True when the published state (day -> SHA-256s of the files now in S3, or None: not known) says this day's
    recorded files never reached S3 (a run whose history was held back)."""
    if published is None:
        return False
    return published.get(str(row["day"])) != {"br_sha256": row["br_sha256"], "gz_sha256": row["gz_sha256"]}


def days_to_build(con, published=None):
    """Every UTC day with predicted, re-screened or gap time inside retention that is not frozen yet, oldest first;
    with `published`, also the frozen days whose files never reached S3 (rebuilt to the same bytes, published again)."""
    frozen = {r["day"] for r in _rows(con, f"select day, br_sha256, gz_sha256 from {DB}.close_pass_history_day "
                                          f"where status = 'frozen'") if not _unpublished(r, published)} \
        if _has_table(con, "close_pass_history_day") else set()
    spans = [(_aware(r["window_start"]), _aware(r["window_start"]) + timedelta(hours=r["window_hours"]))
             for r in prediction_runs(con)]
    if _has_table(con, "close_pass_rescreen_run"):
        spans += [(_aware(r["window_start"]), _aware(r["window_end"])) for r in
                  _rows(con, f"select window_start, window_end from {DB}.close_pass_rescreen_run where status = 'ok'")]
    if _has_table(con, "close_pass_rescreen_gap"):
        spans += [(_aware(r["gap_start"]), _aware(r["gap_end"])) for r in
                  _rows(con, f"select gap_start, gap_end from {DB}.close_pass_rescreen_gap")]
    days = set()
    for a, b in spans:
        d = a.date()
        while datetime(d.year, d.month, d.day, tzinfo=timezone.utc) < b:
            days.add(d)
            d += timedelta(days=1)
    newest = max((b for _, b in spans), default=None)
    if newest is not None:
        cutoff = (newest - timedelta(days=RETENTION_DAYS)).date()
        days = {d for d in days if d > cutoff}
    return sorted(days - frozen)


def run_days(db, run_id, out_dir, log=print, published=None):
    """The day-file step: build every day not yet frozen, write the changed ones to `out_dir`, and record them in
    screen.close_pass_history_day (one transaction). `published` (day -> the SHA-256s of the files in S3, from the
    state script's record; None when not known) catches up after a run whose history was held back: a day whose
    recorded files never reached S3 is written out again, frozen or not (a frozen day never published may be
    replaced; one published never is). Never raises: on any error nothing is recorded, `out_dir` is left empty (the
    published files stay) and the stage warns."""
    t0 = time.time()
    stage = {"stage": "screen:close_pass_history", "status": "ok"}
    out_dir = Path(out_dir)
    tmp = out_dir.with_name(out_dir.name + ".tmp")
    try:
        shutil.rmtree(out_dir, ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
        _, connect = scp._pipeline_imports()
        validator = _validator()
        with connect(db) as con:
            if not _has_table(con, "close_pass_prediction_run") and not _has_table(con, "close_pass_rescreen_run"):
                stage.update(detail="no history yet")
                stage["duration_s"] = round(time.time() - t0, 1)
                return stage
            ensure_tables(con)
            days = days_to_build(con, published)
            have = {r["day"]: r for r in _rows(con, f"select * from {DB}.close_pass_history_day")}
            cu = covered_until(con)
            changed, frozen_now, rows, republished = [], [], [], []
            tmp.mkdir(parents=True)
            if days:
                lo = datetime(days[0].year, days[0].month, days[0].day, tzinfo=timezone.utc)
                hi = datetime(days[-1].year, days[-1].month, days[-1].day, tzinfo=timezone.utc) + timedelta(days=1)
                events = build_events(con, lo, hi)
            for d in days:
                d_lo = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
                status = "frozen" if cu is not None and cu >= d_lo + timedelta(days=1) and \
                    not backfill_pending(con, d_lo, d_lo + timedelta(days=1)) else "open"
                evs = [e for e in events if d_lo <= scp.parse_utc(e["closest_utc"]) < d_lo + timedelta(days=1)]
                doc = day_document(con, d, status, evs)
                errors = sorted(validator.iter_errors(doc), key=lambda e: list(e.absolute_path))
                if errors:
                    raise ValueError(f"{d}: day file breaks its contract at "
                                     f"{'/'.join(map(str, errors[0].absolute_path)) or 'envelope'}: {errors[0].message}")
                body, br, gz = _encode(doc)
                content = hashlib.sha256(body).hexdigest()
                old = have.get(d)
                same = old is not None and old["content_sha256"] == content and old["status"] == status
                again = old is not None and _unpublished(old, published)
                if same and not again:
                    continue
                (tmp / f"{d.isoformat()}.json.br").write_bytes(br)
                (tmp / f"{d.isoformat()}.json.gz").write_bytes(gz)
                if same:                       # the recorded bytes, written out again for the next publish
                    republished.append(d.isoformat())
                    continue
                c = doc["counts"]
                rows.append({"day": d.isoformat(), "status": status, "events": doc["count"], "predicted": c["predicted"],
                             "rescreened": c["rescreened"], "sat_sat": c["sat_sat"], "sat_deb": c["sat_deb"],
                             "deb_deb": c["deb_deb"], "predicted_h": doc["coverage"]["predicted_h"],
                             "rescreened_h": doc["coverage"]["rescreened_h"], "gap_h": doc["coverage"]["gap_h"],
                             "content_sha256": content, "br_sha256": hashlib.sha256(br).hexdigest(), "br_bytes": len(br),
                             "gz_sha256": hashlib.sha256(gz).hexdigest(), "gz_bytes": len(gz),
                             "updated_by_run_id": run_id, "frozen_by_run_id": run_id if status == "frozen" else None})
                changed.append(d.isoformat())
                if status == "frozen":
                    frozen_now.append(d.isoformat())
            con.execute("begin transaction")
            try:
                before = con.execute(f"select count(*) from {DB}.close_pass_history_day").fetchone()[0]
                if rows:
                    con.execute(f"delete from {DB}.close_pass_history_day where day in "
                                f"({', '.join('?' * len(rows))})", [r["day"] for r in rows])
                    _insert(con, f"{DB}.close_pass_history_day", DAY_COLUMNS, rows)
                after = con.execute(f"select count(*), count(distinct day) from {DB}.close_pass_history_day").fetchone()
                new_days = len([r for r in rows if date.fromisoformat(r["day"]) not in have])
                if after[0] != after[1] or after[0] != before + new_days:
                    raise RuntimeError("the history index would lose or repeat a day")
                con.execute("commit")
            except BaseException:
                con.execute("rollback")
                raise
        os.replace(tmp, out_dir)
        stage.update(days_built=len(days), files_written=(len(changed) + len(republished)) * 2, changed=changed,
                     frozen=frozen_now, republished=republished)
    except Exception as exc:  # noqa: BLE001 - reported; the published day files and the index stay
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(out_dir, ignore_errors=True)
        stage.update(status="warn", reason=f"{type(exc).__name__}: {str(exc)[:300]}",
                     detail="day files not rebuilt this run; the published ones stay")
    stage["duration_s"] = round(time.time() - t0, 1)
    return stage


def index_records(con):
    """The close_pass_history_index dataset's records (one per published day, sorted), or None when there is no day
    table yet. Never drops a day: the table is never deleted from."""
    if not _has_table(con, "close_pass_history_day"):
        return None
    rows = _rows(con, f"select * from {DB}.close_pass_history_day order by day")
    for r in rows:
        r["day"] = r["day"].isoformat()
        r.pop("content_sha256", None)
    return rows


def _parse_iso(text):
    return None if not text else _aware(datetime.fromisoformat(text.replace("Z", "+00:00")))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["rescreen", "days"])
    ap.add_argument("--db", default=None, help="the DuckDB file (default the run's build database)")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--run-start", help="rescreen: the run's start time (UTC, ISO)")
    ap.add_argument("--element-pull-utc", default=None)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--out", default=None, help=f"days: output folder (default DATA_DIR/{DAY_FILE_DIR})")
    ap.add_argument("--published", default=None,
                    help=f"days: the state script's record of the published day files (default DATA_DIR/{PUBLISHED_STATE})")
    a = ap.parse_args(argv)
    scp._pipeline_imports()
    from sattrack_ingest.config import BUILD_DB, DATA_DIR
    db = a.db or BUILD_DB
    if a.step == "rescreen":
        if not a.run_start:
            ap.error("rescreen needs --run-start")
        stage = run_rescreen(db, a.run_id, _parse_iso(a.run_start), _parse_iso(a.element_pull_utc), workers=a.workers,
                             log=lambda *_: None)
    else:
        record = Path(a.published) if a.published else DATA_DIR / PUBLISHED_STATE
        published = json.loads(record.read_text(encoding="utf-8")).get("days", {}) if record.exists() else None
        stage = run_days(db, a.run_id, Path(a.out) if a.out else DATA_DIR / DAY_FILE_DIR, published=published)
    print(json.dumps(stage, default=str))
    return 0 if stage["status"] == "ok" else 2


if __name__ == "__main__":
    sys.exit(main())
