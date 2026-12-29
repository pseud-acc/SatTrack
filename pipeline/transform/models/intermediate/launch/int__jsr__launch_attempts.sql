-- One row per orbital, near-orbital or deep space launch attempt (GCAT launch list, LaunchCode category O, N or D), with
-- its outcome and the reason it failed. N, near-orbital, is a target perigee of -1000 to 0 km: Starship's tests. int__jsr__launch_events holds the same launches once per payload; this one also has the
-- launches that lost everything on board, and GCAT's failure code.
-- Outcome: the letter after the category, which GCAT sets (success.html: a score below 0.75 counts as a failure).
-- Failure code: S2P2* reads "stage 2, propulsion (P), burn 2, later stages still fired (*)". A '?' marks doubt. Of two
-- causes (AD/S1S) the first is explained. The code is matched to GCAT's own list with its numbers put back to n and m:
-- first with the burn (SnPm), then without it (SnU for S2U2, which GCAT uses but does not list).
-- Rocket: size, stages, family and generic name come from GCAT's row for this name AND variant (the 68.4 m Falcon 9 of
-- today, not the 54.9 m one of 2010); int__jsr__launch_vehicles keeps one variant per name. Without that row, the name's
-- row with no variant, else its first.
with cte_stg__jsr__launch as (
    select
        launch_tag
        , launch_julian_date
        , launch_datetime_raw
        , launch_vehicle_type
        , launch_vehicle_variant
        , flight_id
        , launch_flight_name
        , launch_mission_name
        , launch_flight_code
        , launch_platform
        , site_code_raw
        , launch_pad
        , ascent_site_code
        , ascent_pad
        , insertion_apogee_km
        , insertion_apogee_flag
        , orbital_payload_t
        , launch_agency_code
        , launch_code
        , launch_failure_code
        , launch_service_code
        , launch_profile_code
        , launch_time_ref
        , launch_notes
        , _source_updated_at
    from {{ ref('stg__jsr__launch') }}
)

, cte_stg__jsr__gcat_launch_failure_codes as (
    select
        launch_failure_type
        , launch_failure_meaning
    from {{ ref('stg__jsr__gcat_launch_failure_codes') }}
)

, cte_int__jsr__launch_vehicles as (
    select
        launch_vehicle_name
        , launch_vehicle_brand
    from {{ ref('int__jsr__launch_vehicles') }}
)

, cte_stg__jsr__lv as (
    select
        launch_vehicle_name
        , launch_vehicle_variant
        , launch_vehicle_generic_name
        , launch_vehicle_family
        , launch_vehicle_length_m
        , launch_vehicle_diameter_m
        , launch_vehicle_min_stage
        , launch_vehicle_max_stage
        , _source_row_number
    from {{ ref('stg__jsr__lv') }}
    where launch_vehicle_name is not null
)

, cte_vehicle_by_name as ( -- one row per name: no-variant row first, then the first variant
    select
        launch_vehicle_name
        , launch_vehicle_generic_name
        , launch_vehicle_family
        , launch_vehicle_length_m
        , launch_vehicle_diameter_m
        , launch_vehicle_min_stage
        , launch_vehicle_max_stage
    from cte_stg__jsr__lv
    qualify row_number() over (partition by launch_vehicle_name order by launch_vehicle_variant nulls first, _source_row_number) = 1
)

, cte_vehicle_by_variant as ( -- one row per name and variant
    select
        launch_vehicle_name
        , launch_vehicle_variant
        , launch_vehicle_generic_name
        , launch_vehicle_family
        , launch_vehicle_length_m
        , launch_vehicle_diameter_m
        , launch_vehicle_min_stage
        , launch_vehicle_max_stage
    from cte_stg__jsr__lv
    where launch_vehicle_variant is not null
    qualify row_number() over (partition by launch_vehicle_name, launch_vehicle_variant order by _source_row_number) = 1
)

, cte_orbital as ( -- the launches that tried to reach orbit, almost reach it or go beyond it
    select
        launch_tag
        , launch_julian_date
        , launch_datetime_raw
        , launch_vehicle_type
        , launch_vehicle_variant
        , flight_id
        , launch_flight_name
        , launch_mission_name
        , launch_flight_code
        , launch_platform
        , site_code_raw
        , launch_pad
        , ascent_site_code
        , ascent_pad
        , insertion_apogee_km
        , insertion_apogee_flag
        , orbital_payload_t
        , launch_agency_code
        , launch_code
        , launch_failure_code
        , launch_service_code
        , launch_profile_code
        , launch_time_ref
        , launch_notes
        , _source_updated_at
        , substr(launch_code, 2) as success_code
        , regexp_replace(split_part(launch_failure_code, '/', 1), '[*?]', '', 'g') as first_failure_code
    from cte_stg__jsr__launch
    where left(launch_code, 1) in ('O', 'N', 'D')
)

