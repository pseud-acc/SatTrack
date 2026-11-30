{#- SatTrack's five orbit classes (D-067), by period, with GCAT's edges (https://planet4589.org/space/gcat/web/intro/orbits.html)
    as the codes the app's filter shows (owner, 30 Nov 2026); the app looks up NASA Earth Observatory's full names
    ("Catalog of Earth Satellite Orbits"). First match wins:
    GEO, Geostationary orbit: GCAT GEO/S, period 23:55.5-23:56.5 (1435.5-1436.5 min), inclination 0-3 deg, eccentricity 0-0.01 (ends included);
    LEO, Low Earth orbit: period below 127 min (GCAT LEO "Up to 2:07");
    MEO, Medium Earth orbit: 127 min up to 1380 min (GCAT MEO/HEO "2:07 - 23:00");
    GSO, Geosynchronous orbit: 1380 to 1500 min (GCAT GEO/D, GEO/NS "23:00 - 25:00", both ends);
    VHEO, Very high Earth orbit: above 1500 min (GCAT VHEO "Above 25:00").
    NULL when the period is NULL. A NULL inclination or eccentricity can't be geostationary, so it goes by period alone. -#}
{% macro helper__classify_orbit_class(period, ecc, inc) -%}
(case
    when {{ period }} is null then null
    when {{ period }} between 1435.5 and 1436.5 and {{ inc }} <= 3 and {{ ecc }} <= 0.01 then 'GEO'
    when {{ period }} < 127 then 'LEO'
    when {{ period }} < 1380 then 'MEO'
    when {{ period }} <= 1500 then 'GSO'
    else 'VHEO'
end)
{%- endmacro %}
