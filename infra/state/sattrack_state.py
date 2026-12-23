"""SatTrack run state in S3: pull before a run, push (promote) after it. Used by .github/workflows/pipeline.yml.

Setup and the bucket's access rules: infra/aws/README.md.

Layout in the private bucket (versioning on):
  state/manifest.json            the commit point; every write is conditional (If-Match / If-None-Match)
  warehouse/sattrack.duckdb      live DB, fixed key; the manifest names the exact VersionId that is "good"
  warehouse/sattrack_ops.duckdb  ops DB (Elementary + audit, incl. the Space-Track login backoff counter)
  raw_history/<schema>/<table>/<run_id>.parquet   write-once, expired by a lifecycle rule
  orbit_history/spacetrack_gp/year=YYYY/month=MM/<run_id>.parquet   write-once, never expired (D-087): each GP
                                 element set once. Skipped with a warning while the role may not write the prefix
  reports/health/*, reports/data_summary.html      latest pages (versioned)
  app/satcat_tle.csv             what the Heroku app reads (fixed keys, versioned)
  app/last_data_update.csv
  app/manifest.json              the export's own manifest (rows, sha256, as-of dates)
  app/current.json               pointer, written LAST: names the exact VersionId + SHA-256 of each CSV
  app/history/...                orbit history for the app (D-106): frozen/<id>.json.br, recent/<n>.json.br,
                                 recent_manoeuvres.json.{br,gz}, then index.json LAST. Only when the run made them
  orbit_history/_derived/...     daily summary, noise and manoeuvre events per closed month: write-once (D-106)
  app/close_passes/history/YYYY-MM-DD.json.{br,gz}   close-pass history day files (D-111): only the days the run
                                 changed, uploaded BEFORE the pointer, each checked against the run's
                                 close_pass_history_index dataset (which the pointer names), so the app never sees an
                                 index naming a file that is not there. If they disagree, only the history is held
                                 back: the pointer names the previous index and the rest goes live
  warehouse/close_pass_history_published.json   what the history has in S3 (day -> SHA-256s, the index's pointer
                                 entries); written after the pointer, copied into the data dir by pull
  logs/YYYY/MM/DD/<run_id>.log   the run's summary log (command, stage results; never printed to the
                                 public Actions log). <run_tag>_console.log only if the pipeline wrote none.

Rules (fail closed, keep last good data):
  * pull: no manifest -> exit 1 (state must be seeded once with `seed`); a download whose SHA-256 does
    not match the manifest -> exit 1. Nothing then runs, so Space-Track is never called without the
    persisted login-backoff counter.
  * pull: the run gate (MIN_HOURS_BETWEEN_RUNS, 3 hours: D-078) counts from last_promoted_at, the last run
    whose build went live (ok or warn), so back-to-back manual runs during a stretch of warn runs can't call
    Space-Track GP again within hours. A manifest written before that key existed falls back to last_ok_at.
    --force skips the gate.
  * push: the live DB is promoted only when the pipeline finished (a new audit.pipeline_run row),
    its status is ok/warn and the required marts open with rows. The ops DB is promoted whenever it
    opens cleanly, so failed logins are remembered. The manifest is written with If-Match on the ETag
    read at pull time, so a concurrent run can never overwrite a newer commit.
  * This script prints key names, sizes and statuses only - never data or credentials.

Commands:
  pull  [--force] [--min-hours H]     download state; writes run=true|false to $GITHUB_OUTPUT
  push  --pipeline-exit N [--log-file P] [--dry-run] [--keep-run-gate]
        --keep-run-gate: the close-pass backfill (close-pass-backfill.yml): promote and publish as usual, but leave
        the run gate's last_promoted_at / last_ok_at as they were, so the next scheduled run is not held back.
        --dry-run: upload the run's private log and report what would be promoted, but write nothing else
        (no DBs, raw history, manifest, pages or app data): the committed state is left exactly as it was.
  push-history [--log-file P] [--dry-run]
        the monthly orbit-history workflow (D-106): private log, then publish_history if the build reported ok;
        no manifest, warehouse or app CSV is touched
  seed                                one-time, run by the admin from the laptop (phase 1 cutover)
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

MANIFEST_KEY = "state/manifest.json"
LIVE_KEY = "warehouse/sattrack.duckdb"
OPS_KEY = "warehouse/sattrack_ops.duckdb"
APP_PREFIX = "app/"
APP_POINTER_KEY = "app/current.json"
APP_CSVS = ["satcat_tle.csv", "last_data_update.csv"]   # written by scripts/export_app_csvs.py into DATA_DIR/app/
# Every other file the export's manifest lists (the browser datasets, e.g. objects.json.br / .gz) is published too,
# under the same pointer, so a run's CSVs and datasets always go live together (decision D-010).
REQUIRED_MARTS = [("marts", "fct__satellite_master"), ("marts_tracking", "fct__gp_elements")]
PROMOTABLE_STATUSES = {"ok", "warn"}
DUCKDB_STORAGE_VERSION = "v1.4.0"   # keep in step with ingestion/sattrack_ingest/config.py
# The run gate (D-001, D-078): no run within this many hours of the last one whose data went live. Half the 6 hours
# between scheduled dispatches (it was 12 of 24), so a dispatch that EventBridge delivers up to an hour late, or a
# slow run, never makes the next scheduled run skip, while a second dispatch soon after a run (manual, or a retry
# after a lost response) still does nothing. .github/scripts/pipeline_report.py words its skip message from the
# same number (GATE_HOURS); pipeline/ingestion/tests/test_run_cadence.py keeps the two and the schedule in step.
MIN_HOURS_BETWEEN_RUNS = 3.0


def log(msg: str) -> None:
    print(f"[state] {msg}", flush=True)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


HISTORY_UPLOAD_THREADS = 32   # the first monthly push is ~69,000 small frozen files (D-106 measurements)


def s3():
    import boto3  # region and credentials come from the environment (configure-aws-credentials)
    from botocore.config import Config
    return boto3.client("s3", config=Config(max_pool_connections=HISTORY_UPLOAD_THREADS))


def bucket() -> str:
    name = os.environ.get("SATTRACK_S3_BUCKET")
    if not name:
        sys.exit("SATTRACK_S3_BUCKET is not set")
    return name


def data_dir() -> Path:
    d = os.environ.get("SATTRACK_DATA_DIR")
    if not d:
        sys.exit("SATTRACK_DATA_DIR is not set")
    return Path(d)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def github_output(**kv) -> None:
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            for k, v in kv.items():
                f.write(f"{k}={v}\n")


def read_manifest(client):
    """Return (manifest, etag) or (None, None) when no state has been committed yet."""
    from botocore.exceptions import ClientError
    try:
        obj = client.get_object(Bucket=bucket(), Key=MANIFEST_KEY)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return None, None
        raise
    return json.loads(obj["Body"].read()), obj["ETag"]


def put_file(client, key: str, path: Path, *, create_only: bool = False, quiet: bool = False) -> dict:
    digest = sha256_file(path)
    extra = {"IfNoneMatch": "*"} if create_only else {}
    with path.open("rb") as body:
        resp = client.put_object(Bucket=bucket(), Key=key, Body=body,
                                 ChecksumSHA256=base64.b64encode(bytes.fromhex(digest)).decode(), **extra)
    if not quiet:
        log(f"uploaded {key} ({path.stat().st_size:,} bytes)")
    return {"key": key, "version_id": resp.get("VersionId"), "sha256": digest}


def get_version(client, entry: dict, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    client.download_file(bucket(), entry["key"], str(dest), ExtraArgs={"VersionId": entry["version_id"]})
    if sha256_file(dest) != entry["sha256"]:
        dest.unlink(missing_ok=True)
        sys.exit(f"checksum mismatch for {entry['key']} - refusing to run on unverified state")
    log(f"downloaded {entry['key']} ({dest.stat().st_size:,} bytes, verified)")


def duck(path: Path, read_only: bool = True):
    import duckdb
    cfg = {} if read_only else {"storage_compatibility_version": DUCKDB_STORAGE_VERSION}
    return duckdb.connect(str(path), read_only=read_only, config=cfg)


def latest_run(ops_path: Path):
    """(run_id, status) of the newest audit.pipeline_run row, or (None, None)."""
    if not ops_path.exists():
        return None, None
    try:
        with duck(ops_path) as con:
            row = con.execute("select run_id, status from audit.pipeline_run order by started_at desc limit 1").fetchone()
    except Exception as exc:  # noqa: BLE001 - reported by type only
        log(f"ops DB unreadable ({type(exc).__name__})")
        return None, None
    return (row[0], row[1]) if row else (None, None)


def live_db_ok(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        with duck(path) as con:
            for schema, table in REQUIRED_MARTS:
                if con.execute(f'select count(*) from {schema}."{table}"').fetchone()[0] <= 0:
                    log(f"integrity: {schema}.{table} is empty")
                    return False
    except Exception as exc:  # noqa: BLE001
        log(f"integrity: live DB check failed ({type(exc).__name__})")
        return False
    return True


def publish_app(client, export: Path, run_id: str, now: datetime, history=None) -> None:
    """Publish the export so the app always sees every file (the CSVs and the browser datasets) from the same run.

    Fixed keys + S3 versioning: each file the export's manifest lists is uploaded (new VersionId), then
    app/current.json - the pointer - is written last, naming the exact VersionId and SHA-256 of each file (and,
    for a dataset file, its dataset name and schema version). The app reads the pointer first and then
    fetches those exact versions, so it can never pair one run's satellites with another run's freshness row.
    A failed or partial upload leaves the old pointer in place; superseded versions stay readable for the
    rollback window (noncurrent-version lifecycle rule), and the current versions never expire.
    `history` (the close-pass history, D-111) runs once the export has passed its checks and before any of its files
    is uploaded, and returns a HistoryPlan. When the plan holds the history back, the export's history index is not
    uploaded and the pointer names the previous one instead (so the app keeps serving it and the day files it names);
    everything else is published as usual (owner, 23 Dec 2026: "Hold back history files").
    """
    try:
        export_manifest = json.loads((export / "manifest.json").read_text(encoding="utf-8"))
        listed = {f["file"]: f for f in export_manifest["files"]}
        if any(name not in listed for name in APP_CSVS):
            raise KeyError("app csv")
        for name, entry in listed.items():   # the export's own checksums must match what is on disk
            if "/" in name or "\\" in name or sha256_file(export / name) != entry["sha256"]:
                raise ValueError(name)
    except Exception as exc:  # noqa: BLE001 - reported by type only
        log(f"no valid app export ({type(exc).__name__}) - app data left unchanged")
        return
    plan = history() if history is not None else None
    held = plan is not None and not plan.ok
    files = {}
    for name in APP_CSVS + sorted(set(listed) - set(APP_CSVS)):
        if held and name in CLOSE_PASS_HISTORY_INDEX_FILES:
            continue
        entry = put_file(client, APP_PREFIX + name, export / name)
        files[name] = {"key": entry["key"], "version_id": entry["version_id"], "sha256": entry["sha256"],
                       "rows": listed[name]["rows"]}
        for extra in ("dataset", "schema"):
            if extra in listed[name]:
                files[name][extra] = listed[name][extra]
    if plan is not None:   # the previous index, while this run's is held back or missing from the export
        for name, entry in (plan.carried or {}).items():
            files.setdefault(name, entry)
    put_file(client, APP_PREFIX + "manifest.json", export / "manifest.json")
    pointer = {"schema": 1, "run_id": run_id, "export_run_id": export_manifest.get("run_id"),
               "generated_at": export_manifest.get("generated_at"), "published_at": now.isoformat(),
               "files": files}
    client.put_object(Bucket=bucket(), Key=APP_POINTER_KEY, Body=json.dumps(pointer, indent=1).encode(),
                      ContentType="application/json")
    log("app pointer written (app/current.json)")
    if plan is not None and plan.ok and plan.after is not None:
        try:
            plan.after(files)
        except Exception as exc:  # noqa: BLE001 - the next run publishes the days again
            log(f"WARNING: close-pass history record not written ({type(exc).__name__}); the next run republishes")


CLOSE_PASS_HISTORY_DIR = "app_close_pass_history"   # written by pipeline/scripts/close_pass_history.py days
CLOSE_PASS_HISTORY_PREFIX = "app/close_passes/history/"
CLOSE_PASS_HISTORY_INDEX = "close_pass_history_index.json.gz"   # in the export (DATA_DIR/app), gzip copy


CLOSE_PASS_HISTORY_INDEX_FILES = ("close_pass_history_index.json.br", "close_pass_history_index.json.gz")
# What the history has put in S3: {"days": {day: {br_sha256, gz_sha256}}, "index_files": {name: pointer entry}}.
# Under warehouse/, which the pipeline role can read and write (it cannot read app/); pull copies it into the data
# dir so the day step can publish again any day whose files never reached S3.
CLOSE_PASS_HISTORY_STATE_KEY = "warehouse/close_pass_history_published.json"
CLOSE_PASS_HISTORY_STATE_LOCAL = ".state/close_pass_history_published.json"


class HistoryMismatch(Exception):
    """The run's day files and its history index do not agree: the history is held back this run."""


