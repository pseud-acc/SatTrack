-- One row per GCAT phase status code that int__jsr__satellite_reentry uses, with GCAT's own wording for it (the
-- status table of phases.html, parsed at ingestion) and how many objects carry it (roadmap 7.5b, D-064).
with cte_stg__jsr__gcat_phase_status as (
    select
        phase_status
        , phase_status_description
        , phase_status_interpretation
        , phase_status_externality
    from {{ ref('stg__jsr__gcat_phase_status') }}
)

, cte_int__jsr__satellite_reentry as (
    select
        jcat
        , flag_standard_catalogue
        , reentry_status_code
    from {{ ref('int__jsr__satellite_reentry') }}
)

, cte_objects_per_status as (
    select
        reentry_status_code
        , count(jcat) as object_count
        , sum(flag_standard_catalogue) as catalogued_object_count
    from cte_int__jsr__satellite_reentry
    group by reentry_status_code
)

, cte_final as (
    select
        s.phase_status as reentry_status_code
        , s.phase_status_description as reentry_status_name
        , s.phase_status_interpretation as reentry_status_interpretation
        , s.phase_status_externality as reentry_status_externality
        -- GCAT's externality: Free, or attached to a parent (External) or inside it (Internal)
        , cast(s.phase_status_externality in ('External', 'Internal') as integer) as flag_attached
        , cast(s.phase_status in ('L', 'LF', 'AL', 'AL IN') as integer) as flag_landed
        -- GCAT phases.html: "for Earth reentries S, L and LF indicate no significant ablation, while D and R imply
        -- destructive reentry ablation and breakup"; GCAT does not say for the attached codes
        , case
            when s.phase_status in ('R', 'D') then 1
            when s.phase_status in ('S', 'L', 'LF') then 0
        end as flag_destructive_reentry
        , o.object_count
        , o.catalogued_object_count
        , {{ helper__audit_fields() }}
    from cte_stg__jsr__gcat_phase_status as s
    inner join cte_objects_per_status as o
        on s.phase_status = o.reentry_status_code
)

select * from cte_final
