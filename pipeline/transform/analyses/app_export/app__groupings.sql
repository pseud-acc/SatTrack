-- App export: the groupings dataset (docs/app-data-contract.md; decision D-010, roadmap 3.14b).
-- One record per constellation and per satellite system SatTrack shows (D-047), keyed by (grouping_kind, grouping_name):
-- its origin, the publisher's definition with its source and quote where one exists (manual rows only; CelesTrak
-- publishes a group's title only, so its rows carry null definition fields), who names or lists it (always given), and
-- how many objects in the GP feed it names and how many are working. For the filter rows' definition and source
-- popovers and the Explore pages; no page reads it yet.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/groupings.schema.json. Sources: CelesTrak's groups (credited), the publishers named in each record,
-- and counts over the Space-Track GP feed with GCAT's status; no Space-Track field is carried.
with cte_dim__satellite_grouping as (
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
    from {{ ref('dim__satellite_grouping') }}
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
    from cte_dim__satellite_grouping
)

select * from cte_final
order by grouping_kind, grouping_name