class HistoryPlan:
    """ok: publish this run's index (its day files are already up). carried: pointer entries of the previous index,
    named when this run's is not published. after: called with the pointer's files once the pointer is written."""

    def __init__(self, ok, carried=None, after=None, reason=None):
        self.ok, self.carried, self.after, self.reason = ok, carried, after, reason


def read_history_state(client) -> dict:
    """The history's published record; {} before the first publish. Raises on any other read error."""
    from botocore.exceptions import ClientError
    try:
        return json.loads(client.get_object(Bucket=bucket(), Key=CLOSE_PASS_HISTORY_STATE_KEY)["Body"].read())
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return {}
        raise


def publish_close_pass_history(client, d: Path) -> HistoryPlan:
    """The close-pass history's part of the app publish (D-111). Every day in the run's close_pass_history_index
    must have both files either in this run's DATA_DIR/app_close_pass_history with the SHA-256 the index names, or
    already in S3 with it (the published record); every local file must be a day of the index. Then the local files
    are uploaded (before the pointer) and the plan publishes the index; the record is written after the pointer.
    Otherwise nothing of the history is uploaded and the plan names the previous index, so the app keeps serving it
    and its day files while the rest of the run's data goes live (owner, 23 Dec 2026). The next good run catches up:
    the day step writes out again every day the record lacks. Never raises."""
    import gzip
    try:
        state = read_history_state(client)
    except Exception as exc:  # noqa: BLE001 - reported by type only
        log(f"WARNING: close-pass history held back: its published record is unreadable ({type(exc).__name__})")
        return HistoryPlan(False, None, reason="record unreadable")
    carried = state.get("index_files") or None
    folder = d / CLOSE_PASS_HISTORY_DIR
    files = sorted(p for p in folder.glob("*.json.*")) if folder.exists() else []
    index_path = d / "app" / CLOSE_PASS_HISTORY_INDEX
    try:
        try:
            listed = {f["file"] for f in json.loads((d / "app" / "manifest.json").read_text(encoding="utf-8"))["files"]}
        except Exception:  # noqa: BLE001 - publish_app reports a bad export
            listed = set()
        if not index_path.exists() or not set(CLOSE_PASS_HISTORY_INDEX_FILES) <= listed:   # a stale file is not the run's
            if files:
                raise HistoryMismatch("day files but no close_pass_history_index in the export")
            return HistoryPlan(False, carried, reason="no index in the export")
        index = json.loads(gzip.decompress(index_path.read_bytes()))
        by_day = {r["day"]: r for r in index.get("records", [])}
        local = {}
        for f in files:
            day, _, enc = f.name.partition(".json.")
            row = by_day.get(day)
            if row is None or enc not in ("br", "gz") or sha256_file(f) != row[f"{enc}_sha256"]:
                raise HistoryMismatch(f"{f.name} does not match the run's history index")
            local.setdefault(day, set()).add(enc)
        days = state.get("days", {})
        for day, row in by_day.items():
            want = {"br_sha256": row["br_sha256"], "gz_sha256": row["gz_sha256"]}
            if local.get(day) != {"br", "gz"} and days.get(day) != want:
                raise HistoryMismatch(f"{day} is in the index but its files are neither in this run nor in S3")
        for f in files:
            put_file(client, CLOSE_PASS_HISTORY_PREFIX + f.name, f, quiet=True)
    except Exception as exc:  # noqa: BLE001 - reported by type only; a part-done upload is redone next run
        log(f"WARNING: close-pass history held back ({type(exc).__name__}: {str(exc)[:200]}) - the previous history "
            f"index stays; the rest of the app data is published")
        return HistoryPlan(False, carried, reason=type(exc).__name__)
    log(f"close-pass history: {len(files)} day files uploaded (before the pointer)")

    def after(pointer_files):
        record = {"schema": 1, "days": {day: {"br_sha256": r["br_sha256"], "gz_sha256": r["gz_sha256"]}
                                        for day, r in sorted(by_day.items())},
                  "index_files": {n: pointer_files[n] for n in CLOSE_PASS_HISTORY_INDEX_FILES if n in pointer_files}}
        client.put_object(Bucket=bucket(), Key=CLOSE_PASS_HISTORY_STATE_KEY,
                          Body=json.dumps(record, indent=1).encode(), ContentType="application/json")
    return HistoryPlan(True, None, after)


