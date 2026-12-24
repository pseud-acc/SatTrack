"""Stage the "before v1" day copies for D-122's backfill (D-122 q6 = A, owner 24 Dec 2026: "backfill once, marked as
'before v1' copies"). A one-off, run by the owner from the laptop with their own admin AWS profile; never by the
scheduled pipeline, never in CI.

    python pipeline/scripts/data_copies_backfill.py stage --profile admin [--bucket B] [--dry-run]

Why now: D-122's dated copies are not built yet, and the only record of past runs is the 30-day noncurrent versions
of the fixed `app/` keys (D-069, lifecycle rule `app-rollback-window`, RollbackDays 30). Each day's first run is
superseded about 6 hours later, so the days expire one by one, oldest first. This step only preserves the bytes; the
D-122 build later turns them into `daily/{date}` copies marked `before_v1: true`.

What it does (D-122 "Backfill"): lists the versions of `app/current.json` (the pointer, D-069), reads each one
(small), and for each UTC day takes the day's FIRST run (the pointer whose run id is earliest on that day; D-122's
day-copy rule). For every file that pointer pins among DATASETS (`<dataset>.json.br` and `.json.gz`), it reads that
exact version, checks its SHA-256 against the pointer, and copies it create-only to

    warehouse/data_copies_backfill/v0/<dataset>/<YYYY-MM-DD>.json.<br|gz>

with the day's pointer under `.../v0/_pointers/<YYYY-MM-DD>.json` and a manifest at `.../v0/manifest.json` (per day:
run id, pointer version, and per file the source key, version id, LastModified, size, SHA-256, rows, schema; every
entry `before_v1: true`). All copies of a day come from one run, so they agree with each other. The pipeline role
already reads `warehouse/*` and the admin may write anywhere in the bucket (infra/aws/sattrack-core.yaml), so no IAM
change; current objects under `warehouse/` never expire (only superseded versions do).

Rules: read-only on `app/`; writes only under STAGED_PREFIX. A day whose pointer or a pinned file has expired, or whose
bytes do not match the pointer's SHA-256, is skipped and listed for that file, never filled from another day or run.
Idempotent: files already staged (in the manifest) are not read again; an object left by an interrupted run is kept if
its bytes match, refused otherwise. --dry-run reads only the pointers and the version lists and prints what it would
copy. Never prints the bucket name or credentials.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

UTC = timezone.utc
POINTER_KEY = "app/current.json"
APP_PREFIX = "app/"
STAGED_PREFIX = "warehouse/data_copies_backfill/v0/"
MANIFEST_KEY = STAGED_PREFIX + "manifest.json"
# The datasets D-122 copies (its sizes table), by their envelope names (q2). A dataset a pointer does not pin (e.g.
# satellite_lifecycle before #241) is simply absent for that day.
DATASETS = ("objects", "object_detail", "satellite_lifecycle", "close_passes", "history_yearly", "recent_manoeuvres",
            "reentries_recent", "reentry_predictions", "groupings")
ENCODINGS = ("br", "gz")
RUN_ID = re.compile(r"run_(\d{4}-\d{2}-\d{2})T(\d{6})Z")


def _code(exc):
    return (getattr(exc, "response", None) or {}).get("Error", {}).get("Code")


def _utc(t):
    return (t if t.tzinfo else t.replace(tzinfo=UTC)).astimezone(UTC)


def list_versions(client, bucket, key):
    """{version_id: {last_modified, size}} for every version of exactly `key` (delete markers ignored)."""
    out, kw = {}, {"Bucket": bucket, "Prefix": key}
    while True:
        resp = client.list_object_versions(**kw)
        for v in resp.get("Versions", []):
            if v["Key"] == key:
                out[v["VersionId"]] = {"last_modified": _utc(v["LastModified"]).isoformat(), "size": v.get("Size")}
        if not resp.get("IsTruncated"):
            return out
        kw.update(KeyMarker=resp["NextKeyMarker"], VersionIdMarker=resp["NextVersionIdMarker"])


def _run_moment(pointer, last_modified):
    """(UTC day, sort key) of a pointer: its run id's time (D-122: the run id's day), else when it was written."""
    m = RUN_ID.search(str(pointer.get("run_id") or ""))
    if m:
        return m.group(1), f"{m.group(1)}T{m.group(2)}"
    t = datetime.fromisoformat(last_modified)
    return t.date().isoformat(), t.strftime("%Y-%m-%dT%H%M%S")


def first_runs(client, bucket, log=print):
    """{day: {pointer, pointer_version_id, pointer_last_modified, run_id}}: the earliest run of each UTC day among the
    pointer versions still held. Unreadable pointer versions are logged and left out."""
    days = {}
    for vid, meta in list_versions(client, bucket, POINTER_KEY).items():
        try:
            raw = client.get_object(Bucket=bucket, Key=POINTER_KEY, VersionId=vid)["Body"].read()
            pointer = json.loads(raw)
        except Exception as exc:  # noqa: BLE001 - expired between listing and reading, or not JSON
            log(f"  pointer version {vid} unreadable ({_code(exc) or type(exc).__name__}): left out")
            continue
        day, moment = _run_moment(pointer, meta["last_modified"])
        cand = {"pointer": pointer, "raw": raw, "pointer_version_id": vid, "pointer_last_modified": meta["last_modified"],
                "run_id": pointer.get("run_id"), "_moment": (moment, meta["last_modified"], vid)}
        if day not in days or cand["_moment"] < days[day]["_moment"]:
            days[day] = cand
    days = dict(sorted(days.items()))
    if days:   # the oldest day held may have lost its real first run already (expiry goes oldest first)
        days[next(iter(days))]["oldest_held"] = True
    return days


def _staged_key(dataset, day, enc):
    return f"{STAGED_PREFIX}{dataset}/{day}.json.{enc}"


def _put_create_only(client, bucket, key, body, content_type=None):
    """Create-only upload; an object already there (an interrupted earlier run) is kept only if its bytes match."""
    kw = {"ContentType": content_type} if content_type else {}
    try:
        client.put_object(Bucket=bucket, Key=key, Body=body, IfNoneMatch="*", **kw)
    except Exception as exc:  # noqa: BLE001
        if _code(exc) not in ("PreconditionFailed", "412"):
            raise
        have = client.get_object(Bucket=bucket, Key=key)["Body"].read()
        if hashlib.sha256(have).digest() != hashlib.sha256(body).digest():
            raise RuntimeError(f"{key} already exists with other bytes; not overwritten") from None


def _load_manifest(client, bucket):
    try:
        return json.loads(client.get_object(Bucket=bucket, Key=MANIFEST_KEY)["Body"].read())
    except Exception as exc:  # noqa: BLE001
        if _code(exc) not in ("NoSuchKey", "404"):
            raise
        return {"days": {}}


def _day_record(done, day, run):
    rec = done.setdefault(day, {})
    if not rec.get("run_id"):
        rec.update({"run_id": run["run_id"], "pointer_version_id": run["pointer_version_id"],
                    "pointer_last_modified": run["pointer_last_modified"], "before_v1": True,
                    "pointer_staged_key": f"{STAGED_PREFIX}_pointers/{day}.json"})
        if run.get("oldest_held"):
            rec["note"] = ("oldest day held when staged: its first run may already have expired, so this may be a "
                           "later run of the same day")
    rec.setdefault("files", {})
    return rec


def stage(client, bucket, dry_run=False, log=print):
    """Stage each held day's first-run dataset files under STAGED_PREFIX (see the module docstring). Returns
    {"days", "new", "already", "skipped", "skipped_files"}; skipped_files lists (day, file, reason)."""
    manifest = _load_manifest(client, bucket)
    done = manifest.setdefault("days", {})
    runs = first_runs(client, bucket, log)
    names = [f"{d}.json.{e}" for d in DATASETS for e in ENCODINGS]
    held = {n: list_versions(client, bucket, APP_PREFIX + n) for n in names}
    out = {"days": len(runs), "new": 0, "already": 0, "skipped": 0, "skipped_files": []}
    plan = []
    for day, run in runs.items():
        have = done.get(day, {})
        if have.get("files") and have.get("run_id") != run["run_id"]:
            # an earlier sitting staged this day from another run: keep it (create-only), never mix two runs in a day
            log(f"  {day}  kept as staged from {have.get('run_id')} (now first held: {run['run_id']})")
            out["already"] += len(have.get("files", {}))
            continue
        pinned = run["pointer"].get("files") or {}
        for name in names:
            entry = pinned.get(name)
            if entry is None:
                continue                                  # not published that day (e.g. before the dataset existed)
            if name in have.get("files", {}):
                out["already"] += 1
                continue
            vid = entry.get("version_id")
            if vid not in held[name]:
                out["skipped"] += 1
                out["skipped_files"].append((day, name, "version expired"))
                continue
            plan.append((day, run, name, entry, held[name][vid]))
    for day, run in runs.items():
        todo = [p for p in plan if p[0] == day]
        gone = [n for d, n, _ in out["skipped_files"] if d == day]
        log(f"  {day}  {run['run_id']}  {len(todo)} to stage"
            + (f", {len(gone)} expired" if gone else "")
            + (f", {len(done[day]['files'])} already staged" if day in done and done[day].get("files") else ""))
    summary = (f"{out['days']} days held ({next(iter(runs), '-')} to {next(reversed(runs), '-') if runs else '-'}); "
               f"{len(plan)} files to stage, {out['already']} already staged, {out['skipped']} expired")
    if dry_run or not plan:
        log(f"stage{' (dry run)' if dry_run else ''}: {summary}")
        out["planned"] = len(plan)
        return out
    for day, run, name, entry, meta in plan:
        dataset, enc = name.split(".json.")
        try:
            resp = client.get_object(Bucket=bucket, Key=APP_PREFIX + name, VersionId=entry["version_id"])
            body = resp["Body"].read()
        except Exception as exc:  # noqa: BLE001 - expired since the listing
            out["skipped"] += 1
            out["skipped_files"].append((day, name, f"unreadable ({_code(exc) or type(exc).__name__})"))
            continue
        digest = hashlib.sha256(body).hexdigest()
        if entry.get("sha256") and digest != entry["sha256"]:
            out["skipped"] += 1
            out["skipped_files"].append((day, name, "SHA-256 does not match the pointer"))
            continue
        key = _staged_key(dataset, day, enc)
        _put_create_only(client, bucket, key, body)
        rec = _day_record(done, day, run)
        rec["files"][name] = {"dataset": entry.get("dataset", dataset), "schema": entry.get("schema"),
                              "rows": entry.get("rows"), "encoding": enc, "source_key": APP_PREFIX + name,
                              "source_version_id": entry["version_id"], "last_modified": meta["last_modified"],
                              "size": len(body), "sha256": digest, "staged_key": key, "before_v1": True}
        out["new"] += 1
    for day in {p[0] for p in plan} & set(done):
        run = runs[day]
        if done[day].get("run_id") == run["run_id"]:
            _put_create_only(client, bucket, done[day]["pointer_staged_key"], run["raw"], "application/json")
    for day, name, why in out["skipped_files"]:
        if done.get(day, {}).get("run_id") in (None, runs[day]["run_id"]):
            _day_record(done, day, runs[day]).setdefault("skipped", {})[name] = why
    manifest.update({"schema": 1, "before_v1": True, "decision": "D-122 q6 A (owner, 24 Dec 2026)",
                     "rule": "each UTC day's first run (earliest run id) among the app/current.json versions held",
                     "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                     "days": dict(sorted(done.items()))})
    client.put_object(Bucket=bucket, Key=MANIFEST_KEY, ContentType="application/json",
                      Body=json.dumps(manifest, indent=1).encode())
    log(f"stage: {out['new']} copied, {out['already']} already staged, {out['skipped']} skipped; {MANIFEST_KEY}")
    for day, name, why in out["skipped_files"]:
        log(f"  skipped {day} {name}: {why}")
    return out


def cmd_stage(args) -> int:
    """The owner runs this from the laptop with their own admin profile (never the pipeline role, never CI)."""
    bucket = args.bucket or os.environ.get("SATTRACK_S3_BUCKET")
    if not bucket:
        print("stage: give --bucket (or set SATTRACK_S3_BUCKET)")
        return 2
    import boto3
    session = boto3.Session(profile_name=args.profile) if args.profile else boto3.Session()
    out = stage(session.client("s3"), bucket, dry_run=args.dry_run)
    return 0 if out["days"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("stage", help="the owner's one-off, admin profile: stage each day's first-run dataset files "
                                      "under " + STAGED_PREFIX)
    sp.add_argument("--profile", default=None, help="the AWS CLI profile with admin rights on the bucket")
    sp.add_argument("--bucket", default=None, help="the data bucket (default $SATTRACK_S3_BUCKET)")
    sp.add_argument("--dry-run", action="store_true", help="only list what it would copy")
    a = ap.parse_args(argv)
    return {"stage": cmd_stage}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
