-- App export: the history_summary dataset (docs/app-data-contract.md; decisions D-010 and D-086). Behind the home
-- page's History card: every object of GCAT's standard catalogue (the Space-Track catalogue) since Sputnik 1, counted
-- by broad object type (P payload, R rocket stage, C component, D debris) and by how its time in orbit ended, as the
-- lifecycle mart names it (orbit_end_kind: in_orbit, lost, came_down_to_earth, other_end), whether GCAT says it is in
-- Earth orbit now (flag_earth_orbit) and whether it came down attached to or inside another object (flag_attached,
-- GCAT's externality through dim__reentry_status; 0 for objects that have not come down). Each record carries its
-- object count, its first and last GCAT launch dates, its counts per CelesTrak constellation name and, for its working
-- payloads in Earth orbit now, how many have a public orbit from Space-Track (working_public_orbit_counts).
-- Keyed by (sat_type_class, orbit_end_kind, flag_earth_orbit, flag_attached).
-- What counts: the lifecycle mart's scope (GCAT's S catalogue, one row per object, every end kept). Attached objects
-- stay in, flagged, so the counts add up to the catalogue; reentry_summary counts only objects that came down on their
-- own, which here is came_down_to_earth with flag_attached = 0. Left out: GCAT's few spurious entries (type Z, no broad
-- type), as in reentry_summary. Objects without a launch date are counted but give no first or last launch date.
-- Constellations: the mart's satellite_program_display_name only where CelesTrak gives it (source
-- celestrak_program_majority or celestrak_family_majority, D-086 decisions 1 and 10), so CelesTrak is credited.
-- Public orbit: the object's jcat is in fct__satellite_master, the mart with one row per object in the Space-Track GP
-- feed the pipeline loads (newest element set per object not decayed, epoch in the last 10 days), linked to GCAT by
-- jcat_link_method. Working: GCAT's flag_still_operating (psatcat TOp '*'). Counted for working payloads (type P) in
-- Earth orbit now (flag_earth_orbit 1), so only that record has entries: for all owners (breakdown 'all', group_name
-- 'all') and per owner at launch (breakdown 'owner_state', group_name owner_state_name, as history_yearly), each split
-- by flag_space_track_orbit; zero counts left out, payloads without an owner State counted in 'all' only. The app
-- reads "working with no public orbit" as the flag_space_track_orbit 0 entries; the record's object_count is unchanged.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/history_summary.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; constellation names: CelesTrak;
-- public orbits: whether Space-Track's GP feed carries the object (USSPACECOM via Space-Track.org), no Space-Track field.
with cte_fct__satellite_lifecycle as (
    select
        jcat
        , sat_type_class
        , gcat_launch_date
        , orbit_end_kind
        , flag_earth_orbit
        , flag_still_operating
        , owner_state_name
        , reentry_status_code
        , satellite_program_display_name
        , satellite_program_display_name_source
    from {{ ref('fct__satellite_lifecycle') }}
)

, cte_fct__satellite_master as (
    select
        jcat
    from {{ ref('fct__satellite_master') }}
    where jcat is not null
)

, cte_dim__reentry_status as (
    select
        reentry_status_code
        , flag_attached
    from {{ ref('dim__reentry_status') }}
)

, cte_space_track_objects as ( -- GCAT objects in the Space-Track GP feed, once each
    select
        jcat
    from cte_fct__satellite_master
    group by
        jcat
)

, cte_objects as ( -- one row per counted object, with the record's fields
    select
        f.jcat
        , f.sat_type_class
        , f.orbit_end_kind
        , f.flag_earth_orbit
        , coalesce(d.flag_attached, 0) as flag_attached
        , f.gcat_launch_date
        , f.flag_still_operating
        , f.owner_state_name
        , case when s.jcat is not null then 1 else 0 end as flag_space_track_orbit
        , case
            when f.satellite_program_display_name_source in ('celestrak_program_majority', 'celestrak_family_majority')
                then f.satellite_program_display_name
        end as celestrak_constellation_name
    from cte_fct__satellite_lifecycle as f
    left join cte_dim__reentry_status as d
        on f.reentry_status_code = d.reentry_status_code
    left join cte_space_track_objects as s
        on f.jcat = s.jcat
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

, cte_working_in_earth_orbit as ( -- working payloads in Earth orbit now
    select
        jcat
        , sat_type_class
        , orbit_end_kind
        , flag_earth_orbit
        , flag_attached
        , owner_state_name
        , flag_space_track_orbit
    from cte_objects
    where sat_type_class = 'P'
      and flag_earth_orbit = 1
      and flag_still_operating = 1
)

, cte_working_groups as ( -- one row per working payload and breakdown it is counted in
    select
        jcat
        , 'all' as breakdown
        , 'all' as group_name
    from cte_working_in_earth_orbit
    union all
    select
        jcat
        , 'owner_state' as breakdown
        , owner_state_name as group_name
    from cte_working_in_earth_orbit
    where owner_state_name is not null
)

, cte_public_orbit_counts as (
    select
        w.sat_type_class
        , w.orbit_end_kind
        , w.flag_earth_orbit
        , w.flag_attached
        , g.breakdown
        , g.group_name
        , w.flag_space_track_orbit
        , count(w.jcat) as object_count
    from cte_working_groups as g
    inner join cte_working_in_earth_orbit as w
        on g.jcat = w.jcat
    group by
        w.sat_type_class
        , w.orbit_end_kind
        , w.flag_earth_orbit
        , w.flag_attached
        , g.breakdown
        , g.group_name
        , w.flag_space_track_orbit
)

, cte_public_orbit_lists as (
    select
        sat_type_class
        , orbit_end_kind
        , flag_earth_orbit
        , flag_attached
        , list(
            {
                'breakdown': breakdown
                , 'group_name': group_name
                , 'flag_space_track_orbit': flag_space_track_orbit
                , 'object_count': object_count
            }
            order by breakdown, group_name, flag_space_track_orbit
        ) as working_public_orbit_counts
    from cte_public_orbit_counts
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
        , w.working_public_orbit_counts
    from cte_per_end_state as e
    left join cte_constellation_lists as c
        on e.sat_type_class = c.sat_type_class
        and e.orbit_end_kind = c.orbit_end_kind
        and e.flag_earth_orbit = c.flag_earth_orbit
        and e.flag_attached = c.flag_attached
    left join cte_public_orbit_lists as w
        on e.sat_type_class = w.sat_type_class
        and e.orbit_end_kind = w.orbit_end_kind
        and e.flag_earth_orbit = w.flag_earth_orbit
        and e.flag_attached = w.flag_attached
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
        , cast(
            coalesce(working_public_orbit_counts, [])
            as struct(breakdown varchar, group_name varchar, flag_space_track_orbit integer, object_count integer)[]
        ) as working_public_orbit_counts
    from cte_with_constellations
)

select * from cte_final
order by sat_type_class, orbit_end_kind, flag_earth_orbit, flag_attached
