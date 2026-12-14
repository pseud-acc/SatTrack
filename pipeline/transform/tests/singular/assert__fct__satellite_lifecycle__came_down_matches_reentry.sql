-- Fails when the lifecycle fact and the re-entry fact disagree on which standard-catalogue objects came down to Earth:
-- orbit_end_kind = 'came_down_to_earth' must hold for exactly the objects of fct__satellite_reentry with
-- flag_standard_catalogue = 1 (D-086 builds on D-064's rule; one definition of "came down" across the marts).
with cte_fct__satellite_lifecycle as (
    select
        jcat
        , orbit_end_kind
    from {{ ref('fct__satellite_lifecycle') }}
)

, cte_fct__satellite_reentry as (
    select
        jcat
        , flag_standard_catalogue
    from {{ ref('fct__satellite_reentry') }}
)

, cte_lifecycle_came_down as (
    select
        jcat
    from cte_fct__satellite_lifecycle
    where orbit_end_kind = 'came_down_to_earth'
)

, cte_reentry_standard as (
    select
        jcat
    from cte_fct__satellite_reentry
    where flag_standard_catalogue = 1
)

select
    coalesce(lc.jcat, re.jcat) as jcat
    , cast(lc.jcat is not null as integer) as flag_in_lifecycle_came_down
    , cast(re.jcat is not null as integer) as flag_in_reentry
from cte_lifecycle_came_down as lc
full outer join cte_reentry_standard as re
    on re.jcat = lc.jcat
where lc.jcat is null
    or re.jcat is null
