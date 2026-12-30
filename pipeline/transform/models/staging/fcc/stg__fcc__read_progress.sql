-- 1:1 with raw_fcc.read_progress (how far each numbered series has been read, D-140): rename + cast only.
-- read_to_end_at (epoch seconds) is the loader's own clock for "once a day" and stays in raw.
with cte_final as (
    select
        cast(nullif("series", '') as varchar) as fcc_notice_series
        , try_cast(nullif("series_year", '') as integer) as fcc_notice_series_year
        , try_cast(nullif("last_number", '') as integer) as fcc_last_notice_number
        , try_cast(nullif("next_number", '') as integer) as fcc_next_notice_number
        , try_cast(nullif("flag_caught_up", '') as integer) as flag_fcc_caught_up
        , cast(_loaded_at as timestamp) as _loaded_at
        , _run_id
    from {{ source('fcc', 'read_progress') }}
)

select * from cte_final
