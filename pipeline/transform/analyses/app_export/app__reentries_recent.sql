-- App export: the reentries_recent dataset (docs/app-data-contract.md; decisions D-010 and D-064, roadmap 7.5b).
-- One record per object of GCAT's standard catalogue (the Space-Track catalogue) that came down to Earth on its own
-- (not attached to or inside another object) in the 12 months before GCAT's last update: when, how (GCAT's status
-- code, its name and GCAT's own interpretation of it; landings are flag_landed = 1), where if GCAT says, how long
-- after launch, and GCAT's programme (e.g. Starlink; for a stage or debris, its parent payload's).
-- Keyed by jcat, because an object can come down before Space-Track numbers it (satcat_id is then null).
-- "The last 12 months" is counted back from GCAT's own update time, so the same data always gives the same file.
-- An object whose descent date GCAT gives too vaguely to place (or that the pipeline cannot read) is left out.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/reentries_recent.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; no Space-Track field.
with cte_fct__satellite_reentry as (
    select
        jcat
        , satcat_id
        , flag_standard_catalogue
        , cospar_id
        , gcat_name
        , sat_type_class
        , gcat_launch_date
        , gcat_launch_date_precision
        , reentry_status_code
        , flag_reentry_status_uncertain
        , descent_date
        , descent_date_precision
        , days_from_launch_to_descent
        , descent_location
        , descent_longitude
        , descent_latitude
        , flag_descent_location_uncertain
        , current_owner_state_code
        , satellite_program
        , satellite_program_family
        , gcat_updated_at
    from {{ ref('fct__satellite_reentry') }}
)

, cte_dim__reentry_status as (
    select
        reentry_status_code
        , reentry_status_name
        , reentry_status_interpretation
        , flag_attached
        , flag_landed
    from {{ ref('dim__reentry_status') }}
)

, cte_gcat_as_of as (
    select
        max(gcat_updated_at) as gcat_updated_at
    from cte_fct__satellite_reentry
)

, cte_recent as (
    select
        f.jcat
        , f.satcat_id
        , f.cospar_id
        , f.gcat_name
        , f.sat_type_class
        , f.gcat_launch_date
        , f.gcat_launch_date_precision
        , f.reentry_status_code
        , d.reentry_status_name
        , d.reentry_status_interpretation
        , d.flag_landed
        , f.flag_reentry_status_uncertain
        , f.descent_date
        , f.descent_date_precision
        , f.days_from_launch_to_descent
        , f.descent_location
        , f.descent_longitude
        , f.descent_latitude
        , f.flag_descent_location_uncertain
        , f.current_owner_state_code
        , f.satellite_program
        , f.satellite_program_family
    from cte_fct__satellite_reentry as f
    inner join cte_dim__reentry_status as d
        on f.reentry_status_code = d.reentry_status_code
    cross join cte_gcat_as_of as a
    where f.flag_standard_catalogue = 1
        and d.flag_attached = 0
        and f.descent_date >= a.gcat_updated_at - interval 12 month
)

, cte_final as (
    select
        cast(jcat as varchar) as jcat
        , cast(satcat_id as integer) as satcat_id
        , cast(cospar_id as varchar) as cospar_id
        , cast(gcat_name as varchar) as gcat_name
        , cast(sat_type_class as varchar) as sat_type_class
        , strftime(gcat_launch_date, '%Y-%m-%d') as gcat_launch_date
        , cast(gcat_launch_date_precision as varchar) as gcat_launch_date_precision
        , cast(reentry_status_code as varchar) as reentry_status_code
        , cast(reentry_status_name as varchar) as reentry_status_name
        , cast(reentry_status_interpretation as varchar) as reentry_status_interpretation
        , cast(flag_landed as integer) as flag_landed
        , cast(flag_reentry_status_uncertain as integer) as flag_reentry_status_uncertain
        , strftime(descent_date, '%Y-%m-%dT%H:%M:%S') as descent_date
        , cast(descent_date_precision as varchar) as descent_date_precision
        , cast(days_from_launch_to_descent as integer) as days_from_launch_to_descent
        , cast(descent_location as varchar) as descent_location
        , cast(descent_longitude as double) as descent_longitude
        , cast(descent_latitude as double) as descent_latitude
        , cast(flag_descent_location_uncertain as integer) as flag_descent_location_uncertain
        , cast(current_owner_state_code as varchar) as current_owner_state_code
        , cast(satellite_program as varchar) as satellite_program
        , cast(satellite_program_family as varchar) as satellite_program_family
    from cte_recent
)

select * from cte_final
order by jcat
