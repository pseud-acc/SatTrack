-- One row per FCC satellite file number (D-140, D-146): the filing's record, status and dates from the FCC's filing system
-- (the icfs_ columns), and what was asked for and the latest outcome from its notices, joined by the file number.
-- Never add up fcc_satellite_count across file numbers without flag_new_system_request = 1: changes to licences have
-- their own file numbers and carry no count, so they can't be mistaken for new fleets. One system can still have more
-- than one request. Text: US Federal Communications Commission.
with cte_int__fcc__fleet_or_single_satellite as (
    select
        fcc_file_number
        , fcc_filing_kind_code
        , fcc_filing_type
        , flag_new_system_request
        , fcc_applicant_name
        , fcc_grantee_name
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
        , fcc_latest_reissued_date
        , fcc_latest_reissued_notice_id
        , fcc_notice_count
        , flag_fcc_caught_up
        , fcc_last_read_at
        , fcc_satellite_count_source
        , flag_icfs_record
        , fcc_request_kind
        , icfs_filing_type
        , icfs_applicant_name
        , icfs_applicant_frn
        , icfs_application_description
        , icfs_call_sign
        , icfs_sat_satellite_name
        , icfs_312_class_of_station
        , icfs_312_nature_of_service_list
        , fcc_orbit_type
        , fcc_frequency_bands
        , icfs_state
        , icfs_last_action
        , icfs_last_action_date
        , icfs_date_filed
        , icfs_grant_date
        , icfs_term_begin
        , icfs_term_end
        , icfs_accepted_pn_date
        , icfs_action_pn_date
        , icfs_read_at
        , flag_icfs_caught_up
        , icfs_fetched_at
        , fcc_fleet_or_single_satellite
        , fcc_fleet_or_single_satellite_basis
    from {{ ref('int__fcc__fleet_or_single_satellite') }}
)

, cte_final as (
    select
        cast(fcc_file_number as varchar) as fcc_file_number
        , cast(fcc_filing_kind_code as varchar) as fcc_filing_kind_code
        , cast(fcc_filing_type as varchar) as fcc_filing_type
        , cast(flag_new_system_request as integer) as flag_new_system_request
        , cast(fcc_applicant_name as varchar) as fcc_applicant_name
        , cast(fcc_grantee_name as varchar) as fcc_grantee_name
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
        , cast(fcc_latest_reissued_date as date) as fcc_latest_reissued_date
        , cast(fcc_latest_reissued_notice_id as varchar) as fcc_latest_reissued_notice_id
        , cast(fcc_notice_count as integer) as fcc_notice_count
        , cast(flag_fcc_caught_up as integer) as flag_fcc_caught_up
        , cast(fcc_last_read_at as timestamp) as fcc_last_read_at
        , cast(fcc_satellite_count_source as varchar) as fcc_satellite_count_source
        , cast(flag_icfs_record as integer) as flag_icfs_record
        , cast(fcc_request_kind as varchar) as fcc_request_kind
        , cast(icfs_filing_type as varchar) as icfs_filing_type
        , cast(icfs_applicant_name as varchar) as icfs_applicant_name
        , cast(icfs_applicant_frn as varchar) as icfs_applicant_frn
        , cast(icfs_application_description as varchar) as icfs_application_description
        , cast(icfs_call_sign as varchar) as icfs_call_sign
        , cast(icfs_sat_satellite_name as varchar) as icfs_sat_satellite_name
        , cast(icfs_312_class_of_station as varchar) as icfs_312_class_of_station
        , cast(icfs_312_nature_of_service_list as varchar[]) as icfs_312_nature_of_service_list
        , cast(fcc_orbit_type as varchar) as fcc_orbit_type
        , cast(fcc_frequency_bands as varchar[]) as fcc_frequency_bands
        , cast(icfs_state as varchar) as icfs_state
        , cast(icfs_last_action as varchar) as icfs_last_action
        , cast(icfs_last_action_date as date) as icfs_last_action_date
        , cast(icfs_date_filed as timestamp) as icfs_date_filed
        , cast(icfs_grant_date as date) as icfs_grant_date
        , cast(icfs_term_begin as date) as icfs_term_begin
        , cast(icfs_term_end as date) as icfs_term_end
        , cast(icfs_accepted_pn_date as date) as icfs_accepted_pn_date
        , cast(icfs_action_pn_date as date) as icfs_action_pn_date
        , cast(icfs_read_at as timestamp) as icfs_read_at
        , cast(flag_icfs_caught_up as integer) as flag_icfs_caught_up
        , cast(icfs_fetched_at as timestamp) as icfs_fetched_at
        , cast(fcc_fleet_or_single_satellite as varchar) as fcc_fleet_or_single_satellite
        , cast(fcc_fleet_or_single_satellite_basis as varchar) as fcc_fleet_or_single_satellite_basis
        , {{ helper__audit_fields() }}
    from cte_int__fcc__fleet_or_single_satellite
)

select * from cte_final
