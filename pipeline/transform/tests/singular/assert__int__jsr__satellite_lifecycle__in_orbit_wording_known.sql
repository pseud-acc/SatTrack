-- Warns when an object GCAT has in orbit (DDate blank, not "Lost") carries a status wording the flag_earth_orbit rule
-- in int__jsr__satellite_lifecycle does not know (D-086 decision 11, D-064's guard), so a new GCAT wording is seen at
-- the next run and never silently counted, or not counted, as Earth orbit.
-- Known: "In Earth orbit", "Docked with <object>", "Attached to <object>" (Earth orbit when the host is), and the
-- wordings for orbits and surfaces beyond Earth seen in GCAT's Current Catalog on 27 Nov 2026 (never Earth orbit).
{{ config(severity='warn') }}
with cte_int__jsr__satellite_lifecycle as (
    select
        jcat
        , current_status
        , orbit_end_kind
    from {{ ref('int__jsr__satellite_lifecycle') }}
)

select
    jcat
    , current_status
from cte_int__jsr__satellite_lifecycle
where orbit_end_kind = 'in_orbit'
    and current_status <> 'In Earth orbit'
    and current_status not like 'Docked with %'
    and current_status not like 'Attached to %'
    and current_status not in (
        'In solar orbit'
        , 'In Mars orbit'
        , 'In lunar orbit'
        , 'In Venus orbit'
        , 'In Mercury orbit'
        , 'In Jupiter orbit'
        , 'In Saturn orbit'
        , 'In Ceres orbit'
        , 'In SEL1 orbit'
        , 'In SEL2 orbit'
        , 'In EML2 orbit'
        , 'Operating on Mars surface'
        , 'Operating on lunar surface'
    )
