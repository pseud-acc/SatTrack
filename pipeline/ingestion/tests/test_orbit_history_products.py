"""Orbit history and manoeuvre products (D-102, D-092, D-106): sattrack_ingest.orbit_history_products.

No network and no S3: a tiny store is written under tmp_path. Expected values come from plain Python over the same
synthetic element sets, never from the module's own helpers. What is checked:
  * the threshold table: every class once, the accepted values (D-092 "Accepted, 17 Dec 2026"), a stable version;
  * D-096 precedence: a SatChecker row is dropped for an object-year the yearly files hold; one row per epoch;
    analyst objects (80000-89999) left out;
  * the daily summary: mean height ((apogee + perigee) / 2), lowest perigee, highest apogee, mean inclination, sets;
  * detection (K3): a 2 km raise of a quiet payload is one event with the window and size D-092 defines; the same
    raise on debris is not an event; a quiet payload has none; a step below k x sigma is not an event;
  * the app files: frozen per object (days to `through`, its manoeuvres, credits), the 128 recent blocks (every
    block written), recent manoeuvres (payloads, shown classes, last 30 days, bands' false rates), index last;
  * determinism: the same inputs give the same bytes;
  * the stage: skipped until the daily product is complete; then derived files are listed for create-only upload.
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
    assert [c for c, b in bands.items() if b.shown] == ["LEO < 650 km", "LEO 650-1000 km", "LEO 1000-2000 km"]
    assert bands["GEO"].shown is False and bands["MEO"].shown is False and bands["HEO"].shown is False
    assert len(version) == 12 and version == ohp.load_thresholds()[1]


def test_threshold_table_fails_closed(tmp_path):
    bad = tmp_path / "t.csv"
    text = ohp.THRESHOLDS_CSV.read_text(encoding="utf-8").splitlines()
    bad.write_text("\n".join(text[:-1]) + "\n", encoding="utf-8")   # HEO missing
    with pytest.raises(ValueError, match="missing classes HEO"):
        ohp.load_thresholds(bad)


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
                           thresholds_version="abc", buckets=4)
    assert res["files"] == 4
    doc = _unbr(out / "frozen" / "1001.json.br")
    days = doc["days"]["day"]
    assert days[0] == "2026-09-01" and days[-1] == "2026-11-30" and len(days) == 91
    assert set(doc["days"]) == set(ohp.DAY_FIELDS)
    assert [m["window_end"] for m in doc["manoeuvres"]] == ["2026-11-10T00:00:00Z"]
    assert doc["attribution"] == ["Orbital data: USSPACECOM via Space-Track.org"]   # no SatChecker rows here
    assert doc["caution"] == ohp.CAUTION and doc["through"] == "2026-11-30"
    assert _unbr(out / "frozen" / "1003.json.br")["manoeuvres"] == []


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
    assert doc["bands"][0]["false_per_object_year"] == 0.062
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
                         events=None, buckets=2)
        outs.append({p.name: p.read_bytes() for p in (out / "frozen").iterdir()})
    assert outs[0] == outs[1]


# --------------------------------------------------------------------------------------------- the stage
def test_stage_is_skipped_until_the_bootstrap_wrote_every_month(store, tmp_path):
    con = duckdb.connect()
    src = ohp.LocalStore(store, tmp_path / "derived")
    rep = ohp.run_stage(con, src, tmp_path / "out", catalogue_sql=catalogue(con),
                        now=datetime(2026, 12, 9, 6, tzinfo=timezone.utc), run_id="r", published_through=None,
                        first_month=(2026, 9))
    assert rep["stage_status"] == "skipped" and "bootstrap" in rep["reason"]
    assert not (tmp_path / "out").exists()


def test_stage_after_bootstrap_builds_derived_frozen_recent_and_index(store, tmp_path):
    con = duckdb.connect()
    src = ohp.LocalStore(store, tmp_path / "derived")
    cat = catalogue(con)
    ohp.bootstrap(con, src, (2026, 9), (2026, 10), catalogue_sql=cat, log=lambda *_: None)
    out = tmp_path / "out"
    rep = ohp.run_stage(con, src, out, catalogue_sql=cat, now=datetime(2026, 12, 9, 6, tzinfo=timezone.utc),
                        run_id="r1", published_through=None, first_month=(2026, 9))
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
    rm = json.loads(brotli.decompress((out / "recent_manoeuvres.json.br").read_bytes()))
    assert [r["satcat_id"] for r in rm["records"]] == [1001]

    # the next run in the same month: nothing derived is rebuilt, no frozen files, recent files again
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


def test_pipeline_stage_warns_and_publishes_nothing_until_the_bootstrap(store, tmp_path, monkeypatch):
    rp = _run_pipeline_module()
    from sattrack_ingest import config
    monkeypatch.delenv("SATTRACK_S3_BUCKET", raising=False)
    monkeypatch.setattr(rp, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "ORBIT_HISTORY_DIR", store)
    _live_db(tmp_path / "live.duckdb")
    monkeypatch.setattr(rp, "LIVE_DB", tmp_path / "live.duckdb")
    stage = rp.orbit_history_products_stage("run_x")
    assert stage["stage"] == "orbit_history_products" and stage["status"] == "warn"
    assert "bootstrap" in stage["reason"] and not (tmp_path / "data" / "app_history" / "index.json").exists()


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
    stage = rp.orbit_history_products_stage("run_x")
    assert stage["status"] == "ok", stage
    assert stage["rows"]["frozen_through"] == "2026-11-30"
    assert (tmp_path / "data" / "app_history" / "index.json").exists()
