-- One row per GCAT launch site, with both country fields (decided 2026-10-25), and the dim__country key of the location country:
--   site_state            = the responsible state (GCAT StateCode), named from GCAT's country-like orgs;
--   site_location_country = where the site physically is: country of the nearest pinned GeoNames city to the
--                           GCAT coordinates. Astronomical-polity states (e.g. LUNA) give that body. A sea site (GCAT
--                           type LC, launch cruise, or > 150 km from any city whose name says ocean/sea) takes the
--                           country of the state responsible for its operator (GCAT sites Parent -> orgs StateCode,
--                           else the site's StateCode; int__jsr__launch_site_states), else 'Unknown' (D-113, replacing
--                           'At sea'); site_location_method still tells sea sites apart.
--   Every country is named and keyed the same way: a current ISO 3166-1 alpha-2 code by its current pycountry name and
--   a current country's key before a former one's; a former ISO 3166-3 country (alpha-4, e.g. SUHH) by GCAT's matched
--   name ('USSR') and the former country's key. So GCAT's 'USA' and the nearest city's 'United States' are one country.
--   site_location_country_sk = that country's country_sk (int__pycountry__geo_countries); NULL off Earth or unresolved.
with cte_int__jsr__launch_site_states as (
    select
        site_code
        , site_ucode
        , site_type
        , site_state_code
        , site_short_name
        , site_name
        , site_short_name_en
        , site_latitude
        , site_longitude
        , site_location
        , site_operator_code
        , site_start_date_raw
        , site_stop_date_raw
        , site_state
        , flag_site_state_astronomical_polity
        , site_operator_country_iso_code
        , site_operator_country_matched_name
        , _source_updated_at
    from {{ ref('int__jsr__launch_site_states') }}
)

, cte_stg__geonames__cities as (
    select
        geonameid
        , city_name
        , iso_alpha2
        , latitude
        , longitude
    from {{ ref('stg__geonames__cities') }}
)

, cte_stg__pycountry__iso_countries as (
    select
        iso_alpha2
        , country_name
        , country_common_name
        , flag_historic
    from {{ ref('stg__pycountry__iso_countries') }}
)

, cte_int__pycountry__geo_countries as (
    select
        country_sk
        , iso_alpha2
        , iso_alpha4
        , flag_historic
    from {{ ref('int__pycountry__geo_countries') }}
)

, cte_site_nearest_city as ( -- nearest pinned GeoNames city to each site with coordinates
    select
        s.site_code
        , c.iso_alpha2
        , c.city_name
        , {{ helper__calculate_haversine_km('s.site_latitude', 's.site_longitude', 'c.latitude', 'c.longitude') }} as km
    from cte_int__jsr__launch_site_states as s
    cross join cte_stg__geonames__cities as c
    where s.site_latitude is not null and s.site_longitude is not null
    qualify row_number() over (partition by s.site_code order by km, c.geonameid) = 1
)

, cte_current_country_names as (
    select
        iso_alpha2
        , coalesce(country_common_name, country_name) as country_name
    from cte_stg__pycountry__iso_countries
    where flag_historic = 0
)

, cte_country_key_by_alpha2 as ( -- one country key per alpha-2 code: a current country before a former one
    select
        iso_alpha2
        , country_sk
    from cte_int__pycountry__geo_countries
    qualify row_number() over (partition by iso_alpha2 order by flag_historic, country_sk) = 1
)

, cte_former_country_key_by_alpha4 as ( -- one country key per former country (ISO 3166-3 alpha-4), e.g. SUHH -> SUN-H
    select
        iso_alpha4
        , iso_alpha2
        , country_sk
    from cte_int__pycountry__geo_countries
    where flag_historic = 1 and iso_alpha4 is not null
    qualify row_number() over (partition by iso_alpha4 order by country_sk) = 1
)

, cte_sites_located as ( -- each site with its responsible state and how its location country is decided
    select
        s.*
        , n.iso_alpha2 as nearest_iso_alpha2
        , n.city_name as nearest_city
        , n.km as nearest_km
        , case
            when s.flag_site_state_astronomical_polity = 1 then 'astronomical_polity'
            when s.site_type = 'LC' then 'launch_cruise'
            when n.km > 150 and (s.site_name ilike '%ocean%' or s.site_name ilike '%sea%') then 'at_sea'
            when n.iso_alpha2 is not null then 'nearest_city'
            else 'no_coordinates'
        end as site_location_method
    from cte_int__jsr__launch_site_states as s
    left join cte_site_nearest_city as n using (site_code)
)

, cte_sites_location_code as ( -- the ISO code the location country is named from: the nearest city's on land, the
    -- operator's state's at sea (D-113), none off Earth or without coordinates
    select
        c.*
        , case
            when c.site_location_method = 'nearest_city' then c.nearest_iso_alpha2
            when c.site_location_method in ('launch_cruise', 'at_sea') then c.site_operator_country_iso_code
        end as location_iso_code
    from cte_sites_located as c
)

, cte_final as (
    select
        c.site_code
        , c.site_ucode
        , c.site_type
        , c.site_short_name
        , c.site_name
        , coalesce(c.site_short_name_en, c.site_short_name) as site_display_name
        , c.site_latitude
        , c.site_longitude
        , c.site_location
        , c.site_operator_code
        , c.site_state_code
        , c.site_state
        , case c.site_location_method
            when 'astronomical_polity' then c.site_state
            when 'launch_cruise' then coalesce(iso.country_name, c.site_operator_country_matched_name, 'Unknown')
            when 'at_sea' then coalesce(iso.country_name, c.site_operator_country_matched_name, 'Unknown')
            else iso.country_name
        end as site_location_country
        , case
            when c.site_location_method = 'nearest_city' then c.nearest_iso_alpha2
            else coalesce(ck.iso_alpha2, fk.iso_alpha2)
        end as site_location_iso_alpha2
        , coalesce(ck.country_sk, fk.country_sk) as site_location_country_sk
        , c.site_location_method
        , c.nearest_city
        , round(c.nearest_km, 1) as nearest_city_km
        , {{ helper__parse_vague_date_columns('c.site_start_date_raw', 'site_start_date') }}
        , cast(c.site_stop_date_raw is null or c.site_stop_date_raw = '*' as integer) as flag_site_active
        , c._source_updated_at
        , {{ helper__audit_fields() }}
    from cte_sites_location_code as c
    left join cte_current_country_names as iso on iso.iso_alpha2 = c.location_iso_code
    left join cte_country_key_by_alpha2 as ck on ck.iso_alpha2 = c.location_iso_code
    left join cte_former_country_key_by_alpha4 as fk on fk.iso_alpha4 = c.location_iso_code
)

select * from cte_final
