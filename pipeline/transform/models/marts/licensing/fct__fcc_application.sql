-- One row per FCC satellite file number (D-140): what was asked for and the latest outcome, joined by the file number.
-- Never add up fcc_satellite_count across file numbers without flag_new_system_request = 1: changes to licences have
-- their own file numbers and carry no count, so they can't be mistaken for new fleets. One system can still have more
-- than one request. Text: US Federal Communications Commission.
with cte_int__fcc__application_request as (
    select
        fcc_file_number
        , fcc_filing_kind_code
        , fcc_filing_type
        , flag_new_system_request
        , fcc_applicant_name
        , fcc_call_sign
        , fcc_filed_date
        , fcc_accepted_date
        , fcc_request_notice_id
        , fcc_request_notice_url
        , fcc_request_sentence
        , fcc_satellite_count
        , flag_satellite_count_is_maximum
        , fcc_latest_decided_date
        , fcc_latest_outcome
        , fcc_latest_outcome_group
        , fcc_latest_outcome_sentence
        , fcc_latest_outcome_notice_id
        , fcc_latest_outcome_notice_url
        , fcc_notice_count
        , flag_fcc_caught_up
        , fcc_last_read_at
    from {{ ref('int__fcc__application_request') }}
)

, cte_final as (
    select
        cast(fcc_file_number as varchar) as fcc_file_number
        , cast(fcc_filing_kind_code as varchar) as fcc_filing_kind_code
        , cast(fcc_filing_type as varchar) as fcc_filing_type
        , cast(flag_new_system_request as integer) as flag_new_system_request
        , cast(fcc_applicant_name as varchar) as fcc_applicant_name
        , cast(fcc_call_sign as varchar) as fcc_call_sign
        , cast(fcc_filed_date as date) as fcc_filed_date
        , cast(fcc_accepted_date as date) as fcc_accepted_date
        , cast(fcc_request_notice_id as varchar) as fcc_request_notice_id
        , cast(fcc_request_notice_url as varchar) as fcc_request_notice_url
        , cast(fcc_request_sentence as varchar) as fcc_request_sentence
        , cast(fcc_satellite_count as integer) as fcc_satellite_count
        , cast(flag_satellite_count_is_maximum as integer) as flag_satellite_count_is_maximum
        , cast(fcc_latest_decided_date as date) as fcc_latest_decided_date
        , cast(fcc_latest_outcome as varchar) as fcc_latest_outcome
        , cast(fcc_latest_outcome_group as varchar) as fcc_latest_outcome_group
        , cast(fcc_latest_outcome_sentence as varchar) as fcc_latest_outcome_sentence
        , cast(fcc_latest_outcome_notice_id as varchar) as fcc_latest_outcome_notice_id
        , cast(fcc_latest_outcome_notice_url as varchar) as fcc_latest_outcome_notice_url
        , cast(fcc_notice_count as integer) as fcc_notice_count
        , cast(flag_fcc_caught_up as integer) as flag_fcc_caught_up
        , cast(fcc_last_read_at as timestamp) as fcc_last_read_at
        , {{ helper__audit_fields() }}
    from cte_int__fcc__application_request
)

select * from cte_final
