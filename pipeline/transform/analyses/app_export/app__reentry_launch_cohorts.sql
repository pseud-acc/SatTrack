-- App export: the reentry_launch_cohorts dataset (docs/app-data-contract.md; decisions D-010 and D-064, roadmap 7.5b).
-- One record per decade of launch and broad object type (P payload, R rocket stage, C component, D debris), for the
-- objects of GCAT's standard catalogue (the Space-Track catalogue): how many were launched, how many GCAT says are
-- still in orbit, how many have come down to Earth and how many ended another way. The three counts add up to
-- object_count. Behind "share still in orbit by decade of launch". Keyed by (launch_decade, sat_type_class).
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/reentry_launch_cohorts.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; no Space-Track field.
with cte_fct__satellite_launch_cohort as (
    select
        launch_decade
        , sat_type_class
        , object_count
        , in_orbit_count
        , descended_to_earth_count
        , other_end_count
    from {{ ref('fct__satellite_launch_cohort') }}
)

, cte_final as (
    select
        cast(launch_decade as integer) as launch_decade
        , cast(sat_type_class as varchar) as sat_type_class
        , cast(object_count as integer) as object_count
        , cast(in_orbit_count as integer) as in_orbit_count
        , cast(descended_to_earth_count as integer) as descended_to_earth_count
        , cast(other_end_count as integer) as other_end_count
    from cte_fct__satellite_launch_cohort
)

select * from cte_final
order by launch_decade, sat_type_class
