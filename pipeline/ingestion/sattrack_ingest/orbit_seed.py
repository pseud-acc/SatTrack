"""Orbit history seed from the raw GP copies (D-087, choice 4 "Seeding the first run"; D-095).

Run by hand, once; never by the scheduled pipeline, never against Space-Track, never writing to S3. Before the forward
capture (orbit_history.py) started on 13 Dec 2026, each run's raw GP table was already copied, every column as text,
to raw_history/raw_spacetrack/gp/<run_id>.parquet. Those copies are Space-Track GP data the pipeline fetched, so they
can fill the store from the first copy onward exactly as the capture would have:

    python scripts/seed_orbit_history_from_raw.py --raw DIR --existing FILE [FILE ...] --out DIR

  * --raw: a local copy of the raw GP copies (downloaded read-only with the admin identity: the pipeline role cannot
    read raw_history/). Files named run_YYYY-MM-DDTHHMMSSZ.parquet, read in run order.
  * --existing: store files already in S3 orbit_history/spacetrack_gp/ (a local copy). A raw copy whose run already
    has a store file is skipped, and no GP_ID in them is written again.
  * --out: the store folder (mirrors S3 orbit_history/). Files are created, never replaced.

Each raw copy is typed with the capture's own rule (try_cast of the trimmed text; a value that does not cast becomes
NULL and is counted), rows without GP_ID, NORAD_CAT_ID or EPOCH are left out and counted, and each GP_ID is kept once
across the whole store (D-087 decision 1): the first run that saw it keeps it. The result is one file per raw copy
that has new sets, in the capture's layout, folder by the run's UTC month:

    OUT/spacetrack_gp/year=YYYY/month=MM/seed-raw_history-<run_id>.parquet

The `seed-raw_history-` prefix keeps the name apart from the capture's own `<run_id>.parquet`, so a later upload
(create-only) cannot collide with a real run's file. Columns: STORE_COLUMNS (the 18 kept fields, `_run_id` = the run
that landed the row, flag_from_gp_history false, flag_without_checksum false), sorted by NORAD_CAT_ID, EPOCH, GP_ID.
A report is written to OUT/_reports/<seed id>.json.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from .orbit_backfill import REPORTS_SUBDIR, _q, _write_json, sha256_file
from .orbit_history import KEPT_FIELDS, KEY_FIELDS, STORE_COLUMNS, STORE_SUBDIR

RAW_NAME_RE = re.compile(r"^(run_\d{4}-\d{2}-\d{2}T\d{6}Z)\.parquet$")
SEED_PREFIX = "seed-raw_history-"
SEED_ID_RE = re.compile(r"^seed-raw_history-\d{4}-\d{2}-\d{2}$")
# A laptop shared with other work (as the backfill, but these inputs are small).
MEMORY_LIMIT = "1GB"
THREADS = 2


def duck():
    import duckdb

    con = duckdb.connect(":memory:", config={"memory_limit": MEMORY_LIMIT, "threads": THREADS})
    con.execute("set enable_progress_bar = false")
    return con


def write_checked(con, select_sql: str, path: Path, expected_rows: int, unique_key: str) -> dict:
    """COPY a sorted query to a zstd Parquet file via a .tmp name, read it back (rows, unique keys) and move it into
    place; refuses to replace a file. Returns rows, objects, bytes and the file's SHA-256."""
    if path.exists():
        raise FileExistsError(f"{path} is already in the store (written once, never replaced)")
    tmp = path.with_name(path.name + ".tmp")
    try:
        con.execute(f"copy ({select_sql}) to '{tmp.as_posix()}' (format parquet, compression zstd)")
        rows, keys, objects = con.execute(
            f"select count(*), count(distinct {unique_key}), count(distinct \"NORAD_CAT_ID\") "
            f"from read_parquet('{tmp.as_posix()}', hive_partitioning = false)").fetchone()
        if rows != expected_rows or keys != rows:
            raise RuntimeError(f"{path.name} read back {rows} rows / {keys} keys, expected {expected_rows}")
        info = {"rows": rows, "objects": objects, "bytes": tmp.stat().st_size, "sha256": sha256_file(tmp)}
        os.replace(tmp, path)
        return info
    finally:
        tmp.unlink(missing_ok=True)


