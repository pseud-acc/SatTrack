-- App export: the launches_upcoming dataset (docs/app-data-contract.md; decision D-118).
-- One record per upcoming launch from The Space Devs' Launch Library 2, the third recorded exception to "take data
-- only from its original publishers": upcoming launches only, credited "Upcoming launches: Launch Library 2 (The Space
-- Devs)" wherever shown. Keyed by ll2_launch_id, LL2's own id. Times are UTC, as exact as ll2_net_precision says;
-- fetched_at is when SatTrack fetched the list (the app hides a list that is too old). Launches whose time has passed
-- are kept: the app decides what is still to come from its own clock, so the same data always gives the same file.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/launches_upcoming.schema.json.
with cte_fct__launch_upcoming as (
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
        , ll2_last_updated
        , flag_payload_announced
        , flag_date_confirmed
        , _loaded_at
    from {{ ref('fct__launch_upcoming') }}
)

, cte_final as (
    select
        cast(ll2_launch_id as varchar) as ll2_launch_id
        , cast(ll2_launch_name as varchar) as ll2_launch_name
        , strftime(ll2_net, '%Y-%m-%dT%H:%M:%S') as ll2_net
        , cast(ll2_net_precision as varchar) as ll2_net_precision
        , strftime(ll2_window_start, '%Y-%m-%dT%H:%M:%S') as ll2_window_start
        , strftime(ll2_window_end, '%Y-%m-%dT%H:%M:%S') as ll2_window_end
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
        , strftime(ll2_last_updated, '%Y-%m-%dT%H:%M:%S') as ll2_last_updated
        , cast(flag_payload_announced as integer) as flag_payload_announced
        , cast(flag_date_confirmed as integer) as flag_date_confirmed
        , strftime(_loaded_at, '%Y-%m-%dT%H:%M:%S') as fetched_at
    from cte_fct__launch_upcoming
)

select * from cte_final
order by ll2_launch_id
