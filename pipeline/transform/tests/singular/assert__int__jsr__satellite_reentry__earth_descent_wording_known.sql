-- Warns when GCAT's Current Catalog gives an ended object a status that reads like a descent to Earth but that the
-- rule in int__jsr__satellite_reentry does not know, so new wording is noticed instead of silently left out.
-- Known and left out on purpose: a carrier with a deep space catalogue number ("/D01180").
{{ config(severity='warn') }}
with cte_int__jsr__satellite_current as (
    select
        jcat
        , current_status
        , descent_date_precision
    from {{ ref('int__jsr__satellite_current') }}
)

, cte_int__jsr__satellite_reentry as (
    select
        jcat
    from {{ ref('int__jsr__satellite_reentry') }}
)

select
    c.jcat
    , c.current_status
from cte_int__jsr__satellite_current as c
left join cte_int__jsr__satellite_reentry as r
    on c.jcat = r.jcat
where r.jcat is null
    and c.descent_date_precision is not null
    and not regexp_matches(c.current_status, '/D\d{5}')
    and c.current_status not like 'In %'
    and (
        c.current_status ilike '%earth%'
        or c.current_status ilike '%reenter%'
        or c.current_status ilike '%re-enter%'
        or c.current_status ilike '%deorbit%'
        or c.current_status ilike '%suborbital%'
        or c.current_status ilike '%landed attached%'
        or c.current_status ilike '%landed inside%'
    )
