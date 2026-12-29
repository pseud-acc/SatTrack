"""Orbit history forward capture (D-087 part (a)): sattrack_ingest.orbit_history.keep_new_element_sets.

No network: each test lands a small GP table by hand (every value text, as raw_writer lands it) in an in-memory
DuckDB and runs the capture against a store folder under tmp_path. What is checked:
  * each element set is kept once, by GP_ID: a second run over the same landing keeps nothing and writes no file;
    a new landing keeps only the GP_IDs not kept before;
  * the file: one per run at spacetrack_gp/year=YYYY/month=MM/<run_id>.parquet, the 18 fields D-087 keeps plus
    _run_id, flag_from_gp_history and flag_without_checksum (both false here), typed; values equal Python's own parse of the landed text;
  * write-once: an existing file is never replaced; a failed write leaves no file and the seen list unchanged, so
    the next run keeps the same sets; a failure after the file is written leaves duplicates, never a gap;
  * rows without a key are left out and values that don't type are counted: both make the stage warn;
  * the store files are the only copy of the kept rows: no other warehouse table is written (the 2-day table
    raw_orbit_history.spacetrack_gp was removed with the 90-day mart; owner, 14 Dec 2026), and "not kept before"
    comes from the seen-GP_ID list alone, also across runs;
  * the run log line.
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import orbit_history, runlog  # noqa: E402
from sattrack_ingest.config import RunContext  # noqa: E402

RUN1 = RunContext("run_2026-12-13T031700Z", "2026-12-13T03:17:00+00:00")
RUN2 = RunContext("run_2026-12-13T091700Z", "2026-12-13T09:17:00+00:00")
RUN3 = RunContext("run_2026-12-16T031700Z", "2026-12-16T03:17:00+00:00")

# Every column of a GP row the capture reads, plus two it must ignore. Values are Space-Track's text.
ISS = {"NORAD_CAT_ID": "25544", "GP_ID": "357614374", "EPOCH": "2026-11-09T11:10:18.123456",
       "CREATION_DATE": "2026-11-09T19:03:34", "APOAPSIS": "424.217", "PERIAPSIS": "414.811",
       "SEMIMAJOR_AXIS": "6797.649", "PERIOD": "92.957", "MEAN_MOTION": "15.49099999",
       "ECCENTRICITY": "0.00069190", "INCLINATION": "51.6312", "RA_OF_ASC_NODE": "210.1234",
       "ARG_OF_PERICENTER": "45.6789", "MEAN_ANOMALY": "314.3211", "BSTAR": "0.00012345000000",
       "MEAN_MOTION_DOT": "0.00006789", "MEAN_MOTION_DDOT": "0.0000000000000", "REV_AT_EPOCH": "48123",
       "OBJECT_NAME": "ISS (ZARYA)", "ELEMENT_SET_NO": "999"}
VANGUARD = dict(ISS, NORAD_CAT_ID="5", GP_ID="357600001", EPOCH="2026-11-08T01:02:03", APOAPSIS="3828.0",
                PERIAPSIS="650.1", REV_AT_EPOCH="7")
EXPECTED_COLUMNS = [
    ("NORAD_CAT_ID", "INTEGER"), ("GP_ID", "BIGINT"), ("EPOCH", "TIMESTAMP"), ("CREATION_DATE", "TIMESTAMP"),
    ("APOAPSIS", "DOUBLE"), ("PERIAPSIS", "DOUBLE"), ("SEMIMAJOR_AXIS", "DOUBLE"), ("PERIOD", "DOUBLE"),
    ("MEAN_MOTION", "DOUBLE"), ("ECCENTRICITY", "DOUBLE"), ("INCLINATION", "DOUBLE"), ("RA_OF_ASC_NODE", "DOUBLE"),
    ("ARG_OF_PERICENTER", "DOUBLE"), ("MEAN_ANOMALY", "DOUBLE"), ("BSTAR", "DOUBLE"), ("MEAN_MOTION_DOT", "DOUBLE"),
    ("MEAN_MOTION_DDOT", "DOUBLE"), ("REV_AT_EPOCH", "INTEGER"), ("_run_id", "VARCHAR"),
    ("flag_from_gp_history", "BOOLEAN"), ("flag_without_checksum", "BOOLEAN"),
]


def land(con, ctx: RunContext, rows: list[dict]) -> None:
    """Replace raw_spacetrack.gp as raw_writer does: every column VARCHAR, plus the run's metadata."""
    cols = list(ISS) + ["_loaded_at", "_run_id"]
    con.execute("create schema if not exists raw_spacetrack")
    con.execute("create or replace table raw_spacetrack.gp (" + ", ".join(f'"{c}" varchar' for c in cols) + ")")
    for r in rows:
        con.execute(f"insert into raw_spacetrack.gp values ({', '.join('?' * len(cols))})",
                    [r.get(c) for c in list(ISS)] + [ctx.loaded_at, ctx.run_id])


