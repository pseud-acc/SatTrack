# D-146 US satellite filings: the FCC's filing system becomes the record, its notices keep the counts

**Status:** Proposed, awaiting the owner's approval of the PR · **Date:** 2026-12-31 · **PRs:** this one
**Component:** pipeline (`sattrack_ingest/fcc_icfs.py`, `raw_fcc.icfs_filing`, `int__fcc__icfs_filing`, `fct__fcc_application`), dataset `fcc_filings` · **Tier:** light (contained)

Builds on D-140, which stays in force. D-140 listed the FCC's filing system among its options with "no documented address for programs
was found", and "the FCC offers its filings in a form programs can read" among its revisit triggers. That trigger has fired.

## Context
D-140 reads the FCC's weekly notices from January 2026. It cannot show a filing from before 2026, and it only knows a filing's status when a
list of decisions prints one. On 31 Dec 2026 a public address of the FCC's own filing system was found to answer programs:
`POST https://api.fcc.gov/icfs-public/exp/api/v1/filing`. The FCC's rule 47 CFR 1.10005 calls this system, the International Communications
Filing System (ICFS), "a database, application filing system, and processing system" for its international and satellite services. It lists
7,253 satellite filings from 1960 to today, newest first, each with applicant, status, dates, Form 312 fields and documents.

The owner's words: "FCC source - build now, politely" and "Yes build from the endpoint", with a pull request to approve before it merges.

Two facts shape everything below. **The FCC publishes no documentation and no terms for this address**, so nothing says how often it may be
asked. And **it holds no satellite count, height or tilt as data**: a count is still only in the text of a notice.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **Both, joined by file number; ICFS is the record, notices keep the sentence and the count (chosen)** | Every filing since 1960 with status and dates; counts stay sourced to the FCC's sentence; each field says which source it is from | Two loaders to keep; two sets of names for four fields both sources hold | Fleets' planned sizes need the count; a filings page needs status and history |
| ICFS only, drop the notices loader | One loader | No satellite count anywhere; no outcome in words (ICFS gives unexplained codes); an old filing's decision could be 15 days late | Planned fleet sizes would lose their only source |
| Notices only (D-140 as it is) | Nothing new to run | Nothing before 2026; status only when a list prints it; about 300 requests a day against ICFS's 9 | A filings page would have a year of data |
| ICFS fields copied over the notice's fields of the same meaning | One name per fact | A field would no longer say where its value came from; the two can differ | Against the rule on self-describing records |
| Read every filing one at a time by file number | Fresh status for each | 7,253 requests a pass against an address with no terms | None that the page-walk does not serve |
| Another site's index of ICFS | No load on the FCC | Against our rule on original publishers | None |
| The hand-downloaded Approved Space Station List | Has orbital details | By hand; its page refuses programs, which is never worked around | None |

## Decision
1. **Loader** `sattrack_ingest/fcc_icfs.py`, stage `ingest:fcc_icfs`, just before the notices loader, holding no unit.
2. **Politeness.** At most **6 requests a run**, **10 seconds apart**, one at a time, never retried. 100 filings a page. The client name is
   `SatTrack/1.0 (+https://www.sattrackapp.com; satellite filings reader)`, with no person's details. The FCC's own allowance header is read on
   every answer: when fewer than 5 requests are left the run stops and waits for the reset. A refusal (403, 429) stops the run at once and no
   request is sent for 20 hours, or for the FCC's Retry-After when longer. Nothing is done to get round a refusal: no retry, no other address,
   no other headers, and a redirect is not followed.
3. **What a run reads.** The newest page every run, which notices new filings and changes to the last three and a half months of them.
   Then a walk through the older pages from where the last run stopped: every run until the whole list has been read once, then once a day.
4. **Catch-up.** 73 pages: the first run reads 6, each later run 5 more. **15 runs, a little under four days** at four runs a day.
5. **Changes to old filings.** After the catch-up the walk goes round again for good, 5 pages a day, so **an old filing is read again about
   every 15 days**. That is the limit: a status or date that changes on a filing older than about three and a half months can be up to 15
   days late. Outcomes are covered sooner by the notices' weekly lists of decisions, read daily. Each record carries `icfs_read_at`.
6. **Fail closed.** A page is stored whole or not at all. A missing or renamed field, a wrong page, a changed page size or anything that is not
   the FCC's JSON stores nothing and leaves what was read as it was. A field the FCC adds is ignored and named in the run log.
   When a run skips or stops, the public run report says why and on which page, in one of a fixed set of phrases; the FCC's answer is only ever quoted
   in the private log.
7. **Two sources, never mixed in one field.** `fct__fcc_application` has one row per file number from either source. ICFS's fields keep the
   FCC's own names behind `icfs_` (`icfs_state`, `icfs_last_action`, `icfs_grant_date`). D-140's fields keep their names and their meaning: what
   a notice printed. Where both hold a fact (applicant, call sign, filing type, date filed) both are published. ICFS is the record of the
   filing; the notice is the record of what the FCC announced.
8. **Derived by fixed rule only.** `fcc_request_kind` from the code in the file number; `fcc_orbit_type` from Schedule S, else the Form 312
   class of station; `fcc_frequency_bands` from the Form 312 boxes. **No fleet flag**: nothing in ICFS says how many satellites a filing covers,
   so none is guessed. **No short company names**: ICFS gives none, and no list is written by hand; `icfs_applicant_frn`, the FCC's
   registration number, groups one company's filings. `fcc_satellite_count` stays D-140's, with `fcc_satellite_count_source`.
