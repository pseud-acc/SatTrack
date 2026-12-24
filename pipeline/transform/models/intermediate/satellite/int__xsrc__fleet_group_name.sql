-- Every name each fleet has had, with the fleet's current name beside it (D-120 decision 11, as built): the name
-- history (int__xsrc__fleet_group_name_history) with the names of the latest run marked. A fleet's current name is the
-- one the latest run saw (the largest last_seen_at); its other names are former names, whose addresses the app answers
-- with a redirect to the current one. A fleet the latest run did not see (a group CelesTrak dropped, an operator group
-- GCAT merged) has no current name, and so no address to send its old ones to.
with cte_int__xsrc__fleet_group_name_history as (
    select
        fleet_group_kind
        , fleet_group_code
        , fleet_group_name
        , first_seen_at
        , first_seen_run_id
        , last_seen_at
        , last_seen_run_id
    from {{ ref('int__xsrc__fleet_group_name_history') }}
)

, cte_latest_run as (
    select max(last_seen_at) as latest_seen_at
    from cte_int__xsrc__fleet_group_name_history
)

, cte_current_names as ( -- each fleet's name in the latest run
    select
        hist.fleet_group_kind
        , hist.fleet_group_code
        , hist.fleet_group_name as current_fleet_group_name
    from cte_int__xsrc__fleet_group_name_history as hist
    inner join cte_latest_run as run
        on hist.last_seen_at = run.latest_seen_at
)

, cte_names as (
    select
        hist.fleet_group_kind
        , hist.fleet_group_code
        , hist.fleet_group_name
        , cur.current_fleet_group_name
        , case when hist.fleet_group_name = cur.current_fleet_group_name then 1 else 0 end as flag_current_name
        , hist.first_seen_at
        , hist.first_seen_run_id
        , hist.last_seen_at
        , hist.last_seen_run_id
    from cte_int__xsrc__fleet_group_name_history as hist
    left join cte_current_names as cur
        on cur.fleet_group_kind = hist.fleet_group_kind
        and cur.fleet_group_code = hist.fleet_group_code
)

, cte_final as (
    select
        cast(fleet_group_kind as varchar) as fleet_group_kind
        , cast(fleet_group_code as varchar) as fleet_group_code
        , cast(fleet_group_name as varchar) as fleet_group_name
        , cast(current_fleet_group_name as varchar) as current_fleet_group_name
        , cast(flag_current_name as integer) as flag_current_name
        , cast(first_seen_at as timestamp) as first_seen_at
        , cast(first_seen_run_id as varchar) as first_seen_run_id
        , cast(last_seen_at as timestamp) as last_seen_at
        , cast(last_seen_run_id as varchar) as last_seen_run_id
        , {{ helper__audit_fields() }}
    from cte_names
)

select * from cte_final