def files(store: Path) -> list[str]:
    return sorted(p.relative_to(store).as_posix() for p in store.rglob("*") if p.is_file())


def seen(con) -> set[int]:
    return {r[0] for r in con.execute("select gp_id from ingest_state.orbit_history_seen_gp_id").fetchall()}


def tables(con) -> set[str]:
    return {f"{s}.{n}" for s, n in con.execute("select schema_name, table_name from duckdb_tables()").fetchall()}


def store_gp_ids(store: Path) -> list[int]:
    glob = (store / "spacetrack_gp").as_posix() + "/**/*.parquet"
    return [r[0] for r in duckdb.sql(f"select \"GP_ID\" from read_parquet('{glob}') order by 1").fetchall()]


@pytest.fixture
def con():
    c = duckdb.connect()
    yield c
    c.close()


def test_first_run_keeps_every_element_set_once_in_one_typed_file(con, tmp_path):
    land(con, RUN1, [ISS, VANGUARD])
    out = orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)
    assert out == {"landing_rows": 2, "kept": 2,
                   "file": "spacetrack_gp/year=2026/month=12/run_2026-12-13T031700Z.parquet"}
    assert files(tmp_path) == ["spacetrack_gp/year=2026/month=12/run_2026-12-13T031700Z.parquet"]
    path = (tmp_path / out["file"]).as_posix()
    # the file's own columns (a reader with hive partitioning on also gets year and month from the folders)
    described = con.execute(f"describe select * from read_parquet('{path}', hive_partitioning = false)").fetchall()
    assert [(r[0], r[1]) for r in described] == EXPECTED_COLUMNS
    row = con.execute(f"select * from read_parquet('{path}', hive_partitioning = false) where \"GP_ID\" = 357614374").fetchone()
    got = dict(zip([c for c, _ in EXPECTED_COLUMNS], row))
    # expected values: Python's own parse of the landed text
    assert got["NORAD_CAT_ID"] == 25544 and got["GP_ID"] == 357614374 and got["REV_AT_EPOCH"] == 48123
    assert got["EPOCH"] == datetime.fromisoformat(ISS["EPOCH"])
    assert got["CREATION_DATE"] == datetime.fromisoformat(ISS["CREATION_DATE"])
    for name in ("APOAPSIS", "PERIAPSIS", "SEMIMAJOR_AXIS", "PERIOD", "MEAN_MOTION", "ECCENTRICITY", "INCLINATION",
                 "RA_OF_ASC_NODE", "ARG_OF_PERICENTER", "MEAN_ANOMALY", "BSTAR", "MEAN_MOTION_DOT", "MEAN_MOTION_DDOT"):
        assert got[name] == float(ISS[name]), name
    assert got["_run_id"] == RUN1.run_id and got["flag_from_gp_history"] is False
    assert got["flag_without_checksum"] is False
    # sorted by object, then epoch: Vanguard 1 (5) before the ISS (25544)
    order = con.execute(f"select \"NORAD_CAT_ID\" from read_parquet('{path}')").fetchall()
    assert [r[0] for r in order] == [5, 25544]
    assert seen(con) == {357614374, 357600001}


def test_the_same_landing_again_keeps_nothing_and_writes_no_file(con, tmp_path):
    land(con, RUN1, [ISS, VANGUARD])
    orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)
    out = orbit_history.keep_new_element_sets(con, RUN2, store_dir=tmp_path)
    assert out == {"landing_rows": 2, "kept": 0}
    assert len(files(tmp_path)) == 1


