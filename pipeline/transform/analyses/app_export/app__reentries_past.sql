-- App export: the reentries_past dataset (docs/app-data-contract.md; decision D-138), the Re-entered objects page's record of
-- everything that has come down since 1957: its list, its search, its big objects and the page of each re-entry.
-- One record per object of GCAT's standard catalogue (the Space-Track catalogue) that came down to Earth on its own, not
-- attached to or inside another object: the rule of reentry_summary, so the two count the same objects. Keyed by jcat.
-- Left out, as there: objects without a readable descent date, and GCAT's few spurious entries (no broad type).
-- mass_kg is GCAT's weight without fuel where it gives one above zero, else its mass; flag_mass_estimated is the main
-- catalogue's mark on the mass.
-- launch_payload_names (the first two, by jcat) and launch_payload_count say what else its launch carried, itself left out.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/reentries_past.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; constellation names: CelesTrak.
with cte_fct__satellite_reentry as (
    select
        jcat
        , satcat_id
        , flag_standard_catalogue
        , cospar_id
        , gcat_name
        , sat_type
        , sat_type_class
        , gcat_launch_date
        , reentry_status_code
        , descent_date
        , descent_date_precision
        , descent_location
        , descent_longitude
        , descent_latitude
        , flag_descent_location_uncertain
    from {{ ref('fct__satellite_reentry') }}
)

, cte_dim__reentry_status as (
    select
        reentry_status_code
        , flag_attached
    from {{ ref('dim__reentry_status') }}
)

, cte_fct__satellite_build as (
    select
        jcat
        , launch_tag
        , manufacturer_code
        , bus
        , dry_mass_kg
        , length_m
        , diameter_m
        , span_m
        , shape
        , canonical_perigee_km
        , canonical_apogee_km
        , canonical_inclination_deg
    from {{ ref('fct__satellite_build') }}
)

, cte_fct__satellite_lifecycle as (
    select
        jcat
        , mass_kg
        , flag_mass_estimated
        , operator_name
        , owner_state_name
        , satellite_program_display_name
        , purpose_group
        , end_operation_date
    from {{ ref('fct__satellite_lifecycle') }}
)

, cte_fct__launch as (
    select
        launch_tag
        , launch_vehicle_type
        , site_code
    from {{ ref('fct__launch') }}
)

, cte_dim__launch_site as (
    select
        site_code
        , site_display_name
    from {{ ref('dim__launch_site') }}
)

, cte_dim__org as (
    select
        org_code
        , org_display_name
    from {{ ref('dim__org') }}
)

, cte_fct__launch_event as (
    select
        jcat
        , launch_tag
        , coalesce(gcat_name, pre_launch_name) as payload_name
    from {{ ref('fct__launch_event') }}
    where coalesce(gcat_name, pre_launch_name) is not null
)

, cte_came_down as (
    select
        r.jcat
        , r.satcat_id
        , r.cospar_id
        , r.gcat_name
        , r.sat_type
        , r.sat_type_class
        , r.gcat_launch_date
        , r.reentry_status_code
        , r.descent_date
        , r.descent_date_precision
        , r.descent_location
        , r.descent_longitude
        , r.descent_latitude
        , r.flag_descent_location_uncertain
        , b.launch_tag
        , b.manufacturer_code
        , b.bus
        , b.dry_mass_kg
        , b.length_m
        , b.diameter_m
        , b.span_m
        , b.shape
        , b.canonical_perigee_km
        , b.canonical_apogee_km
        , b.canonical_inclination_deg
    from cte_fct__satellite_reentry as r
    inner join cte_dim__reentry_status as s
        on r.reentry_status_code = s.reentry_status_code
    left join cte_fct__satellite_build as b
        on r.jcat = b.jcat
    where r.flag_standard_catalogue = 1
        and s.flag_attached = 0
        and r.descent_date is not null
        and r.sat_type_class is not null
)

, cte_launch_payloads as ( -- what each of these launches carried, by launch
    select
        launch_tag
        , list(payload_name order by jcat) as payload_names
        , list(jcat order by jcat) as payload_jcats
    from cte_fct__launch_event
    where launch_tag in (select d.launch_tag from cte_came_down as d where d.launch_tag is not null)
    group by launch_tag
)

, cte_final as (
    select
        cast(d.jcat as varchar) as jcat
        , cast(d.satcat_id as integer) as satcat_id
        , cast(d.cospar_id as varchar) as cospar_id
        , cast(d.gcat_name as varchar) as gcat_name
        , cast(d.sat_type as varchar) as sat_type
        , cast(d.sat_type_class as varchar) as sat_type_class
        , strftime(d.gcat_launch_date, '%Y-%m-%d') as gcat_launch_date
        , cast(d.reentry_status_code as varchar) as reentry_status_code
        , strftime(d.descent_date, '%Y-%m-%dT%H:%M:%S') as descent_date
        , cast(d.descent_date_precision as varchar) as descent_date_precision
        , cast(d.descent_location as varchar) as descent_location
        , cast(d.descent_longitude as double) as descent_longitude
        , cast(d.descent_latitude as double) as descent_latitude
        , cast(d.flag_descent_location_uncertain as integer) as flag_descent_location_uncertain
        , cast(coalesce(case when d.dry_mass_kg > 0 then d.dry_mass_kg end, case when l.mass_kg > 0 then l.mass_kg end) as double) as mass_kg
        , cast(l.flag_mass_estimated as integer) as flag_mass_estimated
        , cast(l.operator_name as varchar) as operator_name
        , cast(l.owner_state_name as varchar) as owner_state_name
        , cast(l.satellite_program_display_name as varchar) as satellite_program_display_name
        , cast(l.purpose_group as varchar) as purpose_group
        , strftime(l.end_operation_date, '%Y-%m-%d') as end_operation_date
        , cast(v.launch_vehicle_type as varchar) as launch_vehicle_type
        , cast(t.site_display_name as varchar) as launch_site_name
        , cast(coalesce(o.org_display_name, d.manufacturer_code) as varchar) as manufacturer_name
        , cast(d.bus as varchar) as bus
        , cast(case when d.length_m > 0 then d.length_m end as double) as length_m
        , cast(case when d.diameter_m > 0 then d.diameter_m end as double) as diameter_m
        , cast(case when d.span_m > 0 then d.span_m end as double) as span_m
        , cast(d.shape as varchar) as shape
        , cast(d.canonical_perigee_km as double) as canonical_perigee_km
        , cast(d.canonical_apogee_km as double) as canonical_apogee_km
        , cast(d.canonical_inclination_deg as double) as canonical_inclination_deg
        , list_slice(list_filter(p.payload_names, lambda n, i: p.payload_jcats[i] <> d.jcat), 1, 2) as launch_payload_names
        , cast(coalesce(len(list_filter(p.payload_jcats, lambda j: j <> d.jcat)), 0) as integer) as launch_payload_count
    from cte_came_down as d
    left join cte_fct__satellite_lifecycle as l
        on d.jcat = l.jcat
    left join cte_fct__launch as v
        on d.launch_tag = v.launch_tag
    left join cte_dim__launch_site as t
        on v.site_code = t.site_code
    left join cte_dim__org as o
        on d.manufacturer_code = o.org_code
    left join cte_launch_payloads as p
        on d.launch_tag = p.launch_tag
)

select * from cte_final
order by jcat
