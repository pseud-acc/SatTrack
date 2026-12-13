"""Orbit history backfill (D-087 part (b)): Space-Track's yearly gp_history zips, read once, into the orbit history store.

Run by hand, once, by the owner; never by the scheduled pipeline and never against Space-Track. Everything is derived
from a local copy of the untouched download (S3 `source_archive/spacetrack_gp_history/`), so it can be run again from
that copy and gives the same store files.

    python scripts/backfill_gp_history.py run --archive DIR --run-id backfill-gp_history-2026-12-13 \
        --in-orbit-from GP_LANDING --out DIR [--sources 2006 2007 ...] [--work-dir DIR]

Inputs and checks, in order (any failure stops the run before a store file is written):
  1. DIR/SHA256SUMS lists every file the run will read; each file's SHA-256 must match ("fail closed").
  2. Sources: the 29 yearly files at the top of DIR (tle2004_1of8.txt.zip ... tle2025.txt.zip), in (year, part)
     order. TLEs.zip, the first combined download, is never read: every one of its 29 inner zips arrived cut short
     (D-087, Evidence). Every source is read to the end, which checks each entry's CRC; a damaged source stops the
     run (--sources picks a subset).
  3. Each element set is parsed by sattrack_ingest.tle_format: layout, line numbers, per-line checksum, matching
     catalogue numbers, every field. Rejected sets are counted by reason, never guessed at.
  4. Scope: objects in orbit today, read from a GP landing (raw_spacetrack.gp in a warehouse file, or a raw_history
     GP Parquet file), recorded in the summary by count and hash. --all-objects keeps everything.

Output, the forward capture's schema (sattrack_ingest.orbit_history, KEPT_FIELDS and STORE_COLUMNS) in a sibling folder:
    OUT/spacetrack_gp_history/year=YYYY/month=MM/<run_id>.parquet      YYYY/MM = the element set's EPOCH month
(OUT mirrors S3 orbit_history/; the forward capture writes OUT/spacetrack_gp/year=YYYY/month=MM/<run_id>.parquet by
the run's month.)
GP_ID and CREATION_DATE are NULL (TLE text has neither). PERIOD, SEMIMAJOR_AXIS, APOAPSIS and PERIAPSIS are computed
with Space-Track's FAQ formulas (tle_format.derived_fields). flag_from_gp_history = true; _run_id = the backfill id.
Grain (owner, 12-13 Dec 2026): each element set once, keyed by (NORAD_CAT_ID, EPOCH); within the archive the later set
in file order wins (sources in year/part order, then line order). Where a forward row (flag false) has the same
NORAD_CAT_ID and EPOCH, readers keep the forward row: it carries GP_ID, CREATION_DATE and Space-Track's own derived
values.

A summary (rows per epoch year, objects, rejected sets by reason, inputs and their hashes, timings, peak memory) is
written to OUT/_reports/<run_id>.json and printed. `validate-derived` compares the derived-field formulas with
Space-Track's values on GP landings.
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
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import tle_format as tle
from .orbit_history import KEPT_FIELDS, STORE_COLUMNS

SUMS_FILE = "SHA256SUMS"
RUN_ID_RE = re.compile(r"^backfill-gp_history-\d{4}-\d{2}-\d{2}$")
SOURCE_RE = re.compile(r"^tle(\d{4})(?:_(\d+)of(\d+))?\.txt\.zip$")
DUCKDB_MEMORY_LIMIT = "1GB"
DUCKDB_THREADS = 2
REPORTS_SUBDIR = "_reports"
# A sibling of the forward capture's spacetrack_gp/ (whose folders are the run's month): the backfill's folders are the
# element set's EPOCH month, written once from the archive (D-087, "Part (a) as built", and "Part (b) as built").
BACKFILL_SUBDIR = "spacetrack_gp_history"


def _duck(path: Path | None = None, *, read_only: bool = False):
    """A DuckDB connection capped for a laptop shared with other work: 1 GB, 2 threads, no progress bar."""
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


# ---------------------------------------------------------------------------------------------------- sources

@dataclass(frozen=True)
class Source:
    name: str            # e.g. tle2006.txt.zip
    year: int
    part: int            # 0 for a whole year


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
    # Sets rejected only for having no checksum column, that would otherwise parse (for the owner's decision on them)
    no_checksum_valid: int = 0
    no_checksum_valid_in_scope: int = 0
    epoch_min: str | None = None
    epoch_max: str | None = None
    seconds: float = 0.0


def parse_source_to_csv(zf: zipfile.ZipFile, csv_path: Path, stats: SourceStats, source_seq: int,
                        scope: set[int] | None, require_checksum: bool) -> None:
    """Parse every text entry (name order) of a source zip into a CSV of typed values. Reading to the end of each
    entry checks its CRC: a damaged entry raises."""
    entries = [i for i in zf.infolist() if not i.is_dir()]
    if not entries:
        raise SourceError(f"{stats.name} holds no files")
    epoch_min = epoch_max = None
    with open(csv_path, "w", newline="", encoding="ascii") as out:
        w = csv.writer(out)
        w.writerow(PARSED_FIELDS + ["_source_seq", "_line_no"])
        for entry_no, info in enumerate(sorted(entries, key=lambda i: i.filename)):
            stats.entries.append(info.filename)
            stats.text_bytes += info.file_size
            with zf.open(info) as f:
                for line_no, a, b in tle.iter_pairs(f):
                    if a is None:
                        stats.rejected[b] += 1
                        continue
                    es, why = tle.parse_pair(a, b, require_checksum=require_checksum)
                    if es is None:
                        stats.rejected[why] += 1
                        if why == tle.R_NO_CHECKSUM:
                            unchecked, _ = tle.parse_pair(a, b, require_checksum=False)
                            if unchecked is not None:
                                stats.no_checksum_valid += 1
                                if scope is None or unchecked.NORAD_CAT_ID in scope:
                                    stats.no_checksum_valid_in_scope += 1
                        continue
                    stats.element_sets += 1
                    if scope is not None and es.NORAD_CAT_ID not in scope:
                        continue
                    stats.in_scope += 1
                    if epoch_min is None or es.EPOCH < epoch_min:
                        epoch_min = es.EPOCH
                    if epoch_max is None or es.EPOCH > epoch_max:
                        epoch_max = es.EPOCH
                    row = [getattr(es, k) for k in PARSED_FIELDS]
                    row[PARSED_FIELDS.index("EPOCH")] = es.EPOCH.isoformat(sep=" ", timespec="microseconds")
                    # entry_no keeps line numbers unique across entries of one source (file order is preserved)
                    w.writerow(row + [source_seq, entry_no * 10**10 + line_no])
    stats.epoch_min = epoch_min.isoformat() if epoch_min else None
    stats.epoch_max = epoch_max.isoformat() if epoch_max else None


# ---------------------------------------------------------------------------------------------------- writing

def _connect_work(path: Path):
    con = _duck(path)
    con.execute(f"set temp_directory = '{(path.parent / 'duckdb_tmp').as_posix()}'")
    return con


def _create_staged(con) -> None:
    cols = ", ".join(f"{_q(n)} {_TYPES[n]}" for n in PARSED_FIELDS)
    con.execute(f"create table staged ({cols}, _source_seq integer, _line_no bigint)")


def _load_csv(con, csv_path: Path) -> int:
    columns = {n: _TYPES[n] for n in PARSED_FIELDS} | {"_source_seq": "INTEGER", "_line_no": "BIGINT"}
    spec = "{" + ", ".join(f"'{k}': '{v}'" for k, v in columns.items()) + "}"
    before = con.execute("select count(*) from staged").fetchone()[0]
    con.execute(f"insert into staged select * from read_csv('{csv_path.as_posix()}', header = true, "
                f"columns = {spec}, auto_detect = false, timestampformat = '%Y-%m-%d %H:%M:%S.%f')")
    return con.execute("select count(*) from staged").fetchone()[0] - before


def store_file(out: Path, year: int, month: int, run_id: str) -> Path:
    return out / BACKFILL_SUBDIR / f"year={year:04d}" / f"month={month:02d}" / f"{run_id}.parquet"


def _store_select(run_id: str) -> str:
    """The store columns in STORE_COLUMNS order, cast to the capture's types."""
    parts = []
    for name in STORE_COLUMNS:
        if name in ("GP_ID", "CREATION_DATE"):
            parts.append(f"cast(null as {_TYPES[name]}) as {_q(name)}")
        elif name == "_run_id":
            parts.append(f"cast('{run_id}' as varchar) as _run_id")
        elif name == "flag_from_gp_history":
            parts.append("true as flag_from_gp_history")
        else:
            parts.append(f"cast({_q(name)} as {_TYPES[name]}) as {_q(name)}")
    return ", ".join(parts)


