-- One row per AMSAT status listing (a satellite and mode, e.g. "ISS [FM]"), with its reports of the last 30 days pivoted
-- by report value (D-126). A listing without reports has zero counts and no times.
--   * latest_signal_time: the latest report of any signal (Heard, Telemetry Only or Crew Active).
with cte_stg__amsat__catalog as (
    select
        amsat_listing_name
        , amsat_listing_display_name
        , amsat_website
        , amsat_satcat_id
        , _loaded_at
    from {{ ref('stg__amsat__catalog') }}
)

, cte_stg__amsat__report_summary as (
    select
        amsat_listing_name
        , amsat_report_value
        , amsat_report_count
        , amsat_latest_observation_time
    from {{ ref('stg__amsat__report_summary') }}
)

, cte_listing_reports as ( -- each listing's reports, one column per report value
    select
        amsat_listing_name
        , sum(case when amsat_report_value = 'Heard' then amsat_report_count else 0 end) as heard_report_count
        , sum(case when amsat_report_value = 'Telemetry Only' then amsat_report_count else 0 end) as telemetry_report_count
        , sum(case when amsat_report_value = 'Crew Active' then amsat_report_count else 0 end) as crew_active_report_count
        , sum(case when amsat_report_value = 'Not Heard' then amsat_report_count else 0 end) as not_heard_report_count
        , max(case when amsat_report_value = 'Heard' then amsat_latest_observation_time end) as latest_heard_time
        , max(case when amsat_report_value = 'Telemetry Only' then amsat_latest_observation_time end) as latest_telemetry_time
        , max(case when amsat_report_value = 'Crew Active' then amsat_latest_observation_time end) as latest_crew_active_time
        , max(case when amsat_report_value = 'Not Heard' then amsat_latest_observation_time end) as latest_not_heard_time
    from cte_stg__amsat__report_summary
    group by amsat_listing_name
)

, cte_final as (
    select
        cat.amsat_listing_name
        , cat.amsat_listing_display_name
        , cat.amsat_satcat_id as satcat_id
        , cat.amsat_website
        , cast(coalesce(rep.heard_report_count, 0) as integer) as heard_report_count
        , cast(coalesce(rep.telemetry_report_count, 0) as integer) as telemetry_report_count
        , cast(coalesce(rep.crew_active_report_count, 0) as integer) as crew_active_report_count
        , cast(coalesce(rep.not_heard_report_count, 0) as integer) as not_heard_report_count
        , rep.latest_heard_time
        , rep.latest_telemetry_time
        , rep.latest_crew_active_time
        , rep.latest_not_heard_time
        , greatest(rep.latest_heard_time, rep.latest_telemetry_time, rep.latest_crew_active_time) as latest_signal_time
        , cat._loaded_at
        , {{ helper__audit_fields() }}
    from cte_stg__amsat__catalog as cat
    left join cte_listing_reports as rep
        on rep.amsat_listing_name = cat.amsat_listing_name
)

select * from cte_final
