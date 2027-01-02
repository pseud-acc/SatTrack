-- One row per person's flight, from GCAT's human spaceflight tables: who, when, in which ships, and what they docked with.
--   * Launch is the start of the flight's first part and landing the end of its last, so the days up include the way there and
--     back. A last part whose end event isn't a landing is still going on: flag_aboard = 1 and no landing.
--   * docked_station_refs: what the flight's parts say they docked with ("Docked with ISS"), separated by |.
--   * mission_docked_station_ref: the mission's own Station, when GCAT's catalogue says that its ship docked (first phase ended
--     DK: a Space Shuttle crew's flight is one part, launch to landing, and names no docking), or when the flight has several
--     parts (someone who changed ship at the station). So STS-63, which flew close to Mir, has none.
--   * Names: GCAT writes the family name first, then a comma; names with no comma have it first by custom. Shown in that order
--     for people of China, Viet Nam and South Korea, and with the given name first for everyone else.
with cte_stg__jsr__rides as (
    select
        ride_role_code
        , launch_ship_name
        , human_mission_id
        , person_id
        , _source_updated_at
    from {{ ref('stg__jsr__rides') }}
)

, cte_stg__jsr__segments as (
    select
        ride_role_code
        , ride_segment_number
        , segment_start_event
        , segment_end_event
        , {{ helper__parse_vague_date_columns('segment_start_date_raw', 'segment_start_datetime') }}
        , {{ helper__parse_vague_date_columns('segment_end_date_raw', 'segment_end_datetime') }}
    from {{ ref('stg__jsr__segments') }}
)

, cte_stg__jsr__astro as (
    select
        person_id
        , gcat_person_name
        , citizen_country_code
    from {{ ref('stg__jsr__astro') }}
)

, cte_stg__jsr__missions as (
    select
        human_mission_id
        , jcat
        , station_ref
    from {{ ref('stg__jsr__missions') }}
)

, cte_stg__jsr__satcat as (
    select
        jcat
        , phase_status
    from {{ ref('stg__jsr__satcat') }}
)

, cte_stg__jsr__satcat100k as (
    select
        jcat
        , phase_status
    from {{ ref('stg__jsr__satcat100k') }}
)

, cte_ship_status as (
    select
        jcat
        , phase_status
    from cte_stg__jsr__satcat
    union all
    select
        jcat
        , phase_status
    from cte_stg__jsr__satcat100k
)

, cte_ride_dates as ( -- a flight from its first part to its last
    select
        ride_role_code
        , arg_min(segment_start_datetime, ride_segment_number) as launch_datetime
        , arg_max(segment_end_datetime, ride_segment_number) as last_end_datetime
        , arg_max(segment_end_event, ride_segment_number) as last_end_event
        , count(*) as segment_count
    from cte_stg__jsr__segments
    group by ride_role_code
)

, cte_segment_events as (
    select
        ride_role_code
        , segment_start_event as segment_event
    from cte_stg__jsr__segments
    union all
    select
        ride_role_code
        , segment_end_event as segment_event
    from cte_stg__jsr__segments
)

, cte_ride_dockings as ( -- what each flight docked with, in GCAT's words: stations, and ships too
    select
        ride_role_code
        , string_agg(distinct trim(regexp_extract(segment_event, '[Dd]ocked (?:with|to) (.+)$', 1)), '|') as docked_station_refs
    from cte_segment_events
    where regexp_matches(segment_event, '[Dd]ocked (?:with|to) ')
    group by ride_role_code
)

, cte_person_name_parts as (
    select
        person_id
        , gcat_person_name
        , citizen_country_code
        , trim(regexp_replace(split_part(gcat_person_name, ',', 1), '\s*\([^)]*\)', '', 'g')) as before_comma
        , trim(regexp_replace(regexp_extract(gcat_person_name, '^[^,]*,(.*)$', 1), '\s*\([^)]*\)', '', 'g')) as after_comma
        , gcat_person_name like '%,%' as has_comma
    from cte_stg__jsr__astro
)

, cte_person_names as (
    select
        person_id
        , gcat_person_name
        , citizen_country_code
        , replace(case when has_comma then before_comma else split_part(before_comma, ' ', 1) end, '''', '') as family_name
        , replace(case
            when regexp_matches(after_comma, '\*[A-Z]') then regexp_extract(after_comma, '\*([A-Z][\w.-]+)', 1)
            when has_comma then split_part(after_comma, ' ', 1)
            when citizen_country_code in ('CN', 'VN', 'KR') then trim(regexp_extract(before_comma, '^\S+\s+(.*)$', 1))
            else split_part(before_comma, ' ', 2)
        end, '''', '') as given_name
        , cast(not has_comma and citizen_country_code in ('CN', 'VN', 'KR') as integer) as flag_family_name_first
    from cte_person_name_parts
)

, cte_final as (
    select
        rid.ride_role_code
        , rid.person_id
        , nam.gcat_person_name
        , nam.family_name
        , nam.given_name
        , nam.flag_family_name_first
        , nam.citizen_country_code
        , rid.human_mission_id
        , rid.launch_ship_name
        , dat.launch_datetime
        , case when regexp_matches(dat.last_end_event, '^(Land|Splash)') then dat.last_end_datetime end as landing_datetime
        , case when regexp_matches(dat.last_end_event, '^(Land|Splash)')
            then nullif(trim(regexp_extract(dat.last_end_event, ' on (.+)$', 1)), '') end as landing_ship_name
        , cast(not coalesce(regexp_matches(dat.last_end_event, '^(Land|Splash)'), false) as integer) as flag_aboard
        , doc.docked_station_refs
        , case when shp.phase_status = 'DK' or dat.segment_count > 1 then mis.station_ref end as mission_docked_station_ref
        , rid._source_updated_at
        , {{ helper__audit_fields() }}
    from cte_stg__jsr__rides as rid
    inner join cte_ride_dates as dat
        on dat.ride_role_code = rid.ride_role_code
    left join cte_person_names as nam
        on nam.person_id = rid.person_id
    left join cte_ride_dockings as doc
        on doc.ride_role_code = rid.ride_role_code
    left join cte_stg__jsr__missions as mis
        on mis.human_mission_id = rid.human_mission_id
    left join cte_ship_status as shp
        on shp.jcat = mis.jcat
)

select * from cte_final
