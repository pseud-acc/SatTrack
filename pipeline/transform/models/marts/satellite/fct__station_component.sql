-- One row per piece of a space station, with the day it joined, its weight and its size (GCAT).
with cte_int__jsr__station_component as (
    select
        jcat
        , satcat_id
        , component_name
        , sat_type
        , joined_datetime
        , mass_kg
        , total_mass_kg
        , length_m
        , diameter_m
        , _source_updated_at
    from {{ ref('int__jsr__station_component') }}
)

, cte_final as (
    select
        cast(jcat as varchar) as jcat
        , cast(satcat_id as integer) as satcat_id
        , cast(component_name as varchar) as component_name
        , cast(sat_type as varchar) as sat_type
        , cast(joined_datetime as timestamp) as joined_datetime
        , cast(mass_kg as double) as mass_kg
        , cast(total_mass_kg as double) as total_mass_kg
        , cast(length_m as double) as length_m
        , cast(diameter_m as double) as diameter_m
        , cast(_source_updated_at as timestamp) as _source_updated_at
        , {{ helper__audit_fields() }}
    from cte_int__jsr__station_component
)

select * from cte_final
