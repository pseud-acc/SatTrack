-- One row per FCC satellite file number (D-140): what was asked for, from the notice that accepted it for filing, and the
-- latest dated outcome in the FCC's lists of decisions. The file number joins the two: an amendment or a change to a
-- licence has a file number of its own, so it is never merged into, or counted with, the request it changes.
-- A request filed before the reading starts (January 2026) has decisions but no request sentence. A ruling's outcome is
-- not read (see int__fcc__notice_entry), so a request decided only by a ruling has no outcome here.
with cte_int__fcc__notice_entry as (
    select
        fcc_notice_id
        , fcc_entry_order
        , fcc_file_number
        , fcc_filing_kind_code
        , flag_new_system_request
        , fcc_notice_kind
        , fcc_released_date
        , fcc_notice_url
        , fcc_applicant_name
        , fcc_call_sign
        , fcc_filed_date
        , fcc_filing_type
        , fcc_decided_date
        , fcc_outcome
        , fcc_outcome_group
        , fcc_sentence
        , fcc_satellite_count
        , flag_satellite_count_is_maximum
    from {{ ref('int__fcc__notice_entry') }}
)

, cte_stg__fcc__read_progress as (
    select
        flag_fcc_caught_up
        , _loaded_at
    from {{ ref('stg__fcc__read_progress') }}
)

, cte_progress as (
    select
        min(flag_fcc_caught_up) as flag_fcc_caught_up
        , max(_loaded_at) as fcc_last_read_at
    from cte_stg__fcc__read_progress
)

, cte_application as (
    -- names and dates as the latest notice gives them
    select
        fcc_file_number
        , any_value(fcc_filing_kind_code) as fcc_filing_kind_code
        , any_value(flag_new_system_request) as flag_new_system_request
        , arg_max(fcc_applicant_name, struct_pack(d := fcc_released_date, n := fcc_notice_id)) filter (where fcc_applicant_name is not null) as fcc_applicant_name
        , arg_max(fcc_call_sign, struct_pack(d := fcc_released_date, n := fcc_notice_id)) filter (where fcc_call_sign is not null) as fcc_call_sign
        , arg_max(fcc_filed_date, struct_pack(d := fcc_released_date, n := fcc_notice_id)) filter (where fcc_filed_date is not null) as fcc_filed_date
        , arg_max(fcc_filing_type, struct_pack(d := fcc_released_date, n := fcc_notice_id)) filter (where fcc_filing_type is not null) as fcc_filing_type
        , count(*) as fcc_notice_count
    from cte_int__fcc__notice_entry
    group by fcc_file_number
)

, cte_request as (
    -- the first notice that accepted it
    select
        fcc_file_number
        , fcc_notice_id
        , fcc_notice_url
        , fcc_released_date
        , fcc_sentence
        , fcc_satellite_count
        , flag_satellite_count_is_maximum
    from cte_int__fcc__notice_entry
    where fcc_notice_kind in ('accepted_list', 'acceptance_notice')
    qualify row_number() over (partition by fcc_file_number order by fcc_released_date nulls last, fcc_notice_id, fcc_entry_order) = 1
)

, cte_latest_decision as (
    select
        fcc_file_number
        , fcc_notice_id
        , fcc_notice_url
        , fcc_decided_date
        , fcc_outcome
        , fcc_outcome_group
        , fcc_sentence
    from cte_int__fcc__notice_entry
    where fcc_outcome is not null
        and fcc_decided_date is not null
    qualify row_number() over (partition by fcc_file_number order by fcc_decided_date desc, fcc_released_date desc nulls last, fcc_notice_id desc, fcc_entry_order desc) = 1
)

, cte_final as (
    select
        a.fcc_file_number
        , a.fcc_filing_kind_code
        , a.fcc_filing_type
        , a.flag_new_system_request
        , a.fcc_applicant_name
        , a.fcc_call_sign
        , a.fcc_filed_date
        , r.fcc_released_date as fcc_accepted_date
        , r.fcc_notice_id as fcc_request_notice_id
        , r.fcc_notice_url as fcc_request_notice_url
        , r.fcc_sentence as fcc_request_sentence
        , r.fcc_satellite_count
        , r.flag_satellite_count_is_maximum
        , d.fcc_decided_date as fcc_latest_decided_date
        , d.fcc_outcome as fcc_latest_outcome
        , d.fcc_outcome_group as fcc_latest_outcome_group
        , d.fcc_sentence as fcc_latest_outcome_sentence
        , d.fcc_notice_id as fcc_latest_outcome_notice_id
        , d.fcc_notice_url as fcc_latest_outcome_notice_url
        , cast(a.fcc_notice_count as integer) as fcc_notice_count
        , p.flag_fcc_caught_up
        , p.fcc_last_read_at
        , {{ helper__audit_fields() }}
    from cte_application as a
    left join cte_request as r on r.fcc_file_number = a.fcc_file_number
    left join cte_latest_decision as d on d.fcc_file_number = a.fcc_file_number
    cross join cte_progress as p
)

select * from cte_final
