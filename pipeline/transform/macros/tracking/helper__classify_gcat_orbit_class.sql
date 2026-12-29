{#- SatTrack's five orbit classes (D-067, as helper__classify_orbit_class) from GCAT's own orbit category OpOrbit, for
    objects with no Space-Track orbit (everything that has come down). GCAT's categories and their period ranges
    (https://planet4589.org/space/gcat/web/intro/orbits.html) map onto the same edges:
    LEO: LLEO/*, LEO/* (height 80-2000 km);
    MEO: MEO, HEO, HEO/M, GTO (period 2:07-23:00);
    GEO: GEO/S (stationary: period 23:55.5-23:56.5, inclination 0-3 deg, eccentricity 0-0.01);
    GSO: every other GEO/ category (GEO/I, GEO/SI, GEO/D, GEO/ID, GEO/NS, GEO/T: period 23:00-25:00);
    VHEO: VHEO (period above 25:00).
    NULL for categories outside Earth orbit (CLO, DSO, EEO, HCO, PCO, SSE), suborbital or atmospheric ones (SO, TA,
    ATM), GCAT's '-' and NULL. -#}
{% macro helper__classify_gcat_orbit_class(op_orbit) -%}
(case
    when {{ op_orbit }} like 'LLEO%' or {{ op_orbit }} like 'LEO%' then 'LEO'
    when split_part({{ op_orbit }}, '/', 1) in ('MEO', 'HEO', 'GTO') then 'MEO'
    when {{ op_orbit }} = 'GEO/S' then 'GEO'
    when {{ op_orbit }} like 'GEO/%' then 'GSO'
    when {{ op_orbit }} = 'VHEO' then 'VHEO'
end)
{%- endmacro %}
