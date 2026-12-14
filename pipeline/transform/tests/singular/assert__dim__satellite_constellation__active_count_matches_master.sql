-- Fails (D-088): a constellation's working or inactive satellite count differs from what fct__satellite_master shows for
-- its members. int__xsrc__satellite_grouping_purpose repeats the master's status rule (GCAT's Active; rocket bodies and
-- debris always Inactive, D-053; no GCAT status record = Inactive), so this keeps the two in step.
with cte_dim__satellite_constellation as (
    select
        satellite_constellation_name
        , active_satellite_count
        , inactive_satellite_count
    from {{ ref('dim__satellite_constellation') }}
)

, cte_fct__satellite_master as (
    select
        satcat_id
        , operational_status
        , satellite_constellation_name
    from {{ ref('fct__satellite_master') }}
)

, cte_master_counts as (
    select
        satellite_constellation_name
        , count(*) filter (where operational_status = 'Active') as active_satellite_count
        , count(*) filter (where operational_status <> 'Active') as inactive_satellite_count
    from cte_fct__satellite_master
    where satellite_constellation_name is not null
    group by
        satellite_constellation_name
)

select
    dim.satellite_constellation_name
    , dim.active_satellite_count
    , mst.active_satellite_count as master_active_satellite_count
    , dim.inactive_satellite_count
    , mst.inactive_satellite_count as master_inactive_satellite_count
from cte_dim__satellite_constellation as dim
left join cte_master_counts as mst
    on mst.satellite_constellation_name = dim.satellite_constellation_name
where dim.active_satellite_count <> coalesce(mst.active_satellite_count, 0)
    or dim.inactive_satellite_count <> coalesce(mst.inactive_satellite_count, 0)
