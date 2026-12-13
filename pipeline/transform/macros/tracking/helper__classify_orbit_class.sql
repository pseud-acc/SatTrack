{#- SatTrack's 5-class orbit rule (D-067, 29 Nov 2026; before that the live app's rule, ported 2026-10-25).
    Classes are decided by the period, in minutes; first match wins:
      LEO: period < 128 (a circular orbit of 128 min is about 2,035 km up; an orbit that short cannot have an
           eccentricity of 0.25 or more without meeting the Earth, so the old "and e < 0.25" was never decisive);
      GEO: mean motion 0.99-1.01 rev/day, e < 0.01, i < 1 deg;
      GSO: period 1380-1500, i.e. 23:00 to 25:00, GCAT's window for near-synchronous orbits (GEO/NS and GEO/D,
           https://planet4589.org/space/gcat/web/intro/orbits.html). It was 0.97-1.03 x 1436 (1392.92-1479.08);
      MEO: 128 <= period < 1380;
      HEO: anything slower than 25:00: "High Earth orbit", beyond geosynchronous (GCAT calls these VHEO, "Very High
           Earth Orbit", "Above 25:00"). Not "highly elliptical": a stretched orbit is classed by its period. -#}
{% macro helper__classify_orbit_class(period, ecc, mean_motion, inc) -%}
(case
    when {{ period }} is null then null
    when {{ period }} < 128 then 'LEO'
    when {{ mean_motion }} between 0.99 and 1.01 and {{ ecc }} < 0.01 and {{ inc }} < 1 then 'GEO'
    when {{ period }} between 1380 and 1500 then 'GSO'
    when {{ period }} < 1380 then 'MEO'
    else 'HEO'
end)
{%- endmacro %}
