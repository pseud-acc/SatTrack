"""Integration tests: the orbit history seed from raw GP copies (D-087 choice 4, D-095) on small fixtures built here.

Each test writes raw GP copies shaped like raw_history/raw_spacetrack/gp/<run_id>.parquet (every column as text) and,
where needed, a store file shaped like the capture's, then checks what the seed writes. Expected rows are written out.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import orbit_seed as seed_mod  # noqa: E402
from sattrack_ingest.orbit_history import KEPT_FIELDS, STORE_COLUMNS  # noqa: E402

SEED_ID = "seed-raw_history-2026-12-14"
FIELDS = [n for n, _ in KEPT_FIELDS]


def gp_row(gp_id, norad, epoch, apo="420.1"):
    row = {n: "1.5" for n in FIELDS}
    row.update({"GP_ID": str(gp_id) if gp_id is not None else "", "NORAD_CAT_ID": str(norad), "EPOCH": epoch,
                "CREATION_DATE": "2026-11-16T20:00:00", "APOAPSIS": apo, "REV_AT_EPOCH": "59705"})
    return row


def write_raw(folder: Path, run_id: str, rows: list[dict], extra_cols=("TLE_LINE1", "OBJECT_NAME")) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{run_id}.parquet"
    cols = FIELDS + list(extra_cols) + ["_run_id"]
    con = duckdb.connect()
    con.execute("create table t (" + ", ".join(f'"{c}" varchar' for c in cols) + ")")
    for r in rows:
        con.execute("insert into t values (" + ", ".join("?" for _ in cols) + ")",
                    [r.get(c, "x") if c not in ("_run_id",) else run_id for c in cols])
    con.execute(f"copy t to '{path.as_posix()}' (format parquet)")
    con.close()
    return path


def write_store(path: Path, run_id: str, gp_ids: list[int]) -> Path:
    """A capture-style store file holding the given GP_IDs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    sel = ", ".join(
        f"cast(i as bigint) as \"GP_ID\"" if n == "GP_ID" else
        f"cast(i as integer) as \"NORAD_CAT_ID\"" if n == "NORAD_CAT_ID" else
        f"cast(null as {t}) as \"{n}\"" for n, t in KEPT_FIELDS)
    con.execute(f"copy (select {sel}, '{run_id}' as _run_id, false as flag_from_gp_history, "
                f"false as flag_without_checksum from unnest({gp_ids}) as u(i)) to '{path.as_posix()}' (format parquet)")
    con.close()
    return path


def read(path: Path) -> list[tuple]:
    con = duckdb.connect()
    rows = con.execute(f"select \"GP_ID\", \"NORAD_CAT_ID\", \"EPOCH\", \"APOAPSIS\", _run_id, flag_from_gp_history, "
                       f"flag_without_checksum from read_parquet('{path.as_posix()}', hive_partitioning = false) "
                       "order by \"GP_ID\"").fetchall()
    con.close()
    return rows


def columns(path: Path) -> list[tuple[str, str]]:
    con = duckdb.connect()
    cols = con.execute(f"describe select * from read_parquet('{path.as_posix()}', hive_partitioning = false)").fetchall()
    con.close()
    return [(c[0], c[1]) for c in cols]


def test_each_gp_id_kept_once_by_the_first_run_that_saw_it(tmp_path):
    raw = tmp_path / "raw"
    write_raw(raw, "run_2026-11-16T234648Z", [gp_row(1, 25544, "2026-11-16T10:00:00"),
                                               gp_row(2, 26038, "2026-11-15T01:00:00")])
    write_raw(raw, "run_2026-12-01T031742Z", [gp_row(2, 26038, "2026-11-15T01:00:00"),
                                               gp_row(3, 25544, "2026-11-30T09:00:00", apo="421.0")])
    out = tmp_path / "orbit_history"
    report = seed_mod.seed(raw, [], out, SEED_ID, log=lambda *_: None)

    nov = out / "spacetrack_gp/year=2026/month=11/seed-raw_history-run_2026-11-16T234648Z.parquet"
    dec = out / "spacetrack_gp/year=2026/month=12/seed-raw_history-run_2026-12-01T031742Z.parquet"
    assert read(nov) == [(1, 25544, _ts("2026-11-16 10:00:00"), 420.1, "run_2026-11-16T234648Z", False, False),
                         (2, 26038, _ts("2026-11-15 01:00:00"), 420.1, "run_2026-11-16T234648Z", False, False)]
    assert read(dec) == [(3, 25544, _ts("2026-11-30 09:00:00"), 421.0, "run_2026-12-01T031742Z", False, False)]
    assert report["rows_written"] == 3 and report["already_kept"] == 1 and report["files"] == 2
    assert report["objects"] == 2
    assert json.loads((out / "_reports" / f"{SEED_ID}.json").read_text())["rows_written"] == 3


