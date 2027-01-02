"""SatTrack pipeline entrypoint: ingest -> dbt (tracking, enrichment) -> publish -> close-pass screen, re-screen and history days -> swap -> audit -> health page -> data summary -> app csv.

Fail-closed in two swap units (plan section 15.2):
  * the run builds into a copy of the live DuckDB file;
  * each unit's marts are kept from the previous live file when that unit fails;
  * the copy is renamed over the live file only at the end, so the app never sees a half build.
Operations data (Elementary + audit) lives in the permanent ops DB, attached by dbt.

Local-run guard: once the scheduled remote run is live, create an empty file named `remote_live` in the
data dir. A run outside GitHub Actions then refuses to start (exit 3) unless --allow-local (or
SATTRACK_ALLOW_LOCAL=1) is given, so a laptop run can't spend the Space-Track quota by accident.

Quiet mode (--quiet or SATTRACK_QUIET=1): one summary line instead of the stage JSON, and the report
scripts' stdout is dropped (their errors still reach stderr).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "ingestion"))

from sattrack_ingest import (amateur_radio, audit, celestrak_groups, celestrak_supgp, extractors,  # noqa: E402
                             fcc_icfs, fcc_notices, launch_library, orbit_history, reference_data, runlog)
from sattrack_ingest.config import BUILD_DB, DATA_DIR, LIVE_DB, OPS_DB, WAREHOUSE_DIR, RunContext, connect  # noqa: E402
from sattrack_ingest.raw_writer import prune_history  # noqa: E402

TRANSFORM = ROOT / "transform"
DBT = os.environ.get("SATTRACK_DBT_BIN", "dbt")
UNITS = {"tracking": ["marts_tracking"], "enrichment": ["marts"]}   # unit -> schemas it publishes
REMOTE_LIVE_MARKER = DATA_DIR / "remote_live"
EXIT_LOCAL_BLOCKED = 3
# What the run log needs if the run crashes part-way (filled in by main as it goes).
RUN_STATE: dict = {"versions": {}}


def local_run_blocked(allow_local: bool) -> bool:
    """True when this is a local run and the remote run has been marked live."""
    remote = os.environ.get("GITHUB_ACTIONS") == "true"
    return not remote and not allow_local and REMOTE_LIVE_MARKER.exists()


def run_report(cmd: list[str], quiet: bool, env: dict | None = None) -> int:
    """Run a report script that must never fail the run; returns its exit code (-1 if it couldn't start)."""
    try:
        return subprocess.run(cmd, env=env, check=False, stdout=subprocess.DEVNULL if quiet else None).returncode
    except Exception as exc:  # noqa: BLE001
        print(f"{Path(cmd[1]).stem}: FAILED to start - {type(exc).__name__}", file=sys.stderr)
        return -1


def now() -> datetime:
    return datetime.now(timezone.utc)


# The close-pass screen's own budget (scripts/screen_close_passes.py STAGE_BUDGET_S) plus room to read and store; past
# this the process is killed and the stage warns (the stored screen, the last good one, is kept).
SCREEN_TIMEOUT_S = 1500


# The re-screen's own budget (scripts/close_pass_history.py RESCREEN_BUDGET_S, 1200 s) plus room to read and store
# (D-111 section 7); the day files take seconds.
RESCREEN_TIMEOUT_S = 1500
HISTORY_DAYS_TIMEOUT_S = 300
# scripts/fleet_profiles_stage.py: its exporter stops itself after EXPORT_BUDGET_S (900 s); the rest makes its inputs
FLEET_PROFILES_TIMEOUT_S = 1200


def _stage_process(name: str, cmd: list[str], timeout: int, detail: str) -> dict:
    """Run a stage script in its own process; its last stdout line is its stage dict. Never raises: a crash or a
    timeout is a 'warn' stage with `detail` (what was kept)."""
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        last = (proc.stdout.strip().splitlines() or [""])[-1]
        stage = json.loads(last) if last.startswith("{") else None
        if not isinstance(stage, dict) or stage.get("stage") != name:
            stage = {"stage": name, "status": "warn",
                     "reason": f"exit {proc.returncode}: " + audit.scrub(proc.stderr[-300:]), "detail": detail}
    except subprocess.TimeoutExpired:
        stage = {"stage": name, "status": "warn", "reason": f"timed out after {timeout} s", "detail": detail}
    except Exception as exc:  # noqa: BLE001
        stage = {"stage": name, "status": "warn", "reason": type(exc).__name__, "detail": detail}
    stage["duration_s"] = round(time.time() - t0, 1)
    return stage


def screen_close_passes(run_id: str, element_pull_utc: datetime | None = None) -> dict:
    """Stage 4a (D-097): run scripts/screen_close_passes.py --stage on the build DB in its own process (the SGP4 work
    runs in parallel worker processes; DuckDB allows one writer, and nothing else has the build DB open here). It also
    appends the run's passes to the close-pass history's predictions (D-111), labelled with the GP pull time.
    Never fails the run: returns the script's stage dict, or a 'warn' stage when it crashed or ran out of time."""
    cmd = [sys.executable, str(ROOT / "scripts" / "screen_close_passes.py"), "--stage", "--db", str(BUILD_DB),
           "--run-id", run_id]
    if element_pull_utc is not None:
        cmd += ["--element-pull-utc", element_pull_utc.isoformat()]
    return _stage_process("screen:close_passes", cmd, SCREEN_TIMEOUT_S, "kept the last good screen")


def rescreen_close_passes(run_id: str, run_start: datetime, element_pull_utc: datetime | None = None) -> dict:
    """Stage 4a2 (D-111): re-screen the previous day, one slice per run, 18 hours behind, with the earliest later
    element sets (scripts/close_pass_history.py rescreen). Never fails the run: on any problem the stored history is
    as it was and the next run catches up."""
    cmd = [sys.executable, str(ROOT / "scripts" / "close_pass_history.py"), "rescreen", "--db", str(BUILD_DB),
           "--run-id", run_id, "--run-start", run_start.isoformat()]
    if element_pull_utc is not None:
        cmd += ["--element-pull-utc", element_pull_utc.isoformat()]
    return _stage_process("screen:close_pass_rescreen", cmd, RESCREEN_TIMEOUT_S,
                          "re-screen not stored; the next run catches up")


def close_pass_history_days(run_id: str) -> dict:
    """Stage 4a3 (D-111): the history's day files for the days not yet frozen (scripts/close_pass_history.py days),
    into DATA_DIR/app_close_pass_history for the state script to publish. Never fails the run."""
    cmd = [sys.executable, str(ROOT / "scripts" / "close_pass_history.py"), "days", "--db", str(BUILD_DB),
           "--run-id", run_id]
    return _stage_process("screen:close_pass_history", cmd, HISTORY_DAYS_TIMEOUT_S,
                          "day files not rebuilt this run; the published ones stay")


def fleet_profiles_stage() -> dict:
    """Step 10 (D-134): the Fleets pages' dataset, made from the files step 8 exported (scripts/fleet_profiles_stage.py)
    and listed in their manifest. Never fails the run: on any problem the manifest doesn't name it and the state script
    keeps the last published one."""
    name = "fleet_profiles:not_made_last_published_kept"
    stage = _stage_process("fleet_profiles", [sys.executable, str(ROOT / "scripts" / "fleet_profiles_stage.py")],
                           FLEET_PROFILES_TIMEOUT_S, "not made this run; the last published one stays")
    if stage["status"] == "warn" and not stage.get("warnings"):   # it crashed or ran out of time
        stage["warnings"] = [name]
        stage["detail"] = f"{stage['detail']} ({stage.get('reason')})"
    return stage


def gp_pull_utc() -> datetime | None:
    """When the element sets in raw_spacetrack.gp were collected: the start of the newest successful GP request in the
    ops DB's audit.ingestion_call (this run's, or an earlier run's when GP was skipped as fresh). None if there is
    none. Never raises."""
    try:
        with audit.ops() as ops:
            row = ops.execute("select max(started_at) from audit.ingestion_call where target_table = 'raw_spacetrack.gp' "
                              "and http_status = 200 and coalesce(flag_skipped_fresh, 0) = 0").fetchone()
    except Exception:  # noqa: BLE001 - the label is optional; the screen goes on without it
        return None
    t = row[0] if row else None
    if t is None:
        return None
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)


