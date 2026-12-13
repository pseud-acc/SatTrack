-- Tracking unit: one row per object in the Space-Track GP feed, with the one element set the app propagates (D-091,
-- roadmap 4.3). CelesTrak's SupGP set is used in place of Space-Track's GP set only when precedence is on
-- (var supgp_precedence_enabled), the SupGP set is newer than the GP set's epoch, and its position at its own epoch is
-- within var supgp_max_position_difference_km of the GP set's position propagated to that epoch. Otherwise GP.
--
-- Positions use SGP4's secular terms (Vallado et al. 2006, "Revisiting Spacetrack Report #3", sgp4init: un-Kozai
-- mean motion, the J2/J4 rates of mean anomaly, perigee and node, and the first-order BSTAR drag term cc1; WGS-72
-- constants), first order in eccentricity, without SGP4's periodic terms (they nearly cancel between two sets of one
-- orbit). Checked against the sgp4 library on 12,495 real SupGP/GP pairs (13 Dec 2026): 99% within 0.25 km of sgp4's
-- distance; the same accept/reject decision as sgp4 for 12,492 of them at 25 km (D-091 Evidence).
--
-- Several SupGP rows for one object (CelesTrak: "multiple sources" or "multiple epochs"): among those that pass, the
-- latest epoch at or before the download wins (SupGP "is fitted from the current epoch forward"); when every epoch is
-- later, the earliest; then the lower fit RMS, then data source, file and row by name and number.
with cte_int__spacetrack__satellite_catalogue as (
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
        , orbit_class
        , tle_age_days
        , _loaded_at
    from {{ ref('int__spacetrack__satellite_catalogue') }}
)

, cte_stg__celestrak__supgp as (
    select
        supgp_file
        , satcat_id
        , epoch
        , mean_motion
        , eccentricity
        , inclination
        , ra_of_asc_node
        , arg_of_pericenter
        , mean_anomaly
        , ephemeris_type
        , classification_type
        , element_set_no
        , rev_at_epoch
        , bstar
        , mean_motion_dot
        , mean_motion_ddot
        , supgp_fit_rms
        , supgp_data_source
        , _loaded_at
    from {{ ref('stg__celestrak__supgp') }}
)

-- SupGP rows with every field a propagator needs, for objects in the GP feed whose GP set is complete too
, cte_supgp_full_set as (
    select
        row_number() over (
            order by sup.satcat_id, sup.supgp_file, sup.epoch, sup.supgp_data_source, sup.element_set_no, sup.mean_anomaly
        ) as candidate_number
        , sup.satcat_id
        , sup.supgp_file
        , sup.epoch
        , sup.mean_motion
        , sup.eccentricity
        , sup.inclination
        , sup.ra_of_asc_node
        , sup.arg_of_pericenter
        , sup.mean_anomaly
        , sup.ephemeris_type
        , sup.classification_type
        , sup.element_set_no
        , sup.rev_at_epoch
        , sup.bstar
        , sup.mean_motion_dot
        , sup.mean_motion_ddot
        , sup.supgp_fit_rms
        , sup.supgp_data_source
        , sup._loaded_at
        , gp.epoch as gp_epoch
        , gp.mean_motion as gp_mean_motion
        , gp.eccentricity as gp_eccentricity
        , gp.inclination as gp_inclination
        , gp.ra_of_asc_node as gp_ra_of_asc_node
        , gp.arg_of_pericenter as gp_arg_of_pericenter
        , gp.mean_anomaly as gp_mean_anomaly
        , gp.bstar as gp_bstar
        , case when sup.epoch > gp.epoch then 1 else 0 end as flag_newer_than_gp
    from cte_stg__celestrak__supgp as sup
    inner join cte_int__spacetrack__satellite_catalogue as gp
        on sup.satcat_id = gp.satcat_id
    where sup.satcat_id is not null
        and sup.epoch is not null
        and sup.mean_motion > 0
        and sup.eccentricity is not null
        and sup.inclination is not null
        and sup.ra_of_asc_node is not null
        and sup.arg_of_pericenter is not null
        and sup.mean_anomaly is not null
        and sup.bstar is not null
        and sup.mean_motion_dot is not null
        and sup.mean_motion_ddot is not null
        and sup.rev_at_epoch is not null
        and sup.element_set_no is not null
        and sup.ephemeris_type is not null
        and sup.classification_type is not null
        and gp.epoch is not null
        and gp.mean_motion > 0
        and gp.eccentricity is not null
        and gp.inclination is not null
        and gp.ra_of_asc_node is not null
        and gp.arg_of_pericenter is not null
        and gp.mean_anomaly is not null
        and gp.bstar is not null
)

