-- App export: the fcc_filings dataset (docs/app-data-contract.md; decisions D-140 and D-146).
-- One record per satellite file number of the US Federal Communications Commission, keyed by fcc_file_number, from two FCC
-- sources that are never mixed in one field:
--   * the icfs_ fields are the FCC's filing system (ICFS) under the FCC's own field names: the filing's record, status and
--     dates, for every satellite filing since 1960. flag_icfs_record is 0 for a file number ICFS has not given us (yet);
--   * the other fcc_ fields and `notices` are the FCC's notices since January 2026: the request in the FCC's own sentence,
--     its latest outcome in the lists of decisions or a ruling's grant stamp, and every notice that names it, oldest
--     first. `notices` is empty for a filing no notice read so far names. A notice the FCC rescinded and reissued names
--     its replacement in fcc_replaced_by_notice_id and is never the latest outcome.
-- fcc_satellite_count is the FCC's own figure from a notice's sentence for a new system, or null (ICFS holds no count);
-- changes to licences never carry one. fetched_at is when SatTrack last read the FCC's new notices, icfs_fetched_at when it
-- last read ICFS, icfs_read_at when it last read this filing there (all UTC).
-- fcc_fleet_or_single_satellite says whether the filing is for one satellite or more, by fixed rules, and is null when nothing says so (D-151).
-- scripts/export_app_csvs.py wraps the rows in the dataset envelope and validates every record against
-- app/contracts/fcc_filings.schema.json, leaving out a record that fails it.
with cte_fct__fcc_application as (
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
        , fcc_latest_outcome_notice_id
        , fcc_latest_reissued_date
        , fcc_latest_reissued_notice_id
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
        , fcc_adopted_date
        , fcc_replaced_by_notice_id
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
                , fcc_adopted_date := strftime(fcc_adopted_date, '%Y-%m-%d')
                , fcc_replaced_by_notice_id := fcc_replaced_by_notice_id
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
        , coalesce(n.notices, []) as notices
        , cast(a.flag_fcc_caught_up as integer) as flag_fcc_caught_up
        , strftime(a.fcc_last_read_at, '%Y-%m-%dT%H:%M:%S') as fetched_at
        , cast(a.fcc_satellite_count_source as varchar) as fcc_satellite_count_source
        , cast(a.flag_icfs_record as integer) as flag_icfs_record
        , cast(a.fcc_request_kind as varchar) as fcc_request_kind
        , cast(a.icfs_filing_type as varchar) as icfs_filing_type
        , cast(a.icfs_applicant_name as varchar) as icfs_applicant_name
        , cast(a.icfs_applicant_frn as varchar) as icfs_applicant_frn
        , cast(a.icfs_application_description as varchar) as icfs_application_description
        , cast(a.icfs_call_sign as varchar) as icfs_call_sign
        , cast(a.icfs_sat_satellite_name as varchar) as icfs_sat_satellite_name
        , cast(a.icfs_312_class_of_station as varchar) as icfs_312_class_of_station
        , cast(a.icfs_312_nature_of_service_list as varchar[]) as icfs_312_nature_of_service_list
        , cast(a.fcc_orbit_type as varchar) as fcc_orbit_type
        , cast(a.fcc_frequency_bands as varchar[]) as fcc_frequency_bands
        , cast(a.icfs_state as varchar) as icfs_state
        , cast(a.icfs_last_action as varchar) as icfs_last_action
        , strftime(a.icfs_last_action_date, '%Y-%m-%d') as icfs_last_action_date
        , strftime(a.icfs_date_filed, '%Y-%m-%dT%H:%M:%S') as icfs_date_filed
        , strftime(a.icfs_grant_date, '%Y-%m-%d') as icfs_grant_date
        , strftime(a.icfs_term_begin, '%Y-%m-%d') as icfs_term_begin
        , strftime(a.icfs_term_end, '%Y-%m-%d') as icfs_term_end
        , strftime(a.icfs_accepted_pn_date, '%Y-%m-%d') as icfs_accepted_pn_date
        , strftime(a.icfs_action_pn_date, '%Y-%m-%d') as icfs_action_pn_date
        , strftime(a.icfs_read_at, '%Y-%m-%dT%H:%M:%S') as icfs_read_at
        , cast(a.flag_icfs_caught_up as integer) as flag_icfs_caught_up
        , strftime(a.icfs_fetched_at, '%Y-%m-%dT%H:%M:%S') as icfs_fetched_at
        , cast(a.fcc_fleet_or_single_satellite as varchar) as fcc_fleet_or_single_satellite
        , cast(a.fcc_fleet_or_single_satellite_basis as varchar) as fcc_fleet_or_single_satellite_basis
        , cast(a.fcc_grantee_name as varchar) as fcc_grantee_name
        , strftime(a.fcc_latest_reissued_date, '%Y-%m-%d') as fcc_latest_reissued_date
        , cast(a.fcc_latest_reissued_notice_id as varchar) as fcc_latest_reissued_notice_id
    from cte_fct__fcc_application as a
    left join cte_notices as n on n.fcc_file_number = a.fcc_file_number
)

select * from cte_final
order by fcc_file_number
