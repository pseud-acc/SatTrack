-- One row per name each fleet has had (D-120 decision 11, as built: rename redirects): every constellation, satellite
-- system and operator group, by the key its publisher keeps when only the name changes (CelesTrak's group code, GCAT's
-- operator group code), with its current name and when each name was first and last seen. Kept from run to run, never
-- deleted. Read by the app's fleet_names dataset (analyses/app_export/app__fleet_names.sql): the app answers a former
-- name's address with a redirect to the current one.
with cte_int__xsrc__fleet_group_name as (
    select
        fleet_group_kind
        , fleet_group_code
        , fleet_group_name
        , current_fleet_group_name
        , flag_current_name
        , first_seen_at
        , first_seen_run_id
        , last_seen_at
        , last_seen_run_id
    from {{ ref('int__xsrc__fleet_group_name') }}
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
    from cte_int__xsrc__fleet_group_name
)

select * from cte_final
