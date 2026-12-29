-- Fails when a launch in GCAT's launch log (one row per payload) is missing from the launch list, or the two give it a
-- different launch code. Both are GCAT's, but the log is rebuilt from the list on its own schedule, so a few may differ
-- for a day: fails above 10.
{{ config(severity='error', warn_if='>0', error_if='>10') }}
with cte_int__jsr__launch_events as (
    select distinct
        launch_tag
        , launch_code
    from {{ ref('int__jsr__launch_events') }}
    where launch_category in ('O', 'D')
)

, cte_int__jsr__launch_attempts as (
    select
        launch_tag
        , launch_code
    from {{ ref('int__jsr__launch_attempts') }}
)

select
    'agrees_with_launch_log' as check_name
    , e.launch_tag
    , e.launch_code as launch_log_code
    , l.launch_code as launch_list_code
from cte_int__jsr__launch_events as e
left join cte_int__jsr__launch_attempts as l
    on e.launch_tag = l.launch_tag
where l.launch_tag is null
    or e.launch_code is distinct from l.launch_code
