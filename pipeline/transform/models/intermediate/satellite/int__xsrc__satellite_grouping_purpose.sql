-- One row per constellation or satellite system that names an object in the GP feed (D-088): how many of its
-- satellites are working, whether it is a hosted system, and the purpose group most of its working satellites are in.
-- Deterministic rules:
--   1. Working = the status the master shows: GCAT's Active, except that rocket bodies and debris (Space-Track's object
--      type) are always Inactive (D-053) and an object with no GCAT status record is Inactive.
--   2. A satellite's purpose group is that of the first mission category GCAT lists for it (int__jsr__satellite_status).
--   3. The majority group is the one with the most working satellites. On equal counts (flag_purpose_group_tied = 1)
--      the group that more working satellites name in any of their categories wins, then the group's name in
--      alphabetical order, so the result never depends on row order. (Proposed rule, D-088.)
--   4. The runner-up is the next group in that order, among every group a working satellite's categories name.
--   5. A hosted system (no member has it as its primary system, D-047) gets no purpose group: its members are other
--      systems' satellites carrying its payload, listed apart as hosted systems.
with cte_int__xsrc__satellite_constellation as (
    select
        satcat_id
        , satellite_constellation_name
    from {{ ref('int__xsrc__satellite_constellation') }}
)

, cte_int__xsrc__satellite_system_membership as (
    select
        satcat_id
        , satellite_system_name
        , flag_primary_system
    from {{ ref('int__xsrc__satellite_system_membership') }}
)

, cte_int__xsrc__satellite_gcat_matched as (
    select
        satcat_id
        , jcat
        , object_type
    from {{ ref('int__xsrc__satellite_gcat_matched') }}
)

, cte_int__jsr__satellite_status as (
    select
        jcat
        , operational_status
        , mission_category_list
        , purpose_group
    from {{ ref('int__jsr__satellite_status') }}
)

, cte_grouping_members as ( -- every constellation and system with its member objects
    select
        'constellation' as grouping_kind
        , satellite_constellation_name as grouping_name
        , satcat_id
        , 1 as flag_primary_member
    from cte_int__xsrc__satellite_constellation
    union all
    select
        'system' as grouping_kind
        , satellite_system_name as grouping_name
        , satcat_id
        , flag_primary_system as flag_primary_member
    from cte_int__xsrc__satellite_system_membership
)

, cte_member_details as ( -- rule 1 (working, as the master shows it) and each member's categories
    select
        mem.grouping_kind
        , mem.grouping_name
        , mem.satcat_id
        , mem.flag_primary_member
        , cast(
            coalesce(sat.object_type not in ('ROCKET BODY', 'DEBRIS'), false)
                and coalesce(st.operational_status = 'Active', false) as integer
        ) as flag_active
        , st.mission_category_list
        , st.purpose_group
    from cte_grouping_members as mem
    left join cte_int__xsrc__satellite_gcat_matched as sat
        on sat.satcat_id = mem.satcat_id
    left join cte_int__jsr__satellite_status as st
        on st.jcat = sat.jcat
)

, cte_grouping_counts as (
    select
        grouping_kind
        , grouping_name
        , sum(flag_active) as active_satellite_count
        , count(*) - sum(flag_active) as inactive_satellite_count
        , cast(max(flag_primary_member) = 0 as integer) as flag_hosted_system
    from cte_member_details
    group by
        grouping_kind
        , grouping_name
)

, cte_first_listed_counts as ( -- rule 2: working satellites by the group of their first category
    select
        grouping_kind
        , grouping_name
        , purpose_group
        , count(*) as first_listed_satellite_count
    from cte_member_details
    where flag_active = 1
        and purpose_group is not null
    group by
        grouping_kind
        , grouping_name
        , purpose_group
)

, cte_member_category_codes as ( -- one row per working satellite and category code it carries
    select
        grouping_kind
        , grouping_name
        , satcat_id
        , unnest(mission_category_list) as mission_category_code
    from cte_member_details
    where flag_active = 1
)

