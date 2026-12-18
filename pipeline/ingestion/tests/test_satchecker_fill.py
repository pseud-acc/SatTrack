"""Tests: the 2026 orbit history fill from SatChecker's Space-Track-labelled element sets (D-096).

fetch runs against a fake HTTP function and a fake clock (no network, no sleeping); build reads responses written here
in SatChecker's documented shape (fixture element sets, checksums computed here), a scope landing and a Space-Track
store file. No real data. Expected values are written out here.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import satchecker_fill as sc  # noqa: E402
from sattrack_ingest.orbit_history import KEPT_FIELDS, STORE_COLUMNS  # noqa: E402

RUN_ID = "backfill-satchecker_spacetrack-2026-12-14"


def _checksum(body: str) -> str:
    return str(sum(int(c) if c.isdigit() else (1 if c == "-" else 0) for c in body[:68]) % 10)


def tle(catnum: int, doy: str, mean_anomaly: str = "289.6212", bad_sum: bool = False, line_cat: int | None = None):
    """A 2026 element set; doy like '001.50000000' (1 Jan 2026 12:00 UTC)."""
    lc = catnum if line_cat is None else line_cat
    l1 = f"1 {lc:05d}U 98067A   26{doy}  .00005227  00000-0  10075-3 0  999"
    l2 = f"2 {lc:05d}  51.6311 212.4074 0007387  70.5574 {mean_anomaly} 15.4963313559705"
    assert len(l1) == 68 and len(l2) == 68
    s1 = _checksum(l1)
    if bad_sum:
        s1 = str((int(s1) + 1) % 10)
    return l1 + s1, l2 + _checksum(l2)


def rec(norad: int, doy: str, epoch: str, collected: str, source: str = "spacetrack", **kw) -> dict:
    l1, l2 = tle(norad, doy, **{k: v for k, v in kw.items() if k != "satellite_id"})
    return {"data_source": source, "date_collected": f"{collected} UTC", "epoch": f"{epoch} UTC",
            "satellite_id": kw.get("satellite_id", norad), "satellite_name": "OBJ", "tle_line1": l1, "tle_line2": l2}


def body(records: list[dict]) -> bytes:
    return json.dumps({"count": len(records), "data": records, "source": "IAU CPS SatChecker",
                       "version": "1.9.0"}).encode()


def make_scope(tmp_path: Path, ids: list[int]) -> Path:
    path = tmp_path / "scope.parquet"
    con = duckdb.connect()
    con.execute(f"copy (select cast(i as varchar) as \"NORAD_CAT_ID\", cast(null as varchar) as \"DECAY_DATE\" "
                f"from unnest({ids}) as u(i)) to '{path.as_posix()}' (format parquet)")
    con.close()
    return path


def make_store(tmp_path: Path, rows: list[tuple[int, str]], run_id: str = "run_2026-11-16T234648Z") -> Path:
    path = tmp_path / "st" / f"seed-raw_history-{run_id}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    values = ", ".join(f"({n}, timestamp '{e}')" for n, e in rows)
    sel = ", ".join("cast(n as integer) as \"NORAD_CAT_ID\"" if c == "NORAD_CAT_ID" else
                    "e as \"EPOCH\"" if c == "EPOCH" else f"cast(null as {t}) as \"{c}\"" for c, t in KEPT_FIELDS)
    con.execute(f"copy (select {sel}, '{run_id}' as _run_id, false as flag_from_gp_history, false as "
                f"flag_without_checksum from (values {values}) as v(n, e)) to '{path.as_posix()}' (format parquet)")
    con.close()
    return path


class FakeHTTP:
    """Answers from a dict norad -> list of (status, body) replies, consumed in order; records every call."""

    def __init__(self, replies: dict[int, list[tuple[int | None, bytes]]]):
        self.replies, self.calls = {k: list(v) for k, v in replies.items()}, []

    def __call__(self, url, params):
        n = int(params["id"])
        self.calls.append((url, dict(params)))
        status, data = self.replies[n].pop(0)
        if status is None:
            raise ConnectionError("reset")
        return status, data, None


class FakeClock:
    def __init__(self):
        self.t, self.sleeps = 0.0, []

    def clock(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def run_fetch(tmp_path, ids, http, **kw):
    clock = FakeClock()
    return sc.fetch(make_scope(tmp_path, ids), tmp_path / "raw", get=http, workers=1,
                    throttle=sc.Throttle(1.0, clock=clock.clock, sleep=clock.sleep), sleep=clock.sleep,
                    log=lambda *_: None, **kw), clock


def write_raw(raw: Path, responses: dict[int, bytes]) -> None:
    """Saved responses and their log, as fetch leaves them."""
    (raw / sc.RESPONSES).mkdir(parents=True, exist_ok=True)
    (raw / sc.FETCH_PARAMS).write_text(json.dumps({"start_date_jd": "2461041.5"}), encoding="utf-8")
    with open(raw / sc.FETCH_LOG, "w", encoding="utf-8") as f:
        for n, b in responses.items():
            (raw / sc.RESPONSES / f"{n}.json").write_bytes(b)
            f.write(json.dumps({"norad": n, "file": f"{sc.RESPONSES}/{n}.json", "sha256": sc.sha256_bytes(b),
                                "bytes": len(b), "count": json.loads(b)["count"], "attempts": 1,
                                "api_version": "1.9.0"}) + "\n")


def read_all(out: Path) -> list[dict]:
    con = duckdb.connect()
    cur = con.execute(f"select * from read_parquet('{(out / sc.SUBDIR).as_posix()}/**/*.parquet', "
                      "hive_partitioning = false) order by \"NORAD_CAT_ID\", \"EPOCH\"")
    names = [d[0] for d in cur.description]
    rows = [dict(zip(names, r)) for r in cur.fetchall()]
    con.close()
    return rows


# ------------------------------------------------------------------------------------------------------------ fetch

def test_julian_dates_of_the_window():
    # JD 2461041.5 is 2026-01-01 00:00 UTC (JD 2451544.5 is 2000-01-01 00:00 UTC, plus 9497 days).
    assert sc.jd(datetime(2000, 1, 1)) == 2451544.5
    assert sc.request_params(25544) == {"id": "25544", "id_type": "catalog", "start_date_jd": "2461041.5",
                                        "end_date_jd": "2461361.5"}


def test_fetch_saves_responses_untouched_and_a_rerun_fetches_nothing(tmp_path):
    b5 = body([rec(5, "001.50000000", "2026-01-01 12:00:00", "2026-01-01 16:00:00")])
    http = FakeHTTP({5: [(200, b5)], 11: [(200, body([]))]})
    stats, _ = run_fetch(tmp_path, [5, 11, 80001], http)
    assert [c[1]["id"] for c in http.calls] == ["5", "11"]          # analyst object 80001 left out, sorted
    assert http.calls[0][0] == "https://satchecker.cps.iau.org/tools/get-tle-data/"
    assert (tmp_path / "raw" / "responses" / "5.json").read_bytes() == b5
    log = sc.read_log(tmp_path / "raw")
    assert log[5]["sha256"] == sc.sha256_bytes(b5) and log[5]["count"] == 1 and log[11]["count"] == 0
    assert stats["calls"] == 2 and stats["objects_with_records"] == 1 and stats["stopped"] is None
    again = FakeHTTP({})
    stats2, _ = run_fetch(tmp_path, [5, 11], again)
    assert again.calls == [] and stats2["objects_to_fetch"] == 0
    assert len((tmp_path / "raw" / sc.FETCH_SESSIONS).read_text().splitlines()) == 2


def test_an_order_puts_its_objects_first_and_never_refetches(tmp_path):
    http = FakeHTTP({n: [(200, body([]))] for n in (5, 11, 20, 30)})
    run_fetch(tmp_path, [5, 11, 20, 30], http, limit=1)
    run_fetch(tmp_path, [5, 11, 20, 30], http, order=[30, 99, 5, 20])     # 99 not in scope; 5 already saved
    assert [c[1]["id"] for c in http.calls] == ["5", "30", "20", "11"]


def test_requests_start_at_most_once_a_second():
    clock = FakeClock()
    t = sc.Throttle(1.0, clock=clock.clock, sleep=clock.sleep)
    starts = []
    for _ in range(4):
        t.wait()
        starts.append(clock.t)
    assert starts == [0.0, 1.0, 2.0, 3.0]


def test_transient_errors_are_retried_with_backoff(tmp_path):
    good = body([])
    http = FakeHTTP({5: [(503, b"busy"), (None, b""), (200, b"<html>maintenance</html>"), (200, good)]})
    stats, clock = run_fetch(tmp_path, [5], http)
    assert len(http.calls) == 4 and stats["retries"] == 3
    assert stats["retries_by_cause"] == {"http_503": 1, "ConnectionError": 1, "200_not_documented_json": 1}
    assert [s for s in clock.sleeps if s >= 5] == [5, 15, 60]
    assert (tmp_path / "raw" / "responses" / "5.json").read_bytes() == good


def test_persistent_errors_stop_the_run_and_save_nothing_for_that_object(tmp_path):
    http = FakeHTTP({5: [(502, b"")] * 3, 11: [(200, body([]))]})
    with pytest.raises(sc.FetchStopped):
        run_fetch(tmp_path, [5, 11], http, backoff=(1, 1))
    assert len(http.calls) == 3                                     # 1 try + 2 retries, then stop; 11 never asked
    assert not (tmp_path / "raw" / "responses" / "5.json").exists()
    session = json.loads((tmp_path / "raw" / sc.FETCH_SESSIONS).read_text().splitlines()[-1])
    assert session["failed_objects"] == [{"norad": 5, "cause": "http_502", "attempts": 3}]


def test_a_client_error_is_not_retried(tmp_path):
    http = FakeHTTP({5: [(400, b"bad request")]})
    with pytest.raises(sc.FetchStopped):
        run_fetch(tmp_path, [5], http)
    assert len(http.calls) == 1


def test_a_rerun_with_other_request_parameters_refuses(tmp_path, monkeypatch):
    run_fetch(tmp_path, [5], FakeHTTP({5: [(200, body([]))]}))
    monkeypatch.setattr(sc, "WINDOW_END", datetime(2026, 12, 1))
    with pytest.raises(ValueError, match="pins other request parameters"):
        run_fetch(tmp_path, [5], FakeHTTP({}))


# ------------------------------------------------------------------------------------------------------------ build

def build(tmp_path, responses, ids, store_rows, **kw):
    raw = tmp_path / "raw"
    write_raw(raw, responses)
    return sc.build(raw, make_scope(tmp_path, ids), [make_store(tmp_path, store_rows)], tmp_path / "out", RUN_ID,
                    log=lambda *_: None, **kw)


def test_keeps_spacetrack_sets_once_with_the_store_schema(tmp_path):
    r = {5: body([
        rec(5, "001.50000000", "2026-01-01 12:00:00", "2026-01-01 16:00:00"),
        rec(5, "001.50000000", "2026-01-01 12:00:00", "2026-01-01 08:00:00"),            # same text, collected earlier
        rec(5, "001.50000000", "2026-01-01 12:00:00", "2026-01-01 09:00:00", source="celestrak"),
        rec(5, "002.50000000", "2026-01-02 12:00:00", "2026-01-02 16:00:00", source="generated"),
        rec(5, "200.25000000", "2026-07-19 06:00:00", "2026-07-19 08:00:00"),
    ])}
    rep = build(tmp_path, r, [5], [(5, "2026-11-15 00:00:00")])
    rows = read_all(tmp_path / "out")
    assert [row["EPOCH"] for row in rows] == [datetime(2026, 1, 1, 12), datetime(2026, 7, 19, 6)]
    first = rows[0]
    assert first["date_collected"] == datetime(2026, 1, 1, 8)
    assert first["source"] == "satchecker_spacetrack" and first["GP_ID"] is None and first["CREATION_DATE"] is None
    assert first["_run_id"] == RUN_ID and first["flag_from_gp_history"] is False
    assert [row["flag_tle_rendered_from_omm"] for row in rows] == [False, True]      # SatChecker's 13 Jul cutoff
    assert first["MEAN_MOTION"] == 15.49633135 and first["ECCENTRICITY"] == 0.0007387 and first["REV_AT_EPOCH"] == 59705
    assert abs(first["PERIOD"] - 1440 / 15.49633135) < 1e-9
    assert list(rows[0]) == sc.COLUMNS and sc.COLUMNS[:len(STORE_COLUMNS)] == STORE_COLUMNS
    assert rep["records_by_source_label"] == {"celestrak": 1, "generated": 1, "spacetrack": 3}
    assert rep["records_dropped_by_label"] == {"celestrak": 1, "generated": 1}
    # D-095's CelesTrak snapshots were dropped (16 Dec 2026): no other 2026 source in the rule or the report
    assert "celestrak" not in rep["precedence_rule"].lower() and "celestrak_snapshots_overlap" not in rep
    assert rep["duplicates_removed_same_lines"] == 1 and rep["rows_written"] == 2
    assert rep["rows_by_month"] == {"2026-01": 1, "2026-07": 1} and rep["objects"] == 1
    paths = sorted(p.relative_to(tmp_path / "out").as_posix() for p in (tmp_path / "out" / sc.SUBDIR).rglob("*.parquet"))
    assert paths == [f"satchecker_spacetrack/year=2026/month=01/{RUN_ID}.parquet",
                     f"satchecker_spacetrack/year=2026/month=07/{RUN_ID}.parquet"]
    assert all(len(f["sha256"]) == 64 for f in rep["store_files"])
    assert (tmp_path / "out" / "_reports" / f"{RUN_ID}.json").exists()


def test_rejects_bad_records_and_counts_them(tmp_path):
    r = {5: body([
        rec(5, "001.50000000", "2026-01-01 12:00:00", "2026-01-01 16:00:00", bad_sum=True),
        rec(5, "002.50000000", "2026-01-02 12:00:00", "2026-01-02 16:00:00", satellite_id=6),
        rec(5, "003.50000000", "2026-01-03 12:00:00", "2026-01-03 16:00:00", line_cat=7),
        rec(5, "004.50000000", "2026-01-04 13:00:00", "2026-01-04 16:00:00"),             # record epoch an hour off
        {"data_source": "spacetrack", "date_collected": "2026-01-05 00:00:00 UTC", "epoch": "x", "satellite_id": 5,
         "tle_line1": "", "tle_line2": ""},
        rec(5, "006.50000000", "2026-01-06 12:00:00", "2026-01-06 16:00:00"),
    ])}
    rep = build(tmp_path, r, [5], [(5, "2026-11-15 00:00:00")])
    assert rep["rejected_by_reason"] == {"checksum_mismatch": 1, "satellite_id_differs_from_request": 1,
                                         "line_catalogue_number_differs_from_request": 1,
                                         "line_epoch_differs_from_record_epoch": 1, "missing_tle_lines": 1}
    assert [row["EPOCH"] for row in read_all(tmp_path / "out")] == [datetime(2026, 1, 6, 12)]


def test_window_ends_at_each_objects_first_spacetrack_set(tmp_path):
    r = {5: body([rec(5, "300.00000000", "2026-10-27 00:00:00", "2026-10-27 08:00:00"),
                  rec(5, "310.00000000", "2026-11-06 00:00:00", "2026-11-06 08:00:00")]),
         11: body([rec(11, "320.50000000", "2026-11-16 12:00:00", "2026-11-16 16:00:00"),
                   rec(11, "321.00000000", "2026-11-17 00:00:00", "2026-11-17 08:00:00")])}
    # 5's Space-Track rows start 1 Nov; 11 has none, so it ends at the run's start, 16 Nov 23:46:48.
    rep = build(tmp_path, r, [5, 11], [(5, "2026-11-01 00:00:00")])
    assert [(row["NORAD_CAT_ID"], row["EPOCH"]) for row in read_all(tmp_path / "out")] == [
        (5, datetime(2026, 10, 27)), (11, datetime(2026, 11, 16, 12))]
    assert rep["out_of_window_by_reason"] == {"epoch_at_or_after_spacetrack_coverage": 2}


def test_same_epoch_in_another_text_keeps_the_earliest_collected(tmp_path):
    r = {5: body([rec(5, "001.50000000", "2026-01-01 12:00:00", "2026-01-01 20:00:00", mean_anomaly="289.6213"),
                  rec(5, "001.50000000", "2026-01-01 12:00:00", "2026-01-01 16:00:00")])}
    rep = build(tmp_path, r, [5], [(5, "2026-11-15 00:00:00")])
    rows = read_all(tmp_path / "out")
    assert len(rows) == 1 and rows[0]["MEAN_ANOMALY"] == 289.6212
    assert rep["duplicates_removed_same_epoch_other_text"] == 1
    assert rep["same_epoch_other_text_field_differences"]["MEAN_ANOMALY"]["later_texts_differing"] == 1
    assert rep["same_epoch_other_text_beyond_last_digit"] == 0


def test_build_fails_closed_on_a_missing_or_altered_response(tmp_path):
    raw = tmp_path / "raw"
    write_raw(raw, {5: body([])})
    scope = make_scope(tmp_path, [5, 11])
    store = [make_store(tmp_path, [(5, "2026-11-15 00:00:00")])]
    with pytest.raises(RuntimeError, match="no saved response"):
        sc.build(raw, scope, store, tmp_path / "out", RUN_ID, log=lambda *_: None)
    (raw / "responses" / "5.json").write_bytes(body([]) + b" ")
    with pytest.raises(RuntimeError, match="SHA-256"):
        sc.build(raw, make_scope(tmp_path, [5]), store, tmp_path / "out", RUN_ID, log=lambda *_: None)
    assert not (tmp_path / "out" / sc.SUBDIR).exists()


def test_written_once(tmp_path):
    r = {5: body([rec(5, "001.50000000", "2026-01-01 12:00:00", "2026-01-01 16:00:00")])}
    build(tmp_path, r, [5], [(5, "2026-11-15 00:00:00")])
    with pytest.raises(FileExistsError):
        sc.build(tmp_path / "raw", make_scope(tmp_path, [5]), [tmp_path / "st" / "x.parquet"], tmp_path / "out",
                 RUN_ID, log=lambda *_: None)


# ------------------------------------------------------------------------------------------------- listed objects

def test_a_list_of_norad_ids_scopes_the_fetch_and_the_build(tmp_path):
    """D-104 (owner, 17 Dec 2026): the second fetch, for objects that came down in 2026 before the 27 Nov landing, takes
    its objects from a text file. Blank lines and # comments are skipped; analyst objects stay out."""
    ids = tmp_path / "reentered_2026.txt"
    ids.write_text("# came down in 2026\n11\n\n5\n81036\n", encoding="utf-8")
    assert sc.scope_objects(ids) == [5, 11]
    clock = FakeClock()
    http = FakeHTTP({5: [(200, body([]))], 11: [(200, body([]))]})
    sc.fetch(ids, tmp_path / "raw", get=http, workers=1, throttle=sc.Throttle(1.0, clock=clock.clock,
             sleep=clock.sleep), sleep=clock.sleep, log=lambda *_: None)
    assert sorted(int(c[1]["id"]) for c in http.calls) == [5, 11]
    raw = tmp_path / "raw2"
    write_raw(raw, {5: body([rec(5, "100.50000000", "2026-04-10 12:00:00", "2026-04-10 16:00:00")]), 11: body([])})
    rep = sc.build(raw, ids, [make_store(tmp_path, [(999, "2026-11-17 00:00:00")])], tmp_path / "out", RUN_ID,
                   log=lambda *_: None)
    assert rep["scope"]["mode"] == "objects listed" and rep["scope"]["objects"] == 3
    assert rep["scope"]["analyst_objects_in_landing"] == 1 and rep["objects_in_scope_excluding_analyst"] == 2
    assert [(r["NORAD_CAT_ID"], r["EPOCH"]) for r in read_all(tmp_path / "out")] == [(5, datetime(2026, 4, 10, 12))]


def test_an_empty_or_bad_list_refuses(tmp_path):
    empty = tmp_path / "empty.txt"
    empty.write_text("# nothing\n\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no objects"):
        sc.scope_objects(empty)
    bad = tmp_path / "bad.txt"
    bad.write_text("5\nISS\n", encoding="utf-8")
    with pytest.raises(ValueError):
        sc.scope_objects(bad)
