"""Orbit history and manoeuvre products (D-102, D-092, D-106): sattrack_ingest.orbit_history_products.

No network and no S3: a tiny store is written under tmp_path. Expected values come from plain Python over the same
synthetic element sets, never from the module's own helpers. What is checked:
  * the threshold table: every class once, the accepted values (D-092 "Accepted, 17 Dec 2026"), a stable version;
    HEO shown only in years whose measured precision reaches 90% (per-year table, owner 18 Dec 2026), and every
    band likewise before 2004, on at least 100 held-out objects (D-092 item 4); the committed table has no year
    before 2004 (earlier years are #200), so no manoeuvre before 2004 is published; a year missing from the table is
    hidden; the visibility condition and the frozen files follow
    the tables;
  * calibration: held-out debris and rocket bodies (odd NORAD numbers) give the false rate, payloads the payload
    rate, precision = 1 - false / payload, counted by hand;
  * D-096 precedence: a SatChecker row is dropped for an object-year the yearly files hold; one row per epoch;
    analyst objects (80000-89999) left out;
  * the daily summary: mean height ((apogee + perigee) / 2), lowest perigee, highest apogee, mean inclination, sets;
  * detection (K3): a 2 km raise of a quiet payload is one event with the window and size D-092 defines; the same
    raise on debris is not an event; a quiet payload has none; a step below k x sigma is not an event;
  * the app files: frozen per object (days to `through`, its manoeuvres, credits), the 128 recent blocks (every
    block written), recent manoeuvres (payloads, shown classes, last 30 days, bands' false rates), index last;
  * determinism: the same inputs give the same bytes;
  * the stage: monthly mode skipped until the daily product is complete, then derived files are listed for
    create-only upload and the frozen files built; recent mode (every pipeline run) skipped until a build is
    published, then only the recent part.
"""
from __future__ import annotations

import gzip
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import brotli
import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import orbit_history_products as ohp  # noqa: E402

RE = 6378.135
CATALOGUE_ROWS = [  # satcat_id, object_type, object_name, operator_group_name, owner_country
    (1001, "PAYLOAD", "RAISER", "OPERATOR A", "UK"),
    (1002, "DEBRIS", "RAISER DEB", None, "UK"),
    (1003, "PAYLOAD", "QUIET", "OPERATOR B", "FR"),
    (1004, "PAYLOAD", "SMALL STEP", "OPERATOR C", "US"),
]


def jitter(sid: int, k: int) -> float:
    """Deterministic noise of about a metre, in km (no random module)."""
    return 0.001 * math.sin(sid * 12.9898 + k * 78.233)


def sets_for(sid: int, start: datetime, days: int, step_day: float | None, step_km: float, h0: float = 550.0):
    """Element sets every 12 hours: height h0 km, a constant decay of 2 m a day, and an optional step."""
    rows = []
    for k in range(days * 2):
        t = start + timedelta(hours=12 * k)
        dd = k / 2
        h = h0 - 0.002 * dd + jitter(sid, k) + (step_km if step_day is not None and dd >= step_day else 0.0)
        a, e = RE + h, 0.0005
        rows.append({"NORAD_CAT_ID": sid, "EPOCH": t, "SEMIMAJOR_AXIS": a, "ECCENTRICITY": e,
                     "INCLINATION": 53.0 + 0.00001 * math.sin(k), "MEAN_MOTION": 15.1,
                     "APOAPSIS": a * (1 + e) - RE, "PERIAPSIS": a * (1 - e) - RE})
    return rows


def write_store(root: Path, source: str, rows: list[dict]) -> None:
    con = duckdb.connect()
    con.execute("create table t (NORAD_CAT_ID integer, EPOCH timestamp, SEMIMAJOR_AXIS double, ECCENTRICITY double, "
                "INCLINATION double, MEAN_MOTION double, APOAPSIS double, PERIAPSIS double)")
    cols = ["NORAD_CAT_ID", "EPOCH", "SEMIMAJOR_AXIS", "ECCENTRICITY", "INCLINATION", "MEAN_MOTION", "APOAPSIS",
            "PERIAPSIS"]
    values = ", ".join(f"({r['NORAD_CAT_ID']}, TIMESTAMP '{r['EPOCH'].isoformat(sep=' ')}', "
                       + ", ".join(repr(float(r[c])) for c in cols[2:]) + ")" for r in rows)
    con.execute(f"insert into t values {values}")   # one statement: executemany is slow in DuckDB
    for (y, m), in con.execute("select distinct [year(EPOCH), month(EPOCH)] from t").fetchall():
        d = root / source / f"year={y}" / f"month={m:02d}"
        d.mkdir(parents=True, exist_ok=True)
        con.execute(f"copy (select * from t where year(EPOCH) = {y} and month(EPOCH) = {m}) "
                    f"to '{(d / 'run.parquet').as_posix()}' (format parquet)")


def catalogue(con) -> str:
    con.execute("create or replace table cat (satcat_id integer, object_type varchar, object_name varchar, "
                "operator_group_name varchar, owner_country varchar)")
    con.executemany("insert into cat values (?, ?, ?, ?, ?)", CATALOGUE_ROWS)
    return "select * from cat"


START = datetime(2026, 9, 1)
STEP_DAY = 70  # 10 Nov 2026

