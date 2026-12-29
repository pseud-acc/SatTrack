"""Orbit history backfill (D-087 part (b)): Space-Track's yearly gp_history zips, read once, into the orbit history store.

Run by hand, once, by the owner; never by the scheduled pipeline and never against Space-Track. Everything is derived
from a local copy of the untouched download (S3 `source_archive/spacetrack_gp_history/`), so it can be run again from
that copy and gives the same store files.

    python scripts/backfill_gp_history.py run --archive DIR --run-id backfill-gp_history-2026-12-13 \
        --in-orbit-from GP_LANDING --out DIR [--sources 2006 2007 ...] [--work-dir DIR] [--keep-work]

Inputs and checks, in order (any failure stops the run before a store file is written):
  1. DIR/SHA256SUMS lists every file the run will read; each file's SHA-256 must match ("fail closed").
  2. Sources: the 29 yearly files at the top of DIR (tle2004_1of8.txt.zip ... tle2025.txt.zip), in (year, part)
     order. TLEs.zip, the first combined download, is never read: every one of its 29 inner zips arrived cut short
     (D-087, Evidence). Every source is read to the end, which checks each entry's CRC; a damaged source stops the
     run (--sources picks a subset).
  3. Each element set is parsed by sattrack_ingest.tle_format: layout, line numbers, per-line checksum, matching
     catalogue numbers, every field. Rejected sets are counted by reason, never guessed at. Sets in the archive's
     padded layout (68 characters, exact shape, no checksum; owner, 13 Dec 2026) are kept with
     flag_without_checksum = true and REV_AT_EPOCH NULL; --reject-padded rejects them instead.
  4. Scope: objects in orbit today, read from a GP landing (raw_spacetrack.gp in a warehouse file, or a raw_history
     GP Parquet file), recorded in the summary by count and hash. --all-objects keeps everything else.
     --complement-of LANDING keeps only the objects NOT in that landing: run with the landing an earlier
     --in-orbit-from run used, it adds every other object (re-entered ones included) without repeating a row. In all,
     analyst objects (NORAD_CAT_ID 80000-89999, ANALYST_OBJECT_RANGE; their numbers are reused) are left out and
     counted as out_of_scope_analyst_object, apart from the rejects (D-087 decision 14).

Resumable, in two phases (D-087, "Part (b) as built"). The work folder (--work-dir, default OUT/../_work_<run_id>)
holds the run's state; stop the run at any time (Ctrl+C, a crash, a restart) and run the same command again.
  Phase 1, one unit per source file. The source is parsed into a CSV, staged in a DuckDB file of its own (memory cap
     DUCKDB_MEMORY_LIMIT, DUCKDB_THREADS threads, spilling to disk), de-duplicated within the file (the later line
     wins, a checked set first) and written as one Parquet file per EPOCH month in WORK/units/<source>.partial/. The unit's manifest
     (the source's SHA-256, the run's settings, its counts, and every output file's rows and SHA-256) is written
     last, and the folder is then renamed to WORK/units/<source>/. The CSV and the DuckDB file are deleted as soon
     as the unit's files are written. On a restart a unit whose manifest matches the plan and whose files match
     their hashes is skipped; a .partial folder (an unfinished unit) is deleted and the unit redone; a unit that
     does not match fails the run ("fail closed").
  Phase 2, one EPOCH month at a time, once every unit is done. The month's unit files are read together and
     de-duplicated across source files on (NORAD_CAT_ID, EPOCH), a checked set first, then the later source in (year,
     part) order, and
     the store file is written once. A record per month (WORK/merge/YYYY-MM.json, with the file's SHA-256) is written
     before the file is moved into place, so a restart skips the months already written and checked.
  The plan (WORK/plan.json: run id, sources and their hashes, scope hash, checksum rule, unit format) is written at
  the first start; a restart with different settings fails closed. After the summary is written the work folder is
  removed (--keep-work keeps it).
  Why the result is the same as one de-duplication over the whole archive: the winner for a key is the set with the
  greatest (checked, source order, line order). Within its own source no set beats it on (checked, line order), so
  phase 1 keeps it; across sources no unit's winner beats it on (checked, source order), so phase 2 keeps it. Duplicates do cross source files (the
  2004 parts overlap in epoch, and each year's file starts with the last hours of the year before: D-087, Evidence).

Output, the forward capture's schema (sattrack_ingest.orbit_history, KEPT_FIELDS and STORE_COLUMNS) in a sibling folder:
    OUT/spacetrack_gp_history/year=YYYY/month=MM/<run_id>.parquet      YYYY/MM = the element set's EPOCH month
(OUT mirrors S3 orbit_history/; the forward capture writes OUT/spacetrack_gp/year=YYYY/month=MM/<run_id>.parquet by
the run's month.)
GP_ID and CREATION_DATE are NULL (TLE text has neither); REV_AT_EPOCH is NULL on padded sets, whose revolution numbers
disagree with their checked twins (D-087, Evidence). flag_without_checksum = true marks the padded sets. PERIOD, SEMIMAJOR_AXIS, APOAPSIS and PERIAPSIS are computed
with Space-Track's FAQ formulas (tle_format.derived_fields). flag_from_gp_history = true; _run_id = the backfill id.
Grain (owner, 12-13 Dec 2026): each element set once, keyed by (NORAD_CAT_ID, EPOCH); within the archive a set with a
checksum beats a padded one whatever the file order, and among sets of the same kind the later in file order wins
(sources in year/part order, then line order). Where a forward row (flag false) has the same
NORAD_CAT_ID and EPOCH, readers keep the forward row: it carries GP_ID, CREATION_DATE and Space-Track's own derived
values.

A summary (rows per epoch year, objects, rejected sets by reason, padded sets kept, dropped for a checked twin and
rejected, inputs and their hashes, duplicates within and across source files, timings, peak memory) is written to OUT/_reports/<run_id>.json and printed. `validate-derived`
compares the derived-field formulas with Space-Track's values on GP landings.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import time
import zipfile
import zlib
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import tle_format as tle
from .orbit_history import KEPT_FIELDS, STORE_COLUMNS

SUMS_FILE = "SHA256SUMS"
RUN_ID_RE = re.compile(r"^backfill-gp_history-\d{4}-\d{2}-\d{2}$")
SOURCE_RE = re.compile(r"^tle(\d{4})(?:_(\d+)of(\d+))?\.txt\.zip$")
# One unit at a time, each in its own DuckDB file that is deleted afterwards; DuckDB spills to disk past the cap.
DUCKDB_MEMORY_LIMIT = "512MB"
DUCKDB_THREADS = 2
REPORTS_SUBDIR = "_reports"
# A sibling of the forward capture's spacetrack_gp/ (whose folders are the run's month): the backfill's folders are the
# element set's EPOCH month, written once from the archive (D-087, "Part (a) as built", and "Part (b) as built").
BACKFILL_SUBDIR = "spacetrack_gp_history"
# Bump when a unit's files or manifest change shape: a restart then refuses units written by the older code.
UNIT_FORMAT = 3
PLAN_FILE = "plan.json"
# Analyst objects are out of scope (owner, 13 Dec 2026, D-087 decision 14). Space-Track's FAQ ("What are analyst
# objects?", https://www.space-track.org/documentation, read 13 Dec 2026): objects "tracked by the U.S. Space
# Surveillance Network (SSN) with insufficient fidelity for publication in the public satellite catalog"; "The analyst
# range, which is denoted by a satellite number from 80,000-89,999, is used like an analytical sandbox";
# "analyst numbers can be constantly reused for different objects". A 2019 analyst number need not be today's object,
# so its history cannot be linked. Applies with --in-orbit-from and with --all-objects. The forward capture is not
# affected (it keeps whatever GP publishes).
ANALYST_OBJECT_RANGE = range(80000, 90000)
OUT_OF_SCOPE_ANALYST = "out_of_scope_analyst_object"
SCOPE_RULE = "NORAD_CAT_ID 80000-89999 (analyst objects) left out"
MANIFEST_FILE = "manifest.json"


def _duck(path: Path | None = None, *, read_only: bool = False):
    """A DuckDB connection capped for a laptop shared with other work, no progress bar."""
    import duckdb

    con = duckdb.connect(str(path) if path else ":memory:", read_only=read_only,
                         config={"memory_limit": DUCKDB_MEMORY_LIMIT, "threads": DUCKDB_THREADS})
    con.execute("set enable_progress_bar = false")
    return con

# The columns the parser fills, in store order; GP_ID and CREATION_DATE are not in TLE text.
_TYPES = dict(KEPT_FIELDS)
PARSED_FIELDS = [name for name, _ in KEPT_FIELDS if name not in ("GP_ID", "CREATION_DATE")]


def _q(ident: str) -> str:
    return '"' + ident.replace('"', '""') + '"'


def _sql_str(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


# ---------------------------------------------------------------------------------------------------- checksums

def read_sums(path: Path) -> dict[str, str]:
    """`sha256sum` format: '<64 hex>  <name>' (or ' *<name>'), one per line; '#' lines and blanks ignored."""
    sums: dict[str, str] = {}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([0-9a-fA-F]{64}) [ *](.+)$", line)
        if not m:
            raise ValueError(f"{path.name} line {n} is not '<sha256>  <name>'")
        name = m.group(2).strip().lstrip("./")
        if name in sums and sums[name] != m.group(1).lower():
            raise ValueError(f"{path.name} lists {name} twice with different hashes")
        sums[name] = m.group(1).lower()
    return sums


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def verify_files(archive: Path, names: list[str], sums: dict[str, str]) -> dict[str, str]:
    """Hash each named file and compare with SHA256SUMS. Raises on a file that is missing, unlisted or different."""
    problems, seen = [], {}
    for name in names:
        path = archive / name
        if name not in sums:
            problems.append(f"{name} is not listed in {SUMS_FILE}")
            continue
        if not path.is_file():
            problems.append(f"{name} is listed but not in the archive folder")
            continue
        got = sha256_file(path)
        if got != sums[name]:
            problems.append(f"{name}: SHA-256 {got} does not match {SUMS_FILE} ({sums[name]})")
        seen[name] = got
    if problems:
        raise ChecksumError("; ".join(problems))
    return seen


class ChecksumError(RuntimeError):
    pass


class SourceError(RuntimeError):
    pass


class ResumeError(RuntimeError):
    """The work folder holds state that does not match this run: fail closed, never overwrite it."""


# ---------------------------------------------------------------------------------------------------- sources

@dataclass(frozen=True)
class Source:
    name: str            # e.g. tle2006.txt.zip
    year: int
    part: int            # 0 for a whole year

    @property
    def stem(self) -> str:
        return self.name.removesuffix(".txt.zip")

    @property
    def order(self) -> int:
        """File order across the whole archive (year, then part), independent of which sources a run picks."""
        return self.year * 100 + self.part


def _source_key(name: str) -> tuple[int, int] | None:
    m = SOURCE_RE.match(name)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2) or 0)


def resolve_sources(archive: Path) -> list[Source]:
    """Every yearly file at the top of the archive folder, in (year, part) order."""
    sources = []
    for p in archive.iterdir():
        key = _source_key(p.name)
        if p.is_file() and key:
            sources.append(Source(name=p.name, year=key[0], part=key[1]))
    return sorted(sources, key=lambda s: (s.year, s.part, s.name))


def select_sources(sources: list[Source], wanted: list[str] | None) -> list[Source]:
    """--sources takes years (2006) or file names (tle2004_1of8.txt.zip)."""
    if not wanted:
        return sources
    picked = [s for s in sources if s.name in wanted or str(s.year) in wanted]
    unknown = [w for w in wanted if not any(s.name == w or str(s.year) == w for s in sources)]
    if unknown:
        raise SourceError(f"no source for {', '.join(unknown)}")
    return picked


# ---------------------------------------------------------------------------------------------------- scope

def load_scope(path: Path) -> set[int]:
    """NORAD_CAT_IDs of the objects in orbit today: a GP landing, as raw_spacetrack.gp in a DuckDB file (opened
    read-only) or a raw_history GP Parquet file. GP's query asks only for objects without a decay date."""
    if path.suffix == ".parquet":
        con = _duck()
        rel = f"read_parquet('{path.as_posix()}')"
    else:
        con = _duck(path, read_only=True)
        rel = "raw_spacetrack.gp"
    try:
        rows = con.execute(f"select distinct try_cast(\"NORAD_CAT_ID\" as integer) from {rel} "
                           f"where nullif(trim(cast(\"DECAY_DATE\" as varchar)), '') is null").fetchall()
    finally:
        con.close()
    ids = {r[0] for r in rows if r[0] is not None}
    if not ids:
        raise SourceError(f"{path.name} gives no objects in orbit")
    return ids