def pull_history_state(client, d: Path) -> None:
    """Copy the history's published record into the data dir for the day step. Never fails the pull."""
    try:
        state = read_history_state(client)
    except Exception as exc:  # noqa: BLE001
        log(f"WARNING: close-pass history record unreadable ({type(exc).__name__}); the day step builds as usual")
        return
    if state:
        path = d / CLOSE_PASS_HISTORY_STATE_LOCAL
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")


ORBIT_HISTORY_PREFIX = "orbit_history/"


def push_orbit_history(client, store: Path) -> int:
    """Upload this run's orbit-history files (D-087) create-only. Returns the number uploaded.

    While the bucket rule that lets the pipeline role write orbit_history/ is not deployed (the template change in
    the PR that built this), S3 answers AccessDenied: the files are skipped with a warning and the run goes on,
    exactly as before the store existed. Any other error is raised, as for raw_history/."""
    from botocore.exceptions import ClientError
    if not store.exists():
        return 0
    uploaded = 0
    for f in sorted(store.rglob("*.parquet")):
        try:
            put_file(client, ORBIT_HISTORY_PREFIX + f.relative_to(store).as_posix(), f, create_only=True)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") not in ("AccessDenied", "403"):
                raise
            log("WARNING: not allowed to write orbit_history/ (the D-087 bucket rule is not deployed yet) - "
                "orbit history skipped this run; nothing else is affected")
            return uploaded
        uploaded += 1
    return uploaded


