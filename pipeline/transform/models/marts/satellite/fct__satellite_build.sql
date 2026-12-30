-- One row per GCAT object: which launch took it up, who built it and on what model, its weight without fuel, its size and
-- shape, and the orbit GCAT lists for it (D-138). From the main catalogue alone, for objects in orbit and gone alike:
-- fct__satellite_master has these for the objects in Space-Track's element sets only. Keyed by jcat.
with cte_int__jsr__satellite_catalogue as (
    select
        jcat
        , launch_tag
        , manufacturer_code
        , bus
        , dry_mass_kg
        , length_m
        , diameter_m
        , span_m
        , shape
        , canonical_perigee_km
        , canonical_apogee_km
        , canonical_inclination_deg
    from {{ ref('int__jsr__satellite_catalogue') }}
)

, cte_final as (
    select
        cast(jcat as varchar) as jcat
        , cast(launch_tag as varchar) as launch_tag
        , cast(manufacturer_code as varchar) as manufacturer_code
        , cast(bus as varchar) as bus
        , cast(dry_mass_kg as double) as dry_mass_kg
        , cast(length_m as double) as length_m
        , cast(diameter_m as double) as diameter_m
        , cast(span_m as double) as span_m
        , cast(shape as varchar) as shape
        , cast(canonical_perigee_km as double) as canonical_perigee_km
        , cast(canonical_apogee_km as double) as canonical_apogee_km
        , cast(canonical_inclination_deg as double) as canonical_inclination_deg
        , {{ helper__audit_fields() }}
    from cte_int__jsr__satellite_catalogue
)

select * from cte_final