-- Two element sets per newer SupGP row, both to be placed at the SupGP epoch: the SupGP set itself (no time to
-- propagate) and the GP set, propagated from its own epoch (days_from_epoch = SupGP epoch - GP epoch)
, cte_compared_element_set as (
    select
        candidate_number
        , 'supgp' as element_set_role
        , mean_motion
        , eccentricity
        , inclination
        , ra_of_asc_node
        , arg_of_pericenter
        , mean_anomaly
        , bstar
        , 0.0 as days_from_epoch
    from cte_supgp_full_set
    where flag_newer_than_gp = 1

    union all

    select
        candidate_number
        , 'gp' as element_set_role
        , gp_mean_motion as mean_motion
        , gp_eccentricity as eccentricity
        , gp_inclination as inclination
        , gp_ra_of_asc_node as ra_of_asc_node
        , gp_arg_of_pericenter as arg_of_pericenter
        , gp_mean_anomaly as mean_anomaly
        , gp_bstar as bstar
        , date_diff('microsecond', gp_epoch, epoch) / 86400e6 as days_from_epoch
    from cte_supgp_full_set
    where flag_newer_than_gp = 1
)

-- SGP4 constants (WGS-72, as SGP4 and the app's satellite.js use): xke = 0.0743669161331734 (sqrt(GM) in Earth
-- radii^1.5 per minute), J2 = 0.001082616, J4 = -0.00000165597, Earth radius 6378.135 km. Kozai mean motion in rad/min.
, cte_sgp4_kozai as (
    select
        candidate_number
        , element_set_role
        , eccentricity
        , radians(inclination) as inclination_rad
        , radians(ra_of_asc_node) as ra_of_asc_node_rad
        , radians(arg_of_pericenter) as arg_of_pericenter_rad
        , radians(mean_anomaly) as mean_anomaly_rad
        , bstar
        , days_from_epoch
        , mean_motion * 2 * pi() / 1440.0 as kozai_mean_motion
        , cos(radians(inclination)) * cos(radians(inclination)) as cos_squared_inclination
        , 1 - eccentricity * eccentricity as beta_squared
        , power(0.0743669161331734 / (mean_motion * 2 * pi() / 1440.0), 2.0 / 3.0) as kozai_semimajor_axis
    from cte_compared_element_set
)

, cte_sgp4_brouwer_first_step as (
    select
        candidate_number
        , element_set_role
        , eccentricity
        , inclination_rad
        , ra_of_asc_node_rad
        , arg_of_pericenter_rad
        , mean_anomaly_rad
        , bstar
        , days_from_epoch
        , kozai_mean_motion
        , cos_squared_inclination
        , beta_squared
        , kozai_semimajor_axis
        , 0.75 * 0.001082616 * (3 * cos_squared_inclination - 1) / (sqrt(beta_squared) * beta_squared) as j2_term
    from cte_sgp4_kozai
)

, cte_sgp4_brouwer_second_step as (
    select
        candidate_number
        , element_set_role
        , eccentricity
        , inclination_rad
        , ra_of_asc_node_rad
        , arg_of_pericenter_rad
        , mean_anomaly_rad
        , bstar
        , days_from_epoch
        , kozai_mean_motion
        , cos_squared_inclination
        , beta_squared
        , j2_term
        , kozai_semimajor_axis * (
            1
            - power(j2_term / power(kozai_semimajor_axis, 2), 2)
            - (j2_term / power(kozai_semimajor_axis, 2))
            * (1.0 / 3.0 + 134 * power(j2_term / power(kozai_semimajor_axis, 2), 2) / 81)
        ) as adjusted_semimajor_axis
    from cte_sgp4_brouwer_first_step
)

