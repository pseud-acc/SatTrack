{{
    config(
        materialized='incremental',
        incremental_strategy='delete+insert',
        unique_key=['fleet_group_kind', 'fleet_group_code', 'fleet_group_name'],
        on_schema_change='append_new_columns',
        full_refresh=false
    )
}}
-- Every name each fleet has had (D-120 decision 11, as built: rename redirects): one row per fleet key and name, kept
-- from run to run. The pipeline's only model that carries state: every other model is rebuilt from the day's sources.
--   * Each run, every fleet in int__xsrc__fleet_group_identity marks its current name seen: a name not seen before is
--     added (first_seen_* = this run), a name seen before keeps its first_seen_* and moves its last_seen_* to this run.
--   * Nothing is ever deleted or rewritten otherwise: a fleet renamed, or gone, keeps every row it had, so each address
--     it ever had can still be answered. full_refresh=false: `dbt build --full-refresh` leaves the table as it is.
--   * Fail closed: the table lives in the warehouse with the enrichment unit's models. A failed unit is put back from
--     the live warehouse (run_pipeline.restore_unit_from_live), and a failed run is never promoted, so an error leaves
--     the table as the last good run left it.
--   * Deterministic: the rows depend only on the names each run saw, in order. Every row a run touches carries the
--     same timestamp, so the latest run's names are those with the largest last_seen_at.
-- The first run (no table yet) starts the history from that run's names.
with cte_int__xsrc__fleet_group_identity as (
    select
        fleet_group_kind
        , fleet_group_code
        , fleet_group_name
    from {{ ref('int__xsrc__fleet_group_identity') }}
)

{% if is_incremental() %}
, cte_previous_runs as ( -- the names kept so far
    select
        fleet_group_kind
        , fleet_group_code
        , fleet_group_name
        , first_seen_at
        , first_seen_run_id
    from {{ this }}
)
{% endif %}

, cte_this_run as (
    select
        cast({{ dbt.current_timestamp() }} at time zone 'UTC' as timestamp) as seen_at
        , cast('{{ env_var("SATTRACK_RUN_ID", "manual") }}' as varchar) as seen_run_id
)

, cte_seen_names as ( -- this run's names; a name seen before keeps when it was first seen
    select
        idn.fleet_group_kind
        , idn.fleet_group_code
        , idn.fleet_group_name
{%- if is_incremental() %}
        , coalesce(prev.first_seen_at, run.seen_at) as first_seen_at
        , coalesce(prev.first_seen_run_id, run.seen_run_id) as first_seen_run_id
{%- else %}
        , run.seen_at as first_seen_at
        , run.seen_run_id as first_seen_run_id
{%- endif %}
        , run.seen_at as last_seen_at
        , run.seen_run_id as last_seen_run_id
    from cte_int__xsrc__fleet_group_identity as idn
    cross join cte_this_run as run
{%- if is_incremental() %}
    left join cte_previous_runs as prev
        on prev.fleet_group_kind = idn.fleet_group_kind
        and prev.fleet_group_code = idn.fleet_group_code
        and prev.fleet_group_name = idn.fleet_group_name
{%- endif %}
)

, cte_final as (
    select
        cast(fleet_group_kind as varchar) as fleet_group_kind
        , cast(fleet_group_code as varchar) as fleet_group_code
        , cast(fleet_group_name as varchar) as fleet_group_name
        , cast(first_seen_at as timestamp) as first_seen_at
        , cast(first_seen_run_id as varchar) as first_seen_run_id
        , cast(last_seen_at as timestamp) as last_seen_at
        , cast(last_seen_run_id as varchar) as last_seen_run_id
        , {{ helper__audit_fields() }}
    from cte_seen_names
)

select * from cte_final
