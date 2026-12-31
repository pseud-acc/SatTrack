-- One row per satellite file number in the FCC's filing system, ICFS (D-146): the FCC's own fields under its own names,
-- and four things worked out from them by fixed rules:
--   * fcc_filing_kind_code and flag_new_system_request, from the file number, exactly as int__fcc__notice_entry does;
--   * fcc_request_kind, the kind of request in plain words, from that code. The groups follow the type the FCC itself
--     pairs with each code (LOA "Launch and Operating Authority", APL "Amendment to PDR/PPL", ASG "Assignment"); a code
--     outside them is 'other', never a guess;
--   * fcc_orbit_type, from the orbit type of the filing's Schedule S entries, else from the Form 312 class of station;
--   * fcc_frequency_bands, the Form 312 band boxes that are ticked, as a list.
-- An email address or a US phone number an applicant typed into its description is taken out: SatTrack publishes no contact
-- details. ICFS holds no satellite count, height or tilt as data, so none is made up here: a count comes only from a notice's
-- sentence (int__fcc__notice_entry).
with cte_stg__fcc__icfs_filing as (
    select
        fcc_file_number
        , icfs_filing_type
        , icfs_applicant_name
        , icfs_applicant_frn
        , icfs_application_description
        , icfs_call_sign
        , icfs_state
        , icfs_last_action
        , icfs_last_action_date
        , icfs_date_filed
        , icfs_grant_date
        , icfs_term_begin
        , icfs_term_end
        , icfs_accepted_pn_date
        , icfs_action_pn_date
        , icfs_312_class_of_station
        , icfs_sat_satellite_name
        , icfs_312_nature_of_service_list
        , icfs_s1_orbit_type
        , flag_icfs_312_vhf_band
        , flag_icfs_312_uhf_band
        , flag_icfs_312_l_band
        , flag_icfs_312_s_band
        , flag_icfs_312_c_band
        , flag_icfs_312_x_band
        , flag_icfs_312_ku_band
        , flag_icfs_312_ka_band
        , flag_icfs_312_v_band
        , _loaded_at
    from {{ ref('stg__fcc__icfs_filing') }}
    where fcc_file_number is not null
)

, cte_lists as (
    select
        fcc_file_number
        , regexp_extract(fcc_file_number, '^SAT-([A-Z/]{3})-', 1) as fcc_filing_kind_code
        , coalesce(string_split(icfs_312_nature_of_service_list, '|'), cast([] as varchar[])) as icfs_312_nature_of_service_list
        , coalesce(string_split(icfs_s1_orbit_type, '|'), cast([] as varchar[])) as orbit_types
        , coalesce(
            string_split(
                nullif(
                    concat_ws(
                        '|'
                        , case when flag_icfs_312_vhf_band = 1 then 'VHF' end
                        , case when flag_icfs_312_uhf_band = 1 then 'UHF' end
                        , case when flag_icfs_312_l_band = 1 then 'L' end
                        , case when flag_icfs_312_s_band = 1 then 'S' end
                        , case when flag_icfs_312_c_band = 1 then 'C' end
                        , case when flag_icfs_312_x_band = 1 then 'X' end
                        , case when flag_icfs_312_ku_band = 1 then 'Ku' end
                        , case when flag_icfs_312_ka_band = 1 then 'Ka' end
                        , case when flag_icfs_312_v_band = 1 then 'V' end
                    )
                    , ''
                )
                , '|'
            )
            , cast([] as varchar[])
        ) as fcc_frequency_bands
    from cte_stg__fcc__icfs_filing
)

, cte_final as (
    select
        f.fcc_file_number
        , nullif(l.fcc_filing_kind_code, '') as fcc_filing_kind_code
        , cast(coalesce(l.fcc_filing_kind_code in ('LOA', 'PDR', 'LOI', 'PPL'), false) as integer) as flag_new_system_request
        , case
            when l.fcc_filing_kind_code = 'LOA' then 'new_licence'
            when l.fcc_filing_kind_code in ('LOI', 'PDR', 'PPL') then 'us_market_access'
            when l.fcc_filing_kind_code in ('AMD', 'APL') then 'amendment'
            when l.fcc_filing_kind_code in ('MOD', 'MPL') then 'modification'
            when l.fcc_filing_kind_code = 'STA' then 'temporary_authority'
            when l.fcc_filing_kind_code in ('ASG', 'T/C') then 'transfer'
            else 'other'
        end as fcc_request_kind
        , f.icfs_filing_type
        , f.icfs_applicant_name
        , f.icfs_applicant_frn
        , regexp_replace(
            regexp_replace(f.icfs_application_description, '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', '[email removed]', 'g')
            , '(?:\+?1[-. ])?(?:\(\d{3}\)\s?|\b\d{3}[-. ])\d{3}[-.]\d{4}\b', '[phone removed]', 'g'
        ) as icfs_application_description
        , f.icfs_call_sign
        , f.icfs_sat_satellite_name
        , f.icfs_312_class_of_station
        , l.icfs_312_nature_of_service_list
        , case
            when list_contains(l.orbit_types, 'Geostationary (GSO)') and list_contains(l.orbit_types, 'Non-Geostationary (NGSO)') then 'GSO and NGSO'
            when list_contains(l.orbit_types, 'Geostationary (GSO)') then 'GSO'
            when list_contains(l.orbit_types, 'Non-Geostationary (NGSO)') then 'NGSO'
            when f.icfs_312_class_of_station like 'Geostationary%' then 'GSO'
            when f.icfs_312_class_of_station like 'Non-Geostationary%' then 'NGSO'
        end as fcc_orbit_type
        , l.fcc_frequency_bands
        , f.icfs_state
        , f.icfs_last_action
        , f.icfs_last_action_date
        , f.icfs_date_filed
        , f.icfs_grant_date
        , f.icfs_term_begin
        , f.icfs_term_end
        , f.icfs_accepted_pn_date
        , f.icfs_action_pn_date
        , f._loaded_at as icfs_read_at
        , {{ helper__audit_fields() }}
    from cte_stg__fcc__icfs_filing as f
    inner join cte_lists as l on l.fcc_file_number = f.fcc_file_number
)

select * from cte_final