def run_started(run_id: str) -> datetime:
    """run_2026-11-16T234648Z -> 2026-11-16 23:46:48 UTC (the run's id is its start time)."""
    return datetime.strptime(run_id, "run_%Y-%m-%dT%H%M%SZ").replace(tzinfo=timezone.utc)


def seed_path(out: Path, run_id: str) -> Path:
    started = run_started(run_id)
    return (out / STORE_SUBDIR / f"year={started:%Y}" / f"month={started:%m}" / f"{SEED_PREFIX}{run_id}.parquet")


def raw_copies(raw_dir: Path) -> list[tuple[str, Path]]:
    """(run id, path) for each raw GP copy, in run order. Other files in the folder are an error (fail closed)."""
    found = []
    for p in sorted(raw_dir.iterdir()):
        if p.is_dir():
            continue
        m = RAW_NAME_RE.match(p.name)
        if not m:
            raise ValueError(f"{p.name} is not a raw GP copy (run_YYYY-MM-DDTHHMMSSZ.parquet)")
        found.append((m.group(1), p))
    if not found:
        raise ValueError(f"no raw GP copies in {raw_dir}")
    return sorted(found, key=lambda t: run_started(t[0]))


def _typed_select(rel: str) -> str:
    typed = ", ".join(f"try_cast(nullif(trim(cast({_q(n)} as varchar)), '') as {t}) as {_q(n)}" for n, t in KEPT_FIELDS)
    return f"select {typed}, _run_id, false as flag_from_gp_history, false as flag_without_checksum from {rel}"


