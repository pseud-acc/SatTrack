"""Launch-vehicle brand with GCAT's family step (D-116), on the committed dbt models without a dbt build.

The models int__jsr__launch_vehicles and int__jsr__launch_events are rendered from their committed files (ref() and
the audit macro by substitution, the launch helper macros by Jinja) and run in DuckDB over staging-shaped
rows. Names and families are as GCAT lv.tsv wrote them on 22 Dec 2026 (https://planet4589.org/space/gcat/tsv/tables/
lv.tsv); the expected brands are written out here, never taken from the macros.
"""
from __future__ import annotations

import re
from pathlib import Path

import duckdb
import jinja2
import pytest

TRANSFORM = Path(__file__).resolve().parents[2] / "transform"
MODELS = TRANSFORM / "models" / "intermediate" / "launch"
SINGULAR = TRANSFORM / "tests" / "singular"

# (LV_Name, LV_Family, expected launch_vehicle_brand)
GCAT_VEHICLES = [
    # GCAT's variants of one base stage take the family (families page: "I consider the Thor Agena, Thor Able, and
    # Delta II to be members of the same family"); the owner counts Thor Delta as Thor (D-116)
    ("Thor Delta", "Thor", "Thor"),
    ("Thor Agena B", "Thor", "Thor"),
    ("Thor Able", "Thor", "Thor"),
    ("Thorad SLV-2G Agena D", "Thor", "Thor"),      # plain prefix: "Thorad" starts with "Thor"
    ("Atlas Centaur", "Atlas", "Atlas"),
    ("Atlas SLV-3 Agena D", "Atlas", "Atlas"),
    ("Vulcan Centaur VC4S", "Vulcan", "Vulcan"),
    ("Mu-3S-II", "Mu", "Mu"),
    ("R-36O 8K69", "R-36", "R-36"),                 # plain prefix: "R-36O" starts with "R-36"
    # a brand that does not start with its family is kept
    ("Delta 7925", "Thor", "Delta"),
    ("Delta 4H", "Delta4", "Delta"),
    ("Atlas V 551", "Atlas5", "Atlas"),
    ("Soyuz-2-1A", "R-7", "Soyuz"),
    ("Vostok 8K72", "R-7", "Vostok"),
    ("Voskhod 11A57", "R-7", "Voskhod"),
    ("Tsiklon-3", "R-36", "Tsiklon"),
    ("Chang Zheng 3B", "DF5", "Chang Zheng"),
    ("Falcon 9", "Falcon9", "Falcon"),
    ("Falcon Heavy", "Falcon9", "Falcon"),
    # no family (GCAT '-', NULL after cleaning; made up for the test) keeps the brand from the name alone
    ("Atlas Agena B", None, "Atlas Agena"),
]


def render(sql: str) -> str:
    sql = re.sub(r"\{\{\s*config\([^)]*\)\s*\}\}", "", sql)
    sql = re.sub(r"\{\{\s*ref\('(\w+)'\)\s*\}\}", r"\1", sql)
    sql = sql.replace("{{ helper__audit_fields() }}",
                      "cast(current_timestamp as timestamp) as inserted_date_time, 'test' as inserted_by")
    # the launch date is not under test here; the GCAT date macros (which need dbt's `modules`) are left out
    sql = sql.replace("{{ helper__parse_vague_date_columns('launch_datetime_raw', 'launch_datetime') }}",
                      "cast(null as timestamp) as launch_datetime, cast(null as timestamp) as launch_datetime_start, "
                      "cast(null as timestamp) as launch_datetime_end, "
                      "cast(null as varchar) as launch_datetime_precision")
    macros = "".join(p.read_text(encoding="utf-8")
                     for p in sorted((TRANSFORM / "macros" / "launch").glob("helper__*.sql")))
    return jinja2.Environment().from_string(macros + sql).render()


