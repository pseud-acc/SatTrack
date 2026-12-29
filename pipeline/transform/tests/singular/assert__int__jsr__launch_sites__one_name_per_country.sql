-- Fails when one country key carries two location-country names (e.g. GCAT's 'USA' beside pycountry's 'United
-- States'), so a country can never be counted twice on the launch pages (D-113).
with cte_int__jsr__launch_sites as (
    select
        site_location_country
        , site_location_country_sk
    from {{ ref('int__jsr__launch_sites') }}
)

, cte_names_per_key as (
    select
        site_location_country_sk
        , count(distinct site_location_country) as n_names
        , string_agg(distinct site_location_country, ' | ') as names
    from cte_int__jsr__launch_sites
    where site_location_country_sk is not null
    group by site_location_country_sk
)

select
    'one_name_per_country' as check_name
    , site_location_country_sk
    , n_names
    , names
from cte_names_per_key
where n_names > 1
