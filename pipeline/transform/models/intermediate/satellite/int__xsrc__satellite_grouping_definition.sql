-- One row per constellation and per satellite system SatTrack shows (roadmap 3.14b), in one list for the filter rows'
-- definition and source popovers and the Explore pages: its kind, name, origin, the publisher's definition where one
-- exists, who names or lists it (the grouping's source), and how many objects in the GP feed it names and how many work.
--   * Definitions: only the ad-hoc seed's manual rows carry one, each written from its publisher's page with a quote
--     (D-047). CelesTrak publishes a group's title only, so a CelesTrak row's definition fields stay null; nothing is
--     written in their place (CLAUDE.md: definitions come from the publisher, never general knowledge).
--   * Grouping source: CelesTrak's GP index page for a CelesTrak row (where its title is read, D-026), else the manual
--     row's own publisher page. Never null, so every grouping can name where it comes from.
--   * Counts are the constellation's or system's own (int__xsrc__satellite_*_definition); for a system they count
--     primary and hosted members together. flag_hosted_system is 0 for every constellation.
with cte_int__xsrc__satellite_constellation_definition as (
    select
        satellite_constellation_name
        , constellation_origin
        , definition_operator
        , definition_purpose
        , definition_description
        , definition_source_name
        , definition_source_url
        , definition_source_quote
        , satellite_count
        , active_satellite_count
    from {{ ref('int__xsrc__satellite_constellation_definition') }}
)

, cte_int__xsrc__satellite_system_definition as (
    select
        satellite_system_name
        , system_origin
        , definition_operator
        , definition_purpose
        , definition_description
        , definition_source_name
        , definition_source_url
        , definition_source_quote
        , satellite_count
        , active_satellite_count
        , flag_hosted_system
    from {{ ref('int__xsrc__satellite_system_definition') }}
)

, cte_groupings as ( -- constellations and systems in one list, by kind
    select
        'constellation' as grouping_kind
        , satellite_constellation_name as grouping_name
        , constellation_origin as grouping_origin
        , definition_operator
        , definition_purpose
        , definition_description
        , definition_source_name
        , definition_source_url
        , definition_source_quote
        , satellite_count
        , active_satellite_count
        , 0 as flag_hosted_system
    from cte_int__xsrc__satellite_constellation_definition
    union all
    select
        'system' as grouping_kind
        , satellite_system_name as grouping_name
        , system_origin as grouping_origin
        , definition_operator
        , definition_purpose
        , definition_description
        , definition_source_name
        , definition_source_url
        , definition_source_quote
        , satellite_count
        , active_satellite_count
        , flag_hosted_system
    from cte_int__xsrc__satellite_system_definition
)

, cte_grouping_sources as ( -- who names or lists each grouping: CelesTrak's GP index page, or the manual row's publisher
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
        , case
            when grouping_origin = 'celestrak' then 'CelesTrak (Dr T.S. Kelso)'
            else definition_source_name
        end as grouping_source_name
        , case
            when grouping_origin = 'celestrak' then 'https://celestrak.org/NORAD/elements/'
            else definition_source_url
        end as grouping_source_url
        , satellite_count
        , active_satellite_count
        , flag_hosted_system
    from cte_groupings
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
    from cte_grouping_sources
)

select * from cte_final
