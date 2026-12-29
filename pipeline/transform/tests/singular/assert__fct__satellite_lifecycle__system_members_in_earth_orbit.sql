-- Fails when a payload outside Earth orbit carries a satellite system: lifecycle_satellite_system_name is set only for
-- payloads whose GCAT orbit category (OpOrbit) is an Earth orbit (operational_orbit_class not null, by
-- helper__classify_gcat_orbit_class), so a programme family's deep-space namesake (the 1989 Galileo Jupiter probe,
-- GCAT S20298, OpOrbit EEO) never counts in its system's history.
with cte_fct__satellite_lifecycle as (
    select
        jcat
        , gcat_name
        , orbit_regime
        , operational_orbit_class
        , lifecycle_satellite_system_name
    from {{ ref('fct__satellite_lifecycle') }}
)

select
    jcat
    , gcat_name
    , orbit_regime
    , lifecycle_satellite_system_name
from cte_fct__satellite_lifecycle
where lifecycle_satellite_system_name is not null
    and operational_orbit_class is null