HISTORY_PREFIX = "app/history/"
DERIVED_NEW_LIST = "_new_this_run.txt"   # written by sattrack_ingest.orbit_history_products (D-106)


def publish_history(client, d: Path) -> dict:
    """Publish this run's orbit-history products (D-102, D-106), if the run made any.

    1. New derived store files (`orbit_history/_derived/...`, listed in `_new_this_run.txt`) are uploaded
       create-only, like the rest of orbit_history/.
    2. The app files under `app/history/` (frozen files in the month after a month closes, the 128 recent blocks,
       recent_manoeuvres.json.br/.gz), then `app/history/index.json` LAST, so the app never sees an index naming a
       build whose files are not all there. A failure leaves the previous index (and so the previous build) in use.
    Returns counts."""
    from botocore.exceptions import ClientError
    out = {"derived": 0, "app_files": 0}
    derived = d / "orbit_history_cache" / "_derived"
    listed = derived / DERIVED_NEW_LIST
    if listed.exists():
        for rel in sorted(set(listed.read_text(encoding="utf-8").split())):
            try:
                put_file(client, ORBIT_HISTORY_PREFIX + "_derived/" + rel, derived / rel, create_only=True)
                out["derived"] += 1
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") not in ("PreconditionFailed", "412"):
                    raise
    app = d / "app_history"
    index = app / "index.json"
    if not index.exists():
        return out
    from concurrent.futures import ThreadPoolExecutor
    files = sorted(p for p in app.rglob("*") if p.is_file() and p != index)
    with ThreadPoolExecutor(HISTORY_UPLOAD_THREADS) as pool:   # ~69,000 small files after a month closes
        for _ in pool.map(lambda f: put_file(client, HISTORY_PREFIX + f.relative_to(app).as_posix(), f, quiet=True),
                          files):
            out["app_files"] += 1
    put_file(client, HISTORY_PREFIX + "index.json", index)
    log(f"orbit history published: {out['app_files']} app files, {out['derived']} derived files, index last")
    return out


