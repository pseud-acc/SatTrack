"""Orbit history for 1 Jan to mid-Nov 2026 from SatTrack's own saved CelesTrak snapshots (D-095).

Run by hand, once; never by the scheduled pipeline, never against CelesTrak or Space-Track, never writing to S3.

The store's Space-Track history (D-087) has a gap: the yearly gp_history archive ends with 2025 and the pipeline's own
GP copies start on 16 Nov 2026 (seeded by orbit_seed.py). The old pre-dbt pipeline committed `dat/clean/satcat_tle.csv`
to this repo about 1,091 times (Apr 2022 to Nov 2026), with each object's two-line element set (columns SatCatId,
TLE1, TLE2) taken from CelesTrak (owner, 14 Dec 2026). The owner decided (14 Dec 2026, D-095) to fill the 2026 gap
from those snapshots: "Happy to mix - considering this is for analyst data rather than the tracker".

    python scripts/backfill_celestrak_snapshots.py --repo DIR --in-orbit-from GP_LANDING \
        --spacetrack-store FILE [FILE ...] --out DIR --run-id backfill-celestrak_snapshots-2026-12-14

Steps, each counted in the report:
  1. Snapshots: every commit on any ref (git log --all) since --since (default 2026-01-01, committer time) that holds
     the file, in commit-time order. A commit that deletes the file is listed as skipped.
  2. Each row's TLE1/TLE2 is parsed by sattrack_ingest.tle_format, the backfill's checked parser (layout, line
     numbers, per-line checksum, catalogue number on both lines, every field) with the padded layout rejected (it
     has no checksum; CelesTrak's lines carry one). PERIOD, SEMIMAJOR_AXIS, APOAPSIS and PERIAPSIS come from the
     same Space-Track FAQ formulas and constants as the backfill (tle_format.derived_fields). A row whose SatCatId
     differs from the lines' catalogue number, or without both lines, is rejected. Rejected rows are counted by
     reason, never repaired.
  3. Scope, as the backfill's (orbit_backfill.load_scope): objects in orbit today from a GP landing; analyst objects
     (80000-89999) left out.
  4. Window: EPOCH on or after --since, and before that object's first EPOCH in the Space-Track store files given
     (--spacetrack-store: the seed and the capture); an object with none there must be before the start of the
     earliest run among those files. So no object has a CelesTrak row once Space-Track's own sets for it begin.
  5. De-duplication: the same set appears in many snapshots. First on (NORAD_CAT_ID, EPOCH, the two lines' text),
     the earliest snapshot's commit recorded. Then on (NORAD_CAT_ID, EPOCH), the store's grain (as the backfill's):
     the same element set was sometimes saved in two texts that differ in a last digit (eccentricity, mean anomaly,
     ...: CelesTrak re-rendered it); the earliest snapshot's text is kept and the differences are counted by field,
     with the largest, in the report.

Output (OUT mirrors S3 orbit_history/; a prefix of its own, never spacetrack_gp_history/ or spacetrack_gp/):
    OUT/celestrak_snapshots/year=YYYY/month=MM/<run_id>.parquet          YYYY/MM = the element set's EPOCH month
Columns: STORE_COLUMNS (GP_ID and CREATION_DATE NULL; _run_id = the run id; flag_from_gp_history false;
flag_without_checksum false), then `source` ('celestrak_snapshot'), `snapshot_commit` (the git SHA) and
`snapshot_committed_at` (its committer time, UTC). Sorted by NORAD_CAT_ID, EPOCH. A report is written to
OUT/_reports/<run_id>.json.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import statistics
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from . import tle_format as tle
from .orbit_backfill import ANALYST_OBJECT_RANGE, OUT_OF_SCOPE_ANALYST, REPORTS_SUBDIR, SCOPE_RULE, _q, _write_json, \
    load_scope, scope_hash
from .orbit_history import KEPT_FIELDS, STORE_COLUMNS
from .orbit_seed import MEMORY_LIMIT, THREADS, duck, write_checked

SNAPSHOT_PATH = "dat/clean/satcat_tle.csv"
SUBDIR = "celestrak_snapshots"
SOURCE = "celestrak_snapshot"
RUN_ID_RE = re.compile(r"^backfill-celestrak_snapshots-\d{4}-\d{2}-\d{2}$")
STORE_RUN_RE = re.compile(r"^run_(\d{4}-\d{2}-\d{2}T\d{6}Z)$")
EXTRA_COLUMNS = [("source", "VARCHAR"), ("snapshot_commit", "VARCHAR"), ("snapshot_committed_at", "TIMESTAMP")]
COLUMNS = STORE_COLUMNS + [n for n, _ in EXTRA_COLUMNS]

R_MISSING_LINES = "missing_tle_lines"
R_SATCAT_DIFFERS = "satcatid_differs_from_line_catalogue_number"
OUT_BEFORE_WINDOW = "epoch_before_window"
OUT_AFTER_SPACETRACK = "epoch_at_or_after_spacetrack_coverage"
OUT_NOT_IN_ORBIT = "not_in_orbit_today"

_TYPES = dict(KEPT_FIELDS)
PARSED_FIELDS = [n for n, _ in KEPT_FIELDS if n not in ("GP_ID", "CREATION_DATE")]
VALUE_FIELDS = [n for n in PARSED_FIELDS if n not in ("NORAD_CAT_ID", "EPOCH")]
# One unit in the last printed digit of each line-2 element (the two-line format's columns). A later text of the same
# set that differs by more than this in any of them is a different fit, not a re-rendering.
LAST_DIGIT = {"ECCENTRICITY": 1e-7, "INCLINATION": 1e-4, "RA_OF_ASC_NODE": 1e-4, "ARG_OF_PERICENTER": 1e-4,
              "MEAN_ANOMALY": 1e-4, "MEAN_MOTION": 1e-8}


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=False)


def list_snapshots(repo: Path, since: str, path: str = SNAPSHOT_PATH) -> list[tuple[str, str]]:
    """(sha, committer time ISO) of every commit on any ref since `since` that touches `path`, oldest first."""
    r = _git(repo, "log", "--all", "--format=%H %cI", f"--since={since}", "--", path)
    if r.returncode:
        raise RuntimeError(f"git log failed: {r.stderr.decode(errors='replace').strip()}")
    commits = []
    for line in r.stdout.decode().splitlines():
        sha, when = line.split()
        commits.append((sha, datetime.fromisoformat(when).astimezone(timezone.utc).isoformat()))
    return sorted(set(commits), key=lambda c: (c[1], c[0]))


def read_snapshot(repo: Path, sha: str, path: str = SNAPSHOT_PATH) -> bytes | None:
    """The file's bytes at a commit, or None if the commit does not hold it (it deletes it)."""
    r = _git(repo, "show", f"{sha}:{path}")
    return r.stdout if r.returncode == 0 else None


