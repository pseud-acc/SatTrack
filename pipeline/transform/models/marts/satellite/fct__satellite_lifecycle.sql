-- One row per object of GCAT's standard catalogue (the objects of the US SATCAT), from launch to its end, from GCAT
-- alone: the satellite lifecycle fact (D-086). Every catalogued object is here once, whatever its end: in orbit, lost,
-- came down to Earth, or ended another way (orbit_end_kind). Keyed by jcat; satcat_id is null for objects GCAT has
-- not numbered. The lifecycle rules (orbit_end_kind, flag_earth_orbit, the month bands, the current operator group)
-- are in int__jsr__satellite_lifecycle; this mart adds the names (operator, State, programme display name) and casts.
-- The programme display name is the one column not from GCAT: it is CelesTrak's constellation name by a majority rule
-- (int__xsrc__satellite_program_display_name, D-086 decisions 1 and 10), so a dataset that shows it credits CelesTrak.
-- lifecycle_satellite_system_name carries a satellite system (D-047) back through time by GCAT programme family
-- (int__xsrc__satellite_program_family_system), payloads only, so retired and re-entered GPS satellites count too.
-- Only payloads whose GCAT orbit category (OpOrbit) is an Earth orbit take the system (operational_orbit_class not
-- null, helper__classify_gcat_orbit_class), so a family's deep-space namesake stays out: GCAT's "Galileo" family also
-- holds the 1989 Galileo Jupiter probe (S20298, OpOrbit EEO, Earth escape), which is not part of the Galileo system.
-- parent_jcat and parent_gcat_name: the object GCAT says it was attached to at the start of its phase (satcat Parent),
-- by its GCAT satcat name (int__jsr__satellite_parent_name, the rule fct__satellite_parent also uses), so a debris
-- piece names what it broke off (owner, 25 Dec 2026: Full history carries them).
-- Unmatched joins keep null names: no State name when GCAT gives no State or its orgs table lacks the code.
with cte_int__jsr__satellite_lifecycle as (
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
        , owner_state_code
        , current_owner_code
        , current_operator_group_name
        , current_owner_state_code
        , mass_kg
        , flag_mass_estimated
        , satellite_program
        , purpose_group
        , satellite_program_family
        , mission_details_source
        , ownership_class_labels
        , orbit_regime
        , operational_orbit_class
        , gcat_updated_at
    from {{ ref('int__jsr__satellite_lifecycle') }}
)

, cte_int__jsr__satellite_parent_name as (
    select
        jcat
        , parent_jcat
        , parent_gcat_name
    from {{ ref('int__jsr__satellite_parent_name') }}
)

, cte_int__jsr__org_satellite_org_lists as (
    select
        jcat
        , operator_name
        , operator_group_name
    from {{ ref('int__jsr__org_satellite_org_lists') }}
)

, cte_int__xsrc__geo_state_name as (
    select
        state_code
        , state_name
        , flag_state_is_org
    from {{ ref('int__xsrc__geo_state_name') }}
)

, cte_int__xsrc__satellite_program_display_name as (
    select
        satellite_program
        , satellite_program_display_name
        , satellite_program_display_name_source
    from {{ ref('int__xsrc__satellite_program_display_name') }}
)

, cte_int__xsrc__satellite_program_family_system as (
    select
        satellite_program_family
        , satellite_system_name
    from {{ ref('int__xsrc__satellite_program_family_system') }}
)