9. **The FCC's codes are shown, not explained.** `icfs_last_action` (`GRA`, `WTD`, `DSG`, ...) has no published list. `icfs_grant_date`,
   `icfs_term_begin` and `icfs_term_end` can be older than the filing and seem to describe the licence, so they are never shown as the day a
   filing was granted.
10. **Not kept or not published yet.** The antenna beam tables are not kept (three fifths of every page). Documents, frequency rows and the
    FCC's list of public notices per filing are kept in raw and read by no model: the page design, still being chosen, decides how they are
    published. Documents alone would add about 100,000 links to a file the app reads whole.
11. **Credit.** "Source: FCC, International Communications Filing System (ICFS)", beside D-140's line.

## Evidence
Read on 31 Dec 2026: nine requests by the main session, two more while building (a page of 100, and one filing by number). All tests run offline.

- 7,253 satellite filings, 1960 to 28 Dec 2026. A page of 100 took 8 seconds and was 0.9 MB. The newest 100 reach back to 8 Sep 2026.
- Every answer carried `X-RateLimit-Limit: 25` and `X-RateLimit-Remaining: 24`. `X-RateLimit-Reset` read 968, then 576 thirty-seven seconds
  later, so its unit and period are not known. GET answers 405; the address above it 403.
- All 133 satellite filings seen have a file number of the shape `SAT-XXX-yyyymmdd-nnnnn`, and each code always had one filing type.
- `SAT-MOD-20260227-00101`: ICFS `date_filed` 2026-02-28 03:50:53; the FCC's list prints "Date filed: 2026-02-28". One filing compared.
- The same filing, sent in February 2026, has `grant_date` 2024-06-26 and `term_end` 2026-02-28: these dates are the licence's.
- 49 of the newest 100 filings have no Schedule S entry; 47 give no class of station. Temporary authority and transfers mostly have neither.
- A test walks a list of 7,253 with the real constants: 15 runs, 87 requests.

## Data hygiene
| Input | How it arrives | What keeps it fresh | If it stops |
|---|---|---|---|
| ICFS list of satellite filings, newest page | Pipeline, every run (1 request) | Freshness warning after 72 hours without an answer | The last good copy stays; `icfs_fetched_at` shows the date |
| ICFS, older pages | Pipeline: 5 pages a run until read once, then 5 a day | The same; `flag_icfs_caught_up` is 0 until the first walk ends | Each filing keeps `icfs_read_at`, when it was last read |
| The shape of the FCC's answer | Checked on every page | A change stores nothing and shows in the run log | The last good copy stays until the loader is updated |
| The meaning of the FCC's codes and dates | Not published by the FCC | Shown as given, never interpreted | Nothing to go stale |
| Satellite counts | Not in ICFS: the notices' sentences (D-140) | D-140's checks | D-140 |

The FCC publishes no terms for this address. A refusal is never worked around.

## Consequences
- **`fcc_filings` grows** from a few hundred records to about 7,300, and gains 25 fields; none is renamed or removed. `notices` can now be
  empty. The schema number stays 1 (additive). About 12 MB plain, estimated from the ten test filings. No page reads it yet.
- **Reuse.** As D-140: a work of the US Government has no copyright in the US (17 U.S.C. 105). An application's description and name are the
  applicant's words, filed publicly with the FCC. **Not confirmed:** the FCC has said nothing about automated use of this address.
- **Load on the FCC.** 24 requests a day for four days, then 9 a day. D-140's notices loader, about 300 a day, is unchanged.
- **Time.** Under two minutes a run while catching up and once a day after it (6 requests of about 8 seconds, 50 seconds of pauses); about 10 seconds for the other runs.
- **Infrastructure.** No change is needed: no new dataset file, bucket key, secret or workflow setting. `fcc_filings` is already one of the
  kept datasets (`infra/state/sattrack_state.py`). The GitHub runner must be able to reach `api.fcc.gov`; if its addresses are refused, the
  stage reports it and waits.
- **If the FCC refuses for good**, the dataset keeps its last good copy and its dates; the notices go on. Remove the stage and say so here.
- **The FCC is not on the Sources page yet**, as under D-140: the change that first shows this data adds both credits.

## Revisit when
- The FCC answers the owner's email about automated use, or publishes terms or documentation for the address: follow them, whatever they say.
- The address refuses (403 or 429) more than once, or changes shape: stop and decide; never work around it.
- The Part 100 rules take effect. The FCC adopted FCC 26-47 on 22 July 2026, replacing Schedule S with Schedules O and F; it is not yet in
  effect. The `312_` and `s1` field names may change, which the loader will report as a changed shape and stop on.
- A page is to show filings: decide how documents, frequencies and the FCC's notice list are published, and whether 15 days is fresh enough
  for old filings.
- ICFS starts to carry satellite counts or orbits as data: the notices' text rules could then retire.
- The notices loader's catch-up has finished and a year of both has been compared: decide whether the notices are still worth 300 requests a day.

## Related
D-140 (the notices loader this joins), D-118 (the loader pattern), `docs/DATA_HYGIENE.md`, `docs/app-data-contract.md`,
`pipeline/docs/column_definitions/fcc__icfs.md`.
