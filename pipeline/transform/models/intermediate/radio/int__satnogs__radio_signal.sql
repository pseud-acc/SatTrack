-- One row per active SatNOGS DB transmitter on a satellite in the Space-Track GP feed (D-128): every service, on every
-- satellite.
--   * Satellite: the transmitter's own catalogue number when the feed has it, else the one SatNOGS follows for it. SatNOGS
--     files a newly launched satellite under a temporary number and follows the catalogued object it takes it to be.
--   * Signal group: 'amateur' when SatNOGS's service is Amateur, or it is Unknown (or missing) and the whole downlink is
--     inside one band allocated to the amateur-satellite service in the space-to-Earth direction; else 'other'.
with cte_stg__satnogs__transmitter as (
    select
        satnogs_transmitter_id
        , satnogs_description
        , satnogs_status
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
        , satnogs_satcat_id
        , satnogs_followed_satcat_id
        , satnogs_service
        , satnogs_iaru_coordination
        , satnogs_iaru_coordination_url
        , flag_frequency_violation
        , flag_unconfirmed
        , satnogs_citation
        , satnogs_updated_at
        , _loaded_at
    from {{ ref('stg__satnogs__transmitter') }}
)

, cte_stg__sattrack__manual_amateur_satellite_band as (
    select
        band_low_khz
        , band_high_khz
        , flag_space_to_earth
    from {{ ref('stg__sattrack__manual_amateur_satellite_band') }}
)

, cte_int__xsrc__satellite_gcat_matched as (
    select satcat_id
    from {{ ref('int__xsrc__satellite_gcat_matched') }}
)

, cte_amateur_band_downlinks as ( -- transmitters whose whole downlink is inside one amateur-satellite downlink band
    select distinct
        trn.satnogs_transmitter_id
    from cte_stg__satnogs__transmitter as trn
    inner join cte_stg__sattrack__manual_amateur_satellite_band as bnd
        on trn.satnogs_downlink_low_hz >= bnd.band_low_khz * 1000
        and coalesce(trn.satnogs_downlink_high_hz, trn.satnogs_downlink_low_hz) <= bnd.band_high_khz * 1000
    where bnd.flag_space_to_earth = 1
)

, cte_active_signals as ( -- active transmitters, with the satellite each belongs to
    select
        trn.satnogs_transmitter_id
        , coalesce(own.satcat_id, fol.satcat_id) as satcat_id
        , case when own.satcat_id is not null then 'own' else 'followed' end as satcat_id_source
        , trn.satnogs_description
        , trn.satnogs_transmitter_type
        , trn.satnogs_uplink_low_hz
        , trn.satnogs_uplink_high_hz
        , trn.satnogs_downlink_low_hz
        , trn.satnogs_downlink_high_hz
        , trn.satnogs_downlink_drift_ppb
        , trn.satnogs_downlink_mode
        , trn.satnogs_uplink_mode
        , coalesce(trn.flag_inverted_transponder, 0) as flag_inverted_transponder
        , trn.satnogs_baud
        , trn.satnogs_satellite_id
        , coalesce(trn.satnogs_service, 'Unknown') as satnogs_service
        , trn.satnogs_iaru_coordination
        , trn.satnogs_iaru_coordination_url
        , coalesce(trn.flag_frequency_violation, 0) as flag_frequency_violation
        , coalesce(trn.flag_unconfirmed, 0) as flag_unconfirmed
        , trn.satnogs_citation
        , trn.satnogs_updated_at
        , trn._loaded_at
    from cte_stg__satnogs__transmitter as trn
    left join cte_int__xsrc__satellite_gcat_matched as own
        on own.satcat_id = trn.satnogs_satcat_id
    left join cte_int__xsrc__satellite_gcat_matched as fol
        on fol.satcat_id = trn.satnogs_followed_satcat_id
    where trn.satnogs_status = 'active'
        and coalesce(own.satcat_id, fol.satcat_id) is not null
)

, cte_grouped_signals as ( -- which rule puts each signal in its group
    select
        sig.satnogs_transmitter_id
        , sig.satcat_id
        , sig.satcat_id_source
        , case
            when sig.satnogs_service = 'Amateur' then 'service_amateur'
            when sig.satnogs_service = 'Unknown' and bnd.satnogs_transmitter_id is not null then 'unknown_in_amateur_band'
            else 'not_amateur'
        end as signal_group_rule
        , sig.satnogs_description
        , sig.satnogs_transmitter_type
        , sig.satnogs_uplink_low_hz
        , sig.satnogs_uplink_high_hz
        , sig.satnogs_downlink_low_hz
        , sig.satnogs_downlink_high_hz
        , sig.satnogs_downlink_drift_ppb
        , sig.satnogs_downlink_mode
        , sig.satnogs_uplink_mode
        , sig.flag_inverted_transponder
        , sig.satnogs_baud
        , sig.satnogs_satellite_id
        , sig.satnogs_service
        , sig.satnogs_iaru_coordination
        , sig.satnogs_iaru_coordination_url
        , sig.flag_frequency_violation
        , sig.flag_unconfirmed
        , sig.satnogs_citation
        , sig.satnogs_updated_at
        , sig._loaded_at
    from cte_active_signals as sig
    left join cte_amateur_band_downlinks as bnd
        on bnd.satnogs_transmitter_id = sig.satnogs_transmitter_id
)

, cte_final as (
    select
        satnogs_transmitter_id
        , satcat_id
        , satcat_id_source
        , case when signal_group_rule = 'not_amateur' then 'other' else 'amateur' end as signal_group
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
        , {{ helper__audit_fields() }}
    from cte_grouped_signals
)

select * from cte_final
