"""The fleet name history behind the rename redirects (D-120 decision 11, as built): the dbt models
int__xsrc__fleet_group_identity -> int__xsrc__fleet_group_name_history (incremental, the pipeline's only state) ->
int__xsrc__fleet_group_name, run on DuckDB from their committed SQL, one simulated pipeline run after another.

Each run renders the models the way dbt does (Jinja: ref(), this, is_incremental(), env_var(), the run's timestamp)
and applies the incremental model the way dbt-duckdb's delete+insert does: this run's rows replace the rows with the
same kind, code and name; every other row stays. Expected results are written out by hand.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import duckdb
import jinja2
import pytest

TRANSFORM = Path(__file__).resolve().parents[2] / "transform"
MODELS = TRANSFORM / "models" / "intermediate" / "satellite"
HISTORY = "int__xsrc__fleet_group_name_history"
UNIQUE_KEY = ("fleet_group_kind", "fleet_group_code", "fleet_group_name")


def render(name: str, *, incremental: bool, run_id: str, at: datetime) -> str:
    sql = (MODELS / f"{name}.sql").read_text(encoding="utf-8")
    env = jinja2.Environment()
    return env.from_string(sql).render(
        config=lambda **kw: "", ref=lambda model: model, this=HISTORY, is_incremental=lambda: incremental,
        env_var=lambda key, default=None: run_id if key == "SATTRACK_RUN_ID" else default,
        dbt=SimpleNamespace(current_timestamp=lambda: f"timestamptz '{at.isoformat()}+00:00'"),
        helper__audit_fields=lambda: "cast(current_timestamp as timestamp) as inserted_date_time, 'test' as inserted_by")


def table_exists(con, name: str) -> bool:
    return con.execute("select count(*) from duckdb_tables() where table_name = ?", [name]).fetchone()[0] > 0


class Warehouse:
    """The three inputs (as the upstream models build them) and the models, rebuilt one run at a time."""

    def __init__(self):
        self.con = duckdb.connect()
        self.con.execute("create table int__xsrc__satellite_grouping_definition "
                         "(grouping_kind varchar, grouping_name varchar, grouping_origin varchar)")
        self.con.execute("create table int__celestrak__satellite_group_membership (celestrak_group varchar, "
                         "celestrak_group_kind varchar, celestrak_group_order integer, grouping_name varchar, "
                         "member_system_token varchar)")
        self.con.execute("create table int__xsrc__org_operator_group "
                         "(org_code varchar, operator_group_code varchar, operator_group_name varchar)")

    def sources(self, groupings, memberships, operators):
        """groupings: [(kind, name, origin)]; memberships: [(group, group kind, order, title name, sbas token)];
        operators: [(org code, group code, group name)]."""
        for table, rows in (("int__xsrc__satellite_grouping_definition", groupings),
                            ("int__celestrak__satellite_group_membership", memberships),
                            ("int__xsrc__org_operator_group", operators)):
            self.con.execute(f"delete from {table}")
            for r in rows:
                self.con.execute(f"insert into {table} values ({', '.join('?' * len(r))})", list(r))

    def run(self, run_id: str, at: datetime):
        """One pipeline run's enrichment unit: the identity table, the history (incremental), the name table."""
        kw = dict(run_id=run_id, at=at)
        self.con.execute("create or replace table int__xsrc__fleet_group_identity as "
                         + render("int__xsrc__fleet_group_identity", incremental=False, **kw))
        if not table_exists(self.con, HISTORY):   # dbt's first build of an incremental model: create it
            self.con.execute(f"create table {HISTORY} as " + render(HISTORY, incremental=False, **kw))
        else:                                     # delete+insert on the unique key
            self.con.execute("create or replace temp table history_new as " + render(HISTORY, incremental=True, **kw))
            keys = " and ".join(f"h.{c} = n.{c}" for c in UNIQUE_KEY)
            self.con.execute(f"delete from {HISTORY} as h where exists (select 1 from history_new as n where {keys})")
            self.con.execute(f"insert into {HISTORY} select * from history_new")
        self.con.execute("create or replace table int__xsrc__fleet_group_name as "
                         + render("int__xsrc__fleet_group_name", incremental=False, **kw))

    def names(self, code=None):
        """{(code, name): (current name, flag, first run, last run)}"""
        rows = self.con.execute("select fleet_group_code, fleet_group_name, current_fleet_group_name, flag_current_name, "
                                "first_seen_run_id, last_seen_run_id from int__xsrc__fleet_group_name").fetchall()
        return {(r[0], r[1]): r[2:] for r in rows if code is None or r[0] == code}

    def identity(self):
        return {r[1]: (r[0], r[2]) for r in self.con.execute(
            "select fleet_group_kind, fleet_group_code, fleet_group_name from int__xsrc__fleet_group_identity").fetchall()}


