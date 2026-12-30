-- App export: the launches_past dataset (docs/app-data-contract.md; decisions D-133 and D-135), the Launches page's record of
-- how reliable each rocket is and why launches failed.
-- One record per launch attempt since 1957 meant to reach orbit (GCAT launch category O) or go beyond it (D), keyed by
-- GCAT's launch_tag. Tests meant to fall short of orbit (N, such as Starship's first flights) are left out.
-- launch_datetime is UTC, as exact as launch_datetime_precision says.
-- The rocket's size and stages are GCAT's for the variant that flew. GCAT writes no generic name for some rockets: null.
-- payload_count counts the launch log's payloads, or, when the log has none, the payloads that never reached orbit.
-- payload_constellation_name is the constellation of more than half of them: CelesTrak's name where it groups them, else
-- GCAT's programme family. payload_owner_name is the owner of most of them.
-- payloads lists each one for a failed launch only: whether it reached any orbit (it is not in GCAT's failed-to-orbit
-- catalogue), and, for the objects of GCAT's standard catalogue, whether it is still there and when it came down.
-- launch_orbit_* is the middle value of the first orbits GCAT records for the satellites it carried, or for its rocket stages
-- when it records none for them; null when GCAT has no orbit for the launch, and the height is null on a path away from the Earth.
-- objects_catalogued_elsewhere lists what the launch carried that GCAT numbers under another launch: satellites let go from a
-- space station have the station's launch in their international designation.
-- launch_agency_state_* is the state GCAT gives the launching organisation, the first one named when several launched it.
-- Text is GCAT's own: launch_failure_meaning still has GCAT's n and m, which launch_failure_stage and
-- launch_failure_burn fill.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/launches_past.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; constellation names: CelesTrak.
with cte_fct__launch as (
    select
        launch_tag
        , launch_datetime
        , launch_datetime_precision
        , launch_vehicle_type
        , launch_vehicle_variant
        , launch_vehicle_generic_name
        , launch_vehicle_family
        , launch_vehicle_length_m
        , launch_vehicle_diameter_m
        , launch_vehicle_min_stage
        , launch_vehicle_max_stage
        , launch_flight_name
        , launch_mission_name
        , site_code
        , launch_pad
        , launch_agency_code
        , launch_category
        , launch_outcome
        , launch_success_fraction
        , launch_failure_type
        , launch_failure_meaning
        , launch_failure_stage
        , launch_failure_burn
        , flag_failure_cause_uncertain
        , insertion_apogee_km
        , insertion_apogee_flag
        , launch_notes
    from {{ ref('fct__launch') }}
    where launch_category in ('O', 'D')
        and launch_datetime is not null
)

, cte_fct__launch_event as (
    select
        jcat
        , launch_tag
        , gcat_name
        , pre_launch_name
        , current_owner_code
    from {{ ref('fct__launch_event') }}
)

, cte_fct__launch_failed_payload as (
    select
        jcat
        , launch_tag
        , sat_type
        , gcat_name
        , pre_launch_name
        , owner_code
    from {{ ref('fct__launch_failed_payload') }}
)

, cte_fct__satellite_lifecycle as (
    select
        jcat
        , cospar_id
        , sat_type_class
        , satellite_program_display_name
        , flag_gcat_in_orbit
        , descent_date
    from {{ ref('fct__satellite_lifecycle') }}
)

, cte_fct__satellite_build as (
    select
        jcat
        , launch_tag
        , canonical_apogee_km
        , canonical_inclination_deg
    from {{ ref('fct__satellite_build') }}
)

, cte_dim__launch_site as (
    select
        site_code
        , site_display_name
        , site_location_country
        , site_latitude
        , site_longitude
    from {{ ref('dim__launch_site') }}
)

, cte_dim__org as (
    select
        org_code
        , org_display_name
        , org_display_full_name
        , org_state_code
    from {{ ref('dim__org') }}
)

