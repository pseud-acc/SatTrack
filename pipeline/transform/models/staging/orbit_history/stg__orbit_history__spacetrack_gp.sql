-- 1:1 with raw_orbit_history.spacetrack_gp (the element sets the last runs kept, D-087): rename + cast only.
-- The ingest already typed the values; the names become the ones stg__spacetrack__gp gives the same fields.
with cte_final as (
    select
        cast("NORAD_CAT_ID" as integer) as satcat_id
        , cast("GP_ID" as bigint) as gp_id
        , cast("EPOCH" as timestamp) as epoch
        , cast("CREATION_DATE" as timestamp) as creation_date
        , cast("APOAPSIS" as double) as apoapsis
        , cast("PERIAPSIS" as double) as periapsis
        , cast("SEMIMAJOR_AXIS" as double) as semimajor_axis
        , cast("PERIOD" as double) as orbital_period
        , cast("MEAN_MOTION" as double) as mean_motion
        , cast("ECCENTRICITY" as double) as eccentricity
        , cast("INCLINATION" as double) as inclination
        , cast("RA_OF_ASC_NODE" as double) as ra_of_asc_node
        , cast("ARG_OF_PERICENTER" as double) as arg_of_pericenter
        , cast("MEAN_ANOMALY" as double) as mean_anomaly
        , cast("BSTAR" as double) as bstar
        , cast("MEAN_MOTION_DOT" as double) as mean_motion_dot
        , cast("MEAN_MOTION_DDOT" as double) as mean_motion_ddot
        , cast("REV_AT_EPOCH" as integer) as rev_at_epoch
        , cast(_run_id as varchar) as _run_id
        , cast(flag_from_gp_history as integer) as flag_from_gp_history
        , cast(flag_without_checksum as integer) as flag_without_checksum
        , cast(_loaded_at as timestamp) as _loaded_at
    from {{ source('orbit_history', 'spacetrack_gp') }}
)

select * from cte_final