, cte_sgp4_mean_motion as (
    select
        candidate_number
        , element_set_role
        , eccentricity
        , inclination_rad
        , ra_of_asc_node_rad
        , arg_of_pericenter_rad
        , mean_anomaly_rad
        , bstar
        , days_from_epoch
        , cos_squared_inclination
        , beta_squared
        , kozai_mean_motion / (1 + j2_term / power(adjusted_semimajor_axis, 2)) as brouwer_mean_motion
    from cte_sgp4_brouwer_second_step
)

, cte_sgp4_secular_terms as (
    select
        candidate_number
        , element_set_role
        , eccentricity
        , inclination_rad
        , ra_of_asc_node_rad
        , arg_of_pericenter_rad
        , mean_anomaly_rad
        , bstar
        , days_from_epoch
        , cos_squared_inclination
        , beta_squared
        , brouwer_mean_motion
        , power(0.0743669161331734 / brouwer_mean_motion, 2.0 / 3.0) as semimajor_axis_earth_radii
        , 1 / power(power(0.0743669161331734 / brouwer_mean_motion, 2.0 / 3.0) * beta_squared, 2) as pinvsq
    from cte_sgp4_mean_motion
)

-- SGP4's drag (sgp4init): the "s" height of the atmosphere model, lowered for perigees below 156 km
, cte_sgp4_drag_height as (
    select
        candidate_number
        , element_set_role
        , eccentricity
        , inclination_rad
        , ra_of_asc_node_rad
        , arg_of_pericenter_rad
        , mean_anomaly_rad
        , bstar
        , days_from_epoch
        , cos_squared_inclination
        , beta_squared
        , brouwer_mean_motion
        , semimajor_axis_earth_radii
        , pinvsq
        , case
            when (semimajor_axis_earth_radii * (1 - eccentricity) - 1) * 6378.135 >= 156 then 78.0
            when (semimajor_axis_earth_radii * (1 - eccentricity) - 1) * 6378.135 >= 98
                then (semimajor_axis_earth_radii * (1 - eccentricity) - 1) * 6378.135 - 78
            else 20.0
        end as drag_height_km
    from cte_sgp4_secular_terms
)

-- tsi = 1 / (a - s), eta = a e tsi, psisq = |1 - eta^2|, coef1 = qzms24 tsi^4 / psisq^3.5
, cte_sgp4_drag_terms as (
    select
        candidate_number
        , element_set_role
        , eccentricity
        , inclination_rad
        , ra_of_asc_node_rad
        , arg_of_pericenter_rad
        , mean_anomaly_rad
        , bstar
        , days_from_epoch
        , cos_squared_inclination
        , beta_squared
        , brouwer_mean_motion
        , semimajor_axis_earth_radii
        , pinvsq
        , 1 / (semimajor_axis_earth_radii - (drag_height_km / 6378.135 + 1)) as tsi
        , power((120 - drag_height_km) / 6378.135, 4) as qzms24
        , semimajor_axis_earth_radii * eccentricity / (semimajor_axis_earth_radii - (drag_height_km / 6378.135 + 1))
        as eta
    from cte_sgp4_drag_height
)

-- cc1 = bstar * cc2: SGP4's secular drag; the mean anomaly gains n 1.5 cc1 t^2 and the semimajor axis shrinks by
-- (1 - cc1 t)^2 (t in minutes)
, cte_sgp4_drag as (
    select
        candidate_number
        , element_set_role
        , eccentricity
        , inclination_rad
        , ra_of_asc_node_rad
        , arg_of_pericenter_rad
        , mean_anomaly_rad
        , days_from_epoch
        , cos_squared_inclination
        , beta_squared
        , brouwer_mean_motion
        , semimajor_axis_earth_radii
        , pinvsq
        , bstar * qzms24 * power(tsi, 4) / power(abs(1 - eta * eta), 3.5) * brouwer_mean_motion * (
            semimajor_axis_earth_radii * (1 + 1.5 * eta * eta + eccentricity * eta * (4 + eta * eta))
            + 0.375 * 0.001082616 * tsi / abs(1 - eta * eta) * (3 * cos_squared_inclination - 1)
            * (8 + 3 * eta * eta * (8 + eta * eta))
        ) as drag_coefficient_cc1
    from cte_sgp4_drag_terms
)