def seed(raw_dir: Path, existing: list[Path], out: Path, seed_id: str, *, log=print) -> dict:
    if not SEED_ID_RE.match(seed_id):
        raise ValueError(f"seed id must look like seed-raw_history-YYYY-MM-DD, got {seed_id!r}")
    out = out.resolve()
    report_path = out / REPORTS_SUBDIR / f"{seed_id}.json"
    if report_path.exists():
        raise FileExistsError(f"{report_path} exists: {seed_id} has finished, and store files are written once")
    copies = raw_copies(raw_dir)
    con = duck()
    try:
        con.execute("create temp table seen (gp_id bigint)")
        existing_info, existing_runs = [], set()
        for p in existing:
            rel = f"read_parquet('{p.as_posix()}', hive_partitioning = false)"
            runs = [r[0] for r in con.execute(f"select distinct _run_id from {rel}").fetchall()]
            con.execute(f"insert into seen select \"GP_ID\" from {rel} where \"GP_ID\" is not null")
            rows = con.execute(f"select count(*) from {rel}").fetchone()[0]
            existing_runs.update(runs)
            existing_info.append({"file": p.name, "sha256": sha256_file(p), "rows": rows, "runs": runs})

        cols = ", ".join(_q(c) for c in STORE_COLUMNS)
        key_ok = " and ".join(f"{_q(k)} is not null" for k in KEY_FIELDS)
        per_copy, written = [], []
        for run_id, path in copies:
            entry = {"raw_file": path.name, "raw_sha256": sha256_file(path), "run_id": run_id}
            if run_id in existing_runs:
                log(f"{path.name}: its run already has a store file, skipped")
                per_copy.append(entry | {"skipped": "run already has a store file"})
                continue
            rel = f"read_parquet('{path.as_posix()}', hive_partitioning = false)"
            have = {r[0] for r in con.execute(f"describe select * from {rel}").fetchall()}
            missing = [n for n, _ in KEPT_FIELDS if n not in have] + [c for c in ("_run_id",) if c not in have]
            if missing:
                raise RuntimeError(f"{path.name} lacks {', '.join(missing)}")
            runs_in_file = [r[0] for r in con.execute(f"select distinct _run_id from {rel}").fetchall()]
            if runs_in_file != [run_id]:
                raise RuntimeError(f"{path.name} holds _run_id {runs_in_file}, expected only {run_id}")
            untyped = " + ".join(
                f"count(*) filter (where nullif(trim(cast({_q(n)} as varchar)), '') is not null "
                f"and try_cast(nullif(trim(cast({_q(n)} as varchar)), '') as {t}) is null)" for n, t in KEPT_FIELDS)
            landing_rows, values_not_typed = con.execute(f"select count(*), {untyped} from {rel}").fetchone()
            con.execute(f"create or replace temp table typed as {_typed_select(rel)}")
            con.execute(f"create or replace temp table valid as select * from typed where {key_ok}")
            valid = con.execute("select count(*) from valid").fetchone()[0]
            con.execute("create or replace temp table firsts as select * from valid "
                        "qualify row_number() over (partition by \"GP_ID\" order by \"NORAD_CAT_ID\", \"EPOCH\") = 1")
            unique = con.execute("select count(*) from firsts").fetchone()[0]
            con.execute(f"create or replace temp table new_sets as select {cols} from firsts "
                        "where \"GP_ID\" not in (select gp_id from seen)")
            kept = con.execute("select count(*) from new_sets").fetchone()[0]
            entry |= {"landing_rows": landing_rows, "left_out_without_key": landing_rows - valid,
                      "values_not_typed": values_not_typed, "duplicate_gp_id_within_copy": valid - unique,
                      "already_kept": unique - kept, "kept": kept}
            if kept:
                target = seed_path(out, run_id)
                target.parent.mkdir(parents=True, exist_ok=True)
                info = write_checked(
                    con, f"select {cols} from new_sets order by \"NORAD_CAT_ID\", \"EPOCH\", \"GP_ID\"", target, kept,
                    unique_key="\"GP_ID\"")
                lo, hi = con.execute("select min(\"EPOCH\"), max(\"EPOCH\") from new_sets").fetchone()
                entry |= {"file": target.relative_to(out).as_posix(), "epoch_min": str(lo), "epoch_max": str(hi)} | info
                written.append(entry)
                con.execute("insert into seen select \"GP_ID\" from new_sets")
            log(f"{path.name}: {landing_rows:,} rows, {kept:,} new sets")
            per_copy.append(entry)
        for t in ("typed", "valid", "firsts", "new_sets"):
            con.execute(f"drop table if exists {t}")
        objects = 0
        if written:
            files = ", ".join(f"'{(out / e['file']).as_posix()}'" for e in written)
            objects, lo, hi = con.execute(f"select count(distinct \"NORAD_CAT_ID\"), min(\"EPOCH\"), max(\"EPOCH\") "
                                          f"from read_parquet([{files}], hive_partitioning = false)").fetchone()
    finally:
        con.close()

    used = [e for e in per_copy if "skipped" not in e]
    report = {
        "seed_id": seed_id,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rule": "each GP_ID once across the store, the first run that saw it keeps it (D-087 decision 1); typed as "
                "orbit_history.keep_new_element_sets types; rows without GP_ID, NORAD_CAT_ID or EPOCH left out",
        "existing_store_files": existing_info,
        "raw_copies_found": len(copies),
        "raw_copies_used": len(used),
        "raw_copies_skipped": [e["raw_file"] for e in per_copy if "skipped" in e],
        "runs_from": used[0]["run_id"] if used else None,
        "runs_to": used[-1]["run_id"] if used else None,
        "landing_rows": sum(e["landing_rows"] for e in used),
        "left_out_without_key": sum(e["left_out_without_key"] for e in used),
        "values_not_typed": sum(e["values_not_typed"] for e in used),
        "already_kept": sum(e["already_kept"] for e in used),
        "rows_written": sum(e["kept"] for e in used),
        "objects": objects,
        "epoch_min": str(lo) if written else None,
        "epoch_max": str(hi) if written else None,
        "files": len(written),
        "store_bytes": sum(e["bytes"] for e in written),
        "copies": per_copy,
        "duckdb": {"memory_limit": MEMORY_LIMIT, "threads": THREADS},
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(report_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--raw", type=Path, required=True, help="local copy of raw_history/raw_spacetrack/gp/")
    p.add_argument("--existing", type=Path, nargs="*", default=[],
                   help="local copies of the store files already in S3 orbit_history/spacetrack_gp/")
    p.add_argument("--out", type=Path, required=True, help="store folder (mirrors orbit_history/)")
    p.add_argument("--seed-id", required=True, help="seed-raw_history-YYYY-MM-DD (names the report)")
    args = p.parse_args(argv)
    report = seed(args.raw, args.existing, args.out, args.seed_id)
    print(json.dumps({k: v for k, v in report.items() if k != "copies"}, indent=2))
    return 0