class ComplementScope:
    """The objects NOT in a landing's set: --complement-of widens an earlier --in-orbit-from run to every other object
    (owner, 17 Dec 2026: re-entered objects get history too, D-102). Membership is the opposite of the base set's, so
    the parser's `in scope` test needs no other change; the two runs' objects never overlap, so their store files
    never hold the same (NORAD_CAT_ID, EPOCH)."""

    def __init__(self, base: set[int]):
        self.base = base

    def __contains__(self, norad_cat_id: int) -> bool:
        return norad_cat_id not in self.base


def scope_hash(ids: set[int]) -> str:
    return hashlib.sha256("\n".join(str(i) for i in sorted(ids)).encode()).hexdigest()


# ---------------------------------------------------------------------------------------------------- parsing

@dataclass
class SourceStats:
    name: str
    sha256: str
    entries: list[str] = field(default_factory=list)
    text_bytes: int = 0
    element_sets: int = 0          # parsed and valid, every object
    in_scope: int = 0              # of which kept for the scope
    rejected: Counter = field(default_factory=Counter)
    padded: int = 0                # of element_sets, in the padded layout (no checksum; kept, flagged)
    out_of_scope: Counter = field(default_factory=Counter)   # valid sets left out by a scope rule, by reason
    padded_in_scope: int = 0       # of in_scope, in the padded layout
    # 68-character sets outside the padded layout (rejected), that would parse if the checksum were not asked for
    no_checksum_valid: int = 0
    no_checksum_valid_in_scope: int = 0
    epoch_min: str | None = None
    epoch_max: str | None = None
    seconds: float = 0.0


