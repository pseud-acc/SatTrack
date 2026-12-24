-- One row per fleet SatTrack names this run (D-120 decision 11, renamed groups): every constellation and satellite
-- system (the groupings, D-047) and every operator group (D-061), each with the key its publisher keeps when only the
-- name changes, so a rename can be told from a new fleet. The name is the one the app shows and makes the fleet's
-- address (/fleets/<slug>, /fleets/operator/<slug>) from.
--   * A CelesTrak constellation or system: CelesTrak's own group code, the GROUP query parameter, which a new title
--     leaves alone (`celestrak:gps-ops` for GPS). A system named by an SBAS member's token (D-047 step 4) has no group
--     of its own: the umbrella group and the token (`celestrak:sbas:EGNOS`), so its key is its name.
--   * A grouping from the ad-hoc seed (D-047): the seed has no code, so its name is the key (`seed:QZSS`); renaming a
--     seed row is a PR, and reads as a new fleet.
--   * An operator group: its GCAT group code, the UCode (or the seed's group, D-061), which stays when GCAT names a new
--     phase (`gcat:ONEWEB` for OneWeb). Every group is listed, not only those with a page.
-- A grouping CelesTrak titles but no group matches (not expected) is keyed by its name (`celestrak-title:<name>`);
-- a warning test names any.
with cte_int__xsrc__satellite_grouping_definition as (
    select
        grouping_kind
        , grouping_name
        , grouping_origin
    from {{ ref('int__xsrc__satellite_grouping_definition') }}
)

, cte_int__celestrak__satellite_group_membership as (
    select
        celestrak_group
        , celestrak_group_kind
        , celestrak_group_order
        , grouping_name
        , member_system_token
    from {{ ref('int__celestrak__satellite_group_membership') }}
)

, cte_int__xsrc__org_operator_group as (
    select
        operator_group_code
        , operator_group_name
    from {{ ref('int__xsrc__org_operator_group') }}
)

, cte_celestrak_group_names as ( -- each CelesTrak group's grouping: by its title, or by an SBAS member's token
    select distinct
        case when celestrak_group_kind = 'constellation' then 'constellation' else 'system' end as grouping_kind
        , grouping_name
        , celestrak_group_order
        , 'celestrak:' || celestrak_group as fleet_group_code
    from cte_int__celestrak__satellite_group_membership
    where celestrak_group_kind in ('constellation', 'system', 'system_hosted')
    union all
    select distinct
        'system' as grouping_kind
        , member_system_token as grouping_name
        , celestrak_group_order
        , 'celestrak:' || celestrak_group || ':' || member_system_token as fleet_group_code
    from cte_int__celestrak__satellite_group_membership
    where celestrak_group_kind = 'system_hosted_umbrella'
        and member_system_token is not null
)

, cte_celestrak_group_keys as ( -- one group per grouping: the first in the config's order (two titles alike: not expected)
    select
        grouping_kind
        , grouping_name
        , fleet_group_code
    from cte_celestrak_group_names
    qualify row_number() over (
        partition by grouping_kind, grouping_name
        order by celestrak_group_order, fleet_group_code
    ) = 1
)

, cte_grouping_keys as ( -- constellations and systems: the CelesTrak group, else the seed's name
    select
        def.grouping_kind as fleet_group_kind
        , case
            when def.grouping_origin = 'manual' then 'seed:' || def.grouping_name
            else coalesce(grp.fleet_group_code, 'celestrak-title:' || def.grouping_name)
        end as fleet_group_code
        , def.grouping_name as fleet_group_name
    from cte_int__xsrc__satellite_grouping_definition as def
    left join cte_celestrak_group_keys as grp
        on grp.grouping_kind = def.grouping_kind
        and grp.grouping_name = def.grouping_name
)

, cte_operator_keys as ( -- operator groups: GCAT's group code (one name per group, D-061)
    select distinct
        'operator' as fleet_group_kind
        , 'gcat:' || operator_group_code as fleet_group_code
        , operator_group_name as fleet_group_name
    from cte_int__xsrc__org_operator_group
    where operator_group_code is not null
        and operator_group_name is not null
)

, cte_fleet_groups as (
    select
        fleet_group_kind
        , fleet_group_code
        , fleet_group_name
    from cte_grouping_keys
    union all
    select
        fleet_group_kind
        , fleet_group_code
        , fleet_group_name
    from cte_operator_keys
)

, cte_final as (
    select
        cast(fleet_group_kind as varchar) as fleet_group_kind
        , cast(fleet_group_code as varchar) as fleet_group_code
        , cast(fleet_group_name as varchar) as fleet_group_name
        , {{ helper__audit_fields() }}
    from cte_fleet_groups
)

select * from cte_final