# A synthetic per-year precision table for the tests (the real one is measured by the bootstrap): HEO reaches 90% in
# 2025 only; 2026 is 88%, so HEO is hidden in 2026; 2027 is not in the table (hidden: fail closed). LEO < 650 km
# before 2004: 1990 reaches 90% on 150 held-out objects (shown), 1991 is 85% (hidden), 1992 is 95% on only 60
# held-out objects (hidden: D-092 item 4 needs 100).
PRECISION_ROWS = """orbit_class,year,payload_objects,payload_events,heldout_objects,heldout_events,false_per_object_year,payload_per_object_year,precision
HEO,2025,100,50,200,8,0.0400,0.5000,0.9200
HEO,2026,100,49,200,11.76,0.0588,0.4900,0.8800
LEO < 650 km,1990,100,100,150,15,0.1000,1.0000,0.9000
LEO < 650 km,1991,100,100,150,22.5,0.1500,1.0000,0.8500
LEO < 650 km,1992,100,100,60,3,0.0500,1.0000,0.9500
MEO,2025,100,20,100,1,0.0100,0.2000,0.9500
"""


@pytest.fixture(autouse=True)
def tables(tmp_path, monkeypatch):
    """Tests read the real threshold table with the synthetic per-year table beside it."""
    d = tmp_path / "reference"
    d.mkdir()
    (d / "manoeuvre_thresholds.csv").write_bytes(REAL_THRESHOLDS.read_bytes())
    (d / ohp.PRECISION_BY_YEAR_CSV).write_text(PRECISION_ROWS, encoding="utf-8")
    monkeypatch.setattr(ohp, "THRESHOLDS_CSV", d / "manoeuvre_thresholds.csv")
    return d


REAL_THRESHOLDS = ohp.THRESHOLDS_CSV


@pytest.fixture
def store(tmp_path):
    rows = (sets_for(1001, START, 100, STEP_DAY, 2.0) + sets_for(1002, START, 100, STEP_DAY, 2.0)
            + sets_for(1003, START, 100, None, 0.0) + sets_for(1004, START, 100, STEP_DAY, 0.05))
    write_store(tmp_path / "store", "spacetrack_gp", rows)
    return tmp_path / "store"


# --------------------------------------------------------------------------------------------- thresholds
def test_threshold_table_holds_the_accepted_values():
    bands, version = ohp.load_thresholds()
    assert set(bands) == set(ohp.CLASSES)
    assert (bands["LEO < 650 km"].k, bands["LEO 650-1000 km"].k, bands["LEO 1000-2000 km"].k) == (200, 75.8, 500)
    assert {c: b.show for c, b in bands.items()} == {
        "LEO < 650 km": "always", "LEO 650-1000 km": "always", "LEO 1000-2000 km": "always",
        "MEO": "never", "GEO": "never", "HEO": "by_year"}
    assert all(b.min_precision == 0.90 for b in bands.values())
    assert len(version) == 12 and version == ohp.load_thresholds()[1]


def test_heo_is_shown_only_in_years_at_90_percent():
    bands, _ = ohp.load_thresholds()
    heo, meo, leo = bands["HEO"], bands["MEO"], bands["LEO < 650 km"]
    assert (heo.shown_in(2025), heo.shown_in(2026), heo.shown_in(2027)) == (True, False, False)
    assert not meo.shown_in(2025)        # "never" wins over a good year
    assert leo.shown_in(2004) and leo.shown_in(2030)   # "always" from calibrated_from
    # before calibrated_from, "always" goes by the per-year table: 1990 at 90% on 150 held-out objects; 1991 at 85%;
    # 1992 at 95% on 60 held-out objects (too few); 1980 not measured
    assert [leo.shown_in(y) for y in (1990, 1991, 1992, 1980)] == [True, False, False, False]
    assert heo.figures_for(2025) == (0.04, 0.5, 0.92, 2025) and heo.figures_for(2027) == (0.058, 0.49, 0.88, None)
    assert leo.figures_for(2026) == (0.062, 2.29, 0.97, None)   # no measured row in this synthetic table: pooled


def test_the_version_changes_with_the_per_year_table(tables):
    v1 = ohp.load_thresholds()[1]
    (tables / ohp.PRECISION_BY_YEAR_CSV).write_text(PRECISION_ROWS.replace("0.8800", "0.9100"), encoding="utf-8")
    bands, v2 = ohp.load_thresholds()
    assert v1 != v2 and bands["HEO"].shown_in(2026)


def test_shown_condition_follows_the_tables():
    bands, _ = ohp.load_thresholds()
    con = duckdb.connect()
    con.execute("create table e as select * from (values ('HEO', TIMESTAMP '2025-06-01'), "
                "('HEO', TIMESTAMP '2026-06-01'), ('MEO', TIMESTAMP '2025-06-01'), ('GEO', TIMESTAMP '2025-06-01'), "
                "('LEO 650-1000 km', TIMESTAMP '2026-06-01'), ('LEO < 650 km', TIMESTAMP '1990-06-01'), "
                "('LEO < 650 km', TIMESTAMP '1991-06-01'), ('LEO < 650 km', TIMESTAMP '1992-06-01'), "
                "('LEO 650-1000 km', TIMESTAMP '1995-06-01')) as v(orbit_class, window_end)")
    got = con.execute(f"select orbit_class, year(window_end) from e where {ohp.shown_sql(bands)} order by all").fetchall()
    assert got == [("HEO", 2025), ("LEO 650-1000 km", 2026), ("LEO < 650 km", 1990)]


