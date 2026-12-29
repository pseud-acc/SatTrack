-- One row per object of GCAT's standard catalogue (jcat like 'S%', "in one-to-one correspondence with the US SATCAT
-- catalog numbers"), from launch to its end, from GCAT alone (D-086). The lifecycle rules live here; the mart
-- fct__satellite_lifecycle adds names and casts.
--   * Base: GCAT's Current Catalog (int__jsr__satellite_current), so every catalogued object is counted once whatever
--     its end, and a repeated JCAT keeps its first row (D-060).
--   * orbit_end_kind (D-086 decision 11), in this order: came_down_to_earth when the object is in
--     int__jsr__satellite_reentry; lost when GCAT's wording is "Lost" (whatever DDate says); in_orbit when DDate is
--     blank (GCAT curcols.html: "If blank, the object is still in orbit"); else other_end.
--   * flag_earth_orbit (D-086 decision 9 and 11): 1 only for in_orbit objects whose wording is "In Earth orbit", or
--     "Docked with <object>" / "Attached to <object>" when that host object (one step, any GCAT catalogue) is itself
--     "In Earth orbit" with no DDate. assert__int__jsr__satellite_lifecycle__in_orbit_wording_known warns on any other
--     wording, so a new one is seen at the next run and never counted as Earth orbit.
--   * <date>_month_band (D-086 decision 2): month_known when GCAT gives the month (precision month or finer, with or
--     without '?'), month_not_known when it gives only a quarter, year or decade, no_date when there is no date.
--   * first_separation_date: GCAT's SDate as parsed in int__jsr__satellite_current. For debris and components it is the
--     break-up or release that made the object (e.g. 2007 Jan 11 for the Fengyun 1C test), so counts by year can date
--     a piece from when it existed, not from its parent's launch.
--   * current_operator_group_name: the operator group (D-061) of the first organisation of GCAT currentcat `Owner`,
--     as int__jsr__org_satellite_org_lists does for the owner at launch.
with cte_int__jsr__satellite_current as (
    select
        jcat
        , satcat_ref
        , cospar_id
        , sat_type
        , gcat_name
        , gcat_launch_date
        , gcat_launch_date_start
        , gcat_launch_date_end
        , gcat_launch_date_precision
        , first_separation_date
        , first_separation_date_precision
        , current_owner_code
        , current_owner_state_code
        , current_status
        , descent_date
        , descent_date_start
        , descent_date_end
        , descent_date_precision
        , flag_gcat_in_orbit
        , _source_updated_at
    from {{ ref('int__jsr__satellite_current') }}
)

, cte_int__jsr__satellite_catalogue as (
    select
        jcat
        , owner_code
        , owner_state_code
        , mass_kg
        , flag_mass_estimated
        , orbit_type_raw
        , orbit_regime
    from {{ ref('int__jsr__satellite_catalogue') }}
)

, cte_int__jsr__satellite_status as (
    select
        jcat
        , flag_still_operating
        , end_operation_date
        , end_operation_date_start
        , end_operation_date_end
        , end_operation_date_precision
        , flag_still_transmitting
        , end_transmission_date
        , end_transmission_date_start
        , end_transmission_date_end
        , end_transmission_date_precision
        , operational_status
        , satellite_program
        , purpose_group
        , satellite_program_family
        , mission_details_source
        , ownership_class_labels
    from {{ ref('int__jsr__satellite_status') }}
)

, cte_int__jsr__satellite_reentry as (
    select
        jcat
        , reentry_status_code
    from {{ ref('int__jsr__satellite_reentry') }}
)

, cte_int__xsrc__org_operator_group as (
    select
        org_code
        , operator_group_name
    from {{ ref('int__xsrc__org_operator_group') }}
)

, cte_earth_orbit_hosts as ( -- objects of any GCAT catalogue that are in Earth orbit now: hosts for docked/attached
    select
        jcat
    from cte_int__jsr__satellite_current
    where flag_gcat_in_orbit = 1
        and current_status = 'In Earth orbit'
)

, cte_standard_catalogue as ( -- GCAT's S catalogue, with the host named by a "Docked with" / "Attached to" wording
    select
        jcat
        , satcat_ref
        , cospar_id
        , sat_type
        , gcat_name
        , gcat_launch_date
        , gcat_launch_date_start
        , gcat_launch_date_end
        , gcat_launch_date_precision
        , first_separation_date
        , first_separation_date_precision
        , current_owner_code
        , current_owner_state_code
        , current_status
        , descent_date
        , descent_date_start
        , descent_date_end
        , descent_date_precision
        , flag_gcat_in_orbit
        , _source_updated_at
        , nullif(regexp_extract(current_status, '^(Docked with|Attached to) ([A-Z]+[0-9]+)', 2), '') as host_jcat
    from cte_int__jsr__satellite_current
    where jcat like 'S%'
)

