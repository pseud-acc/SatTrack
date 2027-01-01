-- One row per satellite file number in each FCC satellite notice (D-140): a request accepted for filing, a decision, or a
-- ruling, with the FCC's own sentence and the address of the notice. A count of satellites is only ever the FCC's own
-- figure for a new system; where it is unclear the sentence stands alone. Text: US Federal Communications Commission.
with cte_int__fcc__notice_entry as (
    select
        fcc_notice_id
        , fcc_entry_order
        , fcc_file_number
        , fcc_notice_kind
        , fcc_report_number
        , fcc_released_date
        , fcc_notice_url
        , flag_fcc_note
        , fcc_applicant_name
        , fcc_grantee_name
        , fcc_call_sign
        , fcc_filed_date
        , fcc_filing_kind_code
        , fcc_filing_type
        , flag_new_system_request
        , fcc_action_date
        , fcc_outcome
        , fcc_outcome_group
        , fcc_decided_date
        , fcc_adopted_date
        , fcc_reissued_date
        , fcc_replaced_by_notice_id
        , fcc_sentence
        , fcc_satellite_count
        , flag_satellite_count_is_maximum
        , fcc_read_at
    from {{ ref('int__fcc__notice_entry') }}
)

, cte_final as (
    select
        cast(fcc_notice_id as varchar) as fcc_notice_id
        , cast(fcc_entry_order as integer) as fcc_entry_order
        , cast(fcc_file_number as varchar) as fcc_file_number
        , cast(fcc_notice_kind as varchar) as fcc_notice_kind
        , cast(fcc_report_number as varchar) as fcc_report_number
        , cast(fcc_released_date as date) as fcc_released_date
        , cast(fcc_notice_url as varchar) as fcc_notice_url
        , cast(flag_fcc_note as integer) as flag_fcc_note
        , cast(fcc_applicant_name as varchar) as fcc_applicant_name
        , cast(fcc_grantee_name as varchar) as fcc_grantee_name
        , cast(fcc_call_sign as varchar) as fcc_call_sign
        , cast(fcc_filed_date as date) as fcc_filed_date
        , cast(fcc_filing_kind_code as varchar) as fcc_filing_kind_code
        , cast(fcc_filing_type as varchar) as fcc_filing_type
        , cast(flag_new_system_request as integer) as flag_new_system_request
        , cast(fcc_action_date as date) as fcc_action_date
        , cast(fcc_outcome as varchar) as fcc_outcome
        , cast(fcc_outcome_group as varchar) as fcc_outcome_group
        , cast(fcc_decided_date as date) as fcc_decided_date
        , cast(fcc_adopted_date as date) as fcc_adopted_date
        , cast(fcc_reissued_date as date) as fcc_reissued_date
        , cast(fcc_replaced_by_notice_id as varchar) as fcc_replaced_by_notice_id
        , cast(fcc_sentence as varchar) as fcc_sentence
        , cast(fcc_satellite_count as integer) as fcc_satellite_count
        , cast(flag_satellite_count_is_maximum as integer) as flag_satellite_count_is_maximum
        , cast(fcc_read_at as timestamp) as fcc_read_at
        , {{ helper__audit_fields() }}
    from cte_int__fcc__notice_entry
)

select * from cte_final
