-- One row per satellite with a name radio operators use for it (D-126 decision 3), e.g. SO-50 for SAUDISAT 1C.
--   1. AMSAT's listing name without its mode, "SO-50 [FM]" -> SO-50 (the listing with the most reports, then A to Z);
--   2. else the OSCAR-style designation (two letters, a hyphen, a number) in the name CelesTrak's `amateur` group gives the
--      satellite, at its start or in brackets.
-- A satellite with neither has no row, and keeps its catalogue name. The group is never a constellation or system (D-047).
with cte_int__amsat__radio_listing as (
    select
        amsat_listing_display_name
        , satcat_id
        , heard_report_count
        , telemetry_report_count
        , crew_active_report_count
        , not_heard_report_count
    from {{ ref('int__amsat__radio_listing') }}
)

, cte_stg__celestrak__gp_group_member as (
    select
        celestrak_group
        , satcat_id
        , object_name
    from {{ ref('stg__celestrak__gp_group_member') }}
)

, cte_stg__celestrak__group_config as (
    select
        celestrak_group
        , celestrak_group_kind
    from {{ ref('stg__celestrak__group_config') }}
)

, cte_candidate_names as ( -- each satellite's names, AMSAT's ahead of CelesTrak's
    select
        satcat_id
        , nullif(trim(regexp_replace(amsat_listing_display_name, '\s*\[[^\]]*\]\s*$', '')), '') as radio_satellite_name
        , 'amsat' as radio_satellite_name_source
        , 1 as source_rank
        , heard_report_count + telemetry_report_count + crew_active_report_count + not_heard_report_count as report_count
    from cte_int__amsat__radio_listing
    where satcat_id is not null

    union all

    select
        mem.satcat_id
        , nullif(regexp_extract(upper(mem.object_name), '(?:^|\()([A-Z]{2}-[0-9]{1,3})(?:\)|\s|$)', 1), '')
            as radio_satellite_name
        , 'celestrak_amateur' as radio_satellite_name_source
        , 2 as source_rank
        , 0 as report_count
    from cte_stg__celestrak__gp_group_member as mem
    inner join cte_stg__celestrak__group_config as cfg
        on cfg.celestrak_group = mem.celestrak_group
    where cfg.celestrak_group_kind = 'amateur'
        and mem.satcat_id is not null
)

, cte_ranked_names as (
    select
        satcat_id
        , radio_satellite_name
        , radio_satellite_name_source
        , row_number() over (
            partition by satcat_id
            order by source_rank, report_count desc, radio_satellite_name
        ) as name_rank
    from cte_candidate_names
    where radio_satellite_name is not null
)

, cte_final as (
    select
        cast(satcat_id as integer) as satcat_id
        , cast(radio_satellite_name as varchar) as radio_satellite_name
        , cast(radio_satellite_name_source as varchar) as radio_satellite_name_source
        , {{ helper__audit_fields() }}
    from cte_ranked_names
    where name_rank = 1
)

select * from cte_final
