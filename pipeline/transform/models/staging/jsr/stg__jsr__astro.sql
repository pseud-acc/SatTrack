-- From raw_jsr.astro (GCAT human spaceflight: one line for each person. Personal details the site doesn't use (birth, death, birthplace, gender, ethnicity) are left in the raw table): rename + cast only.
with cte_final as (
    select
        {{ sattrack.helper__clean_gcat_text('No') }} as person_id
        , {{ sattrack.helper__clean_gcat_text('Name') }} as gcat_person_name
        , {{ sattrack.helper__clean_gcat_text('Citizen') }} as citizen_country_code
        , {{ sattrack.helper__clean_gcat_text('Missions') }} as person_mission_roles
        , cast(_loaded_at as timestamp) as _loaded_at
        , cast(_source_updated_at as timestamp) as _source_updated_at
        , cast(_source_row_number as integer) as _source_row_number
        , _source_file
        , _run_id
    from {{ source('jsr', 'astro') }}
)

select * from cte_final