def write_store(con, out: Path, run_id: str) -> list[dict]:
    """De-duplicate on (NORAD_CAT_ID, EPOCH), the last set in file order winning, and write one write-once file per
    EPOCH month. Works one EPOCH year at a time to keep memory down. Returns one entry per file."""
    years = [r[0] for r in con.execute(
        "select distinct year(\"EPOCH\") from staged order by 1").fetchall()]
    written = []
    select = _store_select(run_id)
    for year in years:
        con.execute("create or replace temp table year_rows as select * from staged "
                    f"where \"EPOCH\" >= '{year:04d}-01-01' and \"EPOCH\" < '{year + 1:04d}-01-01' "
                    "qualify row_number() over (partition by \"NORAD_CAT_ID\", \"EPOCH\" "
                    "order by _source_seq desc, _line_no desc) = 1")
        months = [r[0] for r in con.execute("select distinct month(\"EPOCH\") from year_rows order by 1").fetchall()]
        for month in months:
            path = store_file(out, year, month, run_id)
            if path.exists():
                raise FileExistsError(f"{path} exists: store files are written once, never replaced")
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            try:
                con.execute(f"copy (select {select} from year_rows where month(\"EPOCH\") = {month} "
                            f"order by \"NORAD_CAT_ID\", \"EPOCH\") to '{tmp.as_posix()}' "
                            "(format parquet, compression zstd)")
                rows, keys, objects = con.execute(
                    f"select count(*), count(distinct (\"NORAD_CAT_ID\", \"EPOCH\")), count(distinct \"NORAD_CAT_ID\") "
                    f"from read_parquet('{tmp.as_posix()}')").fetchone()
                expected = con.execute(f"select count(*) from year_rows where month(\"EPOCH\") = {month}").fetchone()[0]
                if rows != expected or keys != rows:
                    raise RuntimeError(f"{path.name} read back {rows} rows / {keys} keys, expected {expected}")
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
            written.append({"year": year, "month": month, "rows": rows, "objects": objects,
                            "bytes": path.stat().st_size, "file": path.relative_to(out).as_posix()})
        con.execute("drop table year_rows")
    return written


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

