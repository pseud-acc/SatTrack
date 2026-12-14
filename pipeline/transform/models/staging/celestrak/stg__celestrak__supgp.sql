-- 1:1 with raw_celestrak.supgp (one row per CelesTrak SupGP element set in the configured files, D-091): rename + cast
-- only. An object can have more than one row (CelesTrak: "multiple sources" or "multiple epochs"); the choice is made
-- in int__xsrc__tracking_element_set.
with cte_final as (
    select
        cast(nullif("FILE", '') as varchar) as supgp_file
        , try_cast("NORAD_CAT_ID" as integer) as satcat_id
        , cast(nullif("OBJECT_NAME", '') as varchar) as object_name
        , cast(nullif("OBJECT_ID", '') as varchar) as object_id
        , try_cast("EPOCH" as timestamp) as epoch
        , try_cast("MEAN_MOTION" as double) as mean_motion
        , try_cast("ECCENTRICITY" as double) as eccentricity
        , try_cast("INCLINATION" as double) as inclination
        , try_cast("RA_OF_ASC_NODE" as double) as ra_of_asc_node
        , try_cast("ARG_OF_PERICENTER" as double) as arg_of_pericenter
        , try_cast("MEAN_ANOMALY" as double) as mean_anomaly
        , try_cast("EPHEMERIS_TYPE" as integer) as ephemeris_type
        , cast(nullif("CLASSIFICATION_TYPE", '') as varchar) as classification_type
        , try_cast("ELEMENT_SET_NO" as integer) as element_set_no
        , try_cast("REV_AT_EPOCH" as integer) as rev_at_epoch
        , try_cast("BSTAR" as double) as bstar
        , try_cast("MEAN_MOTION_DOT" as double) as mean_motion_dot
        , try_cast("MEAN_MOTION_DDOT" as double) as mean_motion_ddot
        , try_cast("RMS" as double) as supgp_fit_rms
        , cast(nullif("DATA_SOURCE", '') as varchar) as supgp_data_source
        , try_cast(_source_updated_at as timestamp) as supgp_file_updated_at
        , cast(_loaded_at as timestamp) as _loaded_at
        , _run_id
    from {{ source('celestrak', 'supgp') }}
)

select * from cte_final
