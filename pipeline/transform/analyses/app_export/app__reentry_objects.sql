-- App export: the reentry_objects dataset (docs/app-data-contract.md; decision D-138): what each object with a re-entry forecast
-- is, for its page and for the lists. One record per object with a Space-Track TIP message in the 12 months before the
-- newest element-set download (the objects of reentry_messages), keyed by satcat_id. An object leaves the element sets, and so
-- the objects dataset, the day it comes down, and GCAT lists its fall days later: this keeps its name and facts in between.
-- mass_kg is GCAT's weight without fuel where it gives one above zero, else its mass.
-- launch_payload_count is how many payloads its launch carried, itself left out.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/reentry_objects.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; constellation names: CelesTrak; which
-- objects are listed: USSPACECOM via Space-Track.org.
with cte_fct__reentry_prediction as (
    select
        satcat_id
        , message_epoch
        , flag_latest_message
    from {{ ref('fct__reentry_prediction') }}
)

, cte_fct__gp_elements as (
    select
        _loaded_at
    from {{ ref('fct__gp_elements') }}
)

, cte_fct__satellite_lifecycle as (
    select
        jcat
        , satcat_id
        , cospar_id
        , gcat_name
        , sat_type
        , sat_type_class
        , gcat_launch_date
        , mass_kg
        , flag_mass_estimated
        , operator_name
        , owner_state_name
        , satellite_program_display_name
        , purpose_group
        , end_operation_date
    from {{ ref('fct__satellite_lifecycle') }}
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
    from {{ ref('fct__launch_event') }}
)

, cte_positions_as_of as (
    select
        max(_loaded_at) as positions_as_of
    from cte_fct__gp_elements
)

, cte_recent_object as (
    select
        p.satcat_id
    from cte_fct__reentry_prediction as p
    cross join cte_positions_as_of as a
    where p.flag_latest_message = 1
        and p.message_epoch >= a.positions_as_of - interval 12 month
)

, cte_launch_payloads as ( -- how many payloads each launch carried
    select
        launch_tag
        , count(*) as payload_count
    from cte_fct__launch_event
    where launch_tag is not null
    group by launch_tag
)

, cte_final as (
    select
        cast(l.satcat_id as integer) as satcat_id
        , cast(l.cospar_id as varchar) as cospar_id
        , cast(l.gcat_name as varchar) as gcat_name
        , cast(l.sat_type as varchar) as sat_type
        , cast(l.sat_type_class as varchar) as sat_type_class
        , strftime(l.gcat_launch_date, '%Y-%m-%d') as gcat_launch_date
        , cast(coalesce(case when b.dry_mass_kg > 0 then b.dry_mass_kg end, case when l.mass_kg > 0 then l.mass_kg end) as double) as mass_kg
        , cast(l.flag_mass_estimated as integer) as flag_mass_estimated
        , cast(l.operator_name as varchar) as operator_name
        , cast(l.owner_state_name as varchar) as owner_state_name
        , cast(l.satellite_program_display_name as varchar) as satellite_program_display_name
        , cast(l.purpose_group as varchar) as purpose_group
        , strftime(l.end_operation_date, '%Y-%m-%d') as end_operation_date
        , cast(v.launch_vehicle_type as varchar) as launch_vehicle_type
        , cast(t.site_display_name as varchar) as launch_site_name
        , cast(coalesce(o.org_display_name, b.manufacturer_code) as varchar) as manufacturer_name
        , cast(b.bus as varchar) as bus
        , cast(case when b.length_m > 0 then b.length_m end as double) as length_m
        , cast(case when b.diameter_m > 0 then b.diameter_m end as double) as diameter_m
        , cast(case when b.span_m > 0 then b.span_m end as double) as span_m
        , cast(b.shape as varchar) as shape
        , cast(b.canonical_perigee_km as double) as canonical_perigee_km
        , cast(b.canonical_apogee_km as double) as canonical_apogee_km
        , cast(b.canonical_inclination_deg as double) as canonical_inclination_deg
        , cast(greatest(coalesce(p.payload_count, 0) - cast(e.jcat is not null as integer), 0) as integer) as launch_payload_count
    from cte_recent_object as r
    inner join cte_fct__satellite_lifecycle as l
        on r.satcat_id = l.satcat_id
    left join cte_fct__satellite_build as b
        on l.jcat = b.jcat
    left join cte_fct__launch as v
        on b.launch_tag = v.launch_tag
    left join cte_dim__launch_site as t
        on v.site_code = t.site_code
    left join cte_dim__org as o
        on b.manufacturer_code = o.org_code
    left join cte_launch_payloads as p
        on b.launch_tag = p.launch_tag
    left join cte_fct__launch_event as e
        on l.jcat = e.jcat
)

select * from cte_final
order by satcat_id
