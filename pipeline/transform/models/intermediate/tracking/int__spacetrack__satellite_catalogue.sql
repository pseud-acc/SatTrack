-- Tracking unit: one row per on-orbit object in the Space-Track GP feed, with the derived orbit class.
-- orbit_class: SatTrack's five classes by period, with GCAT's edges (D-067); flag_highly_elliptical: GCAT's MEO/HEO
-- eccentricity boundary (0.50), at any period. GCAT OpOrbit stays a separate detail.
with cte_stg__spacetrack__gp as (
    select
        satcat_id
        , object_name
        , object_id
        , object_type
        , country_code
        , launch_date
        , launch_site
        , epoch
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
        , element_set_no
        , ephemeris_type
        , classification_type
        , semimajor_axis
        , orbital_period
        , apoapsis
        , periapsis
        , rcs_size
        , tle_line_1
        , tle_line_2
        , _loaded_at
    from {{ ref('stg__spacetrack__gp') }}
)

, cte_final as (
    select
        satcat_id
        , object_name
        , object_id
        , object_type
        , country_code
        , launch_date
        , launch_site
        , epoch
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
        , element_set_no
        , ephemeris_type
        , classification_type
        , semimajor_axis
        , orbital_period
        , apoapsis
        , periapsis
        , rcs_size
        , tle_line_1
        , tle_line_2
        , {{ helper__classify_orbit_class('orbital_period', 'eccentricity', 'inclination') }} as orbit_class
        , case when eccentricity >= 0.50 then 1 else 0 end as flag_highly_elliptical
        , date_diff('second', epoch, _loaded_at) / 86400.0 as tle_age_days
        , _loaded_at
        , {{ helper__audit_fields() }}
    from cte_stg__spacetrack__gp
)

select * from cte_final
