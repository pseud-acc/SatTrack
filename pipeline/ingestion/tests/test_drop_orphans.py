"""run_pipeline.drop_orphans (phase 0 finding, D-047): tables no current model, source or seed owns are dropped before
the swap; seed tables (raw_sattrack, D-047) are declared like sources and survive."""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import duckdb

# run_pipeline imports the HTTP extractors, which need `requests`; the tests' environment (CI) doesn't install it and
# drop_orphans never calls them, so a stand-in module is enough.
sys.modules.setdefault("requests", types.ModuleType("requests"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import run_pipeline  # noqa: E402


def manifest(tmp_path: Path, unit: str) -> None:
    nodes = {
        "model.sattrack.stg__sattrack__manual_satellite_grouping": {
            "resource_type": "model", "package_name": "sattrack", "schema": "staging",
            "name": "stg__sattrack__manual_satellite_grouping"},
        "seed.sattrack.manual_satellite_grouping": {
            "resource_type": "seed", "package_name": "sattrack", "schema": "raw_sattrack",
            "name": "manual_satellite_grouping"},
    }
    sources = {"source.sattrack.celestrak.group_config": {
        "package_name": "sattrack", "schema": "raw_celestrak", "name": "group_config"}}
    path = tmp_path / "target" / unit / "manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"nodes": nodes, "sources": sources}), encoding="utf-8")


def test_seed_tables_survive_and_retired_raw_tables_go(tmp_path, monkeypatch):
    db = tmp_path / "build.duckdb"
    with duckdb.connect(str(db)) as con:
        for ddl in ("create schema raw_sattrack", "create table raw_sattrack.manual_satellite_grouping (x int)",
                    "create schema raw_celestrak", "create table raw_celestrak.group_config (x int)",
                    "create table raw_celestrak.retired_table (x int)",
                    "create schema staging", "create table staging.stg__sattrack__manual_satellite_grouping (x int)",
                    "create table staging.stg__retired_model (x int)"):
            con.execute(ddl)
    for unit in run_pipeline.UNITS:
        manifest(tmp_path, unit)
    monkeypatch.setattr(run_pipeline, "TRANSFORM", tmp_path)
    monkeypatch.setattr(run_pipeline, "BUILD_DB", db)
    dropped = run_pipeline.drop_orphans()
    assert sorted(dropped) == ["raw_celestrak.retired_table", "staging.stg__retired_model"]
    with duckdb.connect(str(db)) as con:
        kept = {f"{s}.{t}" for s, t in con.execute("select schema_name, table_name from duckdb_tables()").fetchall()}
    assert "raw_sattrack.manual_satellite_grouping" in kept


def test_the_removed_orbit_history_chain_is_dropped_and_dropping_again_finds_nothing(tmp_path, monkeypatch):
    """The 90-day mart and its 2-day raw table (D-087, removed 14 Dec 2026): a warehouse built before then holds the
    mart, its int and stg views and raw_orbit_history.spacetrack_gp. No model or source declares them now, so the
    next run drops all four and the empty raw schema; the capture's own list in ingest_state is never touched; a
    second run drops nothing (idempotent)."""
    db = tmp_path / "build.duckdb"
    with duckdb.connect(str(db)) as con:
        for ddl in ("create schema raw_sattrack", "create table raw_sattrack.manual_satellite_grouping (x int)",
                    "create schema raw_celestrak", "create table raw_celestrak.group_config (x int)",
                    "create schema raw_orbit_history", "create table raw_orbit_history.spacetrack_gp (x int)",
                    "create schema staging", "create table staging.stg__sattrack__manual_satellite_grouping (x int)",
                    "create view staging.stg__orbit_history__spacetrack_gp as select * from raw_orbit_history.spacetrack_gp",
                    "create schema intermediate",
                    "create table intermediate.int__spacetrack__gp_element_recent (x int)",
                    "create schema marts_tracking", "create table marts_tracking.fct__gp_element_history (x int)",
                    "create schema ingest_state", "create table ingest_state.orbit_history_seen_gp_id (gp_id bigint)"):
            con.execute(ddl)
    for unit in run_pipeline.UNITS:
        manifest(tmp_path, unit)
    monkeypatch.setattr(run_pipeline, "TRANSFORM", tmp_path)
    monkeypatch.setattr(run_pipeline, "BUILD_DB", db)
    assert sorted(run_pipeline.drop_orphans()) == [
        "intermediate.int__spacetrack__gp_element_recent", "marts_tracking.fct__gp_element_history",
        "raw_orbit_history (schema)", "raw_orbit_history.spacetrack_gp", "staging.stg__orbit_history__spacetrack_gp"]
    assert run_pipeline.drop_orphans() == []
    with duckdb.connect(str(db)) as con:
        kept = {f"{s}.{t}" for s, t in con.execute("select schema_name, table_name from duckdb_tables()").fetchall()}
        schemas = {r[0] for r in con.execute("select schema_name from duckdb_schemas()").fetchall()}
    assert "ingest_state.orbit_history_seen_gp_id" in kept
    assert "raw_orbit_history" not in schemas
