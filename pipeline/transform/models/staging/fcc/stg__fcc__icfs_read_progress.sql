-- 1:1 with raw_fcc.icfs_read_progress (how far the reading of the FCC's filing system has got, D-146): rename + cast only.
-- One row. walked_at, not_before and read_at (epoch seconds) are the loader's own clocks and stay in raw.
with cte_final as (
    select
        try_cast(nullif("total_records", '') as integer) as icfs_total_records
        , try_cast(nullif("walk_offset", '') as integer) as icfs_walk_offset
        , try_cast(nullif("passes_completed", '') as integer) as icfs_passes_completed
        , cast(_loaded_at as timestamp) as _loaded_at
        , _run_id
    from {{ source('fcc', 'icfs_read_progress') }}
)

select * from cte_final