def dbt_build(unit: str, run_id: str) -> dict:
    env = dict(os.environ, SATTRACK_DB_PATH=str(BUILD_DB), SATTRACK_OPS_PATH=str(OPS_DB), SATTRACK_RUN_ID=run_id)
    target = TRANSFORM / "target" / unit
    t0 = time.time()
    # buildable: a test runs only when all its parents are built (or upstream), so tests that span both
    # units run with the downstream unit, never against a half-refreshed pair (phase 0 finding).
    proc = subprocess.run([DBT, "build", "--selector", unit, "--indirect-selection", "buildable",
                           "--target-path", str(target), "--profiles-dir", str(TRANSFORM)],
                          cwd=TRANSFORM, env=env, capture_output=True, text=True)
    res_path = target / "run_results.json"
    results = json.loads(res_path.read_text(encoding="utf-8")) if res_path.exists() else None
    statuses, issues = {}, []
    for r in (results or {}).get("results", []):
        statuses[r["status"]] = statuses.get(r["status"], 0) + 1
        if r["status"] not in ("success", "pass"):
            issues.append({"node": r["unique_id"].split(".")[2], "unique_id": r["unique_id"], "status": r["status"],
                           "failures": r.get("failures")})
    failed = proc.returncode != 0 or any(s in statuses for s in ("error", "fail", "runtime error"))
    return {"unit": unit, "exit_code": proc.returncode, "duration_s": round(time.time() - t0, 1), "statuses": statuses,
            "issues": issues, "dbt_version": (results or {}).get("metadata", {}).get("dbt_version"),
            "failed": failed, "invocation_id": (results or {}).get("metadata", {}).get("invocation_id"),
            "results": results, "log_tail": audit.scrub(proc.stdout[-3000:] + proc.stderr[-1000:])}


