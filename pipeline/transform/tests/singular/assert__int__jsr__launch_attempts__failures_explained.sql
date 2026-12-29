-- Fails when an orbital launch has no outcome, or a failed one carries a GCAT failure code that none of GCAT's documented
-- codes explains (a new code, or a change in how GCAT writes them). A failure GCAT has not coded yet is allowed.
with cte_int__jsr__launch_attempts as (
    select
        launch_tag
        , launch_code
        , launch_outcome
        , launch_failure_code
        , launch_failure_meaning
    from {{ ref('int__jsr__launch_attempts') }}
)

select
    'failures_explained' as check_name
    , launch_tag
    , launch_code
    , launch_failure_code
from cte_int__jsr__launch_attempts
where launch_outcome is null
    or (launch_failure_code is not null and launch_failure_meaning is null)
