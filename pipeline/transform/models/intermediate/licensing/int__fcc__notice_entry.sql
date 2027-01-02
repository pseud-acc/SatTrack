-- One row per satellite file number in each FCC satellite notice (D-140), read from the published text by fixed rules.
--
-- The weekly lists hold one entry per application, in one of two layouts:
--     SAT-LOA-20260310-00117 S3202        Company             or, in most lists of decisions since April 2026, the
--     Date filed: 2026-03-10                                  company on its own line above the file number, and
--     Special Temporary Authority                             "Date of Action:" anywhere between the lines
--     Grant of Authority      Date of Action: 2026-03-24
-- An entry starts at a line that opens with a file number and is followed by a "Date filed:" line, so a file number
-- quoted inside a sentence never starts one. Entries under the heading INFORMATIVE: or CORRECTION: are notes about an
-- earlier filing, not new actions: they are flagged, and their outcome and date restate the earlier action.
-- Any other notice (a ruling, or a notice accepting one application) gives one row per file number near its top.
-- A ruling's outcome is read only from the FCC's grant stamp, the form page some rulings carry, whose facts stand behind
-- printed labels ("ICFS File No(s):", the outcome in capitals, "Licensee/Grantee:", "Action Date:"). A ruling without
-- the stamp, or a file number the stamp doesn't list, gets no outcome: the sentences are worded too freely for a rule.
-- An erratum that "rescinds" document X and "reissues" it "as" document Y puts Y in X's place, when both are held and
-- name the erratum's file number: X then carries fcc_replaced_by_notice_id, and Y the day it was reissued.
--
-- fcc_sentence is the FCC's own words with only line breaks joined. fcc_satellite_count is filled only for a request for
-- a new system, and only when that sentence states exactly one count of the system's satellites, in figures or in millions
-- ("one million", D-151). Otherwise it stays empty and the sentence speaks for itself.
with cte_stg__fcc__notice as (
    select
        fcc_notice_id
        , fcc_notice_text
        , fcc_notice_url
        , _loaded_at
    from {{ ref('stg__fcc__notice') }}
    where flag_satellite_notice = 1
)

, cte_clean_text as (
    -- characters 28 to 31 are used as cut marks below; Word's non-breaking hyphen is one of them, so it becomes a hyphen
    select
        fcc_notice_id
        , fcc_notice_url
        , _loaded_at
        , regexp_replace(regexp_replace(regexp_replace(fcc_notice_text, '\x1E', '-', 'g'), '[\r\f\x1C\x1D\x1F\x{FEFF}]', '', 'g'), '[\t\x{00A0}\x{202F}]', ' ', 'g') as notice_text
    from cte_stg__fcc__notice
)

, cte_heading as (
    select
        fcc_notice_id
        , fcc_notice_url
        , _loaded_at
        , regexp_replace(notice_text, '\n *Page \d+ of \d+ *', '', 'g') as notice_text
        , regexp_extract(left(notice_text, 1500), '\n *Report No\. (SAT-\d+)', 1) as report_number
        , regexp_extract(left(notice_text, 1500), '\n *Report No\. SAT-\d+ +[A-Z][a-z]+day,? +([A-Z][a-z]+ \d{1,2}, \d{4})', 1) as list_date
        , regexp_extract(left(notice_text, 4000), 'Released: *([A-Z][a-z]+ \d{1,2}, \d{4})', 1) as released_date
        , trim(regexp_extract(left(notice_text, 1500), '\n *RE: *([^\n]+)', 1)) as list_title
        , regexp_matches(left(notice_text, 1500), '(?i)\bACCEPTS?\s+FOR\s+FILING\b') as is_acceptance_title
        , regexp_matches(left(notice_text, 2500), '\bAdopted:') as is_adopted_ruling
        , regexp_extract(left(notice_text, 4000), '\bAdopted: *([A-Z][a-z]+ \d{1,2}, \d{4})', 1) as adopted_date
        , regexp_matches(left(notice_text, 1500), '\n *ERRATUM *\n') as is_erratum
    from cte_clean_text
)