def test_schema_matches_the_capture(tmp_path):
    raw = tmp_path / "raw"
    write_raw(raw, "run_2026-11-16T234648Z", [gp_row(1, 25544, "2026-11-16T10:00:00")])
    out = tmp_path / "orbit_history"
    seed_mod.seed(raw, [], out, SEED_ID, log=lambda *_: None)
    f = next((out / "spacetrack_gp").rglob("*.parquet"))
    types = dict(KEPT_FIELDS) | {"_run_id": "VARCHAR", "flag_from_gp_history": "BOOLEAN",
                                 "flag_without_checksum": "BOOLEAN"}
    assert columns(f) == [(c, types[c]) for c in STORE_COLUMNS]


def test_runs_with_a_store_file_are_skipped_and_their_gp_ids_not_written_again(tmp_path):
    raw = tmp_path / "raw"
    write_raw(raw, "run_2026-12-12T211807Z", [gp_row(5, 25544, "2026-12-12T10:00:00"),
                                               gp_row(6, 26038, "2026-12-12T11:00:00")])
    write_raw(raw, "run_2026-12-13T211807Z", [gp_row(6, 26038, "2026-12-12T11:00:00"),
                                               gp_row(7, 25544, "2026-12-13T10:00:00")])
    existing = write_store(tmp_path / "s3copy" / "run_2026-12-13T211807Z.parquet", "run_2026-12-13T211807Z", [6, 7])
    out = tmp_path / "orbit_history"
    report = seed_mod.seed(raw, [existing], out, SEED_ID, log=lambda *_: None)
    files = sorted((out / "spacetrack_gp").rglob("*.parquet"))
    assert [f.name for f in files] == ["seed-raw_history-run_2026-12-12T211807Z.parquet"]
    assert [r[0] for r in read(files[0])] == [5]          # GP_ID 6 is in the capture's file already
    assert report["raw_copies_skipped"] == ["run_2026-12-13T211807Z.parquet"]
    assert report["raw_copies_used"] == 1


def test_rows_without_a_key_are_left_out_and_untyped_values_counted(tmp_path):
    raw = tmp_path / "raw"
    bad = gp_row(9, 25544, "2026-11-16T10:00:00", apo="not a number")
    write_raw(raw, "run_2026-11-16T234648Z", [gp_row(None, 25544, "2026-11-16T09:00:00"), bad,
                                               gp_row(9, 25544, "2026-11-16T10:00:00")])
    out = tmp_path / "orbit_history"
    report = seed_mod.seed(raw, [], out, SEED_ID, log=lambda *_: None)
    c = report["copies"][0]
    assert c["left_out_without_key"] == 1 and c["values_not_typed"] == 1
    assert c["duplicate_gp_id_within_copy"] == 1 and c["kept"] == 1


def test_never_replaces_a_file_and_refuses_a_stray_input(tmp_path):
    raw = tmp_path / "raw"
    write_raw(raw, "run_2026-11-16T234648Z", [gp_row(1, 25544, "2026-11-16T10:00:00")])
    out = tmp_path / "orbit_history"
    target = out / "spacetrack_gp/year=2026/month=11/seed-raw_history-run_2026-11-16T234648Z.parquet"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"already here")
    with pytest.raises(FileExistsError):
        seed_mod.seed(raw, [], out, SEED_ID, log=lambda *_: None)
    assert target.read_bytes() == b"already here"
    (raw / "notes.txt").write_text("x")
    with pytest.raises(ValueError, match="not a raw GP copy"):
        seed_mod.seed(raw, [], tmp_path / "other", SEED_ID, log=lambda *_: None)


def test_a_copy_holding_another_run_fails_closed(tmp_path):
    raw = tmp_path / "raw"
    p = write_raw(raw, "run_2026-11-16T234648Z", [gp_row(1, 25544, "2026-11-16T10:00:00")])
    p.rename(raw / "run_2026-11-17T000000Z.parquet")
    with pytest.raises(RuntimeError, match="expected only"):
        seed_mod.seed(raw, [], tmp_path / "out", SEED_ID, log=lambda *_: None)


def _ts(text):
    from datetime import datetime

    return datetime.fromisoformat(text)
