-- App export: the fleet_names dataset (docs/app-data-contract.md; decisions D-010 and D-120 decision 11, as built).
-- One record per name each fleet has had, keyed by (fleet_group_kind, fleet_group_code, fleet_group_name): every
-- constellation and satellite system (D-047) and every operator group (D-061), by the key its publisher keeps when only
-- the name changes (CelesTrak's group code, GCAT's operator group code), with the fleet's current name on the same
-- record and when the name was first and last seen (UTC). The app answers the address a former name made
-- (/fleets/<old slug>, /fleets/operator/<old slug>) with a 301 to the current one (app/core/fleet_redirects.py).
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/fleet_names.schema.json. Sources: CelesTrak's group codes and titles (credited, D-026), GCAT's
-- organisation codes and names (cited); no Space-Track field.
with cte_dim__fleet_group_name as (
    select
        fleet_group_kind
        , fleet_group_code
        , fleet_group_name
        , current_fleet_group_name
        , flag_current_name
        , first_seen_at
        , last_seen_at
    from {{ ref('dim__fleet_group_name') }}
)

, cte_final as (
    select
        cast(fleet_group_kind as varchar) as fleet_group_kind
        , cast(fleet_group_code as varchar) as fleet_group_code
        , cast(fleet_group_name as varchar) as fleet_group_name
        , cast(current_fleet_group_name as varchar) as current_fleet_group_name
        , cast(flag_current_name as integer) as flag_current_name
        , strftime(first_seen_at, '%Y-%m-%dT%H:%M:%S') as first_seen_at
        , strftime(last_seen_at, '%Y-%m-%dT%H:%M:%S') as last_seen_at
    from cte_dim__fleet_group_name
)

select * from cte_final
order by fleet_group_kind, fleet_group_code, fleet_group_name