def parse_rows(data: bytes):
    """Yield (element set, None, the two cleaned lines) or (None, reason, None) for each row of a snapshot CSV."""
    reader = csv.DictReader(io.StringIO(data.decode("utf-8")))
    missing = {"SatCatId", "TLE1", "TLE2"} - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"snapshot lacks columns {sorted(missing)}")
    for row in reader:
        l1, l2 = (row.get("TLE1") or "").strip(), (row.get("TLE2") or "").strip()
        if not l1 or not l2:
            yield None, R_MISSING_LINES, None
            continue
        try:
            a, b = tle.clean_line(l1.encode("ascii")), tle.clean_line(l2.encode("ascii"))
        except UnicodeEncodeError:
            yield None, tle.R_FIELD, None
            continue
        es, why = tle.parse_pair(a, b, accept_padded=False)
        if es is None:
            yield None, why, None
            continue
        try:
            satcat = int(float(row["SatCatId"]))
        except (TypeError, ValueError):
            satcat = None
        if satcat != es.NORAD_CAT_ID:
            yield None, R_SATCAT_DIFFERS, None
            continue
        yield es, None, a + b"\n" + b


def spacetrack_cutoffs(con, files: list[Path]) -> tuple[dict[int, datetime], datetime, dict]:
    """Each object's first EPOCH in the Space-Track store files, and the start of the earliest run among them."""
    if not files:
        raise ValueError("give the Space-Track store files (--spacetrack-store): the window ends where they begin")
    rel = "read_parquet([" + ", ".join(f"'{p.as_posix()}'" for p in files) + "], hive_partitioning = false)"
    firsts = {r[0]: r[1] for r in con.execute(
        f"select \"NORAD_CAT_ID\", min(\"EPOCH\") from {rel} group by 1").fetchall()}
    runs = [r[0] for r in con.execute(f"select distinct _run_id from {rel}").fetchall()]
    starts = []
    for run in runs:
        m = STORE_RUN_RE.match(run or "")
        if not m:
            raise ValueError(f"store file run id {run!r} is not run_YYYY-MM-DDTHHMMSSZ")
        starts.append(datetime.strptime(m.group(1), "%Y-%m-%dT%H%M%SZ"))
    earliest = min(starts)
    info = {"files": len(files), "objects": len(firsts), "runs": len(runs),
            "earliest_run_start_utc": earliest.isoformat(), "earliest_epoch": str(min(firsts.values()))}
    return firsts, earliest, info


