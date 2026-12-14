-- One row per GCAT Org Code, read as a `State` (GCAT: "the country or international organization which owns the
-- object", cols.html): the name a page shows for it (D-086 decisions 6 and 12).
--   * A code that resolves to a country (int__xsrc__geo_state_country) shows that country's ISO name, e.g. US ->
--     "United States", SU -> "USSR".
--   * Any other code (an international organisation such as I-ESA, a territory such as HK, or UNK) shows GCAT's own
--     English name for the organisation, never a guessed country, and flag_state_is_org = 1; the code itself when
--     GCAT gives no name.
with cte_int__jsr__org_organisations as (
    select
        org_code
        , org_display_name
        , org_display_full_name
    from {{ ref('int__jsr__org_organisations') }}
)

, cte_int__xsrc__geo_state_country as (
    select
        owner_state_code
        , owner_country
    from {{ ref('int__xsrc__geo_state_country') }}
)

, cte_state_names as (
    select
        org.org_code as state_code
        -- a GCAT name with no letters (UNK's full name is '-   -') is passed over
        , coalesce(
            cty.owner_country
            , case when regexp_matches(org.org_display_full_name, '[A-Za-z]') then org.org_display_full_name end
            , case when regexp_matches(org.org_display_name, '[A-Za-z]') then org.org_display_name end
            , org.org_code
        ) as state_name
        , cast(cty.owner_country is null as integer) as flag_state_is_org
    from cte_int__jsr__org_organisations as org
    left join cte_int__xsrc__geo_state_country as cty
        on cty.owner_state_code = org.org_code
)

, cte_final as (
    select
        state_code
        , state_name
        , flag_state_is_org
        , {{ helper__audit_fields() }}
    from cte_state_names
)

select * from cte_final
