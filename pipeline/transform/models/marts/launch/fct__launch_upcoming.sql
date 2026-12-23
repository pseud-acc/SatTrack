-- One row per upcoming launch from Launch Library 2 (The Space Devs), the third recorded exception to "take data
-- only from its original publishers" (D-118): upcoming launches only, credited "Upcoming launches: Launch Library 2
-- (The Space Devs)" wherever shown. _loaded_at is when SatTrack fetched the list.
with cte_int__ll2__launch_upcoming as (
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
        , flag_payload_announced
        , flag_date_confirmed
        , _loaded_at
    from {{ ref('int__ll2__launch_upcoming') }}
)

, cte_final as (
    select
        cast(ll2_launch_id as varchar) as ll2_launch_id
        , cast(ll2_launch_name as varchar) as ll2_launch_name
        , cast(ll2_net as timestamp) as ll2_net
        , cast(ll2_net_precision as varchar) as ll2_net_precision
        , cast(ll2_window_start as timestamp) as ll2_window_start
        , cast(ll2_window_end as timestamp) as ll2_window_end
        , cast(ll2_status_code as varchar) as ll2_status_code
        , cast(ll2_status_name as varchar) as ll2_status_name
        , cast(ll2_launch_provider_name as varchar) as ll2_launch_provider_name
        , cast(ll2_rocket_full_name as varchar) as ll2_rocket_full_name
        , cast(ll2_mission_name as varchar) as ll2_mission_name
        , cast(ll2_mission_type as varchar) as ll2_mission_type
        , cast(ll2_orbit_name as varchar) as ll2_orbit_name
        , cast(ll2_orbit_code as varchar) as ll2_orbit_code
        , cast(ll2_pad_name as varchar) as ll2_pad_name
        , cast(ll2_pad_latitude as double) as ll2_pad_latitude
        , cast(ll2_pad_longitude as double) as ll2_pad_longitude
        , cast(ll2_location_name as varchar) as ll2_location_name
        , cast(ll2_country_name as varchar) as ll2_country_name
        , cast(ll2_country_code as varchar) as ll2_country_code
        , cast(ll2_launch_designator as varchar) as ll2_launch_designator
        , cast(ll2_last_updated as timestamp) as ll2_last_updated
        , cast(flag_payload_announced as integer) as flag_payload_announced
        , cast(flag_date_confirmed as integer) as flag_date_confirmed
        , cast(_loaded_at as timestamp) as _loaded_at
        , {{ helper__audit_fields() }}
    from cte_int__ll2__launch_upcoming
)

select * from cte_final
