-- App export: the amateur_names dataset (docs/app-data-contract.md; decision D-126).
-- One record per tracked satellite with a name radio operators use for it, keyed by satcat_id, e.g. SO-50 for 27607.
with cte_dim__radio_satellite_name as (
    select
        satcat_id
        , radio_satellite_name
        , radio_satellite_name_source
    from {{ ref('dim__radio_satellite_name') }}
)

, cte_fct__satellite_master as (
    select satcat_id
    from {{ ref('fct__satellite_master') }}
)

, cte_on_tracked_satellites as ( -- only satellites SatTrack tracks
    select
        rad.satcat_id
        , rad.radio_satellite_name
        , rad.radio_satellite_name_source
    from cte_dim__radio_satellite_name as rad
    inner join cte_fct__satellite_master as mas
        on mas.satcat_id = rad.satcat_id
)

, cte_final as (
    select
        cast(satcat_id as integer) as satcat_id
        , cast(radio_satellite_name as varchar) as radio_satellite_name
        , cast(radio_satellite_name_source as varchar) as radio_satellite_name_source
    from cte_on_tracked_satellites
)

select * from cte_final
order by satcat_id
