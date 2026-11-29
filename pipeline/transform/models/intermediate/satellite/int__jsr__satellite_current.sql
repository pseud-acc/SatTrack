-- One row per GCAT object from the Current Catalog (all object types), with its identity, launch date, first
-- separation date, current status and descent date (the re-entry models read these; spike 7.5b, proposal D-064).
-- A JCAT that GCAT gives to more than one row keeps its first row in GCAT's file order; the later rows are dropped
-- (D-060, the rule of D-002). E.g. S100518 and S100519 on 29 Nov 2026: first Starlink 38323 and 38370, then reused for
-- the Electron 101 kick stage and stage 2. The staging check mh__stg__jsr__currentcat__pk_unique reports them (warn)
-- and fails the build above 10 such JCATs.
with cte_stg__jsr__currentcat as (
    select
        jcat
        , satcat_ref
        , cospar_id
        , activity_type
        , sat_type
        , gcat_name
        , gcat_launch_date_raw
        , parent_ref
        , current_owner_code
        , current_owner_state_code
        , first_separation_date_raw
        , current_status
        , descent_date_raw
        , _source_updated_at
        , _source_row_number
    from {{ ref('stg__jsr__currentcat') }}
)

, cte_first_row_per_jcat as ( -- a repeated JCAT keeps its first row in the source file
    select
        jcat
        , satcat_ref
        , cospar_id
        , activity_type
        , sat_type
        , gcat_name
        , gcat_launch_date_raw
        , parent_ref
        , current_owner_code
        , current_owner_state_code
        , first_separation_date_raw
        , current_status
        , descent_date_raw
        , _source_updated_at
    from cte_stg__jsr__currentcat
    qualify row_number() over (partition by jcat order by _source_row_number) = 1
)

, cte_final as (
    select
        jcat
        , satcat_ref
        , cospar_id
        , case when activity_type in ('A', 'C', 'D', 'P', 'R', 'Z') then activity_type end as activity_type
        , sat_type
        , gcat_name
        , {{ helper__parse_vague_date_columns('gcat_launch_date_raw', 'gcat_launch_date') }}
        , parent_ref
        , current_owner_code
        , current_owner_state_code
        , {{ helper__parse_vague_date_columns('first_separation_date_raw', 'first_separation_date') }}
        , current_status
        , {{ helper__parse_vague_date_columns('descent_date_raw', 'descent_date') }}
        -- GCAT curcols.html: DDate "If blank, the object is still in orbit."
        , cast(descent_date_raw is null as integer) as flag_gcat_in_orbit
        , _source_updated_at
        , {{ helper__audit_fields() }}
    from cte_first_row_per_jcat
)

select * from cte_final
