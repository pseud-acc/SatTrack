-- From raw_jsr.rides (GCAT human spaceflight: one line for each flight by each person. The people's rank, employer and sponsor are left in the raw table): rename + cast only.
with cte_final as (
    select
        {{ sattrack.helper__clean_gcat_text('No') }} as gcat_ride_number
        , {{ sattrack.helper__clean_gcat_text('RoleCode') }} as ride_role_code
        , {{ sattrack.helper__clean_gcat_text('Mission') }} as launch_ship_name
        , {{ sattrack.helper__clean_gcat_text('HSFID') }} as human_mission_id
        , {{ sattrack.helper__clean_gcat_text('Role') }} as crew_role
        , {{ sattrack.helper__clean_gcat_text('ID') }} as person_id
        , {{ sattrack.helper__clean_gcat_text('LDate') }} as launch_date_raw
        , {{ sattrack.helper__clean_gcat_text('Segments') }} as ride_segment_codes
        , cast(_loaded_at as timestamp) as _loaded_at
        , cast(_source_updated_at as timestamp) as _source_updated_at
        , cast(_source_row_number as integer) as _source_row_number
        , _source_file
        , _run_id
    from {{ source('jsr', 'rides') }}
)

select * from cte_final
