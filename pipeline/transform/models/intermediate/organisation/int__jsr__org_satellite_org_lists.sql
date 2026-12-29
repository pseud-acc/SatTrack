-- One row per jcat: ordered lists of every owner, manufacturer and launch agency org (codes and names)
-- for the app's multi-select org filter (VARCHAR[]), with the operator's own and grouped names (D-061), and the
-- grouped name of the owner today, as the lifecycle intermediate works it out (GCAT currentcat Owner; D-120 as built).
with cte_int__jsr__satellite_catalogue as (
    select
        jcat
    from {{ ref('int__jsr__satellite_catalogue') }}
)

, cte_int__jsr__org_satellite_owner_map as (
    select
        jcat
        , org_code
        , org_code_order
        , org_name
    from {{ ref('int__jsr__org_satellite_owner_map') }}
)

, cte_int__jsr__org_satellite_manufacturer_map as (
    select
        jcat
        , org_code
        , org_code_order
        , org_name
    from {{ ref('int__jsr__org_satellite_manufacturer_map') }}
)

, cte_int__jsr__org_launch_agency_map as (
    select
        jcat
        , org_code
        , org_code_order
        , org_name
    from {{ ref('int__jsr__org_launch_agency_map') }}
)

, cte_int__xsrc__org_operator_group as (
    select
        org_code
        , operator_group_name
    from {{ ref('int__xsrc__org_operator_group') }}
)

, cte_int__jsr__satellite_lifecycle as (
    select
        jcat
        , current_operator_group_name
    from {{ ref('int__jsr__satellite_lifecycle') }}
)

, cte_owner_org_lists as (
    select
        jcat
        , list(org_code order by org_code_order) as codes
        , list(coalesce(org_name, org_code) order by org_code_order) as names
    from cte_int__jsr__org_satellite_owner_map
    group by jcat
)

, cte_manufacturer_org_lists as (
    select
        jcat
        , list(org_code order by org_code_order) as codes
        , list(coalesce(org_name, org_code) order by org_code_order) as names
    from cte_int__jsr__org_satellite_manufacturer_map
    group by jcat
)

, cte_launch_agency_org_lists as (
    select
        jcat
        , list(org_code order by org_code_order) as codes
        , list(coalesce(org_name, org_code) order by org_code_order) as names
    from cte_int__jsr__org_launch_agency_map
    group by jcat
)

, cte_final as (
    select
        c.jcat
        , coalesce(owners.codes, cast([] as varchar[])) as owner_org_codes
        , coalesce(owners.names, cast([] as varchar[])) as owner_org_names
        , coalesce(makers.codes, cast([] as varchar[])) as manufacturer_org_codes
        , coalesce(makers.names, cast([] as varchar[])) as manufacturer_org_names
        , coalesce(agencies.codes, cast([] as varchar[])) as launch_agency_org_codes
        , coalesce(agencies.names, cast([] as varchar[])) as launch_agency_org_names
        -- display names: the first listed organisation of a composite GCAT code ('GSFC/ESA' -> GSFC)
        , owners.names[1] as operator_name
        -- the operator's grouped name: one name for every GCAT phase or site of the same organisation; the
        -- operator's own name when GCAT's orgs table lacks the code
        , coalesce(opg.operator_group_name, owners.names[1]) as operator_group_name
        , lc.current_operator_group_name
        , makers.names[1] as manufacturer_name
        , {{ helper__audit_fields() }}
    from cte_int__jsr__satellite_catalogue as c
    left join cte_owner_org_lists as owners using (jcat)
    left join cte_manufacturer_org_lists as makers using (jcat)
    left join cte_launch_agency_org_lists as agencies using (jcat)
    left join cte_int__xsrc__org_operator_group as opg on opg.org_code = owners.codes[1]
    left join cte_int__jsr__satellite_lifecycle as lc using (jcat)
)

select * from cte_final
