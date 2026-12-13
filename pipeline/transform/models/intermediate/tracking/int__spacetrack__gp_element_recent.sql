-- Tracking unit: the GP element sets the last runs kept (D-087 part (a)), one row per GP_ID, whose epoch falls in
-- the window fct__gp_element_history holds (var gp_element_history_days; 90 days, owner 13 Dec 2026). A GP_ID kept
-- twice (possible after a failed run) keeps its first run's row: the values are Space-Track's and do not change.
with cte_stg__orbit_history__spacetrack_gp as (
    select
        satcat_id
        , gp_id
        , epoch
        , creation_date
        , apoapsis
        , periapsis
        , semimajor_axis
        , orbital_period
        , mean_motion
        , eccentricity
        , inclination
        , ra_of_asc_node
        , arg_of_pericenter
        , mean_anomaly
        , bstar
        , mean_motion_dot
        , mean_motion_ddot
        , rev_at_epoch
        , _run_id
        , flag_from_gp_history
    from {{ ref('stg__orbit_history__spacetrack_gp') }}
)

, cte_in_window as (
    select
        satcat_id
        , gp_id
        , epoch
        , creation_date
        , apoapsis
        , periapsis
        , semimajor_axis
        , orbital_period
        , mean_motion
        , eccentricity
        , inclination
        , ra_of_asc_node
        , arg_of_pericenter
        , mean_anomaly
        , bstar
        , mean_motion_dot
        , mean_motion_ddot
        , rev_at_epoch
        , _run_id
        , flag_from_gp_history
    from cte_stg__orbit_history__spacetrack_gp
    where
        gp_id is not null
        and epoch >= (now() at time zone 'UTC') - to_days({{ var('gp_element_history_days') }})
)

, cte_first_kept as (
    select
        satcat_id
        , gp_id
        , epoch
        , creation_date
        , apoapsis
        , periapsis
        , semimajor_axis
        , orbital_period
        , mean_motion
        , eccentricity
        , inclination
        , ra_of_asc_node
        , arg_of_pericenter
        , mean_anomaly
        , bstar
        , mean_motion_dot
        , mean_motion_ddot
        , rev_at_epoch
        , _run_id
        , flag_from_gp_history
    from cte_in_window
    qualify row_number() over (partition by gp_id order by _run_id, satcat_id) = 1
)

, cte_final as (
    select
        satcat_id
        , gp_id
        , epoch
        , creation_date
        , apoapsis
        , periapsis
        , semimajor_axis
        , orbital_period
        , mean_motion
        , eccentricity
        , inclination
        , ra_of_asc_node
        , arg_of_pericenter
        , mean_anomaly
        , bstar
        , mean_motion_dot
        , mean_motion_ddot
        , rev_at_epoch
        , _run_id
        , flag_from_gp_history
        , {{ helper__audit_fields() }}
    from cte_first_kept
)

select * from cte_final
