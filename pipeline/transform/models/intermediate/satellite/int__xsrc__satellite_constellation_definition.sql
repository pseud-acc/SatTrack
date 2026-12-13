-- One row per constellation SatTrack shows (D-047): every name int__xsrc__satellite_constellation gives an object, plus any
-- constellation in the ad-hoc seed manual_satellite_grouping that matches no object (kept, count 0, and warned about).
-- Names from CelesTrak carry no details (CelesTrak publishes the group title only); seed rows carry their
-- publisher's operator, purpose, description, URL and quote.
-- D-088 adds its working and inactive satellite counts and the purpose group most of its working satellites are in
-- (int__xsrc__satellite_grouping_purpose); a seed row that matches no object has zero counts and no purpose group.
with cte_int__xsrc__satellite_constellation as (
    select
        satcat_id
        , satellite_constellation_name
    from {{ ref('int__xsrc__satellite_constellation') }}
)

, cte_stg__sattrack__manual_satellite_grouping as (
    select
        grouping_kind
        , grouping_name
        , definition_rule_type
        , definition_rule_values
        , definition_operator
        , definition_purpose
        , definition_description
        , definition_source_name
        , definition_source_url
        , definition_source_quote
    from {{ ref('stg__sattrack__manual_satellite_grouping') }}
)

, cte_int__xsrc__satellite_grouping_purpose as (
    select
        grouping_kind
        , grouping_name
        , active_satellite_count
        , inactive_satellite_count
        , majority_purpose_group
        , majority_purpose_group_satellite_count
        , runner_up_purpose_group
        , flag_purpose_group_tied
    from {{ ref('int__xsrc__satellite_grouping_purpose') }}
)

, cte_manual_constellations as (
    select
        grouping_name as satellite_constellation_name
        , definition_rule_type
        , definition_rule_values
        , definition_operator
        , definition_purpose
        , definition_description
        , definition_source_name
        , definition_source_url
        , definition_source_quote
    from cte_stg__sattrack__manual_satellite_grouping
    where grouping_kind = 'constellation'
)

, cte_member_counts as ( -- per name: how many objects it names
    select
        satellite_constellation_name
        , count(*) as satellite_count
    from cte_int__xsrc__satellite_constellation
    group by
        satellite_constellation_name
)

, cte_definitions as ( -- every named constellation, with seed details where it has them
    select
        coalesce(cnt.satellite_constellation_name, man.satellite_constellation_name) as satellite_constellation_name
        , case when man.satellite_constellation_name is not null then 'manual' else 'celestrak' end as constellation_origin
        , man.definition_rule_type
        , man.definition_rule_values
        , man.definition_operator
        , man.definition_purpose
        , man.definition_description
        , man.definition_source_name
        , man.definition_source_url
        , man.definition_source_quote
        , coalesce(cnt.satellite_count, 0) as satellite_count
        , coalesce(pur.active_satellite_count, 0) as active_satellite_count
        , coalesce(pur.inactive_satellite_count, 0) as inactive_satellite_count
        , pur.majority_purpose_group
        , pur.majority_purpose_group_satellite_count
        , pur.runner_up_purpose_group
        , coalesce(pur.flag_purpose_group_tied, 0) as flag_purpose_group_tied
    from cte_member_counts as cnt
    full outer join cte_manual_constellations as man
        on man.satellite_constellation_name = cnt.satellite_constellation_name
    left join cte_int__xsrc__satellite_grouping_purpose as pur
        on pur.grouping_kind = 'constellation'
        and pur.grouping_name = coalesce(cnt.satellite_constellation_name, man.satellite_constellation_name)
)

, cte_final as (
    select
        cast(satellite_constellation_name as varchar) as satellite_constellation_name
        , cast(constellation_origin as varchar) as constellation_origin
        , cast(definition_rule_type as varchar) as definition_rule_type
        , cast(definition_rule_values as varchar) as definition_rule_values
        , cast(definition_operator as varchar) as definition_operator
        , cast(definition_purpose as varchar) as definition_purpose
        , cast(definition_description as varchar) as definition_description
        , cast(definition_source_name as varchar) as definition_source_name
        , cast(definition_source_url as varchar) as definition_source_url
        , cast(definition_source_quote as varchar) as definition_source_quote
        , cast(satellite_count as integer) as satellite_count
        , cast(active_satellite_count as integer) as active_satellite_count
        , cast(inactive_satellite_count as integer) as inactive_satellite_count
        , cast(majority_purpose_group as varchar) as majority_purpose_group
        , cast(majority_purpose_group_satellite_count as integer) as majority_purpose_group_satellite_count
        , cast(runner_up_purpose_group as varchar) as runner_up_purpose_group
        , cast(flag_purpose_group_tied as integer) as flag_purpose_group_tied
        , {{ helper__audit_fields() }}
    from cte_definitions
)

select * from cte_final