def parse_source_to_csv(zf: zipfile.ZipFile, csv_path: Path, stats: SourceStats, scope,
                        accept_padded: bool) -> None:
    """Parse every text entry (name order) of a source zip into a CSV of typed values. Reading to the end of each
    entry checks its CRC: a damaged entry raises."""
    entries = [i for i in zf.infolist() if not i.is_dir()]
    if not entries:
        raise SourceError(f"{stats.name} holds no files")
    epoch_min = epoch_max = None
    with open(csv_path, "w", newline="", encoding="ascii") as out:
        w = csv.writer(out)
        w.writerow(PARSED_FIELDS + ["flag_without_checksum", "_line_no"])
        for entry_no, info in enumerate(sorted(entries, key=lambda i: i.filename)):
            stats.entries.append(info.filename)
            stats.text_bytes += info.file_size
            with zf.open(info) as f:
                for line_no, a, b in tle.iter_pairs(f):
                    if a is None:
                        stats.rejected[b] += 1
                        continue
                    es, why = tle.parse_pair(a, b, accept_padded=accept_padded)
                    if es is None:
                        stats.rejected[why] += 1
                        if why == tle.R_NO_CHECKSUM:
                            unchecked, _ = tle.parse_pair(a, b, ignore_checksum=True)
                            if unchecked is not None:
                                stats.no_checksum_valid += 1
                                if (unchecked.NORAD_CAT_ID not in ANALYST_OBJECT_RANGE
                                        and (scope is None or unchecked.NORAD_CAT_ID in scope)):
                                    stats.no_checksum_valid_in_scope += 1
                        continue
                    stats.element_sets += 1
                    stats.padded += es.without_checksum
                    if es.NORAD_CAT_ID in ANALYST_OBJECT_RANGE:
                        stats.out_of_scope[OUT_OF_SCOPE_ANALYST] += 1
                        continue
                    if scope is not None and es.NORAD_CAT_ID not in scope:
                        continue
                    stats.in_scope += 1
                    stats.padded_in_scope += es.without_checksum
                    if epoch_min is None or es.EPOCH < epoch_min:
                        epoch_min = es.EPOCH
                    if epoch_max is None or es.EPOCH > epoch_max:
                        epoch_max = es.EPOCH
                    row = [getattr(es, k) for k in PARSED_FIELDS]
                    row[PARSED_FIELDS.index("EPOCH")] = es.EPOCH.isoformat(sep=" ", timespec="microseconds")
                    # entry_no keeps line numbers unique across entries of one source (file order is preserved)
                    w.writerow(row + ["true" if es.without_checksum else "false", entry_no * 10**10 + line_no])
    stats.epoch_min = epoch_min.isoformat() if epoch_min else None
    stats.epoch_max = epoch_max.isoformat() if epoch_max else None


# ---------------------------------------------------------------------------------------------------- writing

def store_file(out: Path, year: int, month: int, run_id: str) -> Path:
    return out / BACKFILL_SUBDIR / f"year={year:04d}" / f"month={month:02d}" / f"{run_id}.parquet"


