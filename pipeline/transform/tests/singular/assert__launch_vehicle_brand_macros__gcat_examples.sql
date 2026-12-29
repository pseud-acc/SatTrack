-- Fails when the launch-vehicle brand macros (helper__derive_lv_brand, then helper__derive_lv_family_brand, D-116)
-- disagree with the expected brand for real GCAT lv.tsv vehicles (LV_Name and LV_Family as GCAT wrote them on
-- 22 Dec 2026). A brand that starts with the vehicle's own family takes the family; every other brand is kept.
with cte_gcat_examples as (
    select
        launch_vehicle_name
        , launch_vehicle_family
        , expected_brand
    from (values
        -- GCAT's variants of one base stage become the family (families page: "I consider the Thor Agena, Thor Able,
        -- and Delta II to be members of the same family")
        ('Thor Delta', 'Thor', 'Thor')
        , ('Thor Agena B', 'Thor', 'Thor')
        , ('Thorad SLV-2G Agena D', 'Thor', 'Thor')
        , ('Atlas Centaur', 'Atlas', 'Atlas')
        , ('Atlas SLV-3 Agena D', 'Atlas', 'Atlas')
        , ('Vulcan Centaur VC4S', 'Vulcan', 'Vulcan')
        , ('Mu-3S-II', 'Mu', 'Mu')
        , ('R-36O 8K69', 'R-36', 'R-36')
        , ('N-1 11A52', 'N-1', 'N-1')
        -- a brand that does not start with its family is kept, even where GCAT's family is shared or differs
        , ('Delta 7925', 'Thor', 'Delta')
        , ('Delta 4H', 'Delta4', 'Delta')
        , ('Atlas V 551', 'Atlas5', 'Atlas')
        , ('Soyuz-2-1A', 'R-7', 'Soyuz')
        , ('Vostok 8K72', 'R-7', 'Vostok')
        , ('Voskhod 11A57', 'R-7', 'Voskhod')
        , ('Tsiklon-3', 'R-36', 'Tsiklon')
        , ('Chang Zheng 3B', 'DF5', 'Chang Zheng')
        , ('Falcon 9', 'Falcon9', 'Falcon')
        , ('Falcon Heavy', 'Falcon9', 'Falcon')
        -- no family (NULL after cleaning) keeps the brand from the name alone
        , ('Thor Agena B', null, 'Thor Agena')
        , ('Falcon 9', null, 'Falcon')
    ) as t(launch_vehicle_name, launch_vehicle_family, expected_brand)
)

, cte_name_brand as (
    select
        launch_vehicle_name
        , launch_vehicle_family
        , expected_brand
        , {{ helper__derive_lv_brand('launch_vehicle_name') }} as launch_vehicle_name_brand
    from cte_gcat_examples
)

, cte_derived as (
    select
        launch_vehicle_name
        , launch_vehicle_family
        , expected_brand
        , {{ helper__derive_lv_family_brand('launch_vehicle_name_brand', 'launch_vehicle_family') }} as launch_vehicle_brand
    from cte_name_brand
)

select
    launch_vehicle_name
    , launch_vehicle_family
    , expected_brand
    , launch_vehicle_brand
from cte_derived
where launch_vehicle_brand is distinct from expected_brand
