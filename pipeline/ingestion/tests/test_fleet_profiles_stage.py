"""scripts/fleet_profiles_stage.py: its inputs from small made-up stores and warehouses, the manifest, and the facts check."""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import sys
from datetime import date, datetime
from pathlib import Path

import duckdb
import pytest

np = pytest.importorskip("numpy")
PIPELINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PIPELINE / "ingestion"))
spec = importlib.util.spec_from_file_location("fleet_profiles_stage", PIPELINE / "scripts" / "fleet_profiles_stage.py")
fps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fps)
TODAY = date(2026, 12, 28)


@pytest.fixture
def con(tmp_path):
    """A warehouse with four payloads (1 to 4) and a rocket stage (9), attached; payload 3 is only in Space-Track's list."""
    db = tmp_path / "wh.duckdb"
    with duckdb.connect(str(db)) as c:
        c.execute("create schema intermediate; create schema marts")
        c.execute("""create table intermediate.int__jsr__satellite_catalogue as select * from (values
            ('00001', 'P', date '2020-01-01', null::date, 'BUS-A'), ('00002', 'P', date '2020-01-01', null, ' '),
            ('00004', 'P', date '2020-01-01', date '2021-01-01', null), ('00009', 'R', date '2020-01-01', null, 'STAGE'))
            t(satcat_ref, sat_type_class, gcat_launch_date, phase_end_date, bus)""")
        c.execute("create table marts.fct__satellite_master as select 3 as satcat_id, 'PAYLOAD' as object_type")
        c.execute("create table marts.dim__launch_site as select 'CC' as site_code, 'Canaveral' as site_display_name")
        c.execute("create table marts.fct__launch_event as select '2020-001' as launch_tag, 'Falcon 9' as launch_vehicle_type, 'CC' as site_code")
    con = duckdb.connect()
    con.execute("set timezone='UTC'")
    fps.load_payloads(con, db)
    yield con
    con.close()


def keep(con, store, source, month, rows):
    """rows: (NORAD_CAT_ID, EPOCH, MEAN_MOTION) in the store's own columns."""
    path = store / source / f"year={month[:4]}" / f"month={month[5:]}" / "x.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    values = ", ".join(f"({i}, timestamp '{e}', {n}, 0.001, 53.0, 10.0, 20.0, 30.0, 0.0001)" for i, e, n in rows)
    con.execute(f"copy (select * from (values {values}) t(NORAD_CAT_ID, EPOCH, MEAN_MOTION, ECCENTRICITY, INCLINATION, "
                f"RA_OF_ASC_NODE, ARG_OF_PERICENTER, MEAN_ANOMALY, BSTAR)) to '{path.as_posix()}' (format parquet)")


def test_only_quarters_whose_first_week_is_over_newest_first():
    assert fps.quarter_starts(date(2026, 10, 7))[:2] == [date(2026, 7, 1), date(2026, 4, 1)]
    assert fps.quarter_starts(date(2026, 10, 8))[0] == date(2026, 10, 1)
    assert fps.quarter_starts(TODAY)[-1] == date(2005, 1, 1)


def test_past_orbits_come_from_the_nearest_set_and_are_kept_once(con, tmp_path):
    src = fps.ohp.LocalStore(tmp_path / "store", tmp_path / "derived")
    keep(con, src.store, "satchecker_spacetrack", "2026-10", [(1, "2026-10-03 00:00", 15.3), (1, "2026-10-01 06:00", 15.1),
                                                              (2, "2026-10-09 00:00", 15.2), (9, "2026-10-01 00:00", 14.0), (3, "2026-10-02 00:00", 15.4)])
    keep(con, src.store, "spacetrack_gp", "2026-11", [(1, "2026-11-27 12:00", 15.5), (2, "2026-11-20 00:00", 15.6)])
    out = tmp_path / "sets.npz"
    report = fps.past_orbits(con, src, TODAY, out)
    assert report["made"] == ["2026-10-01"] and report["month_ago"] == "2026-11-28"
    with np.load(out) as z:
        assert list(z["days"]) == ["2026-10-01", "2026-11-28"] and list(z["from_satchecker"]) == [True, False]
        # the rocket stage is left out, and so is a set from after the first week
        assert list(zip(z["day_index"], z["satcat_id"], z["mean_motion"])) == [(0, 1, 15.1), (0, 3, 15.4), (1, 1, 15.5)]
        assert z["epoch"][0] == pytest.approx((datetime(2026, 10, 1, 6) - datetime(1949, 12, 31)).total_seconds() / 86400)
    listed = (src.derived / "_new_this_run.txt").read_text(encoding="utf-8").split()
    assert listed == ["quarter_starts/year=2026/month=10/quarter_starts.parquet"]
    assert fps.past_orbits(con, src, TODAY, out)["made"] == []            # written once
    assert (src.derived / "_new_this_run.txt").read_text(encoding="utf-8").split() == listed


