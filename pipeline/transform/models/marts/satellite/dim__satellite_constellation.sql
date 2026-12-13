-- One row per satellite constellation SatTrack shows (D-047), with where it comes from (CelesTrak, or the ad-hoc seed of
-- manual ones with their publisher's details) and how many objects in the GP feed it names; D-088 adds how many are
-- working and the purpose group most of the working ones are in.
with cte_int__xsrc__satellite_constellation_definition as (
    select
        satellite_constellation_name
        , constellation_origin
        , definition_rule_type
        , definition_rule_values
        , definition_operator
        , definition_purpose
        , definition_description
        , definition_source_name
        , definition_source_url
        , definition_source_quote
        , satellite_count
        , active_satellite_count
        , inactive_satellite_count
        , majority_purpose_group
        , majority_purpose_group_satellite_count
        , runner_up_purpose_group
        , flag_purpose_group_tied
    from {{ ref('int__xsrc__satellite_constellation_definition') }}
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
    from cte_int__xsrc__satellite_constellation_definition
)

select * from cte_final