, cte_sgp4_secular_rates as (
    select
        candidate_number
        , element_set_role
        , eccentricity
        , inclination_rad
        , ra_of_asc_node_rad
        , arg_of_pericenter_rad
        , mean_anomaly_rad
        , days_from_epoch
        , semimajor_axis_earth_radii
        , drag_coefficient_cc1
        , brouwer_mean_motion
        -- mdot, argpdot and nodedot of sgp4init, in rad/min: temp1 = 1.5 J2 pinvsq n, temp2 = 0.5 temp1 J2 pinvsq,
        -- temp3 = -0.46875 J4 pinvsq^2 n
        , brouwer_mean_motion
        + 0.5 * (1.5 * 0.001082616 * pinvsq * brouwer_mean_motion) * sqrt(beta_squared)
        * (3 * cos_squared_inclination - 1)
        + 0.0625 * (0.75 * 0.001082616 * 0.001082616 * pinvsq * pinvsq * brouwer_mean_motion) * sqrt(beta_squared)
        * (13 - 78 * cos_squared_inclination + 137 * cos_squared_inclination * cos_squared_inclination)
        as mean_anomaly_rate
        , -0.5 * (1.5 * 0.001082616 * pinvsq * brouwer_mean_motion) * (1 - 5 * cos_squared_inclination)
        + 0.0625 * (0.75 * 0.001082616 * 0.001082616 * pinvsq * pinvsq * brouwer_mean_motion)
        * (7 - 114 * cos_squared_inclination + 395 * cos_squared_inclination * cos_squared_inclination)
        + (-0.46875 * -0.00000165597 * pinvsq * pinvsq * brouwer_mean_motion)
        * (3 - 36 * cos_squared_inclination + 49 * cos_squared_inclination * cos_squared_inclination)
        as arg_of_pericenter_rate
        , -(1.5 * 0.001082616 * pinvsq * brouwer_mean_motion) * cos(inclination_rad)
        + (
            0.5 * (0.75 * 0.001082616 * 0.001082616 * pinvsq * pinvsq * brouwer_mean_motion)
            * (4 - 19 * cos_squared_inclination)
            + 2 * (-0.46875 * -0.00000165597 * pinvsq * pinvsq * brouwer_mean_motion) * (3 - 7 * cos_squared_inclination)
        ) * cos(inclination_rad)
        as ra_of_asc_node_rate
    from cte_sgp4_drag
)

-- The angles at the SupGP epoch (t = days_from_epoch * 1440 minutes)
, cte_secular_angles as (
    select
        candidate_number
        , element_set_role
        , eccentricity
        , inclination_rad
        , semimajor_axis_earth_radii * power(1 - drag_coefficient_cc1 * days_from_epoch * 1440, 2)
        as semimajor_axis_now
        , ra_of_asc_node_rad + ra_of_asc_node_rate * days_from_epoch * 1440 as ra_of_asc_node_now
        , arg_of_pericenter_rad + arg_of_pericenter_rate * days_from_epoch * 1440 as arg_of_pericenter_now
        , mean_anomaly_rad + mean_anomaly_rate * days_from_epoch * 1440
        + brouwer_mean_motion * 1.5 * drag_coefficient_cc1 * power(days_from_epoch * 1440, 2) as mean_anomaly_now
    from cte_sgp4_secular_rates
)

-- Position in km (first order in eccentricity: radius a(1 - e cos M), true anomaly M + 2e sin M), Earth-centred
, cte_secular_position as (
    select
        candidate_number
        , element_set_role
        , 6378.135 * semimajor_axis_now * (1 - eccentricity * cos(mean_anomaly_now)) as radius_km
        , arg_of_pericenter_now + mean_anomaly_now + 2 * eccentricity * sin(mean_anomaly_now) as argument_of_latitude
        , ra_of_asc_node_now
        , inclination_rad
    from cte_secular_angles
)