, cte_notice as (
    select
        fcc_notice_id
        , fcc_notice_url
        , _loaded_at
        , notice_text
        , nullif(report_number, '') as fcc_report_number
        , cast(try_strptime(coalesce(nullif(list_date, ''), nullif(released_date, '')), '%B %-d, %Y') as date) as fcc_released_date
        , case
            when report_number <> '' and list_title ilike 'Applications Accepted for Filing%' then 'accepted_list'
            when report_number <> '' and list_title ilike 'Actions Taken%' then 'action_list'
            when report_number <> '' then 'other_list'
            when is_acceptance_title and not is_adopted_ruling then 'acceptance_notice'
            else 'ruling'
        end as fcc_notice_kind
        , cast(try_strptime(nullif(adopted_date, ''), '%B %-d, %Y') as date) as adopted_date
        , is_erratum
    from cte_heading
)

, cte_other_text as (
    -- the parts of a ruling whose facts stand behind printed labels: the grant stamp's top, from its heading to the label
    -- "Licensee/Grantee:", the rest of the stamp, and the two document numbers of an erratum. A scanned stamp breaks its
    -- file numbers with spaces ("SAT-AMD-202    10818-00105"), so spaces between two digits are closed. An erratum reads
    -- "hereby rescinds DA 26-1273, and reissues the Memorandum Opinion and Order ... attached to this Erratum as DA-1384"
    select
        fcc_notice_id
        , fcc_notice_kind
        , notice_text
        , adopted_date
        , case when adopted_date is not null then regexp_replace(regexp_extract(notice_text, '(?s)((?:\n *GRANT\b[^\n]*\n.{0,800}?)?ICFS +File +No\(s\):.*?)Licensee/Grantee:', 1), '(\d) +(\d)', '\1\2', 'g') end as stamp_top
        , case when adopted_date is not null then regexp_extract(notice_text, '(?s)ICFS +File +No\(s\):.*?Licensee/Grantee:(.*)$', 1) end as stamp_rest
        , case when is_erratum then regexp_extract(notice_text, '(?is)\brescinds +((?:DA|FCC)[ -]+\d{2}-\d+)\b.{0,60}?\breissues\b.{0,300}?\bas +(?:DA|FCC)[ -]+(?:\d{2}-)?\d+\b', 1) end as rescinded
        , case when is_erratum then regexp_extract(notice_text, '(?is)\brescinds +(?:DA|FCC)[ -]+\d{2}-\d+\b.{0,60}?\breissues\b.{0,300}?\bas +((?:DA|FCC)[ -]+(?:\d{2}-)?\d+)\b', 1) end as reissued
    from cte_notice
    where fcc_notice_kind in ('acceptance_notice', 'ruling')
)

, cte_other_notice as (
    select
        fcc_notice_id
        , fcc_notice_kind
        , notice_text
        , adopted_date
        , stamp_top
        -- "GRANTED-IN-PART/DEFERRED-IN-PART", "G R A N T E D": the words in capitals, with their spaces closed
        , nullif(array_to_string(list_transform(
            regexp_extract_all(stamp_top, '\b(?:G ?R ?A ?N ?T ?E ?D|D ?E ?N ?I ?E ?D|D ?I ?S ?M ?I ?S ?S ?E ?D|D ?E ?F ?E ?R ?R ?E ?D)(?: *- *IN *- *PART)?\b')
            , lambda word: replace(word, ' ', '')
        ), '/'), '') as stamp_outcome
        -- without the short name the order adds in brackets: "Space Exploration Holdings, LLC (SpaceX)"
        , nullif(trim(regexp_replace(regexp_replace(regexp_extract(stamp_rest, '^ *([^\n]*?) *(?: {5,}[^\n]*)?(?:Call Sign:|\n)', 1), ' *\([^()]*\)$', ''), ' +', ' ', 'g')), '') as stamp_grantee_name
        , cast(try_strptime(nullif(regexp_extract(stamp_rest, '\bAction Date: *([A-Z][a-z]+ \d{1,2}, \d{4})', 1), ''), '%B %-d, %Y') as date) as stamp_action_date
        , cast(try_strptime(nullif(regexp_extract(stamp_rest, '\bAction Date: *[A-Z][a-z]+ \d{1,2}, \d{4} *\(as reissued on ([A-Z][a-z]+ \d{1,2}, \d{4})\)', 1), ''), '%B %-d, %Y') as date) as stamp_reissued_date
        -- "DA 26-1273" is the document DA-26-1273; a number printed without its year is in the year of the one it replaces
        , upper(regexp_replace(rescinded, '^([A-Za-z]+)[ -]+', '\1-')) as rescinded_notice_id
        , upper(regexp_replace(
            case when regexp_matches(reissued, '\d{2}-\d+$') then reissued else regexp_replace(reissued, '(\d+)$', regexp_extract(rescinded, '(\d{2}-)\d+$', 1) || '\1') end
            , '^([A-Za-z]+)[ -]+', '\1-'
        )) as reissued_notice_id
    from cte_other_text
)

