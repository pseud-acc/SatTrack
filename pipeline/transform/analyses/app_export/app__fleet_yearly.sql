-- App export: the fleet_yearly dataset (docs/app-data-contract.md; decisions D-010 and D-086). The small summary the
-- Fleets pages read (the owner, 23 Dec 2026), so no page has to parse the Full history file (satellite_lifecycle):
-- one record per fleet and year, keyed by (fleet_kind, fleet_name, year), with the payloads that entered orbit and came
-- down that year and those in Earth orbit, and working, on 31 December.
-- fleet_kind:
--   * constellation: the lifecycle mart's programme display name where CelesTrak gives it (satellite_program_display_
--     name_source celestrak_program_majority or celestrak_family_majority, D-086 decisions 1 and 10), so the names are
--     the groupings dataset's CelesTrak constellations, carried back through each programme's history;
--   * satellite_system: the mart's lifecycle_satellite_system_name (D-047's systems, carried back through each
--     programme family);
--   * current_operator: current_operator_group_name, the operator group of GCAT's current owner (currentcat Owner: the
--     owner now, or when the object came down), the basis the Fleets pages count operators by;
--   * launch_operator: operator_group_name, the operator group of GCAT's owner at launch (satcat Owner, D-061), the same
--     payloads alongside, for the pages to say how many changed hands.
-- Payloads only (sat_type_class P), every operator group (no top-N). The counting rules are history_yearly's: a payload
-- enters orbit in its launch year; it is in orbit at the end of each year from then until the year before it came down
-- (descent_date), or to now when it is in Earth orbit (orbit_end_kind in_orbit, flag_earth_orbit 1), so lost payloads
-- and those that left Earth orbit count in no past year; it is working on 31 December when GCAT says it was still
-- operating (TOp '*', or its end of operations falls in a later year). came_down counts orbit_end_kind
-- came_down_to_earth by descent year. Payloads without a launch date count in no year. A year with all four counts 0 is
-- left out. Years run from 1957 to the latest launch year in the mart.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/fleet_yearly.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; constellation and system names:
-- CelesTrak; no Space-Track field.
with cte_fct__satellite_lifecycle as (
    select
        jcat
        , sat_type_class
        , gcat_launch_date
        , flag_still_operating
        , end_operation_date
        , descent_date
        , orbit_end_kind
        , flag_earth_orbit
        , operator_group_name
        , current_operator_group_name
        , satellite_program_display_name
        , satellite_program_display_name_source
        , lifecycle_satellite_system_name
    from {{ ref('fct__satellite_lifecycle') }}
)

, cte_payloads as ( -- one row per payload: its entry, last working and descent years, and its fleets
    select
        jcat
        , year(gcat_launch_date) as entry_year
        -- a payload works on 31 December of every year before the one its operations ended in
        , case
            when flag_still_operating = 1 then 9999
            when end_operation_date is not null then year(end_operation_date) - 1
            else 0
        end as last_working_year
        , case when orbit_end_kind = 'came_down_to_earth' then year(descent_date) end as descent_year
        , case when orbit_end_kind = 'in_orbit' and flag_earth_orbit = 1 then 1 else 0 end as flag_in_earth_orbit_now
        , case
            when satellite_program_display_name_source in ('celestrak_program_majority', 'celestrak_family_majority')
                then satellite_program_display_name
        end as celestrak_constellation_name
        , lifecycle_satellite_system_name
        , current_operator_group_name
        , operator_group_name
    from cte_fct__satellite_lifecycle
    where sat_type_class = 'P'
)

, cte_year_bounds as (
    select max(entry_year) as last_year
    from cte_payloads
)

, cte_years as (
    select unnest(range(1957, last_year + 1)) as year
    from cte_year_bounds
)

, cte_payload_fleets as ( -- one row per payload and fleet it counts in
    select jcat, 'constellation' as fleet_kind, celestrak_constellation_name as fleet_name
    from cte_payloads
    where celestrak_constellation_name is not null
    union all
    select jcat, 'satellite_system', lifecycle_satellite_system_name
    from cte_payloads
    where lifecycle_satellite_system_name is not null
    union all
    select jcat, 'current_operator', current_operator_group_name
    from cte_payloads
    where current_operator_group_name is not null
    union all
    select jcat, 'launch_operator', operator_group_name
    from cte_payloads
    where operator_group_name is not null
)

, cte_in_orbit as (
    select
        f.fleet_kind
        , f.fleet_name
        , y.year
        , count(p.jcat) as in_orbit_end_of_year
        , count(p.jcat) filter (where y.year <= p.last_working_year) as working_end_of_year
    from cte_payload_fleets as f
    inner join cte_payloads as p
        on f.jcat = p.jcat
    inner join cte_years as y
        on p.entry_year <= y.year
        and (p.descent_year > y.year or (p.descent_year is null and p.flag_in_earth_orbit_now = 1))
    group by f.fleet_kind, f.fleet_name, y.year
)

, cte_entered as (
    select
        f.fleet_kind
        , f.fleet_name
        , p.entry_year as year
        , count(p.jcat) as entered_orbit
    from cte_payload_fleets as f
    inner join cte_payloads as p
        on f.jcat = p.jcat
    where p.entry_year is not null
    group by f.fleet_kind, f.fleet_name, p.entry_year
)

, cte_came_down as (
    select
        f.fleet_kind
        , f.fleet_name
        , p.descent_year as year
        , count(p.jcat) as came_down
    from cte_payload_fleets as f
    inner join cte_payloads as p
        on f.jcat = p.jcat
    where p.descent_year is not null
    group by f.fleet_kind, f.fleet_name, p.descent_year
)

, cte_fleet_years as ( -- every fleet and year with any count
    select fleet_kind, fleet_name, year from cte_in_orbit
    union
    select fleet_kind, fleet_name, year from cte_entered
    union
    select fleet_kind, fleet_name, year from cte_came_down
)

, cte_counts as (
    select
        fy.fleet_kind
        , fy.fleet_name
        , fy.year
        , coalesce(e.entered_orbit, 0) as entered_orbit
        , coalesce(d.came_down, 0) as came_down
        , coalesce(o.in_orbit_end_of_year, 0) as in_orbit_end_of_year
        , coalesce(o.working_end_of_year, 0) as working_end_of_year
    from cte_fleet_years as fy
    left join cte_entered as e
        on e.fleet_kind = fy.fleet_kind and e.fleet_name = fy.fleet_name and e.year = fy.year
    left join cte_came_down as d
        on d.fleet_kind = fy.fleet_kind and d.fleet_name = fy.fleet_name and d.year = fy.year
    left join cte_in_orbit as o
        on o.fleet_kind = fy.fleet_kind and o.fleet_name = fy.fleet_name and o.year = fy.year
)

, cte_final as (
    select
        cast(fleet_kind as varchar) as fleet_kind
        , cast(fleet_name as varchar) as fleet_name
        , cast(year as integer) as year
        , cast(entered_orbit as integer) as entered_orbit
        , cast(came_down as integer) as came_down
        , cast(in_orbit_end_of_year as integer) as in_orbit_end_of_year
        , cast(working_end_of_year as integer) as working_end_of_year
    from cte_counts
)

select * from cte_final
order by fleet_kind, fleet_name, year
