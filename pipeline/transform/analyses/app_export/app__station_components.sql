-- App export: the station_components dataset (docs/app-data-contract.md; decision D-156).
-- One record per piece of a space station, keyed by component_name and joined_datetime: GCAT's auxiliary catalogue numbers may
-- come to mean other objects, so none is published.
with cte_fct__station_component as (
    select
        jcat
        , satcat_id
        , component_name
        , joined_datetime
        , mass_kg
        , total_mass_kg
        , length_m
        , diameter_m
        , _source_updated_at
    from {{ ref('fct__station_component') }}
)

, cte_numbered as ( -- one record per key
    select
        jcat
        , satcat_id
        , component_name
        , joined_datetime
        , mass_kg
        , total_mass_kg
        , length_m
        , diameter_m
        , _source_updated_at
    from cte_fct__station_component
    where component_name is not null
        and joined_datetime is not null
    qualify row_number() over (
        partition by component_name, joined_datetime
        order by jcat desc
    ) = 1
)

, cte_final as (
    select
        cast(component_name as varchar) as component_name
        , cast(satcat_id as integer) as satcat_id
        , strftime(joined_datetime, '%Y-%m-%dT%H:%M:%S') as joined_datetime
        , cast(mass_kg as double) as mass_kg
        , cast(total_mass_kg as double) as total_mass_kg
        , cast(length_m as double) as length_m
        , cast(diameter_m as double) as diameter_m
        , strftime(_source_updated_at, '%Y-%m-%dT%H:%M:%S') as gcat_updated_at
    from cte_numbered
)

select * from cte_final
order by component_name, joined_datetime
