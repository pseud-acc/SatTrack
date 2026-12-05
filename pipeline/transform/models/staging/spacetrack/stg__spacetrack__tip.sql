-- 1:1 with raw_spacetrack.tip (Space-Track's re-entry forecast messages, appended by ID): rename + cast only.
with cte_final as (
    select
        try_cast("ID" as integer) as tip_message_id
        , try_cast("NORAD_CAT_ID" as integer) as satcat_id
        , try_cast(nullif("MSG_EPOCH", '') as timestamp) as message_epoch
        , try_cast(nullif("INSERT_EPOCH", '') as timestamp) as message_insert_epoch
        , try_cast(nullif("DECAY_EPOCH", '') as timestamp) as predicted_decay_epoch
        , try_cast("WINDOW" as integer) as decay_window_minutes
        , try_cast("REV" as integer) as decay_rev_number
        , cast(nullif("DIRECTION", '') as varchar) as decay_direction
        , try_cast("LAT" as double) as predicted_latitude
        , try_cast("LON" as double) as predicted_longitude
        , try_cast("INCL" as double) as tip_inclination
        , try_cast("NEXT_REPORT" as integer) as next_report_hours
        , cast(nullif("HIGH_INTEREST", '') as varchar) as tip_high_interest
        , try_cast("OBJECT_NUMBER" as integer) as tip_object_number
        , cast(_loaded_at as timestamp) as _loaded_at
        , _run_id
    from {{ source('spacetrack', 'tip') }}
)

select * from cte_final
