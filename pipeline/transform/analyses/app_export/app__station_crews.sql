-- App export: the station_crews dataset (docs/app-data-contract.md; decision D-156).
-- One record per person and launch to a space station, keyed by station_satcat_id, person_id and launch_datetime. A station GCAT
-- has started to name another way has no number yet, so its visits are left out until the model knows the name (a test warns).
with cte_fct__station_crew_stay as (
    select
        station_satcat_id
        , station_name
        , person_id
        , given_name
        , family_name
        , flag_family_name_first
        , citizen_country_code
        , launch_ship_name
        , launch_datetime
        , landing_datetime
        , landing_ship_name
        , flag_aboard
        , _source_updated_at
    from {{ ref('fct__station_crew_stay') }}
)

, cte_numbered as ( -- one record per key, whatever GCAT's tables repeat
    select
        station_satcat_id
        , station_name
        , person_id
        , given_name
        , family_name
        , flag_family_name_first
        , citizen_country_code
        , launch_ship_name
        , launch_datetime
        , landing_datetime
        , landing_ship_name
        , flag_aboard
        , _source_updated_at
    from cte_fct__station_crew_stay
    where station_satcat_id is not null
        and person_id is not null
        and launch_datetime is not null
    qualify row_number() over (
        partition by station_satcat_id, person_id, launch_datetime
        order by landing_datetime desc nulls first
    ) = 1
)

, cte_final as (
    select
        cast(station_satcat_id as integer) as station_satcat_id
        , cast(station_name as varchar) as station_name
        , cast(person_id as varchar) as person_id
        , cast(given_name as varchar) as given_name
        , cast(family_name as varchar) as family_name
        , cast(flag_family_name_first as integer) as flag_family_name_first
        , cast(citizen_country_code as varchar) as citizen_country_code
        , cast(launch_ship_name as varchar) as launch_ship_name
        , strftime(launch_datetime, '%Y-%m-%dT%H:%M:%S') as launch_datetime
        , strftime(landing_datetime, '%Y-%m-%dT%H:%M:%S') as landing_datetime
        , cast(landing_ship_name as varchar) as landing_ship_name
        , cast(flag_aboard as integer) as flag_aboard
        , strftime(_source_updated_at, '%Y-%m-%dT%H:%M:%S') as people_updated_at
    from cte_numbered
)

select * from cte_final
order by station_satcat_id, person_id, launch_datetime