def restore_unit_from_live(unit: str) -> bool:
    """Copy the unit's published schemas from the live DB into the build DB. Returns False if no live DB."""
    if not LIVE_DB.exists():
        return False
    with connect(BUILD_DB) as con:
        con.execute(f"attach '{LIVE_DB.as_posix()}' as live (read_only)")
        for schema in UNITS[unit]:
            tables = con.execute("select table_name from duckdb_tables() where database_name = 'live' and schema_name = ?", [schema]).fetchall()
            con.execute(f"create schema if not exists {schema}")
            for (t,) in tables:
                con.execute(f'create or replace table {schema}."{t}" as select * from live.{schema}."{t}"')
        con.execute("detach live")
    return True


MANAGED_SCHEMAS = ("staging", "intermediate", "marts", "marts_tracking")
RAW_SCHEMA_PREFIX = "raw_"


def drop_orphans() -> list[str]:
    """Drop objects of the build DB that nothing in the current project owns:
      * tables/views in dbt-managed schemas that no current model builds;
      * tables in raw_* schemas that no source or seed declares (retired ingests), then any raw_* schema left empty.
    The ops DB and test-failure tables are never touched. Skipped (returns []) if a unit's manifest is
    missing or declares no models or sources, so a missing manifest can never delete anything."""
    owned, declared = set(), set()
    for unit in UNITS:
        mpath = TRANSFORM / "target" / unit / "manifest.json"
        if not mpath.exists():
            return []
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        for node in manifest.get("nodes", {}).values():
            if node.get("resource_type") == "model" and node.get("package_name") == "sattrack":
                owned.add((node.get("schema"), node.get("alias") or node.get("name")))
        for src in manifest.get("sources", {}).values():
            if src.get("package_name") == "sattrack":
                declared.add((src.get("schema"), src.get("identifier") or src.get("name")))
        for node in manifest.get("nodes", {}).values():   # seeds land in raw_sattrack (D-047): declared like sources
            if node.get("resource_type") == "seed" and node.get("package_name") == "sattrack":
                declared.add((node.get("schema"), node.get("alias") or node.get("name")))
    if not owned or not declared:
        return []
    dropped = []
    with connect(BUILD_DB) as con:
        objs = con.execute(
            "select schema_name, table_name, 'table' from duckdb_tables() where database_name = current_database() "
            "union all select schema_name, view_name, 'view' from duckdb_views() where not internal and database_name = current_database()"
        ).fetchall()
        for schema, name, kind in objs:
            orphan_model = schema in MANAGED_SCHEMAS and (schema, name) not in owned
            orphan_raw = schema.startswith(RAW_SCHEMA_PREFIX) and (schema, name) not in declared
            if orphan_model or orphan_raw:
                con.execute(f'drop {kind} if exists {schema}."{name}"')
                dropped.append(f"{schema}.{name}")
        empty_raw = con.execute(
            "select s.schema_name from duckdb_schemas() as s where s.database_name = current_database() "
            "and s.schema_name like 'raw\\_%' escape '\\' "
            "and not exists (select 1 from duckdb_tables() as t where t.database_name = s.database_name and t.schema_name = s.schema_name) "
            "and not exists (select 1 from duckdb_views() as v where v.database_name = s.database_name and v.schema_name = s.schema_name)"
        ).fetchall()
        for (schema,) in empty_raw:
            con.execute(f'drop schema if exists "{schema}"')
            dropped.append(f"{schema} (schema)")
    return dropped


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--quiet", action="store_true", default=os.environ.get("SATTRACK_QUIET") == "1",
                    help="print one summary line instead of the stage JSON")
    ap.add_argument("--allow-local", action="store_true", default=os.environ.get("SATTRACK_ALLOW_LOCAL") == "1",
                    help="run locally even though the remote run is marked live")
    args = ap.parse_args()
    if local_run_blocked(args.allow_local):
        print(f"Local run refused: the remote run is live ({REMOTE_LIVE_MARKER} exists). "
              "Use --allow-local (or SATTRACK_ALLOW_LOCAL=1) to run anyway.", file=sys.stderr)
        return EXIT_LOCAL_BLOCKED

    started = now()
    ctx = RunContext(run_id="run_" + started.strftime("%Y-%m-%dT%H%M%SZ"), loaded_at=started.isoformat())
    WAREHOUSE_DIR.mkdir(parents=True, exist_ok=True)
    stages: list[dict] = []
    unit_status: dict = {}
    RUN_STATE.update(run_id=ctx.run_id, started=started, stages=stages, units=unit_status, reports={})
    RUN_STATE["versions"].update(python=sys.version.split()[0], duckdb=duckdb.__version__)

    # 1. working copy of the live DB
    BUILD_DB.unlink(missing_ok=True)
    if LIVE_DB.exists():
        shutil.copyfile(LIVE_DB, BUILD_DB)

    # 2. ingestion (each source group independent; a failure holds only the unit that depends on it)
    unit_inputs_ok = {"tracking": True, "enrichment": True}
    with connect(BUILD_DB) as con, audit.ops() as ops:
        for name, fn, units in [("spacetrack", extractors.ingest_spacetrack, ["tracking", "enrichment"]),
                                ("gcat", extractors.ingest_gcat, ["enrichment"]),
                                # GCAT's people tables and auxiliary catalogue (D-156) hold no unit: a failure keeps the
                                # last copy, so the space stations' pages can't hold back anything else
                                ("gcat_extra", extractors.ingest_gcat_extra, []),
                                ("pycountry", extractors.ingest_pycountry, ["enrichment"]),
                                ("geonames", extractors.ingest_geonames, ["enrichment"]),
                                # CelesTrak groups (D-026) hold no unit: a refusal or failure keeps the last copy
                                ("celestrak", celestrak_groups.ingest_celestrak_groups, []),
                                # CelesTrak SupGP (D-091) holds no unit either: GP stays the fallback, and a refused
                                # or failed file keeps its last copy
                                ("celestrak_supgp", celestrak_supgp.ingest_celestrak_supgp, []),
                                # the Passes page's reference files (D-082): a pin is downloaded once; a failure
                                # keeps the last good copy and holds no unit
                                ("reference", reference_data.ingest_reference_data, []),
                                # Launch Library 2's upcoming launches (D-118) hold no unit: one request a run, never
                                # retried; a refusal or a bad answer keeps the last copy
                                ("launch_library", launch_library.ingest_launch_library, []),
                                # amateur radio (D-126) holds no unit: never retried, a refusal keeps the last copy
                                ("satnogs", amateur_radio.ingest_satnogs, []),
                                ("amsat", amateur_radio.ingest_amsat, []),
                                # FCC satellite filings from its filing system, ICFS (D-146), hold no unit: at most 6
                                # requests a run, never retried; a refusal or a changed shape keeps everything read so far
                                ("fcc_icfs", fcc_icfs.ingest_icfs, []),
                                # FCC satellite notices (D-140) hold no unit: last, because it asks for one number at a
                                # time (at most 500 numbers or 8 minutes a run); a refusal keeps everything read so far
                                ("fcc", fcc_notices.ingest_fcc, [])]:
            t0 = time.time()
            try:
                rows = fn(con, ops, ctx)
                status = rows.pop("stage_status", "ok") if isinstance(rows, dict) else "ok"
                stage = {"stage": f"ingest:{name}", "status": status, "duration_s": round(time.time() - t0, 1), "rows": rows}
                if isinstance(rows, dict) and "reason" in rows:
                    stage["reason"] = rows.pop("reason")
                stages.append(stage)
            except Exception as exc:  # noqa: BLE001 - recorded, then the dependent unit is held
                stages.append({"stage": f"ingest:{name}", "status": "error", "duration_s": round(time.time() - t0, 1),
                               "error": audit.scrub(f"{type(exc).__name__}: {exc}")})
                for u in units:
                    unit_inputs_ok[u] = False
        # 2a. orbit history (D-087): keep the element sets not kept before, written once, never pruned. A failure is
        # a warning and holds no unit: the app never reads the store, and the next run keeps the same sets again.
        t0 = time.time()
        try:
            kept = orbit_history.keep_new_element_sets(con, ctx)
            stage = {"stage": "orbit_history", "status": kept.pop("stage_status", "ok"),
                     "duration_s": round(time.time() - t0, 1), "rows": kept}
            if "reason" in kept:
                stage["reason"] = kept.pop("reason")
        except Exception as exc:  # noqa: BLE001 - reported, the run carries on
            stage = {"stage": "orbit_history", "status": "warn", "duration_s": round(time.time() - t0, 1),
                     "reason": audit.scrub(f"element sets not kept this run ({type(exc).__name__}: {exc}); "
                                           "the next run keeps them if GP still returns them")}
        stages.append(stage)
        removed = prune_history()
        stages.append({"stage": "raw_history_prune", "status": "ok", "removed": removed})

    # 2b. source freshness (warn-only, never blocks: D10)
    env = dict(os.environ, SATTRACK_DB_PATH=str(BUILD_DB), SATTRACK_OPS_PATH=str(OPS_DB))
    ftarget = TRANSFORM / "target" / "freshness"
    subprocess.run([DBT, "source", "freshness", "--target-path", str(ftarget), "--profiles-dir", str(TRANSFORM)],
                   cwd=TRANSFORM, env=env, capture_output=True, text=True)
    fpath = ftarget / "sources.json"
    fresh = json.loads(fpath.read_text(encoding="utf-8")).get("results", []) if fpath.exists() else []
    with audit.ops() as ops:
        for f in fresh:
            crit = (f.get("criteria") or {}).get("warn_after") or {}
            ops.execute("insert into audit.source_freshness values (?, ?, ?, ?, ?, ?)",
                        [ctx.run_id, f.get("unique_id", "").replace("source.sattrack.", ""), f.get("max_loaded_at"),
                         f.get("max_loaded_at_time_ago_in_s"), f.get("status"), f"{crit.get('count')} {crit.get('period')}"])
    stale = [f for f in fresh if str(f.get("status")).lower() != "pass"]
    try:  # how long each source has been warning; never fails the run
        with audit.ops() as ops:
            fresh_streaks = audit.freshness_warning_streaks(
                ops, [f.get("unique_id", "").replace("source.sattrack.", "") for f in stale])
    except Exception:  # noqa: BLE001
        fresh_streaks = {}
    not_pass = [f"{f.get('unique_id', '').replace('source.sattrack.', '')} {str(f.get('status')).lower()}: "
                f"{(f.get('max_loaded_at_time_ago_in_s') or 0) / 3600:.1f} h old (warn after "
                f"{((f.get('criteria') or {}).get('warn_after') or {}).get('count')} "
                f"{((f.get('criteria') or {}).get('warn_after') or {}).get('period')})"
                + runlog.since_suffix(fresh_streaks.get(f.get("unique_id", "").replace("source.sattrack.", "")))
                for f in stale]
    stages.append({"stage": "source_freshness", "status": "warn" if not_pass else "ok",
                   "sources": len(fresh), "not_pass": not_pass})

    # 3. dbt, one unit at a time (connections above are closed: DuckDB allows one writer process)
    for unit in ["tracking", "enrichment"]:
        # enrichment is built on the tracking (GP) data, so it is held whenever tracking didn't pass;
        # the reverse never applies (GCAT problems must not block positions).
        if unit == "enrichment" and unit_status.get("tracking") != "ok" and LIVE_DB.exists():
            unit_status[unit] = "held"
            stages.append({"stage": f"dbt:{unit}", "status": "skipped", "reason": "tracking did not pass"})
            continue
        if not unit_inputs_ok[unit] and LIVE_DB.exists():
            unit_status[unit] = "held"
            stages.append({"stage": f"dbt:{unit}", "status": "skipped", "reason": "input ingestion failed"})
            continue
        res = dbt_build(unit, ctx.run_id)
        unit_status[unit] = "error" if res["failed"] else "ok"
        stages.append({"stage": f"dbt:{unit}", "status": unit_status[unit], "duration_s": res["duration_s"],
                       "statuses": res["statuses"], "exit_code": res["exit_code"], "issues": res["issues"]})
        if res["dbt_version"]:
            RUN_STATE["versions"]["dbt"] = res["dbt_version"]
        with audit.ops() as ops:
            recorded = audit.elementary_recorded(ops, res["invocation_id"])
            ops.execute("insert into audit.dbt_crash_capture (run_id, unit, exit_code, flag_elementary_recorded, results) "
                        "values (?, ?, ?, ?, ?)",
                        [ctx.run_id, unit, res["exit_code"], int(recorded),
                         None if recorded else audit.json_dumps({"results": res["results"], "log_tail": res["log_tail"]})])
            try:  # how long each warning check has been warning (Elementary's history); never fails the run
                streaks = audit.check_warning_streaks(ops, [i["unique_id"] for i in res["issues"] if i["status"] == "warn"])
            except Exception:  # noqa: BLE001
                streaks = {}
            for i in res["issues"]:
                if i["unique_id"] in streaks:
                    i["warn_since"], i["warn_runs"] = streaks[i["unique_id"]]

    # 4. publish: keep the last good version of any unit that didn't pass
    for unit, st in unit_status.items():
        if st != "ok":
            kept = restore_unit_from_live(unit)
            unit_status[unit] = "held" if kept else "error"
            stages.append({"stage": f"publish:{unit}", "status": unit_status[unit],
                           "detail": "kept last good build" if kept else "no previous build to keep"})
        else:
            stages.append({"stage": f"publish:{unit}", "status": "ok", "detail": "published this run"})

    # 4a. close passes (D-097): screen the next 24 hours of the published marts' objects, in parallel, and store the
    # result in the build DB (schema screen). Never fails the run: on any problem the stored screen copied from the live
    # DB, the last good one, is kept and the stage warns.
    pull = gp_pull_utc()
    stages.append(screen_close_passes(ctx.run_id, pull))
    # 4a2. close-pass history (D-111): re-screen the newest "historic" slice (from where the last re-screen ended to 18
    # hours before this run's start) with the earliest later element sets, then 4a3 the day files of the days not yet
    # frozen. Never fail the run: a problem keeps the stored history as it was (the next run catches up) and the
    # published day files stay.
    stages.append(rescreen_close_passes(ctx.run_id, started, pull))
    stages.append(close_pass_history_days(ctx.run_id))

    # 4b. drop orphans: dbt never drops tables of renamed/removed models (phase 0 finding)
    dropped = drop_orphans()
    stages.append({"stage": "orphan_cleanup", "status": "ok", "dropped": dropped})

    # 5. swap the whole file into place, then snapshot row counts
    os.replace(BUILD_DB, LIVE_DB)
    stages.append({"stage": "swap", "status": "ok", "detail": "renamed build DB over live DB"})
    with connect(LIVE_DB, read_only=True) as live:
        snap = live.execute("select schema_name, table_name, estimated_size from duckdb_tables() where schema_name in ('marts', 'marts_tracking', 'intermediate', 'staging')").fetchall()
        counts = [(s, t, live.execute(f'select count(*) from {s}."{t}"').fetchone()[0]) for s, t, _ in snap]
    finished = now()
    overall = "ok" if all(v == "ok" for v in unit_status.values()) and all(s.get("status") in ("ok", "skipped") for s in stages) else \
              ("error" if all(v != "ok" for v in unit_status.values()) else "warn")
    with audit.ops() as ops:
        for s, t, n in counts:
            ops.execute("insert into audit.table_snapshot values (?, ?, ?, ?, ?)", [ctx.run_id, s, t, n, finished])
        for unit, st in unit_status.items():
            ops.execute("insert into audit.swap_status values (?, ?, ?, ?, ?)",
                        [ctx.run_id, unit, st, finished if st == "ok" else None, None])
        ops.execute("insert into audit.pipeline_run values (?, ?, ?, ?, ?, ?, ?, ?)",
                    [ctx.run_id, started, finished, overall, os.environ.get("SATTRACK_TRIGGER", "manual"),
                     os.environ.get("SATTRACK_GIT_SHA"), audit.json_dumps(RUN_STATE["versions"]),
                     audit.json_dumps(stages)])
    if not args.quiet:
        print(json.dumps({"run_id": ctx.run_id, "overall": overall, "units": unit_status, "stages": stages}, indent=2, default=str))

    RUN_STATE.update(finished=finished, overall=overall)

    # 6. health page (never fails the run)
    reports = RUN_STATE["reports"]
    reports["health"] = run_report([sys.executable, str(ROOT / "scripts" / "build_health_page.py")], args.quiet)

    # 7. data summary dashboard (never fails the run). dbt Charts lives in its own venv, so its Python is
    # named by SATTRACK_REPORTS_PYTHON; without it the step is skipped.
    reports_python = os.environ.get("SATTRACK_REPORTS_PYTHON")
    if reports_python:
        reports["summary"] = run_report([reports_python, str(ROOT / "scripts" / "build_data_summary.py")], args.quiet,
                                        env=dict(os.environ, SATTRACK_DBT_BIN=DBT))
    elif not args.quiet:
        print("data summary: skipped (SATTRACK_REPORTS_PYTHON not set)")

    # 8. app export: the Dash app's CSVs and the browser datasets (never fails the run; the script keeps the last
    # good files on error and prints "app export: <dir>" or the error)
    # (--run-id: the datasets' "cite as" lines name this run's dated addresses, D-122)
    reports["app_csv"] = run_report([sys.executable, str(ROOT / "scripts" / "export_app_csvs.py"), "--run-id", ctx.run_id],
                                    args.quiet)
    # 9. orbit history and manoeuvres for the app (D-102, D-106): the recent part only (about 20 s); the frozen files
    # come from the monthly workflow. On by default (owner, 19 Dec 2026; SATTRACK_ORBIT_HISTORY_PRODUCTS=0 turns it
    # off); the pages stay behind SATTRACK_ORBIT_CHANGES. Reads what pipeline.yml prefetched before the run (the
    # run's credentials have expired by now). Never fails the run (the last published files stay).
    if os.environ.get("SATTRACK_ORBIT_HISTORY_PRODUCTS", "1") != "0" and overall != "error":
        RUN_STATE["stages"].append(orbit_history_products_stage(ctx.run_id))
    # 10. the Fleets pages' dataset (D-134), from step 8's files and what the prefetch downloaded. Never fails the run.
    if reports["app_csv"] == 0 and overall != "error":
        RUN_STATE["stages"].append(fleet_profiles_stage())
    path = write_run_log()
    if args.quiet:
        units = " ".join(f"{u}={s}" for u, s in unit_status.items())
        rep = " ".join(f"{k}={'ok' if v == 0 else f'exit {v}'}" for k, v in reports.items())
        print(f"{ctx.run_id} overall={overall} {units} | reports: {rep} | log: {path}")
    return 0 if overall != "error" else 1


