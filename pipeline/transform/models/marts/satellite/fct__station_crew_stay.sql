-- One row per person, flight and space station: everyone who has reached a space station, when they went up and when they came down (GCAT).
with cte_int__jsr__station_crew_stay as (
    select
        station_crew_stay_sk
        , ride_role_code
        , station_satcat_id
        , station_name
        , person_id
        , gcat_person_name
        , family_name
        , given_name
        , flag_family_name_first
        , citizen_country_code
        , human_mission_id
        , launch_ship_name
        , launch_datetime
        , landing_datetime
        , landing_ship_name
        , flag_aboard
        , _source_updated_at
    from {{ ref('int__jsr__station_crew_stay') }}
)

, cte_final as (
    select
        cast(station_crew_stay_sk as varchar) as station_crew_stay_sk
        , cast(ride_role_code as varchar) as ride_role_code
        , cast(station_satcat_id as integer) as station_satcat_id
        , cast(station_name as varchar) as station_name
        , cast(person_id as varchar) as person_id
        , cast(gcat_person_name as varchar) as gcat_person_name
        , cast(family_name as varchar) as family_name
        , cast(given_name as varchar) as given_name
        , cast(flag_family_name_first as integer) as flag_family_name_first
        , cast(citizen_country_code as varchar) as citizen_country_code
        , cast(human_mission_id as varchar) as human_mission_id
        , cast(launch_ship_name as varchar) as launch_ship_name
        , cast(launch_datetime as timestamp) as launch_datetime
        , cast(landing_datetime as timestamp) as landing_datetime
        , cast(landing_ship_name as varchar) as landing_ship_name
        , cast(flag_aboard as integer) as flag_aboard
        , cast(_source_updated_at as timestamp) as _source_updated_at
        , {{ helper__audit_fields() }}
    from cte_int__jsr__station_crew_stay
)

select * from cte_final