, cte_orbit_end_kind as ( -- how the object's time in orbit ended, if it has (D-086 decision 11)
    select
        cur.jcat
        , ree.reentry_status_code
        , case
            when ree.jcat is not null then 'came_down_to_earth'
            when cur.current_status = 'Lost' then 'lost'
            when cur.flag_gcat_in_orbit = 1 then 'in_orbit'
            else 'other_end'
        end as orbit_end_kind
        , cast(host.jcat is not null as integer) as flag_host_in_earth_orbit
    from cte_standard_catalogue as cur
    left join cte_int__jsr__satellite_reentry as ree
        on ree.jcat = cur.jcat
    left join cte_earth_orbit_hosts as host
        on host.jcat = cur.host_jcat
)

, cte_lifecycle as (
    select
        cur.jcat
        -- GCAT cols.html: S-catalog sequence numbers are "in one-to-one correspondence with the US SATCAT catalog
        -- numbers"; GCAT's temporary S1xxxxx numbers carry no NORAD number in Satcat
        , case when regexp_full_match(cur.satcat_ref, '\d+') then cast(cur.satcat_ref as integer) end as satcat_id
        , cur.cospar_id
        , cur.gcat_name
        , cur.sat_type
        , case when left(cur.sat_type, 1) in ('P', 'R', 'C', 'D') then left(cur.sat_type, 1) end as sat_type_class
        , cur.gcat_launch_date
        , cur.gcat_launch_date_start
        , cur.gcat_launch_date_end
        , cur.gcat_launch_date_precision
        , {{ helper__classify_month_band('cur.gcat_launch_date', 'cur.gcat_launch_date_precision') }} as gcat_launch_date_month_band
        , cur.first_separation_date
        , cur.first_separation_date_precision
        , sta.flag_still_operating
        , sta.end_operation_date
        , sta.end_operation_date_start
        , sta.end_operation_date_end
        , sta.end_operation_date_precision
        , {{ helper__classify_month_band('sta.end_operation_date', 'sta.end_operation_date_precision') }} as end_operation_date_month_band
        , sta.flag_still_transmitting
        , sta.end_transmission_date
        , sta.end_transmission_date_start
        , sta.end_transmission_date_end
        , sta.end_transmission_date_precision
        , {{ helper__classify_month_band('sta.end_transmission_date', 'sta.end_transmission_date_precision') }} as end_transmission_date_month_band
        , sta.operational_status
        , cur.flag_gcat_in_orbit
        , cur.descent_date
        , cur.descent_date_start
        , cur.descent_date_end
        , cur.descent_date_precision
        , {{ helper__classify_month_band('cur.descent_date', 'cur.descent_date_precision') }} as descent_date_month_band
        , ek.orbit_end_kind
        , cast(
            ek.orbit_end_kind = 'in_orbit'
            and (
                cur.current_status = 'In Earth orbit'
                or (cur.host_jcat is not null and ek.flag_host_in_earth_orbit = 1)
            ) as integer
        ) as flag_earth_orbit
        , ek.reentry_status_code
        , cur.current_status
        , cat.owner_code
        , cat.owner_state_code
        , cur.current_owner_code
        -- the first organisation of a composite GCAT code ('NROC/CIA' -> NROC), as for the owner at launch (D-061)
        , coalesce(opg.operator_group_name, split_part(cur.current_owner_code, '/', 1)) as current_operator_group_name
        , cur.current_owner_state_code
        , cat.mass_kg
        , cat.flag_mass_estimated
        , sta.satellite_program
        , sta.purpose_group
        , sta.satellite_program_family
        , coalesce(sta.mission_details_source, 'none') as mission_details_source
        , sta.ownership_class_labels
        , cat.orbit_regime
        -- the app's orbit class from GCAT's OpOrbit: the only orbit known for objects no longer tracked (D-067)
        , {{ helper__classify_gcat_orbit_class('cat.orbit_type_raw') }} as operational_orbit_class
        , cur._source_updated_at as gcat_updated_at
    from cte_standard_catalogue as cur
    inner join cte_orbit_end_kind as ek
        on ek.jcat = cur.jcat
    left join cte_int__jsr__satellite_catalogue as cat
        on cat.jcat = cur.jcat
    left join cte_int__jsr__satellite_status as sta
        on sta.jcat = cur.jcat
    left join cte_int__xsrc__org_operator_group as opg
        on opg.org_code = split_part(cur.current_owner_code, '/', 1)
)

, cte_final as (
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
        , {{ helper__audit_fields() }}
    from cte_lifecycle
)

select * from cte_final
