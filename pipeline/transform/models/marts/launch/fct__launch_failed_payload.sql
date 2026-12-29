-- One row per payload that never reached orbit (GCAT failed-to-orbit catalog), with the launch it was on.
with cte_int__jsr__launch_failed_payloads as (
    select
        jcat
        , launch_tag
        , cospar_id
        , sat_type
        , gcat_name
        , pre_launch_name
        , owner_code
        , owner_state_code
        , manufacturer_code
        , bus
        , mass_kg
        , mass_flag
        , _source_updated_at
    from {{ ref('int__jsr__launch_failed_payloads') }}
)

, cte_final as (
    select
        cast(jcat as varchar) as jcat
        , cast(launch_tag as varchar) as launch_tag
        , cast(cospar_id as varchar) as cospar_id
        , cast(sat_type as varchar) as sat_type
        , cast(gcat_name as varchar) as gcat_name
        , cast(pre_launch_name as varchar) as pre_launch_name
        , cast(owner_code as varchar) as owner_code
        , cast(owner_state_code as varchar) as owner_state_code
        , cast(manufacturer_code as varchar) as manufacturer_code
        , cast(bus as varchar) as bus
        , cast(mass_kg as double) as mass_kg
        , cast(mass_flag as varchar) as mass_flag
        , cast(_source_updated_at as timestamp) as _source_updated_at
        , {{ helper__audit_fields() }}
    from cte_int__jsr__launch_failed_payloads
)

select * from cte_final