# --------------------------------------------------------------------------------------------- commands
def cmd_pull(args) -> int:
    client, d = s3(), data_dir()
    wh = d / "warehouse"
    manifest, etag = read_manifest(client)
    if manifest is None:
        log("no committed state (state/manifest.json missing) - seed it once from the laptop; not running")
        github_output(run="false")
        return 1
    gate_from = manifest.get("last_promoted_at") or manifest.get("last_ok_at")   # last_ok_at: older manifests
    if gate_from and not args.force:
        age = utcnow() - datetime.fromisoformat(gate_from)
        if age < timedelta(hours=args.min_hours):
            log(f"last promoted run {age.total_seconds() / 3600:.1f} h ago - nothing to do")
            github_output(run="false")
            return 0
    get_version(client, manifest["live"], wh / "sattrack.duckdb")
    get_version(client, manifest["ops"], wh / "sattrack_ops.duckdb")
    prior_run_id, _ = latest_run(wh / "sattrack_ops.duckdb")
    marker = {"etag": etag, "pulled_at": utcnow().isoformat(), "prior_run_id": prior_run_id, "manifest": manifest}
    (d / ".state").mkdir(parents=True, exist_ok=True)
    (d / ".state" / "pull.json").write_text(json.dumps(marker), encoding="utf-8")
    pull_history_state(client, d)
    github_output(run="true")
    return 0