def test_a_new_landing_keeps_only_the_new_gp_ids(con, tmp_path):
    land(con, RUN1, [ISS, VANGUARD])
    orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)
    iss_next = dict(ISS, GP_ID="357699999", EPOCH="2026-11-09T17:10:18")
    # a re-issued set: same epoch, new GP_ID (D-087 saw 118 of these between two landings): kept too
    vanguard_reissued = dict(VANGUARD, GP_ID="357600002")
    land(con, RUN2, [iss_next, vanguard_reissued])
    out = orbit_history.keep_new_element_sets(con, RUN2, store_dir=tmp_path)
    assert out["kept"] == 2
    path = (tmp_path / out["file"]).as_posix()
    assert sorted(r[0] for r in con.execute(f"select \"GP_ID\" from read_parquet('{path}')").fetchall()) == \
        [357600002, 357699999]
    assert seen(con) == {357699999, 357600002}   # the latest landing, safely stored


def test_a_gp_id_repeated_within_one_landing_is_kept_once(con, tmp_path):
    land(con, RUN1, [ISS, dict(ISS)])
    assert orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)["kept"] == 1


def test_an_existing_file_is_never_replaced(con, tmp_path):
    land(con, RUN1, [ISS])
    target = orbit_history.store_path(RUN1, tmp_path)
    target.parent.mkdir(parents=True)
    target.write_bytes(b"written by an earlier attempt")
    with pytest.raises(FileExistsError):
        orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)
    assert target.read_bytes() == b"written by an earlier attempt"
    assert seen(con) == set()


def test_a_failed_write_leaves_no_file_and_the_next_run_keeps_the_same_sets(con, tmp_path, monkeypatch):
    land(con, RUN1, [ISS, VANGUARD])

    def broken_replace(src, dst):
        raise OSError("disk full")
    monkeypatch.setattr(orbit_history.os, "replace", broken_replace)
    with pytest.raises(OSError):
        orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)
    assert files(tmp_path) == []          # the temporary file is removed too
    assert seen(con) == set()
    monkeypatch.undo()
    land(con, RUN2, [ISS, VANGUARD])
    assert orbit_history.keep_new_element_sets(con, RUN2, store_dir=tmp_path)["kept"] == 2


def test_a_failure_after_the_file_is_written_leaves_duplicates_never_a_gap(con, tmp_path):
    land(con, RUN1, [ISS])
    # the seen list exists with a shape the insert cannot fill: the transaction fails after the file is written
    con.execute("create schema ingest_state")
    con.execute("create table ingest_state.orbit_history_seen_gp_id (gp_id bigint, _run_id varchar, extra integer)")
    with pytest.raises(duckdb.Error):
        orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)
    assert len(files(tmp_path)) == 1 and seen(con) == set()   # rolled back: the old (empty) list stays
    con.execute("drop table ingest_state.orbit_history_seen_gp_id")
    land(con, RUN2, [ISS])
    assert orbit_history.keep_new_element_sets(con, RUN2, store_dir=tmp_path)["kept"] == 1
    store = (tmp_path / "spacetrack_gp").as_posix()
    rows = con.execute(f"select \"GP_ID\" from read_parquet('{store}/**/*.parquet')").fetchall()
    assert rows == [(357614374,), (357614374,)]   # the same set twice: readers de-duplicate on GP_ID


def test_rows_without_a_key_are_left_out_and_untyped_values_counted(con, tmp_path):
    no_gp_id = dict(VANGUARD, GP_ID="")
    no_epoch = dict(VANGUARD, GP_ID="357600009", EPOCH=None)
    bad_bstar = dict(ISS, BSTAR="N/A")
    land(con, RUN1, [no_gp_id, no_epoch, bad_bstar])
    out = orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)
    assert out["kept"] == 1 and out["left_out"] == 2 and out["values_not_typed"] == 1
    assert out["stage_status"] == "warn"
    assert out["reason"] == ("2 rows without GP_ID, NORAD_CAT_ID or EPOCH left out; "
                             "1 values did not type and were kept as NULL")
    path = (tmp_path / out["file"]).as_posix()
    assert con.execute(f"select \"BSTAR\" from read_parquet('{path}')").fetchone()[0] is None