, cte_lifecycle_with_names as ( -- joins only
    select
        lc.jcat
        , lc.satcat_id
        , lc.cospar_id
        , lc.gcat_name
        , lc.sat_type
        , lc.sat_type_class
        , lc.gcat_launch_date
        , lc.gcat_launch_date_start
        , lc.gcat_launch_date_end
        , lc.gcat_launch_date_precision
        , lc.gcat_launch_date_month_band
        , lc.first_separation_date
        , lc.first_separation_date_precision
        , par.parent_jcat
        , par.parent_gcat_name
        , lc.flag_still_operating
        , lc.end_operation_date
        , lc.end_operation_date_start
        , lc.end_operation_date_end
        , lc.end_operation_date_precision
        , lc.end_operation_date_month_band
        , lc.flag_still_transmitting
        , lc.end_transmission_date
        , lc.end_transmission_date_start
        , lc.end_transmission_date_end
        , lc.end_transmission_date_precision
        , lc.end_transmission_date_month_band
        , lc.operational_status
        , lc.flag_gcat_in_orbit
        , lc.descent_date
        , lc.descent_date_start
        , lc.descent_date_end
        , lc.descent_date_precision
        , lc.descent_date_month_band
        , lc.orbit_end_kind
        , lc.flag_earth_orbit
        , lc.reentry_status_code
        , lc.current_status
        , lc.owner_code
        , org.operator_name
        , org.operator_group_name
        , lc.owner_state_code
        , own_st.state_name as owner_state_name
        , own_st.flag_state_is_org as flag_owner_state_is_org
        , lc.current_owner_code
        , lc.current_operator_group_name
        , lc.current_owner_state_code
        , cur_st.state_name as current_owner_state_name
        , cur_st.flag_state_is_org as flag_current_owner_state_is_org
        , lc.mass_kg
        , lc.flag_mass_estimated
        , lc.satellite_program
        , lc.purpose_group
        , lc.satellite_program_family
        , prg.satellite_program_display_name
        , prg.satellite_program_display_name_source
        , lc.mission_details_source
        , fam.satellite_system_name as lifecycle_satellite_system_name
        , lc.ownership_class_labels
        , lc.orbit_regime
        , lc.operational_orbit_class
        , lc.gcat_updated_at
    from cte_int__jsr__satellite_lifecycle as lc
    left join cte_int__jsr__org_satellite_org_lists as org
        on org.jcat = lc.jcat
    left join cte_int__jsr__satellite_parent_name as par
        on par.jcat = lc.jcat
    left join cte_int__xsrc__geo_state_name as own_st
        on own_st.state_code = lc.owner_state_code
    left join cte_int__xsrc__geo_state_name as cur_st
        on cur_st.state_code = lc.current_owner_state_code
    left join cte_int__xsrc__satellite_program_display_name as prg
        on prg.satellite_program = lc.satellite_program
    left join cte_int__xsrc__satellite_program_family_system as fam
        on fam.satellite_program_family = lc.satellite_program_family
        and lc.sat_type_class = 'P'
        and lc.operational_orbit_class is not null
)

, cte_final as (
    select
        cast(jcat as varchar) as jcat
        , cast(satcat_id as integer) as satcat_id
        , cast(cospar_id as varchar) as cospar_id
        , cast(gcat_name as varchar) as gcat_name
        , cast(sat_type as varchar) as sat_type
        , cast(sat_type_class as varchar) as sat_type_class
        , cast(gcat_launch_date as timestamp) as gcat_launch_date
        , cast(gcat_launch_date_start as timestamp) as gcat_launch_date_start
        , cast(gcat_launch_date_end as timestamp) as gcat_launch_date_end
        , cast(gcat_launch_date_precision as varchar) as gcat_launch_date_precision
        , cast(gcat_launch_date_month_band as varchar) as gcat_launch_date_month_band
        , cast(first_separation_date as timestamp) as first_separation_date
        , cast(first_separation_date_precision as varchar) as first_separation_date_precision
        , cast(parent_jcat as varchar) as parent_jcat
        , cast(parent_gcat_name as varchar) as parent_gcat_name
        , cast(flag_still_operating as integer) as flag_still_operating
        , cast(end_operation_date as timestamp) as end_operation_date
        , cast(end_operation_date_start as timestamp) as end_operation_date_start
        , cast(end_operation_date_end as timestamp) as end_operation_date_end
        , cast(end_operation_date_precision as varchar) as end_operation_date_precision
        , cast(end_operation_date_month_band as varchar) as end_operation_date_month_band
        , cast(flag_still_transmitting as integer) as flag_still_transmitting
        , cast(end_transmission_date as timestamp) as end_transmission_date
        , cast(end_transmission_date_start as timestamp) as end_transmission_date_start
        , cast(end_transmission_date_end as timestamp) as end_transmission_date_end
        , cast(end_transmission_date_precision as varchar) as end_transmission_date_precision
        , cast(end_transmission_date_month_band as varchar) as end_transmission_date_month_band
        , cast(operational_status as varchar) as operational_status
        , cast(flag_gcat_in_orbit as integer) as flag_gcat_in_orbit
        , cast(descent_date as timestamp) as descent_date
        , cast(descent_date_start as timestamp) as descent_date_start
        , cast(descent_date_end as timestamp) as descent_date_end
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
        , cast(gcat_updated_at as timestamp) as gcat_updated_at
        , {{ helper__audit_fields() }}
    from cte_lifecycle_with_names
)

select * from cte_final