, cte_payload_keys as ( -- the launch log's payloads, and for a launch it has none for, those that never reached orbit
    select
        launch_tag
        , jcat
        , gcat_name
        , pre_launch_name
        , current_owner_code as owner_code
    from cte_fct__launch_event
    union all
    select
        launch_tag
        , jcat
        , gcat_name
        , pre_launch_name
        , owner_code
    from cte_fct__launch_failed_payload
    where sat_type like 'P%'
        and launch_tag not in (select e.launch_tag from cte_fct__launch_event as e where e.launch_tag is not null)
)

, cte_payloads as (
    select
        p.launch_tag
        , p.jcat
        , coalesce(case when p.pre_launch_name not like '%nstrument%' then nullif(p.pre_launch_name, '?') end, p.gcat_name, p.jcat) as payload_name
        , coalesce(o.org_display_name, p.owner_code) as owner_name
        , l.satellite_program_display_name
        , cast(f.jcat is null as integer) as flag_reached_orbit
        , cast(l.flag_gcat_in_orbit as integer) as flag_in_orbit
        , l.descent_date
    from cte_payload_keys as p
    left join cte_fct__launch_failed_payload as f
        on p.jcat = f.jcat
    left join cte_fct__satellite_lifecycle as l
        on p.jcat = l.jcat
    left join cte_dim__org as o
        on p.owner_code = o.org_code
)

, cte_payload_counts as (
    select
        launch_tag
        , count(*) as payload_count
        , list({
            'payload_name': payload_name
            , 'owner_name': owner_name
            , 'flag_reached_orbit': flag_reached_orbit
            , 'flag_in_orbit': flag_in_orbit
            , 'descent_date': strftime(descent_date, '%Y-%m-%d')
        } order by jcat) as payloads
    from cte_payloads
    group by launch_tag
)

, cte_owner as ( -- the owner of most of the launch's payloads; the first name of a tie
    select
        launch_tag
        , owner_name
    from cte_payloads
    where owner_name is not null
    group by launch_tag, owner_name
    qualify row_number() over (partition by launch_tag order by count(*) desc, owner_name) = 1
)

, cte_constellation as ( -- the constellation of more than half of them
    select
        p.launch_tag
        , p.satellite_program_display_name as constellation_name
    from cte_payloads as p
    inner join cte_payload_counts as c
        on p.launch_tag = c.launch_tag
    where p.satellite_program_display_name is not null
    group by p.launch_tag, p.satellite_program_display_name
    having count(*) * 2 > max(c.payload_count)
)

, cte_objects as ( -- every catalogued object by the launch that carried it
    select
        b.launch_tag
        , b.jcat
        , l.sat_type_class
        , l.cospar_id
        , b.canonical_apogee_km
        , b.canonical_inclination_deg
    from cte_fct__satellite_build as b
    inner join cte_fct__satellite_lifecycle as l
        on b.jcat = l.jcat
    where b.launch_tag is not null
)

, cte_orbits_by_kind as (
    select
        launch_tag
        , sat_type_class
        , median(canonical_inclination_deg) as orbit_inclination_deg
        , median(case when isfinite(canonical_apogee_km) then canonical_apogee_km end) as orbit_apogee_km -- GCAT gives an escape path Inf
    from cte_objects
    where sat_type_class in ('P', 'R')
        and canonical_inclination_deg is not null
        and (canonical_inclination_deg > 0 or coalesce(canonical_apogee_km, 0) > 0)
    group by launch_tag, sat_type_class
)

, cte_orbit as ( -- its satellites' orbits, or its rocket stages' when it has none
    select
        launch_tag
        , orbit_inclination_deg
        , orbit_apogee_km
    from cte_orbits_by_kind
    qualify row_number() over (partition by launch_tag order by sat_type_class) = 1
)

, cte_elsewhere as (
    select
        launch_tag
        , list(jcat order by jcat) as jcats
    from cte_objects
    where regexp_matches(cospar_id, '^[0-9]{4}-[0-9]{3}[A-Z]+$')
        and regexp_matches(launch_tag, '^[0-9]{4}-[0-9]{3}$')
        and regexp_replace(cospar_id, '[A-Z]+$', '') != launch_tag
    group by launch_tag
)