, cte_list_cut as (
    select
        fcc_notice_id
        , string_split(regexp_replace(notice_text, '\n( *SAT-[A-Z/]{3}-\d{8}-\d{5}[^\n]*\n\s*(?:Date of Action:\s*)?Date [Ff]iled:)', chr(30) || '\1', 'g'), chr(30)) as pieces
    from cte_notice
    where fcc_notice_kind in ('accepted_list', 'action_list', 'other_list')
)

, cte_piece as (
    -- piece 1 is the list's heading; every other piece holds one entry, then the company line of the next one if it has one
    select
        fcc_notice_id
        , unnest(pieces) as piece_text
        , unnest(generate_series(0, len(pieces) - 1)) as entry_order
    from cte_list_cut
)

, cte_piece_parts as (
    select
        fcc_notice_id
        , entry_order
        , piece_text
        , regexp_extract(piece_text, '(SAT-[A-Z/]{3}-\d{8}-\d{5})', 1) as fcc_file_number
        , trim(regexp_replace(regexp_extract(piece_text, 'SAT-[A-Z/]{3}-\d{8}-\d{5}([^\n]*)\n', 1), 'Date of Action:.*$', '')) as beside_file_number
        , trim(regexp_replace(regexp_extract(piece_text, 'Date [Ff]iled: *\d{4}-\d{2}-\d{2}([^\n]*)', 1), 'Date of Action:.*$', '')) as beside_filed_date
        , regexp_extract(piece_text, 'Date [Ff]iled: *(\d{4}-\d{2}-\d{2})', 1) as filed_date
        , regexp_replace(piece_text, '(?s)^.*?Date [Ff]iled:[^\n]*', '') as after_filed_date
        , regexp_replace(regexp_extract(piece_text, '\n([^\n]*[^\s][^\n]*)\s*$', 1), '\d{4}-\d{2}-\d{2} - \d{4}-\d{2}-\d{2}', '') as last_line
        , regexp_extract(piece_text, '\n {8,}([^\n]*,) *\n {8,}[^\n]*[^\s][^\n]*\s*$', 1) as line_before_last
        , regexp_matches(piece_text, '\n *(?:INFORMATIVE|CORRECTIONS?):') as has_note_heading
    from cte_piece
)

, cte_piece_names as (
    select
        fcc_notice_id
        , entry_order
        , fcc_file_number
        , filed_date
        , after_filed_date
        , regexp_extract(beside_file_number, '^[A-Z]*S\d{4,5}(?:/[A-Z]*\d{4,5})*', 0) as call_sign
        , trim(regexp_replace(beside_file_number, '^[A-Z]*S\d{4,5}(?:/[A-Z]*\d{4,5})*', '') || ' ' || beside_filed_date) as name_beside
        , trim(regexp_replace(line_before_last || ' ' || trim(last_line), '- ([A-Z])', '-\1', 'g')) as name_for_next
        , line_before_last
        , has_note_heading
    from cte_piece_parts
)

