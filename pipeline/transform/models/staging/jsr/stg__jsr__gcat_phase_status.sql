-- 1:1 with raw_jsr.gcat_phase_status (GCAT's phase status table, parsed from phases.html at ingestion): rename + cast only.
with cte_final as (
    select
        cast(status_code as varchar) as phase_status
        , cast(status_description as varchar) as phase_status_description
        , cast(status_interpretation as varchar) as phase_status_interpretation
        , nullif(nullif(trim(status_externality), ''), '-') as phase_status_externality
        , cast(status_group as varchar) as phase_status_group
        , cast(_source_url as varchar) as _source_url
        , cast(_loaded_at as timestamp) as _loaded_at
        , _run_id
    from {{ source('jsr', 'gcat_phase_status') }}
)

select * from cte_final