, cte_outcome as (
    select
        launch_tag
        , launch_julian_date
        , launch_datetime_raw
        , launch_vehicle_type
        , launch_vehicle_variant
        , flight_id
        , launch_flight_name
        , launch_mission_name
        , launch_flight_code
        , launch_platform
        , site_code_raw
        , launch_pad
        , ascent_site_code
        , ascent_pad
        , insertion_apogee_km
        , insertion_apogee_flag
        , orbital_payload_t
        , launch_agency_code
        , launch_code
        , launch_failure_code
        , launch_service_code
        , launch_profile_code
        , launch_time_ref
        , launch_notes
        , _source_updated_at
        , first_failure_code
        , case
            when success_code in ('S', 'S100') then 'Success'
            when left(success_code, 1) = 'S' then 'Partial success'
            when left(success_code, 1) = 'F' then 'Failure'
            when left(success_code, 1) = 'E' then 'Pad explosion'
            when left(success_code, 1) = 'A' then 'Pad abort'
            when left(success_code, 1) = 'U' then 'Unknown'
        end as launch_outcome
        , case
            when success_code = 'S' then 1.0
            when success_code = 'F' then 0.0
            else try_cast(regexp_extract(success_code, '^[SF]([0-9]+)$', 1) as double) / 100
        end as launch_success_fraction
        , try_cast(regexp_extract(first_failure_code, '^S([0-9])', 1) as integer) as launch_failure_stage
        , try_cast(regexp_extract(first_failure_code, '^S[0-9][A-Z]([0-9])$', 1) as integer) as launch_failure_burn
        , regexp_replace(regexp_replace(first_failure_code, '^S[0-9]', 'Sn'), '[0-9]$', 'm') as failure_type_with_burn
        , regexp_replace(regexp_replace(first_failure_code, '^S[0-9]', 'Sn'), '[0-9]$', '') as failure_type_without_burn
    from cte_orbital
)

, cte_flight_number as ( -- the rocket has to leave the pad to use up a flight number
    select
        launch_tag
        , row_number() over (partition by launch_vehicle_type order by launch_julian_date, launch_tag) as launch_vehicle_flight_number
    from cte_outcome
    where launch_outcome not in ('Pad explosion', 'Pad abort')
)

, cte_final as (
    select
        o.launch_tag
        , {{ helper__parse_vague_date_columns('launch_datetime_raw', 'launch_datetime') }}
        , o.launch_vehicle_type
        , o.launch_vehicle_variant
        , coalesce(lv.launch_vehicle_brand, {{ helper__derive_lv_brand('o.launch_vehicle_type') }}) as launch_vehicle_brand
        , coalesce(vv.launch_vehicle_generic_name, vn.launch_vehicle_generic_name) as launch_vehicle_generic_name
        , coalesce(vv.launch_vehicle_family, vn.launch_vehicle_family) as launch_vehicle_family
        , coalesce(vv.launch_vehicle_length_m, vn.launch_vehicle_length_m) as launch_vehicle_length_m
        , coalesce(vv.launch_vehicle_diameter_m, vn.launch_vehicle_diameter_m) as launch_vehicle_diameter_m
        , try_cast(coalesce(vv.launch_vehicle_min_stage, vn.launch_vehicle_min_stage) as integer) as launch_vehicle_min_stage
        , try_cast(coalesce(vv.launch_vehicle_max_stage, vn.launch_vehicle_max_stage) as integer) as launch_vehicle_max_stage
        , cast(n.launch_vehicle_flight_number as integer) as launch_vehicle_flight_number
        , o.flight_id
        , o.launch_flight_name
        , o.launch_mission_name
        , o.launch_flight_code
        , o.launch_platform
        , rtrim(o.site_code_raw, '?') as site_code
        , cast(coalesce(o.site_code_raw like '%?', false) as integer) as flag_site_uncertain
        , o.launch_pad
        , o.ascent_site_code
        , o.ascent_pad
        , o.launch_agency_code
        , o.launch_code
        , left(o.launch_code, 1) as launch_category
        , o.launch_outcome
        , o.launch_success_fraction
        , o.launch_failure_code
        , coalesce(b.launch_failure_type, c.launch_failure_type) as launch_failure_type
        , coalesce(b.launch_failure_meaning, c.launch_failure_meaning) as launch_failure_meaning
        , o.launch_failure_stage
        , o.launch_failure_burn
        , cast(coalesce(o.launch_failure_code like '%?%', false) as integer) as flag_failure_cause_uncertain
        , o.insertion_apogee_km
        , o.insertion_apogee_flag
        , o.orbital_payload_t
        , o.launch_service_code
        , o.launch_profile_code
        , o.launch_time_ref
        , o.launch_notes
        , o._source_updated_at
        , {{ helper__audit_fields() }}
    from cte_outcome as o
    left join cte_flight_number as n
        on o.launch_tag = n.launch_tag
    left join cte_int__jsr__launch_vehicles as lv
        on o.launch_vehicle_type = lv.launch_vehicle_name
    left join cte_vehicle_by_variant as vv
        on o.launch_vehicle_type = vv.launch_vehicle_name
        and o.launch_vehicle_variant = vv.launch_vehicle_variant
    left join cte_vehicle_by_name as vn
        on o.launch_vehicle_type = vn.launch_vehicle_name
    left join cte_stg__jsr__gcat_launch_failure_codes as b
        on o.failure_type_with_burn = b.launch_failure_type
    left join cte_stg__jsr__gcat_launch_failure_codes as c
        on o.failure_type_without_burn = c.launch_failure_type
)

select * from cte_final
