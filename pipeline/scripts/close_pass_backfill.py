"""Close-pass history backfill (D-111 "Backfill (owner, 23 Dec 2026)"): "backfill from 16 Nov, plus predictions since
18 Dec". A one-off, run by .github/workflows/close-pass-backfill.yml in chunks; never by the scheduled pipeline.

    python pipeline/scripts/close_pass_backfill.py fetch                 # with AWS credentials: read-only downloads
    python pipeline/scripts/close_pass_backfill.py run --from 2026-11-16 --to 2026-12-05 [--workers 4] [--budget-min 270]
    python pipeline/scripts/close_pass_backfill.py stage-predictions --profile P --bucket B [--dry-run]   # owner, once

`fetch` (read-only, the pipeline role): the orbit history store's months the backfill reads (Space-Track's own sets
only: `spacetrack_gp`, `spacetrack_gp_history`) into $SATTRACK_DATA_DIR/orbit_history_cache/store, and the earlier
published versions of `app/close_passes.json.gz` (each run's forward screen, D-069 pins object versions; the lifecycle
rule keeps superseded `app/` versions for RollbackDays, 30 by default) into $SATTRACK_DATA_DIR/close_pass_backfill/.
It records what it found in close_pass_backfill/predictions.json: status ok, none_found or access_denied (the pipeline
role has no s3:ListBucketVersions and may not read `app/close_passes.json.*`; see the PR), and falls back to a copy an
admin staged under `warehouse/close_pass_backfill/predictions/` with `stage-predictions`. Never fails: the run decides.

`run` (no AWS access): on a copy of the live warehouse, in order:
  (a) predictions: every recovered run whose window starts on or after 18 Dec 2026 and that the warehouse does not have
      yet (by run_id: idempotent) is appended to screen.close_pass_prediction(_run) exactly as its own run would have
      appended it (run_id, window, element pull time, pass keys, lead), cut at the plan's end (moments the scheduled
      re-screen covers are left to it), and listed in screen.close_pass_backfill_prediction_source (version, generated_at).
      Still labelled predictions (record_kind prediction; prediction_source recovered_from_published_file).
  (b) re-screens: each UTC day from 16 Nov 2026 (our own capture's first day, D-087/D-101) up to where the scheduled
      re-screen began (the plan's end: its first run's covered_until, or that day's start if the day was already frozen),
      oldest first, one 24-hour sub-window per day, by D-111's method exactly: the forward screen's objects and rules,
      E1 sets (earliest dated at or after the sub-window's end, else the newest, ties the higher GP_ID) from the store as
      it stood 18 hours after the sub-window's end (sets dated later, and each record's own newer set, are left out, so
      the choice is the one the scheduled stage would have made), pairing with the shown predictions (600 s), the
      +-10 minute re-check to 50 km, and D-119's error buckets for the +- (sets dated after the pass). A day with no
      element sets captured in it or in the 18 hours after is recorded as a gap (`no_store_data`). Rows, run rows
      (run id `backfill_...`, reason `backfill`) and gaps are appended, one transaction per day; nothing is overwritten.
      Days before 18 Dec have re-screens only (no predictions were kept); the day files say so.
  Then the day files (scripts/close_pass_history.py days, the scheduled run's own step, including its rule that a
  frozen day is never rewritten), the swap, an audit.pipeline_run row (trigger `backfill`) and the app export, so
  `sattrack_state.py push --keep-run-gate` publishes through the same path as a scheduled run.

Resumable and bounded: the plan (16 Nov to its end) is written once; a day already re-screened or recorded as a gap is
skipped, so a re-run carries on where the last one stopped. --from/--to and --budget-min bound one invocation (no
sub-window starts after the budget). Days at or after 18 Dec wait for the predictions (fail closed) unless
--without-predictions is given. Days the scheduled re-screen covers, and frozen days, are never touched. Days of the
plan stay open (never frozen) until the backfill has done them. Deterministic: same inputs and run id, same rows.

`stage-predictions` (the owner's one-off, from the laptop with their own admin AWS profile; owner, 23 Dec 2026: "it
only needs to be done once, no? So its not an ongoing violation of the rule - strictly just a backfill"): lists and
reads the versions of `app/close_passes.json.gz` since 18 Dec (read-only) and copies them, create-only, to
`warehouse/close_pass_backfill/predictions/` with a manifest. The pipeline role already reads `warehouse/*`, so no IAM
change. Idempotent (versions already staged are kept); --dry-run only lists what it would copy. The versions expire
about 17 Jan 2027 (RollbackDays, 30).

Objects that came down since (owner, 23 Dec 2026: "any historic passes should be captured"): the re-screen screens every
object with element sets in the store, not only today's objects records. An object no longer in them takes its
catalogue facts from marts.fct__satellite_master, and its passes are kept only before its descent (GCAT's descent date
in marts.fct__satellite_reentry, the end of its range when given; without one, a day after its newest element set).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import close_pass_history as cph  # noqa: E402

scp = cph.scp
DB = cph.DB
UTC = timezone.utc
BACKFILL_FROM = datetime(2026, 11, 16, tzinfo=UTC)          # owner: "backfill from 16 Nov" (our capture's first day)
PREDICTIONS_FROM = datetime(2026, 12, 18, tzinfo=UTC)       # owner: "plus predictions since 18 Dec"
PREDICTIONS_KEY = "app/close_passes.json.gz"                # each run's forward screen, fixed key, versioned (D-069)
STAGED_PREFIX = "warehouse/close_pass_backfill/predictions/"
WORK_DIR = "close_pass_backfill"                            # under DATA_DIR
PREDICTIONS_MANIFEST = "predictions.json"
FETCH_MARKER = "fetch.json"
DEFAULT_BUDGET_MIN = 270                                    # no sub-window starts after this (the job allows 330)
RUN_TIME = re.compile(r"run_(\d{4}-\d{2}-\d{2}T\d{6}Z)")
PLAN_COLUMNS = {"plan_from": "TIMESTAMP", "plan_until": "TIMESTAMP", "history_start": "TIMESTAMP",
                "created_by_run_id": "VARCHAR", "note": "VARCHAR"}
SOURCE_COLUMNS = {"run_id": "VARCHAR", "version_id": "VARCHAR", "last_modified": "VARCHAR", "generated_at": "VARCHAR",
                  "sha256": "VARCHAR", "source": "VARCHAR", "window_start": "TIMESTAMP", "window_hours_published": "DOUBLE",
                  "window_hours_kept": "DOUBLE", "passes_published": "INTEGER", "passes_kept": "INTEGER",
                  "element_pull_from": "VARCHAR", "loaded_by_run_id": "VARCHAR"}
OBJECT_FIELDS = tuple(re.findall(r"(\w+) [A-Z]+(?:\[\])?(?=[,)])", scp.OBJECT_STRUCT))


def _iso(t):
    return cph._iso(t)


def ensure_backfill_tables(con):
    cph.ensure_tables(con)
    con.execute(f"create table if not exists {DB}.{cph.BACKFILL_PLAN_TABLE} ({cph._ddl(PLAN_COLUMNS)})")
    con.execute(f"create table if not exists {DB}.{cph.RECOVERED_PREDICTION_TABLE} ({cph._ddl(SOURCE_COLUMNS)})")


# ---- fetch (read-only S3) --------------------------------------------------------------------------------------------

def _code(exc):
    return (getattr(exc, "response", None) or {}).get("Error", {}).get("Code")


def _denied(exc):
    return _code(exc) in ("AccessDenied", "403", "AllAccessDisabled")


def list_versions(client, bucket, key, since):
    """Every version of `key` last modified at or after `since`, oldest first: [{version_id, last_modified}]."""
    out, kw = [], {"Bucket": bucket, "Prefix": key}
    while True:
        resp = client.list_object_versions(**kw)
        for v in resp.get("Versions", []):
            lm = v["LastModified"]
            lm = lm if lm.tzinfo else lm.replace(tzinfo=UTC)
            if v["Key"] == key and lm >= since:
                out.append({"version_id": v["VersionId"], "last_modified": lm.astimezone(UTC).isoformat(),
                            "size": v.get("Size")})
        if not resp.get("IsTruncated"):
            break
        kw.update(KeyMarker=resp["NextKeyMarker"], VersionIdMarker=resp["NextVersionIdMarker"])
    return sorted(out, key=lambda v: (v["last_modified"], v["version_id"]))


def _safe(version_id):
    return re.sub(r"[^A-Za-z0-9._-]", "_", version_id)


def fetch_predictions(client, bucket, out_dir, since=None, log=print):
    """Download the published versions of PREDICTIONS_KEY since `since` into out_dir (one file per version) and write
    out_dir/predictions.json: {"status": ok|none_found|access_denied|error, "source", "detail", "versions": [...]}.
    Tries the bucket's own versions first, then an admin-staged copy. Never raises."""
    since = since or PREDICTIONS_FROM
    out_dir = Path(out_dir)
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    result = {"status": "error", "source": None, "detail": None, "key": PREDICTIONS_KEY, "since": since.isoformat(),
              "versions": []}
    try:
        versions = list_versions(client, bucket, PREDICTIONS_KEY, since)
        for v in versions:
            body = client.get_object(Bucket=bucket, Key=PREDICTIONS_KEY, VersionId=v["version_id"])["Body"].read()
            name = _safe(v["version_id"]) + ".json.gz"
            (out_dir / name).write_bytes(body)
            result["versions"].append({**v, "file": name, "sha256": hashlib.sha256(body).hexdigest(),
                                       "bytes": len(body)})
        result.update(status="ok" if versions else "none_found", source="s3_versions",
                      detail=f"{len(versions)} versions of {PREDICTIONS_KEY} since {since:%Y-%m-%d}")
    except Exception as exc:  # noqa: BLE001 - recorded; the staged copy is tried next
        result.update(status="access_denied" if _denied(exc) else "error", source="s3_versions",
                      detail=f"{type(exc).__name__}: {_code(exc) or str(exc)[:200]}")
        for f in out_dir.glob("*"):
            f.unlink()
        result["versions"] = []
        staged = fetch_staged(client, bucket, out_dir, log)
        if staged is not None:
            staged["detail"] = f"bucket versions: {result['detail']}; {staged['detail']}"
            result = {**result, **staged}
    (out_dir / PREDICTIONS_MANIFEST).write_text(json.dumps(result, indent=1), encoding="utf-8")
    log(f"close-pass backfill fetch: predictions {result['status']} ({result['source']}, {len(result['versions'])} "
        "versions)")
    return result


