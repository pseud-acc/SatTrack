-- One row per GCAT object (satcat + satcat100k), vague dates parsed, undocumented codes nulled.
-- Undocumented values become NULL here; raw values stay in staging (decided 2026-10-25).
with cte_stg__jsr__satcat as (
    select
        jcat
        , satcat_ref
        , launch_tag
        , cospar_id
        , sat_type
        , gcat_name
        , pre_launch_name
        , gcat_launch_date_raw
        , parent_ref
        , phase_end_date_raw
        , phase_status
        , phase_destination
        , owner_code
        , owner_state_code
        , manufacturer_code
        , bus
        , mass_kg
        , mass_flag
        , dry_mass_kg
        , length_m
        , diameter_m
        , span_m
        , shape
        , canonical_perigee_km
        , canonical_apogee_km
        , canonical_inclination_deg
        , orbit_type_raw
        , _source_file
        , _source_row_number
        , _source_updated_at
    from {{ ref('stg__jsr__satcat') }}
)

, cte_stg__jsr__satcat100k as (
    select
        jcat
        , satcat_ref
        , launch_tag
        , cospar_id
        , sat_type
        , gcat_name
        , pre_launch_name
        , gcat_launch_date_raw
        , parent_ref
        , phase_end_date_raw
        , phase_status
        , phase_destination
        , owner_code
        , owner_state_code
        , manufacturer_code
        , bus
        , mass_kg
        , mass_flag
        , dry_mass_kg
        , length_m
        , diameter_m
        , span_m
        , shape
        , canonical_perigee_km
        , canonical_apogee_km
        , canonical_inclination_deg
        , orbit_type_raw
        , _source_file
        , _source_row_number
        , _source_updated_at
    from {{ ref('stg__jsr__satcat100k') }}
)

, cte_gcat_objects as ( -- both catalog files, every row (deduplicated where read)
    select
        jcat
        , satcat_ref
        , launch_tag
        , cospar_id
        , sat_type
        , gcat_name
        , pre_launch_name
        , gcat_launch_date_raw
        , parent_ref
        , phase_end_date_raw
        , phase_status
        , phase_destination
        , owner_code
        , owner_state_code
        , manufacturer_code
        , bus
        , mass_kg
        , mass_flag
        , dry_mass_kg
        , length_m
        , diameter_m
        , span_m
        , shape
        , canonical_perigee_km
        , canonical_apogee_km
        , canonical_inclination_deg
        , orbit_type_raw
        , _source_file
        , _source_row_number
        , _source_updated_at
    from cte_stg__jsr__satcat
    union all by name
    select
        jcat
        , satcat_ref
        , launch_tag
        , cospar_id
        , sat_type
        , gcat_name
        , pre_launch_name
        , gcat_launch_date_raw
        , parent_ref
        , phase_end_date_raw
        , phase_status
        , phase_destination
        , owner_code
        , owner_state_code
        , manufacturer_code
        , bus
        , mass_kg
        , mass_flag
        , dry_mass_kg
        , length_m
        , diameter_m
        , span_m
        , shape
        , canonical_perigee_km
        , canonical_apogee_km
        , canonical_inclination_deg
        , orbit_type_raw
        , _source_file
        , _source_row_number
        , _source_updated_at
    from cte_stg__jsr__satcat100k
)

, cte_final as (
    select
        jcat
        , satcat_ref
        , launch_tag
        , cospar_id
        , sat_type
        , case when left(sat_type, 1) in ('P', 'R', 'C', 'D') then left(sat_type, 1) end as sat_type_class
        , gcat_name
        , pre_launch_name
        , {{ helper__parse_vague_date_columns('gcat_launch_date_raw', 'gcat_launch_date') }}
        , parent_ref
        , {{ helper__parse_vague_date_columns('phase_end_date_raw', 'phase_end_date') }}
        , case when phase_status in ('O', 'AO', 'AO IN', 'UDK', 'REL', 'DEP', 'TO', 'TOA', 'OX', 'E', 'N', 'NA', 'LEASE',
                                   'S', 'R', 'D', 'L', 'LF', 'AS', 'AR', 'AR IN', 'AL', 'AL IN', 'TX', 'F', 'AF', 'DSO',
                                   'DSA', 'DSA IN', 'LO', 'LOA', 'DK', 'GRP', 'ATT', 'TFR', 'TFR E', 'TFR IN', 'C',
                                   'EVA DP', 'EVA RP', 'REFLT', 'EO', 'EAO', 'EN', 'OI', 'OE', 'ERR')
             then phase_status end as phase_status
        , phase_destination
        , owner_code
        , owner_state_code
        , manufacturer_code
        , bus
        , mass_kg
        , cast(coalesce(mass_flag = '?', false) as integer) as flag_mass_estimated
        , dry_mass_kg
        , length_m
        , diameter_m
        , span_m
        , shape
        -- D-084: how bright the object can look, from its size alone. Standard magnitude: the visual magnitude at
        -- 1000 km range and 90 degrees phase angle (Mallama 2021). Estimated as a diffuse (Lambertian) sphere
        -- (Williams & McCue 1966; NASA ODPO, Hostetler & Cowardin 2019):
        --   m = Msun - 2.5 log10(rho * A * F(phase)) + 5 log10(range)
        -- Msun = -26.74 (the Sun's V magnitude, ODPO); rho = 0.175 (ODPO's albedo for every object);
        -- F(phase) = 2 / (3 pi^2) * (sin(phase) + (pi - phase) cos(phase)), so F(90 deg) = 2 / (3 pi^2);
        -- range = 1000 km = 1e6 m; A = GCAT Length x Diameter in m2 (the main body seen side-on, no appendages).
        -- NULL when GCAT gives no size (0 or blank), never guessed.
        , case
            when length_m > 0 and diameter_m > 0
                then round(
                    -26.74
                    - 2.5 * log10(0.175 * length_m * diameter_m * 2.0 / (3.0 * pi() * pi()))
                    + 5.0 * log10(1000000.0)
                    , 1
                )
        end as estimated_standard_magnitude
        , canonical_perigee_km
        , canonical_apogee_km
        , canonical_inclination_deg
        , orbit_type_raw
        , nullif(split_part(orbit_type_raw, '/', 1), '') as orbit_regime
        , nullif(split_part(orbit_type_raw, '/', 2), '') as orbit_subtype
        , _source_file
        , _source_updated_at
        , {{ helper__audit_fields() }}
    from cte_gcat_objects
    -- the first occurrence of a JCAT across both files wins (applies to the combined rows)
    qualify row_number() over (partition by jcat order by _source_file, _source_row_number) = 1
)

select * from cte_final