ORBIT_HISTORY_FIRST_MONTH = (1959, 4)   # the store's first element sets (Vanguard 1, D-087)
CATALOGUE_SQL = """select satcat_id, object_type, object_name, operator_group_name, owner_country
                   from live.marts.fct__satellite_master"""


def orbit_history_source(data_dir: Path):
    """(source, published frozen_through or None) for the orbit-history products: the private bucket when
    SATTRACK_S3_BUCKET is set (read-only GETs into <data_dir>/orbit_history_cache; the published
    app/history/index.json names the frozen build), else the local store."""
    from datetime import date as _date
    from sattrack_ingest import orbit_history_products as ohp
    from sattrack_ingest.config import ORBIT_HISTORY_DIR
    bucket = os.environ.get("SATTRACK_S3_BUCKET")
    published = None
    if bucket:
        import boto3
        client = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "eu-west-1"))
        src = ohp.S3Store(client, bucket, data_dir / "orbit_history_cache")
        try:
            index = json.loads(client.get_object(Bucket=bucket, Key="app/history/index.json")["Body"].read())
            published = index.get("frozen_through")
        except client.exceptions.NoSuchKey:
            published = None
        except client.exceptions.ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("AccessDenied", "403"):
                raise RuntimeError("cannot read app/history/index.json: the pipeline role needs s3:GetObject on it "
                                   "(D-106, proposed IAM change)") from exc
            raise
    else:
        src = ohp.LocalStore(ORBIT_HISTORY_DIR, data_dir / "orbit_history_derived")
        prev = data_dir / "app_history_published" / "index.json"
        published = json.loads(prev.read_text(encoding="utf-8")).get("frozen_through") if prev.exists() else None
    return src, (_date.fromisoformat(published) if published else None)