R1, R2, R3 = "run_2026-12-24T010000Z", "run_2026-12-24T070000Z", "run_2026-12-24T130000Z"
T1, T2, T3 = datetime(2026, 12, 24, 1), datetime(2026, 12, 24, 7), datetime(2026, 12, 24, 13)

GROUPINGS = [("constellation", "Starlink", "celestrak"), ("system", "GPS", "celestrak"),
             ("system", "EGNOS", "celestrak"), ("system", "QZSS", "manual"),
             ("constellation", "Sentinel-1", "manual")]
MEMBERS = [("starlink", "constellation", 1, "Starlink", None), ("gps-ops", "system", 9, "GPS", None),
           ("sbas", "system_hosted_umbrella", 16, "SBAS", "EGNOS"), ("sbas", "system_hosted_umbrella", 16, "SBAS", None)]
OPERATORS = [("SPX", "SPX", "SpaceX"), ("SPXS", "SPX", "SpaceX"), ("PLAN", "COSMOG", "Planet"),
             ("COSMOG", "COSMOG", "Planet"), ("PLABS", "COSMOG", "Planet")]


@pytest.fixture
def wh():
    w = Warehouse()
    w.sources(GROUPINGS, MEMBERS, OPERATORS)
    w.run(R1, T1)
    return w


def test_each_fleet_is_keyed_by_the_code_its_publisher_keeps(wh):
    assert wh.identity() == {
        "celestrak:starlink": ("constellation", "Starlink"),
        "celestrak:gps-ops": ("system", "GPS"),
        "celestrak:sbas:EGNOS": ("system", "EGNOS"),       # an SBAS member's token: the umbrella group and the token
        "seed:QZSS": ("system", "QZSS"),                   # the seed has no code: its name
        "seed:Sentinel-1": ("constellation", "Sentinel-1"),
        "gcat:SPX": ("operator", "SpaceX"),                # one row per operator group, not per GCAT org code
        "gcat:COSMOG": ("operator", "Planet"),
    }


def test_the_first_run_starts_the_history_with_every_name_current(wh):
    assert wh.names("celestrak:gps-ops") == {("celestrak:gps-ops", "GPS"): ("GPS", 1, R1, R1)}
    assert all(flag == 1 for _, flag, _, _ in wh.names().values()) and len(wh.names()) == 7


def test_a_celestrak_rename_across_two_runs_keeps_the_old_name_as_a_former_name(wh):
    """CelesTrak retitles gps-ops: the code stays, so the new title is a new name of the same fleet."""
    wh.sources([g if g[1] != "GPS" else ("system", "NAVSTAR GPS", "celestrak") for g in GROUPINGS],
               [m if m[0] != "gps-ops" else ("gps-ops", "system", 9, "NAVSTAR GPS", None) for m in MEMBERS], OPERATORS)
    wh.run(R2, T2)
    assert wh.names("celestrak:gps-ops") == {
        ("celestrak:gps-ops", "GPS"): ("NAVSTAR GPS", 0, R1, R1),           # former: last seen on the first run
        ("celestrak:gps-ops", "NAVSTAR GPS"): ("NAVSTAR GPS", 1, R2, R2),   # current
    }
    assert wh.names("celestrak:starlink") == {("celestrak:starlink", "Starlink"): ("Starlink", 1, R1, R2)}


def test_an_operator_rename_when_gcat_names_a_new_phase(wh):
    """GCAT gives Planet's group (UCode COSMOG) a new current phase name: the group code stays."""
    wh.sources(GROUPINGS, MEMBERS, [o if o[1] != "COSMOG" else (o[0], "COSMOG", "Planet Labs PBC") for o in OPERATORS])
    wh.run(R2, T2)
    assert wh.names("gcat:COSMOG") == {("gcat:COSMOG", "Planet"): ("Planet Labs PBC", 0, R1, R1),
                                       ("gcat:COSMOG", "Planet Labs PBC"): ("Planet Labs PBC", 1, R2, R2)}