, cte_any_listed_counts as ( -- working satellites that name the group in any of their categories
    select
        grouping_kind
        , grouping_name
        , {{ helper__classify_purpose_group('mission_category_code') }} as purpose_group
        , count(distinct satcat_id) as any_listed_satellite_count
    from cte_member_category_codes
    group by
        grouping_kind
        , grouping_name
        , {{ helper__classify_purpose_group('mission_category_code') }}
)

, cte_ranked_purpose_groups as ( -- rules 3 and 4: the order of a grouping's purpose groups
    select
        anyl.grouping_kind
        , anyl.grouping_name
        , anyl.purpose_group
        , coalesce(firstl.first_listed_satellite_count, 0) as first_listed_satellite_count
        , row_number() over (
            partition by
                anyl.grouping_kind
                , anyl.grouping_name
            order by
                coalesce(firstl.first_listed_satellite_count, 0) desc
                , anyl.any_listed_satellite_count desc
                , anyl.purpose_group
        ) as purpose_group_rank
    from cte_any_listed_counts as anyl
    left join cte_first_listed_counts as firstl
        on firstl.grouping_kind = anyl.grouping_kind
        and firstl.grouping_name = anyl.grouping_name
        and firstl.purpose_group = anyl.purpose_group
)

, cte_grouping_purpose as ( -- one row per grouping: the first two groups in that order
    select
        grouping_kind
        , grouping_name
        , max(case when purpose_group_rank = 1 then purpose_group end) as majority_purpose_group
        , max(case when purpose_group_rank = 1 then first_listed_satellite_count end) as majority_purpose_group_satellite_count
        , max(case when purpose_group_rank = 2 then purpose_group end) as runner_up_purpose_group
        , cast(coalesce(
            max(case when purpose_group_rank = 1 then first_listed_satellite_count end)
                = max(case when purpose_group_rank = 2 then first_listed_satellite_count end)
            , false
        ) as integer) as flag_purpose_group_tied
    from cte_ranked_purpose_groups
    group by
        grouping_kind
        , grouping_name
)

, cte_groupings as ( -- rule 5: hosted systems keep their counts and get no purpose group
    select
        cnt.grouping_kind
        , cnt.grouping_name
        , cnt.active_satellite_count
        , cnt.inactive_satellite_count
        , cnt.flag_hosted_system
        , case when cnt.flag_hosted_system = 0 then pur.majority_purpose_group end as majority_purpose_group
        , case when cnt.flag_hosted_system = 0 then pur.majority_purpose_group_satellite_count end as majority_purpose_group_satellite_count
        , case when cnt.flag_hosted_system = 0 then pur.runner_up_purpose_group end as runner_up_purpose_group
        , case when cnt.flag_hosted_system = 0 then coalesce(pur.flag_purpose_group_tied, 0) else 0 end as flag_purpose_group_tied
    from cte_grouping_counts as cnt
    left join cte_grouping_purpose as pur
        on pur.grouping_kind = cnt.grouping_kind
        and pur.grouping_name = cnt.grouping_name
)

, cte_final as (
    select
        cast(grouping_kind as varchar) as grouping_kind
        , cast(grouping_name as varchar) as grouping_name
        , cast(active_satellite_count as integer) as active_satellite_count
        , cast(inactive_satellite_count as integer) as inactive_satellite_count
        , cast(flag_hosted_system as integer) as flag_hosted_system
        , cast(majority_purpose_group as varchar) as majority_purpose_group
        , cast(majority_purpose_group_satellite_count as integer) as majority_purpose_group_satellite_count
        , cast(runner_up_purpose_group as varchar) as runner_up_purpose_group
        , cast(flag_purpose_group_tied as integer) as flag_purpose_group_tied
        , {{ helper__audit_fields() }}
    from cte_groupings
)

select * from cte_final
