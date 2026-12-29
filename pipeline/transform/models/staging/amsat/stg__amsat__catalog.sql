-- 1:1 with raw_amsat.catalog (AMSAT's satellite status listings, one per satellite and mode; D-126): rename + cast.
with cte_final as (
    select
        cast(nullif(trim("name"), '') as varchar) as amsat_listing_name
        , cast(nullif(trim("display_name"), '') as varchar) as amsat_listing_display_name
        , cast(nullif(trim("website"), '') as varchar) as amsat_website
        , try_cast(nullif("norad_cat_id", '') as integer) as amsat_satcat_id
        , cast(_loaded_at as timestamp) as _loaded_at
        , _run_id
    from {{ source('amsat', 'catalog') }}
)

select * from cte_final