, cte_final as (
    select
        cast(l.launch_tag as varchar) as launch_tag
        , strftime(l.launch_datetime, '%Y-%m-%dT%H:%M:%S') as launch_datetime
        , cast(l.launch_datetime_precision as varchar) as launch_datetime_precision
        , cast(l.launch_vehicle_type as varchar) as launch_vehicle_type
        , cast(l.launch_vehicle_variant as varchar) as launch_vehicle_variant
        , cast(l.launch_vehicle_generic_name as varchar) as launch_vehicle_generic_name
        , cast(l.launch_vehicle_family as varchar) as launch_vehicle_family
        , cast(l.launch_vehicle_length_m as double) as launch_vehicle_length_m
        , cast(l.launch_vehicle_diameter_m as double) as launch_vehicle_diameter_m
        , cast(l.launch_vehicle_min_stage as integer) as launch_vehicle_min_stage
        , cast(l.launch_vehicle_max_stage as integer) as launch_vehicle_max_stage
        , cast(l.launch_flight_name as varchar) as launch_flight_name
        , cast(l.launch_mission_name as varchar) as launch_mission_name
        , cast(coalesce(s.site_display_name, l.site_code) as varchar) as launch_site_name
        , cast(l.launch_pad as varchar) as launch_pad
        , cast(s.site_location_country as varchar) as launch_site_country
        , cast(s.site_latitude as double) as launch_site_latitude
        , cast(s.site_longitude as double) as launch_site_longitude
        , cast(coalesce(a.org_display_name, l.launch_agency_code) as varchar) as launch_agency_name
        , cast(coalesce(a.org_display_full_name, a1.org_display_full_name) as varchar) as launch_agency_full_name
        , cast(a1.org_state_code as varchar) as launch_agency_state_code
        , cast(st.org_display_name as varchar) as launch_agency_state_name
        , cast(l.launch_category as varchar) as launch_category
        , cast(l.launch_outcome as varchar) as launch_outcome
        , cast(l.launch_success_fraction as double) as launch_success_fraction
        , cast(l.launch_failure_type as varchar) as launch_failure_type
        , cast(l.launch_failure_meaning as varchar) as launch_failure_meaning
        , cast(l.launch_failure_stage as integer) as launch_failure_stage
        , cast(l.launch_failure_burn as integer) as launch_failure_burn
        , cast(l.flag_failure_cause_uncertain as integer) as flag_failure_cause_uncertain
        , cast(l.insertion_apogee_km as double) as insertion_apogee_km
        , cast(l.insertion_apogee_flag as varchar) as insertion_apogee_flag
        , cast(orb.orbit_inclination_deg as double) as launch_orbit_inclination_deg
        , cast(orb.orbit_apogee_km as double) as launch_orbit_apogee_km
        , cast(l.launch_notes as varchar) as launch_notes
        , cast(coalesce(c.payload_count, 0) as integer) as payload_count
        , cast(k.constellation_name as varchar) as payload_constellation_name
        , cast(o.owner_name as varchar) as payload_owner_name
        , case when l.launch_outcome in ('Failure', 'Pad explosion') then coalesce(c.payloads, []) end as payloads
        , cast(coalesce(e.jcats, []) as varchar[]) as objects_catalogued_elsewhere
    from cte_fct__launch as l
    left join cte_dim__launch_site as s
        on l.site_code = s.site_code
    left join cte_dim__org as a
        on l.launch_agency_code = a.org_code
    left join cte_dim__org as a1
        on split_part(replace(l.launch_agency_code, '?', ''), '/', 1) = a1.org_code
    left join cte_dim__org as st
        on a1.org_state_code = st.org_code
    left join cte_orbit as orb
        on l.launch_tag = orb.launch_tag
    left join cte_elsewhere as e
        on l.launch_tag = e.launch_tag
    left join cte_payload_counts as c
        on l.launch_tag = c.launch_tag
    left join cte_constellation as k
        on l.launch_tag = k.launch_tag
    left join cte_owner as o
        on l.launch_tag = o.launch_tag
)

select * from cte_final
order by launch_tag
