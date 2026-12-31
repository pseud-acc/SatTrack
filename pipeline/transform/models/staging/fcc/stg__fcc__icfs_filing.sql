-- 1:1 with raw_fcc.icfs_filing (the FCC's filing system, ICFS, one row per satellite file number, D-146): rename + cast only.
-- The FCC's yes/no fields arrive as the words true and false. Its JSON columns (s1, attachments, public_notices) stay in raw.
with cte_final as (
    select
        cast(nullif(trim("file_number"), '') as varchar) as fcc_file_number
        , cast(nullif("filing_type", '') as varchar) as icfs_filing_type
        , cast(nullif("applicant_name", '') as varchar) as icfs_applicant_name
        , cast(nullif("applicant_frn", '') as varchar) as icfs_applicant_frn
        , cast(nullif("application_description", '') as varchar) as icfs_application_description
        , cast(nullif("call_sign", '') as varchar) as icfs_call_sign
        , cast(nullif("state", '') as varchar) as icfs_state
        , cast(nullif("last_action", '') as varchar) as icfs_last_action
        , try_cast(nullif("last_action_date", '') as date) as icfs_last_action_date
        , try_cast(nullif("date_filed", '') as timestamp) as icfs_date_filed
        , try_cast(nullif("grant_date", '') as date) as icfs_grant_date
        , try_cast(nullif("term_begin", '') as date) as icfs_term_begin
        , try_cast(nullif("term_end", '') as date) as icfs_term_end
        , try_cast(nullif("accepted_pn_date", '') as date) as icfs_accepted_pn_date
        , try_cast(nullif("action_pn_date", '') as date) as icfs_action_pn_date
        , cast(nullif("312_class_of_station", '') as varchar) as icfs_312_class_of_station
        , cast(nullif("sat_satellite_name", '') as varchar) as icfs_sat_satellite_name
        , cast(nullif("312_nature_of_service_list", '') as varchar) as icfs_312_nature_of_service_list
        , cast(nullif("s1__s1_orbit_type", '') as varchar) as icfs_s1_orbit_type
        , cast(try_cast(nullif("312_vhf_band", '') as boolean) as integer) as flag_icfs_312_vhf_band
        , cast(try_cast(nullif("312_uhf_band", '') as boolean) as integer) as flag_icfs_312_uhf_band
        , cast(try_cast(nullif("312_l_band", '') as boolean) as integer) as flag_icfs_312_l_band
        , cast(try_cast(nullif("312_s_band", '') as boolean) as integer) as flag_icfs_312_s_band
        , cast(try_cast(nullif("312_c_band", '') as boolean) as integer) as flag_icfs_312_c_band
        , cast(try_cast(nullif("312_x_band", '') as boolean) as integer) as flag_icfs_312_x_band
        , cast(try_cast(nullif("312_ku_band", '') as boolean) as integer) as flag_icfs_312_ku_band
        , cast(try_cast(nullif("312_ka_band", '') as boolean) as integer) as flag_icfs_312_ka_band
        , cast(try_cast(nullif("312_v_band", '') as boolean) as integer) as flag_icfs_312_v_band
        , cast(_loaded_at as timestamp) as _loaded_at
        , _run_id
    from {{ source('fcc', 'icfs_filing') }}
)

select * from cte_final