, cte_entry as (
    select
        fcc_notice_id
        , entry_order
        , fcc_file_number
        , filed_date
        , call_sign
        , case when name_beside = '' then lag(name_for_next) over (partition by fcc_notice_id order by entry_order) else regexp_replace(name_beside, '- ([A-Z])', '-\1', 'g') end as applicant_name
        -- the next entry's company line belongs to the next entry
        , case
            when lead(name_beside) over (partition by fcc_notice_id order by entry_order) = '' and line_before_last <> '' then regexp_replace(after_filed_date, '\n[^\n]*\n[^\n]*[^\s][^\n]*\s*$', '')
            when lead(name_beside) over (partition by fcc_notice_id order by entry_order) = '' then regexp_replace(after_filed_date, '\n[^\n]*[^\s][^\n]*\s*$', '')
            else regexp_replace(after_filed_date, '(?s)\n *For more information concerning this Notice.*$', '')
        end as entry_text
        , coalesce(bool_or(has_note_heading) over (partition by fcc_notice_id order by entry_order rows between unbounded preceding and 1 preceding), false) as is_note
    from cte_piece_names
)

, cte_entry_lines as (
    -- the entry's lines, with a period of authority ("2026-04-30 - 2026-06-29") cut out so it is never read as the action's date
    select
        fcc_notice_id
        , entry_order
        , fcc_file_number
        , filed_date
        , call_sign
        , applicant_name
        , is_note
        , list_transform(string_split(regexp_replace(entry_text, '\d{4}-\d{2}-\d{2} *- *\d{4}-\d{2}-\d{2}', '', 'g'), chr(10)), lambda line: rtrim(line)) as entry_lines
        , regexp_replace(regexp_replace(entry_text, '(?s)\n *Nature of Service:.*$', ''), '\d{4}-\d{2}-\d{2} *- *\d{4}-\d{2}-\d{2}', '', 'g') as entry_head
    from cte_entry
    where entry_order > 0
)

, cte_entry_fields as (
    select
        fcc_notice_id
        , entry_order
        , fcc_file_number
        , filed_date
        , call_sign
        , applicant_name
        , is_note
        , entry_lines
        , trim(regexp_extract(entry_head, '\n *([^\s][^\n]*?)(?:  [^\n]*)?(?:\n|$)', 1)) as filing_type
        , regexp_extract(entry_head, '(\d{4}-\d{2}-\d{2}) *(?:\n|$)', 1) as action_date
        , trim(regexp_extract(entry_head, '\n *((?:Grant|Den|Dismiss|Withdr|Surrender|Return|Rescind|Cancel|Terminat|Deferred)[^\n.]*?)(?:  [^\n]*)?(?:\n|$)', 1)) as outcome
    from cte_entry_lines
)

, cte_entry_prose as (
    -- the entry's sentences only: its form lines and bullet lists become paragraph breaks
    select
        fcc_notice_id
        , entry_order
        , fcc_file_number
        , filed_date
        , call_sign
        , applicant_name
        , is_note
        , filing_type
        , action_date
        , outcome
        , array_to_string(list_transform(entry_lines, lambda line: case
            when regexp_matches(line, '^ *(?:\d{4}-\d{2}-\d{2}|[^ ]?•.*|(?:Nature of Service|INFORMATIVE|CORRECTIONS?|FROM|TO|Current licensee):.*)?$') then ''
            when contains(line, 'Date of Action:') or regexp_matches(line, ' \d{4}-\d{2}-\d{2}$') and not regexp_matches(line, '[a-z] \d{4}-\d{2}-\d{2}$') then ''
            when regexp_extract(trim(line), '^(.*?)(?:  .*)?$', 1) in (filing_type, outcome) then ''
            else line
        end), chr(10)) as prose
    from cte_entry_fields
)

, cte_list_row as (
    select
        n.fcc_notice_id
        , e.entry_order
        , e.fcc_file_number
        , try_cast(e.filed_date as date) as fcc_filed_date
        , nullif(e.call_sign, '') as fcc_call_sign
        , nullif(e.applicant_name, '') as fcc_applicant_name
        , nullif(e.filing_type, '') as fcc_filing_type
        , case when n.fcc_notice_kind = 'action_list' then try_cast(nullif(e.action_date, '') as date) end as fcc_action_date
        -- a few entries leave the form line out and give the outcome as their sentence ("Granted, with conditions.")
        , case when n.fcc_notice_kind = 'action_list' then coalesce(nullif(e.outcome, ''), nullif(regexp_extract(e.prose, '^\s*((?:Granted|Denied|Dismissed|Withdrawn)[^\n.]*)\.', 1), '')) end as fcc_outcome
        , cast(e.is_note as integer) as flag_fcc_note
        , e.prose
    from cte_entry_prose as e
    inner join cte_notice as n on n.fcc_notice_id = e.fcc_notice_id
)

