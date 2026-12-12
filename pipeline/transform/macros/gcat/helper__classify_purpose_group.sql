{#- GCAT mission category code -> SatTrack purpose group (D-088): nine groups the owner set on 12 Dec 2026. One code in,
    one group out; first match wins. A code no line names gets `unnamed` ('Other' by default, so a code GCAT adds later
    never breaks a build); the warn test assert__int__jsr__satellite_status__mission_categories_in_purpose_group passes
    `unnamed='null'` to list such codes. NULL in, NULL out. Code meanings: GCAT's category table,
    https://planet4589.org/space/gcat/web/cat/pcols.html (landed in stg__jsr__gcat_code_labels). -#}
{% macro helper__classify_purpose_group(code, unnamed="'Other'") -%}
(case
    when {{ code }} is null then null
    when {{ code }} in ('COM') then 'Communications'
    when {{ code }} in ('NAV') then 'Navigation'
    when {{ code }} in ('IMG', 'IMG-R', 'EOSCI') then 'Earth observation'
    when {{ code }} in ('MET', 'MET-RO') then 'Weather'
    when {{ code }} in ('AST', 'SCI', 'BIO', 'MGRAV', 'GEOD', 'PLAN') then 'Science'
    when {{ code }} in ('TECH', 'EDU', 'CAL') then 'Technology'
    when {{ code }} in ('SIG', 'EW', 'WEAPON', 'TARG') then 'Defence'
    when {{ code }} in ('SS') then 'Human spaceflight'
    when {{ code }} in ('INF', 'MISC', 'RB', 'RV') then 'Other'
    else {{ unnamed }}
end)
{%- endmacro %}
