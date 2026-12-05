-- Tracking unit: one row per Space-Track TIP message, a forecast of when and where one object will re-enter
-- (roadmap 7.5, D-064, D-076). Messages are kept as Space-Track issued them; a message without an ID or an object
-- cannot be used and is left out. flag_high_interest: Space-Track's Y/N as 1/0. flag_latest_message: 1 for each
-- object's most recent message (latest message_epoch, then highest ID), the forecast in force.
with cte_stg__spacetrack__tip as (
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
        , tip_high_interest
        , _loaded_at
    from {{ ref('stg__spacetrack__tip') }}
)

, cte_usable as (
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
        , tip_high_interest
        , _loaded_at
        , row_number() over (
            partition by tip_message_id
            order by _loaded_at
        ) as message_copy_number
    from cte_stg__spacetrack__tip
    where tip_message_id is not null
        and satcat_id is not null
)

, cte_ranked as (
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
        , tip_high_interest
        , _loaded_at
        , row_number() over (
            partition by satcat_id
            order by message_epoch desc nulls last, tip_message_id desc
        ) as message_recency_rank
    from cte_usable
    where message_copy_number = 1
)

, cte_final as (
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
        , case tip_high_interest
            when 'Y' then 1
            when 'N' then 0
        end as flag_high_interest
        , case
            when message_recency_rank = 1 then 1
            else 0
        end as flag_latest_message
        , _loaded_at
        , {{ helper__audit_fields() }}
    from cte_ranked
)

select * from cte_final
