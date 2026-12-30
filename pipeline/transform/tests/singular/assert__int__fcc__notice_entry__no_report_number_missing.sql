{{ config(severity='warn') }}
-- Warns when a weekly FCC satellite list was missed (D-140). Both kinds of list share one running report number
-- (SAT-02062, SAT-02063, ...), so a number absent between two that were read is a list this download did not find.
-- Checked only once the reading has caught up: until then the lists arrive series by series.
with cte_int__fcc__notice_entry as (
    select distinct
        try_cast(right(fcc_report_number, 5) as integer) as report_number
    from {{ ref('int__fcc__notice_entry') }}
    where fcc_report_number is not null
)

, cte_stg__fcc__read_progress as (
    select
        min(flag_fcc_caught_up) as flag_fcc_caught_up
    from {{ ref('stg__fcc__read_progress') }}
)

, cte_with_previous as (
    select
        report_number
        , lag(report_number) over (order by report_number) as previous_report_number
    from cte_int__fcc__notice_entry
)

select
    'no_report_number_missing' as check_name
    , w.previous_report_number
    , w.report_number
from cte_with_previous as w
cross join cte_stg__fcc__read_progress as p
where p.flag_fcc_caught_up = 1
    and w.report_number > w.previous_report_number + 1
