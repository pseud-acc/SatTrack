-- App export: the reentry_predictions dataset (docs/app-data-contract.md; decisions D-010, D-064 and D-076, roadmap 7.5).
-- One record per Space-Track TIP message, a forecast of when and above where one object will re-enter, for every
-- object whose most recent message was generated in the 10 days before the tracking data was downloaded: all of
-- that object's messages, so the app can show how its forecast narrowed. Keyed by tip_message_id, Space-Track's own
-- message ID. flag_latest_message = 1 marks each object's forecast in force. object_name and object_type are
-- Space-Track's, from the element sets, and are null once the object has left them (it has come down).
-- "The last 10 days" is counted back from the newest element-set download, so the same data always gives the same file.
-- The location fields are where the object is "predicted to arrive at 10km altitude during its descent, not the
-- predicted Earth impact location" (Space-Track); the envelope carries that sentence as its caution.
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/reentry_predictions.schema.json. Source: USSPACECOM via Space-Track.org.
with cte_fct__reentry_prediction as (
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
    from {{ ref('fct__reentry_prediction') }}
)

, cte_fct__gp_elements as (
    select
        satcat_id
        , object_name
        , object_type
        , _loaded_at
    from {{ ref('fct__gp_elements') }}
)

, cte_positions_as_of as (
    select
        max(_loaded_at) as positions_as_of
    from cte_fct__gp_elements
)

, cte_recent_object as (
    select
        p.satcat_id
    from cte_fct__reentry_prediction as p
    cross join cte_positions_as_of as a
    where p.flag_latest_message = 1
        and p.message_epoch >= a.positions_as_of - interval 10 day
)

, cte_message as (
    select
        p.tip_message_id
        , p.satcat_id
        , g.object_name
        , g.object_type
        , p.message_epoch
        , p.message_insert_epoch
        , p.predicted_decay_epoch
        , p.decay_window_minutes
        , p.decay_rev_number
        , p.decay_direction
        , p.predicted_latitude
        , p.predicted_longitude
        , p.tip_inclination
        , p.next_report_hours
        , p.flag_high_interest
        , p.flag_latest_message
    from cte_fct__reentry_prediction as p
    inner join cte_recent_object as r
        on p.satcat_id = r.satcat_id
    left join cte_fct__gp_elements as g
        on p.satcat_id = g.satcat_id
)

, cte_final as (
    select
        cast(tip_message_id as integer) as tip_message_id
        , cast(satcat_id as integer) as satcat_id
        , cast(object_name as varchar) as object_name
        , cast(object_type as varchar) as object_type
        , strftime(message_epoch, '%Y-%m-%dT%H:%M:%S') as message_epoch
        , strftime(message_insert_epoch, '%Y-%m-%dT%H:%M:%S') as message_insert_epoch
        , strftime(predicted_decay_epoch, '%Y-%m-%dT%H:%M:%S') as predicted_decay_epoch
        , cast(decay_window_minutes as integer) as decay_window_minutes
        , cast(decay_rev_number as integer) as decay_rev_number
        , cast(decay_direction as varchar) as decay_direction
        , cast(predicted_latitude as double) as predicted_latitude
        , cast(predicted_longitude as double) as predicted_longitude
        , cast(tip_inclination as double) as tip_inclination
        , cast(next_report_hours as integer) as next_report_hours
        , cast(flag_high_interest as integer) as flag_high_interest
        , cast(flag_latest_message as integer) as flag_latest_message
    from cte_message
)

select * from cte_final
order by tip_message_id
