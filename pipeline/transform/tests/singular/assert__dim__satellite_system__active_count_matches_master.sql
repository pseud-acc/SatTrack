-- Fails (D-088): a system's working or inactive satellite count differs from what fct__satellite_master shows for
-- its members. int__xsrc__satellite_grouping_purpose repeats the master's status rule (GCAT's Active; rocket bodies and
-- debris always Inactive, D-053; no GCAT status record = Inactive), so this keeps the two in step.
with cte_dim__satellite_system as (
    select
        satellite_system_name
        , active_satellite_count
        , inactive_satellite_count
    from {{ ref('dim__satellite_system') }}
)

, cte_fct__satellite_master as (
    select
        satcat_id
        , operational_status
    from {{ ref('fct__satellite_master') }}
)

, cte_fct__satellite_system as (
    select
        satcat_id
        , satellite_system_name
    from {{ ref('fct__satellite_system') }}
)

, cte_master_counts as (
    select
        mem.satellite_system_name
        , count(*) filter (where mst.operational_status = 'Active') as active_satellite_count
        , count(*) filter (where mst.operational_status <> 'Active') as inactive_satellite_count
    from cte_fct__satellite_system as mem
    inner join cte_fct__satellite_master as mst
        on mst.satcat_id = mem.satcat_id
    group by
        mem.satellite_system_name
)

select
    dim.satellite_system_name
    , dim.active_satellite_count
    , mst.active_satellite_count as master_active_satellite_count
    , dim.inactive_satellite_count
    , mst.inactive_satellite_count as master_inactive_satellite_count
from cte_dim__satellite_system as dim
left join cte_master_counts as mst
    on mst.satellite_system_name = dim.satellite_system_name
where dim.active_satellite_count <> coalesce(mst.active_satellite_count, 0)
    or dim.inactive_satellite_count <> coalesce(mst.inactive_satellite_count, 0)
