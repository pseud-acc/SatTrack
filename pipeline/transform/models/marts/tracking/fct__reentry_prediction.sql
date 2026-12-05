-- One row per Space-Track TIP message: a forecast of when (with its uncertainty window) and above where one object
-- will re-enter, kept as issued; flag_latest_message marks each object's forecast in force. Roadmap 7.5, D-064, D-076.
with cte_int__spacetrack__reentry_prediction as (
    select
        tip_message_id
        , satcat_id
        , message_epoch
        , message_insert_epoch
        , predicted_decay_epoch
        , decay_window_minutes
        , decay_rev_number
        , decay_direction
        , predicted_latitude
        , predicted_longitude
        , tip_inclination
        , next_report_hours
        , flag_high_interest
        , flag_latest_message
        , _loaded_at
    from {{ ref('int__spacetrack__reentry_prediction') }}
)

, cte_final as (
    select
        cast(tip_message_id as integer) as tip_message_id
        , cast(satcat_id as integer) as satcat_id
        , cast(message_epoch as timestamp) as message_epoch
        , cast(message_insert_epoch as timestamp) as message_insert_epoch
        , cast(predicted_decay_epoch as timestamp) as predicted_decay_epoch
        , cast(decay_window_minutes as integer) as decay_window_minutes
        , cast(decay_rev_number as integer) as decay_rev_number
        , cast(decay_direction as varchar) as decay_direction
        , cast(predicted_latitude as double) as predicted_latitude
        , cast(predicted_longitude as double) as predicted_longitude
        , cast(tip_inclination as double) as tip_inclination
        , cast(next_report_hours as integer) as next_report_hours
        , cast(flag_high_interest as integer) as flag_high_interest
        , cast(flag_latest_message as integer) as flag_latest_message
        , cast(_loaded_at as timestamp) as _loaded_at
        , {{ helper__audit_fields() }}
    from cte_int__spacetrack__reentry_prediction
)

select * from cte_final
