-- App export: the history_summary dataset (docs/app-data-contract.md; decisions D-010 and D-086). Behind the home
-- page's History card: every object of GCAT's standard catalogue (the Space-Track catalogue) since Sputnik 1, counted
-- by broad object type (P payload, R rocket stage, C component, D debris) and by how its time in orbit ended, as the
-- lifecycle mart names it (orbit_end_kind: in_orbit, lost, came_down_to_earth, other_end), whether GCAT says it is in
-- Earth orbit now (flag_earth_orbit) and whether it came down attached to or inside another object (flag_attached,
-- GCAT's externality through dim__reentry_status; 0 for objects that have not come down). Each record carries its
-- object count, its first and last GCAT launch dates, and its counts per CelesTrak constellation name.
-- Keyed by (sat_type_class, orbit_end_kind, flag_earth_orbit, flag_attached).
-- What counts: the lifecycle mart's scope (GCAT's S catalogue, one row per object, every end kept). Attached objects
-- stay in, flagged, so the counts add up to the catalogue; reentry_summary counts only objects that came down on their
-- own, which here is came_down_to_earth with flag_attached = 0. Left out: GCAT's few spurious entries (type Z, no broad
-- type), as in reentry_summary. Objects without a launch date are counted but give no first or last launch date.
-- Constellations: the mart's satellite_program_display_name only where CelesTrak gives it (source
-- celestrak_program_majority or celestrak_family_majority, D-086 decisions 1 and 10), so CelesTrak is credited.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/history_summary.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; constellation names: CelesTrak;
-- no Space-Track field.
with cte_fct__satellite_lifecycle as (
    select
        jcat
        , sat_type_class
        , gcat_launch_date
        , orbit_end_kind
        , flag_earth_orbit
        , reentry_status_code
        , satellite_program_display_name
        , satellite_program_display_name_source
    from {{ ref('fct__satellite_lifecycle') }}
)

, cte_dim__reentry_status as (
    select
        reentry_status_code
        , flag_attached
    from {{ ref('dim__reentry_status') }}
)

, cte_objects as ( -- one row per counted object, with the record's fields
    select
        f.jcat
        , f.sat_type_class
        , f.orbit_end_kind
        , f.flag_earth_orbit
        , coalesce(d.flag_attached, 0) as flag_attached
        , f.gcat_launch_date
        , case
            when f.satellite_program_display_name_source in ('celestrak_program_majority', 'celestrak_family_majority')
                then f.satellite_program_display_name
        end as celestrak_constellation_name
    from cte_fct__satellite_lifecycle as f
    left join cte_dim__reentry_status as d
        on f.reentry_status_code = d.reentry_status_code
    where f.sat_type_class is not null
)

, cte_per_constellation as (
    select
        sat_type_class
        , orbit_end_kind
        , flag_earth_orbit
        , flag_attached
        , celestrak_constellation_name
        , count(jcat) as object_count
    from cte_objects
    where celestrak_constellation_name is not null
    group by
        sat_type_class
        , orbit_end_kind
        , flag_earth_orbit
        , flag_attached
        , celestrak_constellation_name
)

, cte_constellation_lists as (
    select
        sat_type_class
        , orbit_end_kind
        , flag_earth_orbit
        , flag_attached
        , list(
            {'celestrak_constellation_name': celestrak_constellation_name, 'object_count': object_count}
            order by celestrak_constellation_name
        ) as constellation_object_counts
    from cte_per_constellation
    group by
        sat_type_class
        , orbit_end_kind
        , flag_earth_orbit
        , flag_attached
)

, cte_per_end_state as (
    select
        sat_type_class
        , orbit_end_kind
        , flag_earth_orbit
        , flag_attached
        , count(jcat) as object_count
        , min(gcat_launch_date) as first_launch_date
        , max(gcat_launch_date) as last_launch_date
    from cte_objects
    group by
        sat_type_class
        , orbit_end_kind
        , flag_earth_orbit
        , flag_attached
)

, cte_with_constellations as ( -- joins only
    select
        e.sat_type_class
        , e.orbit_end_kind
        , e.flag_earth_orbit
        , e.flag_attached
        , e.object_count
        , e.first_launch_date
        , e.last_launch_date
        , c.constellation_object_counts
    from cte_per_end_state as e
    left join cte_constellation_lists as c
        on e.sat_type_class = c.sat_type_class
        and e.orbit_end_kind = c.orbit_end_kind
        and e.flag_earth_orbit = c.flag_earth_orbit
        and e.flag_attached = c.flag_attached
)

, cte_final as (
    select
        cast(sat_type_class as varchar) as sat_type_class
        , cast(orbit_end_kind as varchar) as orbit_end_kind
        , cast(flag_earth_orbit as integer) as flag_earth_orbit
        , cast(flag_attached as integer) as flag_attached
        , cast(object_count as integer) as object_count
        , strftime(first_launch_date, '%Y-%m-%d') as first_launch_date
        , strftime(last_launch_date, '%Y-%m-%d') as last_launch_date
        , cast(
            coalesce(constellation_object_counts, [])
            as struct(celestrak_constellation_name varchar, object_count integer)[]
        ) as constellation_object_counts
    from cte_with_constellations
)

select * from cte_final
order by sat_type_class, orbit_end_kind, flag_earth_orbit, flag_attached
