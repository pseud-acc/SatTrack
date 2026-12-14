"""Orbit history, forward capture (D-087 part (a)): keep every GP element set once, keyed by GP_ID, for ever.

Each run, after Space-Track is ingested, the element sets in raw_spacetrack.gp whose GP_ID this capture has not
kept before are written, typed, to one write-once Parquet file:

    <data>/orbit_history/spacetrack_gp/year=YYYY/month=MM/<run_id>.parquet      (S3: orbit_history/..., same path)

YYYY/MM is the run's own UTC month, so a run's rows are always one file and a later month never touches an earlier
folder. Columns: the 18 GP fields D-087 keeps (Space-Track's names, typed), `_run_id` (the run that landed the row)
`flag_from_gp_history` (false: seen by a SatTrack run, not taken from Space-Track's gp_history archive) and
`flag_without_checksum` (false: GP's element sets all carry checksums; true only on backfilled sets from the archive's
padded layout, D-087 part (b)).

"Not kept before" is known without reading S3: the warehouse table ingest_state.orbit_history_seen_gp_id holds the
GP_IDs of the last landing whose rows are safely in the store (about 32,600 numbers). GP returns only the newest set
per object, so a set that is not in the latest landing never comes back; comparing with the previous landing is
enough. The list is replaced only after the file is written and read back, in the same transaction that adds the
rows to raw_orbit_history.spacetrack_gp (the recent rows dbt's fct__gp_element_history reads; ORBIT_HISTORY_RECENT_DAYS
of runs). So:
  * a failure before or while writing leaves no file (the temporary file is removed) and the list unchanged: the
    next run keeps the same sets again, if GP still returns them;
  * a failure after the file is written leaves the list unchanged: the next run writes some of the same GP_IDs again.
    Duplicates are possible and harmless; every reader de-duplicates on GP_ID (D-087);
  * a run that is not promoted (its warehouse is not uploaded) also leaves the old list in S3: the same holds.
A row without GP_ID, NORAD_CAT_ID or EPOCH cannot be keyed: it is left out and counted (the stage warns). A value
that is not empty but does not cast to its type becomes NULL and is counted (the stage warns); the raw text stays in
raw_history.
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from .config import ORBIT_HISTORY_DIR, ORBIT_HISTORY_RECENT_DAYS, RunContext

SOURCE_TABLE = "raw_spacetrack.gp"
STORE_SUBDIR = "spacetrack_gp"
RECENT_SCHEMA, RECENT_TABLE = "raw_orbit_history", "spacetrack_gp"
SEEN_SCHEMA, SEEN_TABLE = "ingest_state", "orbit_history_seen_gp_id"

# The fields D-087 keeps (owner's decision 2, 12 Dec 2026), in Space-Track's names, with the types of its gp_history
# field list (decimal and double both as DOUBLE, as stg__spacetrack__gp casts them).
KEPT_FIELDS: list[tuple[str, str]] = [
    ("NORAD_CAT_ID", "INTEGER"),
    ("GP_ID", "BIGINT"),
    ("EPOCH", "TIMESTAMP"),
    ("CREATION_DATE", "TIMESTAMP"),
    ("APOAPSIS", "DOUBLE"),
    ("PERIAPSIS", "DOUBLE"),
    ("SEMIMAJOR_AXIS", "DOUBLE"),
    ("PERIOD", "DOUBLE"),
    ("MEAN_MOTION", "DOUBLE"),
    ("ECCENTRICITY", "DOUBLE"),
    ("INCLINATION", "DOUBLE"),
    ("RA_OF_ASC_NODE", "DOUBLE"),
    ("ARG_OF_PERICENTER", "DOUBLE"),
    ("MEAN_ANOMALY", "DOUBLE"),
    ("BSTAR", "DOUBLE"),
    ("MEAN_MOTION_DOT", "DOUBLE"),
    ("MEAN_MOTION_DDOT", "DOUBLE"),
    ("REV_AT_EPOCH", "INTEGER"),
]
KEY_FIELDS = ("GP_ID", "NORAD_CAT_ID", "EPOCH")
# flag_without_checksum was added with the backfill (D-087 part (b)); forward rows always carry false.
STORE_COLUMNS = [name for name, _ in KEPT_FIELDS] + ["_run_id", "flag_from_gp_history", "flag_without_checksum"]


def _q(ident: str) -> str:
    return '"' + ident.replace('"', '""') + '"'


def _table_exists(con, schema: str, table: str) -> bool:
    return con.execute("select count(*) from information_schema.tables where table_schema = ? and table_name = ?",
                       [schema, table]).fetchone()[0] > 0


def ensure_tables(con) -> None:
    """The recent-rows table (a dbt source, so it must exist before the first capture) and the seen-GP_ID list."""
    con.execute(f"create schema if not exists {RECENT_SCHEMA}")
    cols = ", ".join(f"{_q(n)} {t}" for n, t in KEPT_FIELDS)
    con.execute(f"create table if not exists {RECENT_SCHEMA}.{RECENT_TABLE} "
                f"({cols}, _run_id varchar, flag_from_gp_history boolean, flag_without_checksum boolean, "
                "_loaded_at varchar)")
    # A warehouse made before the column existed: add it, false for the rows already there.
    con.execute(f"alter table {RECENT_SCHEMA}.{RECENT_TABLE} add column if not exists flag_without_checksum boolean "
                "default false")
    con.execute(f"create schema if not exists {SEEN_SCHEMA}")
    con.execute(f"create table if not exists {SEEN_SCHEMA}.{SEEN_TABLE} (gp_id bigint, _run_id varchar)")


def store_path(ctx: RunContext, store_dir: Path | None = None) -> Path:
    """Where this run's file goes: <store>/spacetrack_gp/year=YYYY/month=MM/<run_id>.parquet (the run's UTC month)."""
    started = datetime.fromisoformat(ctx.loaded_at)
    base = (store_dir or ORBIT_HISTORY_DIR) / STORE_SUBDIR / f"year={started:%Y}" / f"month={started:%m}"
    return base / f"{ctx.run_id.replace(':', '')}.parquet"


def keep_new_element_sets(con, ctx: RunContext, *, store_dir: Path | None = None) -> dict:
    """Write the element sets not kept before to this run's store file. Returns counts for the run log, with
    stage_status "warn" when rows were left out or values did not type. Raises on any failure, after cleaning up:
    the caller reports it as a warning and the run carries on (the store is never needed by the app day to day)."""
    ensure_tables(con)
    if not _table_exists(con, "raw_spacetrack", "gp"):
        return {"kept": 0, "reason": "no GP landing yet"}
    have = {r[0] for r in con.execute(
        "select column_name from information_schema.columns where table_schema = 'raw_spacetrack' "
        "and table_name = 'gp'").fetchall()}
    missing = [n for n, _ in KEPT_FIELDS if n not in have] + [c for c in ("_run_id",) if c not in have]
    if missing:
        raise RuntimeError(f"raw_spacetrack.gp lacks {', '.join(missing)}")

    typed = ",\n".join(f"try_cast(nullif(trim({_q(n)}), '') as {t}) as {_q(n)}" for n, t in KEPT_FIELDS)
    con.execute(f"create or replace temp table orbit_capture_typed as select {typed}, _run_id, "
                f"false as flag_from_gp_history, false as flag_without_checksum from {SOURCE_TABLE}")
    untyped_checks = " + ".join(
        f"count(*) filter (where nullif(trim({_q(n)}), '') is not null "
        f"and try_cast(nullif(trim({_q(n)}), '') as {t}) is null)"
        for n, t in KEPT_FIELDS)
    landing_rows, values_not_typed = con.execute(
        f"select count(*), {untyped_checks} from {SOURCE_TABLE}").fetchone()
    key_ok = " and ".join(f"{_q(k)} is not null" for k in KEY_FIELDS)
    con.execute(f"create or replace temp table orbit_capture_valid as select * from orbit_capture_typed where {key_ok}")
    left_out = landing_rows - con.execute("select count(*) from orbit_capture_valid").fetchone()[0]
    cols = ", ".join(_q(c) for c in STORE_COLUMNS)
    con.execute(
        f"create or replace temp table orbit_capture_new as select {cols} from orbit_capture_valid "
        f"where \"GP_ID\" not in (select gp_id from {SEEN_SCHEMA}.{SEEN_TABLE} where gp_id is not null) "
        f"qualify row_number() over (partition by \"GP_ID\" order by \"NORAD_CAT_ID\", \"EPOCH\") = 1")
    kept = con.execute("select count(*) from orbit_capture_new").fetchone()[0]

    out: dict = {"landing_rows": landing_rows, "kept": kept}
    if kept:
        path = store_path(ctx, store_dir)
        if path.exists():
            raise FileExistsError(f"{path.name} is already in the store (written once, never replaced)")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        try:
            con.execute(f"copy (select {cols} from orbit_capture_new order by \"NORAD_CAT_ID\", \"EPOCH\", \"GP_ID\") "
                        f"to '{tmp.as_posix()}' (format parquet, compression zstd)")
            back = con.execute(f"select count(*), count(distinct \"GP_ID\") from read_parquet('{tmp.as_posix()}')"
                               ).fetchone()
            if tuple(back) != (kept, kept):
                raise RuntimeError(f"the file read back {back[0]} rows, expected {kept}")
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
        out["file"] = path.relative_to(path.parents[3]).as_posix()   # orbit_history-relative: spacetrack_gp/...

    con.execute("begin transaction")
    try:
        if kept:
            con.execute(f"insert into {RECENT_SCHEMA}.{RECENT_TABLE} ({cols}, _loaded_at) "
                        f"select {cols}, ? from orbit_capture_new", [ctx.loaded_at])
        con.execute(f"delete from {RECENT_SCHEMA}.{RECENT_TABLE} where cast(_loaded_at as timestamptz) "
                    f"< cast(? as timestamptz) - to_days({int(ORBIT_HISTORY_RECENT_DAYS)})", [ctx.loaded_at])
        con.execute(f"delete from {SEEN_SCHEMA}.{SEEN_TABLE}")
        con.execute(f"insert into {SEEN_SCHEMA}.{SEEN_TABLE} select distinct \"GP_ID\", ? from orbit_capture_valid",
                    [ctx.run_id])
        con.execute("commit")
    except Exception:
        con.execute("rollback")
        raise
    finally:
        for t in ("orbit_capture_typed", "orbit_capture_valid", "orbit_capture_new"):
            con.execute(f"drop table if exists {t}")

    problems = []
    if left_out:
        problems.append(f"{left_out:,} rows without GP_ID, NORAD_CAT_ID or EPOCH left out")
    if values_not_typed:
        problems.append(f"{values_not_typed:,} values did not type and were kept as NULL")
    if problems:
        out["left_out"], out["values_not_typed"] = left_out, values_not_typed
        out["stage_status"] = "warn"
        out["reason"] = "; ".join(problems)
    return out
