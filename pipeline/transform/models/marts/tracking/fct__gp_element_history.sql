-- One row per GP element set (GP_ID) of the last 90 days that a SatTrack run kept (D-087 part (a)): the full element
-- set, for alerts and the newest part of the height chart. Incremental and never fully refreshed: each run merges
-- the sets kept in the last 2 days by GP_ID, and the post-hook removes sets whose epoch has left the window. The
-- permanent copy is the write-once store orbit_history/ in S3, from which this table can be rebuilt. The incremental
-- config (delete+insert by gp_id, full_refresh false, the window post-hook) is in _tracking__schema.yml.
with cte_int__spacetrack__gp_element_recent as (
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
    from {{ ref('int__spacetrack__gp_element_recent') }}
)

, cte_final as (
    select
        cast(satcat_id as integer) as satcat_id
        , cast(gp_id as bigint) as gp_id
        , cast(epoch as timestamp) as epoch
        , cast(creation_date as timestamp) as creation_date
        , cast(apoapsis as double) as apoapsis
        , cast(periapsis as double) as periapsis
        , cast(semimajor_axis as double) as semimajor_axis
        , cast(orbital_period as double) as orbital_period
        , cast(mean_motion as double) as mean_motion
        , cast(eccentricity as double) as eccentricity
        , cast(inclination as double) as inclination
        , cast(ra_of_asc_node as double) as ra_of_asc_node
        , cast(arg_of_pericenter as double) as arg_of_pericenter
        , cast(mean_anomaly as double) as mean_anomaly
        , cast(bstar as double) as bstar
        , cast(mean_motion_dot as double) as mean_motion_dot
        , cast(mean_motion_ddot as double) as mean_motion_ddot
        , cast(rev_at_epoch as integer) as rev_at_epoch
        , cast(_run_id as varchar) as _run_id
        , cast(flag_from_gp_history as integer) as flag_from_gp_history
        , {{ helper__audit_fields() }}
    from cte_int__spacetrack__gp_element_recent
)

select * from cte_final
