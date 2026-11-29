-- 1:1 with the ad-hoc seed manual_operator_group (D-061): cast and clean only (the seed uses the project's names).
-- A seed is read with ref(), so it gets its import CTE (SQL-01) ahead of cte_final.
with cte_manual_operator_group as (
    select
        org_ucode
        , operator_group_code
        , operator_group_name
        , definition_note
    from {{ ref('manual_operator_group') }}
)

, cte_final as (
    select
        cast(trim(org_ucode) as varchar) as org_ucode
        , cast(trim(operator_group_code) as varchar) as operator_group_code
        , cast(nullif(trim(operator_group_name), '') as varchar) as operator_group_name
        , cast(definition_note as varchar) as definition_note
    from cte_manual_operator_group
)

select * from cte_final
