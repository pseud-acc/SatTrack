-- 1:1 with raw_ll2.launch_upcoming (Launch Library 2's upcoming launches, D-118): rename + cast only.
with cte_final as (
    select
        cast(nullif(trim("id"), '') as varchar) as ll2_launch_id
        , cast(nullif(trim("name"), '') as varchar) as ll2_launch_name
        , try_cast(nullif("net", '') as timestamp) as ll2_net
        , cast(nullif(trim("net_precision__abbrev"), '') as varchar) as ll2_net_precision
        , try_cast(nullif("window_start", '') as timestamp) as ll2_window_start
        , try_cast(nullif("window_end", '') as timestamp) as ll2_window_end
        , cast(nullif(trim("status__abbrev"), '') as varchar) as ll2_status_code
        , cast(nullif(trim("status__name"), '') as varchar) as ll2_status_name
        , cast(nullif(trim("launch_service_provider__name"), '') as varchar) as ll2_launch_provider_name
        , cast(nullif(trim("rocket__configuration__full_name"), '') as varchar) as ll2_rocket_full_name
        , cast(nullif(trim("mission__name"), '') as varchar) as ll2_mission_name
        , cast(nullif(trim("mission__type"), '') as varchar) as ll2_mission_type
        , cast(nullif(trim("mission__orbit__name"), '') as varchar) as ll2_orbit_name
        , cast(nullif(trim("mission__orbit__abbrev"), '') as varchar) as ll2_orbit_code
        , cast(nullif(trim("pad__name"), '') as varchar) as ll2_pad_name
        , try_cast(nullif("pad__latitude", '') as double) as ll2_pad_latitude
        , try_cast(nullif("pad__longitude", '') as double) as ll2_pad_longitude
        , cast(nullif(trim("pad__location__name"), '') as varchar) as ll2_location_name
        , cast(nullif(trim("pad__country__name"), '') as varchar) as ll2_country_name
        , cast(nullif(trim("pad__country__alpha_2_code"), '') as varchar) as ll2_country_code
        , cast(nullif(trim("launch_designator"), '') as varchar) as ll2_launch_designator
        , try_cast(nullif("last_updated", '') as timestamp) as ll2_last_updated
        , cast(_loaded_at as timestamp) as _loaded_at
        , _run_id
    from {{ source('ll2', 'launch_upcoming') }}
)

select * from cte_final
