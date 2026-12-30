-- App export: the history_yearly dataset (docs/app-data-contract.md; decisions D-010 and D-086). Behind the History
-- pages' "Over time" tabs: yearly counts since Sputnik 1, one record per (measure, breakdown, group_name, object_kind,
-- year).
-- Measures:
--   * in_orbit_end_of_year: objects in Earth orbit on 31 December of the year. An object counts from the year it
--     entered orbit as a separate object until the year before it came down (descent_date), or to now when it is in
--     Earth orbit (orbit_end_kind in_orbit, flag_earth_orbit 1). Objects whose time in orbit ended without a date
--     (lost, or left Earth orbit) are not counted in past years. Payloads are split into payload_working, when GCAT
--     says it was still operating on 31 December (TOp '*', or its end of operations TOp falls in a later year), and
--     payload_inactive.
--   * entered_orbit: objects that entered orbit in the year.
--   * came_down: objects that came down to Earth in the year (orbit_end_kind came_down_to_earth, by descent_date).
--   * orbital_launches: rockets that set off for Earth orbit (GCAT launch_category O) or beyond it (D), one per launch_tag,
--     whether or not they got there; a rocket lost or stopped before lift-off is not a launch. The rule the launches_past
--     dataset's launches are counted by (decision D-143), so every page gives the same totals.
-- Entry year: the launch year, except for debris and components (sat_type_class D, C) with a GCAT separation date
-- (first_separation_date, GCAT SDate), which enter orbit at the later of launch and separation. So the 2007 Fengyun 1C
-- test's debris counts from 2007, not from its parent's 1999 launch.
-- object_kind, from GCAT's type letter: payload (payload_working / payload_inactive in in_orbit_end_of_year),
-- rocket_stage, component or debris; orbital_launch on launch records. Never null, as every key field.
-- Breakdowns, every kind of object: all (group_name 'all'), owner_state (owner_state_name, the owner at launch, so the
-- USSR stays the USSR) and orbit_class (operational_orbit_class, GCAT's OpOrbit in the app's five classes). Payloads
-- only: purpose_group (the mission group), constellation (the mart's programme display name where CelesTrak gives it,
-- D-086 decisions 1 and 10, so CelesTrak is credited), satellite_system (the mart's lifecycle_satellite_system_name),
-- ownership_class (each GCAT Class label: commercial, civil, defense, academic; a payload with two counts in both, as
-- the Countries and Operators pages do) and operator_group (operator_group_name, the owner at launch, D-061; only the
-- 30 groups with the most payloads ever, ties broken by name, so the file stays small: the rest are "others").
-- Launches: all, launch_site (site_display_name), launch_site_country (site_location_country), launch_vehicle_brand.
-- Rows with no group are left out of that breakdown only: 'all' still counts them, so the app can show the rest as
-- "others". Zero counts are left out. Years run from 1957 to the latest launch year in the lifecycle mart; GCAT's
-- spurious entries (no broad type) are left out, as in history_summary.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/history_yearly.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; constellation and system names:
-- CelesTrak; no Space-Track field.
with cte_fct__satellite_lifecycle as (
    select
        jcat
        , sat_type_class
        , gcat_launch_date
        , first_separation_date
        , flag_still_operating
        , end_operation_date
        , descent_date
        , orbit_end_kind
        , flag_earth_orbit
        , owner_state_name
        , operator_group_name
        , ownership_class_labels
        , purpose_group
        , operational_orbit_class
        , satellite_program_display_name
        , satellite_program_display_name_source
        , lifecycle_satellite_system_name
    from {{ ref('fct__satellite_lifecycle') }}
)

, cte_fct__launch as (
    select
        launch_tag
        , launch_datetime
        , launch_category
        , launch_outcome
        , site_code
        , launch_vehicle_brand
    from {{ ref('fct__launch') }}
)

, cte_dim__launch_site as (
    select
        site_code
        , site_display_name
        , site_location_country
    from {{ ref('dim__launch_site') }}
)

, cte_objects as ( -- one row per counted object: its entry, last working and descent years, and its groups
    select
        jcat
        , sat_type_class
        , case sat_type_class
            when 'P' then 'payload'
            when 'R' then 'rocket_stage'
            when 'C' then 'component'
            when 'D' then 'debris'
        end as object_kind
        , year(
            case
                when sat_type_class in ('D', 'C') and first_separation_date > gcat_launch_date
                    then first_separation_date
                else gcat_launch_date
            end
        ) as entry_year
        -- a payload works on 31 December of every year before the one its operations ended in
        , case
            when sat_type_class <> 'P' then null
            when flag_still_operating = 1 then 9999
            when end_operation_date is not null then year(end_operation_date) - 1
            else 0
        end as last_working_year
        , case when orbit_end_kind = 'came_down_to_earth' then year(descent_date) end as descent_year
        , case when orbit_end_kind = 'in_orbit' and flag_earth_orbit = 1 then 1 else 0 end as flag_in_earth_orbit_now
        , owner_state_name
        , operator_group_name
        , ownership_class_labels
        , purpose_group
        , operational_orbit_class
        , case
            when satellite_program_display_name_source in ('celestrak_program_majority', 'celestrak_family_majority')
                then satellite_program_display_name
        end as celestrak_constellation_name
        , lifecycle_satellite_system_name as satellite_system_name
    from cte_fct__satellite_lifecycle
    where sat_type_class is not null
)

, cte_year_bounds as (
    select max(entry_year) as last_year
    from cte_objects
)

, cte_years as (
    select unnest(range(1957, last_year + 1)) as year
    from cte_year_bounds
)

, cte_ownership_classes as ( -- one row per payload and GCAT Class label
    select
        jcat
        , unnest(ownership_class_labels) as ownership_class_label
    from cte_objects
    where sat_type_class = 'P'
)

, cte_top_operator_groups as ( -- the 30 operator groups with the most payloads since 1957
    select operator_group_name
    from cte_objects
    where sat_type_class = 'P' and operator_group_name is not null
    group by operator_group_name
    order by count(jcat) desc, operator_group_name
    limit 30
)

, cte_object_groups as ( -- one row per object and breakdown it is counted in
    select jcat, 'all' as breakdown, 'all' as group_name from cte_objects
    union all
    select jcat, 'owner_state', owner_state_name from cte_objects where owner_state_name is not null
    union all
    select jcat, 'orbit_class', operational_orbit_class from cte_objects where operational_orbit_class is not null
    union all
    select jcat, 'purpose_group', purpose_group from cte_objects where sat_type_class = 'P' and purpose_group is not null
    union all
    select jcat, 'constellation', celestrak_constellation_name
    from cte_objects
    where sat_type_class = 'P' and celestrak_constellation_name is not null
    union all
    select jcat, 'satellite_system', satellite_system_name
    from cte_objects
    where sat_type_class = 'P' and satellite_system_name is not null
    union all
    select distinct jcat, 'ownership_class', ownership_class_label from cte_ownership_classes
    union all
    select o.jcat, 'operator_group', o.operator_group_name
    from cte_objects as o
    inner join cte_top_operator_groups as t
        on t.operator_group_name = o.operator_group_name
    where o.sat_type_class = 'P'
)

, cte_in_orbit as (
    select
        'in_orbit_end_of_year' as measure
        , g.breakdown
        , g.group_name
        , case
            when o.sat_type_class <> 'P' then o.object_kind
            when y.year <= o.last_working_year then 'payload_working'
            else 'payload_inactive'
        end as object_kind
        , y.year
        , count(o.jcat) as object_count
    from cte_object_groups as g
    inner join cte_objects as o
        on g.jcat = o.jcat
    inner join cte_years as y
        on o.entry_year <= y.year
        and (o.descent_year > y.year or (o.descent_year is null and o.flag_in_earth_orbit_now = 1))
    group by
        g.breakdown
        , g.group_name
        , case
            when o.sat_type_class <> 'P' then o.object_kind
            when y.year <= o.last_working_year then 'payload_working'
            else 'payload_inactive'
        end
        , y.year
)

, cte_entered as (
    select
        'entered_orbit' as measure
        , g.breakdown
        , g.group_name
        , o.object_kind
        , o.entry_year as year
        , count(o.jcat) as object_count
    from cte_object_groups as g
    inner join cte_objects as o
        on g.jcat = o.jcat
    where o.entry_year is not null
    group by g.breakdown, g.group_name, o.object_kind, o.entry_year
)

, cte_came_down as (
    select
        'came_down' as measure
        , g.breakdown
        , g.group_name
        , o.object_kind
        , o.descent_year as year
        , count(o.jcat) as object_count
    from cte_object_groups as g
    inner join cte_objects as o
        on g.jcat = o.jcat
    where o.descent_year is not null
    group by g.breakdown, g.group_name, o.object_kind, o.descent_year
)

, cte_launches as ( -- one row per launch to orbit or beyond, with its site
    select
        l.launch_tag
        , year(l.launch_datetime) as year
        , s.site_display_name
        , s.site_location_country
        , l.launch_vehicle_brand
    from cte_fct__launch as l
    left join cte_dim__launch_site as s
        on l.site_code = s.site_code
    where l.launch_category in ('O', 'D')
        and l.launch_outcome not in ('Pad explosion', 'Pad abort')
        and l.launch_datetime is not null
)

, cte_launch_groups as (
    select launch_tag, year, 'all' as breakdown, 'all' as group_name from cte_launches
    union all
    select launch_tag, year, 'launch_site', site_display_name from cte_launches where site_display_name is not null
    union all
    select launch_tag, year, 'launch_site_country', site_location_country
    from cte_launches
    where site_location_country is not null
    union all
    select launch_tag, year, 'launch_vehicle_brand', launch_vehicle_brand
    from cte_launches
    where launch_vehicle_brand is not null
)

, cte_orbital_launches as (
    select
        'orbital_launches' as measure
        , breakdown
        , group_name
        , 'orbital_launch' as object_kind
        , year
        , count(launch_tag) as object_count
    from cte_launch_groups
    where year is not null
    group by breakdown, group_name, year
)

, cte_all_measures as (
    select measure, breakdown, group_name, object_kind, year, object_count from cte_in_orbit
    union all
    select measure, breakdown, group_name, object_kind, year, object_count from cte_entered
    union all
    select measure, breakdown, group_name, object_kind, year, object_count from cte_came_down
    union all
    select measure, breakdown, group_name, object_kind, year, object_count from cte_orbital_launches
)

, cte_final as (
    select
        cast(measure as varchar) as measure
        , cast(breakdown as varchar) as breakdown
        , cast(group_name as varchar) as group_name
        , cast(object_kind as varchar) as object_kind
        , cast(year as integer) as year
        , cast(object_count as integer) as object_count
    from cte_all_measures
    where object_count > 0
)

select * from cte_final
order by measure, breakdown, group_name, object_kind, year
