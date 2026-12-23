-- Fails when a launch site still says 'At sea' or has no location country on a sea rule (D-113), or when a sea site
-- named after a country has no country key, so a sea launch always counts under a country the app can filter on.
with cte_int__jsr__launch_sites as (
    select
        site_code
        , site_location_method
        , site_location_country
        , site_location_country_sk
    from {{ ref('int__jsr__launch_sites') }}
)

select
    'sea_sites_take_a_country' as check_name
    , site_code
    , site_location_method
    , site_location_country
    , site_location_country_sk
from cte_int__jsr__launch_sites
where site_location_country = 'At sea'
   or (site_location_method in ('launch_cruise', 'at_sea') and site_location_country is null)
   or (
       site_location_method in ('launch_cruise', 'at_sea')
       and site_location_country <> 'Unknown'
       and site_location_country_sk is null
   )
