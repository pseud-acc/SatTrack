-- App export: the history_yearly dataset (docs/app-data-contract.md; decisions D-010 and D-086). Behind the History
-- pages' "Over time" tabs: yearly counts since Sputnik 1, one record per (measure, breakdown, group_name, year).
-- Measures:
--   * in_orbit_end_of_year: objects in Earth orbit on 31 December of the year. An object counts from the year it
--     entered orbit as a separate object until the year before it came down (descent_date), or to now when it is in
--     Earth orbit (orbit_end_kind in_orbit, flag_earth_orbit 1). Objects whose time in orbit ended without a date
--     (lost, or left Earth orbit) are not counted in past years.
--   * entered_orbit: objects that entered orbit in the year.
--   * came_down: objects that came down to Earth in the year (orbit_end_kind came_down_to_earth, by descent_date).
--   * orbital_launches: GCAT launch log launches to orbit (launch_category O), one per launch_tag.
-- Entry year: the launch year, except for debris and components (sat_type_class D, C) with a GCAT separation date
-- (first_separation_date, GCAT SDate), which enter orbit at the later of launch and separation. So the 2007 Fengyun 1C
-- test's debris counts from 2007, not from its parent's 1999 launch.
-- Breakdowns: all (every object, group_name 'all'); object_type (sat_type_class P, R, C, D); for payloads only:
-- owner_state (owner_state_name, the owner at launch, so the USSR stays the USSR), purpose_group (the mission group,
-- int__jsr__satellite_status), orbit_regime (GCAT's orbit category) and constellation (the mart's programme display
-- name where CelesTrak gives it, D-086 decisions 1 and 10, so CelesTrak is credited); for orbital_launches: all,
-- launch_site (site_display_name), launch_site_country (site_location_country) and launch_vehicle_brand.
-- Rows with no group (no owner State, no orbit category, no site) are left out of that breakdown only: 'all' still
-- counts them, so the app can show the rest as "others". Zero counts are left out. Years run from 1957 to the latest
-- launch year in the lifecycle mart; GCAT's spurious entries (no broad type) are left out, as in history_summary.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/history_yearly.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; constellation names: CelesTrak;
-- no Space-Track field.
with cte_fct__satellite_lifecycle as (
    select
        jcat
        , sat_type_class
        , gcat_launch_date
        , first_separation_date
        , descent_date
        , orbit_end_kind
        , flag_earth_orbit
        , owner_state_name
        , purpose_group
        , orbit_regime
        , satellite_program_display_name
        , satellite_program_display_name_source
    from {{ ref('fct__satellite_lifecycle') }}
)

, cte_fct__launch_event as (
    select
        launch_tag
        , launch_datetime
        , launch_category
        , site_code
        , launch_vehicle_brand
    from {{ ref('fct__launch_event') }}
)

, cte_dim__launch_site as (
    select
        site_code
        , site_display_name
        , site_location_country
    from {{ ref('dim__launch_site') }}
)

, cte_objects as ( -- one row per counted object: its entry and descent years and its groups
    select
        jcat
        , sat_type_class
        , year(
            case
                when sat_type_class in ('D', 'C') and first_separation_date > gcat_launch_date
                    then first_separation_date
                else gcat_launch_date
            end
        ) as entry_year
        , case when orbit_end_kind = 'came_down_to_earth' then year(descent_date) end as descent_year
        , case when orbit_end_kind = 'in_orbit' and flag_earth_orbit = 1 then 1 else 0 end as flag_in_earth_orbit_now
        , owner_state_name
        , purpose_group
        , orbit_regime
        , case
            when satellite_program_display_name_source in ('celestrak_program_majority', 'celestrak_family_majority')
                then satellite_program_display_name
        end as celestrak_constellation_name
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

, cte_object_groups as ( -- one row per object and breakdown it is counted in
    select jcat, 'all' as breakdown, 'all' as group_name from cte_objects
    union all
    select jcat, 'object_type', sat_type_class from cte_objects
    union all
    select jcat, 'owner_state', owner_state_name from cte_objects where sat_type_class = 'P' and owner_state_name is not null
    union all
    select jcat, 'purpose_group', purpose_group from cte_objects where sat_type_class = 'P' and purpose_group is not null
    union all
    select jcat, 'orbit_regime', orbit_regime from cte_objects where sat_type_class = 'P' and orbit_regime is not null
    union all
    select jcat, 'constellation', celestrak_constellation_name
    from cte_objects
    where sat_type_class = 'P' and celestrak_constellation_name is not null
)

, cte_in_orbit as (
    select
        'in_orbit_end_of_year' as measure
        , g.breakdown
        , g.group_name
        , y.year
        , count(o.jcat) as object_count
    from cte_object_groups as g
    inner join cte_objects as o
        on g.jcat = o.jcat
    inner join cte_years as y
        on o.entry_year <= y.year
        and (o.descent_year > y.year or (o.descent_year is null and o.flag_in_earth_orbit_now = 1))
    group by g.breakdown, g.group_name, y.year
)

, cte_entered as (
    select
        'entered_orbit' as measure
        , g.breakdown
        , g.group_name
        , o.entry_year as year
        , count(o.jcat) as object_count
    from cte_object_groups as g
    inner join cte_objects as o
        on g.jcat = o.jcat
    where o.entry_year is not null
    group by g.breakdown, g.group_name, o.entry_year
)

, cte_came_down as (
    select
        'came_down' as measure
        , g.breakdown
        , g.group_name
        , o.descent_year as year
        , count(o.jcat) as object_count
    from cte_object_groups as g
    inner join cte_objects as o
        on g.jcat = o.jcat
    where o.descent_year is not null
    group by g.breakdown, g.group_name, o.descent_year
)

, cte_launches as ( -- one row per orbital launch, with its site (GCAT gives one site per launch_tag)
    select
        l.launch_tag
        , year(any_value(l.launch_datetime)) as year
        , any_value(s.site_display_name) as site_display_name
        , any_value(s.site_location_country) as site_location_country
        , any_value(l.launch_vehicle_brand) as launch_vehicle_brand
    from cte_fct__launch_event as l
    left join cte_dim__launch_site as s
        on l.site_code = s.site_code
    where l.launch_category = 'O'
    group by l.launch_tag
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
        , year
        , count(launch_tag) as object_count
    from cte_launch_groups
    where year is not null
    group by breakdown, group_name, year
)

, cte_all_measures as (
    select measure, breakdown, group_name, year, object_count from cte_in_orbit
    union all
    select measure, breakdown, group_name, year, object_count from cte_entered
    union all
    select measure, breakdown, group_name, year, object_count from cte_came_down
    union all
    select measure, breakdown, group_name, year, object_count from cte_orbital_launches
)

, cte_final as (
    select
        cast(measure as varchar) as measure
        , cast(breakdown as varchar) as breakdown
        , cast(group_name as varchar) as group_name
        , cast(year as integer) as year
        , cast(object_count as integer) as object_count
    from cte_all_measures
    where object_count > 0
)

select * from cte_final
order by measure, breakdown, group_name, year