def recent_source(now: datetime | None):
    """(source, published frozen_through, clock) for the recent part: the cache that
    `scripts/orbit_history_monthly.py fetch --mode recent` filled before the run (pipeline.yml), with its clock;
    else `orbit_history_source` (a local run, or a run where the prefetch did not happen)."""
    plan = DATA_DIR / "orbit_history_cache" / "recent_plan.json"
    if plan.exists():
        from sattrack_ingest import orbit_history_products as ohp
        p = json.loads(plan.read_text(encoding="utf-8"))
        cache = DATA_DIR / "orbit_history_cache"
        return (ohp.LocalStore(cache / "store", cache / "_derived"),
                date.fromisoformat(p["published_through"]) if p["published_through"] else None,
                now or datetime.fromisoformat(p["now"]))
    src, published = orbit_history_source(DATA_DIR)
    return src, published, now


def orbit_history_products_stage(run_id: str, *, mode: str = "recent", src=None, published=None,
                                 now: datetime | None = None) -> dict:
    """Run sattrack_ingest.orbit_history_products: mode "recent" in every pipeline run (the recent blocks and the
    recent-manoeuvres dataset, about 20 s), mode "monthly" from the monthly workflow
    (scripts/orbit_history_monthly.py: last closed month's derived products and the frozen files). Inputs come from
    `orbit_history_source` unless `src`/`published` are given. Outputs go to DATA_DIR/app_history for the state
    script to publish. Never raises: a failure is a warning and the last published files stay."""
    from sattrack_ingest import orbit_history_products as ohp
    t0 = time.time()
    out = DATA_DIR / "app_history"
    try:
        shutil.rmtree(out, ignore_errors=True)
        if src is None:
            src, published, now = recent_source(now)
        con = duckdb.connect()
        con.execute("set memory_limit='1GB'; set threads=2; set preserve_insertion_order=false")
        con.execute(f"attach '{LIVE_DB.as_posix()}' as live (read_only)")
        rep = ohp.run_stage(con, src, out, catalogue_sql=CATALOGUE_SQL, now=now or datetime.now(timezone.utc),
                            run_id=run_id, first_month=ORBIT_HISTORY_FIRST_MONTH, published_through=published,
                            mode=mode)
        con.close()
        status = rep.pop("stage_status", "ok")
        stage = {"stage": "orbit_history_products", "status": status,   # ok, or skipped (with the reason)
                 "duration_s": round(time.time() - t0, 1), "rows": rep}
        if "reason" in rep:
            stage["reason"] = rep.pop("reason")
        return stage
    except Exception as exc:  # noqa: BLE001 - reported; the last published history files stay
        shutil.rmtree(out, ignore_errors=True)
        return {"stage": "orbit_history_products", "status": "warn", "duration_s": round(time.time() - t0, 1),
                "reason": audit.scrub(f"orbit history not rebuilt this run ({type(exc).__name__}: {exc}); "
                                      "the last published files stay")}


