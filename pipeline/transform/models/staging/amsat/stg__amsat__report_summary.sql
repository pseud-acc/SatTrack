-- 1:1 with raw_amsat.report_summary (AMSAT's report counts over 30 days, per listing and report value; D-126): rename +
-- cast. Counts and times only: nothing about an operator is landed.
with cte_final as (
    select
        cast(nullif(trim("name"), '') as varchar) as amsat_listing_name
        , cast(nullif(trim("report"), '') as varchar) as amsat_report_value
        , try_cast(nullif("report_count", '') as integer) as amsat_report_count
        , try_cast(nullif("latest_observation_time", '') as timestamp) as amsat_latest_observation_time
        , cast(_loaded_at as timestamp) as _loaded_at
        , _run_id
    from {{ source('amsat', 'report_summary') }}
)

select * from cte_final