def cmd_push(args) -> int:
    client, d = s3(), data_dir()
    wh = d / "warehouse"
    marker = json.loads((d / ".state" / "pull.json").read_text(encoding="utf-8"))
    old = marker["manifest"]
    now = utcnow()
    run_tag = os.environ.get("GITHUB_RUN_ID", now.strftime("%Y%m%dT%H%M%SZ"))

    # Private log first: it is useful even when nothing else is promoted. run_pipeline.py writes one summary
    # log per run at <data>/logs/YYYY/MM/DD/<run_id>.log; it goes to the same key. Only when the pipeline
    # wrote none (it never started) is the console output uploaded instead, so there is always a record.
    summaries = sorted((d / "logs").rglob("*.log")) if (d / "logs").exists() else []
    for p in summaries:
        put_file(client, p.relative_to(d).as_posix(), p)
    if not summaries and args.log_file and Path(args.log_file).exists():
        put_file(client, f"logs/{now:%Y/%m/%d}/{run_tag}_console.log", Path(args.log_file))

    run_id, status = latest_run(wh / "sattrack_ops.duckdb")
    finished = run_id is not None and run_id != marker["prior_run_id"]
    if run_id is None:
        log("ops DB unreadable - committing nothing (last good state stays current)")
        return 1
    promote_live = finished and status in PROMOTABLE_STATUSES and live_db_ok(wh / "sattrack.duckdb")
    log(f"pipeline finished={finished} status={status if finished else 'n/a'} exit={args.pipeline_exit} "
        f"-> promote live={promote_live}")
    if args.dry_run:
        log("dry run: log uploaded; no DB, raw or orbit history, manifest, page or app data written (state unchanged)")
        return 0 if finished and args.pipeline_exit == 0 else 1

    # Raw history is write-once per run: upload whatever this run landed (also on a held build).
    raw = d / "raw_history"
    if raw.exists():
        for f in sorted(raw.rglob("*.parquet")):
            put_file(client, "raw_history/" + f.relative_to(raw).as_posix(), f, create_only=True)

    # Orbit history (D-087) is write-once too, and uploaded before the warehouse: if an upload fails, the run's
    # warehouse (which records the element sets as kept) is not promoted, so the next run keeps them again.
    push_orbit_history(client, d / "orbit_history")

    new = dict(old)
    new["ops"] = put_file(client, OPS_KEY, wh / "sattrack_ops.duckdb")
    if promote_live:
        new["live"] = put_file(client, LIVE_KEY, wh / "sattrack.duckdb")
        new["live"]["run_id"] = run_id
        if not getattr(args, "keep_run_gate", False):   # a backfill (no Space-Track call) must not delay the next scheduled run
            new["last_promoted_at"] = now.isoformat()   # the run gate counts from here (ok or warn)
            if status == "ok":
                new["last_ok_at"] = now.isoformat()
    new["last_run"] = {"run_id": run_id if finished else None, "status": status if finished else "crashed",
                       "promoted_live": promote_live, "at": now.isoformat(),
                       "github_run_id": os.environ.get("GITHUB_RUN_ID"), "git_sha": os.environ.get("GITHUB_SHA"),
                       "trigger": os.environ.get("SATTRACK_TRIGGER")}

    from botocore.exceptions import ClientError
    try:  # the commit point: compare-and-swap on the ETag read at pull time
        client.put_object(Bucket=bucket(), Key=MANIFEST_KEY, Body=json.dumps(new, indent=1).encode(),
                          ContentType="application/json", IfMatch=marker["etag"])
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code")
        log(f"manifest commit refused ({code}) - another run committed first; this run's uploads are ignored")
        return 1
    log("manifest committed")

    # After the commit: pages and the app data (a failure here leaves the previous app data in place).
    if promote_live:
        for page, key in [(d / "health" / "health.html", "reports/health/health.html"),
                          (d / "health" / "health.json", "reports/health/health.json"),
                          (d / "reports" / "data_summary.html", "reports/data_summary.html")]:
            if page.exists():
                put_file(client, key, page)
        # D-111: the close-pass history's day files go up after the export is checked and before its files and the
        # pointer; a problem with them holds back only the history (the pointer names the previous index)
        publish_app(client, d / "app", run_id, now, history=lambda: publish_close_pass_history(client, d))
        try:   # the orbit-history step is on by default (D-106): a failure here never fails a committed run
            publish_history(client, d)
        except Exception as exc:  # noqa: BLE001 - the last published history build stays
            log(f"WARNING: orbit history not published ({type(exc).__name__}) - the last published build stays")
    return 0 if finished and args.pipeline_exit == 0 else 1


