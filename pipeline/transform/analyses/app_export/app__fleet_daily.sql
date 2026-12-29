-- App export: the fleet_daily dataset (docs/app-data-contract.md; decisions D-010, D-086 and D-131). The Fleets pages'
-- Over time chart by day (the owner, 27 Dec 2026): one record per fleet and day on which any of its counts changed, keyed
-- by (fleet_kind, fleet_name, date), each count a running total at the end of that day. Between two records nothing
-- changed, so the latest record on or before a day is that day's figure.
-- fleet_kind and fleet_name are fleet_yearly's (app__fleet_yearly.sql), and so are the counting rules, by day instead of
-- by year, so the last record on or before 31 December equals fleet_yearly's year:
--   * launched_total: payloads (sat_type_class P) launched so far, by GCAT launch date;
--   * came_down_total: of those, payloads that have come down to Earth so far (orbit_end_kind came_down_to_earth), by
--     descent date;
--   * in_orbit: payloads in Earth orbit: from the launch date to the day before the descent date, or to now when in Earth
--     orbit (orbit_end_kind in_orbit, flag_earth_orbit 1); lost payloads and those that left Earth orbit count on no day;
--   * working: of those, payloads GCAT says were still operating (TOp '*', or the end of operations is a later day).
-- Days are GCAT's own dates. A vague end of operations or descent date (precision month, quarter, year ...) counts on the
-- date the lifecycle mart gives it (helper__parse_vague_date_columns).
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/fleet_daily.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; constellation and system names:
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

, cte_payloads as ( -- one row per launched payload: the days it enters orbit, stops working and leaves orbit
    select
        jcat
        , cast(gcat_launch_date as date) as launch_date
        , case when orbit_end_kind = 'came_down_to_earth' then cast(descent_date as date) end as descent_date
        -- in orbit on past days: came down on a known date, or in Earth orbit now (fleet_yearly's rule)
        , case
            when orbit_end_kind = 'came_down_to_earth' and descent_date is not null then 1
            when orbit_end_kind = 'in_orbit' and flag_earth_orbit = 1 then 1
            else 0
        end as flag_counts_in_orbit
        , case
            when flag_still_operating = 1 then date '9999-12-31'
            when end_operation_date is not null then cast(end_operation_date as date)
            else cast(gcat_launch_date as date)
        end as stops_working_date
        , case
            when satellite_program_display_name_source in ('celestrak_program_majority', 'celestrak_family_majority')
                then satellite_program_display_name
        end as celestrak_constellation_name
        , lifecycle_satellite_system_name
        , current_operator_group_name
        , operator_group_name
    from cte_fct__satellite_lifecycle
    where
        sat_type_class = 'P'
        and gcat_launch_date is not null
)

, cte_payload_changes as ( -- each payload's changes: +1 or -1 to a count on a day
    select
        jcat
        , launch_date as change_date
        , 1 as launched_change
        , 0 as came_down_change
        , flag_counts_in_orbit as in_orbit_change
        , 0 as working_change
    from cte_payloads
    union all
    select
        jcat
        , descent_date
        , 0
        , 1
        , -1
        , 0
    from cte_payloads
    where descent_date is not null
    union all
    select -- starts working at launch, when it is in orbit and working at the end of that day
        jcat
        , launch_date
        , 0
        , 0
        , 0
        , 1
    from cte_payloads
    where
        flag_counts_in_orbit = 1
        and least(stops_working_date, coalesce(descent_date, date '9999-12-31')) > launch_date
    union all
    select -- stops working when its operations end or it comes down, whichever is first
        jcat
        , least(stops_working_date, coalesce(descent_date, date '9999-12-31'))
        , 0
        , 0
        , 0
        , -1
    from cte_payloads
    where
        flag_counts_in_orbit = 1
        and least(stops_working_date, coalesce(descent_date, date '9999-12-31')) > launch_date
        and least(stops_working_date, coalesce(descent_date, date '9999-12-31')) < date '9999-12-31'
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

, cte_fleet_changes as ( -- the net change of each count, per fleet and day
    select
        f.fleet_kind
        , f.fleet_name
        , c.change_date
        , sum(c.launched_change) as launched_change
        , sum(c.came_down_change) as came_down_change
        , sum(c.in_orbit_change) as in_orbit_change
        , sum(c.working_change) as working_change
    from cte_payload_changes as c
    inner join cte_payload_fleets as f
        on c.jcat = f.jcat
    group by f.fleet_kind, f.fleet_name, c.change_date
)

, cte_running_totals as (
    select
        fleet_kind
        , fleet_name
        , change_date
        , sum(launched_change) over (partition by fleet_kind, fleet_name order by change_date) as launched_total
        , sum(came_down_change) over (partition by fleet_kind, fleet_name order by change_date) as came_down_total
        , sum(in_orbit_change) over (partition by fleet_kind, fleet_name order by change_date) as in_orbit
        , sum(working_change) over (partition by fleet_kind, fleet_name order by change_date) as working
    from cte_fleet_changes
    where
        launched_change != 0
        or came_down_change != 0
        or in_orbit_change != 0
        or working_change != 0
)

, cte_final as (
    select
        cast(fleet_kind as varchar) as fleet_kind
        , cast(fleet_name as varchar) as fleet_name
        , strftime(change_date, '%Y-%m-%d') as date
        , cast(launched_total as integer) as launched_total
        , cast(came_down_total as integer) as came_down_total
        , cast(in_orbit as integer) as in_orbit
        , cast(working as integer) as working
    from cte_running_totals
)

select * from cte_final
order by fleet_kind, fleet_name, date
