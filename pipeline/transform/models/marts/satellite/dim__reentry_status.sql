-- One row per way an object comes down to Earth in fct__satellite_reentry: GCAT's phase status code with GCAT's own
-- description and interpretation (phases.html), and what follows from them (attached, landed, destroyed on the way
-- down). Spike, roadmap 7.5b; proposal D-064.
with cte_int__jsr__satellite_reentry_status as (
    select
        reentry_status_code
        , reentry_status_name
        , reentry_status_interpretation
        , reentry_status_externality
        , flag_attached
        , flag_landed
        , flag_destructive_reentry
        , object_count
        , catalogued_object_count
    from {{ ref('int__jsr__satellite_reentry_status') }}
)

, cte_final as (
    select
        cast(reentry_status_code as varchar) as reentry_status_code
        , cast(reentry_status_name as varchar) as reentry_status_name
        , cast(reentry_status_interpretation as varchar) as reentry_status_interpretation
        , cast(reentry_status_externality as varchar) as reentry_status_externality
        , cast(flag_attached as integer) as flag_attached
        , cast(flag_landed as integer) as flag_landed
        , cast(flag_destructive_reentry as integer) as flag_destructive_reentry
        , cast(object_count as integer) as object_count
        , cast(catalogued_object_count as integer) as catalogued_object_count
        , {{ helper__audit_fields() }}
    from cte_int__jsr__satellite_reentry_status
)

select * from cte_final
