"""Integration tests: the orbit history backfill (D-087 part (b)) on small fixture archives built here.

Each test builds an archive folder shaped like S3 source_archive/spacetrack_gp_history/ (one zip per yearly file,
SHA256SUMS in `sha256sum` format, optionally the unusable combined TLEs.zip) and checks what the script writes. Expected rows are written out here.
"""
from __future__ import annotations

import hashlib
import io
import sys
import zipfile
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import orbit_backfill as ob  # noqa: E402
from sattrack_ingest.orbit_history import KEPT_FIELDS, STORE_COLUMNS  # noqa: E402

RUN_ID = "backfill-gp_history-2026-12-13"

ISS_1 = "1 25544U 98067A   26331.39543039  .00005227  00000-0  10075-3 0  9993"
ISS_2 = "2 25544  51.6311 212.4074 0007387  70.5574 289.6212 15.49633135597058"
GEO_1 = "1 26038U 99071A   26331.60933238 -.00000047  00000-0  00000-0 0  9996"
GEO_2 = "2 26038   7.1588  68.6326 0006365 306.7062   6.3358  0.99020086 98629"


def _checksum(body: str) -> str:
    return str(sum(int(c) if c.isdigit() else (1 if c == "-" else 0) for c in body[:68]) % 10)


def tle_set(catnum: int, epoch: str, mean_anomaly: str = "289.6212") -> str:
    """An archive-style element set (line 1 ends with a backslash), checksums computed here."""
    l1 = f"1 {catnum:05d}U 98067A   {epoch}  .00005227  00000-0  10075-3 0  999"
    l2 = f"2 {catnum:05d}  51.6311 212.4074 0007387  70.5574 {mean_anomaly} 15.4963313559705"
    assert len(l1) == 68 and len(l2) == 68
    return f"{l1}{_checksum(l1)}\\\n{l2}{_checksum(l2)}\n"


def padded_set(catnum: int, epoch: str, mean_anomaly: str = "289.6212", rev: str = "59705") -> str:
    """The archive's padded layout: 68 characters, zero-padded fields, explicit signs, no checksum."""
    l1 = f"1 {catnum:05d}U 98067A   {epoch} +.00005227 +00000-0 +10075-3 0 0001"
    l2 = f"2 {catnum:05d} 051.6311 212.4074 0007387 070.5574 {mean_anomaly} 15.49633135{rev}"
    assert len(l1) == 68 and len(l2) == 68, (len(l1), len(l2))
    return f"{l1}\\\n{l2}\n"