def fetch_staged(client, bucket, out_dir, log=print):
    """The admin-staged copy (stage-predictions) under STAGED_PREFIX, or None when there is none or it can't be read."""
    try:
        manifest = json.loads(client.get_object(Bucket=bucket, Key=STAGED_PREFIX + "manifest.json")["Body"].read())
        versions = []
        for v in manifest["versions"]:
            body = client.get_object(Bucket=bucket, Key=STAGED_PREFIX + v["file"])["Body"].read()
            if hashlib.sha256(body).hexdigest() != v["sha256"]:
                raise ValueError(f"staged {v['file']} does not match its manifest")
            (Path(out_dir) / v["file"]).write_bytes(body)
            versions.append(v)
        return {"status": "ok" if versions else "none_found", "source": "staged_copy", "versions": versions,
                "detail": f"{len(versions)} versions from {STAGED_PREFIX}"}
    except Exception as exc:  # noqa: BLE001
        if _code(exc) not in ("NoSuchKey", "404"):
            log(f"close-pass backfill fetch: staged copy unreadable ({type(exc).__name__})")
        return None


def fetch_store(client, bucket, cache, months, sources=cph.STORE_SOURCES):
    """The store months the backfill reads (Space-Track's sets only), into cache/store (a file already there with the
    same size is kept). Returns the number of files."""
    from sattrack_ingest import orbit_history_products as ohp
    store = ohp.S3Store(client, bucket, Path(cache))
    n = 0
    for src in sources:
        for y, m in months:
            prefix = f"{store.PREFIX}{src}/year={y}/month={m:02d}/"
            for key, size in store._list(prefix).items():
                if key.endswith(".parquet"):
                    store._get(key, size, store.store / key[len(store.PREFIX):])
                    n += 1
    return n


