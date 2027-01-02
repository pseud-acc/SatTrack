-- One row per piece of a space station, with the day it joined, its weight and its size, from GCAT's satellite and auxiliary
-- catalogues (the auxiliary one lists the pieces that never had a US catalogue number).
--   * A piece: a payload (type starting P) that GCAT types as a module (sixth letter M) or a fitted structure (C, the truss and
--     the wings), or a payload with the catalogue number of such a module (Skylab's airlock, docking adapter and telescope).
--     Ships that visit are typed V, and laboratories carried by a Space Shuttle S, so neither is here, except
--     a shuttle's load that stayed attached (ATT: Mir's docking module).
--   * joined_datetime: the end of the piece's first phase when that phase ended by docking, berthing or being attached (DK, GRP,
--     ATT); otherwise its start, for a first piece and for pieces launched already joined.
--   * GCAT warns that its auxiliary numbers "may now refer to different objects", so nothing may keep one: a piece is found by
--     its name (component_name) and the day it joined.
with cte_stg__jsr__satcat as (
    select
        jcat
        , satcat_ref
        , sat_type
        , gcat_name
        , phase_status
        , phase_start_date_raw
        , phase_end_date_raw
        , mass_kg
        , total_mass_kg
        , length_m
        , diameter_m
        , _source_updated_at
    from {{ ref('stg__jsr__satcat') }}
)

, cte_stg__jsr__auxcat as (
    select
        jcat
        , satcat_ref
        , sat_type
        , gcat_name
        , phase_status
        , phase_start_date_raw
        , phase_end_date_raw
        , mass_kg
        , total_mass_kg
        , length_m
        , diameter_m
        , _source_updated_at
    from {{ ref('stg__jsr__auxcat') }}
)

, cte_catalogues as (
    select
        jcat
        , satcat_ref
        , sat_type
        , gcat_name
        , phase_status
        , phase_start_date_raw
        , phase_end_date_raw
        , mass_kg
        , total_mass_kg
        , length_m
        , diameter_m
        , _source_updated_at
    from cte_stg__jsr__satcat
    union all
    select
        jcat
        , satcat_ref
        , sat_type
        , gcat_name
        , phase_status
        , phase_start_date_raw
        , phase_end_date_raw
        , mass_kg
        , total_mass_kg
        , length_m
        , diameter_m
        , _source_updated_at
    from cte_stg__jsr__auxcat
)

, cte_payloads as (
    select
        jcat
        , satcat_ref
        , sat_type
        , gcat_name
        , phase_status
        , {{ helper__parse_vague_date_columns('phase_start_date_raw', 'phase_start_datetime') }}
        , {{ helper__parse_vague_date_columns('phase_end_date_raw', 'phase_end_datetime') }}
        , mass_kg
        , total_mass_kg
        , length_m
        , diameter_m
        , _source_updated_at
        , coalesce(substr(sat_type, 6, 1) in ('M', 'C') or (substr(sat_type, 6, 1) = 'S' and phase_status = 'ATT'), false) as is_station_type
    from cte_catalogues
    where sat_type like 'P%'
)

, cte_module_numbers as (
    select distinct satcat_ref
    from cte_payloads
    where is_station_type
        and regexp_matches(satcat_ref, '^[0-9]+$')
)

, cte_final as (
    select
        pay.jcat
        , try_cast(num.satcat_ref as integer) as satcat_id
        , pay.gcat_name as component_name
        , pay.sat_type
        , case when pay.phase_status in ('DK', 'GRP', 'ATT') then coalesce(pay.phase_end_datetime, pay.phase_start_datetime)
            else pay.phase_start_datetime end as joined_datetime
        , pay.mass_kg
        , pay.total_mass_kg
        , pay.length_m
        , pay.diameter_m
        , pay._source_updated_at
        , {{ helper__audit_fields() }}
    from cte_payloads as pay
    left join cte_module_numbers as num
        on num.satcat_ref = pay.satcat_ref
    where pay.is_station_type
        or num.satcat_ref is not null
)

select * from cte_final
