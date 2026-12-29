-- App export: the transmitters dataset (docs/app-data-contract.md; decisions D-126, D-128).
-- One record per active radio signal SatNOGS DB records on a satellite SatTrack tracks, keyed by SatNOGS's transmitter id.
-- SatNOGS DB fields only, plus the satellite's catalogue number and SatTrack's amateur or other group, so the file can stay
-- under SatNOGS DB's CC BY-SA 4.0: never add a field from another source here. The satellite's name comes from the objects
-- dataset. Frequencies are in Hz; satnogs_updated_at is when the entry was last edited and is always shown.
with cte_fct__radio_signal as (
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
        , satnogs_updated_at
        , _loaded_at
    from {{ ref('fct__radio_signal') }}
)

, cte_fct__satellite_master as (
    select satcat_id
    from {{ ref('fct__satellite_master') }}
)

, cte_on_tracked_satellites as ( -- only satellites SatTrack tracks
    select
        rad.satnogs_transmitter_id
        , rad.satcat_id
        , rad.satcat_id_source
        , rad.signal_group
        , rad.signal_group_rule
        , rad.satnogs_description
        , rad.satnogs_transmitter_type
        , rad.satnogs_uplink_low_hz
        , rad.satnogs_uplink_high_hz
        , rad.satnogs_downlink_low_hz
        , rad.satnogs_downlink_high_hz
        , rad.satnogs_downlink_drift_ppb
        , rad.satnogs_downlink_mode
        , rad.satnogs_uplink_mode
        , rad.flag_inverted_transponder
        , rad.satnogs_baud
        , rad.satnogs_satellite_id
        , rad.satnogs_service
        , rad.satnogs_iaru_coordination
        , rad.satnogs_iaru_coordination_url
        , rad.flag_frequency_violation
        , rad.flag_unconfirmed
        , rad.satnogs_updated_at
        , rad._loaded_at
    from cte_fct__radio_signal as rad
    inner join cte_fct__satellite_master as mas
        on mas.satcat_id = rad.satcat_id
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
        , strftime(satnogs_updated_at, '%Y-%m-%dT%H:%M:%S') as satnogs_updated_at
        , strftime(_loaded_at, '%Y-%m-%dT%H:%M:%S') as fetched_at
    from cte_on_tracked_satellites
)

select * from cte_final
order by satnogs_transmitter_id