def cmd_fetch(args) -> int:
    import boto3
    cph.scp._pipeline_imports()
    from sattrack_ingest.config import DATA_DIR
    bucket = os.environ["SATTRACK_S3_BUCKET"]
    client = boto3.client("s3")
    now = datetime.now(UTC)
    months = cph._month_list(BACKFILL_FROM - timedelta(days=scp.MAX_SET_AGE_DAYS + 1), now)
    cache = DATA_DIR / "orbit_history_cache"
    marker = {"at": now.isoformat(), "months": [f"{y}-{m:02d}" for y, m in months], "store": None}
    try:
        marker["store_files"] = fetch_store(client, bucket, cache, months)
        marker["store"] = "ok"
    except Exception as exc:  # noqa: BLE001 - no marker status ok: the run refuses to re-screen
        marker["store"] = f"failed: {type(exc).__name__}"
    preds = fetch_predictions(client, bucket, DATA_DIR / WORK_DIR / "predictions", log=print)
    work = DATA_DIR / WORK_DIR
    work.mkdir(parents=True, exist_ok=True)
    (work / FETCH_MARKER).write_text(json.dumps(marker), encoding="utf-8")
    print(f"close-pass backfill fetch: store {marker['store']} ({marker.get('store_files', 0)} files, "
          f"{len(months)} months); predictions {preds['status']} via {preds['source']}")
    return 0


def stage_predictions(client, bucket, dry_run=False, since=None, log=print):
    """The owner's one-off (D-111 backfill, owner 23 Dec 2026: "it only needs to be done once"): copy the published
    versions of PREDICTIONS_KEY since 18 Dec to STAGED_PREFIX (under warehouse/, which the pipeline role already reads),
    with a manifest. Read-only on app/; writes only under STAGED_PREFIX. Idempotent: versions already staged are kept
    (create-only uploads), and the manifest lists every version staged so far. With dry_run, only lists what it would
    copy. Returns {"listed", "new", "already", "versions"}."""
    import tempfile
    since = since or PREDICTIONS_FROM
    versions = list_versions(client, bucket, PREDICTIONS_KEY, since)
    try:
        staged = json.loads(client.get_object(Bucket=bucket, Key=STAGED_PREFIX + "manifest.json")["Body"].read())
    except Exception as exc:  # noqa: BLE001
        if _code(exc) not in ("NoSuchKey", "404"):
            raise
        staged = {"versions": []}
    have = {v["version_id"]: v for v in staged.get("versions", [])}
    new = [v for v in versions if v["version_id"] not in have]
    out = {"listed": len(versions), "new": len(new), "already": len(versions) - len(new),
           "first": versions[0]["last_modified"] if versions else None,
           "last": versions[-1]["last_modified"] if versions else None}
    for v in versions:
        log(f"  {'stage' if v in new else 'have '}  {v['last_modified']}  {v.get('size') or 0:>9,} B  {v['version_id']}")
    if dry_run or not new:
        log(f"stage-predictions{' (dry run)' if dry_run else ''}: {out['listed']} versions of {PREDICTIONS_KEY} since "
            f"{since:%Y-%m-%d} ({out['first']} to {out['last']}); {out['new']} to copy, {out['already']} already staged")
        return out
    with tempfile.TemporaryDirectory() as tmp:
        for v in new:
            body = client.get_object(Bucket=bucket, Key=PREDICTIONS_KEY, VersionId=v["version_id"])["Body"].read()
            name = _safe(v["version_id"]) + ".json.gz"
            entry = {**v, "file": name, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}
            try:
                client.put_object(Bucket=bucket, Key=STAGED_PREFIX + name, Body=body, IfNoneMatch="*")
            except Exception as exc:  # noqa: BLE001 - already there from an interrupted earlier run: keep it
                if _code(exc) not in ("PreconditionFailed", "412"):
                    raise
            have[v["version_id"]] = entry
    manifest = {"key": PREDICTIONS_KEY, "since": since.isoformat(),
                "note": "one-off copy for the close-pass backfill (D-111, owner 23 Dec 2026)",
                "versions": sorted(have.values(), key=lambda v: (v["last_modified"], v["version_id"]))}
    client.put_object(Bucket=bucket, Key=STAGED_PREFIX + "manifest.json", ContentType="application/json",
                      Body=json.dumps(manifest, indent=1).encode())
    log(f"stage-predictions: {out['new']} copied, {out['already']} already staged; {len(have)} in "
        f"{STAGED_PREFIX}manifest.json")
    return out


