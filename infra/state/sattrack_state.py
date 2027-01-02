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
  reports/visits.html            the private visits dashboard (visits_page.py), from site_stats/daily/<date>/<part>.json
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
  app/copies/v1/{runs|kept}/<dataset>/<YYYY-MM-DDTHHMMZ>.json.{br,gz}   dated copies of the datasets (D-122): each
                                 run's copies under runs/, the first run of each UTC day under kept/ (both kept for
                                 good, owner 24 Dec 2026), index/<YYYY-MM> month files listing copies older than 31
                                 days, plus "before v1" day copies promoted from the
                                 owner's backfill staging (warehouse/data_copies_backfill/v0/). Create-only, uploaded
                                 BEFORE the pointer; app/data_copies_index.json.{br,gz} (a dataset the pointer names)
                                 lists the last 31 days' copies and the month files (by version and checksum).
                                 Month files are rewritten only when a copy joins an old month. If any copy fails, only the copies are held back: the pointer
                                 names the previous index and the rest goes live
  warehouse/reference/<dataset>/<version>_<sha256's first 12 digits>.<ext>   SatTrack's own reference files (D-136):
                                 uploaded once by the admin, never by a run. pipeline/reference/files.json pins the
                                 version in use; pull puts it in the data dir's reference/ folder
  warehouse/{fleet_profiles|launches_past}_published.json   the pointer entries of the last such dataset published
                                 (D-134, D-135), written after the pointer. A run whose export lacks it names these again
  warehouse/data_copies_published.json   what the copies have in S3 (every live copy, the index's pointer entries);
                                 written after the pointer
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
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import visits_page  # noqa: E402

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


def publish_app(client, export: Path, run_id: str, now: datetime, history=None, copies=None) -> None:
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
    `copies` (D-122's dated copies) runs next, before any file is uploaded, and returns a CopiesPlan: its copies are
    already up; when it is ok its index files are published with the rest, otherwise the pointer names the previous
    index (the same "hold back only this part" rule).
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
    kept = {}
    for dataset in KEPT_DATASETS:
        if not set(kept_files(dataset)) <= set(listed):
            kept |= last_published(client, dataset)
    plan = history() if history is not None else None
    held = plan is not None and not plan.ok
    copy_plan = copies() if copies is not None else None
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
    if copy_plan is not None:
        if copy_plan.ok:
            for name, path in copy_plan.files.items():
                entry = put_file(client, APP_PREFIX + name, path)
                files[name] = {"key": entry["key"], "version_id": entry["version_id"], "sha256": entry["sha256"],
                               "rows": copy_plan.rows, "dataset": COPIES_INDEX, "schema": COPIES_INDEX_SCHEMA}
        for name, entry in (copy_plan.carried or {}).items():   # held back: the previous index stays
            files.setdefault(name, entry)
    for name, entry in kept.items():
        files.setdefault(name, entry)
    put_file(client, APP_PREFIX + "manifest.json", export / "manifest.json")
    pointer = {"schema": 1, "run_id": run_id, "export_run_id": export_manifest.get("run_id"),
               "generated_at": export_manifest.get("generated_at"), "published_at": now.isoformat(),
               "files": files}
    client.put_object(Bucket=bucket(), Key=APP_POINTER_KEY, Body=json.dumps(pointer, indent=1).encode(),
                      ContentType="application/json")
    log("app pointer written (app/current.json)")
    for dataset in KEPT_DATASETS:
        if set(kept_files(dataset)) <= set(listed):
            try:
                client.put_object(Bucket=bucket(), Key=kept_key(dataset), ContentType="application/json",
                                  Body=json.dumps({"schema": 1, "run_id": run_id,
                                                   "files": {n: files[n] for n in kept_files(dataset)}}, indent=1).encode())
            except Exception as exc:  # noqa: BLE001 - only a later run without the dataset would miss it
                log(f"WARNING: {dataset} record not written ({type(exc).__name__})")
    if plan is not None and plan.ok and plan.after is not None:
        try:
            plan.after(files)
        except Exception as exc:  # noqa: BLE001 - the next run publishes the days again
            log(f"WARNING: close-pass history record not written ({type(exc).__name__}); the next run republishes")
    if copy_plan is not None and copy_plan.ok and copy_plan.after is not None:
        try:
            copy_plan.after(files)
        except Exception as exc:  # noqa: BLE001 - the index in S3 is right; the next run's copies are held back
            log(f"WARNING: data copies record not written ({type(exc).__name__}); this run's copies are in S3 and in "
                "the published index, but the next run builds its index from the previous record, so they drop out")


# Datasets a run may leave out while the rest of its export is good: the Fleets pages' (D-134), made in its own step,
# the past launches (D-135), left out when their checks fail, the FCC filings (D-140), left out when their load or
# checks fail, and the re-entry pages' files (D-138) and the satellite stories' (D-156), left out one by one when their
# checks fail. The app refuses data that drops a dataset it serves,
# so the pointer then names the last one published, and the rest of the run's data still goes out.
KEPT_DATASETS = ("fleet_profiles", "launches_past", "fcc_filings", "reentries_past", "reentry_messages", "reentry_objects",
                 "station_crews", "station_components", "satellite_stories")


def kept_files(dataset: str) -> tuple[str, str]:
    return f"{dataset}.json.br", f"{dataset}.json.gz"


def kept_key(dataset: str) -> str:
    """The record of a dataset's last published files, under warehouse/: the role cannot read app/."""
    return f"warehouse/{dataset}_published.json"


def last_published(client, dataset: str) -> dict:
    """The pointer entries of the last published `dataset`; {} before the first one. Never raises."""
    from botocore.exceptions import ClientError
    try:
        kept = json.loads(client.get_object(Bucket=bucket(), Key=kept_key(dataset))["Body"].read())["files"]
    except Exception as exc:  # noqa: BLE001 - reported by type only
        if not (isinstance(exc, ClientError) and exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404")):
            log(f"WARNING: {dataset} is not in this run's export and its record is unreadable ({type(exc).__name__})")
        return {}
    log(f"{dataset} is not in this run's export: the pointer keeps naming the last one published")
    return kept


# --------------------------------------------------------------------------------------------- D-122 dated copies
COPIES_PREFIX = "app/copies/v1/"
COPIES_STATE_KEY = "warehouse/data_copies_published.json"   # what the copies have in S3 (the role cannot read app/)
COPIES_INDEX = "data_copies_index"
COPIES_INDEX_SCHEMA = 1
COPIES_INDEX_FILES = ("data_copies_index.json.br", "data_copies_index.json.gz")
COPIES_DIR = "app_copies"   # the index is written here in the data dir before it is uploaded
# D-122's datasets with dated copies, by their envelope names (q2 = A). Kept in step with
# pipeline/ingestion/sattrack_ingest/citation.py COPIED (infra/state/tests/test_sattrack_state.py checks).
COPIED = ("objects", "object_detail", "satellite_lifecycle", "close_passes", "reentry_predictions", "reentries_recent",
          "recent_manoeuvres", "history_yearly", "groupings")
DAY_ONLY = frozenset({"satellite_lifecycle"})    # day copies only (D-122 decision 7)
FROM_HISTORY = frozenset({"recent_manoeuvres"})  # made by the orbit-history step (D-106) into DATA_DIR/app_history
# Every copy is kept for good (owner, 24 Dec 2026: "Yes - drop the 7 day rule"; D-122 amendment). The index the app
# holds lists the last RECENT_DAYS days; older copies are listed in one file per month (MONTHS_PREFIX), which the
# index names by version and checksum, so what the app holds stays the same size as the years of copies grow.
RECENT_DAYS = 31
COPIES_MONTH = "data_copies_month"
COPIES_MONTH_SCHEMA = 1
MONTHS_PREFIX = COPIES_PREFIX + "index/"         # index/<YYYY-MM>.json.{br,gz}
COPIES_API = "https://www.sattrackapp.com/data/v1"
BACKFILL_PREFIX = "warehouse/data_copies_backfill/v0/"   # staged by pipeline/scripts/data_copies_backfill.py (owner)
BACKFILL_MANIFEST_KEY = BACKFILL_PREFIX + "manifest.json"
BACKFILL_DAYS_PER_RUN = 7   # "before v1" days promoted per run (about 13.5 MB each), so no run's publish grows much
ENCODINGS = ("br", "gz")
_RUN_ID = re.compile(r"run_(\d{4}-\d{2}-\d{2})T(\d{2})(\d{2})\d{2}Z")
_HEAD = {f: re.compile(rb'"' + f.encode() + (rb'"\s*:\s*(\d+)' if f in ("count", "schema") else rb'"\s*:\s*"([^"]*)"'))
         for f in ("dataset", "schema", "count", "citation_url")}
_RECORDS = re.compile(rb'"records"\s*:')
HEAD_LIMIT = 1 << 20   # an envelope's fields before `records` (the app refuses longer, app/core/data_reload.py)


def copy_stamp(run_id) -> str | None:
    """A run's address timestamp (D-122 operation 1): run_2026-12-22T151829Z -> 2026-12-22T1518Z; None otherwise."""
    m = _RUN_ID.fullmatch(str(run_id or ""))
    return f"{m.group(1)}T{m.group(2)}{m.group(3)}Z" if m else None


def copy_address(dataset: str, entry: dict) -> str:
    """The public address a copy is cited at: a Full history day copy and a "before v1" copy by their day, every
    other copy by its run (a day's kept run keeps its run address for good, D-122 q3)."""
    if dataset in DAY_ONLY or entry.get("before_v1"):
        return f"{COPIES_API}/{dataset}/daily/{entry['date']}.json"
    return f"{COPIES_API}/{dataset}/runs/{entry['stamp']}.json"


def envelope_head(path: Path) -> dict:
    """dataset, schema, count and citation_url from a gzip dataset file's header (the fields before `records`), read
    a chunk at a time: the Full history is 139 MB of JSON, its header a few hundred bytes."""
    import zlib
    inflate, head = zlib.decompressobj(16 + zlib.MAX_WBITS), b""
    with path.open("rb") as f:
        while not _RECORDS.search(head) and len(head) < HEAD_LIMIT:
            chunk = f.read(1 << 16)
            if not chunk:
                break
            head += inflate.decompress(chunk, HEAD_LIMIT)
    found = _RECORDS.search(head)
    head = head[:found.start()] if found else head
    out = {}
    for field, pattern in _HEAD.items():
        m = pattern.search(head)
        if m:
            out[field] = int(m.group(1)) if field in ("count", "schema") else m.group(1).decode("utf-8")
    return out


class CopiesMismatch(Exception):
    """The run's files cannot be copied as D-122 says: the copies are held back this run."""


class CopiesPlan:
    """ok: publish `files` ({index file name: local path}, `rows` copies listed). carried: the previous index's
    pointer entries, named when this run's is not published. after: writes the record once the pointer is written."""

    def __init__(self, ok, files=None, rows=0, carried=None, after=None, reason=None):
        self.ok, self.files, self.rows, self.carried, self.after, self.reason = ok, files or {}, rows, carried, after, reason


def read_copies_state(client) -> dict:
    """The copies' published record; {} before the first publish. Raises on any other read error."""
    from botocore.exceptions import ClientError
    try:
        return json.loads(client.get_object(Bucket=bucket(), Key=COPIES_STATE_KEY)["Body"].read())
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return {}
        raise


def _put_copy(client, key: str, body: bytes, digest: str) -> dict:
    """Create-only upload of one copy; {sha256, bytes, etag}. Raises ClientError (PreconditionFailed when the key is
    taken: a copy is never overwritten)."""
    resp = client.put_object(Bucket=bucket(), Key=key, Body=body, IfNoneMatch="*", ContentType="application/json",
                             ChecksumSHA256=base64.b64encode(bytes.fromhex(digest)).decode())
    return {"sha256": digest, "bytes": len(body), "etag": resp.get("ETag")}


def _run_sources(d: Path, export_manifest: dict, stamp: str, day_needed: set) -> dict:
    """{dataset: {"paths": {enc: Path}, "count", "schema"}} of the run's files to copy, each checked: both encodings
    present and, from the export, listed with the SHA-256 on disk; its header names the dataset, and the citation_url
    is the copy's own address. Raises CopiesMismatch."""
    listed = {f["file"]: f for f in export_manifest.get("files", [])}
    out = {}
    for ds in COPIED:
        if ds in DAY_ONLY and ds not in day_needed:
            continue
        folder = d / ("app_history" if ds in FROM_HISTORY else "app")
        paths = {enc: folder / f"{ds}.json.{enc}" for enc in ENCODINGS}
        if ds in FROM_HISTORY:
            if not all(p.exists() for p in paths.values()):
                continue                       # the orbit-history step made none this run (it is optional)
        else:
            if not all(p.name in listed for p in paths.values()):
                continue                       # an optional dataset the export left out this run
            for p in paths.values():
                if sha256_file(p) != listed[p.name]["sha256"]:
                    raise CopiesMismatch(f"{p.name} does not match the export's manifest")
        head = envelope_head(paths["gz"])
        want = copy_address(ds, {"stamp": stamp, "date": stamp[:10]})
        if head.get("dataset") != ds:
            raise CopiesMismatch(f"{ds}.json.gz names dataset {head.get('dataset')!r}")
        if head.get("citation_url") != want:
            if ds in FROM_HISTORY:
                log(f"WARNING: {ds} not copied: its citation names {head.get('citation_url')!r}, not this run's copy")
                continue
            raise CopiesMismatch(f"{ds}: citation_url is not this run's copy address")
        out[ds] = {"paths": paths, "count": head.get("count"), "schema": head.get("schema")}
    return out


def promote_before_v1(client, entries: list, first_v1_day: str, limit: int | None = None) -> list:
    """D-122 q6: the owner's staged "before v1" day copies (pipeline/scripts/data_copies_backfill.py) become kept day
    copies, for days before the first v1 day copy that have none, oldest first, up to `limit` days a run. Each staged
    file is read from warehouse/ (the role may), checked against the staging manifest's SHA-256 and uploaded
    create-only to kept/. A key already taken (an earlier attempt that stopped before its record was written) is listed
    without an ETag: the app checks every copy's stored SHA-256 before sending it. Returns the new entries; raises on
    an unexpected error (the caller logs it and promotes nothing this run)."""
    from botocore.exceptions import ClientError
    try:
        staged = json.loads(client.get_object(Bucket=bucket(), Key=BACKFILL_MANIFEST_KEY)["Body"].read())
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return []
        raise
    have_days = {(e["dataset"], e["date"]) for e in entries if e["kind"] == "day"}
    limit = BACKFILL_DAYS_PER_RUN if limit is None else limit
    new, days_done = [], 0
    for day, rec in sorted((staged.get("days") or {}).items()):
        if days_done >= limit or day >= first_v1_day:
            break
        stamp = copy_stamp(rec.get("run_id"))
        files = rec.get("files") or {}
        if stamp is None or stamp[:10] != day:
            continue
        todo = [ds for ds in COPIED if (ds, day) not in have_days
                and all(f"{ds}.json.{enc}" in files for enc in ENCODINGS)]
        if not todo:
            continue
        for ds in todo:
            entry = {"dataset": ds, "kind": "day", "stamp": stamp, "date": day, "store": "kept", "before_v1": True,
                     "schema": files[f"{ds}.json.gz"].get("schema"), "count": files[f"{ds}.json.gz"].get("rows")}
            for enc in ENCODINGS:
                f = files[f"{ds}.json.{enc}"]
                body = client.get_object(Bucket=bucket(), Key=f["staged_key"])["Body"].read()
                digest = hashlib.sha256(body).hexdigest()
                if digest != f["sha256"]:
                    raise CopiesMismatch(f"staged {ds} {day} .{enc} does not match its SHA-256")
                key = f"{COPIES_PREFIX}kept/{ds}/{stamp}.json.{enc}"
                try:
                    entry[enc] = _put_copy(client, key, body, digest)
                except ClientError as exc:
                    if exc.response.get("Error", {}).get("Code") not in ("PreconditionFailed", "412"):
                        raise
                    entry[enc] = {"sha256": digest, "bytes": len(body), "etag": None}
            new.append(entry)
        days_done += 1
    if new:
        log(f"data copies: {days_done} 'before v1' day(s) promoted ({len(new)} copies)")
    return new


COPIES_ATTRIBUTION = ["Dated copies of SatTrack's datasets (sattrackapp.com); each copy carries its own sources and "
                      "citation"]


def _copy_records(entries: list) -> list:
    """Index records (contract app/contracts/data_copies_index.schema.json $defs.record), sorted by dataset and stamp.
    Each record's address is its public one; `store` says where the app finds it (kept/ or runs/), so no S3 key is
    published."""
    return [{"dataset": e["dataset"], "stamp": e["stamp"], "kind": e["kind"], "date": e["date"],
             "address": copy_address(e["dataset"], e), "store": e["store"],
             "before_v1": bool(e.get("before_v1")), "schema": e.get("schema"), "count": e.get("count"),
             **{f"{enc}_{k}": e[enc][k] for enc in ENCODINGS for k in ("sha256", "bytes", "etag")}}
            for e in sorted(entries, key=lambda e: (e["dataset"], e["stamp"]))]


def copies_index(entries: list, run_id: str, now: datetime, months: list | None = None) -> dict:
    """The data_copies_index dataset (D-122 section 8, amended 24 Dec 2026): the copies of the last RECENT_DAYS days
    and the month files that list the older ones (`months`, sorted)."""
    records = _copy_records(entries)
    return {"dataset": COPIES_INDEX, "schema": COPIES_INDEX_SCHEMA, "count": len(records),
            "generated_at": now.isoformat(timespec="seconds"), "run_id": run_id, "key": ["dataset", "stamp"],
            "recent_days": RECENT_DAYS, "months": sorted(months or [], key=lambda m: m["month"]),
            "attribution": COPIES_ATTRIBUTION, "caution": None, "records": records}


def month_document(month: str, entries: list) -> dict:
    """One month's data_copies_month file (contract app/contracts/data_copies_month.schema.json). No time stamp, so
    the same copies always give the same bytes."""
    records = _copy_records(entries)
    return {"dataset": COPIES_MONTH, "schema": COPIES_MONTH_SCHEMA, "month": month, "count": len(records),
            "key": ["dataset", "stamp"], "attribution": COPIES_ATTRIBUTION, "caution": None, "records": records}


def _encoded(doc: dict) -> dict:
    """{"br": bytes, "gz": bytes} of a JSON document, both deterministic."""
    import brotli
    import gzip
    body = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return {"br": brotli.compress(body, quality=11), "gz": gzip.compress(body, compresslevel=9, mtime=0)}


def publish_months(client, old: list, written: dict) -> tuple[list, dict]:
    """Write the month files of the copies older than RECENT_DAYS: a month whose file would come out the same as the
    one already written (`written`, from the published record) is not written again; any other is uploaded (it may
    replace an earlier version: the index names the version it means). Returns (the index's months list, the record's
    {month: entry}). Raises on an upload error."""
    by_month = {}
    for e in old:
        by_month.setdefault(e["date"][:7], []).append(e)
    out = {}
    for month, rows in sorted(by_month.items()):
        files = _encoded(month_document(month, rows))
        digest = {enc: hashlib.sha256(files[enc]).hexdigest() for enc in ENCODINGS}
        before = written.get(month) or {}
        if all(before.get(f"{enc}_sha256") == digest[enc] for enc in ENCODINGS):
            out[month] = before
            continue
        entry = {"month": month, "count": len(rows)}
        for enc in ENCODINGS:
            resp = client.put_object(Bucket=bucket(), Key=f"{MONTHS_PREFIX}{month}.json.{enc}", Body=files[enc],
                                     ContentType="application/json",
                                     ChecksumSHA256=base64.b64encode(bytes.fromhex(digest[enc])).decode())
            entry.update({f"{enc}_sha256": digest[enc], f"{enc}_bytes": len(files[enc]),
                          f"{enc}_etag": resp.get("ETag"), f"{enc}_version_id": resp.get("VersionId")})
        out[month] = entry
    return [out[m] for m in sorted(out)], out


def publish_data_copies(client, d: Path, now: datetime) -> CopiesPlan:
    """D-122's dated copies, part of the app publish: before the pointer, upload this run's copies create-only
    (runs/, or kept/ when this is the UTC day's first run with copies; the Full history only then), promote up to
    BACKFILL_DAYS_PER_RUN staged "before v1" days, write the month files of copies older than RECENT_DAYS and the
    index (the recent copies and the month files; every copy is kept for good). Any problem with this run's copies holds back only the copies: the plan names the previous
    index and the rest of the run goes live (D-122 2A). A promotion problem only skips the promotion. Never raises."""
    try:
        state = read_copies_state(client)
    except Exception as exc:  # noqa: BLE001 - reported by type only
        log(f"WARNING: data copies held back: their published record is unreadable ({type(exc).__name__})")
        return CopiesPlan(False, reason="record unreadable")
    carried = state.get("index_files") or None
    entries = list(state.get("copies") or [])
    try:
        export_manifest = json.loads((d / "app" / "manifest.json").read_text(encoding="utf-8"))
        run_id = export_manifest.get("copy_run_id")
        stamp = copy_stamp(run_id)
        if stamp is None:
            raise CopiesMismatch("the export names no pipeline run for its copies (copy_run_id)")
        day = stamp[:10]
        # per dataset: the first run of the UTC day whose copy is written becomes that day's kept copy
        day_needed = set(COPIED) - {e["dataset"] for e in entries
                                    if e["kind"] == "day" and e["date"] == day and not e.get("before_v1")}
        done = {(e["dataset"], e["stamp"]) for e in entries}
        sources = _run_sources(d, export_manifest, stamp, day_needed)
        uploaded = []
        for ds, src in sources.items():
            if (ds, stamp) in done:
                continue                       # this export's copies are already up (the same run published again)
            is_day = ds in day_needed
            store = "kept" if is_day else "runs"
            entry = {"dataset": ds, "kind": "day" if is_day else "run", "stamp": stamp, "date": day, "store": store,
                     "before_v1": False, "schema": src["schema"], "count": src["count"]}
            for enc in ENCODINGS:
                body = src["paths"][enc].read_bytes()
                entry[enc] = _put_copy(client, f"{COPIES_PREFIX}{store}/{ds}/{stamp}.json.{enc}", body,
                                       hashlib.sha256(body).hexdigest())
            uploaded.append(entry)
    except Exception as exc:  # noqa: BLE001 - reported by type only; uploaded copies stay unlisted (never served)
        log(f"WARNING: data copies held back ({type(exc).__name__}: {str(exc)[:200]}) - the previous copies index "
            f"stays; the rest of the app data is published")
        return CopiesPlan(False, carried=carried, reason=type(exc).__name__)
    entries += uploaded
    try:
        first_v1 = min((e["date"] for e in entries if e["kind"] == "day" and not e.get("before_v1")), default=day)
        entries += promote_before_v1(client, entries, first_v1)
    except Exception as exc:  # noqa: BLE001 - the staged copies wait for the next run
        log(f"WARNING: 'before v1' copies not promoted this run ({type(exc).__name__}: {str(exc)[:200]})")
    first_recent = (now - timedelta(days=RECENT_DAYS)).date().isoformat()
    recent = [e for e in entries if e["date"] > first_recent]
    old = [e for e in entries if e["date"] <= first_recent]
    try:
        months, month_record = publish_months(client, old, state.get("months") or {})
    except Exception as exc:  # noqa: BLE001 - reported by type only
        log(f"WARNING: data copies held back: a month file could not be written ({type(exc).__name__}) - the previous "
            f"copies index stays; the rest of the app data is published")
        return CopiesPlan(False, carried=carried, reason=type(exc).__name__)
    index = copies_index(recent, run_id, now, months)
    files = _encoded(index)
    folder = d / COPIES_DIR
    folder.mkdir(parents=True, exist_ok=True)
    paths = {COPIES_INDEX_FILES[0]: folder / COPIES_INDEX_FILES[0], COPIES_INDEX_FILES[1]: folder / COPIES_INDEX_FILES[1]}
    paths[COPIES_INDEX_FILES[0]].write_bytes(files["br"])
    paths[COPIES_INDEX_FILES[1]].write_bytes(files["gz"])
    kinds = sorted({e["kind"] for e in uploaded})
    log(f"data copies: {len(uploaded)} new ({'/'.join(kinds) or 'none'}, run {stamp}), {len(recent)} in the index, "
        f"{len(old)} in {len(months)} month files (before the pointer)")

    def after(pointer_files):
        record = {"schema": 1, "updated_at": now.isoformat(timespec="seconds"), "copies": entries,
                  "months": month_record,
                  "index_files": {n: pointer_files[n] for n in COPIES_INDEX_FILES if n in pointer_files}}
        client.put_object(Bucket=bucket(), Key=COPIES_STATE_KEY, Body=json.dumps(record, indent=1).encode(),
                          ContentType="application/json")
    return CopiesPlan(True, files=paths, rows=len(recent), after=after)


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


OWN_PINS_PATH = Path(__file__).resolve().parents[2] / "pipeline" / "reference" / "files.json"


def own_files() -> list[dict]:
    """SatTrack's own reference files (D-136): each pin with its address in the bucket."""
    return [{**p, "key": f"warehouse/reference/{p['dataset']}/{p['version']}_{p['sha256'][:12]}{Path(p['file']).suffix}"}
            for p in json.loads(OWN_PINS_PATH.read_text(encoding="utf-8"))]


def pull_own_files(client, d: Path) -> None:
    """Put the pinned reference files in the data dir's reference/ folder. One that is missing or fails its checksum is
    replaced by the last good copy in the warehouse just pulled, with a warning. Never fails the pull: the pipeline's
    reference step checks each file again and reports what it kept."""
    folder = d / "reference"
    folder.mkdir(parents=True, exist_ok=True)
    for pin in own_files():
        dest = folder / pin["file"]
        try:
            body = client.get_object(Bucket=bucket(), Key=pin["key"])["Body"].read()
            if hashlib.sha256(body).hexdigest() != pin["sha256"]:
                raise ValueError("checksum mismatch")
            dest.write_bytes(body)
            log(f"downloaded {pin['key']} ({len(body):,} bytes, verified)")
        except Exception as exc:  # noqa: BLE001 - reported by type only
            dest.unlink(missing_ok=True)
            kept = "no earlier copy to keep"
            try:
                with duck(d / "warehouse" / "sattrack.duckdb") as con:
                    row = con.execute("select body, version from reference_data.source_file where dataset = ?",
                                      [pin["dataset"]]).fetchone()
                if row:
                    dest.write_bytes(row[0])
                    kept = f"kept {row[1]}"
            except Exception:  # noqa: BLE001 - a warehouse from before the table existed
                pass
            log(f"WARNING: reference file {pin['dataset']} {pin['version']} not usable ({type(exc).__name__}); {kept}")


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
    pull_own_files(client, d)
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
        publish_app(client, d / "app", run_id, now, history=lambda: publish_close_pass_history(client, d),
                    copies=lambda: publish_data_copies(client, d, now))
        try:   # the orbit-history step is on by default (D-106): a failure here never fails a committed run
            publish_history(client, d)
        except Exception as exc:  # noqa: BLE001 - the last published history build stays
            log(f"WARNING: orbit history not published ({type(exc).__name__}) - the last published build stays")
    # The private visits dashboard (D-141) says nothing about satellites, so it is made whatever became of the build.
    visits_page.publish(client, bucket(), log, now)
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
