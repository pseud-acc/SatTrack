-- 1:1 with raw_fcc.notice (the FCC's numbered documents, D-140): rename + cast only.
with cte_final as (
    select
        cast(nullif(trim("notice_id"), '') as varchar) as fcc_notice_id
        , cast(nullif("series", '') as varchar) as fcc_notice_series
        , try_cast(nullif("series_year", '') as integer) as fcc_notice_series_year
        , try_cast(nullif("number", '') as integer) as fcc_notice_number
        , try_cast(nullif("flag_satellite_notice", '') as integer) as flag_satellite_notice
        , cast(nullif("notice_text", '') as varchar) as fcc_notice_text
        , cast(nullif("_source_url", '') as varchar) as fcc_notice_url
        , cast(_loaded_at as timestamp) as _loaded_at
        , _run_id
    from {{ source('fcc', 'notice') }}
)

select * from cte_final
