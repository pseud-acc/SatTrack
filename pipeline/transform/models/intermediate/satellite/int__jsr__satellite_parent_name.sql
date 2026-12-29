-- One row per GCAT object (satcat + satcat100k, as int__jsr__satellite_parent_payload) with its GCAT parent: the
-- object it was attached to at the start of its phase (GCAT cols.html: Parent is "the 'parent object' which the object
-- is attached to at the start of the phase"), as GCAT writes it (parent_ref), as a JCAT ID (parent_jcat) and by that
-- object's GCAT satcat name (parent_gcat_name). For debris the parent is the object the piece broke off: S25730, Feng
-- Yun 1C, for the 2007 test's debris. The satcat name, not the current catalogue's, because GCAT renames a broken
-- parent there ('FY-1C main debris'). parent_gcat_name is null when the parent is a central body or in no ingested
-- GCAT catalogue. Feeds fct__satellite_parent (the debris_breakups export, D-125) and fct__satellite_lifecycle (Full
-- history carries the parent, owner 25 Dec 2026), so both name a parent by one rule.
with cte_int__jsr__satellite_parent_payload as (
    select
        jcat
        , sat_type_class
        , parent_ref
        , parent_jcat
    from {{ ref('int__jsr__satellite_parent_payload') }}
)

, cte_int__jsr__satellite_catalogue as (
    select
        jcat
        , gcat_name
    from {{ ref('int__jsr__satellite_catalogue') }}
)

, cte_parent_names as ( -- the parent's own GCAT satcat name, when GCAT catalogues the parent
    select
        obj.jcat
        , obj.sat_type_class
        , obj.parent_ref
        , obj.parent_jcat
        , par.gcat_name as parent_gcat_name
    from cte_int__jsr__satellite_parent_payload as obj
    left join cte_int__jsr__satellite_catalogue as par
        on par.jcat = obj.parent_jcat
)

, cte_final as (
    select
        cast(jcat as varchar) as jcat
        , cast(sat_type_class as varchar) as sat_type_class
        , cast(parent_ref as varchar) as parent_ref
        , cast(parent_jcat as varchar) as parent_jcat
        , cast(parent_gcat_name as varchar) as parent_gcat_name
        , {{ helper__audit_fields() }}
    from cte_parent_names
)

select * from cte_final
