-- One row per GCAT programme family that leads to one satellite system (D-047), so the lifecycle mart can carry a
-- system back through time: today's primary members (int__xsrc__satellite_system_membership, named by CelesTrak or the
-- ad-hoc seed) each give their GCAT programme family, and a family whose tracked members all belong to one system
-- names that system for every payload of the family, retired or re-entered (Navstar 1, launched 1978, is GPS).
-- Hosted systems (SARSAT, the SBAS) are left out: their hosts belong to many programmes. A family shared by two
-- systems names neither.
with cte_int__xsrc__satellite_system_membership as (
    select
        satcat_id
        , satellite_system_name
        , flag_primary_system
    from {{ ref('int__xsrc__satellite_system_membership') }}
)

, cte_int__xsrc__satellite_gcat_matched as (
    select
        satcat_id
        , jcat
        , object_type
    from {{ ref('int__xsrc__satellite_gcat_matched') }}
)

, cte_int__jsr__satellite_status as (
    select
        jcat
        , satellite_program_family
        , mission_details_source
    from {{ ref('int__jsr__satellite_status') }}
)

, cte_system_program_families as ( -- the programme family of each primary system member tracked today (own payload record)
    select distinct
        sys.satellite_system_name
        , st.satellite_program_family
    from cte_int__xsrc__satellite_system_membership as sys
    inner join cte_int__xsrc__satellite_gcat_matched as sat
        on sat.satcat_id = sys.satcat_id
    inner join cte_int__jsr__satellite_status as st
        on st.jcat = sat.jcat
    where sys.flag_primary_system = 1
        and sat.object_type = 'PAYLOAD'
        and st.mission_details_source = 'own'
        and st.satellite_program_family is not null
)

, cte_families_with_one_system as (
    select
        satellite_program_family
        , any_value(satellite_system_name) as satellite_system_name
    from cte_system_program_families
    group by satellite_program_family
    having count(distinct satellite_system_name) = 1
)

, cte_final as (
    select
        satellite_program_family
        , satellite_system_name
        , {{ helper__audit_fields() }}
    from cte_families_with_one_system
)

select * from cte_final
