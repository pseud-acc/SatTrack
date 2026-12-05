-- App export: the reentry_summary dataset (docs/app-data-contract.md; decisions D-010 and D-064, roadmap 7.5b).
-- One record per year of descent, broad object type (P payload, R rocket stage, C component, D debris) and GCAT
-- status code (with GCAT's name and interpretation of it): how many objects of GCAT's standard catalogue (the Space-Track catalogue) came down to Earth on
-- their own (not attached to or inside another object), and the median number of days from launch to descent.
-- Behind "re-entries per year by kind", "how they came down" and "time in orbit". Landings are flag_landed = 1.
-- Keyed by (descent_year, sat_type_class, reentry_status_code). Left out: objects without a readable descent date,
-- and GCAT's few spurious entries (no broad type).
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/reentry_summary.schema.json. Source: GCAT (J. McDowell), CC BY 4.0; no Space-Track field.
with cte_fct__satellite_reentry as (
    select
        jcat
        , flag_standard_catalogue
        , sat_type_class
        , reentry_status_code
        , descent_date
        , days_from_launch_to_descent
    from {{ ref('fct__satellite_reentry') }}
)

, cte_dim__reentry_status as (
    select
        reentry_status_code
        , reentry_status_name
        , reentry_status_interpretation
        , flag_attached
        , flag_landed
    from {{ ref('dim__reentry_status') }}
)

, cte_per_year as (
    select
        year(f.descent_date) as descent_year
        , f.sat_type_class
        , f.reentry_status_code
        , d.reentry_status_name
        , d.reentry_status_interpretation
        , d.flag_landed
        , count(f.jcat) as object_count
        , median(f.days_from_launch_to_descent) as median_days_from_launch_to_descent
    from cte_fct__satellite_reentry as f
    inner join cte_dim__reentry_status as d
        on f.reentry_status_code = d.reentry_status_code
    where f.flag_standard_catalogue = 1
        and d.flag_attached = 0
        and f.descent_date is not null
        and f.sat_type_class is not null
    group by
        year(f.descent_date)
        , f.sat_type_class
        , f.reentry_status_code
        , d.reentry_status_name
        , d.reentry_status_interpretation
        , d.flag_landed
)

, cte_final as (
    select
        cast(descent_year as integer) as descent_year
        , cast(sat_type_class as varchar) as sat_type_class
        , cast(reentry_status_code as varchar) as reentry_status_code
        , cast(reentry_status_name as varchar) as reentry_status_name
        , cast(reentry_status_interpretation as varchar) as reentry_status_interpretation
        , cast(flag_landed as integer) as flag_landed
        , cast(object_count as integer) as object_count
        , cast(round(median_days_from_launch_to_descent) as integer) as median_days_from_launch_to_descent
    from cte_per_year
)

select * from cte_final
order by descent_year, sat_type_class, reentry_status_code
