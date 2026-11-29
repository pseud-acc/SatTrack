-- The re-entry status code is derived from the wording of GCAT's Current Catalog. Where GCAT's main catalogue lists
-- the same (last) phase, its own Status code must agree: a failure means GCAT changed its wording or the rule is wrong.
with cte_int__jsr__satellite_reentry as (
    select
        jcat
        , reentry_status_code
        , current_status
        , descent_date
        , descent_date_precision
    from {{ ref('int__jsr__satellite_reentry') }}
)

, cte_int__jsr__satellite_catalogue as (
    select
        jcat
        , phase_status
        , phase_end_date
        , phase_end_date_precision
    from {{ ref('int__jsr__satellite_catalogue') }}
)

select
    r.jcat
    , r.current_status
    , r.reentry_status_code
    , c.phase_status
from cte_int__jsr__satellite_reentry as r
inner join cte_int__jsr__satellite_catalogue as c
    on r.jcat = c.jcat
    and r.descent_date = c.phase_end_date
    and r.descent_date_precision = c.phase_end_date_precision
where c.phase_status in ('S', 'R', 'D', 'L', 'LF', 'AS', 'AR', 'AR IN', 'AL', 'AL IN')
    and c.phase_status != r.reentry_status_code
