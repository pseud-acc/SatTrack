-- 1:1 with raw_satnogs.transmitter (SatNOGS DB's transmitters, every service and status; D-126, D-128): rename + cast.
with cte_final as (
    select
        cast(nullif(trim("uuid"), '') as varchar) as satnogs_transmitter_id
        , cast(nullif(trim("description"), '') as varchar) as satnogs_description
        , cast(nullif(trim("status"), '') as varchar) as satnogs_status
        , cast(nullif(trim("type"), '') as varchar) as satnogs_transmitter_type
        , try_cast(nullif("uplink_low", '') as bigint) as satnogs_uplink_low_hz
        , try_cast(nullif("uplink_high", '') as bigint) as satnogs_uplink_high_hz
        , try_cast(nullif("downlink_low", '') as bigint) as satnogs_downlink_low_hz
        , try_cast(nullif("downlink_high", '') as bigint) as satnogs_downlink_high_hz
        , try_cast(nullif("downlink_drift", '') as integer) as satnogs_downlink_drift_ppb
        , cast(nullif(trim("mode"), '') as varchar) as satnogs_downlink_mode
        , cast(nullif(trim("uplink_mode"), '') as varchar) as satnogs_uplink_mode
        , cast(try_cast("invert" as boolean) as integer) as flag_inverted_transponder
        , try_cast(nullif("baud", '') as double) as satnogs_baud
        , cast(nullif(trim("sat_id"), '') as varchar) as satnogs_satellite_id
        , try_cast(nullif("norad_cat_id", '') as integer) as satnogs_satcat_id
        , try_cast(nullif("norad_follow_id", '') as integer) as satnogs_followed_satcat_id
        , cast(nullif(trim("service"), '') as varchar) as satnogs_service
        , cast(nullif(trim("iaru_coordination"), '') as varchar) as satnogs_iaru_coordination
        , cast(nullif(trim("iaru_coordination_url"), '') as varchar) as satnogs_iaru_coordination_url
        , cast(try_cast("frequency_violation" as boolean) as integer) as flag_frequency_violation
        , cast(try_cast("unconfirmed" as boolean) as integer) as flag_unconfirmed
        , cast(nullif(trim("citation"), '') as varchar) as satnogs_citation
        , try_cast(nullif("updated", '') as timestamp) as satnogs_updated_at
        , cast(_loaded_at as timestamp) as _loaded_at
        , _run_id
    from {{ source('satnogs', 'transmitter') }}
)

select * from cte_final