, cte_other_file_number as (
    select
        fcc_notice_id
        , notice_text
        , fcc_notice_kind
        , adopted_date
        , stamp_top
        , stamp_outcome
        , stamp_grantee_name
        , stamp_action_date
        , stamp_reissued_date
        , rescinded_notice_id
        , reissued_notice_id
        , unnest(list_distinct(regexp_extract_all(left(notice_text, 2500), 'SAT-[A-Z/]{3}-\d{8}-\d{5}'))) as fcc_file_number
    from cte_other_notice
)

, cte_other_of_file as (
    -- beside each document, the others that name the same file number and what an erratum among them replaces
    select
        fcc_notice_id
        , fcc_notice_kind
        , notice_text
        , adopted_date
        , stamp_outcome
        , stamp_grantee_name
        , stamp_action_date
        , stamp_reissued_date
        , fcc_file_number
        , contains(stamp_top, fcc_file_number) as is_on_stamp
        , list(fcc_notice_id) over (partition by fcc_file_number) as held_notice_ids
        , list(struct_pack(old_id := rescinded_notice_id, new_id := reissued_notice_id)) filter (where rescinded_notice_id <> '' and rescinded_notice_id <> reissued_notice_id) over (partition by fcc_file_number) as replacements
    from cte_other_file_number
)

, cte_other_row as (
    -- the opening paragraph: "By this Public Notice, ...", "Today, we ..." or "In this Order, ..."
    select
        fcc_notice_id
        , row_number() over (partition by fcc_notice_id order by fcc_file_number) as entry_order
        , fcc_file_number
        , cast(null as date) as fcc_filed_date
        , cast(null as varchar) as fcc_call_sign
        , cast(null as varchar) as fcc_applicant_name
        , case when is_on_stamp then stamp_grantee_name end as fcc_grantee_name
        , cast(null as varchar) as fcc_filing_type
        -- a stamp that leaves "Action Date:" blank takes the day the ruling was adopted
        , case when is_on_stamp and stamp_outcome is not null then coalesce(stamp_action_date, adopted_date) end as fcc_action_date
        , case when is_on_stamp then stamp_outcome end as fcc_outcome
        , case when fcc_notice_kind = 'ruling' then adopted_date end as fcc_adopted_date
        , case
            when len(list_filter(replacements, lambda r: r.new_id = fcc_notice_id and list_contains(held_notice_ids, r.old_id))) > 0 then adopted_date
            when is_on_stamp then stamp_reissued_date
        end as fcc_reissued_date
        , list_filter(replacements, lambda r: r.old_id = fcc_notice_id and list_contains(held_notice_ids, r.new_id))[1].new_id as fcc_replaced_by_notice_id
        , 0 as flag_fcc_note
        , regexp_extract(notice_text, '\n *(?:1\. +)?((?:Today|(?:By|In) this (?:Public Notice|Order|Memorandum|Declaratory))\b[^\n]*(?:\n[^\n]*[^\s][^\n]*)*)', 1) as prose
    from cte_other_of_file
)

, cte_all_row as (
    select
        fcc_notice_id
        , entry_order
        , fcc_file_number
        , fcc_filed_date
        , fcc_call_sign
        , fcc_applicant_name
        , cast(null as varchar) as fcc_grantee_name
        , fcc_filing_type
        , fcc_action_date
        , fcc_outcome
        , cast(null as date) as fcc_adopted_date
        , cast(null as date) as fcc_reissued_date
        , cast(null as varchar) as fcc_replaced_by_notice_id
        , flag_fcc_note
        , prose
    from cte_list_row

    union all

    select
        fcc_notice_id
        , entry_order
        , fcc_file_number
        , fcc_filed_date
        , fcc_call_sign
        , fcc_applicant_name
        , fcc_grantee_name
        , fcc_filing_type
        , fcc_action_date
        , fcc_outcome
        , fcc_adopted_date
        , fcc_reissued_date
        , fcc_replaced_by_notice_id
        , flag_fcc_note
        , prose
    from cte_other_row
)

