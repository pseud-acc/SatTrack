-- Warns when one GCAT programme family takes two different CelesTrak constellation names (D-086 decision 10's revisit
-- trigger). The rule splits a family by programme on purpose; on 27 Nov 2026 only Iridium splits, and there one
-- programme keeps GCAT's family name, so it does not show here. Two CelesTrak names in one family means CelesTrak
-- now divides a GCAT family, which the owner should see before pages rename its history.
{{ config(severity='warn') }}
with cte_int__xsrc__satellite_program_display_name as (
    select
        satellite_program_family
        , satellite_program_display_name
        , satellite_program_display_name_source
    from {{ ref('int__xsrc__satellite_program_display_name') }}
)

select
    satellite_program_family
    , count(distinct satellite_program_display_name) as celestrak_name_count
    , string_agg(distinct satellite_program_display_name, ', ') as celestrak_names
from cte_int__xsrc__satellite_program_display_name
where satellite_program_display_name_source <> 'gcat_family'
    and satellite_program_family is not null
group by
    satellite_program_family
having count(distinct satellite_program_display_name) > 1