def test_a_rename_and_back_keeps_both_and_the_old_name_is_current_again(wh):
    renamed = [m if m[0] != "gps-ops" else ("gps-ops", "system", 9, "NAVSTAR GPS", None) for m in MEMBERS]
    wh.sources([g if g[1] != "GPS" else ("system", "NAVSTAR GPS", "celestrak") for g in GROUPINGS], renamed, OPERATORS)
    wh.run(R2, T2)
    wh.sources(GROUPINGS, MEMBERS, OPERATORS)
    wh.run(R3, T3)
    assert wh.names("celestrak:gps-ops") == {("celestrak:gps-ops", "GPS"): ("GPS", 1, R1, R3),
                                             ("celestrak:gps-ops", "NAVSTAR GPS"): ("GPS", 0, R2, R2)}


def test_a_name_another_fleet_had_is_kept_for_both(wh):
    """A reused name (the collision case): Planet's group is renamed Orbital; then a new operator group takes the name
    Planet. Both fleets keep their rows; the app gives the address to the fleet that has the name now."""
    wh.sources(GROUPINGS, MEMBERS, [o if o[1] != "COSMOG" else (o[0], "COSMOG", "Orbital") for o in OPERATORS])
    wh.run(R2, T2)
    wh.sources(GROUPINGS, MEMBERS, [*[o if o[1] != "COSMOG" else (o[0], "COSMOG", "Orbital") for o in OPERATORS],
                                    ("NEWP", "NEWP", "Planet")])
    wh.run(R3, T3)
    assert {k: v for k, v in wh.names().items() if k[1] in ("Planet", "Orbital")} == {
        ("gcat:COSMOG", "Planet"): ("Orbital", 0, R1, R1),
        ("gcat:COSMOG", "Orbital"): ("Orbital", 1, R2, R3),
        ("gcat:NEWP", "Planet"): ("Planet", 1, R3, R3),
    }


def test_a_fleet_that_is_gone_keeps_its_rows_with_no_current_name(wh):
    wh.sources([g for g in GROUPINGS if g[1] != "Starlink"], [m for m in MEMBERS if m[0] != "starlink"], OPERATORS)
    wh.run(R2, T2)
    assert wh.names("celestrak:starlink") == {("celestrak:starlink", "Starlink"): (None, 0, R1, R1)}


def test_nothing_is_ever_deleted_and_a_run_with_no_change_changes_only_last_seen(wh):
    before = wh.names()
    wh.run(R2, T2)
    after = wh.names()
    assert after.keys() == before.keys()
    assert all(after[k][:3] == before[k][:3] and after[k][3] == R2 for k in before)


def test_a_run_that_sees_no_fleet_leaves_the_latest_names_current(wh):
    """An empty identity (never expected: the groupings and GCAT's orgs would have to be empty) adds nothing, so the
    last run that saw fleets still decides the current names: the last good state is kept."""
    wh.sources([], [], [])
    wh.run(R2, T2)
    assert wh.names("celestrak:gps-ops") == {("celestrak:gps-ops", "GPS"): ("GPS", 1, R1, R1)}


def test_the_same_runs_give_the_same_history():
    """Deterministic: the history depends only on the names each run saw, in order."""
    def build():
        w = Warehouse()
        w.sources(GROUPINGS, MEMBERS, OPERATORS)
        w.run(R1, T1)
        w.sources(GROUPINGS, MEMBERS, [o if o[1] != "SPX" else (o[0], "SPX", "SpaceX Inc") for o in OPERATORS])
        w.run(R2, T2)
        return w.con.execute(f"select * exclude (inserted_date_time) from {HISTORY} order by all").fetchall()
    assert build() == build()


def test_the_history_model_is_incremental_never_fully_refreshed_and_keyed_by_kind_code_and_name():
    sql = (MODELS / f"{HISTORY}.sql").read_text(encoding="utf-8")
    assert "materialized='incremental'" in sql and "incremental_strategy='delete+insert'" in sql
    assert "full_refresh=false" in sql
    assert "unique_key=['fleet_group_kind', 'fleet_group_code', 'fleet_group_name']" in sql