def test_no_landing_yet_keeps_nothing_and_creates_only_the_seen_list(con, tmp_path):
    out = orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)
    assert out == {"kept": 0, "reason": "no GP landing yet"}
    assert files(tmp_path) == []
    assert tables(con) == {"ingest_state.orbit_history_seen_gp_id"}


def test_a_landing_missing_a_kept_field_fails_loudly(con, tmp_path):
    land(con, RUN1, [ISS])
    con.execute('alter table raw_spacetrack.gp drop column "BSTAR"')
    with pytest.raises(RuntimeError, match="lacks BSTAR"):
        orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)
    assert files(tmp_path) == []


def test_the_store_dedupes_across_runs_without_any_other_warehouse_table(con, tmp_path):
    """Three runs: each writes its own file with only the GP_IDs the previous landing did not hold; the warehouse
    keeps just the landing and the seen list (no raw_orbit_history table, which fed the removed 90-day mart)."""
    land(con, RUN1, [ISS, VANGUARD])
    assert orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)["kept"] == 2
    land(con, RUN2, [ISS, dict(VANGUARD, GP_ID="357600002")])          # the ISS set again, a new Vanguard set
    assert orbit_history.keep_new_element_sets(con, RUN2, store_dir=tmp_path)["kept"] == 1
    land(con, RUN3, [dict(ISS, GP_ID="357799999"), dict(VANGUARD, GP_ID="357600002")])
    assert orbit_history.keep_new_element_sets(con, RUN3, store_dir=tmp_path)["kept"] == 1
    assert files(tmp_path) == ["spacetrack_gp/year=2026/month=12/run_2026-12-13T031700Z.parquet",
                               "spacetrack_gp/year=2026/month=12/run_2026-12-13T091700Z.parquet",
                               "spacetrack_gp/year=2026/month=12/run_2026-12-16T031700Z.parquet"]
    assert store_gp_ids(tmp_path) == [357600001, 357600002, 357614374, 357799999]   # each set once
    assert seen(con) == {357799999, 357600002}
    assert tables(con) == {"raw_spacetrack.gp", "ingest_state.orbit_history_seen_gp_id"}
    assert con.execute("select count(*) from duckdb_schemas() where schema_name = 'raw_orbit_history'").fetchone()[0] == 0


def test_store_folder_is_the_runs_utc_month():
    ctx = RunContext("run_2027-01-01T001700Z", "2027-01-01T00:17:00+00:00")
    assert orbit_history.store_path(ctx, Path("s")).as_posix() == \
        "s/spacetrack_gp/year=2027/month=01/run_2027-01-01T001700Z.parquet"


def test_run_log_line():
    stage = {"stage": "orbit_history", "status": "ok", "duration_s": 0.4,
             "rows": {"landing_rows": 32631, "kept": 23410,
                      "file": "spacetrack_gp/year=2026/month=12/run_2026-12-13T031700Z.parquet"}}
    assert runlog._detail(stage) == [
        "kept 23,410 new element sets of 32,631; spacetrack_gp/year=2026/month=12/run_2026-12-13T031700Z.parquet"]


def test_an_older_warehouse_with_the_removed_raw_table_is_left_alone(con, tmp_path):
    """A warehouse from before 14 Dec 2026 still holds raw_orbit_history.spacetrack_gp: the capture neither reads nor
    writes it (run_pipeline.drop_orphans drops it, as no dbt source declares it any more)."""
    cols = ", ".join(f'"{n}" {t}' for n, t in orbit_history.KEPT_FIELDS)
    con.execute("create schema raw_orbit_history")
    con.execute(f"create table raw_orbit_history.spacetrack_gp ({cols}, _run_id varchar, flag_from_gp_history boolean, "
                "_loaded_at varchar)")
    con.execute("insert into raw_orbit_history.spacetrack_gp (\"GP_ID\", _run_id, flag_from_gp_history, _loaded_at) "
                f"values (357614374, 'old', false, '{RUN1.loaded_at}')")
    land(con, RUN1, [ISS])
    assert orbit_history.keep_new_element_sets(con, RUN1, store_dir=tmp_path)["kept"] == 1   # not seen by the list
    assert con.execute("select \"GP_ID\", _run_id from raw_orbit_history.spacetrack_gp").fetchall() == \
        [(357614374, "old")]
