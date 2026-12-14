"""Integration tests: the 2026 orbit history fill from saved CelesTrak snapshots (D-095), on a small git repo built here.

Each test commits a few versions of dat/clean/satcat_tle.csv (fixture element sets written here, checksums computed
here) with set committer dates, writes a scope landing and a Space-Track store file, runs the fill and checks the
files. No network; expected values are written out or computed here from Space-Track's FAQ formulas.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import celestrak_snapshots as cs  # noqa: E402
from sattrack_ingest.orbit_history import KEPT_FIELDS, STORE_COLUMNS  # noqa: E402

RUN_ID = "backfill-celestrak_snapshots-2026-12-14"
HEADER = "SatCatId,ObjectName,TLE1,TLE2,MeanMotion"


def _checksum(body: str) -> str:
    return str(sum(int(c) if c.isdigit() else (1 if c == "-" else 0) for c in body[:68]) % 10)


def tle(catnum: int, epoch: str, mean_anomaly: str = "289.6212", elset: str = "999", bad_sum: bool = False):
    l1 = f"1 {catnum:05d}U 98067A   {epoch}  .00005227  00000-0  10075-3 0  {elset}"
    l2 = f"2 {catnum:05d}  51.6311 212.4074 0007387  70.5574 {mean_anomaly} 15.4963313559705"
    assert len(l1) == 68 and len(l2) == 68
    s1 = _checksum(l1)
    if bad_sum:
        s1 = str((int(s1) + 1) % 10)
    return l1 + s1, l2 + _checksum(l2)


def csv_text(rows: list[tuple]) -> str:
    """rows: (SatCatId, (TLE1, TLE2)) or (SatCatId, None) for an object without lines."""
    out = [HEADER]
    for satcat, lines in rows:
        l1, l2 = lines or ("", "")
        out.append(f"{satcat},OBJ,{l1},{l2},15.49")
    return "\n".join(out) + "\n"


def _git(repo: Path, *args, when: str | None = None):
    env = os.environ | {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    if when:
        env |= {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


def make_repo(tmp_path: Path, snapshots: list[tuple[str, str | None]]) -> Path:
    """snapshots: (ISO committer time, CSV text, or None to delete the file), committed in order."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    path = repo / "dat" / "clean" / "satcat_tle.csv"
    path.parent.mkdir(parents=True)
    for when, text in snapshots:
        if text is None:
            _git(repo, "rm", "-q", "dat/clean/satcat_tle.csv")
        else:
            path.write_text(text, encoding="utf-8")
            _git(repo, "add", "dat/clean/satcat_tle.csv")
        _git(repo, "commit", "-q", "-m", f"snapshot {when}", when=when)
    return repo


def make_scope(tmp_path: Path, ids: list[int]) -> Path:
    path = tmp_path / "scope.parquet"
    con = duckdb.connect()
    con.execute(f"copy (select cast(i as varchar) as \"NORAD_CAT_ID\", cast(null as varchar) as \"DECAY_DATE\" "
                f"from unnest({ids}) as u(i)) to '{path.as_posix()}' (format parquet)")
    con.close()
    return path


def make_store(tmp_path: Path, rows: list[tuple[int, str]], run_id: str = "run_2026-11-16T234648Z") -> Path:
    """A Space-Track store file with (NORAD_CAT_ID, EPOCH) rows."""
    path = tmp_path / "st" / f"seed-raw_history-{run_id}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    values = ", ".join(f"({n}, timestamp '{e}')" for n, e in rows)
    sel = ", ".join(f"cast(n as integer) as \"NORAD_CAT_ID\"" if c == "NORAD_CAT_ID" else
                    f"e as \"EPOCH\"" if c == "EPOCH" else f"cast(null as {t}) as \"{c}\"" for c, t in KEPT_FIELDS)
    con.execute(f"copy (select {sel}, '{run_id}' as _run_id, false as flag_from_gp_history, false as "
                f"flag_without_checksum from (values {values}) as v(n, e)) to '{path.as_posix()}' (format parquet)")
    con.close()
    return path


def read_all(out: Path) -> list[dict]:
    con = duckdb.connect()
    cur = con.execute(f"select * from read_parquet('{(out / 'celestrak_snapshots').as_posix()}/**/*.parquet', "
                      "hive_partitioning = false) order by \"NORAD_CAT_ID\", \"EPOCH\", snapshot_committed_at")
    names = [d[0] for d in cur.description]
    rows = [dict(zip(names, r)) for r in cur.fetchall()]
    con.close()
    return rows