def cmd_stage_predictions(args) -> int:
    """The owner runs this once from the laptop with their own admin profile (never the pipeline role, never CI)."""
    import boto3
    bucket = args.bucket or os.environ.get("SATTRACK_S3_BUCKET")
    if not bucket:
        print("stage-predictions: give --bucket (or set SATTRACK_S3_BUCKET)")
        return 2
    session = boto3.Session(profile_name=args.profile) if args.profile else boto3.Session()
    out = stage_predictions(session.client("s3"), bucket, dry_run=args.dry_run)
    return 0 if out["listed"] else 1


# ---- (a) predictions -------------------------------------------------------------------------------------------------

def _object(o):
    return {k: o.get(k) for k in OBJECT_FIELDS}


def _pass(r):
    """A published record as screen.close_pass's row (the record's own fields; record_kind and unknown keys dropped,
    fields an older file lacks as None)."""
    out = {k: r.get(k) for k in scp.PASS_COLUMNS if k not in ("a", "b")}
    out["a"], out["b"] = _object(r["a"]), _object(r["b"])
    return out


def pull_time_before(ops_db, t):
    """When the element sets a run used were collected, for a published file older than the element_pull_utc field:
    the start of the newest successful, not-skipped GP request at or before the run's window start, from the ops DB's
    audit.ingestion_call (as run_pipeline.gp_pull_utc does at run time). None if not known."""
    if ops_db is None or not Path(ops_db).exists():
        return None
    import duckdb
    try:
        with duckdb.connect(str(ops_db), read_only=True) as ops:
            row = ops.execute("select max(started_at) from audit.ingestion_call where target_table = 'raw_spacetrack.gp' "
                              "and http_status = 200 and coalesce(flag_skipped_fresh, 0) = 0 and started_at <= ?",
                              [cph._naive(t)]).fetchone()
    except Exception:  # noqa: BLE001 - the label is optional
        return None
    return cph._aware(row[0]) if row and row[0] else None


def _rules_version(doc):
    """The run's screen rules, from its published envelope (the forward screen's string, with the file's own values)."""
    return (f"s1-threshold_{doc.get('threshold_km', scp.THRESHOLD_KM):g}km-step_{doc.get('step_s', scp.STEP_S):g}s-"
            f"min_speed_{doc.get('min_relative_speed_km_s', scp.MIN_RELATIVE_SPEED):g}km_s-"
            f"max_set_age_{scp.MAX_SET_AGE_DAYS:g}d-leo_perigee_{scp.LEO_PERIGEE_KM:g}km-"
            f"scope_{doc.get('scope') or scp.STAGE_SCOPE}-no_same_constellation")


def load_predictions(con, folder, until, run_id, ops_db=None, since=None):
    """(a): append the recovered runs' predictions, cut at `until`, in one transaction. Returns a summary dict; status
    'ok' when the fetch found the versions (zero new runs is still ok), else the fetch's status."""
    since = since or PREDICTIONS_FROM
    folder = Path(folder) if folder else None
    manifest = folder / PREDICTIONS_MANIFEST if folder else None
    if manifest is None or not manifest.exists():
        return {"status": "not_fetched", "runs_loaded": 0}
    got = json.loads(manifest.read_text(encoding="utf-8"))
    if got["status"] != "ok":
        return {"status": got["status"], "detail": got.get("detail"), "runs_loaded": 0}
    have = {r for (r,) in con.execute(f"select run_id from {DB}.close_pass_prediction_run").fetchall()}
    seen, runs, skipped = set(), [], {"before_18_dec": 0, "after_plan": 0, "already_present": 0, "repeat": 0}
    for v in sorted(got["versions"], key=lambda v: (v["last_modified"], v["version_id"])):
        body = (folder / v["file"]).read_bytes()
        if hashlib.sha256(body).hexdigest() != v["sha256"]:
            raise ValueError(f"{v['file']} does not match the fetch manifest")
        doc = json.loads(gzip.decompress(body))
        if doc.get("dataset") != "close_passes" or not doc.get("run_id") or not doc.get("window_start"):
            raise ValueError(f"{v['file']} is not a close_passes file")
        rid, ws = doc["run_id"], cph._parse_iso(doc["window_start"])
        if rid in seen:          # a run whose screen failed re-publishes the last good one under its run id
            skipped["repeat"] += 1
            continue
        seen.add(rid)
        if ws < since:
            skipped["before_18_dec"] += 1
            continue
        if ws >= until:
            skipped["after_plan"] += 1
            continue
        if rid in have:
            skipped["already_present"] += 1
            continue
        hours = min(float(doc["window_hours"]), (until - ws).total_seconds() / 3600.0)
        passes = [_pass(r) for r in doc.get("records", []) if scp.parse_utc(r["closest_utc"]) < ws + timedelta(hours=hours)]
        pull = cph._parse_iso(doc.get("element_pull_utc"))
        pull_from = "published_file" if pull else None
        if pull is None:
            pull = pull_time_before(ops_db, ws)
            pull_from = "ops_ingestion_call" if pull else None
        runs.append((doc, v, rid, ws, hours, passes, pull, pull_from))
    con.execute("begin transaction")
    try:
        n_pass = 0
        for doc, v, rid, ws, hours, passes, pull, pull_from in runs:
            scp.insert_rows(con, f"{DB}.close_pass_prediction", scp.PREDICTION_COLUMNS,
                            scp.prediction_rows(passes, {"run_id": rid, "element_pull_utc": pull}))
            scp.insert_rows(con, f"{DB}.close_pass_prediction_run", scp.PREDICTION_RUN_COLUMNS, [{
                "run_id": rid, "window_start": ws, "window_hours": hours, "element_pull_utc": pull,
                "pass_count": len(passes), "objects_screened": doc.get("objects_screened"),
                "screen_rules_version": _rules_version(doc), "error_table_version": doc.get("error_table")}])
            cph._insert(con, f"{DB}.{cph.RECOVERED_PREDICTION_TABLE}", SOURCE_COLUMNS, [{
                "run_id": rid, "version_id": v["version_id"], "last_modified": v["last_modified"],
                "generated_at": doc.get("generated_at"), "sha256": v["sha256"], "source": got["source"],
                "window_start": ws, "window_hours_published": float(doc["window_hours"]), "window_hours_kept": hours,
                "passes_published": len(doc.get("records", [])), "passes_kept": len(passes),
                "element_pull_from": pull_from, "loaded_by_run_id": run_id}])
            n_pass += len(passes)
        dup = con.execute(f"select count(*) - count(distinct run_id) from {DB}.close_pass_prediction_run").fetchone()[0]
        if dup:
            raise RuntimeError("a prediction run would be stored twice")
        con.execute("commit")
    except BaseException:
        con.execute("rollback")
        raise
    return {"status": "ok", "source": got["source"], "runs_loaded": len(runs), "passes_loaded": n_pass,
            "skipped": skipped}


