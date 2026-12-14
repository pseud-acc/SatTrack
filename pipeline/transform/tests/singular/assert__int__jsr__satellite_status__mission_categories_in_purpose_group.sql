{{ config(severity='warn') }}
-- Warns, never fails (D-088, D-037 emails it): a GCAT mission category code that helper__classify_purpose_group names
-- in no purpose group, so its satellites fall into 'Other' by default. Two places are checked: every code a satellite
-- carries (first or second in GCAT's Category), and every code on GCAT's own category list (pcols.html, landed in
-- stg__jsr__gcat_code_labels), so a code GCAT documents is seen before the first satellite uses it.
-- The fix is one line in the macro: add the code to a group (or to the named 'Other' line).
with cte_int__jsr__satellite_status as (
    select
        jcat
        , mission_category_list
        , mission_details_source
    from {{ ref('int__jsr__satellite_status') }}
)

, cte_stg__jsr__gcat_code_labels as (
    select
        label_domain
        , gcat_code
    from {{ ref('stg__jsr__gcat_code_labels') }}
)

, cte_satellite_codes as ( -- own payload records only: inherited lists repeat their parent's
    select
        jcat
        , unnest(mission_category_list) as mission_category_code
    from cte_int__jsr__satellite_status
    where mission_details_source = 'own'
)

, cte_codes_in_satellite_data as (
    select
        'in_satellite_data' as check_name
        , mission_category_code
        , count(distinct jcat) as satellite_count
    from cte_satellite_codes
    group by
        mission_category_code
)

, cte_codes_on_gcat_list as (
    select
        'on_gcat_category_list' as check_name
        , gcat_code as mission_category_code
        , cast(null as bigint) as satellite_count
    from cte_stg__jsr__gcat_code_labels
    where label_domain = 'mission_category'
)

, cte_codes as (
    select
        check_name
        , mission_category_code
        , satellite_count
    from cte_codes_in_satellite_data
    union all
    select
        check_name
        , mission_category_code
        , satellite_count
    from cte_codes_on_gcat_list
)

select
    check_name
    , mission_category_code
    , satellite_count
from cte_codes
where {{ helper__classify_purpose_group('mission_category_code', unnamed='null') }} is null
