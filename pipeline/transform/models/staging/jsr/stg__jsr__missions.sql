-- From raw_jsr.missions (GCAT human spaceflight: one line for each mission): rename + cast only.
with cte_final as (
    select
        {{ sattrack.helper__clean_gcat_text('HSFID') }} as human_mission_id
        , {{ sattrack.helper__clean_gcat_text('HSFTAG') }} as human_mission_tag
        , {{ sattrack.helper__clean_gcat_text('JTAG') }} as jcat
        , {{ sattrack.helper__clean_gcat_text('Ship') }} as ship_name
        , {{ sattrack.helper__clean_gcat_text('LDate') }} as launch_date_raw
        , {{ sattrack.helper__clean_gcat_text('EDate') }} as mission_end_date_raw
        , {{ sattrack.helper__clean_gcat_text('Station') }} as station_ref
        , cast(_loaded_at as timestamp) as _loaded_at
        , cast(_source_updated_at as timestamp) as _source_updated_at
        , cast(_source_row_number as integer) as _source_row_number
        , _source_file
        , _run_id
    from {{ source('jsr', 'missions') }}
)

select * from cte_final