def test_threshold_table_fails_closed(tmp_path, tables):
    bad = tables / "t.csv"
    text = (tables / "manoeuvre_thresholds.csv").read_text(encoding="utf-8").splitlines()
    bad.write_text("\n".join(text[:-1]) + "\n", encoding="utf-8")   # HEO missing
    with pytest.raises(ValueError, match="missing classes HEO"):
        ohp.load_thresholds(bad)
    (tables / ohp.PRECISION_BY_YEAR_CSV).write_text(PRECISION_ROWS.splitlines()[0] + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no rows for HEO"):   # by_year with no measured years
        ohp.load_thresholds()
    (tables / ohp.PRECISION_BY_YEAR_CSV).unlink()
    with pytest.raises(FileNotFoundError):
        ohp.load_thresholds()
    assert ohp.load_thresholds(require_years=False)[0]["HEO"].shown_in(2025) is False   # the bootstrap's view


def test_recent_manoeuvres_state_the_measured_rate_of_the_year(store, tables):
    """Owner, 18 Dec 2026: LEO < 650 km keeps k = 200 and the page states the measured false-alarm rate. With a
    measured 2026 row, the recent-manoeuvres file carries that row's figures and year."""
    (tables / ohp.PRECISION_BY_YEAR_CSV).write_text(
        PRECISION_ROWS + "LEO < 650 km,2026,15106,32789,591,71,0.1201,2.1706,0.9447\n", encoding="utf-8")
    con = _detect(store, [(2026, 9), (2026, 10), (2026, 11), (2026, 12)])
    bands, version = ohp.load_thresholds()
    doc = ohp.recent_manoeuvres_doc(con, bands, now=datetime(2026, 12, 5, tzinfo=timezone.utc), generated_at="g",
                                    run_id="r", thresholds_version=version)
    leo = next(b for b in doc["bands"] if b["orbit_class"] == "LEO < 650 km")
    assert leo == {"orbit_class": "LEO < 650 km", "false_per_object_year": 0.1201, "payload_per_object_year": 2.1706,
                   "precision": 0.9447, "measured_year": 2026}
    assert bands["LEO < 650 km"].k == 200   # k unchanged: the rate is stated, not re-tuned


def test_real_reference_tables_follow_d092():
    """The committed per-year table (measured by the bootstrap) exists, and HEO is shown exactly in its years at 90%."""
    bands, _ = ohp.load_thresholds(REAL_THRESHOLDS)
    heo = bands["HEO"]
    assert heo.years, "pipeline/reference/manoeuvre_precision_by_year.csv has no HEO rows"
    for b in bands.values():
        if b.show == "never":
            continue
        assert {y for y, *_ in b.years if b.shown_in(y) and y < b.calibrated_from} == \
            {y for y, _, _, p, n in b.years if p >= 0.90 and n >= 100 and y < b.calibrated_from}
    import csv   # precision = 1 - false / payload, recomputed from the raw counts (independent of the module)
    for r in csv.DictReader(REAL_THRESHOLDS.with_name(ohp.PRECISION_BY_YEAR_CSV).read_text(encoding="utf-8").splitlines()):
        false = int(float(r["heldout_events"])) / int(r["heldout_objects"])
        payload = int(float(r["payload_events"])) / int(r["payload_objects"])
        assert float(r["precision"]) == pytest.approx(1 - false / payload, abs=6e-5), r   # 4-decimal rounding
    assert {y for y, *_ in heo.years if heo.shown_in(y)} == {y for y, _, _, p, n in heo.years if p >= 0.90 and n >= 100}
    # the figures the page states for LEO < 650 km in 2026 (owner, 18 Dec 2026)
    assert bands["LEO < 650 km"].figures_for(2026) == (0.1201, 2.1706, 0.9447, 2026)


def test_no_manoeuvre_before_2004_is_published():
    """The committed tables (owner, 19 Dec 2026: earlier years deferred to #200): no band has a measured year before
    2004, so no manoeuvre before 2004 passes the condition the frozen and recent-manoeuvres files are written with;
    2004 onwards is as before (LEO always; HEO in its 90% years; MEO and GEO never)."""
    bands, _ = ohp.load_thresholds(REAL_THRESHOLDS)
    assert all(y >= 2004 for b in bands.values() for y, *_ in b.years)
    assert not any(b.shown_in(y) for b in bands.values() for y in range(1957, 2004))
    con = duckdb.connect()
    rows = [(c, y) for c in ohp.CLASSES for y in (1959, 1990, 2003, 2004, 2015, 2026)]
    con.execute("create table e as select * from (values " + ", ".join(
        f"('{c}', TIMESTAMP '{y}-06-01')" for c, y in rows) + ") as v(orbit_class, window_end)")
    got = con.execute(f"select orbit_class, year(window_end) from e where {ohp.shown_sql(bands)} order by all").fetchall()
    assert got == sorted([(c, y) for c in ("LEO < 650 km", "LEO 650-1000 km", "LEO 1000-2000 km")
                          for y in (2004, 2015, 2026)] + [("HEO", 2015)])


# --------------------------------------------------------------------------------------------- precedence, daily
def test_precedence_drops_satchecker_for_years_the_yearly_files_hold(tmp_path):
    t = datetime(2026, 3, 1, 6)
    base = {"ECCENTRICITY": 0.001, "INCLINATION": 51.6, "MEAN_MOTION": 15.5, "APOAPSIS": 420.0, "PERIAPSIS": 410.0}
    write_store(tmp_path, "spacetrack_gp_history", [{"NORAD_CAT_ID": 1, "EPOCH": t, "SEMIMAJOR_AXIS": 6800.0, **base}])
    write_store(tmp_path, "satchecker_spacetrack", [
        {"NORAD_CAT_ID": 1, "EPOCH": t + timedelta(hours=5), "SEMIMAJOR_AXIS": 6801.0, **base},   # same year: dropped
        {"NORAD_CAT_ID": 2, "EPOCH": t, "SEMIMAJOR_AXIS": 6802.0, **base},                         # kept
        {"NORAD_CAT_ID": 85000, "EPOCH": t, "SEMIMAJOR_AXIS": 6803.0, **base}])                    # analyst: left out
    write_store(tmp_path, "spacetrack_gp", [{"NORAD_CAT_ID": 2, "EPOCH": t, "SEMIMAJOR_AXIS": 6900.0, **base}])
    con = duckdb.connect()
    assert ohp.load_sets(con, tmp_path, [(2026, 3)]) == 2
    got = con.execute("select satcat_id, a, src from sets order by satcat_id").fetchall()
    assert got == [(1, 6800.0, "spacetrack_gp_history"), (2, 6900.0, "spacetrack_gp")]   # capture beats SatChecker


def test_daily_summary_matches_plain_python(store):
    con = duckdb.connect()
    ohp.load_sets(con, store, [(2026, 9)])
    ohp.build_daily(con)
    rows = [r for r in sets_for(1001, START, 100, STEP_DAY, 2.0) if r["EPOCH"].date() == date(2026, 9, 3)]
    want = (sum((r["APOAPSIS"] + r["PERIAPSIS"]) / 2 for r in rows) / len(rows), min(r["PERIAPSIS"] for r in rows),
            max(r["APOAPSIS"] for r in rows), sum(r["INCLINATION"] for r in rows) / len(rows), len(rows))
    got = con.execute("select mean_height_km, min_perigee_km, max_apogee_km, mean_inclination_deg, sets from daily "
                      "where satcat_id = 1001 and day = '2026-09-03'").fetchone()
    assert got[4] == want[4] == 2
    assert got[:4] == pytest.approx(want[:4], abs=1e-9)
    assert con.execute("select count(*) from daily where day < '2026-09-01' or day > '2026-09-30'").fetchone()[0] == 0


# --------------------------------------------------------------------------------------------- detection
def _detect(store, months, detect_from=None):
    con = duckdb.connect()
    bands, _ = ohp.load_thresholds()
    cat = catalogue(con)
    con.execute(f"create table catalogue as {cat}")
    ohp.load_sets(con, store, months)
    ohp.build_noise(con)
    ohp.detect(con, bands, catalogue="catalogue", detect_from=detect_from)
    return con


def test_a_two_km_raise_of_a_payload_is_one_event_with_d092_window_and_size(store):
    con = _detect(store, [(2026, 9), (2026, 10), (2026, 11), (2026, 12)])
    events = con.execute("select satcat_id, orbit_class, window_start, window_end, height_change_km, trigger "
                         "from events order by satcat_id").fetchall()
    assert [e[0] for e in events] == [1001]   # not the debris (1002), the quiet payload (1003) or the 50 m step (1004)
    sid, cls, start, end, size, trigger = events[0]
    first_new = START + timedelta(days=STEP_DAY)           # the first set at the new height
    last_old = first_new - timedelta(hours=12)             # the last set at the old height
    assert (cls, end, start) == ("LEO < 650 km", first_new, last_old - timedelta(hours=24))
    assert size == pytest.approx(2.0, abs=0.01)            # median of 3 after minus 3 before, decay removed
    assert trigger == "height"


def test_detect_from_keeps_only_later_events(store):
    con = _detect(store, [(2026, 9), (2026, 10), (2026, 11), (2026, 12)], detect_from=datetime(2026, 11, 20))
    assert con.execute("select count(*) from events").fetchone()[0] == 0


# --------------------------------------------------------------------------------------------- app files
def _unbr(p: Path) -> dict:
    return json.loads(brotli.decompress(p.read_bytes()))


def test_frozen_file_has_days_to_through_and_its_manoeuvres(store, tmp_path):
    con = _detect(store, [(2026, 9), (2026, 10), (2026, 11), (2026, 12)])
    ohp.load_sets(con, store, [(2026, 9), (2026, 10), (2026, 11), (2026, 12)])
    ohp.build_daily(con)
    out = tmp_path / "out"
    res = ohp.write_frozen(con, out, through=date(2026, 11, 30), generated_at="2026-12-18T00:00:00Z",
                           thresholds_version="abc", bands=ohp.load_thresholds()[0], buckets=4)
    assert res["files"] == 4
    doc = _unbr(out / "frozen" / "1001.json.br")
    days = doc["days"]["day"]
    assert days[0] == "2026-09-01" and days[-1] == "2026-11-30" and len(days) == 91
    assert set(doc["days"]) == set(ohp.DAY_FIELDS)
    assert [m["window_end"] for m in doc["manoeuvres"]] == ["2026-11-10T00:00:00Z"]
    assert doc["attribution"] == ["Orbital data: USSPACECOM via Space-Track.org"]   # no SatChecker rows here
    assert doc["caution"] == ohp.CAUTION and doc["through"] == "2026-11-30"
    assert _unbr(out / "frozen" / "1003.json.br")["manoeuvres"] == []


def test_frozen_files_leave_out_hidden_bands_and_years(store, tmp_path):
    """HEO only in its 90% years; GEO and MEO never; LEO < 650 km from 2004 (unchanged), and before 2004 only in a
    measured year at 90% (none in the committed table yet, #200: test_no_manoeuvre_before_2004_is_published). The
    frozen files are what the app serves."""
    con = duckdb.connect()
    ohp.load_sets(con, store, [(2026, 9)])
    ohp.build_daily(con)
    ohp.create_events_table(con, "ev")
    for cls, when in [("HEO", "2025-03-01"), ("HEO", "2026-09-05"), ("GEO", "2026-09-05"), ("MEO", "2025-03-01"),
                      ("LEO < 650 km", "1991-06-01"), ("LEO < 650 km", "2003-12-31"), ("LEO < 650 km", "2004-01-15"),
                      ("HEO", "1995-03-01")]:
        con.execute(f"insert into ev (satcat_id, orbit_class, window_start, window_end) values "
                    f"(1001, '{cls}', TIMESTAMP '{when}' - interval 1 day, TIMESTAMP '{when}')")
    out = tmp_path / "out"
    ohp.write_frozen(con, out, through=date(2026, 9, 30), generated_at="g", thresholds_version="v",
                     bands=ohp.load_thresholds()[0], events="ev", buckets=2)
    doc = _unbr(out / "frozen" / "1001.json.br")
    got = sorted((m["window_end"], m["orbit_class"]) for m in doc["manoeuvres"])
    # HEO 2025 at 92% and LEO < 650 km 2004 kept; HEO 2026 (88%), GEO, MEO, LEO 1991 (85%), LEO 2003 and HEO 1995
    # (not measured) hidden
    assert got == [("2004-01-15T00:00:00Z", "LEO < 650 km"), ("2025-03-01T00:00:00Z", "HEO")]
    assert doc["days"]["day"]   # the height history itself is unaffected


def test_recent_blocks_are_all_written_and_hold_days_after(store, tmp_path):
    con = duckdb.connect()
    ohp.load_sets(con, store, [(2026, 12)])
    ohp.build_daily(con)
    out = tmp_path / "out"
    res = ohp.write_recent_blocks(con, out, after=date(2026, 11, 30), generated_at="g")
    assert res["files"] == 128 and len(list((out / "recent").glob("*.json.br"))) == 128
    block = _unbr(out / "recent" / f"{1001 % 128}.json.br")
    assert block["objects"]["1001"]["day"][0] == "2026-12-01"
    assert block["objects"]["1001"]["day"][-1] == "2026-12-09"   # 100 days from 1 Sep end on 9 Dec
    assert _unbr(out / "recent" / "0.json.br")["objects"] == {}


def test_recent_manoeuvres_are_payloads_in_shown_classes_in_the_last_30_days(store, tmp_path):
    con = _detect(store, [(2026, 9), (2026, 10), (2026, 11), (2026, 12)])
    bands, version = ohp.load_thresholds()
    now = datetime(2026, 12, 5, tzinfo=timezone.utc)
    doc = ohp.recent_manoeuvres_doc(con, bands, now=now, generated_at="g", run_id="r", thresholds_version=version)
    assert [(r["satcat_id"], r["object_name"], r["operator_group_name"]) for r in doc["records"]] == \
        [(1001, "RAISER", "OPERATOR A")]
    assert [b["orbit_class"] for b in doc["bands"]] == ["LEO < 650 km", "LEO 650-1000 km", "LEO 1000-2000 km"]
    assert doc["bands"][0]["false_per_object_year"] == 0.062 and doc["bands"][0]["measured_year"] is None
    later = ohp.recent_manoeuvres_doc(con, bands, now=now + timedelta(days=30), generated_at="g", run_id="r",
                                      thresholds_version=version)
    assert later["records"] == []   # 10 Nov is more than 30 days before 4 Jan
    out = tmp_path / "ds"
    ohp.write_dataset(doc, out, "recent_manoeuvres")
    assert json.loads(gzip.decompress((out / "recent_manoeuvres.json.gz").read_bytes())) == \
        json.loads(brotli.decompress((out / "recent_manoeuvres.json.br").read_bytes()))


def test_recent_manoeuvres_doc_matches_the_app_contract(store):
    jsonschema = pytest.importorskip("jsonschema")
    con = _detect(store, [(2026, 9), (2026, 10), (2026, 11), (2026, 12)])
    bands, version = ohp.load_thresholds()
    doc = ohp.recent_manoeuvres_doc(con, bands, now=datetime(2026, 12, 5, tzinfo=timezone.utc), generated_at="g",
                                    run_id="r", thresholds_version=version)
    schema = json.loads((Path(__file__).resolve().parents[3] / "app" / "contracts"
                         / "recent_manoeuvres.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(doc)


def test_files_are_byte_for_byte_repeatable(store, tmp_path):
    outs = []
    for n in range(2):
        con = duckdb.connect()
        ohp.load_sets(con, store, [(2026, 9), (2026, 10), (2026, 11)])
        ohp.build_daily(con)
        out = tmp_path / f"o{n}"
        ohp.write_frozen(con, out, through=date(2026, 11, 30), generated_at="g", thresholds_version="v",
                         bands=ohp.load_thresholds()[0], events=None, buckets=2)
        outs.append({p.name: p.read_bytes() for p in (out / "frozen").iterdir()})
    assert outs[0] == outs[1]


# --------------------------------------------------------------------------------------------- calibration
def test_calibration_counts_held_out_debris_and_payloads(tmp_path):
    """Held-out = debris or rocket bodies with odd NORAD numbers. 1005 (odd debris) has the same 2 km step as payload
    1001: a false alarm. 1007 (odd debris) is quiet; 1002 (even debris) is calibration, not held out."""
    rows = (sets_for(1001, START, 100, STEP_DAY, 2.0) + sets_for(1002, START, 100, STEP_DAY, 2.0)
            + sets_for(1003, START, 100, None, 0.0) + sets_for(1004, START, 100, STEP_DAY, 0.05)
            + sets_for(1005, START, 100, STEP_DAY, 2.0) + sets_for(1007, START, 100, None, 0.0))
    write_store(tmp_path / "cal", "spacetrack_gp", rows)
    con = duckdb.connect()
    con.execute("create table catalogue as select * from (values (1001, 'PAYLOAD'), (1002, 'DEBRIS'), "
                "(1003, 'PAYLOAD'), (1004, 'PAYLOAD'), (1005, 'DEBRIS'), (1007, 'ROCKET BODY')) as v(satcat_id, "
                "object_type)")
    months = [(2026, 9), (2026, 10), (2026, 11), (2026, 12)]
    bands, _ = ohp.load_thresholds()
    ohp.load_sets(con, tmp_path / "cal", months)
    ohp.build_noise(con)
    ohp.detect(con, bands, catalogue="catalogue")
    ohp.detect(con, bands, catalogue="catalogue", table="events_heldout", population="heldout")
    assert [r[0] for r in con.execute("select satcat_id from events_heldout").fetchall()] == [1005]
    ohp.calibrate_year(con, 2026)
    got = con.execute("select orbit_class, year, payload_objects, payload_events, heldout_objects, heldout_events "
                      "from calibration").fetchall()
    assert got == [("LEO < 650 km", 2026, 3, 1, 2, 1)]   # payloads 1001/1003/1004; held out 1005/1007
    ohp.write_parquet(con, "calibration", ohp.derived_path(tmp_path / "d", "calibration", 2026, 1))
    n = ohp.precision_table(con, tmp_path / "d", tmp_path / "d" / "p.csv")
    lines = (tmp_path / "d" / "p.csv").read_text(encoding="utf-8").splitlines()
    assert n == 1 and lines[1] == "LEO < 650 km,2026,3,1,2,1,0.5000,0.3333,-0.5000"   # 1 - 0.5 / (1/3)


def test_frozen_from_partitioned_daily_files_is_identical(store, tmp_path):
    """The monthly build streams the daily files through bucket partitions (partition_daily); the files it writes are
    byte for byte the ones written from an in-memory table."""
    con = duckdb.connect()
    ohp.load_sets(con, store, [(2026, 9), (2026, 10), (2026, 11)])
    ohp.build_daily(con)
    for m in (9, 10, 11):
        con.execute(f"create or replace temp table _d as select * from daily where month(day) = {m}")
        ohp.write_parquet(con, "_d", ohp.derived_path(tmp_path / "d", "daily", 2026, m))
    bands = ohp.load_thresholds()[0]
    ohp.write_frozen(con, tmp_path / "a", through=date(2026, 10, 31), generated_at="g", thresholds_version="v",
                     bands=bands, events=None, buckets=4)
    files = sorted((tmp_path / "d" / "daily").glob("year=*/month=*/daily.parquet"))
    parts = ohp.partition_daily(con, files, tmp_path / "p", through=date(2026, 10, 31), buckets=4)
    ohp.write_frozen(con, tmp_path / "b", through=date(2026, 10, 31), generated_at="g", thresholds_version="v",
                     bands=bands, events=None, buckets=4, daily_dir=parts)
    a = {p.name: p.read_bytes() for p in (tmp_path / "a" / "frozen").iterdir()}
    assert a == {p.name: p.read_bytes() for p in (tmp_path / "b" / "frozen").iterdir()} and len(a) == 4
    assert _unbr(tmp_path / "b" / "frozen" / "1001.json.br")["days"]["day"][-1] == "2026-10-31"


# --------------------------------------------------------------------------------------------- the stage
def test_stage_is_skipped_until_the_bootstrap_wrote_every_month(store, tmp_path):
    con = duckdb.connect()
    src = ohp.LocalStore(store, tmp_path / "derived")
    rep = ohp.run_stage(con, src, tmp_path / "out", catalogue_sql=catalogue(con),
                        now=datetime(2026, 12, 9, 6, tzinfo=timezone.utc), run_id="r", published_through=None,
                        first_month=(2026, 9), mode="monthly")
    assert rep["stage_status"] == "skipped" and "bootstrap" in rep["reason"]
    assert not (tmp_path / "out" / "index.json").exists()
    rep = ohp.run_stage(con, src, tmp_path / "out", catalogue_sql=catalogue(con),
                        now=datetime(2026, 12, 9, 6, tzinfo=timezone.utc), run_id="r", published_through=None,
                        first_month=(2026, 9))
    assert rep["stage_status"] == "skipped" and "monthly job" in rep["reason"]   # recent mode needs a build


def test_stage_after_bootstrap_builds_derived_frozen_recent_and_index(store, tmp_path):
    con = duckdb.connect()
    src = ohp.LocalStore(store, tmp_path / "derived")
    cat = catalogue(con)
    ohp.bootstrap(con, src, (2026, 9), (2026, 10), catalogue_sql=cat, log=lambda *_: None)
    out = tmp_path / "out"
    rep = ohp.run_stage(con, src, out, catalogue_sql=cat, now=datetime(2026, 12, 9, 6, tzinfo=timezone.utc),
                        run_id="r1", published_through=None, first_month=(2026, 9), mode="monthly")
    assert rep["stage_status"] == "ok" and rep["frozen_through"] == "2026-11-30"
    assert rep["daily_month_built"] == rep["noise_built"] == rep["events_month_built"] == "2026-11"
    new = (tmp_path / "derived" / ohp.NEW_DERIVED_LIST).read_text(encoding="utf-8").split()
    assert new == ["daily/year=2026/month=11/daily.parquet", "noise/2026-11.parquet",
                   "manoeuvre_events/year=2026/month=11/events.parquet"]
    assert rep["frozen"]["files"] == 4 and rep["recent"]["files"] == 128
    assert _unbr(out / "frozen" / "1001.json.br")["manoeuvres"][0]["window_end"] == "2026-11-10T00:00:00Z"
    index = json.loads((out / "index.json").read_text(encoding="utf-8"))
    assert index["frozen_through"] == "2026-11-30" and index["frozen_rebuilt"] is True
    assert "recent_manoeuvres.json.br" in index["files_this_run"]
    assert not any(f.startswith("frozen/") for f in index["files_this_run"])   # kept small for the app
    assert (index["frozen_files"], index["frozen_bytes"]) == (rep["frozen"]["files"], rep["frozen"]["bytes"])
    rm = json.loads(brotli.decompress((out / "recent_manoeuvres.json.br").read_bytes()))
    assert [r["satcat_id"] for r in rm["records"]] == [1001]

    assert (tmp_path / "derived" / ohp.PRECISION_BY_YEAR_CSV).exists()   # the bootstrap wrote its per-year table

    # a 6-hourly run in the same month (recent mode): nothing derived, no frozen files, recent files again
    out2 = tmp_path / "out2"
    rep2 = ohp.run_stage(con, src, out2, catalogue_sql=cat, now=datetime(2026, 12, 9, 12, tzinfo=timezone.utc),
                         run_id="r2", published_through=date(2026, 11, 30), first_month=(2026, 9))
    assert "frozen" not in rep2 and "daily_month_built" not in rep2 and not (out2 / "frozen").exists()
    assert json.loads((out2 / "index.json").read_text(encoding="utf-8"))["frozen_rebuilt"] is False


# --------------------------------------------------------------------------------------------- run_pipeline's stage
def _run_pipeline_module():
    import types
    sys.modules.setdefault("requests", types.ModuleType("requests"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import run_pipeline
    return run_pipeline


def _live_db(path: Path) -> None:
    con = duckdb.connect(str(path))
    con.execute("create schema marts")
    con.execute("create table marts.fct__satellite_master (satcat_id integer, object_type varchar, "
                "object_name varchar, operator_group_name varchar, owner_country varchar)")
    con.execute(f"insert into marts.fct__satellite_master values {', '.join(map(repr, CATALOGUE_ROWS))}"
                .replace("None", "null"))
    con.close()


def test_pipeline_stage_is_skipped_and_publishes_nothing_until_the_bootstrap(store, tmp_path, monkeypatch):
    rp = _run_pipeline_module()
    from sattrack_ingest import config
    monkeypatch.delenv("SATTRACK_S3_BUCKET", raising=False)
    monkeypatch.setattr(rp, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "ORBIT_HISTORY_DIR", store)
    _live_db(tmp_path / "live.duckdb")
    monkeypatch.setattr(rp, "LIVE_DB", tmp_path / "live.duckdb")
    stage = rp.orbit_history_products_stage("run_x", mode="monthly")
    assert stage["stage"] == "orbit_history_products" and stage["status"] == "skipped"
    assert "bootstrap" in stage["reason"] and not (tmp_path / "data" / "app_history" / "index.json").exists()
    stage = rp.orbit_history_products_stage("run_x")   # the 6-hourly default: recent mode
    assert stage["status"] == "skipped" and "monthly job" in stage["reason"]


def test_pipeline_stage_runs_after_the_bootstrap(store, tmp_path, monkeypatch):
    rp = _run_pipeline_module()
    from sattrack_ingest import config
    monkeypatch.delenv("SATTRACK_S3_BUCKET", raising=False)
    monkeypatch.setattr(rp, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(rp, "ORBIT_HISTORY_FIRST_MONTH", (2026, 9))
    monkeypatch.setattr(config, "ORBIT_HISTORY_DIR", store)
    _live_db(tmp_path / "live.duckdb")
    monkeypatch.setattr(rp, "LIVE_DB", tmp_path / "live.duckdb")

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 9, 6, tzinfo=timezone.utc)
    monkeypatch.setattr(rp, "datetime", Clock)
    con = duckdb.connect()
    ohp.bootstrap(con, ohp.LocalStore(store, tmp_path / "data" / "orbit_history_derived"), (2026, 9), (2026, 10),
                  catalogue_sql=catalogue(con), log=lambda *_: None)
    stage = rp.orbit_history_products_stage("run_x", mode="monthly")
    assert stage["status"] == "ok", stage
    assert stage["rows"]["frozen_through"] == "2026-11-30" and stage["rows"]["frozen"]["files"] == 4
    assert (tmp_path / "data" / "app_history" / "index.json").exists()

    # what was published is what the next 6-hourly run (recent mode) builds on: recent part only
    import shutil
    shutil.copytree(tmp_path / "data" / "app_history", tmp_path / "data" / "app_history_published")
    stage = rp.orbit_history_products_stage("run_y")
    assert stage["status"] == "ok", stage
    assert stage["rows"]["mode"] == "recent" and "frozen" not in stage["rows"]
    assert not (tmp_path / "data" / "app_history" / "frozen").exists()
    assert json.loads((tmp_path / "data" / "app_history" / "index.json").read_text())["frozen_through"] == "2026-11-30"


def test_monthly_script_builds_from_the_fetched_cache(store, tmp_path, monkeypatch, capsys):
    """scripts/orbit_history_monthly.py build: works only from the cache `fetch` filled (no AWS), prints one summary
    line without object ids, and exits 0 only for an ok build."""
    import shutil
    rp = _run_pipeline_module()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import orbit_history_monthly as monthly
    data = tmp_path / "data"
    monkeypatch.setattr(rp, "DATA_DIR", data)
    monkeypatch.setattr(rp, "ORBIT_HISTORY_FIRST_MONTH", (2026, 9))
    _live_db(tmp_path / "live.duckdb")
    monkeypatch.setattr(rp, "LIVE_DB", tmp_path / "live.duckdb")
    cache = data / "orbit_history_cache"
    shutil.copytree(store, cache / "store")
    (cache / monthly.PLANS["monthly"]).write_text(json.dumps({"now": "2026-12-09T06:00:00+00:00", "published_through": None}))
    assert monthly.build() == 1   # the bootstrap's files are not there: skipped, so the workflow fails
    assert "not in the store" in capsys.readouterr().out
    con = duckdb.connect()
    ohp.bootstrap(con, ohp.LocalStore(cache / "store", cache / "_derived"), (2026, 9), (2026, 10),
                  catalogue_sql=catalogue(con), log=lambda *_: None)
    assert monthly.build() == 0
    line = capsys.readouterr().out.strip()
    assert line.startswith("orbit history monthly build: ok") and "frozen files=4" in line and "1001" not in line
    assert json.loads((data / "app_history_report.json").read_text())["status"] == "ok"
    assert (data / "app_history" / "index.json").exists()


def test_recent_stage_runs_from_the_prefetched_cache_without_the_store(store, tmp_path, monkeypatch):
    """pipeline.yml runs `orbit_history_monthly.py fetch --mode recent` before the long run (its credentials have
    expired by step 9). Step 9 then reads only that cache and the plan's clock and published build: no store, no S3."""
    import shutil
    rp = _run_pipeline_module()
    from sattrack_ingest import config
    data = tmp_path / "data"
    monkeypatch.setattr(rp, "DATA_DIR", data)
    monkeypatch.setattr(rp, "ORBIT_HISTORY_FIRST_MONTH", (2026, 9))
    monkeypatch.setenv("SATTRACK_S3_BUCKET", "would-fail-if-used")
    monkeypatch.setattr(config, "ORBIT_HISTORY_DIR", tmp_path / "no-store-here")
    _live_db(tmp_path / "live.duckdb")
    monkeypatch.setattr(rp, "LIVE_DB", tmp_path / "live.duckdb")
    cache = data / "orbit_history_cache"
    shutil.copytree(store, cache / "store")
    con = duckdb.connect()
    ohp.bootstrap(con, ohp.LocalStore(cache / "store", cache / "_derived"), (2026, 9), (2026, 10),
                  catalogue_sql=catalogue(con), log=lambda *_: None)
    built = rp.orbit_history_products_stage("m", mode="monthly", src=ohp.LocalStore(cache / "store", cache / "_derived"),
                                            published=None, now=datetime(2026, 12, 9, 6, tzinfo=timezone.utc))
    assert built["status"] == "ok", built
    (cache / "recent_plan.json").write_text(json.dumps({"now": "2026-12-10T06:00:00+00:00",
                                                        "published_through": "2026-11-30"}))
    stage = rp.orbit_history_products_stage("run_z")
    assert stage["status"] == "ok", stage
    assert stage["rows"]["mode"] == "recent" and "frozen" not in stage["rows"]
    index = json.loads((data / "app_history" / "index.json").read_text())
    assert index["frozen_through"] == "2026-11-30" and index["generated_at"].startswith("2026-12-10")