def test_a_date_with_too_few_payloads_is_not_kept(con, tmp_path, monkeypatch):
    monkeypatch.setattr(fps, "MIN_SHARE", .9)      # 1 and 2 were up; only 1 has a set
    src = fps.ohp.LocalStore(tmp_path / "store", tmp_path / "derived")
    keep(con, src.store, "satchecker_spacetrack", "2026-10", [(1, "2026-10-01 06:00", 15.1)])
    report = fps.past_orbits(con, src, TODAY, tmp_path / "sets.npz")
    assert report == {"dates": 0} and not (tmp_path / "sets.npz").exists() and not src.derived.exists()


def test_without_the_launch_marts_only_rockets_sites_and_models_are_given(con):
    got = fps.gcat_records(con)
    assert got == {"launches": [{"launch_tag": "2020-001", "rocket": "Falcon 9", "site": "Canaveral"}], "buses": [{"satcat_id": 1, "bus": "BUS-A"}]}


def test_the_organisations_come_with_their_names(con, tmp_path):
    con.execute("detach live")
    with duckdb.connect(str(tmp_path / "wh.duckdb")) as c:
        c.execute("""create table marts.dim__org as select * from (values ('SPX', 'SpaceX', 'US', 'B'), ('NON', null, 'US', null), ('ESA', 'European Space Agency', 'I-ESA', 'C'))
            t(org_code, org_display_full_name, org_state_code, org_class)""")
    con.execute(f"attach '{(tmp_path / 'wh.duckdb').as_posix()}' as live (read_only)")
    assert fps.gcat_records(con)["organisations"] == [{"org_code": "ESA", "name": "European Space Agency", "country_code": "I-ESA", "org_class": "C"},
                                                      {"org_code": "SPX", "name": "SpaceX", "country_code": "US", "org_class": "B"}]


def test_the_launch_marts_give_failures_with_gcats_cause(con, tmp_path):
    con.execute("detach live")
    with duckdb.connect(str(tmp_path / "wh.duckdb")) as c:
        c.execute("""create table marts.fct__launch as select * from (values
            ('2020-001', timestamp '2020-01-01', 'Falcon 9', 'CC', 'Success', null, null::int, null::int),
            ('2024-129', timestamp '2024-07-12', 'Falcon 9', 'CC', 'Failure', 'Failure of stage n to restart for burn 2 or later', 2, null),
            ('2026-F07', timestamp '2026-11-15', 'Vulcan', 'XX', 'Failure', 'Failure, all details unknown', 1, null))
            t(launch_tag, launch_datetime, launch_vehicle_type, site_code, launch_outcome, launch_failure_meaning, launch_failure_stage, launch_failure_burn)""")
        c.execute("""create table marts.fct__launch_failed_payload as select * from (values
            ('F1', '2026-F07', 'P', 'Kuiper-1', 'Kuiper A', 'Kuiper', 'KUIP'), ('F2', '2026-F07', 'PX-D', 'Dummy', null, null, null),
            ('F3', '2026-F07', 'P', 'Kuiper-2', null, ' ', 'KUIP')) t(jcat, launch_tag, sat_type, gcat_name, pre_launch_name, bus, owner_code)""")
    con.execute(f"attach '{(tmp_path / 'wh.duckdb').as_posix()}' as live (read_only)")
    got = fps.gcat_records(con)
    assert [(r["launch_tag"], r["failed"], r["payloads"], r["cause"]) for r in got["launches"]] == [
        ("2020-001", False, 1, None), ("2024-129", True, None, "Failure of stage 2 to restart for burn 2 or later."), ("2026-F07", True, None, None)]
    assert got["failures"] == [{"launch_tag": "2026-F07", "launch_date": "2026-11-15", "rocket": "Vulcan", "site": "XX", "cause": None, "payloads": None,
                                "satellites": [{"names": ["Kuiper-1", "Kuiper A"], "bus": "Kuiper", "owner_code": "KUIP"},
                                               {"names": ["Kuiper-2"], "bus": None, "owner_code": "KUIP"}]}]


