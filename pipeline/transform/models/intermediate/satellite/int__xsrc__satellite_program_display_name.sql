-- One row per GCAT programme (psatcat `Program`): the name pages show for it across all of history (D-086, owner's
-- decisions 1 and 10, 11 Dec 2026). Membership is GCAT's; the name is CelesTrak's by a majority rule, so GCAT's
-- "Flock" shows as "PlanetScope". No hand-kept list.
--   * Tracked members: payloads with their own GCAT payload record (mission_details_source = 'own') that are in the
--     Space-Track GP feed (int__xsrc__satellite_gcat_matched), with the CelesTrak constellation the tracker gives them
--     (int__xsrc__satellite_constellation; none for most).
--   * A programme with tracked members takes the constellation name more than half of them carry; with no such name,
--     GCAT's family name (so the first Iridiums, 27 tracked and none named, stay "Iridium" while "Iridium Next" shows
--     as "Iridium NEXT").
--   * A programme with no tracked members (all came down, or never numbered) takes its family's name: the
--     constellation name more than half of the family's tracked members carry, else GCAT's family name.
--   * A programme with no family (no leading letters) is shown by the programme itself.
with cte_int__jsr__satellite_status as (
    select
        jcat
        , satellite_program
        , satellite_program_family
        , mission_details_source
    from {{ ref('int__jsr__satellite_status') }}
)

, cte_int__xsrc__satellite_gcat_matched as (
    select
        satcat_id
        , jcat
    from {{ ref('int__xsrc__satellite_gcat_matched') }}
)

, cte_int__xsrc__satellite_constellation as (
    select
        satcat_id
        , satellite_constellation_name
    from {{ ref('int__xsrc__satellite_constellation') }}
)

, cte_programs as ( -- every programme GCAT names, with its family (a programme has one family by construction)
    select
        satellite_program
        , max(satellite_program_family) as satellite_program_family
    from cte_int__jsr__satellite_status
    where mission_details_source = 'own'
        and satellite_program is not null
    group by
        satellite_program
)

, cte_tracked_members as ( -- own payload records in the GP feed, with their CelesTrak constellation if any
    select
        sta.jcat
        , sta.satellite_program
        , sta.satellite_program_family
        , con.satellite_constellation_name
    from cte_int__jsr__satellite_status as sta
    inner join cte_int__xsrc__satellite_gcat_matched as gp
        on gp.jcat = sta.jcat
    left join cte_int__xsrc__satellite_constellation as con
        on con.satcat_id = gp.satcat_id
    where sta.mission_details_source = 'own'
        and sta.satellite_program is not null
)

, cte_program_name_shares as ( -- per tracked member: is its constellation name carried by more than half its programme?
    select
        satellite_program
        , satellite_constellation_name
        , cast(
            satellite_constellation_name is not null
            and count(*) over (partition by satellite_program, satellite_constellation_name) * 2
                > count(*) over (partition by satellite_program)
            as integer
        ) as flag_majority
    from cte_tracked_members
)

, cte_program_majority as ( -- per programme: tracked members, and the constellation name more than half carry
    select
        satellite_program
        , count(*) as tracked_member_count
        , max(satellite_constellation_name) filter (where flag_majority = 1) as majority_constellation_name
    from cte_program_name_shares
    group by
        satellite_program
)

, cte_family_name_shares as ( -- per tracked member: is its constellation name carried by more than half its family?
    select
        satellite_program_family
        , satellite_constellation_name
        , cast(
            satellite_constellation_name is not null
            and count(*) over (partition by satellite_program_family, satellite_constellation_name) * 2
                > count(*) over (partition by satellite_program_family)
            as integer
        ) as flag_majority
    from cte_tracked_members
    where satellite_program_family is not null
)

, cte_family_majority as ( -- per family: the constellation name more than half of its tracked members carry
    select
        satellite_program_family
        , max(satellite_constellation_name) filter (where flag_majority = 1) as majority_constellation_name
    from cte_family_name_shares
    group by
        satellite_program_family
)

, cte_display_names as (
    select
        prg.satellite_program
        , prg.satellite_program_family
        , coalesce(pm.tracked_member_count, 0) as tracked_member_count
        , case
            when pm.tracked_member_count > 0 and pm.majority_constellation_name is not null
                then pm.majority_constellation_name
            when pm.tracked_member_count > 0
                then coalesce(prg.satellite_program_family, prg.satellite_program)
            when fm.majority_constellation_name is not null
                then fm.majority_constellation_name
            else coalesce(prg.satellite_program_family, prg.satellite_program)
        end as satellite_program_display_name
        , case
            when pm.tracked_member_count > 0 and pm.majority_constellation_name is not null
                then 'celestrak_program_majority'
            when pm.tracked_member_count > 0
                then 'gcat_family'
            when fm.majority_constellation_name is not null
                then 'celestrak_family_majority'
            else 'gcat_family'
        end as satellite_program_display_name_source
    from cte_programs as prg
    left join cte_program_majority as pm
        on pm.satellite_program = prg.satellite_program
    left join cte_family_majority as fm
        on fm.satellite_program_family = prg.satellite_program_family
)

, cte_final as (
    select
        satellite_program
        , satellite_program_family
        , tracked_member_count
        , satellite_program_display_name
        , satellite_program_display_name_source
        , {{ helper__audit_fields() }}
    from cte_display_names
)

select * from cte_final
