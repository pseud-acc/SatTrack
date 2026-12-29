-- One row per AMSAT status listing (a satellite and mode) with its reports of the last 30 days (D-126): counts and times
-- only, nothing about an operator. CC BY 4.0, credited "Satellite status data: AMSAT, https://status.amsat.org".
with cte_int__amsat__radio_listing as (
    select
        amsat_listing_name
        , amsat_listing_display_name
        , satcat_id
        , amsat_website
        , heard_report_count
        , telemetry_report_count
        , crew_active_report_count
        , not_heard_report_count
        , latest_heard_time
        , latest_telemetry_time
        , latest_crew_active_time
        , latest_not_heard_time
        , latest_signal_time
        , _loaded_at
    from {{ ref('int__amsat__radio_listing') }}
)

, cte_final as (
    select
        cast(amsat_listing_name as varchar) as amsat_listing_name
        , cast(amsat_listing_display_name as varchar) as amsat_listing_display_name
        , cast(satcat_id as integer) as satcat_id
        , cast(amsat_website as varchar) as amsat_website
        , cast(heard_report_count as integer) as heard_report_count
        , cast(telemetry_report_count as integer) as telemetry_report_count
        , cast(crew_active_report_count as integer) as crew_active_report_count
        , cast(not_heard_report_count as integer) as not_heard_report_count
        , cast(latest_heard_time as timestamp) as latest_heard_time
        , cast(latest_telemetry_time as timestamp) as latest_telemetry_time
        , cast(latest_crew_active_time as timestamp) as latest_crew_active_time
        , cast(latest_not_heard_time as timestamp) as latest_not_heard_time
        , cast(latest_signal_time as timestamp) as latest_signal_time
        , cast(_loaded_at as timestamp) as _loaded_at
        , {{ helper__audit_fields() }}
    from cte_int__amsat__radio_listing
)

select * from cte_final
