-- One row per decade of launch and broad object type, for the objects of GCAT's standard catalogue: how many were
-- launched, how many GCAT says are still in orbit, how many came down to Earth and how many ended another way.
-- Feeds "share still in orbit by decade of launch" (roadmap 7.5b, D-064).
with cte_int__jsr__satellite_launch_cohort as (
    select
        launch_decade
        , sat_type_class
        , object_count
        , in_orbit_count
        , descended_to_earth_count
        , other_end_count
    from {{ ref('int__jsr__satellite_launch_cohort') }}
)

, cte_final as (
    select
        cast(launch_decade as integer) as launch_decade
        , cast(sat_type_class as varchar) as sat_type_class
        , cast(object_count as integer) as object_count
        , cast(in_orbit_count as integer) as in_orbit_count
        , cast(descended_to_earth_count as integer) as descended_to_earth_count
        , cast(other_end_count as integer) as other_end_count
        , {{ helper__audit_fields() }}
    from cte_int__jsr__satellite_launch_cohort
)

select * from cte_final