def predictions_available(con):
    """True once any recovered prediction run is stored (the gate for re-screening days from 18 Dec)."""
    return con.execute(f"select count(*) from {DB}.{cph.RECOVERED_PREDICTION_TABLE}").fetchone()[0] > 0


# ---- (b) the plan and the re-screens ---------------------------------------------------------------------------------

def history_start(con):
    """Where the scheduled re-screen began: its first run's covered_until (D-111 section 2, "First run"), or None."""
    row = con.execute(f"select covered_until_after from {DB}.close_pass_rescreen_run where status = 'started' "
                      "and not starts_with(rescreen_run_id, ?) order by run_start, rescreen_run_id limit 1",
                      [cph.BACKFILL_RUN_PREFIX]).fetchone()
    return cph._aware(row[0]) if row and row[0] else None


def frozen_days(con):
    return {r for (r,) in con.execute(f"select day from {DB}.close_pass_history_day where status = 'frozen'").fetchall()}


def ensure_plan(con, run_id):
    """The backfill's span, written once: from BACKFILL_FROM to where the scheduled re-screen began (or that day's start
    when the day is already frozen: a frozen day is never rewritten). Returns (plan_from, plan_until, note)."""
    plan = cph.backfill_plan(con)
    if plan is not None:
        return plan[0], plan[1], None
    start = history_start(con)
    if start is None:
        raise LookupError("the scheduled re-screen has not started yet (no first run in close_pass_rescreen_run): "
                          "nothing to bound the backfill by; run it after the first scheduled run with D-111")
    until, note = start, None
    if start.date() in frozen_days(con):
        until = datetime(start.year, start.month, start.day, tzinfo=UTC)
        note = f"{start.date()} was already frozen: its hours before {_iso(start)} are left as published"
    con.execute("begin transaction")
    try:
        cph._insert(con, f"{DB}.{cph.BACKFILL_PLAN_TABLE}", PLAN_COLUMNS, [{
            "plan_from": BACKFILL_FROM, "plan_until": until, "history_start": start, "created_by_run_id": run_id,
            "note": note}])
        con.execute("commit")
    except BaseException:
        con.execute("rollback")
        raise
    return BACKFILL_FROM, until, note


def day_windows(plan_from, plan_until, lo=None, hi=None):
    """One sub-window per UTC day of the plan (the last one ends at plan_until), oldest first, within [lo, hi)."""
    out, t = [], plan_from
    while t < plan_until:
        nxt = min(plan_until, t + timedelta(days=1))
        if (lo is None or t >= lo) and (hi is None or t < hi):
            out.append((t, nxt))
        t = nxt
    return out


def store_runs(dirs):
    """{run time: [files]} of the capture (`spacetrack_gp`) files in the store folders, by the run id in the name."""
    out = {}
    for d in dirs:
        for f in (Path(d) / "spacetrack_gp").rglob("*.parquet"):
            m = RUN_TIME.search(f.name)
            if m:
                t = datetime.strptime(m.group(1), "%Y-%m-%dT%H%M%SZ").replace(tzinfo=UTC)
                out.setdefault(t, []).append(f)
    return out


def masked_records(records, hi):
    """The objects records with each one's own set dropped when it is dated after `hi` (a later set than the scheduled
    stage could have had); the catalogue facts stay."""
    out = []
    for r in records:
        if r.get("epoch") is not None and scp.parse_epoch(r["epoch"]) > hi:
            r = {**r, "epoch": None, **{v: None for v in cph.ELEMENT_FIELDS.values()}}
        out.append(r)
    return out


DECAYED_GRACE_H = 24   # no descent date: passes kept up to a day after the object's newest element set


def _table_exists(con, schema, table):
    return con.execute("select count(*) from duckdb_tables() where database_name = current_database() "
                       "and schema_name = ? and table_name = ?", [schema, table]).fetchone()[0] > 0


