-- One row per launch in Launch Library 2's upcoming list that has not happened yet (D-118): a launched status
-- (Success, Failure, Partial Failure, In Flight) is dropped, so the list holds upcoming launches only; past launches
-- stay GCAT and Space-Track. Adds whether the payload is announced and whether the date is confirmed (status Go).
with cte_stg__ll2__launch_upcoming as (
    select
        ll2_launch_id
        , ll2_launch_name
        , ll2_net
        , ll2_net_precision
        , ll2_window_start
        , ll2_window_end
        , ll2_status_code
        , ll2_status_name
        , ll2_launch_provider_name
        , ll2_rocket_full_name
        , ll2_mission_name
        , ll2_mission_type
        , ll2_orbit_name
        , ll2_orbit_code
        , ll2_pad_name
        , ll2_pad_latitude
        , ll2_pad_longitude
        , ll2_location_name
        , ll2_country_name
        , ll2_country_code
        , ll2_launch_designator
        , ll2_last_updated
        , _loaded_at
    from {{ ref('stg__ll2__launch_upcoming') }}
)

, cte_not_launched as (
    select
            ll2_launch_id
            , ll2_launch_name
            , ll2_net
            , ll2_net_precision
            , ll2_window_start
            , ll2_window_end
            , ll2_status_code
            , ll2_status_name
            , ll2_launch_provider_name
            , ll2_rocket_full_name
            , ll2_mission_name
            , ll2_mission_type
            , ll2_orbit_name
            , ll2_orbit_code
            , ll2_pad_name
            , ll2_pad_latitude
            , ll2_pad_longitude
            , ll2_location_name
            , ll2_country_name
            , ll2_country_code
            , ll2_launch_designator
            , ll2_last_updated
            , _loaded_at
    from cte_stg__ll2__launch_upcoming
    where ll2_status_code is null
        or ll2_status_code not in ('Success', 'Failure', 'Partial Failure', 'In Flight')
)

, cte_final as (
    select
        ll2_launch_id
        , ll2_launch_name
        , ll2_net
        , ll2_net_precision
        , ll2_window_start
        , ll2_window_end
        , ll2_status_code
        , ll2_status_name
        , ll2_launch_provider_name
        , ll2_rocket_full_name
        , ll2_mission_name
        , ll2_mission_type
        , ll2_orbit_name
        , ll2_orbit_code
        , ll2_pad_name
        , ll2_pad_latitude
        , ll2_pad_longitude
        , ll2_location_name
        , ll2_country_name
        , ll2_country_code
        , ll2_launch_designator
        , ll2_last_updated
        , _loaded_at
        , case
            when ll2_mission_name is null or ll2_mission_name = 'Unknown Payload' then 0
            else 1
        end as flag_payload_announced
        , case when ll2_status_code = 'Go' then 1 else 0 end as flag_date_confirmed
        , {{ helper__audit_fields() }}
    from cte_not_launched
)

select * from cte_final
