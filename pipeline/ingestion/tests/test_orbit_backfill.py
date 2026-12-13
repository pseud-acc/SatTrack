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
    types = dict(KEPT_FIELDS) | {"_run_id": "VARCHAR", "flag_from_gp_history": "BOOLEAN"}
    assert {r[0]: r[1] for r in described} == types
    row = dict(zip(STORE_COLUMNS, store_rows(tmp_path / "out")[0]))
    assert row["NORAD_CAT_ID"] == 25544 and row["GP_ID"] is None and row["CREATION_DATE"] is None
    assert row["EPOCH"].isoformat() == "2026-11-27T09:29:25.185696"
    assert row["_run_id"] == RUN_ID and row["flag_from_gp_history"] is True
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


def test_lines_without_checksum_are_counted_and_kept_only_on_request(tmp_path):
    no_checksum = ("1 20550U 90029B   01124.88532790 -.00000001 +00000-0 +10000-3 0 0557\\\n"
                   "2 20550 073.9754 266.6979 0008388 018.0565 342.0784 12.4907780650529\n")
    archive = make_archive(tmp_path / "a", {"tle2004_1of8.txt.zip": tle_set(25544, "04010.00000000") + no_checksum})
    summary = run(archive, tmp_path / "out")
    assert summary["rows_written"] == 1 and summary["rejected_by_reason"] == {"no_checksum_column": 1}
    assert summary["no_checksum_valid"] == 1
    summary = run(archive, tmp_path / "out2", require_checksum=False)
    assert summary["rows_written"] == 2 and summary["rejected_by_reason"] == {}
