-- One row per constellation and per satellite system SatTrack shows (roadmap 3.14b): kind, name, origin, the publisher's
-- definition where one exists (manual rows only; CelesTrak publishes a group's title only, so its rows carry none), who
-- names or lists the grouping, and its member and working counts. Read by the app's groupings dataset
-- (analyses/app_export/app__groupings.sql) for the filter rows' popovers and the Explore pages.
with cte_int__xsrc__satellite_grouping_definition as (
    select
        grouping_kind
        , grouping_name
        , grouping_origin
        , definition_operator
        , definition_purpose
        , definition_description
        , definition_source_name
        , definition_source_url
        , definition_source_quote
        , grouping_source_name
        , grouping_source_url
        , satellite_count
        , active_satellite_count
        , flag_hosted_system
    from {{ ref('int__xsrc__satellite_grouping_definition') }}
)

, cte_final as (
    select
        cast(grouping_kind as varchar) as grouping_kind
        , cast(grouping_name as varchar) as grouping_name
        , cast(grouping_origin as varchar) as grouping_origin
        , cast(definition_operator as varchar) as definition_operator
        , cast(definition_purpose as varchar) as definition_purpose
        , cast(definition_description as varchar) as definition_description
        , cast(definition_source_name as varchar) as definition_source_name
        , cast(definition_source_url as varchar) as definition_source_url
        , cast(definition_source_quote as varchar) as definition_source_quote
        , cast(grouping_source_name as varchar) as grouping_source_name
        , cast(grouping_source_url as varchar) as grouping_source_url
        , cast(satellite_count as integer) as satellite_count
        , cast(active_satellite_count as integer) as active_satellite_count
        , cast(flag_hosted_system as integer) as flag_hosted_system
        , {{ helper__audit_fields() }}
    from cte_int__xsrc__satellite_grouping_definition
)

select * from cte_final
