-- One row per GCAT object (satcat + satcat100k) with its GCAT parent: the object it was attached to at the start of its
-- phase (GCAT cols.html Parent), as GCAT writes it (parent_ref), as a JCAT ID (parent_jcat) and by that object's GCAT
-- satcat name (parent_gcat_name); the rule is in int__jsr__satellite_parent_name, which Full history
-- (fct__satellite_lifecycle) shares. For debris the parent is the object the piece broke off: S25730, Feng Yun 1C, for
-- the 2007 test's debris. Feeds the debris_breakups export (D-125), which names each break-up from GCAT alone.
with cte_int__jsr__satellite_parent_name as (
    select
        jcat
        , sat_type_class
        , parent_ref
        , parent_jcat
        , parent_gcat_name
    from {{ ref('int__jsr__satellite_parent_name') }}
)

, cte_final as (
    select
        cast(jcat as varchar) as jcat
        , cast(sat_type_class as varchar) as sat_type_class
        , cast(parent_ref as varchar) as parent_ref
        , cast(parent_jcat as varchar) as parent_jcat
        , cast(parent_gcat_name as varchar) as parent_gcat_name
        , {{ helper__audit_fields() }}
    from cte_int__jsr__satellite_parent_name
)

select * from cte_final
