-- One row per FCC satellite file number: whether the filing is for a fleet or a single satellite, and what says so (D-151),
-- beside the request itself, which is carried through unchanged so that the mart reads one model.
-- "fleet" means two or more satellites, "single_satellite" one satellite, other craft, or place in geostationary orbit.
-- Fixed rules only, read in this order; the first that applies decides. No list of companies or file numbers. A filing
-- nothing decides stays null: 47 CFR 25.114 lets one application cover "a GSO space station or NGSO space station or
-- space-station constellation", so a non-geostationary orbit alone never decides.
--   1. satellite_count: the count a notice states for a new system (int__fcc__notice_entry).
--   2. geostationary_orbit: the filing system gives a geostationary orbit and no other. A transfer can move several licences,
--      so there it needs a call sign, and one only.
--   3. count_in_words: the words give two or more satellites ("two small satellites", "a 4,408-satellite ...").
--   4. named_as_constellation: the words say constellation or non-geostationary system or, when the filing system gives a
--      non-geostationary orbit, the words or the satellite's name say satellite system or network, or name two craft.
--   5. geostationary_words: the words name a geostationary orbit or a longitude, and nothing non-geostationary.
--   6. one_craft_named: a request for something new asks for one craft ("to launch a satellite", "authority for its X83
--      satellite"), and its words never name more.
--   7. same_call_sign: the filings under the same call sign that rules 1 to 6 decide all have one answer.
-- The words are the FCC's sentences in its notices and the applicant's description in the filing system.
with cte_int__fcc__application_request as (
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
        , fcc_notice_sentences
    from {{ ref('int__fcc__application_request') }}
)

, cte_words as (
    -- lengths of time, frequencies and distances are cut out first, so "60 days" or "8,025 MHz" is never read as a count
    select
        a.fcc_file_number
        , a.flag_new_system_request
        , a.fcc_request_kind
        , a.fcc_satellite_count
        , a.fcc_orbit_type
        , coalesce(a.icfs_call_sign, a.fcc_call_sign) as call_sign
        , coalesce(a.icfs_sat_satellite_name, '') as satellite_name
        , coalesce(a.fcc_request_sentence, '') as request_sentence
        , coalesce(a.icfs_application_description, '') as description
        , regexp_replace(
            concat_ws(' ', a.fcc_notice_sentences, a.icfs_application_description)
            , '(?i)\b(?:\d[\d,.]*|two|three|four|five|six|seven|eight|nine|ten)[- ]?(?:days?|months?|years?|degrees?|[kMG]Hz|km|kilometers?|percent)\b'
            , ''
            , 'g'
        ) as all_words
    from cte_int__fcc__application_request as a
)

, cte_signals as (
    select
        fcc_file_number
        , flag_new_system_request
        , fcc_request_kind
        , fcc_satellite_count
        , fcc_orbit_type
        , call_sign
        , coalesce(try_cast(replace(regexp_extract(all_words, '(?i)(?:^|[^\w-])(\d[\d,]*)-satellite\b', 1), ',', '') as integer) >= 2, false)
            -- never "EchoStar 2 satellite", where the number is part of a name
            or coalesce(try_cast(replace(regexp_extract(all_words, '(?i)\b(?:an?|of)\s+(\d[\d,]*) satellite\b', 1), ',', '') as integer) >= 2, false)
            or regexp_matches(all_words, '(?i)\bone million satellites\b')
            or regexp_matches(
                all_words
                , '(?i)\b(?:operate|launch|deploy|add|of|for|comprising|includ(?:e|es|ing)|up to)\s+(?:two|three|four|five|six|seven|eight|nine|ten|twelve|[2-9]|\d{2,3}|\d{1,3}(?:,\d{3})+)\s+(?:[\w-]+\s+){0,4}(?:satellites|spacecrafts?|space stations)\b'
            ) as is_count_in_words
        , regexp_matches(all_words, '(?i)\bconstellation\b|\b(?:NGSO|non[-−]?\s?geostationary)\b[^.]{0,60}\bsystem\b')
            or coalesce(fcc_orbit_type = 'NGSO', false) and (
                regexp_matches(all_words, '(?i)\bfleet of\b|\bsatellite (?:system|network)\b')
                or regexp_matches(satellite_name, '(?i)\b(?:constellation|system|network)\b|\w-?\d+[A-Z]?\s*(?:,|and|&)\s*(?:and\s+)?\w[\w.-]*[ -]?\d')
            ) as is_named_as_constellation
        , coalesce(fcc_orbit_type, 'GSO') = 'GSO'
            and not regexp_matches(all_words, '(?i)\bNGSO\b|non[-−]?\s?geostationary')
            and regexp_matches(all_words, '(?i)\b(?:GSO|geostationary|geosynchronous)\b|\d(?:\.\d+)?\s*[°º]\s*[EW]\b|\b\d{1,3}(?:\.\d+)?\s*(?:[°º]|degrees)?\s*[EW]\.?\s?L\b|\borbital (?:location|position)\b')
            as is_geostationary_in_words
        , flag_new_system_request = 1
            and not regexp_matches(request_sentence || ' ' || description, '(?i)\b(?:satellites|spacecrafts|space stations|vehicles|landers|systems?|networks?|fleet|series)\b')
            and (
                regexp_matches(request_sentence, '(?i)\b(?:a|an|one|single|the)\b[^.;]{0,90}?\b(?:satellite|spacecraft|space station|vehicle|lander|capsule|mission)\b')
                or regexp_matches(description, '(?i)\b(?:operate|launch|deploy)\s+(?:and (?:operate|deploy)\s+)?(?:a|an|one|its|single)\s+(?:[\w.-]+\s+){0,6}?(?:satellite|spacecraft|space station|lander|capsule)\b')
                or regexp_matches(description, '(?i)\b(?:authority|authorization|permission|licen[cs]e)\s+for\s+(?:a|an|one|its|single)\s+(?:[\w.()-]+\s+){0,6}?(?:satellite|spacecraft|space station|lander|capsule)\b')
            ) as is_one_craft_named
    from cte_words
)

, cte_own_answer as (
    select
        fcc_file_number
        , call_sign
        , case
            when fcc_satellite_count is not null then 'satellite_count'
            when fcc_orbit_type = 'GSO' and (coalesce(fcc_request_kind, '') <> 'transfer' or regexp_full_match(call_sign, '[A-Z]*\d+')) then 'geostationary_orbit'
            when is_count_in_words then 'count_in_words'
            when is_named_as_constellation then 'named_as_constellation'
            when is_geostationary_in_words then 'geostationary_words'
            when is_one_craft_named then 'one_craft_named'
        end as own_reason
        , case
            when fcc_satellite_count >= 2 then 'fleet'
            when fcc_satellite_count is not null then 'single_satellite'
            when fcc_orbit_type = 'GSO' and (coalesce(fcc_request_kind, '') <> 'transfer' or regexp_full_match(call_sign, '[A-Z]*\d+')) then 'single_satellite'
            when is_count_in_words or is_named_as_constellation then 'fleet'
            when is_geostationary_in_words or is_one_craft_named then 'single_satellite'
        end as own_answer
    from cte_signals
)

, cte_call_sign_answer as (
    select
        call_sign
        , min(own_answer) as call_sign_answer
    from cte_own_answer
    where call_sign is not null
        and own_answer is not null
    group by call_sign
    having count(distinct own_answer) = 1
)

, cte_final as (
    select
        a.fcc_file_number
        , a.fcc_filing_kind_code
        , a.fcc_filing_type
        , a.flag_new_system_request
        , a.fcc_applicant_name
        , a.fcc_grantee_name
        , a.fcc_call_sign
        , a.fcc_filed_date
        , a.fcc_accepted_date
        , a.fcc_request_notice_id
        , a.fcc_request_notice_url
        , a.fcc_request_sentence
        , a.fcc_satellite_count
        , a.flag_satellite_count_is_maximum
        , a.fcc_latest_decided_date
        , a.fcc_latest_outcome
        , a.fcc_latest_outcome_group
        , a.fcc_latest_outcome_sentence
        , a.fcc_latest_outcome_notice_id
        , a.fcc_latest_outcome_notice_url
        , a.fcc_latest_reissued_date
        , a.fcc_latest_reissued_notice_id
        , a.fcc_notice_count
        , a.flag_fcc_caught_up
        , a.fcc_last_read_at
        , a.fcc_satellite_count_source
        , a.flag_icfs_record
        , a.fcc_request_kind
        , a.icfs_filing_type
        , a.icfs_applicant_name
        , a.icfs_applicant_frn
        , a.icfs_application_description
        , a.icfs_call_sign
        , a.icfs_sat_satellite_name
        , a.icfs_312_class_of_station
        , a.icfs_312_nature_of_service_list
        , a.fcc_orbit_type
        , a.fcc_frequency_bands
        , a.icfs_state
        , a.icfs_last_action
        , a.icfs_last_action_date
        , a.icfs_date_filed
        , a.icfs_grant_date
        , a.icfs_term_begin
        , a.icfs_term_end
        , a.icfs_accepted_pn_date
        , a.icfs_action_pn_date
        , a.icfs_read_at
        , a.flag_icfs_caught_up
        , a.icfs_fetched_at
        , coalesce(o.own_answer, c.call_sign_answer) as fcc_fleet_or_single_satellite
        , coalesce(o.own_reason, case when c.call_sign_answer is not null then 'same_call_sign' end) as fcc_fleet_or_single_satellite_basis
        , {{ helper__audit_fields() }}
    from cte_int__fcc__application_request as a
    inner join cte_own_answer as o on o.fcc_file_number = a.fcc_file_number
    left join cte_call_sign_answer as c on c.call_sign = o.call_sign
)

select * from cte_final
