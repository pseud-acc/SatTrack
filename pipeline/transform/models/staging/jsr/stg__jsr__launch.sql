-- 1:1 with raw_jsr.launch (every launch GCAT lists, orbital or not): rename + cast only (vague dates kept as text).
with cte_final as (
    select
        {{ helper__clean_gcat_text('Launch_Tag') }} as launch_tag
        , {{ helper__cast_gcat_value('Launch_JD', 'double') }} as launch_julian_date
        , {{ helper__clean_gcat_text('Launch_Date') }} as launch_datetime_raw
        , {{ helper__clean_gcat_text('LV_Type') }} as launch_vehicle_type
        , {{ helper__clean_gcat_text('Variant') }} as launch_vehicle_variant
        , {{ helper__clean_gcat_text('Fairing') }} as fairing_type
        , {{ helper__clean_gcat_text('Flight_ID') }} as flight_id
        , {{ helper__clean_gcat_text('Flight') }} as launch_flight_name
        , {{ helper__clean_gcat_text('Mission') }} as launch_mission_name
        , {{ helper__clean_gcat_text('FlightCode') }} as launch_flight_code
        , {{ helper__clean_gcat_text('Platform') }} as launch_platform
        , {{ helper__clean_gcat_text('Launch_Site') }} as site_code_raw
        , {{ helper__clean_gcat_text('Launch_Pad') }} as launch_pad
        , {{ helper__clean_gcat_text('Ascent_Site') }} as ascent_site_code
        , {{ helper__clean_gcat_text('Ascent_Pad') }} as ascent_pad
        , {{ helper__cast_gcat_value('Perigee', 'double') }} as insertion_perigee_km
        , {{ helper__cast_gcat_value('Apogee', 'double') }} as insertion_apogee_km
        , {{ helper__clean_gcat_text('Apoflag') }} as insertion_apogee_flag
        , {{ helper__cast_gcat_value('Inc', 'double') }} as insertion_inclination_deg
        , {{ helper__cast_gcat_value('Azimuth', 'double') }} as launch_azimuth_deg
        , {{ helper__cast_gcat_value('Range', 'double') }} as launch_range_km
        , {{ helper__clean_gcat_text('RangeFlag') }} as launch_range_flag
        , {{ helper__clean_gcat_text('Dest') }} as launch_destination
        , {{ helper__cast_gcat_value('OrbMass', 'double') }} as orbital_mass_t
        , {{ helper__cast_gcat_value('OrbPay', 'double') }} as orbital_payload_t
        , {{ helper__clean_gcat_text('Agency') }} as launch_agency_code
        , {{ helper__clean_gcat_text('LaunchCode') }} as launch_code
        , {{ helper__clean_gcat_text('FailCode') }} as launch_failure_code
        , {{ helper__clean_gcat_text('Group') }} as launch_service_code
        , {{ helper__clean_gcat_text('Category') }} as launch_profile_code
        , {{ helper__clean_gcat_text('LTCite') }} as launch_time_ref
        , {{ helper__clean_gcat_text('Cite') }} as launch_extra_ref
        , {{ helper__clean_gcat_text('Notes') }} as launch_notes
        , cast(_loaded_at as timestamp) as _loaded_at
        , cast(_source_updated_at as timestamp) as _source_updated_at
        , cast(_source_row_number as integer) as _source_row_number
        , _run_id
    from {{ source('jsr', 'launch') }}
)

select * from cte_final