def _store_select(run_id: str) -> str:
    """The store columns in STORE_COLUMNS order, cast to the capture's types."""
    parts = []
    for name in STORE_COLUMNS:
        if name in ("GP_ID", "CREATION_DATE"):
            parts.append(f"cast(null as {_TYPES[name]}) as {_q(name)}")
        elif name == "_run_id":
            parts.append(f"cast({_sql_str(run_id)} as varchar) as _run_id")
        elif name == "flag_from_gp_history":
            parts.append("true as flag_from_gp_history")
        elif name == "flag_without_checksum":
            parts.append("cast(flag_without_checksum as boolean) as flag_without_checksum")
        else:
            parts.append(f"cast({_q(name)} as {_TYPES[name]}) as {_q(name)}")
    return ", ".join(parts)


def _write_checked(con, select_sql: str, path: Path, expected_rows: int) -> dict:
    """COPY a query (already sorted by NORAD_CAT_ID, EPOCH) to a zstd Parquet file via a .tmp name, read it back
    (rows, unique keys) and move it into place. Returns rows, objects, bytes and the file's SHA-256."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        con.execute(f"copy ({select_sql}) to '{tmp.as_posix()}' (format parquet, compression zstd)")
        rows, keys, objects, padded = con.execute(
            f"select count(*), count(distinct (\"NORAD_CAT_ID\", \"EPOCH\")), count(distinct \"NORAD_CAT_ID\"), "
            "count(*) filter (where flag_without_checksum) "
            f"from read_parquet('{tmp.as_posix()}', hive_partitioning = false)").fetchone()
        if rows != expected_rows or keys != rows:
            raise RuntimeError(f"{path.name} read back {rows} rows / {keys} keys, expected {expected_rows}")
        info = {"rows": rows, "padded_rows": padded, "objects": objects, "bytes": tmp.stat().st_size,
                "sha256": sha256_file(tmp)}
        os.replace(tmp, path)
        return info
    finally:
        tmp.unlink(missing_ok=True)


def _write_json(path: Path, data: dict) -> None:
    """Write JSON through a .tmp name, so a crash never leaves half a file under the real name."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


# The owner's rule (13 Dec 2026): a checksummed set beats a padded one with the same key whatever the file order;
# among sets of the same kind the later wins. flag_without_checksum sorts false (checked) first.
PREFER_CHECKED = "flag_without_checksum"


def duplicate_counts(con, relation: str) -> dict:
    """What de-duplicating a relation on (NORAD_CAT_ID, EPOCH) drops, by the kind of set dropped and kept."""
    r = con.execute(
        "select coalesce(sum(nc - 1) filter (where nc > 0), 0), coalesce(sum(np) filter (where nc > 0), 0), "
        "coalesce(sum(np - 1) filter (where nc = 0), 0) from (select count(*) filter (where not flag_without_checksum) "
        "nc, count(*) filter (where flag_without_checksum) np "
        f"from {relation} group by \"NORAD_CAT_ID\", \"EPOCH\" having count(*) > 1)").fetchone()
    return {"checked_dropped_for_checked": int(r[0]), "padded_dropped_for_checked": int(r[1]),
            "padded_dropped_for_padded": int(r[2])}


def _add_counts(total: dict, part: dict) -> dict:
    return {k: total.get(k, 0) + v for k, v in part.items()}


def _month_files(con, select: str, folder: Path) -> tuple[list[dict], dict]:
    """Write the unit's rows, de-duplicated within the source (checked before padded, then the later line), one file
    per EPOCH month. Works one EPOCH year at a time to keep memory down. Returns the files and what was dropped."""
    years = [r[0] for r in con.execute("select distinct year(\"EPOCH\") from staged order by 1").fetchall()]
    written = []
    dropped: dict = {}
    for year in years:
        in_year = (f"\"EPOCH\" >= '{year:04d}-01-01' and \"EPOCH\" < '{year + 1:04d}-01-01'")
        dropped = _add_counts(dropped, duplicate_counts(con, f"(select * from staged where {in_year})"))
        con.execute(f"create or replace temp table year_rows as select * from staged where {in_year} "
                    "qualify row_number() over (partition by \"NORAD_CAT_ID\", \"EPOCH\" "
                    f"order by {PREFER_CHECKED}, _line_no desc) = 1")
        months = [r[0] for r in con.execute("select distinct month(\"EPOCH\") from year_rows order by 1").fetchall()]
        for month in months:
            rel = f"year={year:04d}/month={month:02d}.parquet"
            path = folder / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            expected = con.execute(f"select count(*) from year_rows where month(\"EPOCH\") = {month}").fetchone()[0]
            info = _write_checked(con, f"select {select} from year_rows where month(\"EPOCH\") = {month} "
                                       "order by \"NORAD_CAT_ID\", \"EPOCH\"", path, expected)
            written.append({"year": year, "month": month, "file": rel} | info)
        con.execute("drop table year_rows")
    return written, dropped


# ---------------------------------------------------------------------------------------------------- phase 1: units

def _create_staged(con) -> None:
    cols = ", ".join(f"{_q(n)} {_TYPES[n]}" for n in PARSED_FIELDS)
    con.execute(f"create table staged ({cols}, flag_without_checksum boolean, _line_no bigint)")


def _load_csv(con, csv_path: Path) -> int:
    columns = {n: _TYPES[n] for n in PARSED_FIELDS} | {"flag_without_checksum": "BOOLEAN", "_line_no": "BIGINT"}
    spec = "{" + ", ".join(f"'{k}': '{v}'" for k, v in columns.items()) + "}"
    con.execute(f"insert into staged select * from read_csv('{csv_path.as_posix()}', header = true, "
                f"columns = {spec}, auto_detect = false, timestampformat = '%Y-%m-%d %H:%M:%S.%f')")
    return con.execute("select count(*) from staged").fetchone()[0]


def _unit_settings(plan: dict, src: Source, sha256: str) -> dict:
    """What a unit's files depend on; a finished unit is reused only when all of it matches."""
    return {"unit_format": UNIT_FORMAT, "run_id": plan["run_id"], "source": src.name, "source_sha256": sha256,
            "source_order": src.order, "scope_sha256": plan["scope"].get("sha256_of_sorted_ids"),
            "scope_mode": plan["scope"]["mode"], "accept_padded": plan["accept_padded"]}