def decayed_records(con, records, files):
    """Records for the objects with element sets in the store that are not in today's objects records (most came down
    since): catalogue facts from marts.fct__satellite_master (None when it lacks them), no element set of their own
    (E1 picks one from the store). Returns (records, {satcat_id: the moment its passes stop being kept})."""
    if not files:
        return [], {}
    known = {int(r["satcat_id"]) for r in records}
    paths = "[" + ", ".join("'" + Path(f).as_posix().replace("'", "''") + "'" for f in files) + "]"
    last = {int(i): cph._aware(e) for i, e in con.execute(
        f"select NORAD_CAT_ID::integer, max(EPOCH::timestamp) from read_parquet({paths}, union_by_name = true) "
        "where NORAD_CAT_ID is not null group by 1").fetchall() if int(i) not in known}
    if not last:
        return [], {}
    ids = sorted(last)
    facts, descent = {}, {}
    con.execute("create or replace temp table _backfill_ids (satcat_id integer)")
    con.executemany("insert into _backfill_ids values (?)", [[i] for i in ids])
    if _table_exists(con, "marts", "fct__satellite_master"):
        cur = con.execute("select m.satcat_id, " + ", ".join(f"m.{c}" for c in cph.CATALOGUE_FIELDS[1:]) +
                          " from marts.fct__satellite_master as m join _backfill_ids as i on m.satcat_id = i.satcat_id")
        for row in cur.fetchall():
            facts[int(row[0])] = dict(zip(cph.CATALOGUE_FIELDS, row))
    if _table_exists(con, "marts", "fct__satellite_reentry"):
        for i, d, e in con.execute("select r.satcat_id, max(r.descent_date), max(r.descent_date_end) from "
                                   "marts.fct__satellite_reentry as r join _backfill_ids as b on r.satcat_id = b.satcat_id "
                                   "group by 1").fetchall():
            t = e or d
            if t is not None:
                descent[int(i)] = cph._aware(t)
    con.execute("drop table _backfill_ids")
    out, cutoff = [], {}
    for i in ids:
        rec = {**dict.fromkeys(cph.CATALOGUE_FIELDS), **facts.get(i, {}), "satcat_id": i, "epoch": None,
               **{v: None for v in cph.ELEMENT_FIELDS.values()}}
        rec["flag_space_station"] = int(rec.get("flag_space_station") or 0)
        out.append(rec)
        cutoff[i] = descent.get(i) or (last[i] + timedelta(hours=DECAYED_GRACE_H))
    return out, cutoff


def until_descent(screen_fn, cutoff):
    """The screen, keeping a pass only while both objects were still in orbit (before each one's cutoff)."""
    fn = screen_fn or scp.screen_parallel

    def screen(records, start, hours, **kw):
        passes, n = fn(records, start, hours, **kw)
        t = lambda p: scp.parse_utc(p["closest_utc"])  # noqa: E731
        keep = [p for p in passes if all(t(p) < cutoff.get(int(p[o]["satcat_id"]), t(p) + timedelta(seconds=1))
                                         for o in ("a", "b"))]
        return keep, n
    return screen


def _commit_day(con, rows, run_row, gap):
    """One backfill sub-window: its rows and run row, or its gap; append only, refused when the window is done."""
    con.execute("begin transaction")
    try:
        ws, we = run_row["window_start"], run_row["window_end"]
        done = [(a, b) for a, b in cph.backfill_done_intervals(con) if a < we and b > ws]
        if done:
            raise RuntimeError(f"backfill window {_iso(ws)} is already done")
        if gap is not None:
            cph._insert(con, f"{DB}.close_pass_rescreen_gap", cph.GAP_COLUMNS, [gap])
        else:
            cph._insert(con, f"{DB}.close_pass_rescreen", cph.RESCREEN_COLUMNS, rows)
            cph._insert(con, f"{DB}.close_pass_rescreen_run", cph.RUN_COLUMNS, [run_row])
        con.execute("commit")
    except BaseException:
        con.execute("rollback")
        raise


