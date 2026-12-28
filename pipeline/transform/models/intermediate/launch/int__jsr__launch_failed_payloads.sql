-- One row per payload on an orbital launch that never reached orbit (GCAT failed-to-orbit catalog, SatType P).
-- A JCAT that GCAT gives to more than one row (a key typo: F01824 and F01834, Nov 2026) keeps its first row in the
-- file; mh__stg__jsr__ftocat__pk_unique reports the others.
with cte_stg__jsr__ftocat as (
    select
        jcat
        , launch_tag
        , cospar_id
        , sat_type
        , gcat_name
        , pre_launch_name
        , owner_code
        , owner_state_code
        , manufacturer_code
        , bus
        , mass_kg
        , mass_flag
        , _source_updated_at
        , _source_row_number
    from {{ ref('stg__jsr__ftocat') }}
)

, cte_final as (
    select
        jcat
        , launch_tag
        , cospar_id
        , sat_type
        , gcat_name
        , pre_launch_name
        , owner_code
        , owner_state_code
        , manufacturer_code
        , bus
        , mass_kg
        , mass_flag
        , _source_updated_at
        , {{ helper__audit_fields() }}
    from cte_stg__jsr__ftocat
    where left(sat_type, 1) = 'P'
    qualify row_number() over (partition by jcat order by _source_row_number) = 1
)

select * from cte_final
