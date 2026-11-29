-- One row per GCAT Org Code: the operator group it belongs to, and the group's name (D-061).
--   * The group is GCAT's own UCode, the "unified Org Code for all phases" of an organisation (its renames over time),
--     e.g. ONEWEB for 'One Web', 'One Web (NAA)' and 'Eut. One Web'.
--   * The ad-hoc seed manual_operator_group moves a UCode into another group where GCAT keeps one organisation's
--     sites apart (SpaceX/Seattle into SpaceX), and may give a group its name.
--   * The name is the seed's, else GCAT's name for the group's current phase: a phase still in operation first, then
--     the latest start date, then the Org Code. A phase GCAT gives no name is passed over; a group with no named
--     phase is shown by its Org Code.
with cte_int__jsr__org_organisations as (
    select
        org_code
        , org_ucode
        , org_display_name
        , org_start_date
        , flag_org_active
    from {{ ref('int__jsr__org_organisations') }}
)

, cte_stg__sattrack__manual_operator_group as (
    select
        org_ucode
        , operator_group_code
        , operator_group_name
    from {{ ref('stg__sattrack__manual_operator_group') }}
)

, cte_org_group as ( -- the seed's group for the org's UCode, else the UCode itself
    select
        orgs.org_code
        , coalesce(seed.operator_group_code, orgs.org_ucode, orgs.org_code) as operator_group_code
        , orgs.org_display_name
        , orgs.org_start_date
        , orgs.flag_org_active
    from cte_int__jsr__org_organisations as orgs
    left join cte_stg__sattrack__manual_operator_group as seed on seed.org_ucode = orgs.org_ucode
)

, cte_group_current_phase as ( -- GCAT's name for each group's current phase
    select
        operator_group_code
        , org_display_name as current_phase_name
    from cte_org_group
    qualify row_number() over (
        partition by operator_group_code
        order by org_display_name is null, flag_org_active desc, org_start_date desc nulls last, org_code
    ) = 1
)

, cte_group_seed_name as ( -- a group's name from the seed (one name per group, tested on the seed)
    select
        operator_group_code
        , max(operator_group_name) as seed_group_name
    from cte_stg__sattrack__manual_operator_group
    group by operator_group_code
)

, cte_final as (
    select
        grp.org_code
        , grp.operator_group_code
        , coalesce(named.seed_group_name, phase.current_phase_name, grp.org_display_name, grp.org_code) as operator_group_name
        , cast(named.seed_group_name is not null as integer) as flag_operator_group_name_from_seed
        , {{ helper__audit_fields() }}
    from cte_org_group as grp
    left join cte_group_current_phase as phase on phase.operator_group_code = grp.operator_group_code
    left join cte_group_seed_name as named on named.operator_group_code = grp.operator_group_code
)

select * from cte_final
