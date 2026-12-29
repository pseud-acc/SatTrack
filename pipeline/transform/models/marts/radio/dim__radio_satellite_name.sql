-- One row per satellite with a name radio operators use for it, e.g. SO-50 for SAUDISAT 1C (D-126 decision 3). Shown first
-- on radio pages, with the catalogue name beside it. Names: AMSAT's listings, then CelesTrak's `amateur` group.
with cte_int__xsrc__radio_satellite_name as (
    select
        satcat_id
        , radio_satellite_name
        , radio_satellite_name_source
    from {{ ref('int__xsrc__radio_satellite_name') }}
)

, cte_final as (
    select
        cast(satcat_id as integer) as satcat_id
        , cast(radio_satellite_name as varchar) as radio_satellite_name
        , cast(radio_satellite_name_source as varchar) as radio_satellite_name_source
        , {{ helper__audit_fields() }}
    from cte_int__xsrc__radio_satellite_name
)

select * from cte_final