@pytest.mark.parametrize("meaning, stage, burn, words", [
    ("Separation failure or bad separation between stage n and stage n+1", 1, None, "Separation failure or bad separation between stage 1 and stage 2."),
    ("Failure in stage n, e.g S2 is failure in stage 2", 3, None, "Failure in stage 3."),
    ("Propulsion failure in burn m (m=2 or more) of stage n, early shutdown", 2, 2, "Propulsion failure in burn 2 of stage 2, early shutdown."),
    ("Underperformance during stage n", None, None, "Underperformance during a stage."), (None, 1, None, None)])
def test_gcats_cause_names_the_stage(meaning, stage, burn, words):
    assert fps.cause(meaning, stage, burn) == words


def test_the_dataset_joins_the_exports_manifest(tmp_path):
    made, app = tmp_path / "made", tmp_path / "app"
    made.mkdir(), app.mkdir()
    body = gzip.compress(json.dumps({"count": 39, "schema": 1}).encode())
    (made / "fleet_profiles.json.gz").write_bytes(body)
    (made / "fleet_profiles.json.br").write_bytes(b"br")
    first = {"file": "objects.json.gz", "rows": 1, "sha256": "x", "dataset": "objects", "schema": 1}
    (app / "manifest.json").write_text(json.dumps({"run_id": "r", "files": [first, {"file": "old", "dataset": "fleet_profiles"}]}), encoding="utf-8")
    assert fps.publish(made, app) == 39
    files = json.loads((app / "manifest.json").read_text(encoding="utf-8"))["files"]
    assert files[0] == first and [f["file"] for f in files[1:]] == ["fleet_profiles.json.br", "fleet_profiles.json.gz"]
    assert files[2]["sha256"] == hashlib.sha256(body).hexdigest() == hashlib.sha256((app / files[2]["file"]).read_bytes()).hexdigest()


def test_a_failed_step_is_a_warning_and_changes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["x", "--db", str(tmp_path / "none.duckdb"), "--app", str(tmp_path), "--work", str(tmp_path / "w")])
    assert fps.main() == 0
    stage = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert (stage["stage"], stage["status"], stage["warnings"]) == ("fleet_profiles", "warn", ["fleet_profiles:not_made_last_published_kept"])
    assert not (tmp_path / "manifest.json").exists()


# ---- app/config/fleet_facts.json against the run's own data ---------------------------------------------------------
def fleet(**more):
    return {"fleet_name": "Kuiper", "working": 60, "launches": [], "buses": [], "daily": [{"date": "2026-12-01", "working": 40}, {"date": "2026-12-27", "working": 60}]} | more


def reasons(facts, checked="2026-12-10", today="2026-12-28", **record):
    return fps.stale_facts({"checked_on": checked, "fleets": {"Kuiper": facts}}, [fleet(**record)], today).get("Kuiper", [])