def process_unit(archive: Path, src: Source, sha256: str, plan: dict, scope, units: Path) -> dict:
    """Phase 1 for one source file. Returns its manifest. Leaves only the unit's Parquet files and manifest."""
    t0 = time.time()
    partial = units / f"{src.stem}.partial"
    if partial.exists():
        shutil.rmtree(partial)
    partial.mkdir(parents=True)
    try:
        return _process_unit(archive, src, sha256, plan, scope, units, partial, t0)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)     # an unfinished unit leaves nothing behind (also on Ctrl+C)
        raise


def _process_unit(archive: Path, src: Source, sha256: str, plan: dict, scope, units: Path,
                  partial: Path, t0: float) -> dict:
    stats = SourceStats(name=src.name, sha256=sha256)
    csv_path = partial / "rows.csv"
    try:
        with zipfile.ZipFile(archive / src.name) as zf:
            parse_source_to_csv(zf, csv_path, stats, scope, plan["accept_padded"])
    except (zipfile.BadZipFile, EOFError, OSError, ValueError, zlib.error) as exc:
        raise SourceError(f"{src.name} cannot be read to the end ({type(exc).__name__}: {exc}); "
                          "fetch it whole or leave it out with --sources") from exc
    con = _duck(partial / "unit.duckdb")
    con.execute(f"set temp_directory = '{(partial / 'duckdb_tmp').as_posix()}'")
    try:
        _create_staged(con)
        loaded = _load_csv(con, csv_path)
        csv_path.unlink()
        if loaded != stats.in_scope:
            raise RuntimeError(f"{src.name}: staged {loaded} rows, parsed {stats.in_scope}")
        files, dropped = _month_files(con, _store_select(plan["run_id"]), partial)
    finally:
        con.close()
    for scratch in ("unit.duckdb", "unit.duckdb.wal"):
        (partial / scratch).unlink(missing_ok=True)
    shutil.rmtree(partial / "duckdb_tmp", ignore_errors=True)
    stats.seconds = round(time.time() - t0, 1)
    rows = sum(f["rows"] for f in files)
    stats_out = asdict(stats) | {"rejected": dict(sorted(stats.rejected.items())),
                                 "out_of_scope": dict(sorted(stats.out_of_scope.items()))}
    manifest = _unit_settings(plan, src, sha256) | {
        "stats": stats_out, "rows_written": rows, "duplicates_within_source": stats.in_scope - rows,
        "dropped_within_source": dropped,
        "files": files, "peak_memory_mb_so_far": peak_memory_mb(),
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    _write_json(partial / MANIFEST_FILE, manifest)
    os.replace(partial, units / src.stem)
    return manifest


def check_unit(folder: Path, expected: dict) -> dict:
    """A finished unit: its manifest must match the run's settings and every file its hash. Raises ResumeError."""
    path = folder / MANIFEST_FILE
    if not path.is_file():
        raise ResumeError(f"{folder} has no {MANIFEST_FILE}; delete the folder to redo the unit")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    differs = [k for k, v in expected.items() if manifest.get(k) != v]
    if differs:
        raise ResumeError(f"{folder.name} was written with different {', '.join(differs)}; delete {folder} to "
                          "redo it, or use another --work-dir")
    for f in manifest["files"]:
        p = folder / f["file"]
        if not p.is_file() or sha256_file(p) != f["sha256"]:
            raise ResumeError(f"{p} is missing or does not match its manifest; delete {folder} to redo the unit")
    return manifest


# ---------------------------------------------------------------------------------------------------- phase 2: merge

def merge_month(out: Path, run_id: str, year: int, month: int, inputs: list[tuple[int, Path, int]],
                merge_dir: Path) -> dict:
    """Write one store file from the month's unit files: de-duplicate on (NORAD_CAT_ID, EPOCH) across source files,
    a checked set beating a padded one, then the later source order winning (each unit file is already unique on the
    key). Resumable through a record per
    month; the store file itself is written once."""
    final = store_file(out, year, month, run_id)
    record_path = merge_dir / f"{year:04d}-{month:02d}.json"
    if record_path.is_file():
        record = json.loads(record_path.read_text(encoding="utf-8"))
        if final.is_file():
            if sha256_file(final) != record["sha256"]:
                raise ResumeError(f"{final} does not match its merge record {record_path}")
            return record | {"skipped": True}
        record_path.unlink()            # stopped after the record, before the file moved into place: redo the month
    elif final.exists():
        raise FileExistsError(f"{final} exists without a merge record: store files are written once, never replaced")
    final.parent.mkdir(parents=True, exist_ok=True)
    union = " union all ".join(
        f"select *, {order} as _source_order from read_parquet('{p.as_posix()}', hive_partitioning = false)"
        for order, p, _ in sorted(inputs))
    cols = ", ".join(_q(c) for c in STORE_COLUMNS)
    con = _duck()
    try:
        con.execute(f"set temp_directory = '{(merge_dir / 'duckdb_tmp').as_posix()}'")
        con.execute(f"create temp view month_union as {union}")
        dropped = duplicate_counts(con, "month_union")
        con.execute(f"create temp view month_rows as select {cols} from month_union "
                    "qualify row_number() over (partition by \"NORAD_CAT_ID\", \"EPOCH\" "
                    f"order by {PREFER_CHECKED}, _source_order desc) = 1")
        expected = con.execute("select count(*) from month_rows").fetchone()[0]
        tmp_final = final.with_name(final.name + ".merge")
        info = _write_checked(con, f"select {cols} from month_rows order by \"NORAD_CAT_ID\", \"EPOCH\"",
                              tmp_final, expected)
    finally:
        con.close()
        shutil.rmtree(merge_dir / "duckdb_tmp", ignore_errors=True)
    rows_in = sum(r for _, _, r in inputs)
    record = {"year": year, "month": month, "file": final.relative_to(out).as_posix(),
              "inputs": [p.parent.parent.name for _, p, _ in sorted(inputs)], "rows_in": rows_in,
              "duplicates_across_sources": rows_in - info["rows"], "dropped_across_sources": dropped} | info
    _write_json(record_path, record)
    try:
        os.replace(tmp_final, final)
    finally:
        tmp_final.unlink(missing_ok=True)
    return record


# ---------------------------------------------------------------------------------------------------- memory

def peak_memory_mb() -> float | None:
    """Peak resident memory of this process (Python and DuckDB together), in MB."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            psapi = ctypes.WinDLL("psapi")
            kernel = ctypes.WinDLL("kernel32")
            kernel.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
            if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
                return round(pmc.PeakWorkingSetSize / 2**20, 1)
            return None
        import resource

        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)   # Linux: KB
    except Exception:   # a report field only; never fail the run for it
        return None


# ---------------------------------------------------------------------------------------------------- run

def _plan(run_id: str, sources: list[Source], hashes: dict[str, str], scope_info: dict, accept_padded: bool) -> dict:
    return {"unit_format": UNIT_FORMAT, "run_id": run_id, "accept_padded": accept_padded, "scope": scope_info,
            "sources": [{"name": s.name, "order": s.order, "sha256": hashes[s.name]} for s in sources]}


def run(archive: Path, out: Path, run_id: str, *, scope_path: Path | None, all_objects: bool,
        complement_path: Path | None = None, sources_wanted: list[str] | None = None, work_dir: Path | None = None,
        accept_padded: bool = True, keep_work: bool = False, log=print) -> dict:
    started = time.time()
    if not RUN_ID_RE.match(run_id):
        raise ValueError(f"run id must look like backfill-gp_history-YYYY-MM-DD, got {run_id!r}")
    if sum([scope_path is not None, all_objects, complement_path is not None]) != 1:
        raise ValueError("give exactly one of --in-orbit-from, --complement-of and --all-objects")
    archive = archive.resolve()
    out = out.resolve()
    report = out / REPORTS_SUBDIR / f"{run_id}.json"
    if report.exists():
        raise FileExistsError(f"{report} exists: {run_id} has finished, and store files are written once")
    work = (work_dir or out.parent / f"_work_{run_id}").resolve()
    plan_path = work / PLAN_FILE
    if not plan_path.is_file() and (out / BACKFILL_SUBDIR).exists() and any(
            (out / BACKFILL_SUBDIR).rglob(f"{run_id}.parquet")):
        raise FileExistsError(f"{out} already holds files of {run_id} and {work} has no plan: store files are "
                              "written once")

    sums_path = archive / SUMS_FILE
    if not sums_path.is_file():
        raise ChecksumError(f"{SUMS_FILE} not found in {archive}")
    sums = read_sums(sums_path)
    sources = select_sources(resolve_sources(archive), sources_wanted)
    if not sources:
        raise SourceError(f"no yearly files found in {archive}")
    needed = [s.name for s in sources]
    log(f"verifying {len(needed)} file(s) against {SUMS_FILE} ...")
    hashes = verify_files(archive, needed, sums)

    if all_objects:
        scope = None
        scope_info = {"mode": "all objects"}
    else:
        base = load_scope(complement_path or scope_path)
        scope = ComplementScope(base) if complement_path else base
        scope_info = {"mode": ("objects not in orbit in the landing (complement)" if complement_path
                               else "objects in orbit today"),
                      "from": (complement_path or scope_path).name, "objects": len(base),
                      "sha256_of_sorted_ids": scope_hash(base),
                      "analyst_objects_in_landing": sum(1 for i in base if i in ANALYST_OBJECT_RANGE)}
    scope_info["rule"] = SCOPE_RULE
    plan = _plan(run_id, sources, hashes, scope_info, accept_padded)
    units = work / "units"
    merge_dir = work / "merge"
    if plan_path.is_file():
        before = json.loads(plan_path.read_text(encoding="utf-8"))
        differs = sorted(k for k in plan if before.get(k) != plan.get(k))
        # Until the first store file is written the source list may change (e.g. leaving out a damaged file): each
        # finished unit is still checked against its own manifest. After that it must stay the same.
        merging = merge_dir.is_dir() and any(merge_dir.glob("*.json"))
        if differs == ["sources"] and not merging:
            log(f"the source list differs from {plan_path}; no store file written yet, so finished units are reused")
            _write_json(plan_path, plan)
        elif differs:
            raise ResumeError(f"{plan_path} was written for a run with different {', '.join(differs)}; run the "
                              "same command as before, or use another --work-dir")
        log(f"resuming {run_id} from {work}")
    else:
        if work.exists() and any(work.iterdir()):
            raise ResumeError(f"{work} is not empty and has no {PLAN_FILE}; empty it or use another --work-dir")
        work.mkdir(parents=True, exist_ok=True)
        _write_json(plan_path, plan)
    units.mkdir(exist_ok=True)
    merge_dir.mkdir(exist_ok=True)

    # Phase 1: one unit per source file.
    manifests: list[dict] = []
    skipped_units = []
    for n, src in enumerate(sources, start=1):
        settings = _unit_settings(plan, src, hashes[src.name])
        if (units / src.stem).is_dir():
            manifests.append(check_unit(units / src.stem, settings))
            skipped_units.append(src.name)
            log(f"[{n}/{len(sources)}] {src.name}: done before, files checked, skipped")
            continue
        log(f"[{n}/{len(sources)}] {src.name} ...")
        m = process_unit(archive, src, hashes[src.name], plan, scope, units)
        s = m["stats"]
        log(f"    {s['element_sets']:,} sets, {s['in_scope']:,} in scope, {m['rows_written']:,} written, "
            f"rejected {s['rejected']}, {s['seconds']}s, peak {m['peak_memory_mb_so_far']} MB")
        manifests.append(m)

    # Phase 2: one store file per EPOCH month, de-duplicated across source files.
    by_month: dict[tuple[int, int], list[tuple[int, Path, int]]] = {}
    for m, src in zip(manifests, sources):
        for f in m["files"]:
            by_month.setdefault((f["year"], f["month"]), []).append((m["source_order"], units / src.stem / f["file"],
                                                                     f["rows"]))
    log(f"writing the store: {len(by_month)} month(s) ...")
    files = [merge_month(out, run_id, y, mo, by_month[(y, mo)], merge_dir) for y, mo in sorted(by_month)]

    by_year: dict[int, dict] = {}
    for f in files:
        y = by_year.setdefault(f["year"], {"rows": 0, "files": 0, "bytes": 0})
        y["rows"] += f["rows"]
        y["files"] += 1
        y["bytes"] += f["bytes"]
    rows_written = sum(f["rows"] for f in files)
    objects = _count_objects(out, run_id) if files else 0
    stats = [m["stats"] for m in manifests]
    rejected = Counter()
    out_of_scope = Counter()
    for s in stats:
        rejected.update(s["rejected"])
        out_of_scope.update(s["out_of_scope"])
    in_scope = sum(s["in_scope"] for s in stats)
    within = sum(m["duplicates_within_source"] for m in manifests)
    across = sum(f["duplicates_across_sources"] for f in files)
    dropped: dict = {}
    for part in [m["dropped_within_source"] for m in manifests] + [f["dropped_across_sources"] for f in files]:
        dropped = _add_counts(dropped, part)
    dropped = {k: dropped.get(k, 0) for k in ("checked_dropped_for_checked", "padded_dropped_for_checked",
                                              "padded_dropped_for_padded")}
    summary = {
        "run_id": run_id,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "archive": {"folder": archive.name, "sums_file_sha256": sha256_file(sums_path), "files_verified": hashes},
        "scope": scope_info,
        "accept_padded": accept_padded,
        "derived_field_constants": {"mu_km3_s2": tle.MU_EARTH_KM3_S2, "earth_radius_km": tle.EARTH_RADIUS_KM,
                                    "source": "Space-Track documentation, FAQ on period, apogee, perigee and "
                                              "semi-major axis"},
        "sources": [{k: s[k] for k in ("name", "sha256", "entries", "text_bytes", "element_sets", "in_scope",
                                       "padded", "padded_in_scope", "rejected", "out_of_scope", "no_checksum_valid",
                                       "no_checksum_valid_in_scope", "epoch_min",
                                       "epoch_max", "seconds")}
                    | {"rows_written": m["rows_written"], "duplicates_within_source": m["duplicates_within_source"],
                       "dropped_within_source": m["dropped_within_source"],
                       "unit_finished_at": m["finished_at"], "peak_memory_mb_so_far": m["peak_memory_mb_so_far"]}
                    for s, m in zip(stats, manifests)],
        "units_skipped_on_resume": skipped_units,
        "months_skipped_on_resume": sum(1 for f in files if f.get("skipped")),
        "element_sets_parsed": sum(s["element_sets"] for s in stats),
        "element_sets_in_scope": in_scope,
        "duplicates_removed": in_scope - rows_written,
        "duplicates_within_source": within,
        "duplicates_across_sources": across,
        "rows_written": rows_written,
        "objects": objects,
        "rejected_by_reason": dict(sorted(rejected.items())),
        "out_of_scope_by_reason": dict(sorted(out_of_scope.items())),
        "padded_layout": {
            "parsed": sum(s["padded"] for s in stats),
            "in_scope": sum(s["padded_in_scope"] for s in stats),
            "kept": sum(f["padded_rows"] for f in files),
            "dropped_as_duplicates_of_checked": dropped["padded_dropped_for_checked"],
            "dropped_as_duplicates_of_padded": dropped["padded_dropped_for_padded"],
            "rejected": rejected.get(tle.R_PADDED_REJECTED, 0),
        },
        "dropped_by_kind": dropped,
        "no_checksum_valid": sum(s["no_checksum_valid"] for s in stats),
        "no_checksum_valid_in_scope": sum(s["no_checksum_valid_in_scope"] for s in stats),
        "rows_by_epoch_year": {str(k): v for k, v in sorted(by_year.items())},
        "files": len(files),
        "store_files": [{k: f[k] for k in ("file", "rows", "padded_rows", "objects", "bytes", "sha256", "inputs",
                                           "duplicates_across_sources")} for f in files],
        "store_bytes": sum(f["bytes"] for f in files),
        "seconds_this_session": round(time.time() - started, 1),
        "peak_memory_mb_this_session": peak_memory_mb(),
        "duckdb": {"memory_limit": DUCKDB_MEMORY_LIMIT, "threads": DUCKDB_THREADS},
    }
    padded_in_scope = sum(s["padded_in_scope"] for s in stats)
    padded_kept = summary["padded_layout"]["kept"]
    if sum(dropped.values()) != within + across or padded_kept != (
            padded_in_scope - dropped["padded_dropped_for_checked"] - dropped["padded_dropped_for_padded"]):
        raise RuntimeError(f"padded counts do not add up: {padded_in_scope} in scope, {padded_kept} kept, {dropped}")
    if rows_written != in_scope - within - across:
        raise RuntimeError(f"row counts do not add up: {in_scope} in scope - {within} within - {across} across "
                           f"!= {rows_written} written")
    report.parent.mkdir(parents=True, exist_ok=True)
    _write_json(report, summary)
    if not keep_work:
        for part in (units, merge_dir):
            shutil.rmtree(part, ignore_errors=True)
        plan_path.unlink(missing_ok=True)
        try:
            work.rmdir()
        except OSError:
            pass
    return summary


def _count_objects(out: Path, run_id: str) -> int:
    con = _duck()
    try:
        glob = (out / BACKFILL_SUBDIR / "year=*" / "month=*" / f"{run_id}.parquet").as_posix()
        return con.execute(f"select count(distinct \"NORAD_CAT_ID\") from read_parquet('{glob}', "
                           "hive_partitioning = false)").fetchone()[0]
    finally:
        con.close()


# ---------------------------------------------------------------------------------------------------- validation

DERIVED = ("PERIOD", "SEMIMAJOR_AXIS", "APOAPSIS", "PERIAPSIS")


def validate_derived(gp_paths: list[Path]) -> dict:
    """Compare the derived-field formulas with Space-Track's own values on GP landings, two ways:
    (a) from the landing's TLE_LINE1/2 parsed by tle_format (what the backfill does), and
    (b) from the landing's own MEAN_MOTION and ECCENTRICITY (the formula alone).
    Also checks that the parser reproduces the landing's typed fields. Reports max and mean absolute differences."""
    fields = PARSED_FIELDS
    stats = {"from_tle_lines": {k: [0.0, 0.0, 0] for k in fields},
             "from_gp_elements": {k: [0.0, 0.0, 0] for k in DERIVED}}
    rejected = Counter()
    epoch_mismatch = id_mismatch = rows_total = 0
    landings = []
    cols = ", ".join(_q(c) for c in ["TLE_LINE1", "TLE_LINE2"] + fields)
    for path in gp_paths:
        if path.suffix == ".parquet":
            con = _duck()
            rel = f"read_parquet('{path.as_posix()}')"
        else:
            con = _duck(path, read_only=True)
            rel = "raw_spacetrack.gp"
        try:
            rows = con.execute(f"select {cols} from {rel}").fetchall()
            loaded = con.execute(f"select min(_loaded_at) from {rel}").fetchone()[0]
        finally:
            con.close()
        landings.append({"file": path.name, "loaded_at": str(loaded), "rows": len(rows)})
        for r in rows:
            rows_total += 1
            gp = dict(zip(fields, r[2:]))
            es, why = tle.parse_pair(tle.clean_line(str(r[0]).encode()), tle.clean_line(str(r[1]).encode()))
            if es is None:
                rejected[why] += 1
                continue
            if es.NORAD_CAT_ID != int(gp["NORAD_CAT_ID"]):
                id_mismatch += 1
            if es.EPOCH != datetime.fromisoformat(str(gp["EPOCH"])):
                epoch_mismatch += 1
            for k in fields:
                if k in ("NORAD_CAT_ID", "EPOCH") or gp[k] in (None, ""):
                    continue
                d = abs(float(getattr(es, k)) - float(gp[k]))
                s = stats["from_tle_lines"][k]
                s[0], s[1], s[2] = max(s[0], d), s[1] + d, s[2] + 1
            if gp["MEAN_MOTION"] not in (None, "") and gp["ECCENTRICITY"] not in (None, ""):
                for k, v in zip(DERIVED, tle.derived_fields(float(gp["MEAN_MOTION"]), float(gp["ECCENTRICITY"]))):
                    if gp[k] in (None, ""):
                        continue
                    d = abs(v - float(gp[k]))
                    s = stats["from_gp_elements"][k]
                    s[0], s[1], s[2] = max(s[0], d), s[1] + d, s[2] + 1

    def fmt(table):
        return {k: {"n": n, "max_abs_diff": mx, "mean_abs_diff": (sm / n if n else None)}
                for k, (mx, sm, n) in table.items() if k not in ("NORAD_CAT_ID", "EPOCH")}

    return {"landings": landings, "rows": rows_total, "tle_lines_rejected": dict(rejected),
            "norad_cat_id_mismatches": id_mismatch, "epoch_mismatches": epoch_mismatch,
            "constants": {"mu_km3_s2": tle.MU_EARTH_KM3_S2, "earth_radius_km": tle.EARTH_RADIUS_KM},
            "from_tle_lines": fmt(stats["from_tle_lines"]), "from_gp_elements": fmt(stats["from_gp_elements"])}


# ---------------------------------------------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="build the store from a local copy of the archive")
    r.add_argument("--archive", type=Path, required=True, help="local copy of source_archive/spacetrack_gp_history/")
    r.add_argument("--out", type=Path, required=True, help="output folder (mirrors orbit_history/)")
    r.add_argument("--run-id", required=True, help="backfill-gp_history-YYYY-MM-DD")
    g = r.add_mutually_exclusive_group(required=True)
    g.add_argument("--in-orbit-from", type=Path, help="GP landing: a warehouse .duckdb or a raw_history GP .parquet")
    g.add_argument("--all-objects", action="store_true", help="keep objects that have come down too")
    g.add_argument("--complement-of", type=Path,
                   help="GP landing of an earlier --in-orbit-from run: keep only the objects NOT in it (widening)")
    r.add_argument("--sources", nargs="+", help="years or file names to read (default: all)")
    r.add_argument("--work-dir", type=Path, help="the run's state, kept between restarts (default: OUT/../_work_<run "
                                               "id>; removed when the run finishes)")
    r.add_argument("--keep-work", action="store_true", help="keep the work folder (units, manifests) after the run")
    r.add_argument("--reject-padded", action="store_true",
                   help="reject the archive's padded layout (68 characters, no checksum) instead of keeping it flagged")
    v = sub.add_parser("validate-derived", help="compare the derived-field formulas with GP landings")
    v.add_argument("gp", type=Path, nargs="+", help="warehouse .duckdb files or raw_history GP .parquet files")
    args = p.parse_args(argv)
    if args.command == "run":
        summary = run(args.archive, args.out, args.run_id, scope_path=args.in_orbit_from,
                      all_objects=args.all_objects, complement_path=args.complement_of, sources_wanted=args.sources, work_dir=args.work_dir,
                      accept_padded=not args.reject_padded,
                      keep_work=args.keep_work)
        print(json.dumps({k: v for k, v in summary.items() if k not in ("sources", "store_files")}, indent=2))
    else:
        print(json.dumps(validate_derived(args.gp), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
