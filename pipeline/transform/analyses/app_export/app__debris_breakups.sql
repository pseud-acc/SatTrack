-- App export: the debris_breakups dataset (docs/app-data-contract.md; decisions D-010 and D-125). Behind the Space junk
-- page's numbered break-up notes ("2007 · Feng Yun 1C: 3,572 pieces, 2,126 still in orbit"): catalogued debris grouped
-- by the break-up it came from, one record per (launch_cospar_id, separation_year), worked out by rule from GCAT alone.
-- What counts: objects of GCAT's standard catalogue whose type is debris (sat_type_class D). Components (C) are left
-- out: GCAT gives that type to parts released on purpose (lens covers, adapters, the West Ford needles of 1963-014,
-- items set loose from Salyut 7 and Mir), not to fragments of a break-up.
-- The group:
--   * launch_cospar_id: the launch part of the piece's international designator (GCAT Piece): '1999-025' from
--     '1999-025ABC'; for the old Greek-letter form, the designator without its trailing piece number ('1961 OMI' from
--     '1961 OMI 69').
--   * separation_year: the year the piece came into being as a separate object, the same entry rule as
--     history_yearly: the later of the launch (gcat_launch_date) and GCAT's separation date (first_separation_date,
--     GCAT SDate). So the 2007 Fengyun 1C test's debris dates from 2007, not from its parent's 1999 launch.
-- Only groups of at least min_debris_pieces (50) catalogued pieces are kept: the notes name the large break-ups, and a
-- smaller group is too small to label on the chart.
-- The parent, from GCAT fields only: parent_jcat is the most common GCAT Parent among the group's pieces (the object
-- each was attached to at the start of its phase, fct__satellite_parent's parent_jcat), ties broken by the lower JCAT
-- ID; null only when no piece has one. parent_name is that object's name in GCAT satcat (parent_gcat_name, GCAT Name:
-- 'Feng Yun 1C', not its current-catalogue name 'FY-1C main debris'); when GCAT gives no usable name (no parent, or a
-- parent in no GCAT catalogue), the launch's COSPAR id. parent_owner_state is the parent's owner State at launch
-- (owner_state_name, as history_yearly's owner_state); for a parent outside GCAT's standard catalogue, the pieces' most
-- common owner State. debris_pieces counts the group's catalogued pieces; debris_pieces_in_orbit those still in Earth
-- orbit now (flag_earth_orbit 1).
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/debris_breakups.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; no Space-Track field.
with cte_fct__satellite_lifecycle as (
    select
        jcat
        , cospar_id
        , sat_type_class
        , gcat_launch_date
        , first_separation_date
        , owner_state_name
        , flag_earth_orbit
    from {{ ref('fct__satellite_lifecycle') }}
)

, cte_fct__satellite_parent as (
    select
        jcat
        , parent_jcat
        , parent_gcat_name
    from {{ ref('fct__satellite_parent') }}
)

, cte_rules as ( -- the smallest group the notes name
    select
        50 as min_debris_pieces
)

, cte_debris as ( -- one row per catalogued debris piece, with its group
    select
        lc.jcat
        , coalesce(
            nullif(regexp_extract(lc.cospar_id, '^[0-9]{4}-[0-9]{3}'), '')
            , nullif(regexp_replace(lc.cospar_id, ' [0-9]+$', ''), '')
        ) as launch_cospar_id
        , year(
            case
                when lc.first_separation_date > lc.gcat_launch_date then lc.first_separation_date
                else lc.gcat_launch_date
            end
        ) as separation_year
        , par.parent_jcat
        , par.parent_gcat_name
        , lc.owner_state_name
        , lc.flag_earth_orbit
    from cte_fct__satellite_lifecycle as lc
    left join cte_fct__satellite_parent as par
        on par.jcat = lc.jcat
    where lc.sat_type_class = 'D'
)

, cte_groups as ( -- the break-ups with at least min_debris_pieces pieces
    select
        d.launch_cospar_id
        , d.separation_year
        , count(d.jcat) as debris_pieces
        , count(d.jcat) filter (where d.flag_earth_orbit = 1) as debris_pieces_in_orbit
    from cte_debris as d
    cross join cte_rules as r
    where d.launch_cospar_id is not null
        and d.separation_year is not null
    group by d.launch_cospar_id, d.separation_year, r.min_debris_pieces
    having count(d.jcat) >= r.min_debris_pieces
)

, cte_group_parents as ( -- each group's most common GCAT Parent, ties broken by the lower JCAT ID
    select
        launch_cospar_id
        , separation_year
        , parent_jcat
        , any_value(parent_gcat_name) as parent_gcat_name
    from cte_debris
    where parent_jcat is not null
    group by launch_cospar_id, separation_year, parent_jcat
    qualify row_number() over (
        partition by launch_cospar_id, separation_year
        order by count(jcat) desc, parent_jcat
    ) = 1
)

, cte_group_owner_states as ( -- each group's most common owner State at launch, for a parent outside the catalogue
    select
        launch_cospar_id
        , separation_year
        , owner_state_name
    from cte_debris
    where owner_state_name is not null
    group by launch_cospar_id, separation_year, owner_state_name
    qualify row_number() over (
        partition by launch_cospar_id, separation_year
        order by count(jcat) desc, owner_state_name
    ) = 1
)

, cte_breakups as (
    select
        g.launch_cospar_id
        , g.separation_year
        , gp.parent_jcat
        , coalesce(nullif(trim(gp.parent_gcat_name), ''), g.launch_cospar_id) as parent_name
        , case
            when parent.jcat is not null then parent.owner_state_name
            else gos.owner_state_name
        end as parent_owner_state
        , g.debris_pieces
        , g.debris_pieces_in_orbit
    from cte_groups as g
    left join cte_group_parents as gp
        on gp.launch_cospar_id = g.launch_cospar_id
        and gp.separation_year = g.separation_year
    left join cte_fct__satellite_lifecycle as parent
        on parent.jcat = gp.parent_jcat
    left join cte_group_owner_states as gos
        on gos.launch_cospar_id = g.launch_cospar_id
        and gos.separation_year = g.separation_year
)

, cte_final as (
    select
        cast(launch_cospar_id as varchar) as launch_cospar_id
        , cast(separation_year as integer) as separation_year
        , cast(parent_jcat as varchar) as parent_jcat
        , cast(parent_name as varchar) as parent_name
        , cast(parent_owner_state as varchar) as parent_owner_state
        , cast(debris_pieces as integer) as debris_pieces
        , cast(debris_pieces_in_orbit as integer) as debris_pieces_in_orbit
    from cte_breakups
)

select * from cte_final
order by launch_cospar_id, separation_year
