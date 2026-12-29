-- App export: the amateur_reports dataset (docs/app-data-contract.md; decision D-126).
-- One record per AMSAT status listing of a satellite SatTrack tracks, keyed by AMSAT's listing name: report counts over 30
-- days and the latest time of each kind. No callsign, grid square or anything else about an operator. fetched_at is when
-- SatTrack fetched the reports: the app hides them when too old. Times are UTC.
with cte_fct__radio_report as (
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
    from {{ ref('fct__radio_report') }}
)

, cte_fct__satellite_master as (
    select satcat_id
    from {{ ref('fct__satellite_master') }}
)

, cte_on_tracked_satellites as ( -- only satellites SatTrack tracks
    select
        rad.amsat_listing_name
        , rad.amsat_listing_display_name
        , rad.satcat_id
        , rad.amsat_website
        , rad.heard_report_count
        , rad.telemetry_report_count
        , rad.crew_active_report_count
        , rad.not_heard_report_count
        , rad.latest_heard_time
        , rad.latest_telemetry_time
        , rad.latest_crew_active_time
        , rad.latest_not_heard_time
        , rad.latest_signal_time
        , rad._loaded_at
    from cte_fct__radio_report as rad
    inner join cte_fct__satellite_master as mas
        on mas.satcat_id = rad.satcat_id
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
        , strftime(latest_heard_time, '%Y-%m-%dT%H:%M:%S') as latest_heard_time
        , strftime(latest_telemetry_time, '%Y-%m-%dT%H:%M:%S') as latest_telemetry_time
        , strftime(latest_crew_active_time, '%Y-%m-%dT%H:%M:%S') as latest_crew_active_time
        , strftime(latest_not_heard_time, '%Y-%m-%dT%H:%M:%S') as latest_not_heard_time
        , strftime(latest_signal_time, '%Y-%m-%dT%H:%M:%S') as latest_signal_time
        , strftime(_loaded_at, '%Y-%m-%dT%H:%M:%S') as fetched_at
    from cte_on_tracked_satellites
)

select * from cte_final
order by amsat_listing_name