, cte_all_row_kind as (
    -- a request for a new system is a licence (LOA), US market access for a foreign one (PDR, PPL) or a letter of intent (LOI)
    select
        r.fcc_notice_id
        , r.entry_order
        , r.fcc_file_number
        , regexp_extract(r.fcc_file_number, '^SAT-([A-Z/]{3})-', 1) as fcc_filing_kind_code
        , r.fcc_filed_date
        , r.fcc_call_sign
        , r.fcc_applicant_name
        , r.fcc_grantee_name
        , r.fcc_filing_type
        , r.fcc_action_date
        , r.fcc_outcome
        , r.fcc_adopted_date
        , r.fcc_reissued_date
        , r.fcc_replaced_by_notice_id
        , r.flag_fcc_note
        , r.prose
        , n.fcc_notice_kind in ('accepted_list', 'acceptance_notice') as is_request
    from cte_all_row as r
    inner join cte_notice as n on n.fcc_notice_id = r.fcc_notice_id
)

, cte_sentence_list as (
    -- lines joined, blank lines kept as breaks, then cut after a full stop unless it ends an abbreviation or an initial
    select
        fcc_notice_id
        , entry_order
        , fcc_file_number
        , fcc_filed_date
        , fcc_call_sign
        , fcc_applicant_name
        , fcc_grantee_name
        , fcc_filing_type
        , fcc_filing_kind_code
        , fcc_action_date
        , fcc_outcome
        , fcc_adopted_date
        , fcc_reissued_date
        , fcc_replaced_by_notice_id
        , flag_fcc_note
        , cast(fcc_filing_kind_code in ('LOA', 'PDR', 'LOI', 'PPL') as integer) as flag_new_system_request
        , is_request
        , list_filter(list_transform(string_split(
            regexp_replace(
                regexp_replace(
                    regexp_replace(regexp_replace(regexp_replace(prose, '([A-Za-z0-9])- *\n *([A-Za-z0-9])', '\1-\2', 'g'), '\n\s*\n', chr(29), 'g'), '\s+', ' ', 'g')
                    , '\b(Inc|Corp|Ltd|Co|[Nn]os?|rel|L\.?L\.?C|L\.P|U\.S|B\.V|S\.A|e\.g|i\.e|et al|cf|para|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec|[A-Z])\. ', '\1.' || chr(28), 'g')
                -- a footnote printed inside the text follows its sentence with no space ("Earendil-1.Reflect Orbital ...")
                , '([.!?][")”]*)(?: |([A-Z][a-z]))', '\1' || chr(29) || '\2', 'g')
            , chr(29)), lambda s: trim(replace(s, chr(28), ' '))), lambda s: s <> '') as sentences
    from cte_all_row_kind
)

, cte_sentence as (
    select
        fcc_notice_id
        , entry_order
        , fcc_file_number
        , fcc_filed_date
        , fcc_call_sign
        , fcc_applicant_name
        , fcc_grantee_name
        , fcc_filing_type
        , fcc_filing_kind_code
        , fcc_action_date
        , fcc_outcome
        , fcc_adopted_date
        , fcc_reissued_date
        , fcc_replaced_by_notice_id
        , flag_fcc_note
        , case
            when flag_new_system_request = 1 and is_request
                then coalesce(list_filter(sentences, lambda s: regexp_matches(s, '(?i)\b(?:\d[\d,]*|million|hundred|thousand)\b[^.]{0,60}\b(?:satellites|spacecraft|space stations)\b'))[1], sentences[1])
            else sentences[1]
        end as fcc_sentence
        -- "one million" and "2 million" put in figures, to read a count from; fcc_sentence stays the FCC's own words
        , regexp_replace(regexp_replace(fcc_sentence, '(?i)\bone million\b', '1,000,000', 'g'), '(?i)\b(\d{1,3}) million\b', '\1,000,000', 'g') as sentence_in_figures
        , flag_new_system_request
        , is_request
    from cte_sentence_list
)