def test_each_way_the_facts_can_fall_behind():
    assert reasons({}) == []
    assert reasons({"targets": [{"satellites": 100, "deadline": "2026"}]}) == []                 # 2026 isn't over
    assert reasons({"targets": [{"satellites": 100, "deadline": "2026-11"}]}) == ["target_date_passed"]
    assert reasons({"targets": [{"satellites": 100, "deadline": "2026-11", "deadline_meaning": "US licence, waived in June 2026"}]}) == []
    granted = {"decisions": [{"satellites": 100, "deadlines": [{"date": "2026-12-20"}]}]}
    assert reasons(granted) == ["licence_deadline_passed"] and reasons(granted, checked="2026-12-21") == []
    assert reasons({"targets": [{"satellites": 50, "deadline": None}]}) == ["more_working_than_planned"]
    assert reasons({"targets": [{"satellites": 24, "deadline": None}]}) == []                    # already so when checked
    assert reasons({"targets": [{"satellites": 50, "deadline": None}], "decisions": [{"satellites": 1000000}]}) == ["more_working_than_planned"]
    assert reasons({"approved_layers": [{"satellites": 30}, {"satellites": 31}]}) == []
    assert reasons({"bus_names": {"A": "First"}}, buses=[{"bus": "A"}, {"bus": None}, {"bus": "B"}]) == ["model_without_a_name"]
    flown = [{"rocket": "Atlas V 551", "launch_date": d} for d in ("2024-01-01", "2025-05-05", "2026-01-01")]
    assert reasons({"launch_bookings": [{"rocket": "Atlas V", "booked": 1}], "bookings_counted_from": "2025"}, launches=flown) == ["more_launched_than_booked"]
    assert reasons({"launch_bookings": [{"rocket": "Atlas V", "booked": 2}], "bookings_counted_from": "2025"}, launches=flown) == []


def test_a_fleet_without_an_entry_and_an_old_file_are_named_once():
    old = fps.stale_facts({"checked_on": "2026-06-01", "fleets": {"A": {}, "B": {"checked_on": "2026-06-01"}}},
                          [fleet(fleet_name=n) for n in ("A", "B", "New (one)")] + [fleet(fleet_name="SES", fleet_kind="operator")], "2026-12-28")
    assert fps.warning_lines(old) == ["fleet_facts:b:not_checked_for_180_days", "fleet_facts:new-one:no_entry", "fleet_facts:the-whole-file:not_checked_for_180_days"]


def test_the_run_report_lists_the_warnings():
    """runlog's lines for a stage's own warnings are read by .github/scripts/pipeline_report.py as warnings (D-037)."""
    from sattrack_ingest import runlog
    s = importlib.util.spec_from_file_location("pipeline_report", PIPELINE.parent / ".github" / "scripts" / "pipeline_report.py")
    report = importlib.util.module_from_spec(s)
    s.loader.exec_module(report)
    at = datetime(2026, 12, 28)
    text = runlog.render(run_id="run_x", command="c", trigger="t", git_sha=None, versions={}, started=at, finished=at, overall="ok", units={},
                         stages=[{"stage": "fleet_profiles", "status": "warn", "detail": "39 fleets", "warnings": ["fleet_facts:kuiper:target_date_passed"]}],
                         reports={}, row_changes=[])
    hits = [m.group(1, 2) for m in map(report.ISSUE.match, text.splitlines()) if m]
    assert hits == [("warn", "fleet_facts:kuiper:target_date_passed")]


def test_the_prefetch_asks_for_the_newest_missing_dates_only():
    asked = {}

    class Store:
        has_derived = staticmethod(lambda kind, y, m: (y, m) == (2026, 7))
        ensure_derived = staticmethod(lambda kind: asked.update(kind=kind))
        ensure_store = staticmethod(lambda months: asked.update(months=months))
    assert fps.prefetch(Store, datetime(2026, 12, 28)) == {"new_dates": 4}
    assert asked == {"kind": "quarter_starts", "months": [(2026, 10), (2026, 4), (2026, 1), (2025, 10)]}


def test_a_crashed_or_late_step_is_a_named_warning_in_the_run(monkeypatch):
    sys.path.insert(0, str(PIPELINE))
    pytest.importorskip("requests")      # not in the test environment; the pipeline's own has it
    import run_pipeline
    monkeypatch.setattr(run_pipeline, "FLEET_PROFILES_TIMEOUT_S", 0.01)
    stage = run_pipeline.fleet_profiles_stage()
    assert (stage["stage"], stage["status"], stage["warnings"]) == ("fleet_profiles", "warn", ["fleet_profiles:not_made_last_published_kept"])
    assert "timed out" in stage["detail"]
