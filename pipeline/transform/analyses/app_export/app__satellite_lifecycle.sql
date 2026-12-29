-- App export: the satellite_lifecycle dataset, "Full history" (docs/app-data-contract.md; decisions D-010 and D-086).
-- Everything catalogued since 1957: one record per object of GCAT's standard catalogue (the objects of the US SATCAT),
-- in orbit or not, from fct__satellite_lifecycle, one record per mart row (the export checks the count against the
-- mart). Every column of the mart but its audit fields, under the mart's own names, so each record carries its own
-- dates with their precision and month band, its GCAT parent (what it was attached to or broke off), how its time in orbit ended, its owner at launch and its current owner
-- (each with GCAT's State), mass, programme and orbit category: no lookup table to join.
-- Keyed by jcat, because GCAT has not numbered some objects (satcat_id is then null). jcat is the first field of each
-- record: the app counts records in the served file by it without parsing them (app/core/data_reload.py).
-- Dates as GCAT gives them, cast to text: launch dates to the day (GCAT's launch dates carry no time), every other
-- date to the second; *_precision says how much of it GCAT knows and *_month_band whether a monthly count may use it.
-- Owners: owner_* and operator_* are GCAT's owner at launch (satcat Owner, State); current_owner_* and
-- current_operator_group_name are GCAT's current owner, or the owner when it came down (currentcat Owner, State).
-- Not Space-Track's country code: the mart carries no Space-Track field.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/satellite_lifecycle.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; programme display names and
-- satellite systems: CelesTrak's constellation and system groups (credited); no Space-Track field, so no caution.
with cte_fct__satellite_lifecycle as (
    select
        jcat
        , satcat_id
        , cospar_id
        , gcat_name
        , sat_type
        , sat_type_class
        , gcat_launch_date
        , gcat_launch_date_start
        , gcat_launch_date_end
        , gcat_launch_date_precision
        , gcat_launch_date_month_band
        , first_separation_date
        , first_separation_date_precision
        , parent_jcat
        , parent_gcat_name
        , flag_still_operating
        , end_operation_date
        , end_operation_date_start
        , end_operation_date_end
        , end_operation_date_precision
        , end_operation_date_month_band
        , flag_still_transmitting
        , end_transmission_date
        , end_transmission_date_start
        , end_transmission_date_end
        , end_transmission_date_precision
        , end_transmission_date_month_band
        , operational_status
        , flag_gcat_in_orbit
        , descent_date
        , descent_date_start
        , descent_date_end
        , descent_date_precision
        , descent_date_month_band
        , orbit_end_kind
        , flag_earth_orbit
        , reentry_status_code
        , current_status
        , owner_code
        , operator_name
        , operator_group_name
        , owner_state_code
        , owner_state_name
        , flag_owner_state_is_org
        , current_owner_code
        , current_operator_group_name
        , current_owner_state_code
        , current_owner_state_name
        , flag_current_owner_state_is_org
        , mass_kg
        , flag_mass_estimated
        , satellite_program
        , purpose_group
        , satellite_program_family
        , satellite_program_display_name
        , satellite_program_display_name_source
        , mission_details_source
        , lifecycle_satellite_system_name
        , ownership_class_labels
        , orbit_regime
        , operational_orbit_class
        , gcat_updated_at
    from {{ ref('fct__satellite_lifecycle') }}
)

, cte_final as (
    select
        cast(jcat as varchar) as jcat
        , cast(satcat_id as integer) as satcat_id
        , cast(cospar_id as varchar) as cospar_id
        , cast(gcat_name as varchar) as gcat_name
        , cast(sat_type as varchar) as sat_type
        , cast(sat_type_class as varchar) as sat_type_class
        , strftime(gcat_launch_date, '%Y-%m-%d') as gcat_launch_date
        , strftime(gcat_launch_date_start, '%Y-%m-%d') as gcat_launch_date_start
        , strftime(gcat_launch_date_end, '%Y-%m-%d') as gcat_launch_date_end
        , cast(gcat_launch_date_precision as varchar) as gcat_launch_date_precision
        , cast(gcat_launch_date_month_band as varchar) as gcat_launch_date_month_band
        , strftime(first_separation_date, '%Y-%m-%dT%H:%M:%S') as first_separation_date
        , cast(first_separation_date_precision as varchar) as first_separation_date_precision
        , cast(parent_jcat as varchar) as parent_jcat
        , cast(parent_gcat_name as varchar) as parent_gcat_name
        , cast(flag_still_operating as integer) as flag_still_operating
        , strftime(end_operation_date, '%Y-%m-%dT%H:%M:%S') as end_operation_date
        , strftime(end_operation_date_start, '%Y-%m-%dT%H:%M:%S') as end_operation_date_start
        , strftime(end_operation_date_end, '%Y-%m-%dT%H:%M:%S') as end_operation_date_end
        , cast(end_operation_date_precision as varchar) as end_operation_date_precision
        , cast(end_operation_date_month_band as varchar) as end_operation_date_month_band
        , cast(flag_still_transmitting as integer) as flag_still_transmitting
        , strftime(end_transmission_date, '%Y-%m-%dT%H:%M:%S') as end_transmission_date
        , strftime(end_transmission_date_start, '%Y-%m-%dT%H:%M:%S') as end_transmission_date_start
        , strftime(end_transmission_date_end, '%Y-%m-%dT%H:%M:%S') as end_transmission_date_end
        , cast(end_transmission_date_precision as varchar) as end_transmission_date_precision
        , cast(end_transmission_date_month_band as varchar) as end_transmission_date_month_band
        , cast(operational_status as varchar) as operational_status
        , cast(flag_gcat_in_orbit as integer) as flag_gcat_in_orbit
        , strftime(descent_date, '%Y-%m-%dT%H:%M:%S') as descent_date
        , strftime(descent_date_start, '%Y-%m-%dT%H:%M:%S') as descent_date_start
        , strftime(descent_date_end, '%Y-%m-%dT%H:%M:%S') as descent_date_end
        , cast(descent_date_precision as varchar) as descent_date_precision
        , cast(descent_date_month_band as varchar) as descent_date_month_band
        , cast(orbit_end_kind as varchar) as orbit_end_kind
        , cast(flag_earth_orbit as integer) as flag_earth_orbit
        , cast(reentry_status_code as varchar) as reentry_status_code
        , cast(current_status as varchar) as current_status
        , cast(owner_code as varchar) as owner_code
        , cast(operator_name as varchar) as operator_name
        , cast(operator_group_name as varchar) as operator_group_name
        , cast(owner_state_code as varchar) as owner_state_code
        , cast(owner_state_name as varchar) as owner_state_name
        , cast(flag_owner_state_is_org as integer) as flag_owner_state_is_org
        , cast(current_owner_code as varchar) as current_owner_code
        , cast(current_operator_group_name as varchar) as current_operator_group_name
        , cast(current_owner_state_code as varchar) as current_owner_state_code
        , cast(current_owner_state_name as varchar) as current_owner_state_name
        , cast(flag_current_owner_state_is_org as integer) as flag_current_owner_state_is_org
        , cast(mass_kg as double) as mass_kg
        , cast(flag_mass_estimated as integer) as flag_mass_estimated
        , cast(satellite_program as varchar) as satellite_program
        , cast(purpose_group as varchar) as purpose_group
        , cast(satellite_program_family as varchar) as satellite_program_family
        , cast(satellite_program_display_name as varchar) as satellite_program_display_name
        , cast(satellite_program_display_name_source as varchar) as satellite_program_display_name_source
        , cast(mission_details_source as varchar) as mission_details_source
        , cast(lifecycle_satellite_system_name as varchar) as lifecycle_satellite_system_name
        , cast(ownership_class_labels as varchar[]) as ownership_class_labels
        , cast(orbit_regime as varchar) as orbit_regime
        , cast(operational_orbit_class as varchar) as operational_orbit_class
        , strftime(gcat_updated_at, '%Y-%m-%dT%H:%M:%S') as gcat_updated_at
    from cte_fct__satellite_lifecycle
)

select * from cte_final
order by jcat