def run(archive: Path, out: Path, run_id: str, *, scope_path: Path | None, all_objects: bool,
        sources_wanted: list[str] | None = None, work_dir: Path | None = None,
        require_checksum: bool = True, log=print) -> dict:
    started = time.time()
    if not RUN_ID_RE.match(run_id):
        raise ValueError(f"run id must look like backfill-gp_history-YYYY-MM-DD, got {run_id!r}")
    if (scope_path is None) == (not all_objects):
        raise ValueError("give exactly one of --in-orbit-from and --all-objects")
    archive = archive.resolve()
    out = out.resolve()
    if (out / BACKFILL_SUBDIR).exists() and any((out / BACKFILL_SUBDIR).rglob(f"{run_id}.parquet")):
        raise FileExistsError(f"{out} already holds files of {run_id}: store files are written once")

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

    scope = None if all_objects else load_scope(scope_path)
    scope_info = ({"mode": "all objects"} if scope is None else
                  {"mode": "objects in orbit today", "from": scope_path.name, "objects": len(scope),
                   "sha256_of_sorted_ids": scope_hash(scope)})

    work = (work_dir or out.parent / f"_work_{run_id}").resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    con = _connect_work(work / "backfill.duckdb")
    per_source: list[SourceStats] = []
    try:
        _create_staged(con)
        for seq, src in enumerate(sources):
            t0 = time.time()
            stats = SourceStats(name=src.name,
                                sha256=hashes[src.name])
            log(f"[{seq + 1}/{len(sources)}] {src.name} ...")
            csv_path = work / f"{src.name}.csv"
            try:
                with zipfile.ZipFile(archive / src.name) as zf:
                    parse_source_to_csv(zf, csv_path, stats, seq, scope, require_checksum)
            except (zipfile.BadZipFile, EOFError, OSError, ValueError, zlib.error) as exc:
                raise SourceError(f"{src.name} cannot be read to the end ({type(exc).__name__}: {exc}); "
                                  "fetch it whole or leave it out with --sources") from exc
            loaded = _load_csv(con, csv_path)
            csv_path.unlink()
            if loaded != stats.in_scope:
                raise RuntimeError(f"{src.name}: staged {loaded} rows, parsed {stats.in_scope}")
            stats.seconds = round(time.time() - t0, 1)
            per_source.append(stats)
            log(f"    {stats.element_sets:,} sets, {stats.in_scope:,} in scope, rejected {dict(stats.rejected)}, "
                f"{stats.seconds}s")
        staged = con.execute("select count(*) from staged").fetchone()[0]
        log(f"writing the store ({staged:,} staged rows) ...")
        files = write_store(con, out, run_id)
    finally:
        con.close()
        shutil.rmtree(work, ignore_errors=True)   # staged CSVs and the work database, also after a failure

    by_year: dict[int, dict] = {}
    for f in files:
        y = by_year.setdefault(f["year"], {"rows": 0, "files": 0, "bytes": 0})
        y["rows"] += f["rows"]
        y["files"] += 1
        y["bytes"] += f["bytes"]
    rows_written = sum(f["rows"] for f in files)
    objects = _count_objects(out, run_id) if files else 0
    rejected = Counter()
    for s in per_source:
        rejected.update(s.rejected)
    summary = {
        "run_id": run_id,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "archive": {"folder": archive.name, "sums_file_sha256": sha256_file(sums_path), "files_verified": hashes},
        "scope": scope_info,
        "require_checksum": require_checksum,
        "derived_field_constants": {"mu_km3_s2": tle.MU_EARTH_KM3_S2, "earth_radius_km": tle.EARTH_RADIUS_KM,
                                    "source": "Space-Track documentation, FAQ on period, apogee, perigee and "
                                              "semi-major axis"},
        "sources": [{"name": s.name, "sha256": s.sha256, "entries": s.entries,
                     "text_bytes": s.text_bytes, "element_sets": s.element_sets, "in_scope": s.in_scope,
                     "rejected": dict(sorted(s.rejected.items())),
                     "no_checksum_valid": s.no_checksum_valid,
                     "no_checksum_valid_in_scope": s.no_checksum_valid_in_scope, "epoch_min": s.epoch_min,
                     "epoch_max": s.epoch_max, "seconds": s.seconds} for s in per_source],
        "element_sets_parsed": sum(s.element_sets for s in per_source),
        "element_sets_in_scope": staged,
        "duplicates_removed": staged - rows_written,
        "rows_written": rows_written,
        "objects": objects,
        "rejected_by_reason": dict(sorted(rejected.items())),
        "no_checksum_valid": sum(s.no_checksum_valid for s in per_source),
        "no_checksum_valid_in_scope": sum(s.no_checksum_valid_in_scope for s in per_source),
        "rows_by_epoch_year": {str(k): v for k, v in sorted(by_year.items())},
        "files": len(files),
        "store_bytes": sum(f["bytes"] for f in files),
        "seconds": round(time.time() - started, 1),
        "peak_memory_mb": peak_memory_mb(),
    }
    report = out / REPORTS_SUBDIR / f"{run_id}.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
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
    r.add_argument("--sources", nargs="+", help="years or file names to read (default: all)")
    r.add_argument("--work-dir", type=Path, help="scratch folder (default: beside --out; removed afterwards)")
    r.add_argument("--accept-lines-without-checksum", action="store_true",
                   help="also keep 68-character lines that have no checksum column (layout and fields still checked)")
    v = sub.add_parser("validate-derived", help="compare the derived-field formulas with GP landings")
    v.add_argument("gp", type=Path, nargs="+", help="warehouse .duckdb files or raw_history GP .parquet files")
    args = p.parse_args(argv)
    if args.command == "run":
        summary = run(args.archive, args.out, args.run_id, scope_path=args.in_orbit_from,
                      all_objects=args.all_objects, sources_wanted=args.sources, work_dir=args.work_dir,
                      require_checksum=not args.accept_lines_without_checksum)
        print(json.dumps({k: v for k, v in summary.items() if k != "sources"}, indent=2))
    else:
        print(json.dumps(validate_derived(args.gp), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
