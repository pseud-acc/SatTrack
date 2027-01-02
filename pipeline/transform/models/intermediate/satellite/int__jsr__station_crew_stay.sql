-- One row per person, flight and space station: everyone who reached a space station, from GCAT's human spaceflight tables.
--   * Reached: the flight docked with it, by int__jsr__human_ride's rules.
--   * A station name this model doesn't know keeps its row with no station_satcat_id, and a test warns.
with cte_int__jsr__human_ride as (
    select
        ride_role_code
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
        , docked_station_refs
        , mission_docked_station_ref
        , _source_updated_at
    from {{ ref('int__jsr__human_ride') }}
)

, cte_station_names as ( -- GCAT writes one station several ways; the number is its US catalogue number
    select
        station_ref
        , station_satcat_id
        , station_name
    from (
        values
            ('Salyut', 5160, 'Salyut 1')
            , ('Salyut-1', 5160, 'Salyut 1')
            , ('Salyut 1', 5160, 'Salyut 1')
            , ('Skylab', 6633, 'Skylab')
            , ('Skylab 1', 6633, 'Skylab')
            , ('Salyut-3', 7342, 'Salyut 3')
            , ('Salyut 3', 7342, 'Salyut 3')
            , ('Salyut-4', 7591, 'Salyut 4')
            , ('Salyut 4', 7591, 'Salyut 4')
            , ('Salyut-5', 8911, 'Salyut 5')
            , ('Salyut 5', 8911, 'Salyut 5')
            , ('Salyut-6', 10382, 'Salyut 6')
            , ('Salyut 6', 10382, 'Salyut 6')
            , ('Salyut-7', 13138, 'Salyut 7')
            , ('Salyut 7', 13138, 'Salyut 7')
            , ('Mir', 16609, 'Mir')
            , ('ISS', 25544, 'International Space Station')
            , ('Tiangong 1', 37820, 'Tiangong 1')
            , ('Tiangong-1', 37820, 'Tiangong 1')
            , ('TG1', 37820, 'Tiangong 1')
            , ('Tiangong 2', 41765, 'Tiangong 2')
            , ('Tiangong-2', 41765, 'Tiangong 2')
            , ('TG2', 41765, 'Tiangong 2')
            , ('Tianhe', 48274, 'Tiangong')
            , ('Tiangong', 48274, 'Tiangong')
            , ('TG', 48274, 'Tiangong')
    ) as known (station_ref, station_satcat_id, station_name)
)

, cte_docked_refs as (
    select
        ride_role_code
        , unnest(string_split(docked_station_refs, '|')) as station_ref
    from cte_int__jsr__human_ride
)

, cte_ride_dockings as ( -- each known station a part of the flight names
    select distinct
        ref.ride_role_code
        , nam.station_satcat_id
        , nam.station_name
    from cte_docked_refs as ref
    inner join cte_station_names as nam
        on nam.station_ref = ref.station_ref
)

, cte_mission_dockings as ( -- the mission's station, when no part of the flight names one
    select
        rid.ride_role_code
        , nam.station_satcat_id
        , coalesce(nam.station_name, rid.mission_docked_station_ref) as station_name
    from cte_int__jsr__human_ride as rid
    left join cte_station_names as nam
        on nam.station_ref = rid.mission_docked_station_ref
    left join cte_ride_dockings as doc
        on doc.ride_role_code = rid.ride_role_code
    where rid.mission_docked_station_ref is not null
        and doc.ride_role_code is null
)

, cte_stations as (
    select
        ride_role_code
        , station_satcat_id
        , station_name
    from cte_ride_dockings
    union all
    select
        ride_role_code
        , station_satcat_id
        , station_name
    from cte_mission_dockings
)

, cte_final as (
    select
        {{ dbt_utils.generate_surrogate_key(['rid.ride_role_code', 'rid.person_id', 'sta.station_name']) }} as station_crew_stay_sk
        , rid.ride_role_code
        , sta.station_satcat_id
        , sta.station_name
        , rid.person_id
        , rid.gcat_person_name
        , rid.family_name
        , rid.given_name
        , rid.flag_family_name_first
        , rid.citizen_country_code
        , rid.human_mission_id
        , rid.launch_ship_name
        , rid.launch_datetime
        , rid.landing_datetime
        , rid.landing_ship_name
        , rid.flag_aboard
        , rid._source_updated_at
        , {{ helper__audit_fields() }}
    from cte_stations as sta
    inner join cte_int__jsr__human_ride as rid
        on rid.ride_role_code = sta.ride_role_code
)

select * from cte_final
