# D-140 US satellite filings, read from the FCC's own notices

**Status:** Accepted, 2026-12-30 (the owner chose the design and approved the merge) · **Date:** 2026-12-30 · **PRs:** this one
**Component:** pipeline (`raw_fcc`, `fct__fcc_application`, `fct__fcc_notice_entry`), dataset `fcc_filings` · **Tier:** light (contained)

## Context
Companies ask the US Federal Communications Commission (FCC) for permission years before a satellite flies, so its filings are the
earliest public sign of a new fleet. The FCC publishes weekly lists of requests ("Applications Accepted for Filing") and of decisions
("Actions Taken"), and longer rulings. There is no list of these a program can read: each document has a number and a plain-text copy
at a fixed address.

The owner decided on 30 Dec 2026: requests and decisions load inside the pipeline, with no manual lists or reviews; and where a
satellite count is unclear, only the FCC's own sentence is kept and shown, never a guessed number.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **Read the numbers in order (chosen)** | The original publisher; complete, and the lists' own report numbers prove it | About 300 requests a day for a handful of notices | Early sign of new fleets; dated licence history for the fleet pages |
| The FCC's filing system (ICFS) | Has every field | No documented address for programs was found | Would replace the text rules if one appears |
| Another site's compiled list | Quick | Against our rule on original publishers | None |
| Extend the weekly watcher | Already reads rulings | Reports to a person; the owner asked for no manual step | Keeps its other checks |

## Decision
1. **Loader** `sattrack_ingest/fcc_notices.py`, the last ingest step, holding no unit. It reads three number series, `FCC-26-n`, `DA-26-n` and
   `DOC-n`, on from the last number found until 25, 25 and 150 numbers in a row hold nothing. At most 500 numbers or 8 minutes a run.
   Every run reads on until a series has caught up, then once a day. One request at a time, half a second apart, never retried in a run; a
   refusal stops requests for 20 hours.
2. **What is kept.** The text of a weekly satellite list, and of any document naming a satellite file number in its first 2,500
   characters. Any other document keeps its number only.
3. **Rules, not judgement.** Fixed patterns read file number, company, call sign, dates, type and outcome from the two layouts the lists
   use. The sentence is the FCC's. A count is filled only when a request for a **new system** states one total in figures (D-151 adds: or in millions, as in "one million").
4. **Changes are never new fleets.** An amendment, modification, temporary authority or transfer has a file number of its own;
   `flag_new_system_request` is 0 and it never carries a count.
5. **Rulings give a sentence and a link, no outcome.** They word outcomes too freely ("grant-in-part and defer-in-part"), and one can
   be rescinded by a later notice.
6. **Six models, not the three or four first planned:** two staging, two intermediate, two marts, because the project's rules keep parsing
   out of staging and marts. **One export**, `fcc_filings`, one record per file number with its notices inside.
7. **Every check on this data warns; none stops a build.** One warns when an entry in a list wasn't read, one when a report number is
   missing between two that were read.

## Evidence
Measured on 30 Dec 2026 on 87 real documents, read with about 190 requests; the full catch-up was not run.

- 81 were satellite notices: 51 lists of decisions, 13 lists of requests, 2 notices accepting one request, 15 rulings and similar.
- All 389 "Date filed" entries in the 64 lists were read, each with its company and type. 354 file numbers in all.
- 53 requests; 293 file numbers with an outcome; **17 requests joined to their outcome**. The sample holds every list of decisions of 2026 but
  only some of the lists of requests, so this is not the share that will join.
- 6 requests state a count (5,105 to 100,000, and 528). The other 47 keep the FCC's sentence alone: 12 new systems, SpaceX's "up to one
  million satellites" among them, and 35 changes to licences.
- Report numbers SAT-02050 to SAT-02064, the stretch where every document number was read, have no gap.
- Longest run of empty `DOC` numbers, October to December 2026: 94. An empty number answers with a "404" page under HTTP status 200.
- The dataset for these 354 file numbers is 15 KB compressed (407 KB plain).
- The catch-up for 2026 is about 13,000 numbers at about a second each. A simulation of the loader took 29 runs, a week at four a day.

## Data hygiene
| Input | How it arrives | What keeps it fresh | If it stops |
|---|---|---|---|
| Lists of requests (`DOC-n`, sometimes `DA`) | Pipeline, once a day | Freshness warning: no reading for 72 hours, or no new document for 10 days; report-number check | What was read stays; `fetched_at` shows the date |
| Lists of decisions (`DA-26-n`) | Pipeline, once a day | The same | The same |
| Rulings (`DA`, `FCC`, `DOC`) | Pipeline, once a day | The same | The same |
| The lists' layout | Read by fixed rules | "Every entry read" check warns on a new layout, type or outcome | The text is kept, so a corrected rule reads old notices again |
| Start of the reading (January 2026) | Fixed in the loader | Never changes | Older requests show their decisions without the request |

## Consequences
- **Reuse.** US law gives no copyright to "any work of the United States Government"
  ([17 U.S.C. 105](https://www.govinfo.gov/content/pkg/USCODE-2023-title17/html/USCODE-2023-title17-chap1-sec105.htm)), and the FCC's own open data
  site marks its licensing data "Public Domain U.S. Government" ([dataset 78n9-wprc](https://opendata.fcc.gov/api/views/78n9-wprc.json)). **Not
  confirmed:** no FCC statement about these notices in particular was found (its policy page refused an automated read, and was not
  worked around). A notice may quote others' words. Credit: "Satellite filings: US Federal Communications Commission (FCC)"; no FCC logo.
- **Time.** A run is up to 8 minutes longer during the catch-up, and about 5 minutes longer once a day after it. The research page
  said under a minute; that was with several requests at once.
- **A missing file and the rest of the site.** One odd record is left out alone and counted in the manifest, so the file is still made.
  If the whole file can't be made, the export leaves it out and publishes the rest. Whether the site then takes the new run depends on how
  it reloads: a swap refuses a run that lacks a dataset it serves now. Pull request #286 fixes that for two datasets by naming the last published copy again.
  Once #286 is merged, `fcc_filings` needs adding to its `KEPT_DATASETS` in `infra/state/sattrack_state.py`. That file is
  infrastructure, so it is left for the owner. Until then this dataset has the same weakness as the others.
- **The file is public** at `/data/fcc_filings.json` once a run publishes it, though no page links to it. The file carries its credit.
  The Sources page does not name the FCC yet, as no page shows its data: the change that first shows it adds the credit there, and
  `test_sources_names_every_publisher_the_pipeline_downloads_from` holds the reminder.
- **The weekly watcher overlaps.** `watch_fleet_sources.py` also reads `DA` and `FCC` numbers. Once this download has caught up, its rulings
  check can be dropped, keeping its company-filings and quoted-words checks. One difference: the watcher lists any ruling that names an operator
  we follow, while this keeps only documents naming a satellite file number near the top, so a spectrum ruling without one would no
  longer be flagged. Nothing in the watcher or its workflow changes here.

## Revisit when
- The FCC offers its filings in a form programs can read. **Fired 31 Dec 2026:** its filing system answers programs; see [D-146](D-146-fcc-filing-system.md), proposed.
- The "every entry read" or report-number check warns: the FCC changed its lists.
- A page is to show these filings: decide then whether rulings need outcomes, and match companies to our operators.
- The catch-up has finished: hand the watcher's rulings check over.

## Related
D-118 (the loader this follows), D-134 (fleet facts and the watcher), `docs/DATA_HYGIENE.md`, `docs/app-data-contract.md`.