@pytest.fixture()
def con():
    c = duckdb.connect()
    c.execute("""create table stg__jsr__lv (
        launch_vehicle_name varchar, launch_vehicle_family varchar, launch_vehicle_generic_name varchar,
        launch_vehicle_class varchar, launch_vehicle_manufacturer_code varchar, launch_vehicle_variant varchar,
        launch_vehicle_alias varchar, launch_vehicle_length_m double, launch_vehicle_diameter_m double,
        launch_vehicle_launch_mass_t double, launch_vehicle_leo_capacity_kg double,
        launch_vehicle_gto_capacity_kg double, launch_vehicle_takeoff_thrust_kn double,
        _source_row_number integer, _source_updated_at timestamp)""")
    c.executemany("insert into stg__jsr__lv (launch_vehicle_name, launch_vehicle_family, _source_row_number) "
                  "values (?, ?, ?)", [(n, f, i) for i, (n, f, _) in enumerate(GCAT_VEHICLES, start=1)])
    c.execute("create table int__jsr__org_organisations (org_code varchar, org_display_name varchar)")
    c.execute("""create table stg__jsr__launchlog (
        jcat varchar, launch_tag varchar, launch_datetime_raw varchar, cospar_id varchar, sat_type varchar,
        site_code_raw varchar, launch_pad varchar, ascent_site_code varchar, ascent_pad varchar,
        launch_platform varchar, launch_vehicle_type varchar, flight_id varchar, launch_agency_code varchar,
        launch_agency_country varchar, launch_code varchar, launch_time_ref varchar, current_owner_code varchar,
        current_owner_state_code varchar, gcat_name varchar, pre_launch_name varchar, _source_updated_at timestamp, _source_row_number integer)""")
    c.executemany("insert into stg__jsr__launchlog (jcat, launch_tag, launch_datetime_raw, launch_vehicle_type, "
                  "launch_code, _source_row_number) values (?, ?, ?, ?, ?, ?)", [
                      ("S00049", "1960 ALP1", "1960 Aug 12", "Thor Delta", "OS", 1),
                      ("S00029", "1960 ZET1", "1960 Aug 10", "Thor Agena A", "OS", 2),   # not in the LV rows above
                      ("S44235", "2019-029", "2019 May 24", "Falcon 9", "OS", 3),
                      ("S00999", "1964 XXX", "1964 Jan 1", "Delta 7925", "OS", 4),
                  ])
    c.execute("create view int__jsr__launch_vehicles as "
              + render((MODELS / "int__jsr__launch_vehicles.sql").read_text(encoding="utf-8")))
    c.execute("create view int__jsr__launch_events as "
              + render((MODELS / "int__jsr__launch_events.sql").read_text(encoding="utf-8")))
    yield c
    c.close()


def test_vehicle_brands_take_the_gcat_family_of_their_variants(con):
    got = dict(con.execute("select launch_vehicle_name, launch_vehicle_brand "
                           "from int__jsr__launch_vehicles").fetchall())
    assert got == {name: brand for name, _, brand in GCAT_VEHICLES}


def test_launch_brand_comes_from_the_vehicle_list_else_the_name(con):
    got = dict(con.execute("select jcat, launch_vehicle_brand from int__jsr__launch_events").fetchall())
    # Thor Agena A is not in the LV rows of this test, so it keeps the name brand; in GCAT it is family Thor -> Thor
    assert got == {"S00049": "Thor", "S00029": "Thor Agena", "S44235": "Falcon", "S00999": "Delta"}


@pytest.mark.parametrize("test_file", [
    "assert__launch_vehicle_brand_macros__gcat_examples.sql",
    "assert__int__jsr__launch_vehicles__brand_family_step_applied.sql",
    "assert__int__jsr__launch_events__brand_matches_launch_vehicle.sql",
])
def test_singular_dbt_tests_pass_on_the_sample(con, test_file):
    assert con.execute(render((SINGULAR / test_file).read_text(encoding="utf-8"))).fetchall() == []


def test_family_step_check_fails_when_a_variant_keeps_its_own_brand(con):
    """The dbt check reports a vehicle whose brand still starts with its family (e.g. a later edit drops the step)."""
    con.execute("create table int__jsr__launch_vehicles_broken as select * replace "
                "(case when launch_vehicle_name = 'Thor Delta' then 'Thor Delta' else launch_vehicle_brand end "
                "as launch_vehicle_brand) from int__jsr__launch_vehicles")
    sql = render((SINGULAR / "assert__int__jsr__launch_vehicles__brand_family_step_applied.sql").read_text(
        encoding="utf-8")).replace("from int__jsr__launch_vehicles", "from int__jsr__launch_vehicles_broken")
    assert con.execute(sql).fetchall() == [("brand_family_step_applied", "Thor Delta", "Thor", "Thor Delta")]
