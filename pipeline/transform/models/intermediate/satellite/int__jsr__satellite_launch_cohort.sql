-- One row per decade of launch and broad object type, for the objects of GCAT's standard catalogue (JCAT prefix S,
-- the Space-Track catalogue): how many were launched, how many are still in orbit, how many came down to Earth and
-- how many ended another way. Behind "share still in orbit by decade of launch" (roadmap 7.5b, D-064).
-- Still in orbit is GCAT's own rule (curcols.html, DDate: "If blank, the object is still in orbit"), so it counts
-- objects orbiting other bodies and those GCAT lists as lost without a date. Left out: spurious entries and other
-- objects whose type is not payload, rocket stage, component or debris, and objects without a launch date.
with cte_int__jsr__satellite_current as (
    select
        jcat
        , sat_type
        , gcat_launch_date
        , flag_gcat_in_orbit
    from {{ ref('int__jsr__satellite_current') }}
)

, cte_int__jsr__satellite_reentry as (
    select
        jcat
    from {{ ref('int__jsr__satellite_reentry') }}
)

, cte_standard_catalogue_objects as (
    select
        c.jcat
        , cast(floor(year(c.gcat_launch_date) / 10) * 10 as integer) as launch_decade
        , left(c.sat_type, 1) as sat_type_class
        , c.flag_gcat_in_orbit
        , cast(r.jcat is not null as integer) as flag_descended_to_earth
    from cte_int__jsr__satellite_current as c
    left join cte_int__jsr__satellite_reentry as r
        on c.jcat = r.jcat
    where c.jcat like 'S%'
        and left(c.sat_type, 1) in ('P', 'R', 'C', 'D')
        and c.gcat_launch_date is not null
)

, cte_final as (
    select
        launch_decade
        , sat_type_class
        , count(jcat) as object_count
        , sum(flag_gcat_in_orbit) as in_orbit_count
        , sum(flag_descended_to_earth) as descended_to_earth_count
        , count(jcat) - sum(flag_gcat_in_orbit) - sum(flag_descended_to_earth) as other_end_count
        , {{ helper__audit_fields() }}
    from cte_standard_catalogue_objects
    group by
        launch_decade
        , sat_type_class
)

select * from cte_final
