{{ config(severity='warn') }}
-- Warns when an FCC list (D-140) holds more or fewer "Date filed:" lines than entries read from it, or an entry was read
-- without its applicant, its kind of request or, for a new action in a list of decisions, its outcome. Each means the
-- FCC changed the layout: the notice's text is kept, so once the rule is fixed the next run reads it again.
with cte_stg__fcc__notice as (
    select
        fcc_notice_id
        , fcc_notice_text
    from {{ ref('stg__fcc__notice') }}
    where flag_satellite_notice = 1
        and regexp_matches(left(fcc_notice_text, 1500), '\n *Report No\. SAT-')
)

, cte_expected as (
    select
        fcc_notice_id
        , len(regexp_extract_all(fcc_notice_text, '\n *Date [Ff]iled:')) as expected_entries
    from cte_stg__fcc__notice
)

, cte_int__fcc__notice_entry as (
    select
        fcc_notice_id
        , count(*) as entries
        , count(*) filter (where fcc_applicant_name is null) as without_applicant
        , count(*) filter (where fcc_filing_type is null) as without_type
        , count(*) filter (where fcc_notice_kind = 'action_list' and flag_fcc_note = 0 and fcc_outcome is null) as without_outcome
    from {{ ref('int__fcc__notice_entry') }}
    group by fcc_notice_id
)

select
    'every_list_entry_read' as check_name
    , ex.fcc_notice_id
    , ex.expected_entries
    , coalesce(en.entries, 0) as entries
    , en.without_applicant
    , en.without_type
    , en.without_outcome
from cte_expected as ex
left join cte_int__fcc__notice_entry as en on en.fcc_notice_id = ex.fcc_notice_id
where ex.expected_entries <> coalesce(en.entries, 0)
    or en.without_applicant + en.without_type + en.without_outcome > 0
