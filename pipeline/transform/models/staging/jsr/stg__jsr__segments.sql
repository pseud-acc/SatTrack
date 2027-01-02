-- From raw_jsr.segments (GCAT human spaceflight: one line for each part of a flight by each person): rename + cast only.
with cte_final as (
    select
        {{ sattrack.helper__clean_gcat_text('RideRoleCode') }} as ride_role_code
        , {{ sattrack.helper__cast_gcat_value('SegNo', 'integer') }} as ride_segment_number
        , {{ sattrack.helper__clean_gcat_text('SegRoleCode') }} as segment_role_code
        , {{ sattrack.helper__clean_gcat_text('ID') }} as person_id
        , {{ sattrack.helper__clean_gcat_text('Date1') }} as segment_start_date_raw
        , {{ sattrack.helper__clean_gcat_text('Event1') }} as segment_start_event
        , {{ sattrack.helper__clean_gcat_text('Date2') }} as segment_end_date_raw
        , {{ sattrack.helper__clean_gcat_text('Event2') }} as segment_end_event
        , cast(_loaded_at as timestamp) as _loaded_at
        , cast(_source_updated_at as timestamp) as _source_updated_at
        , cast(_source_row_number as integer) as _source_row_number
        , _source_file
        , _run_id
    from {{ source('jsr', 'segments') }}
)

select * from cte_final