, cte_count as (
    select
        fcc_notice_id
        , entry_order
        , fcc_file_number
        , fcc_filed_date
        , fcc_call_sign
        , fcc_applicant_name
        , fcc_grantee_name
        , fcc_filing_type
        , fcc_filing_kind_code
        , fcc_action_date
        , fcc_outcome
        , fcc_adopted_date
        , fcc_reissued_date
        , fcc_replaced_by_notice_id
        , flag_fcc_note
        , fcc_sentence
        , sentence_in_figures
        , flag_new_system_request
        , case
            when flag_new_system_request = 1 and is_request
                then list_distinct(regexp_extract_all(sentence_in_figures, '(?i)\b(?:(?:constellation|system)[^.;,]{0,40}?\b(?:of|comprising|comprised of)|will (?:comprise|consist of))\s+(?:up to |approximately |a total of )*(\d{1,3}(?:,\d{3})+|\d+)\s+(?:[a-z()/-]+\s+){0,6}?(?:satellites|spacecraft|space stations)\b', 1))
        end as counts
        -- "22 satellites in each of 24 orbital planes" describes the layout, not another total
        , list_distinct(regexp_extract_all(regexp_replace(sentence_in_figures, '(?i)\b\d+ satellites (?:in each|per)\b', '', 'g'), '(?i)\b(\d{1,3}(?:,\d{3})+|\d+)\s+(?:[a-z()/-]+\s+){0,6}?(?:satellites|spacecraft|space stations)\b', 1)) as all_counts
    from cte_sentence
)

, cte_final as (
    select
        c.fcc_notice_id
        , cast(c.entry_order as integer) as fcc_entry_order
        , c.fcc_file_number
        , n.fcc_notice_kind
        , n.fcc_report_number
        , n.fcc_released_date
        , n.fcc_notice_url
        , c.flag_fcc_note
        , c.fcc_applicant_name
        , c.fcc_grantee_name
        , c.fcc_call_sign
        , c.fcc_filed_date
        , c.fcc_filing_type
        , c.flag_new_system_request
        , c.fcc_filing_kind_code
        , c.fcc_action_date
        , c.fcc_outcome
        -- the lists' own rule: "The effective date of these actions is the release date of this Notice, except where an
        -- effective date is specified". A note without a date restates something older, so it gets none
        , coalesce(c.fcc_action_date, case when c.fcc_outcome is not null and c.flag_fcc_note = 0 then n.fcc_released_date end) as fcc_decided_date
        , case
            when replace(c.fcc_outcome, '-', ' ') ilike 'Grant%in Part%' then 'granted_in_part'
            when c.fcc_outcome ilike 'Grant%' then 'granted'
            when c.fcc_outcome ilike 'Denied%' then 'denied'
            when c.fcc_outcome ilike 'Dismiss%' then 'dismissed'
            when c.fcc_outcome ilike 'Withdr%' then 'withdrawn'
            when c.fcc_outcome ilike 'Surrender%' then 'surrendered'
            when c.fcc_outcome is not null then 'other'
        end as fcc_outcome_group
        , c.fcc_adopted_date
        , c.fcc_reissued_date
        , c.fcc_replaced_by_notice_id
        , c.fcc_sentence
        -- one count, and no second count anywhere in the sentence that could be the right one
        , case when len(c.counts) = 1 and len(c.all_counts) = 1 then try_cast(replace(c.counts[1], ',', '') as integer) end as fcc_satellite_count
        , case
            when len(c.counts) = 1 and len(c.all_counts) = 1 then cast(regexp_matches(c.sentence_in_figures, '(?i)\bup to (?:\w+ ){0,3}?' || c.counts[1] || '\b') as integer)
        end as flag_satellite_count_is_maximum
        , n._loaded_at as fcc_read_at
        , {{ helper__audit_fields() }}
    from cte_count as c
    inner join cte_notice as n on n.fcc_notice_id = c.fcc_notice_id
)

select * from cte_final
