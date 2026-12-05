-- One row per GCAT object that has come down to Earth (re-entered, deorbited, landed, or did so attached to or inside
-- another object), from GCAT's Current Catalog: when, how (dim__reentry_status), where if GCAT says, and how long
-- after launch. The re-entry history fact (roadmap 7.5b, D-064). Objects of GCAT's standard catalogue (the Space-Track
-- catalogue) have flag_standard_catalogue = 1 and, once numbered, satcat_id; GCAT's auxiliary objects (spent stages
-- that never got a number, cargo, parts that came down attached) have neither.
-- GCAT's programme (satellite_program, and its family) comes from int__jsr__satellite_status by jcat: a payload's own,
-- or for a stage, part or debris the programme of the payload its GCAT Parent chain leads to (as in
-- fct__satellite_master); null when GCAT gives none.
with cte_int__jsr__satellite_reentry as (
    select
        jcat
        , satcat_id
        , satcat_ref
        , flag_standard_catalogue
        , cospar_id
        , gcat_name
        , sat_type
        , sat_type_class
        , gcat_launch_date
        , gcat_launch_date_precision
        , first_separation_date
        , first_separation_date_precision
        , reentry_status_code
        , current_status
        , flag_reentry_status_uncertain
        , descent_date
        , descent_date_start
        , descent_date_end
        , descent_date_precision
        , days_from_launch_to_descent
        , days_from_separation_to_descent
        , descent_location
        , descent_longitude
        , descent_latitude
        , flag_descent_location_uncertain
        , current_owner_code
        , current_owner_state_code
        , gcat_updated_at
    from {{ ref('int__jsr__satellite_reentry') }}
)

, cte_int__jsr__satellite_status as (
    select
        jcat
        , satellite_program
        , satellite_program_family
    from {{ ref('int__jsr__satellite_status') }}
)

, cte_reentry_with_program as (
    select
        r.jcat
        , r.satcat_id
        , r.satcat_ref
        , r.flag_standard_catalogue
        , r.cospar_id
        , r.gcat_name
        , r.sat_type
        , r.sat_type_class
        , r.gcat_launch_date
        , r.gcat_launch_date_precision
        , r.first_separation_date
        , r.first_separation_date_precision
        , r.reentry_status_code
        , r.current_status
        , r.flag_reentry_status_uncertain
        , r.descent_date
        , r.descent_date_start
        , r.descent_date_end
        , r.descent_date_precision
        , r.days_from_launch_to_descent
        , r.days_from_separation_to_descent
        , r.descent_location
        , r.descent_longitude
        , r.descent_latitude
        , r.flag_descent_location_uncertain
        , r.current_owner_code
        , r.current_owner_state_code
        , r.gcat_updated_at
        , s.satellite_program
        , s.satellite_program_family
    from cte_int__jsr__satellite_reentry as r
    left join cte_int__jsr__satellite_status as s
        on r.jcat = s.jcat
)

, cte_final as (
    select
        cast(jcat as varchar) as jcat
        , cast(satcat_id as integer) as satcat_id
        , cast(satcat_ref as varchar) as satcat_ref
        , cast(flag_standard_catalogue as integer) as flag_standard_catalogue
        , cast(cospar_id as varchar) as cospar_id
        , cast(gcat_name as varchar) as gcat_name
        , cast(sat_type as varchar) as sat_type
        , cast(sat_type_class as varchar) as sat_type_class
        , cast(gcat_launch_date as timestamp) as gcat_launch_date
        , cast(gcat_launch_date_precision as varchar) as gcat_launch_date_precision
        , cast(first_separation_date as timestamp) as first_separation_date
        , cast(first_separation_date_precision as varchar) as first_separation_date_precision
        , cast(reentry_status_code as varchar) as reentry_status_code
        , cast(current_status as varchar) as current_status
        , cast(flag_reentry_status_uncertain as integer) as flag_reentry_status_uncertain
        , cast(descent_date as timestamp) as descent_date
        , cast(descent_date_start as timestamp) as descent_date_start
        , cast(descent_date_end as timestamp) as descent_date_end
        , cast(descent_date_precision as varchar) as descent_date_precision
        , cast(days_from_launch_to_descent as integer) as days_from_launch_to_descent
        , cast(days_from_separation_to_descent as integer) as days_from_separation_to_descent
        , cast(descent_location as varchar) as descent_location
        , cast(descent_longitude as double) as descent_longitude
        , cast(descent_latitude as double) as descent_latitude
        , cast(flag_descent_location_uncertain as integer) as flag_descent_location_uncertain
        , cast(current_owner_code as varchar) as current_owner_code
        , cast(current_owner_state_code as varchar) as current_owner_state_code
        , cast(satellite_program as varchar) as satellite_program
        , cast(satellite_program_family as varchar) as satellite_program_family
        , cast(gcat_updated_at as timestamp) as gcat_updated_at
        , {{ helper__audit_fields() }}
    from cte_reentry_with_program
)

select * from cte_final