def _zip_bytes(inner_name: str, text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(inner_name, text)
    return buf.getvalue()


def make_archive(folder: Path, files: dict[str, str], damaged: tuple[str, ...] = (),
                 with_combined_download: bool = False) -> Path:
    """files: yearly name -> text, each its own zip at the top of the folder; damaged: files cut short (as the inner
    zips of the first combined download were). with_combined_download adds a TLEs.zip that must never be read."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        data = _zip_bytes(name.removesuffix(".zip"), text)
        (folder / name).write_bytes(data[: len(data) // 2] if name in damaged else data)
    if with_combined_download:
        (folder / "TLEs.zip").write_bytes(b"PK not a usable zip")
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()} *{p.name}" for p in sorted(folder.iterdir())
             if p.name != "SHA256SUMS"]
    (folder / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    return folder


def store_rows(out: Path) -> list[tuple]:
    con = duckdb.connect()
    glob = (out / "spacetrack_gp_history" / "year=*" / "month=*" / f"{RUN_ID}.parquet").as_posix()
    return con.execute(f"select * from read_parquet('{glob}', hive_partitioning = false) "
                       "order by NORAD_CAT_ID, EPOCH").fetchall()


def store_files(out: Path) -> list[Path]:
    return sorted((out / "spacetrack_gp_history").rglob("*.parquet")) if (out / "spacetrack_gp_history").exists() else []


def run(archive: Path, out: Path, **kw):
    kw.setdefault("all_objects", True)
    kw.setdefault("scope_path", None)
    return ob.run(archive, out, RUN_ID, work_dir=out.parent / f"work_{out.name}", log=lambda *_: None, **kw)


def test_writes_the_capture_schema_and_layout(tmp_path):
    archive = make_archive(tmp_path / "a", {"tle2026.txt.zip": tle_set(25544, "26331.39543039")
                                            + tle_set(26038, "26300.50000000")})
    summary = run(archive, tmp_path / "out")
    files = store_files(tmp_path / "out")
    assert [f.relative_to(tmp_path / "out").as_posix() for f in files] == [
        f"spacetrack_gp_history/year=2026/month=10/{RUN_ID}.parquet",
        f"spacetrack_gp_history/year=2026/month=11/{RUN_ID}.parquet"]
    con = duckdb.connect()
    described = con.execute(f"describe select * from read_parquet('{files[1].as_posix()}', hive_partitioning = false)").fetchall()
    assert [r[0] for r in described] == STORE_COLUMNS
    types = dict(KEPT_FIELDS) | {"_run_id": "VARCHAR", "flag_from_gp_history": "BOOLEAN",
                                 "flag_without_checksum": "BOOLEAN"}
    assert {r[0]: r[1] for r in described} == types
    row = dict(zip(STORE_COLUMNS, store_rows(tmp_path / "out")[0]))
    assert row["NORAD_CAT_ID"] == 25544 and row["GP_ID"] is None and row["CREATION_DATE"] is None
    assert row["EPOCH"].isoformat() == "2026-11-27T09:29:25.185696"
    assert row["_run_id"] == RUN_ID and row["flag_from_gp_history"] is True and row["flag_without_checksum"] is False
    assert row["REV_AT_EPOCH"] == 59705
    assert round(row["APOAPSIS"], 1) == 422.8 and round(row["PERIAPSIS"], 1) == 412.8
    assert summary["rows_written"] == 2 and summary["objects"] == 2 and summary["files"] == 2


def test_checksum_mismatch_fails_closed(tmp_path):
    archive = make_archive(tmp_path / "a", {"tle2006.txt.zip": tle_set(25544, "06001.50000000")})
    sums = (archive / "SHA256SUMS").read_text().replace((archive / "SHA256SUMS").read_text()[:4], "0000", 1)
    (archive / "SHA256SUMS").write_text(sums)
    with pytest.raises(ob.ChecksumError, match="does not match"):
        run(archive, tmp_path / "out")
    assert store_files(tmp_path / "out") == []


def test_unlisted_file_fails_closed(tmp_path):
    archive = make_archive(tmp_path / "a", {"tle2006.txt.zip": tle_set(25544, "06001.50000000")})
    (archive / "SHA256SUMS").write_text("")
    with pytest.raises(ob.ChecksumError, match="not listed"):
        run(archive, tmp_path / "out")


def test_missing_sums_file_fails_closed(tmp_path):
    archive = make_archive(tmp_path / "a", {"tle2006.txt.zip": tle_set(25544, "06001.50000000")})
    (archive / "SHA256SUMS").unlink()
    with pytest.raises(ob.ChecksumError):
        run(archive, tmp_path / "out")


def test_combined_download_is_never_read(tmp_path):
    archive = make_archive(tmp_path / "a", {"tle2005.txt.zip": tle_set(25544, "05010.00000000"),
                                            "tle2004_2of8.txt.zip": tle_set(25544, "04010.00000000")},
                           with_combined_download=True)
    assert [s.name for s in ob.resolve_sources(archive)] == ["tle2004_2of8.txt.zip", "tle2005.txt.zip"]
    summary = run(archive, tmp_path / "out")
    assert [r[2].date().isoformat() for r in store_rows(tmp_path / "out")] == ["2004-01-10", "2005-01-10"]
    assert sorted(summary["archive"]["files_verified"]) == ["tle2004_2of8.txt.zip", "tle2005.txt.zip"]


def test_damaged_source_stops_the_run_before_any_file(tmp_path):
    archive = make_archive(tmp_path / "a", {"tle2005.txt.zip": tle_set(25544, "05010.00000000") * 200,
                                            "tle2006.txt.zip": tle_set(25544, "06010.00000000") * 200},
                           damaged=("tle2006.txt.zip",))
    with pytest.raises(ob.SourceError, match="tle2006"):
        run(archive, tmp_path / "out")
    assert store_files(tmp_path / "out") == []
    run(archive, tmp_path / "out", sources_wanted=["2005"])      # whole sources can still be picked
    assert len(store_rows(tmp_path / "out")) == 1


def test_dedup_on_object_and_epoch_later_set_in_file_order_wins(tmp_path):
    first = tle_set(25544, "05365.50000000", mean_anomaly="100.0000")
    again_same_file = tle_set(25544, "05365.50000000", mean_anomaly="200.0000")
    next_year_file = tle_set(25544, "05365.50000000", mean_anomaly="300.0000")
    other_epoch = tle_set(25544, "05365.75000000")
    archive = make_archive(tmp_path / "a", {"tle2005.txt.zip": first + again_same_file + other_epoch,
                                            "tle2006.txt.zip": next_year_file})
    summary = run(archive, tmp_path / "out")
    rows = [dict(zip(STORE_COLUMNS, r)) for r in store_rows(tmp_path / "out")]
    assert [(r["EPOCH"].isoformat(), r["MEAN_ANOMALY"]) for r in rows] == [
        ("2005-12-31T12:00:00", 300.0), ("2005-12-31T18:00:00", 289.6212)]
    assert summary["element_sets_in_scope"] == 4 and summary["duplicates_removed"] == 2


def test_scope_keeps_objects_in_orbit_today(tmp_path):
    archive = make_archive(tmp_path / "a", {"tle2006.txt.zip": tle_set(25544, "06010.00000000")
                                            + tle_set(11111, "06010.00000000")})
    landing = tmp_path / "gp.parquet"
    duckdb.connect().execute(
        "copy (select * from (values ('25544', null), ('11111', '2010-01-01'), ('22222', '')) "
        f"t(NORAD_CAT_ID, DECAY_DATE)) to '{landing.as_posix()}' (format parquet)")
    summary = run(archive, tmp_path / "out", all_objects=False, scope_path=landing)
    assert [r[0] for r in store_rows(tmp_path / "out")] == [25544]
    assert summary["scope"]["objects"] == 2           # 25544 and 22222 have no decay date
    assert summary["sources"][0]["element_sets"] == 2 and summary["sources"][0]["in_scope"] == 1


def test_rejected_sets_are_counted_by_reason(tmp_path):
    good = tle_set(25544, "06010.00000000")
    bad_checksum = good.replace(" 0  999", " 0  998", 1)
    text = good + bad_checksum + "1 25544U only a line one\\\n"
    archive = make_archive(tmp_path / "a", {"tle2006.txt.zip": text})
    summary = run(archive, tmp_path / "out")
    assert summary["rows_written"] == 1
    assert summary["rejected_by_reason"] == {"checksum_mismatch": 1, "line1_without_line2": 1}


def test_idempotent_same_bytes_from_the_same_copy(tmp_path):
    text = "".join(tle_set(n, f"06{d:03d}.25000000") for n in (25544, 26038, 862) for d in range(1, 60, 3))
    archive = make_archive(tmp_path / "a", {"tle2006.txt.zip": text})
    run(archive, tmp_path / "out1")
    run(archive, tmp_path / "out2")
    f1, f2 = store_files(tmp_path / "out1"), store_files(tmp_path / "out2")
    assert [p.relative_to(tmp_path / "out1") for p in f1] == [p.relative_to(tmp_path / "out2") for p in f2]
    assert all(a.read_bytes() == b.read_bytes() for a, b in zip(f1, f2))


def test_store_files_are_written_once(tmp_path):
    archive = make_archive(tmp_path / "a", {"tle2006.txt.zip": tle_set(25544, "06010.00000000")})
    run(archive, tmp_path / "out")
    with pytest.raises(FileExistsError):
        run(archive, tmp_path / "out")


def test_run_id_shape_is_checked(tmp_path):
    archive = make_archive(tmp_path / "a", {"tle2006.txt.zip": tle_set(25544, "06010.00000000")})
    with pytest.raises(ValueError, match="run id"):
        ob.run(archive, tmp_path / "out", "run_2026-12-13", scope_path=None, all_objects=True)


def test_validate_derived_on_a_gp_landing(tmp_path):
    landing = tmp_path / "gp.parquet"
    duckdb.connect().execute(f"""copy (select * from (values
        ('{ISS_1}', '{ISS_2}', '25544', '2026-11-27T09:29:25.185696', '15.49633135', '0.00073872', '51.6311',
         '212.4074', '70.5574', '289.6212', '0.00010075310000', '0.00005227', '0.0000000000000', '59705',
         '92.925', '6795.935', '422.821', '412.780', '2026-11-27T20:38:08+00:00'),
        ('{GEO_1}', '{GEO_2}', '26038', '2026-11-27T14:37:26.317632', '0.99020086', '0.00063654', '7.1588',
         '68.6326', '306.7062', '6.3358', '0.00000000000000', '-0.00000047', '0.0000000000000', '9862',
         '1454.250', '42519.320', '36168.250', '36114.120', '2026-11-27T20:38:08+00:00'))
        t(TLE_LINE1, TLE_LINE2, NORAD_CAT_ID, EPOCH, MEAN_MOTION, ECCENTRICITY, INCLINATION, RA_OF_ASC_NODE,
          ARG_OF_PERICENTER, MEAN_ANOMALY, BSTAR, MEAN_MOTION_DOT, MEAN_MOTION_DDOT, REV_AT_EPOCH, PERIOD,
          SEMIMAJOR_AXIS, APOAPSIS, PERIAPSIS, _loaded_at)) to '{landing.as_posix()}' (format parquet)""")
    result = ob.validate_derived([landing])
    assert result["rows"] == 2 and result["epoch_mismatches"] == 0 and result["norad_cat_id_mismatches"] == 0
    for name in ("PERIOD", "SEMIMAJOR_AXIS", "APOAPSIS", "PERIAPSIS"):
        assert result["from_tle_lines"][name]["max_abs_diff"] < 0.003
        assert result["from_gp_elements"][name]["max_abs_diff"] < 0.001
    assert result["from_tle_lines"]["MEAN_MOTION"]["max_abs_diff"] == 0


def test_padded_sets_are_kept_flagged_by_default_and_rejected_on_request(tmp_path):
    real_padded = ("1 20550U 90029B   01124.88532790 -.00000001 +00000-0 +10000-3 0 0557\\\n"
                   "2 20550 073.9754 266.6979 0008388 018.0565 342.0784 12.4907780650529\n")
    not_padded = ("1 25545U 98067A   04010.00000000  .00005227  00000-0  10075-3 0  999\\\n"
                  "2 25545  51.6311 212.4074 0007387  70.5574 289.6212 15.4963313559705\n")   # checksums cut off
    archive = make_archive(tmp_path / "a", {"tle2004_1of8.txt.zip": tle_set(25544, "04010.00000000") + real_padded
                                            + not_padded})
    summary = run(archive, tmp_path / "out")
    rows = {r["NORAD_CAT_ID"]: r for r in (dict(zip(STORE_COLUMNS, r)) for r in store_rows(tmp_path / "out"))}
    assert sorted(rows) == [20550, 25544]
    assert rows[20550]["flag_without_checksum"] is True and rows[20550]["REV_AT_EPOCH"] is None
    assert rows[25544]["flag_without_checksum"] is False and rows[25544]["REV_AT_EPOCH"] == 59705
    assert summary["rejected_by_reason"] == {"no_checksum_not_padded_layout": 1}
    assert summary["no_checksum_valid"] == 1
    assert summary["padded_layout"] == {"parsed": 1, "in_scope": 1, "kept": 1, "dropped_as_duplicates_of_checked": 0,
                                        "dropped_as_duplicates_of_padded": 0, "rejected": 0}
    summary = run(archive, tmp_path / "out2", accept_padded=False)
    assert summary["rows_written"] == 1 and summary["padded_layout"]["rejected"] == 1
    assert summary["rejected_by_reason"] == {"no_checksum_not_padded_layout": 1, "padded_layout_rejected": 1}


# ---------------------------------------------------------------------------------------------------- resume

def _all_bytes(out: Path) -> dict[str, bytes]:
    return {p.relative_to(out).as_posix(): p.read_bytes() for p in store_files(out)}


def _three_year_archive(tmp_path: Path) -> Path:
    text = {f"tle{y}.txt.zip": "".join(tle_set(n, f"{y % 100:02d}{d:03d}.25000000") for n in (25544, 26038)
                                       for d in range(1, 365, 40)) for y in (2005, 2006, 2007)}
    return make_archive(tmp_path / "a", text)


def test_a_stopped_run_resumes_skips_finished_units_and_gives_the_same_bytes(tmp_path, monkeypatch):
    archive = _three_year_archive(tmp_path)
    run(archive, tmp_path / "whole")                                  # uninterrupted, for comparison

    real = ob.process_unit
    calls = []

    def stop_at_the_second(*args, **kw):
        calls.append(args[1].name)
        if len(calls) == 2:
            raise KeyboardInterrupt                                   # as if stopped while reading the 2nd file
        return real(*args, **kw)

    monkeypatch.setattr(ob, "process_unit", stop_at_the_second)
    with pytest.raises(KeyboardInterrupt):
        run(archive, tmp_path / "out")
    work = tmp_path / "work_out"
    assert store_files(tmp_path / "out") == []                        # nothing in the store until every unit is done
    assert sorted(p.name for p in (work / "units").iterdir()) == ["tle2005"]   # the unfinished unit left nothing
    assert (work / "units" / "tle2005" / "manifest.json").is_file()

    calls.clear()
    monkeypatch.setattr(ob, "process_unit", lambda *a, **kw: (calls.append(a[1].name), real(*a, **kw))[1])
    summary = run(archive, tmp_path / "out")
    assert calls == ["tle2006.txt.zip", "tle2007.txt.zip"]            # tle2005 was skipped
    assert summary["units_skipped_on_resume"] == ["tle2005.txt.zip"]
    assert _all_bytes(tmp_path / "out") == _all_bytes(tmp_path / "whole")
    assert not work.exists()                                          # cleaned up after the summary


def test_a_run_stopped_while_writing_the_store_resumes_month_by_month(tmp_path, monkeypatch):
    archive = _three_year_archive(tmp_path)
    run(archive, tmp_path / "whole")
    real = ob.merge_month
    done = []

    def stop_after_two(*args, **kw):
        if len(done) == 2:
            raise KeyboardInterrupt
        done.append(1)
        return real(*args, **kw)

    monkeypatch.setattr(ob, "merge_month", stop_after_two)
    with pytest.raises(KeyboardInterrupt):
        run(archive, tmp_path / "out")
    assert len(store_files(tmp_path / "out")) == 2
    monkeypatch.setattr(ob, "merge_month", real)
    summary = run(archive, tmp_path / "out")
    assert summary["months_skipped_on_resume"] == 2 and summary["units_skipped_on_resume"] == [
        "tle2005.txt.zip", "tle2006.txt.zip", "tle2007.txt.zip"]
    assert _all_bytes(tmp_path / "out") == _all_bytes(tmp_path / "whole")


def test_a_damaged_unit_file_fails_closed_on_resume(tmp_path, monkeypatch):
    archive = _three_year_archive(tmp_path)
    real = ob.process_unit
    calls = []

    def stop_at_the_third(*args, **kw):
        calls.append(1)
        if len(calls) == 3:
            raise KeyboardInterrupt
        return real(*args, **kw)

    monkeypatch.setattr(ob, "process_unit", stop_at_the_third)
    with pytest.raises(KeyboardInterrupt):
        run(archive, tmp_path / "out")
    monkeypatch.setattr(ob, "process_unit", real)
    unit_file = next((tmp_path / "work_out" / "units" / "tle2005").rglob("*.parquet"))
    unit_file.write_bytes(unit_file.read_bytes()[:-10] + b"0123456789")
    with pytest.raises(ob.ResumeError, match="does not match its manifest"):
        run(archive, tmp_path / "out")
    assert store_files(tmp_path / "out") == []


def test_a_restart_with_other_settings_fails_closed(tmp_path, monkeypatch):
    archive = _three_year_archive(tmp_path)
    monkeypatch.setattr(ob, "merge_month", lambda *a, **kw: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        run(archive, tmp_path / "out")
    with pytest.raises(ob.ResumeError, match="accept_padded"):
        run(archive, tmp_path / "out", accept_padded=False)


def test_a_changed_source_fails_closed_on_resume(tmp_path, monkeypatch):
    archive = _three_year_archive(tmp_path)
    real = ob.process_unit
    calls = []

    def stop_at_the_second(*args, **kw):
        calls.append(1)
        if len(calls) == 2:
            raise KeyboardInterrupt
        return real(*args, **kw)

    monkeypatch.setattr(ob, "process_unit", stop_at_the_second)
    with pytest.raises(KeyboardInterrupt):
        run(archive, tmp_path / "out")
    monkeypatch.setattr(ob, "process_unit", real)
    # A different tle2005 (re-fetched) listed in SHA256SUMS: the finished unit no longer matches its input.
    make_archive(archive, {"tle2005.txt.zip": tle_set(25544, "05001.25000000")})
    with pytest.raises(ob.ResumeError, match="different source_sha256"):
        run(archive, tmp_path / "out")


def test_a_work_folder_with_unknown_contents_is_refused(tmp_path):
    archive = _three_year_archive(tmp_path)
    (tmp_path / "work_out").mkdir()
    (tmp_path / "work_out" / "something.txt").write_text("not ours")
    with pytest.raises(ob.ResumeError, match="not empty"):
        run(archive, tmp_path / "out")


# ---------------------------------------------------------------------------------------------------- cross-file dedup

def test_duplicates_across_source_files_the_later_file_wins(tmp_path):
    """The real archive repeats sets across files (each year's file opens with the last hours of the year before,
    and the 2004 parts overlap). Per-unit de-duplication plus the per-month merge must give the one-pass rule:
    the set with the greatest (source order, line order) wins."""
    key_epoch = "04366.90000000"                      # 31 Dec 2004, in four files
    archive = make_archive(tmp_path / "a", {
        "tle2004_1of8.txt.zip": tle_set(25544, key_epoch, "001.0000") + tle_set(25544, key_epoch, "002.0000"),
        "tle2004_2of8.txt.zip": tle_set(25544, key_epoch, "003.0000") + tle_set(26038, key_epoch, "004.0000"),
        "tle2005.txt.zip": tle_set(25544, key_epoch, "005.0000") + tle_set(25544, key_epoch, "006.0000")
                           + tle_set(25544, "05001.10000000", "007.0000"),
        "tle2006.txt.zip": tle_set(26038, key_epoch, "008.0000") + tle_set(25544, "05001.10000000", "009.0000"),
    })
    summary = run(archive, tmp_path / "out")
    rows = [(r["NORAD_CAT_ID"], r["EPOCH"].isoformat(), r["MEAN_ANOMALY"])
            for r in (dict(zip(STORE_COLUMNS, r)) for r in store_rows(tmp_path / "out"))]
    assert rows == [(25544, "2004-12-31T21:36:00", 6.0),          # tle2005, its later line
                    (25544, "2005-01-01T02:24:00", 9.0),          # tle2006 beats tle2005
                    (26038, "2004-12-31T21:36:00", 8.0)]          # tle2006 beats tle2004_2of8
    assert summary["element_sets_in_scope"] == 9
    assert summary["duplicates_within_source"] == 2               # tle2004_1of8 and tle2005, once each
    assert summary["duplicates_across_sources"] == 4
    assert summary["duplicates_removed"] == 6 and summary["rows_written"] == 3


def test_per_unit_then_merge_equals_one_pass_over_the_archive(tmp_path):
    """Randomised: many sets over overlapping epochs in five files; the store must equal a one-pass de-duplication
    computed here with the owner's rule."""
    import random

    rng = random.Random(87)
    names = ["tle2004_1of8.txt.zip", "tle2004_2of8.txt.zip", "tle2004_3of8.txt.zip", "tle2005.txt.zip",
             "tle2006.txt.zip"]
    texts = {n: [] for n in names}
    expected = {}
    for order, name in enumerate(names):
        for line in range(60):
            cat = rng.choice((25544, 26038, 862))
            epoch = f"{rng.choice(('04', '05'))}{rng.choice((1, 2, 366 if True else 1)):03d}.50000000"
            ma = f"{order * 100 + line:03d}.{line:04d}"[-8:]
            texts[name].append(tle_set(cat, epoch, ma.rjust(8)))
            es, _ = ob.tle.parse_pair(*[ob.tle.clean_line(x.encode()) for x in texts[name][-1].splitlines()])
            expected[(es.NORAD_CAT_ID, es.EPOCH)] = es.MEAN_ANOMALY      # later file, later line: overwrite
    archive = make_archive(tmp_path / "a", {n: "".join(t) for n, t in texts.items()})
    run(archive, tmp_path / "out")
    got = {(r[0], r[2]): dict(zip(STORE_COLUMNS, r))["MEAN_ANOMALY"] for r in store_rows(tmp_path / "out")}
    assert got == expected


# ---------------------------------------------------------------------------------------------------- prefer checked

def _rows(out: Path) -> list[tuple]:
    return [(r["NORAD_CAT_ID"], r["EPOCH"].isoformat(), r["MEAN_ANOMALY"], r["flag_without_checksum"])
            for r in (dict(zip(STORE_COLUMNS, r)) for r in store_rows(out))]


def test_a_checked_set_beats_a_padded_one_whatever_the_file_order(tmp_path):
    """Owner, 13 Dec 2026: where a padded and a checked set share the key, the checked one is kept, within a file
    and across files; among sets of the same kind the later wins."""
    k1, k2, k3 = "05001.10000000", "05001.20000000", "05001.30000000"
    archive = make_archive(tmp_path / "a", {
        # within one file: checked first, padded later -> checked kept
        "tle2005.txt.zip": tle_set(25544, k1, "001.0000") + padded_set(25544, k1, "002.0000")
                           + padded_set(25544, k3, "005.0000") + padded_set(25544, k3, "006.0000"),
        # across files: checked in the earlier file, padded in the later -> checked kept; padded only -> later padded
        "tle2006.txt.zip": padded_set(25544, k2, "004.0000") + padded_set(26038, k1, "008.0000"),
        "tle2007.txt.zip": tle_set(26038, k1, "009.0000") + tle_set(26038, k1, "010.0000"),
    })
    archive2 = make_archive(tmp_path / "b", {
        "tle2005.txt.zip": tle_set(25544, k2, "003.0000"),
        "tle2006.txt.zip": padded_set(25544, k2, "004.0000"),
    })
    summary = run(archive, tmp_path / "out")
    assert _rows(tmp_path / "out") == [
        (25544, "2005-01-01T02:24:00", 1.0, False),      # checked beats the later padded set in the same file
        (25544, "2005-01-01T04:48:00", 4.0, True),       # padded only
        (25544, "2005-01-01T07:12:00", 6.0, True),       # two padded sets: the later
        (26038, "2005-01-01T02:24:00", 10.0, False)]     # checked (later file, later line) beats padded
    assert summary["padded_layout"] == {"parsed": 5, "in_scope": 5, "kept": 2, "dropped_as_duplicates_of_checked": 2,
                                        "dropped_as_duplicates_of_padded": 1, "rejected": 0}
    assert summary["dropped_by_kind"]["checked_dropped_for_checked"] == 1
    run(archive2, tmp_path / "out2")
    assert _rows(tmp_path / "out2") == [(25544, "2005-01-01T04:48:00", 3.0, False)]   # earlier checked file wins


def test_per_unit_then_merge_equals_one_pass_with_mixed_kinds(tmp_path):
    """Randomised, checked and padded sets over shared keys in five files: the store must equal a one-pass
    de-duplication with the owner's rule, computed here: greatest (checked, file order, line order)."""
    import random

    rng = random.Random(161)
    names = ["tle2004_1of8.txt.zip", "tle2004_2of8.txt.zip", "tle2004_3of8.txt.zip", "tle2005.txt.zip",
             "tle2006.txt.zip"]
    texts = {n: [] for n in names}
    best = {}
    for order, name in enumerate(names):
        for line in range(80):
            cat = rng.choice((25544, 26038, 862))
            epoch = f"{rng.choice(('04', '05'))}{rng.choice((1, 2, 3)):03d}.50000000"
            ma = f"{order * 100 + line:03d}.{line:04d}"
            checked = rng.random() < 0.5
            texts[name].append(tle_set(cat, epoch, ma) if checked else padded_set(cat, epoch, ma))
            l1, l2 = texts[name][-1].splitlines()
            es, why = ob.tle.parse_pair(ob.tle.clean_line(l1.encode()), ob.tle.clean_line(l2.encode()))
            assert why is None and es.without_checksum is (not checked)
            rank = (checked, order, line)
            key = (es.NORAD_CAT_ID, es.EPOCH)
            if key not in best or rank > best[key][0]:
                best[key] = (rank, es.MEAN_ANOMALY, not checked)
    archive = make_archive(tmp_path / "a", {n: "".join(t) for n, t in texts.items()})
    summary = run(archive, tmp_path / "out")
    got = {(r[0], r[2]): (dict(zip(STORE_COLUMNS, r))["MEAN_ANOMALY"], dict(zip(STORE_COLUMNS, r))["flag_without_checksum"])
           for r in store_rows(tmp_path / "out")}
    assert got == {k: (v[1], v[2]) for k, v in best.items()}
    assert summary["padded_layout"]["kept"] == sum(1 for v in best.values() if v[2])


def test_complement_keeps_only_objects_outside_the_landing_and_never_repeats_a_row(tmp_path):
    """Owner, 17 Dec 2026 (D-102): widening to re-entered objects. --complement-of with the landing the first run used
    keeps every other object; the two runs together hold each object once, and analyst objects stay out."""
    archive = make_archive(tmp_path / "a", {"tle2006.txt.zip": tle_set(25544, "06010.00000000")
                                            + tle_set(11111, "06010.00000000") + tle_set(11111, "06011.00000000")
                                            + tle_set(22222, "06010.00000000") + tle_set(81036, "06010.00000000")})
    landing = tmp_path / "gp.parquet"
    duckdb.connect().execute(
        "copy (select * from (values ('25544', null), ('11111', '2010-01-01'), ('33333', null)) "
        f"t(NORAD_CAT_ID, DECAY_DATE)) to '{landing.as_posix()}' (format parquet)")
    first = run(archive, tmp_path / "out", all_objects=False, scope_path=landing)
    widened = run(archive, tmp_path / "out2", all_objects=False, complement_path=landing)
    assert [r[0] for r in store_rows(tmp_path / "out")] == [25544]
    assert [r[0] for r in store_rows(tmp_path / "out2")] == [11111, 11111, 22222]   # 11111 came down in 2010
    assert widened["scope"]["mode"].endswith("(complement)") and widened["scope"]["objects"] == 2
    assert widened["scope"]["sha256_of_sorted_ids"] == first["scope"]["sha256_of_sorted_ids"]
    assert widened["out_of_scope_by_reason"] == {"out_of_scope_analyst_object": 1}
    assert first["rows_written"] + widened["rows_written"] == 4


def test_exactly_one_scope_option_is_required(tmp_path):
    archive = make_archive(tmp_path / "a", {"tle2006.txt.zip": tle_set(25544, "06010.00000000")})
    with pytest.raises(ValueError, match="exactly one"):
        run(archive, tmp_path / "out", complement_path=tmp_path / "gp.parquet")        # with --all-objects too


def test_a_restart_with_the_complement_instead_of_the_scope_fails_closed(tmp_path, monkeypatch):
    archive = make_archive(tmp_path / "a", {"tle2006.txt.zip": tle_set(25544, "06010.00000000"),
                                            "tle2007.txt.zip": tle_set(25544, "07010.00000000")})
    landing = tmp_path / "gp.parquet"
    duckdb.connect().execute(f"copy (select '25544' NORAD_CAT_ID, null DECAY_DATE) to '{landing.as_posix()}' "
                             "(format parquet)")
    calls = {"n": 0}
    real = ob.merge_month

    def stop(*a, **k):
        calls["n"] += 1
        raise KeyboardInterrupt
    monkeypatch.setattr(ob, "merge_month", stop)
    with pytest.raises(KeyboardInterrupt):
        run(archive, tmp_path / "out", all_objects=False, scope_path=landing)
    monkeypatch.setattr(ob, "merge_month", real)
    with pytest.raises(ob.ResumeError, match="scope"):
        run(archive, tmp_path / "out", all_objects=False, complement_path=landing)


# ---------------------------------------------------------------------------------------------------- analyst objects

def test_analyst_objects_are_out_of_scope_and_counted_apart_from_rejects(tmp_path):
    """Owner, 13 Dec 2026 (decision 14): NORAD 80000-89999 are Space-Track's analyst objects, whose numbers are reused;
    they are left out even when the GP landing lists the same number, and counted under their own reason."""
    archive = make_archive(tmp_path / "a", {"tle2019.txt.zip": tle_set(25544, "19010.00000000")
                                            + tle_set(81036, "19010.00000000") + padded_set(89999, "19011.00000000")
                                            + tle_set(79999, "19010.00000000") + tle_set(81036, "19010.00000000")
                                            .replace(" 0  999", " 0  998", 1)})
    landing = tmp_path / "gp.parquet"
    duckdb.connect().execute(
        "copy (select * from (values ('25544', null), ('81036', null), ('89999', null), ('79999', null)) "
        f"t(NORAD_CAT_ID, DECAY_DATE)) to '{landing.as_posix()}' (format parquet)")
    summary = run(archive, tmp_path / "out", all_objects=False, scope_path=landing)
    assert sorted({r[0] for r in store_rows(tmp_path / "out")}) == [25544, 79999]
    assert summary["out_of_scope_by_reason"] == {"out_of_scope_analyst_object": 2}
    assert summary["rejected_by_reason"] == {"checksum_mismatch": 1}       # a bad set is a reject, not out of scope
    assert summary["scope"]["analyst_objects_in_landing"] == 2 and "80000-89999" in summary["scope"]["rule"]
    assert summary["element_sets_parsed"] == 4 and summary["element_sets_in_scope"] == 2
    summary = run(archive, tmp_path / "out2")                                # --all-objects: still left out
    assert summary["out_of_scope_by_reason"] == {"out_of_scope_analyst_object": 2}
    assert ob.ANALYST_OBJECT_RANGE == range(80000, 90000)
