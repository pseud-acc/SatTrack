-- Fails (roadmap 3.14b): dim__satellite_grouping does not list exactly the rows of dim__satellite_constellation and
-- dim__satellite_system, with the same origin, definition and counts. The groupings dataset is those two tables in one
-- list, so a grouping missing from it, an extra one, or a different count or definition is a bug.
with cte_dim__satellite_grouping as (
    select
        grouping_kind
        , grouping_name
        , grouping_origin
        , definition_description
        , definition_source_url
        , satellite_count
        , active_satellite_count
        , flag_hosted_system
    from {{ ref('dim__satellite_grouping') }}
)

, cte_dim__satellite_constellation as (
    select
        satellite_constellation_name
        , constellation_origin
        , definition_description
        , definition_source_url
        , satellite_count
        , active_satellite_count
    from {{ ref('dim__satellite_constellation') }}
)

, cte_dim__satellite_system as (
    select
        satellite_system_name
        , system_origin
        , definition_description
        , definition_source_url
        , satellite_count
        , active_satellite_count
        , flag_hosted_system
    from {{ ref('dim__satellite_system') }}
)

, cte_expected as (
    select
        'constellation' as grouping_kind
        , satellite_constellation_name as grouping_name
        , constellation_origin as grouping_origin
        , definition_description
        , definition_source_url
        , satellite_count
        , active_satellite_count
        , 0 as flag_hosted_system
    from cte_dim__satellite_constellation
    union all
    select
        'system' as grouping_kind
        , satellite_system_name as grouping_name
        , system_origin as grouping_origin
        , definition_description
        , definition_source_url
        , satellite_count
        , active_satellite_count
        , flag_hosted_system
    from cte_dim__satellite_system
)

, cte_missing as ( -- in the dims, not as such in the groupings
    select * from cte_expected
    except
    select * from cte_dim__satellite_grouping
)

, cte_extra as ( -- in the groupings, not as such in the dims
    select * from cte_dim__satellite_grouping
    except
    select * from cte_expected
)

select
    'missing or different' as problem
    , grouping_kind
    , grouping_name
from cte_missing
union all
select
    'extra or different' as problem
    , grouping_kind
    , grouping_name
from cte_extra