def cmd_push_history(args) -> int:
    """The monthly orbit-history workflow's publish step (D-106): the private log, then publish_history (new derived
    files create-only, app files, index last). Touches no manifest, warehouse or app CSV. Exit 1 unless the build
    reported ok (nothing is published then; the last published build stays)."""
    client, d = s3(), data_dir()
    now = utcnow()
    run_tag = os.environ.get("GITHUB_RUN_ID", now.strftime("%Y%m%dT%H%M%SZ"))
    if args.log_file and Path(args.log_file).exists():
        put_file(client, f"logs/{now:%Y/%m/%d}/{run_tag}_orbit_history_monthly.log", Path(args.log_file))
    report = d / "app_history_report.json"
    status = json.loads(report.read_text(encoding="utf-8")).get("status") if report.exists() else None
    if status != "ok":
        log(f"orbit history build status={status or 'missing'} - nothing published (the last build stays)")
        return 1
    if args.dry_run:
        log("dry run: log uploaded; no orbit history published")
        return 0
    publish_history(client, d)
    return 0


def cmd_seed(args) -> int:
    """One-time cutover from the laptop, run with the admin's own AWS credentials."""
    client, d = s3(), data_dir()
    wh = d / "warehouse"
    manifest, _ = read_manifest(client)
    if manifest is not None:
        sys.exit("state already exists - seed refuses to overwrite it")
    if not live_db_ok(wh / "sattrack.duckdb"):
        sys.exit("local live DB missing or failing the integrity check - not seeding")
    run_id, status = latest_run(wh / "sattrack_ops.duckdb")
    live = put_file(client, LIVE_KEY, wh / "sattrack.duckdb")
    live["run_id"] = run_id
    new = {"schema": 1, "live": live, "ops": put_file(client, OPS_KEY, wh / "sattrack_ops.duckdb"),
           "last_ok_at": None, "last_promoted_at": None,
           "last_run": {"run_id": run_id, "status": status, "promoted_live": True, "at": utcnow().isoformat(),
                        "trigger": "seed-from-laptop"}}
    client.put_object(Bucket=bucket(), Key=MANIFEST_KEY, Body=json.dumps(new, indent=1).encode(),
                      ContentType="application/json", IfNoneMatch="*")
    log("seeded: manifest created")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("pull")
    pl.add_argument("--force", action="store_true", default=os.environ.get("SATTRACK_FORCE") == "true")
    pl.add_argument("--min-hours", type=float, default=MIN_HOURS_BETWEEN_RUNS)
    ps = sub.add_parser("push")
    ps.add_argument("--pipeline-exit", type=int, required=True)
    ps.add_argument("--log-file")
    ps.add_argument("--dry-run", action="store_true", default=os.environ.get("SATTRACK_DRY_RUN") == "true")
    ps.add_argument("--keep-run-gate", action="store_true",
                    help="leave last_promoted_at / last_ok_at as they were (the close-pass backfill, which never "
                         "calls Space-Track: the next scheduled run's 3-hour gate still counts from the last real run)")
    ph = sub.add_parser("push-history")
    ph.add_argument("--log-file")
    ph.add_argument("--dry-run", action="store_true", default=os.environ.get("SATTRACK_DRY_RUN") == "true")
    sub.add_parser("seed")
    args = p.parse_args()
    return {"pull": cmd_pull, "push": cmd_push, "push-history": cmd_push_history, "seed": cmd_seed}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
