-- Fails when an owner country set from the GCAT State is flagged as an organisation, when a TBD owner
-- with a resolvable State is still "Unknown", when an organisation owner took the State instead of its Space-Track name,
-- or when a CIS owner whose GCAT State resolves to a country kept the Space-Track name (CIS takes the State whatever
-- it is: the ISS, NORAD 25544, is CIS with State US).
with cte_int__xsrc__satellite_gcat_matched as (
    select
        canonical_satellite_id
        , spacetrack_country_code
        , owner_state_code
        , owner_country
        , flag_owner_country_is_org
        , owner_country_source
    from {{ ref('int__xsrc__satellite_gcat_matched') }}
)

, cte_int__xsrc__geo_state_country as (
    select
        owner_state_code
    from {{ ref('int__xsrc__geo_state_country') }}
)

, cte_owner_state_resolved as (
    select
        sat.canonical_satellite_id
        , sat.spacetrack_country_code
        , sat.owner_country
        , sat.flag_owner_country_is_org
        , sat.owner_country_source
        , cast(gst.owner_state_code is not null as integer) as flag_owner_state_resolved
    from cte_int__xsrc__satellite_gcat_matched as sat
    left join cte_int__xsrc__geo_state_country as gst
        on gst.owner_state_code = sat.owner_state_code
)

select
    'owner_country_rules' as check_name
    , canonical_satellite_id
    , spacetrack_country_code
    , owner_country
    , flag_owner_country_is_org
    , owner_country_source
from cte_owner_state_resolved
where (owner_country_source in ('gcat_state', 'gcat_state_tbd') and flag_owner_country_is_org = 1)
   or (owner_country_source = 'gcat_state_tbd' and spacetrack_country_code <> 'TBD')
   or (owner_country_source = 'gcat_state' and spacetrack_country_code <> 'CIS')
   or (owner_country_source = 'unknown' and spacetrack_country_code <> 'TBD')
   or (flag_owner_country_is_org = 1 and owner_country_source <> 'spacetrack_name')
   or (spacetrack_country_code = 'CIS' and flag_owner_state_resolved = 1 and owner_country_source <> 'gcat_state')