def quiet(*_):
    pass


def test_sets_kept_once_with_the_earliest_snapshot_and_the_store_schema(tmp_path):
    iss_a = tle(25544, "26010.50000000")
    iss_b = tle(25544, "26040.25000000", mean_anomaly="100.0000")
    geo = tle(26038, "26045.00000000")
    repo = make_repo(tmp_path, [
        ("2026-01-11T00:00:00Z", csv_text([(25544, iss_a), (26038, None)])),
        ("2026-01-20T00:00:00Z", csv_text([(25544, iss_a)])),
        ("2026-02-15T12:00:00Z", csv_text([(25544, iss_b), (26038, geo)])),
    ])
    out = tmp_path / "orbit_history"
    report = cs.run(repo, make_scope(tmp_path, [25544, 26038]), [make_store(tmp_path, [(25544, "2026-11-20")])],
                    out, RUN_ID, log=quiet)
    rows = read_all(out)
    shas = [s["commit"] for s in report["snapshots"]]
    assert [(r["NORAD_CAT_ID"], r["EPOCH"], r["snapshot_commit"]) for r in rows] == [
        (25544, datetime(2026, 1, 10, 12), shas[0]),
        (25544, datetime(2026, 2, 9, 6), shas[2]),
        (26038, datetime(2026, 2, 14), shas[2]),
    ]
    assert rows[0]["snapshot_committed_at"] == datetime(2026, 1, 11)
    assert all(r["source"] == "celestrak_snapshot" and r["GP_ID"] is None and r["CREATION_DATE"] is None
               and r["_run_id"] == RUN_ID and r["flag_from_gp_history"] is False
               and r["flag_without_checksum"] is False for r in rows)
    assert rows[0]["REV_AT_EPOCH"] == 59705 and rows[0]["MEAN_MOTION"] == 15.49633135
    # Derived fields from Space-Track's FAQ formulas, computed here.
    n, e = 15.49633135, 0.0007387
    a = (398600.4418 / (n * 2 * math.pi / 86400) ** 2) ** (1 / 3)
    assert rows[0]["SEMIMAJOR_AXIS"] == pytest.approx(a, abs=1e-9)
    assert rows[0]["APOAPSIS"] == pytest.approx(a * (1 + e) - 6378.135, abs=1e-9)
    assert rows[0]["PERIAPSIS"] == pytest.approx(a * (1 - e) - 6378.135, abs=1e-9)
    assert rows[0]["PERIOD"] == pytest.approx(1440 / n, abs=1e-12)
    files = sorted(p.relative_to(out).as_posix() for p in (out / "celestrak_snapshots").rglob("*.parquet"))
    assert files == [f"celestrak_snapshots/year=2026/month=01/{RUN_ID}.parquet",
                     f"celestrak_snapshots/year=2026/month=02/{RUN_ID}.parquet"]
    con = duckdb.connect()
    cols = con.execute(f"describe select * from read_parquet('{(out / files[0]).as_posix()}', hive_partitioning = false)").fetchall()
    con.close()
    types = dict(KEPT_FIELDS) | {"_run_id": "VARCHAR", "flag_from_gp_history": "BOOLEAN",
                                 "flag_without_checksum": "BOOLEAN", "source": "VARCHAR", "snapshot_commit": "VARCHAR",
                                 "snapshot_committed_at": "TIMESTAMP"}
    assert [(c[0], c[1]) for c in cols] == [(c, types[c]) for c in STORE_COLUMNS + [
        "source", "snapshot_commit", "snapshot_committed_at"]]
    assert report["rows_written"] == 3 and report["duplicates_removed_same_lines"] == 1
    assert report["rejected_by_reason"] == {"missing_tle_lines": 1}
    assert report["rows_by_month"] == {"2026-01": 1, "2026-02": 2}
    assert report["objects"] == 2 and report["objects_coverage_share"] == 1.0
    assert report["snapshot_spacing"]["all"]["n"] == 2
    saved = json.loads((out / "_reports" / f"{RUN_ID}.json").read_text())
    assert saved["store_files"][0]["sha256"] and saved["store_bytes"] > 0
    assert not (tmp_path / f"_work_{RUN_ID}").exists()


