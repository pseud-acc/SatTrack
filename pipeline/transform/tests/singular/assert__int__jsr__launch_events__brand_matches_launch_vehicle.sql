-- Fails when a launch's brand differs from the brand int__jsr__launch_vehicles gives its vehicle (D-116), so the
-- history counts, the Launch vehicle filter and the vehicle dimension group rockets the same way.
with cte_int__jsr__launch_events as (
    select
        jcat
        , launch_vehicle_type
        , launch_vehicle_brand
    from {{ ref('int__jsr__launch_events') }}
)

, cte_int__jsr__launch_vehicles as (
    select
        launch_vehicle_name
        , launch_vehicle_brand
    from {{ ref('int__jsr__launch_vehicles') }}
)

select
    'brand_matches_launch_vehicle' as check_name
    , e.jcat
    , e.launch_vehicle_type
    , e.launch_vehicle_brand
    , lv.launch_vehicle_brand as launch_vehicle_list_brand
from cte_int__jsr__launch_events as e
inner join cte_int__jsr__launch_vehicles as lv
    on e.launch_vehicle_type = lv.launch_vehicle_name
where e.launch_vehicle_brand is distinct from lv.launch_vehicle_brand