, cte_secular_position_xyz as (
    select
        candidate_number
        , element_set_role
        , radius_km * (
            cos(ra_of_asc_node_now) * cos(argument_of_latitude)
            - sin(ra_of_asc_node_now) * sin(argument_of_latitude) * cos(inclination_rad)
        ) as x_km
        , radius_km * (
            sin(ra_of_asc_node_now) * cos(argument_of_latitude)
            + cos(ra_of_asc_node_now) * sin(argument_of_latitude) * cos(inclination_rad)
        ) as y_km
        , radius_km * sin(argument_of_latitude) * sin(inclination_rad) as z_km
    from cte_secular_position
)

, cte_position_difference as (
    select
        sup.candidate_number
        , sqrt(
            power(sup.x_km - gp.x_km, 2) + power(sup.y_km - gp.y_km, 2) + power(sup.z_km - gp.z_km, 2)
        ) as position_difference_km
    from cte_secular_position_xyz as sup
    inner join cte_secular_position_xyz as gp
        on sup.candidate_number = gp.candidate_number
        and gp.element_set_role = 'gp'
    where sup.element_set_role = 'supgp'
)

, cte_supgp_candidate as (
    select
        sup.candidate_number
        , sup.satcat_id
        , sup.supgp_file
        , sup.epoch
        , sup.mean_motion
        , sup.eccentricity
        , sup.inclination
        , sup.ra_of_asc_node
        , sup.arg_of_pericenter
        , sup.mean_anomaly
        , sup.ephemeris_type
        , sup.classification_type
        , sup.element_set_no
        , sup.rev_at_epoch
        , sup.bstar
        , sup.mean_motion_dot
        , sup.mean_motion_ddot
        , sup.supgp_fit_rms
        , sup.supgp_data_source
        , sup._loaded_at
        , sup.flag_newer_than_gp
        , diff.position_difference_km
        , case
            when sup.flag_newer_than_gp = 1
                and diff.position_difference_km <= {{ var('supgp_max_position_difference_km') }}
                then 1
            else 0
        end as flag_passes_precedence
    from cte_supgp_full_set as sup
    left join cte_position_difference as diff
        on sup.candidate_number = diff.candidate_number
)

-- What the SupGP rows of each object allow, for element_source_reason
, cte_supgp_object_summary as (
    select
        satcat_id
        , count(*) as supgp_set_count
        , sum(flag_newer_than_gp) as supgp_newer_set_count
        , sum(flag_passes_precedence) as supgp_passing_set_count
    from cte_supgp_candidate
    group by satcat_id
)

, cte_supgp_chosen as (
    select
        satcat_id
        , supgp_file
        , epoch
        , mean_motion
        , eccentricity
        , inclination
        , ra_of_asc_node
        , arg_of_pericenter
        , mean_anomaly
        , ephemeris_type
        , classification_type
        , element_set_no
        , rev_at_epoch
        , bstar
        , mean_motion_dot
        , mean_motion_ddot
        , supgp_data_source
        , position_difference_km
    from cte_supgp_candidate
    where flag_passes_precedence = 1
    qualify row_number() over (
        partition by satcat_id
        order by
            case when epoch <= _loaded_at then 0 else 1 end
            , case when epoch <= _loaded_at then epoch end desc nulls last
            , epoch
            , supgp_fit_rms nulls last
            , supgp_data_source
            , supgp_file
            , candidate_number
    ) = 1
)

