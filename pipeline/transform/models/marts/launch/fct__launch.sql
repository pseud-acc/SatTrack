-- One row per orbital, near-orbital or deep space launch attempt since 1957 (GCAT launch list), with its outcome and, when it failed, why.
with cte_int__jsr__launch_attempts as (
    select
        launch_tag
        , launch_datetime
        , launch_datetime_start
        , launch_datetime_end
        , launch_datetime_precision
        , launch_vehicle_type
        , launch_vehicle_variant
        , launch_vehicle_brand
        , launch_vehicle_generic_name
        , launch_vehicle_family
        , launch_vehicle_length_m
        , launch_vehicle_diameter_m
        , launch_vehicle_min_stage
        , launch_vehicle_max_stage
        , launch_vehicle_flight_number
        , flight_id
        , launch_flight_name
        , launch_mission_name
        , launch_flight_code
        , launch_platform
        , site_code
        , flag_site_uncertain
        , launch_pad
        , ascent_site_code
        , ascent_pad
        , launch_agency_code
        , launch_code
        , launch_category
        , launch_outcome
        , launch_success_fraction
        , launch_failure_code
        , launch_failure_type
        , launch_failure_meaning
        , launch_failure_stage
        , launch_failure_burn
        , flag_failure_cause_uncertain
        , insertion_apogee_km
        , insertion_apogee_flag
        , orbital_payload_t
        , launch_service_code
        , launch_profile_code
        , launch_time_ref
        , launch_notes
        , _source_updated_at
    from {{ ref('int__jsr__launch_attempts') }}
)

, cte_final as (
    select
        cast(launch_tag as varchar) as launch_tag
        , cast(launch_datetime as timestamp) as launch_datetime
        , cast(launch_datetime_start as timestamp) as launch_datetime_start
        , cast(launch_datetime_end as timestamp) as launch_datetime_end
        , cast(launch_datetime_precision as varchar) as launch_datetime_precision
        , cast(launch_vehicle_type as varchar) as launch_vehicle_type
        , cast(launch_vehicle_variant as varchar) as launch_vehicle_variant
        , cast(launch_vehicle_brand as varchar) as launch_vehicle_brand
        , cast(launch_vehicle_generic_name as varchar) as launch_vehicle_generic_name
        , cast(launch_vehicle_family as varchar) as launch_vehicle_family
        , cast(launch_vehicle_length_m as double) as launch_vehicle_length_m
        , cast(launch_vehicle_diameter_m as double) as launch_vehicle_diameter_m
        , cast(launch_vehicle_min_stage as integer) as launch_vehicle_min_stage
        , cast(launch_vehicle_max_stage as integer) as launch_vehicle_max_stage
        , cast(launch_vehicle_flight_number as integer) as launch_vehicle_flight_number
        , cast(flight_id as varchar) as flight_id
        , cast(launch_flight_name as varchar) as launch_flight_name
        , cast(launch_mission_name as varchar) as launch_mission_name
        , cast(launch_flight_code as varchar) as launch_flight_code
        , cast(launch_platform as varchar) as launch_platform
        , cast(site_code as varchar) as site_code
        , cast(flag_site_uncertain as integer) as flag_site_uncertain
        , cast(launch_pad as varchar) as launch_pad
        , cast(ascent_site_code as varchar) as ascent_site_code
        , cast(ascent_pad as varchar) as ascent_pad
        , cast(launch_agency_code as varchar) as launch_agency_code
        , cast(launch_code as varchar) as launch_code
        , cast(launch_category as varchar) as launch_category
        , cast(launch_outcome as varchar) as launch_outcome
        , cast(launch_success_fraction as double) as launch_success_fraction
        , cast(launch_failure_code as varchar) as launch_failure_code
        , cast(launch_failure_type as varchar) as launch_failure_type
        , cast(launch_failure_meaning as varchar) as launch_failure_meaning
        , cast(launch_failure_stage as integer) as launch_failure_stage
        , cast(launch_failure_burn as integer) as launch_failure_burn
        , cast(flag_failure_cause_uncertain as integer) as flag_failure_cause_uncertain
        , cast(insertion_apogee_km as double) as insertion_apogee_km
        , cast(insertion_apogee_flag as varchar) as insertion_apogee_flag
        , cast(orbital_payload_t as double) as orbital_payload_t
        , cast(launch_service_code as varchar) as launch_service_code
        , cast(launch_profile_code as varchar) as launch_profile_code
        , cast(launch_time_ref as varchar) as launch_time_ref
        , cast(launch_notes as varchar) as launch_notes
        , cast(_source_updated_at as timestamp) as _source_updated_at
        , {{ helper__audit_fields() }}
    from cte_int__jsr__launch_attempts
)

select * from cte_final
