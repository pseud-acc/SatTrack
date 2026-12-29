-- Fails when a vehicle keeps a brand that starts with its own GCAT LV_Family value but differs from it (D-116): GCAT's
-- variants of one base stage (Thor Agena, Thor Delta) must count as the family's rocket (Thor), never apart.
with cte_int__jsr__launch_vehicles as (
    select
        launch_vehicle_name
        , launch_vehicle_family
        , launch_vehicle_brand
    from {{ ref('int__jsr__launch_vehicles') }}
)

select
    'brand_family_step_applied' as check_name
    , launch_vehicle_name
    , launch_vehicle_family
    , launch_vehicle_brand
from cte_int__jsr__launch_vehicles
where launch_vehicle_family is not null
    and launch_vehicle_brand <> launch_vehicle_family
    and starts_with(launch_vehicle_brand, launch_vehicle_family)
