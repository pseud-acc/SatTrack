-- Fails (D-061): an operator group whose seed rows give it more than one name. Every row that moves a UCode into a
-- group must agree on the group's name (or leave it empty), so the name never depends on which row is read first.
with cte_stg__sattrack__manual_operator_group as (
    select
        operator_group_code
        , operator_group_name
    from {{ ref('stg__sattrack__manual_operator_group') }}
)

select
    operator_group_code
    , count(distinct operator_group_name) as group_names
    , string_agg(distinct operator_group_name, ', ' order by operator_group_name) as operator_group_names
from cte_stg__sattrack__manual_operator_group
where operator_group_name is not null
group by
    operator_group_code
having count(distinct operator_group_name) > 1