def test_rejects_scope_and_window(tmp_path):
    repo = make_repo(tmp_path, [("2026-03-01T00:00:00Z", csv_text([
        (25544, tle(25544, "26050.00000000", bad_sum=True)),       # checksum
        (99999, tle(25544, "26050.00000000")),                     # SatCatId differs from the lines
        (85001, tle(85001, "26050.00000000")),                     # analyst object
        (40000, tle(40000, "26050.00000000")),                     # not in orbit today
        (26038, tle(26038, "25360.00000000")),                     # epoch in 2025
        (25544, tle(25544, "26055.00000000")),                     # after the object's first Space-Track epoch
        (43013, tle(43013, "26055.00000000")),                     # kept: no Space-Track rows, before earliest run
        (26038, tle(26038, "26050.00000000")),                     # kept
    ]))])
    out = tmp_path / "orbit_history"
    store = make_store(tmp_path, [(25544, "2026-02-20 00:00:00"), (26038, "2026-11-20")])
    report = cs.run(repo, make_scope(tmp_path, [25544, 26038, 43013, 85001]), [store], out, RUN_ID, log=quiet)
    assert report["rejected_by_reason"] == {"checksum_mismatch": 1, "satcatid_differs_from_line_catalogue_number": 1}
    assert report["out_of_scope_by_reason"] == {"epoch_at_or_after_spacetrack_coverage": 1,
                                                "epoch_before_window": 1, "not_in_orbit_today": 1,
                                                "out_of_scope_analyst_object": 1}
    assert sorted(r["NORAD_CAT_ID"] for r in read_all(out)) == [26038, 43013]
    assert report["objects_in_scope_excluding_analyst"] == 3


def test_objects_without_spacetrack_rows_end_at_the_earliest_run(tmp_path):
    repo = make_repo(tmp_path, [("2026-11-18T00:00:00Z", csv_text([
        (43013, tle(43013, "26320.00000000")),       # 16 Nov 00:00, before the run of 16 Nov 23:46:48
        (43014, tle(43014, "26320.99999000")),       # 16 Nov 23:59, after it
    ]))])
    out = tmp_path / "orbit_history"
    store = make_store(tmp_path, [(25544, "2026-11-10")])
    cs.run(repo, make_scope(tmp_path, [43013, 43014]), [store], out, RUN_ID, log=quiet)
    assert [r["NORAD_CAT_ID"] for r in read_all(out)] == [43013]


def test_same_epoch_in_different_text_kept_once_and_deleted_snapshot_skipped(tmp_path):
    repo = make_repo(tmp_path, [
        ("2026-01-05T00:00:00Z", csv_text([(25544, tle(25544, "26004.00000000", elset="999"))])),
        ("2026-01-06T00:00:00Z", csv_text([(25544, tle(25544, "26004.00000000", elset="998"))])),
        ("2026-01-06T12:00:00Z", csv_text([(25544, tle(25544, "26004.00000000", mean_anomaly="289.6213"))])),
        ("2026-01-07T00:00:00Z", None),
    ])
    out = tmp_path / "orbit_history"
    report = cs.run(repo, make_scope(tmp_path, [25544]), [make_store(tmp_path, [(25544, "2026-11-20")])], out,
                    RUN_ID, log=quiet)
    rows = read_all(out)
    assert len(rows) == 1 and rows[0]["snapshot_commit"] == report["snapshots"][0]["commit"]
    assert rows[0]["MEAN_ANOMALY"] == 289.6212
    assert report["duplicates_removed_same_epoch_other_text"] == 2
    assert report["same_epoch_other_text_identical_values"] == 1     # only the element set number differed
    diffs = report["same_epoch_other_text_field_differences"]
    assert diffs["MEAN_ANOMALY"]["later_texts_differing"] == 1
    assert diffs["MEAN_ANOMALY"]["max_abs_diff"] == pytest.approx(0.0001)
    assert diffs["ECCENTRICITY"]["later_texts_differing"] == 0
    assert report["same_epoch_other_text_beyond_last_digit"] == 0
    assert report["snapshots"][3]["skipped"] == "the commit deletes the file"
    assert report["source"]["snapshots_used"] == 3


def test_written_once(tmp_path):
    repo = make_repo(tmp_path, [("2026-01-05T00:00:00Z", csv_text([(25544, tle(25544, "26004.00000000"))]))])
    out = tmp_path / "orbit_history"
    args = (repo, make_scope(tmp_path, [25544]), [make_store(tmp_path, [(25544, "2026-11-20")])], out, RUN_ID)
    cs.run(*args, log=quiet)
    with pytest.raises(FileExistsError):
        cs.run(*args, log=quiet)
    (out / "_reports" / f"{RUN_ID}.json").unlink()
    with pytest.raises(FileExistsError, match="already holds files"):
        cs.run(*args, log=quiet)
