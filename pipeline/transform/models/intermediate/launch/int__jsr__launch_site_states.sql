-- One row per GCAT launch site with its responsible state and the state responsible for its operator, each as GCAT
-- names it (D-113). GCAT sites StateCode names "the nation-state, IGO or other polity with responsibility for the
-- launch site"; sites Parent names "the organization operating the launch site", whose orgs StateCode names the
-- polity responsible for that organisation. The operator's country is the country its state resolves to through
-- int__xsrc__geo_state_country; when the Parent names no GCAT org (e.g. the compound USN/NASA) or its state resolves
-- to no country, the site's own state is used; when neither resolves, none. int__jsr__launch_sites names and keys it.
with cte_stg__jsr__sites as (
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
        , _source_updated_at
    from {{ ref('stg__jsr__sites') }}
)

, cte_int__jsr__org_organisations as (
    select
        org_code
        , org_state_code
        , org_display_name
        , org_type
    from {{ ref('int__jsr__org_organisations') }}
)

, cte_int__xsrc__geo_state_country as (
    select
        owner_state_code
        , owner_country
        , owner_country_codes
    from {{ ref('int__xsrc__geo_state_country') }}
)

, cte_site_states as ( -- each site's own state and its operator's state, with the country each resolves to
    select
        s.*
        , st.org_display_name as site_state
        , cast(coalesce(st.org_type, '') like '%AP%' as integer) as flag_site_state_astronomical_polity
        , op.org_state_code as site_operator_state_code
        , op_cty.owner_country as operator_state_country
        , op_cty.owner_country_codes[1] as operator_state_iso_code
        , st_cty.owner_country as site_state_country
        , st_cty.owner_country_codes[1] as site_state_iso_code
    from cte_stg__jsr__sites as s
    left join cte_int__jsr__org_organisations as st on st.org_code = s.site_state_code
    left join cte_int__jsr__org_organisations as op on op.org_code = s.site_operator_code
    left join cte_int__xsrc__geo_state_country as op_cty on op_cty.owner_state_code = op.org_state_code
    left join cte_int__xsrc__geo_state_country as st_cty on st_cty.owner_state_code = s.site_state_code
)

, cte_final as (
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
        , site_operator_state_code
        , case
            when operator_state_iso_code is not null then operator_state_iso_code
            else site_state_iso_code
        end as site_operator_country_iso_code
        , case
            when operator_state_iso_code is not null then operator_state_country
            else site_state_country
        end as site_operator_country_matched_name
        , case
            when operator_state_iso_code is not null then 'operator_state'
            when site_state_iso_code is not null then 'site_state'
            else 'unresolved'
        end as site_operator_country_method
        , _source_updated_at
        , {{ helper__audit_fields() }}
    from cte_site_states
)

select * from cte_final