def mart_row_changes(run_id: str) -> list[tuple[str, int, int | None]]:
    """(schema.table, rows this run, rows in the previous run's snapshot or None) for the published marts."""
    with audit.ops() as ops:
        return ops.execute(
            "with prev as (select max(run_id) as run_id from audit.table_snapshot where run_id < ?) "
            "select c.table_schema || '.' || c.table_name, c.row_count, p.row_count "
            "from audit.table_snapshot as c "
            "left join audit.table_snapshot as p on p.run_id = (select run_id from prev) "
            "and p.table_schema = c.table_schema and p.table_name = c.table_name "
            "where c.run_id = ? and c.table_schema in ('marts', 'marts_tracking') order by 1",
            [run_id, run_id]).fetchall()


def write_run_log(crash: str | None = None) -> Path | None:
    """Write this run's summary log (see sattrack_ingest.runlog). Never raises: a log problem must not fail the run."""
    st = RUN_STATE
    if "run_id" not in st:
        return None
    try:
        changes = [] if crash else mart_row_changes(st["run_id"])
    except Exception:  # noqa: BLE001 - the counts are a nice-to-have
        changes = []
    try:
        text = runlog.render(
            run_id=st["run_id"], command=" ".join(["run_pipeline.py"] + sys.argv[1:]),
            trigger=os.environ.get("SATTRACK_TRIGGER", "manual"), git_sha=os.environ.get("SATTRACK_GIT_SHA"),
            versions=st["versions"], started=st["started"], finished=st.get("finished") or now(),
            overall=st.get("overall") or "error", units=st["units"], stages=st["stages"], reports=st["reports"],
            row_changes=changes, crash=crash)
        return runlog.write(runlog.log_path(DATA_DIR, st["run_id"], st["started"]), text)
    except Exception as exc:  # noqa: BLE001
        print(f"run log not written ({type(exc).__name__})", file=sys.stderr)
        return None


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        write_run_log(crash=audit.scrub(f"{type(exc).__name__}: {exc}"))
        raise
