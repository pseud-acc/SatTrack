-- App export: the fcc_filings dataset (docs/app-data-contract.md; decision D-140).
-- One record per satellite file number of the US Federal Communications Commission named in its notices since January 2026:
-- the request, its latest outcome in the FCC's lists of decisions, and every notice that names it, oldest first, each with
-- the FCC's own sentence and address. Keyed by fcc_file_number. fcc_satellite_count is the FCC's own figure for a new system
-- or null; changes to licences never carry one. fetched_at is when SatTrack last read the FCC's new notices (UTC).
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/fcc_filings.schema.json, leaving out a record that fails it.
with cte_fct__fcc_application as (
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
        , fcc_latest_outcome_notice_id
        , flag_fcc_caught_up
        , fcc_last_read_at
    from {{ ref('fct__fcc_application') }}
)

, cte_fct__fcc_notice_entry as (
    select
        fcc_file_number
        , fcc_entry_order
        , fcc_notice_id
        , fcc_notice_kind
        , fcc_released_date
        , fcc_notice_url
        , flag_fcc_note
        , fcc_decided_date
        , fcc_outcome
        , fcc_outcome_group
        , fcc_sentence
    from {{ ref('fct__fcc_notice_entry') }}
)

, cte_notices as (
    select
        fcc_file_number
        , list(
            struct_pack(
                fcc_notice_id := fcc_notice_id
                , fcc_notice_kind := fcc_notice_kind
                , fcc_released_date := strftime(fcc_released_date, '%Y-%m-%d')
                , fcc_notice_url := fcc_notice_url
                , flag_fcc_note := flag_fcc_note
                , fcc_decided_date := strftime(fcc_decided_date, '%Y-%m-%d')
                , fcc_outcome := fcc_outcome
                , fcc_outcome_group := fcc_outcome_group
                , fcc_sentence := fcc_sentence
            )
            order by fcc_released_date nulls last, fcc_notice_id, fcc_entry_order
        ) as notices
    from cte_fct__fcc_notice_entry
    group by fcc_file_number
)

, cte_final as (
    select
        cast(a.fcc_file_number as varchar) as fcc_file_number
        , cast(a.fcc_filing_kind_code as varchar) as fcc_filing_kind_code
        , cast(a.fcc_filing_type as varchar) as fcc_filing_type
        , cast(a.flag_new_system_request as integer) as flag_new_system_request
        , cast(a.fcc_applicant_name as varchar) as fcc_applicant_name
        , cast(a.fcc_call_sign as varchar) as fcc_call_sign
        , strftime(a.fcc_filed_date, '%Y-%m-%d') as fcc_filed_date
        , strftime(a.fcc_accepted_date, '%Y-%m-%d') as fcc_accepted_date
        , cast(a.fcc_request_notice_id as varchar) as fcc_request_notice_id
        , cast(a.fcc_request_notice_url as varchar) as fcc_request_notice_url
        , cast(a.fcc_request_sentence as varchar) as fcc_request_sentence
        , cast(a.fcc_satellite_count as integer) as fcc_satellite_count
        , cast(a.flag_satellite_count_is_maximum as integer) as flag_satellite_count_is_maximum
        , strftime(a.fcc_latest_decided_date, '%Y-%m-%d') as fcc_latest_decided_date
        , cast(a.fcc_latest_outcome as varchar) as fcc_latest_outcome
        , cast(a.fcc_latest_outcome_group as varchar) as fcc_latest_outcome_group
        , cast(a.fcc_latest_outcome_notice_id as varchar) as fcc_latest_outcome_notice_id
        , n.notices
        , cast(a.flag_fcc_caught_up as integer) as flag_fcc_caught_up
        , strftime(a.fcc_last_read_at, '%Y-%m-%dT%H:%M:%S') as fetched_at
    from cte_fct__fcc_application as a
    inner join cte_notices as n on n.fcc_file_number = a.fcc_file_number
)

select * from cte_final
order by fcc_file_number
