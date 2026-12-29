-- 1:1 with the ad-hoc seed manual_amateur_satellite_band (D-128): cast and clean only. The bands the ITU Radio
-- Regulations allocate to the amateur-satellite service, as the IARU's guide for satellite developers lists them.
with cte_manual_amateur_satellite_band as (
    select
        band_low_khz
        , band_high_khz
        , allocation_area
        , allocation_status
        , flag_space_to_earth
        , band_source_name
        , band_source_url
        , band_source_quote
    from {{ ref('manual_amateur_satellite_band') }}
)

, cte_final as (
    select
        cast(band_low_khz as bigint) as band_low_khz
        , cast(band_high_khz as bigint) as band_high_khz
        , cast(trim(allocation_area) as varchar) as allocation_area
        , cast(trim(allocation_status) as varchar) as allocation_status
        , cast(flag_space_to_earth as integer) as flag_space_to_earth
        , cast(trim(band_source_name) as varchar) as band_source_name
        , cast(trim(band_source_url) as varchar) as band_source_url
        , cast(trim(band_source_quote) as varchar) as band_source_quote
    from cte_manual_amateur_satellite_band
)

select * from cte_final
