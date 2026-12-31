-- One row per FCC satellite file number, from two FCC sources joined by the file number (D-140, D-146):
--   * the FCC's filing system, ICFS (int__fcc__icfs_filing): the record of the filing itself, its status and its dates,
--     for every satellite filing since 1960. Its fields keep the FCC's names behind icfs_;
--   * the FCC's notices (int__fcc__notice_entry): what was asked for in the FCC's own sentence, the only place a satellite
--     count is stated, and the latest dated outcome in its lists of decisions, read since January 2026.
-- Neither is copied into the other: a notice's fields say what the notice printed, an icfs_ field what the filing system
-- holds, so every value says where it came from. A file number in only one of them is kept, with the other's fields empty.
-- An amendment or a change to a licence has a file number of its own, so it is never merged into, or counted with, the
-- request it changes. A document the FCC has rescinded and reissued is never the latest outcome: the one that replaced it is,
-- with the day of the first decision and, apart from it, the day of the reissue.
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
        , fcc_grantee_name
        , fcc_call_sign
        , fcc_filed_date
        , fcc_filing_type
        , fcc_decided_date
        , fcc_outcome
        , fcc_outcome_group
        , fcc_reissued_date
        , fcc_replaced_by_notice_id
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
        coalesce(min(flag_fcc_caught_up), 0) as flag_fcc_caught_up
        , max(_loaded_at) as fcc_last_read_at
    from cte_stg__fcc__read_progress
)

, cte_int__fcc__icfs_filing as (
    select
        fcc_file_number
        , fcc_filing_kind_code
        , flag_new_system_request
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
    from {{ ref('int__fcc__icfs_filing') }}
)

, cte_stg__fcc__icfs_read_progress as (
    select
        icfs_passes_completed
        , _loaded_at
    from {{ ref('stg__fcc__icfs_read_progress') }}
)

, cte_icfs_progress as (
    -- 1 once the whole list, back to 1960, has been read at least once
    select
        cast(coalesce(max(icfs_passes_completed), 0) >= 1 as integer) as flag_icfs_caught_up
        , max(_loaded_at) as icfs_fetched_at
    from cte_stg__fcc__icfs_read_progress
)

, cte_application as (
    -- names and dates as the latest notice gives them
    select
        fcc_file_number
        , any_value(fcc_filing_kind_code) as fcc_filing_kind_code
        , any_value(flag_new_system_request) as flag_new_system_request
        , arg_max(fcc_applicant_name, struct_pack(d := fcc_released_date, n := fcc_notice_id)) filter (where fcc_applicant_name is not null) as fcc_applicant_name
        , arg_max(fcc_grantee_name, struct_pack(d := fcc_released_date, n := fcc_notice_id)) filter (where fcc_grantee_name is not null) as fcc_grantee_name
        , arg_max(fcc_call_sign, struct_pack(d := fcc_released_date, n := fcc_notice_id)) filter (where fcc_call_sign is not null) as fcc_call_sign
        , arg_max(fcc_filed_date, struct_pack(d := fcc_released_date, n := fcc_notice_id)) filter (where fcc_filed_date is not null) as fcc_filed_date
        , arg_max(fcc_filing_type, struct_pack(d := fcc_released_date, n := fcc_notice_id)) filter (where fcc_filing_type is not null) as fcc_filing_type
        , count(*) as fcc_notice_count
        , string_agg(fcc_sentence, ' ' order by fcc_sentence) as fcc_notice_sentences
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
        -- a reissue counts only while the decision it reissued is still the latest one
        , max(fcc_reissued_date) over (partition by fcc_file_number, fcc_decided_date) as fcc_reissued_date
        , arg_max(fcc_notice_id, fcc_reissued_date) over (partition by fcc_file_number, fcc_decided_date) as fcc_reissued_notice_id
    from cte_int__fcc__notice_entry
    where fcc_outcome is not null
        and fcc_decided_date is not null
        and fcc_replaced_by_notice_id is null
    qualify row_number() over (partition by fcc_file_number order by fcc_decided_date desc, fcc_released_date desc nulls last, fcc_notice_id desc, fcc_entry_order desc) = 1
)

, cte_file_number as (
    -- every file number either source holds
    select fcc_file_number
    from cte_application
    union
    select fcc_file_number
    from cte_int__fcc__icfs_filing
)

, cte_final as (
    select
        k.fcc_file_number
        , coalesce(a.fcc_filing_kind_code, i.fcc_filing_kind_code) as fcc_filing_kind_code
        , a.fcc_filing_type
        , coalesce(a.flag_new_system_request, i.flag_new_system_request) as flag_new_system_request
        , a.fcc_applicant_name
        , a.fcc_grantee_name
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
        , d.fcc_reissued_date as fcc_latest_reissued_date
        , d.fcc_reissued_notice_id as fcc_latest_reissued_notice_id
        , cast(coalesce(a.fcc_notice_count, 0) as integer) as fcc_notice_count
        , p.flag_fcc_caught_up
        , p.fcc_last_read_at
        , case when r.fcc_satellite_count is not null then 'fcc_notice_sentence' end as fcc_satellite_count_source
        , cast(i.fcc_file_number is not null as integer) as flag_icfs_record
        , i.fcc_request_kind
        , i.icfs_filing_type
        , i.icfs_applicant_name
        , i.icfs_applicant_frn
        , i.icfs_application_description
        , i.icfs_call_sign
        , i.icfs_sat_satellite_name
        , i.icfs_312_class_of_station
        , coalesce(i.icfs_312_nature_of_service_list, cast([] as varchar[])) as icfs_312_nature_of_service_list
        , i.fcc_orbit_type
        , coalesce(i.fcc_frequency_bands, cast([] as varchar[])) as fcc_frequency_bands
        , i.icfs_state
        , i.icfs_last_action
        , i.icfs_last_action_date
        , i.icfs_date_filed
        , i.icfs_grant_date
        , i.icfs_term_begin
        , i.icfs_term_end
        , i.icfs_accepted_pn_date
        , i.icfs_action_pn_date
        , i.icfs_read_at
        , ip.flag_icfs_caught_up
        , ip.icfs_fetched_at
        , a.fcc_notice_sentences
        , {{ helper__audit_fields() }}
    from cte_file_number as k
    left join cte_application as a on a.fcc_file_number = k.fcc_file_number
    left join cte_request as r on r.fcc_file_number = k.fcc_file_number
    left join cte_latest_decision as d on d.fcc_file_number = k.fcc_file_number
    left join cte_int__fcc__icfs_filing as i on i.fcc_file_number = k.fcc_file_number
    cross join cte_progress as p
    cross join cte_icfs_progress as ip
)

select * from cte_final