def _gap_stats(hours: list[float]) -> dict:
    if not hours:
        return {"n": 0}
    return {"n": len(hours), "min_hours": round(min(hours), 2), "median_hours": round(statistics.median(hours), 2),
            "mean_hours": round(statistics.fmean(hours), 2), "max_hours": round(max(hours), 2)}


def run(repo: Path, scope_path: Path, spacetrack_store: list[Path], out: Path, run_id: str, *,
        since: str = "2026-01-01", work_dir: Path | None = None, log=print) -> dict:
    if not RUN_ID_RE.match(run_id):
        raise ValueError(f"run id must look like backfill-celestrak_snapshots-YYYY-MM-DD, got {run_id!r}")
    out = out.resolve()
    report_path = out / REPORTS_SUBDIR / f"{run_id}.json"
    if report_path.exists():
        raise FileExistsError(f"{report_path} exists: {run_id} has finished, and store files are written once")
    if (out / SUBDIR).exists() and any((out / SUBDIR).rglob(f"{run_id}.parquet")):
        raise FileExistsError(f"{out / SUBDIR} already holds files of {run_id}: store files are written once")
    window_start = datetime.fromisoformat(since)
    scope = load_scope(scope_path)
    scope_info = {"mode": "objects in orbit today", "from": scope_path.name, "objects": len(scope),
                  "sha256_of_sorted_ids": scope_hash(scope),
                  "analyst_objects_in_landing": sum(1 for i in scope if i in ANALYST_OBJECT_RANGE),
                  "rule": SCOPE_RULE}
    con = duck()
    work = (work_dir or out.parent / f"_work_{run_id}").resolve()
    try:
        firsts, earliest_run, store_info = spacetrack_cutoffs(con, spacetrack_store)
        commits = list_snapshots(repo, since)
        if not commits:
            raise RuntimeError(f"no commits of {SNAPSHOT_PATH} since {since}")

        rejected, out_of_scope = Counter(), Counter()
        kept: dict[tuple, tuple] = {}            # (norad, epoch, text) -> (element set, snapshot index)
        snapshots, parsed, in_scope = [], 0, 0
        for sha, when in commits:
            data = read_snapshot(repo, sha)
            if data is None:
                snapshots.append({"commit": sha, "committed_at": when, "skipped": "the commit deletes the file"})
                continue
            idx = len([s for s in snapshots if "skipped" not in s])
            s_rows = s_parsed = s_in = 0
            s_rej = Counter()
            for es, why, text in parse_rows(data):
                s_rows += 1
                if es is None:
                    s_rej[why] += 1
                    continue
                s_parsed += 1
                n = es.NORAD_CAT_ID
                if n in ANALYST_OBJECT_RANGE:
                    out_of_scope[OUT_OF_SCOPE_ANALYST] += 1
                    continue
                if n not in scope:
                    out_of_scope[OUT_NOT_IN_ORBIT] += 1
                    continue
                if es.EPOCH < window_start:
                    out_of_scope[OUT_BEFORE_WINDOW] += 1
                    continue
                if es.EPOCH >= firsts.get(n, earliest_run):
                    out_of_scope[OUT_AFTER_SPACETRACK] += 1
                    continue
                s_in += 1
                kept.setdefault((n, es.EPOCH, text), (es, idx))
            rejected.update(s_rej)
            parsed += s_parsed
            in_scope += s_in
            snapshots.append({"commit": sha, "committed_at": when, "rows": s_rows, "element_sets_parsed": s_parsed,
                              "rejected": dict(sorted(s_rej.items())), "in_scope_in_window": s_in})
        used = [s for s in snapshots if "skipped" not in s]
        log(f"{len(used)} snapshots, {parsed:,} sets parsed, {in_scope:,} in scope and window, "
            f"{len(kept):,} after de-duplicating on the lines")

        # The same element set (object and epoch) in two texts: keep the earliest snapshot's, and measure how the
        # later texts differ (CelesTrak re-rendered some sets with a different last digit; D-095, Evidence).
        by_values: dict[tuple, tuple] = {}
        field_diffs: dict[str, list] = {k: [0, 0.0] for k in VALUE_FIELDS}
        identical_values = beyond_last_digit = 0
        for (n, epoch, _text), (es, idx) in sorted(kept.items(), key=lambda kv: (kv[1][1], kv[0][0], kv[0][1],
                                                                                   kv[0][2])):
            first = by_values.get((n, epoch))
            if first is None:
                by_values[(n, epoch)] = (es, idx)
                continue
            differs = False
            for k in VALUE_FIELDS:
                a, b = getattr(first[0], k), getattr(es, k)
                if a != b:
                    differs = True
                    d = field_diffs[k]
                    d[0] += 1
                    if a is not None and b is not None:
                        d[1] = max(d[1], abs(float(a) - float(b)))
            identical_values += not differs
            beyond_last_digit += any(abs(getattr(first[0], k) - getattr(es, k)) > 1.5 * u for k, u in LAST_DIGIT.items())
        same_epoch_other_text = len(kept) - len(by_values)
        kept.clear()

        if work.exists():
            shutil.rmtree(work)
        work.mkdir(parents=True)
        csv_path = work / "rows.csv"
        with open(csv_path, "w", newline="", encoding="ascii") as f:
            w = csv.writer(f)
            w.writerow(PARSED_FIELDS + ["snapshot_commit", "snapshot_committed_at"])
            for es, idx in by_values.values():
                row = [getattr(es, k) for k in PARSED_FIELDS]
                row[PARSED_FIELDS.index("EPOCH")] = es.EPOCH.isoformat(sep=" ", timespec="microseconds")
                row[PARSED_FIELDS.index("REV_AT_EPOCH")] = es.REV_AT_EPOCH
                when = datetime.fromisoformat(used[idx]["committed_at"]).replace(tzinfo=None)
                w.writerow(row + [used[idx]["commit"], when.isoformat(sep=" ")])
        rows_total = len(by_values)
        by_values.clear()
        columns = {n: _TYPES[n] for n in PARSED_FIELDS} | {"snapshot_commit": "VARCHAR",
                                                           "snapshot_committed_at": "TIMESTAMP"}
        spec = "{" + ", ".join(f"'{k}': '{v}'" for k, v in columns.items()) + "}"
        con.execute(f"create temp table staged as select * from read_csv('{csv_path.as_posix()}', header = true, "
                    f"columns = {spec}, auto_detect = false)")
        if con.execute("select count(*) from staged").fetchone()[0] != rows_total:
            raise RuntimeError("staged rows differ from the rows parsed")

        select = []
        for name in COLUMNS:
            if name in ("GP_ID", "CREATION_DATE"):
                select.append(f"cast(null as {_TYPES[name]}) as {_q(name)}")
            elif name == "_run_id":
                select.append(f"cast('{run_id}' as varchar) as _run_id")
            elif name in ("flag_from_gp_history", "flag_without_checksum"):
                select.append(f"false as {name}")
            elif name == "source":
                select.append(f"cast('{SOURCE}' as varchar) as source")
            elif name in ("snapshot_commit", "snapshot_committed_at"):
                select.append(name)
            else:
                select.append(f"cast({_q(name)} as {_TYPES[name]}) as {_q(name)}")
        select_sql = ", ".join(select)
        unique_key = "(\"NORAD_CAT_ID\", \"EPOCH\")"
        months = con.execute("select distinct year(\"EPOCH\"), month(\"EPOCH\") from staged order by 1, 2").fetchall()
        files = []
        for y, m in months:
            path = out / SUBDIR / f"year={y:04d}" / f"month={m:02d}" / f"{run_id}.parquet"
            path.parent.mkdir(parents=True, exist_ok=True)
            where = f"year(\"EPOCH\") = {y} and month(\"EPOCH\") = {m}"
            expected = con.execute(f"select count(*) from staged where {where}").fetchone()[0]
            info = write_checked(con, f"select {select_sql} from staged where {where} "
                                      "order by \"NORAD_CAT_ID\", \"EPOCH\", snapshot_committed_at", path, expected,
                                 unique_key)
            files.append({"file": path.relative_to(out).as_posix(), "year": y, "month": m} | info)

        objects = con.execute("select count(distinct \"NORAD_CAT_ID\") from staged").fetchone()[0]
        objects_by_month = {f"{y:04d}-{m:02d}": c for y, m, c in con.execute(
            "select year(\"EPOCH\"), month(\"EPOCH\"), count(distinct \"NORAD_CAT_ID\") from staged "
            "group by 1, 2 order by 1, 2").fetchall()}
        # Each object's spacing between consecutive kept epochs, by the month of the later epoch.
        spacing = {}
        for band, cond in (("jan_mar", "month(\"EPOCH\") <= 3"), ("apr_nov", "month(\"EPOCH\") >= 4"), ("all", "true")):
            r = con.execute(
                "with g as (select \"NORAD_CAT_ID\" n, \"EPOCH\", epoch(\"EPOCH\" - lag(\"EPOCH\") over "
                "(partition by \"NORAD_CAT_ID\" order by \"EPOCH\")) / 3600.0 h from staged), "
                f"o as (select n, median(h) mh from g where h is not null and {cond} group by n) "
                "select count(*), quantile_cont(mh, 0.25), median(mh), quantile_cont(mh, 0.75) from o").fetchone()
            spacing[band] = {"objects": r[0], "p25_hours": _r(r[1]), "median_hours": _r(r[2]), "p75_hours": _r(r[3])}
        rows_by_month = {f"{f['year']:04d}-{f['month']:02d}": f["rows"] for f in files}
        epoch_lo, epoch_hi = con.execute("select min(\"EPOCH\"), max(\"EPOCH\") from staged").fetchone()
    finally:
        con.close()
        shutil.rmtree(work, ignore_errors=True)

    times = [datetime.fromisoformat(s["committed_at"]) for s in used]
    gaps = [(b - a).total_seconds() / 3600 for a, b in zip(times, times[1:])]
    gaps_by_band = {"jan_mar": [g for g, t in zip(gaps, times[1:]) if t.month <= 3],
                    "apr_nov": [g for g, t in zip(gaps, times[1:]) if t.month >= 4]}
    per_month = Counter(t.strftime("%Y-%m") for t in times)
    in_scope_objects = len([i for i in scope if i not in ANALYST_OBJECT_RANGE])
    report = {
        "run_id": run_id,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {"repo_file": SNAPSHOT_PATH, "publisher": "CelesTrak (Dr T.S. Kelso), as saved by SatTrack's "
                   "pre-dbt pipeline", "commits_since": since, "commits_found": len(commits),
                   "snapshots_used": len(used), "first_snapshot": used[0]["committed_at"] if used else None,
                   "last_snapshot": used[-1]["committed_at"] if used else None,
                   "snapshots_per_month": dict(sorted(per_month.items()))},
        "snapshot_spacing": {"all": _gap_stats(gaps), **{k: _gap_stats(v) for k, v in gaps_by_band.items()}},
        "scope": scope_info,
        "window": {"from": window_start.isoformat(), "to": "each object's first EPOCH in the Space-Track store "
                   "files; objects without one: the earliest run's start", "spacetrack_store": store_info},
        "parser": {"module": "sattrack_ingest.tle_format.parse_pair", "accept_padded": False,
                   "derived_field_constants": {"mu_km3_s2": tle.MU_EARTH_KM3_S2,
                                               "earth_radius_km": tle.EARTH_RADIUS_KM}},
        "rows_read": sum(s["rows"] for s in used),
        "element_sets_parsed": parsed,
        "rejected_by_reason": dict(sorted(rejected.items())),
        "out_of_scope_by_reason": dict(sorted(out_of_scope.items())),
        "element_sets_in_scope_and_window": in_scope,
        "duplicates_removed_same_lines": in_scope - rows_total - same_epoch_other_text,
        "duplicates_removed_same_epoch_other_text": same_epoch_other_text,
        "same_epoch_other_text_identical_values": identical_values,
        "same_epoch_other_text_beyond_last_digit": beyond_last_digit,
        "same_epoch_other_text_field_differences": {k: {"later_texts_differing": n, "max_abs_diff": d}
                                                    for k, (n, d) in field_diffs.items()},
        "rows_written": rows_total,
        "epoch_min": str(epoch_lo), "epoch_max": str(epoch_hi),
        "objects": objects,
        "objects_in_scope_excluding_analyst": in_scope_objects,
        "objects_coverage_share": round(objects / in_scope_objects, 4) if in_scope_objects else None,
        "objects_by_month": objects_by_month,
        "per_object_epoch_spacing": spacing,
        "rows_by_month": rows_by_month,
        "files": len(files),
        "store_files": files,
        "store_bytes": sum(f["bytes"] for f in files),
        "snapshots": snapshots,
        "duckdb": {"memory_limit": MEMORY_LIMIT, "threads": THREADS},
    }
    if rows_total != sum(f["rows"] for f in files):
        raise RuntimeError("row counts do not add up")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(report_path, report)
    return report


def _r(x):
    return None if x is None else round(float(x), 2)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--repo", type=Path, required=True, help="a clone of the SatTrack repo with full history")
    p.add_argument("--in-orbit-from", type=Path, required=True,
                   help="GP landing for the scope: a warehouse .duckdb or a raw_history GP .parquet")
    p.add_argument("--spacetrack-store", type=Path, nargs="+", required=True,
                   help="the Space-Track store files whose coverage ends the window (seed and capture)")
    p.add_argument("--out", type=Path, required=True, help="store folder (mirrors orbit_history/)")
    p.add_argument("--run-id", required=True, help="backfill-celestrak_snapshots-YYYY-MM-DD")
    p.add_argument("--since", default="2026-01-01", help="first commit date and first EPOCH kept (default 2026-01-01)")
    p.add_argument("--work-dir", type=Path, help="scratch folder (default OUT/../_work_<run id>; removed afterwards)")
    args = p.parse_args(argv)
    report = run(args.repo, args.in_orbit_from, args.spacetrack_store, args.out, args.run_id, since=args.since,
                 work_dir=args.work_dir)
    print(json.dumps({k: v for k, v in report.items() if k not in ("snapshots", "store_files")}, indent=2))
    return 0
