-- One row per active radio signal SatNOGS DB records on a satellite in the GP feed: the fourth recorded exception to "take
-- data only from its original publishers" (D-126, D-128). CC BY-SA 4.0: never joined into a file with another licence, and
-- credited to SatNOGS DB with each entry's last-edited date wherever shown.
with cte_int__satnogs__radio_signal as (
    select
        satnogs_transmitter_id
        , satcat_id
        , satcat_id_source
        , signal_group
        , signal_group_rule
        , satnogs_description
        , satnogs_transmitter_type
        , satnogs_uplink_low_hz
        , satnogs_uplink_high_hz
        , satnogs_downlink_low_hz
        , satnogs_downlink_high_hz
        , satnogs_downlink_drift_ppb
        , satnogs_downlink_mode
        , satnogs_uplink_mode
        , flag_inverted_transponder
        , satnogs_baud
        , satnogs_satellite_id
        , satnogs_service
        , satnogs_iaru_coordination
        , satnogs_iaru_coordination_url
        , flag_frequency_violation
        , flag_unconfirmed
        , satnogs_citation
        , satnogs_updated_at
        , _loaded_at
    from {{ ref('int__satnogs__radio_signal') }}
)

, cte_final as (
    select
        cast(satnogs_transmitter_id as varchar) as satnogs_transmitter_id
        , cast(satcat_id as integer) as satcat_id
        , cast(satcat_id_source as varchar) as satcat_id_source
        , cast(signal_group as varchar) as signal_group
        , cast(signal_group_rule as varchar) as signal_group_rule
        , cast(satnogs_description as varchar) as satnogs_description
        , cast(satnogs_transmitter_type as varchar) as satnogs_transmitter_type
        , cast(satnogs_uplink_low_hz as bigint) as satnogs_uplink_low_hz
        , cast(satnogs_uplink_high_hz as bigint) as satnogs_uplink_high_hz
        , cast(satnogs_downlink_low_hz as bigint) as satnogs_downlink_low_hz
        , cast(satnogs_downlink_high_hz as bigint) as satnogs_downlink_high_hz
        , cast(satnogs_downlink_drift_ppb as integer) as satnogs_downlink_drift_ppb
        , cast(satnogs_downlink_mode as varchar) as satnogs_downlink_mode
        , cast(satnogs_uplink_mode as varchar) as satnogs_uplink_mode
        , cast(flag_inverted_transponder as integer) as flag_inverted_transponder
        , cast(satnogs_baud as double) as satnogs_baud
        , cast(satnogs_satellite_id as varchar) as satnogs_satellite_id
        , cast(satnogs_service as varchar) as satnogs_service
        , cast(satnogs_iaru_coordination as varchar) as satnogs_iaru_coordination
        , cast(satnogs_iaru_coordination_url as varchar) as satnogs_iaru_coordination_url
        , cast(flag_frequency_violation as integer) as flag_frequency_violation
        , cast(flag_unconfirmed as integer) as flag_unconfirmed
        , cast(satnogs_citation as varchar) as satnogs_citation
        , cast(satnogs_updated_at as timestamp) as satnogs_updated_at
        , cast(_loaded_at as timestamp) as _loaded_at
        , {{ helper__audit_fields() }}
    from cte_int__satnogs__radio_signal
)

select * from cte_final