, cte_element_set_choice as (
    select
        gp.satcat_id
        , case
            when chosen.satcat_id is not null and {{ var('supgp_precedence_enabled') }} then 1
            else 0
        end as flag_supgp_used
        , case
            when summary.satcat_id is null then 'no_supgp_set'
            when summary.supgp_newer_set_count = 0 then 'supgp_not_newer_than_gp'
            when summary.supgp_passing_set_count = 0 then 'supgp_beyond_bound'
            when not {{ var('supgp_precedence_enabled') }} then 'supgp_precedence_off'
            else 'supgp_newer_and_within_bound'
        end as element_source_reason
        , coalesce(summary.supgp_set_count, 0) as supgp_set_count
        , chosen.supgp_file
        , chosen.supgp_data_source
        , chosen.epoch as supgp_epoch
        , chosen.position_difference_km as supgp_position_difference_km
        , chosen.mean_motion as supgp_mean_motion
        , chosen.eccentricity as supgp_eccentricity
        , chosen.inclination as supgp_inclination
        , chosen.ra_of_asc_node as supgp_ra_of_asc_node
        , chosen.arg_of_pericenter as supgp_arg_of_pericenter
        , chosen.mean_anomaly as supgp_mean_anomaly
        , chosen.bstar as supgp_bstar
        , chosen.mean_motion_dot as supgp_mean_motion_dot
        , chosen.mean_motion_ddot as supgp_mean_motion_ddot
        , chosen.rev_at_epoch as supgp_rev_at_epoch
        , chosen.element_set_no as supgp_element_set_no
        , chosen.ephemeris_type as supgp_ephemeris_type
        , chosen.classification_type as supgp_classification_type
    from cte_int__spacetrack__satellite_catalogue as gp
    left join cte_supgp_object_summary as summary
        on gp.satcat_id = summary.satcat_id
    left join cte_supgp_chosen as chosen
        on gp.satcat_id = chosen.satcat_id
)

, cte_final as (
    select
        gp.satcat_id
        , gp.object_name
        , gp.object_id
        , gp.object_type
        , gp.country_code
        , gp.launch_date
        , gp.launch_site
        , case when choice.flag_supgp_used = 1 then 'celestrak_supgp:' || choice.supgp_data_source else 'spacetrack_gp' end
        as element_source
        , case when choice.flag_supgp_used = 1 then choice.supgp_epoch else gp.epoch end as epoch
        , case when choice.flag_supgp_used = 1 then choice.supgp_mean_motion else gp.mean_motion end as mean_motion
        , case when choice.flag_supgp_used = 1 then choice.supgp_eccentricity else gp.eccentricity end as eccentricity
        , case when choice.flag_supgp_used = 1 then choice.supgp_inclination else gp.inclination end as inclination
        , case when choice.flag_supgp_used = 1 then choice.supgp_ra_of_asc_node else gp.ra_of_asc_node end as ra_of_asc_node
        , case when choice.flag_supgp_used = 1 then choice.supgp_arg_of_pericenter else gp.arg_of_pericenter end
        as arg_of_pericenter
        , case when choice.flag_supgp_used = 1 then choice.supgp_mean_anomaly else gp.mean_anomaly end as mean_anomaly
        , case when choice.flag_supgp_used = 1 then choice.supgp_bstar else gp.bstar end as bstar
        , case when choice.flag_supgp_used = 1 then choice.supgp_mean_motion_dot else gp.mean_motion_dot end as mean_motion_dot
        , case when choice.flag_supgp_used = 1 then choice.supgp_mean_motion_ddot else gp.mean_motion_ddot end as mean_motion_ddot
        , case when choice.flag_supgp_used = 1 then choice.supgp_rev_at_epoch else gp.rev_at_epoch end as rev_at_epoch
        , case when choice.flag_supgp_used = 1 then choice.supgp_element_set_no else gp.element_set_no end as element_set_no
        , case when choice.flag_supgp_used = 1 then choice.supgp_ephemeris_type else gp.ephemeris_type end as ephemeris_type
        , case when choice.flag_supgp_used = 1 then choice.supgp_classification_type else gp.classification_type end
        as classification_type
        -- Space-Track's PERIOD is 1,440 / MEAN_MOTION; a SupGP set gets the same derivation from its own mean motion
        , case when choice.flag_supgp_used = 1 then 1440.0 / choice.supgp_mean_motion else gp.orbital_period end
        as orbital_period
        , gp.epoch as gp_epoch
        , choice.element_source_reason
        , choice.supgp_set_count
        , choice.supgp_file
        , choice.supgp_data_source
        , choice.supgp_epoch
        , choice.supgp_position_difference_km
        , gp.semimajor_axis
        , gp.apoapsis
        , gp.periapsis
        , gp.rcs_size
        , gp.tle_line_1
        , gp.tle_line_2
        , gp.orbit_class
        , gp.tle_age_days
        , gp._loaded_at
        , {{ helper__audit_fields() }}
    from cte_int__spacetrack__satellite_catalogue as gp
    inner join cte_element_set_choice as choice
        on gp.satcat_id = choice.satcat_id
)

select * from cte_final