def run_backfill(db, run_id, started, store_dirs, predictions_dir=None, ops_db=None, lo=None, hi=None, workers=2,
                 budget_s=DEFAULT_BUDGET_MIN * 60, without_predictions=False, records_fn=None, screen_fn=None,
                 log=print):
    """(a) then (b) on `db` (the build copy). Returns a stage dict. A setup error raises (nothing is stored); an error in
    a day stops the loop and keeps the days already committed (status warn)."""
    t0 = time.time()
    run_start = cph.run_start_minute(started)
    stage = {"stage": "screen:close_pass_backfill", "status": "ok", "run_id": run_id}
    export_mod, connect = scp._pipeline_imports()
    with connect(db) as con:
        ensure_backfill_tables(con)
        plan_from, plan_until, note = ensure_plan(con, run_id)
        stage["plan"] = {"from": _iso(plan_from), "until": _iso(plan_until), "note": note}
        stage["predictions"] = load_predictions(con, predictions_dir, plan_until, run_id, ops_db)
        have_preds = predictions_available(con)
        windows = day_windows(plan_from, plan_until, lo, hi)
        frozen = frozen_days(con)
        done_iv = cph.backfill_done_intervals(con)
        runs = store_runs(store_dirs)
        files = [f for d in store_dirs for src in cph.STORE_SOURCES for f in sorted((Path(d) / src).rglob("*.parquet"))]
        records = None
        done, skipped, stopped = [], [], None
        for k, (ws, we) in enumerate(windows):
            if any(a < we and b > ws for a, b in done_iv):
                skipped.append({"day": ws.date().isoformat(), "why": "already done"})
                continue
            if ws.date() in frozen:
                skipped.append({"day": ws.date().isoformat(), "why": "frozen"})
                continue
            if we > PREDICTIONS_FROM and not have_preds and not without_predictions:
                stopped = (f"waiting for the predictions since 18 Dec ({stage['predictions']['status']}): days from "
                           f"{ws.date()} are re-screened once they are loaded, so the re-check sees them")
                break
            if budget_s is not None and time.time() - t0 > budget_s:
                stopped = f"budget of {budget_s / 60:.0f} min reached before {ws.date()}; the next chunk carries on"
                break
            t1 = time.time()
            vhi = we + timedelta(hours=cph.RESCREEN_LAG_H)      # the scheduled stage's run for this window
            captured = sorted(t for t in runs if t <= vhi)
            if not any(ws <= t <= vhi for t in runs):
                gap = {"gap_start": ws, "gap_end": we, "recorded_by_run_id": run_id, "reason": "no_store_data",
                       "detail": f"backfill: no element sets captured between {_iso(ws)} and {_iso(vhi)}"}
                row = cph._run_row(rescreen_run_id=run_id, sub_window=k, run_start=run_start, window_start=ws,
                                   window_end=we)
                _commit_day(con, [], row, gap)
                done.append({"day": ws.date().isoformat(), "gap": "no_store_data"})
                continue
            try:
                if records is None:
                    records = records_fn() if records_fn else scp.records_from_db(con, export_mod)
                    gone, cutoff = decayed_records(con, records, files)
                    records = records + gone
                    screen = until_descent(screen_fn, cutoff)
                    stage["objects_not_in_todays_records"] = len(gone)
                lo_set = ws - timedelta(days=scp.MAX_SET_AGE_DAYS + 1)
                sets = cph.candidate_sets(con, files, False, lo_set, vhi)
                recs = cph.chosen_records(masked_records(records, vhi), sets, we)
                preds = cph._shown_in(con, ws, we)
                previous = [r for r in cph.rescreen_rows_between(con, ws - timedelta(seconds=cph.MATCH_S), ws)
                            if r["found_by"] == "screen"]
                remaining = None if budget_s is None else max(60.0, budget_s - (time.time() - t0))
                rows, counts = cph.rescreen_window(recs, ws, we, preds, previous, workers, remaining, screen, log)
                pull = captured[-1] if captured else None
                for r in rows:
                    r.update(rescreen_run_id=run_id, sub_window=k, window_start=ws, window_end=we, element_pull_utc=pull)
                row = cph._run_row(rescreen_run_id=run_id, sub_window=k, run_start=run_start, element_pull_utc=pull,
                                   status="ok", reason="backfill", window_start=ws, window_end=we,
                                   catch_up_h=round((we - ws).total_seconds() / 3600.0, 3),
                                   objects_screened=counts["objects_screened"], passes_found=counts["passes_found"],
                                   rechecks=counts["rechecks"], not_rescreened=counts["not_rescreened"],
                                   share_set_after_window_end=counts["share"], error_table_version=scp.error_table()[1],
                                   workers=workers, duration_s=round(time.time() - t1, 1))
                _commit_day(con, rows, row, None)
            except Exception as exc:  # noqa: BLE001 - the days already committed stay; the next chunk carries on
                stopped = f"{ws.date()}: {type(exc).__name__}: {str(exc)[:300]}"
                stage["status"] = "warn"
                break
            done.append({"day": ws.date().isoformat(), "rows": len(rows), "passes": counts["passes_found"],
                         "rechecks": counts["rechecks"], "predictions": len(preds),
                         "duration_s": round(time.time() - t1, 1)})
            log(f"backfill {ws.date()}: {counts['passes_found']} passes, {counts['rechecks']} re-checks, "
                f"{len(preds)} predictions ({time.time() - t1:.0f} s)")
        left = [w for w in day_windows(plan_from, plan_until)
                if not any(a < w[1] and b > w[0] for a, b in cph.backfill_done_intervals(con))
                and w[0].date() not in frozen]
    stage.update(days_done=done, days_skipped=skipped, stopped=stopped,
                 days_left=len(left), next_day=left[0][0].date().isoformat() if left else None,
                 duration_s=round(time.time() - t0, 1))
    if stopped and stage["status"] == "ok" and "waiting for the predictions" in stopped:
        stage["status"] = "warn"
    return stage


# ---- the run: build copy, backfill, day files, swap, audit row, export -----------------------------------------------

def _store_dirs(data_dir, override=None):
    if override:
        return [Path(override)], None
    marker = Path(data_dir) / WORK_DIR / FETCH_MARKER
    if marker.exists():
        m = json.loads(marker.read_text(encoding="utf-8"))
        if m.get("store") != "ok":
            return None, f"the store months were not downloaded ({m.get('store')})"
        return [Path(data_dir) / "orbit_history_cache" / "store"], None
    if os.environ.get("SATTRACK_S3_BUCKET"):
        return None, "fetch has not run (no close_pass_backfill/fetch.json)"
    return [Path(data_dir) / "orbit_history"], None


def cmd_run(args) -> int:
    scp._pipeline_imports()
    from sattrack_ingest import audit, runlog
    from sattrack_ingest.config import BUILD_DB, DATA_DIR, LIVE_DB, OPS_DB, connect
    started = datetime.now(UTC)
    run_id = cph.BACKFILL_RUN_PREFIX + started.strftime("%Y-%m-%dT%H%M%SZ")
    stages = []
    dirs, why = _store_dirs(DATA_DIR, args.store)
    if why:
        print(f"close-pass backfill: not run ({why})")
        return 2
    lo = datetime.combine(date.fromisoformat(args.from_day), datetime.min.time(), UTC) if args.from_day else None
    hi = datetime.combine(date.fromisoformat(args.to_day), datetime.min.time(), UTC) if args.to_day else None
    BUILD_DB.unlink(missing_ok=True)
    shutil.copyfile(LIVE_DB, BUILD_DB)
    try:
        stage = run_backfill(BUILD_DB, run_id, started, dirs, DATA_DIR / WORK_DIR / "predictions", OPS_DB, lo, hi,
                             args.workers, args.budget_min * 60, args.without_predictions, log=print)
    except Exception as exc:  # noqa: BLE001 - nothing stored: the build copy is discarded
        BUILD_DB.unlink(missing_ok=True)
        print(audit.scrub(f"close-pass backfill: not run ({type(exc).__name__}: {exc})"))
        return 1
    stages.append(stage)
    record = DATA_DIR / cph.PUBLISHED_STATE
    published = json.loads(record.read_text(encoding="utf-8")).get("days", {}) if record.exists() else None
    days = cph.run_days(BUILD_DB, run_id, DATA_DIR / cph.DAY_FILE_DIR, log=print, published=published)
    stages.append(days)
    os.replace(BUILD_DB, LIVE_DB)
    stages.append({"stage": "swap", "status": "ok", "detail": "renamed build DB over live DB"})
    finished = datetime.now(UTC)
    overall = "ok" if all(s["status"] == "ok" for s in stages) else "warn"
    with connect(LIVE_DB, read_only=True) as live:
        snap = live.execute("select schema_name, table_name from duckdb_tables() where schema_name in "
                            "('marts', 'marts_tracking', 'intermediate', 'staging')").fetchall()
        counts = [(s, t, live.execute(f'select count(*) from {s}."{t}"').fetchone()[0]) for s, t in snap]
    with audit.ops() as ops:
        for s, t, n in counts:   # the health page compares each run with the previous one's snapshot
            ops.execute("insert into audit.table_snapshot values (?, ?, ?, ?, ?)", [run_id, s, t, n, finished])
        ops.execute("insert into audit.pipeline_run values (?, ?, ?, ?, ?, ?, ?, ?)",
                    [run_id, started, finished, overall, "backfill", os.environ.get("SATTRACK_GIT_SHA"),
                     audit.json_dumps({"python": sys.version.split()[0]}), audit.json_dumps(stages)])
    export = subprocess.run([sys.executable, str(Path(_HERE) / "export_app_csvs.py")], check=False,
                            stdout=subprocess.DEVNULL)
    reports = {"app_csv": export.returncode}
    try:
        text = runlog.render(run_id=run_id, command="close_pass_backfill.py " + " ".join(sys.argv[2:]),
                             trigger="backfill", git_sha=os.environ.get("SATTRACK_GIT_SHA"), versions={},
                             started=started, finished=datetime.now(UTC), overall=overall, units={}, stages=stages,
                             reports=reports, row_changes=[])
        runlog.write(runlog.log_path(DATA_DIR, run_id, started), text)
    except Exception as exc:  # noqa: BLE001
        print(f"run log not written ({type(exc).__name__})")
    print(json.dumps({"run_id": run_id, "overall": overall, "stages": stages, "reports": reports}, indent=1,
                     default=str))
    # the last stdout line is the public summary for the Actions log: statuses, counts and dates only
    print(f"close-pass backfill {run_id}: {overall}; days done {len(stage['days_done'])}, left {stage['days_left']}, "
          f"next {stage['next_day']}; predictions {stage['predictions'].get('status')} "
          f"({stage['predictions'].get('runs_loaded', 0)} runs); day files {days.get('files_written', 0)}; "
          f"export exit {export.returncode}" + (f"; stopped: {_public(stage['stopped'])}" if stage["stopped"] else ""))
    return 0 if overall == "ok" and export.returncode == 0 else 2


def _public(text):
    """A stop reason for the public log: its leading sentence only, without an exception's message."""
    return re.split(r": [A-Z]\w+(Error|Exception)", str(text))[0][:160]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch", help="read-only downloads (pipeline role)")
    sp = sub.add_parser("stage-predictions", help="the owner's one-off, admin profile: stage the versions under "
                                                  "warehouse/close_pass_backfill/predictions/")
    sp.add_argument("--profile", default=None, help="the AWS CLI profile with admin rights on the bucket")
    sp.add_argument("--bucket", default=None, help="the data bucket (default $SATTRACK_S3_BUCKET)")
    sp.add_argument("--dry-run", action="store_true", help="only list the versions it would copy")
    r = sub.add_parser("run", help="the backfill (no AWS access)")
    r.add_argument("--from", dest="from_day", default=None, help="first UTC day to do (default the plan's start)")
    r.add_argument("--to", dest="to_day", default=None, help="day to stop before (default the plan's end)")
    r.add_argument("--workers", type=int, default=int(os.environ.get("SATTRACK_CLOSE_PASS_WORKERS") or 2))
    r.add_argument("--budget-min", type=float, default=DEFAULT_BUDGET_MIN)
    r.add_argument("--without-predictions", action="store_true",
                   help="re-screen days from 18 Dec even if no predictions were recovered (owner's decision)")
    r.add_argument("--store", default=None, help="a local orbit history store folder (laptop dry run)")
    a = ap.parse_args(argv)
    return {"fetch": cmd_fetch, "stage-predictions": cmd_stage_predictions, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
