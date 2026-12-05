# D-075 The Re-entries Explore view, with GCAT's programme and status wording in the re-entry datasets

**Status:** Accepted (owner, 5 Dec 2026, on the mock-up) · **Date:** 2026-12-05 · **PRs:** this PR (`feature/reentry-explore-tab`)
**Component:** `app/core/explore_reentries.py` (new), `explore_render.py` (card and view), `state.py`, `layout_pages.py`
(menu entry), `explore_faq.py`, `assets/08_explore_reentries.css` (new), `assets/09_explore.js` (switches); pipeline:
`fct__satellite_reentry` (programme), `app__reentries_recent.sql`, `app__reentry_summary.sql`, the two contracts
· **Tier:** full (a new public page; data contract additions)
**Roadmap:** 7.5b, the remaining half (the data was D-064, PR #105). **Builds on:** D-059 (Explore), D-064 (re-entry
data), D-061 (programme family), D-072 (colour tokens).

## Context
D-064 published three GCAT-only re-entry datasets for "a later Explore tab". A mock-up drawn from the live files
(https://claude.ai/artifact/2n2oTt3jisQiRe5Ru3aJUS) was reviewed by the owner in two rounds on 5 Dec 2026. Two gaps
showed up: the page could not say what "Reentered", "Deorbited" or "Landed" mean (GCAT's wording is in
`dim__reentry_status` but was not published), and the "Starlink" figure on the map came from matching names, a
hand-written rule the pipeline rules forbid.

## Options
| Question | Options | Chosen |
|---|---|---|
| Where | A. Own Explore view `/explore/reentries`; B. a section of Space junk | **A** (D-064 decision 8: "another tab on the Explore page"; most recent re-entries are working satellites and capsules, not junk) |
| GCAT's parts (class C) | own colour; fold into debris | **Debris**, as on the globe (owner: "Fold into debris") |
| Per year | since the first re-entry; since 2000 | **Since the first** (owner: "since 1957") |
| How they came down | all time; last 12 months; both | **Both, with a switch** (owner: "toggle for option both") |
| Time in orbit | A. a median bar per type; B. every object as a dot | **B, with a labelled median** (owner: "B, but make it clearer that the line is the median"; label "median: XX") |
| Map | leave out (39% located); show | **Show, with a switch to colour by type or by how they came down** (owner: "Happy to keep the toggle") |
| Table rows | unlinked; link to GCAT; a page per re-entered object | **Unlinked** (owner: "Unlinked"; re-entered objects are not in the tracker, D-064 decision 8) |
| "Starlink" figure | name match; GCAT's programme in the data; drop it | **GCAT's programme in the data** (owner: "Add it") |
| Status wording | write our own; GCAT's verbatim; GCAT's with its shorthand read | **GCAT's, verbatim in the data; on the page with only its shorthand read** (below) |

## Decision
- **Data (additive, schema numbers unchanged, D-010).** `fct__satellite_reentry` gains `satellite_program` and
  `satellite_program_family` from `int__jsr__satellite_status` by `jcat` (a payload's own; a stage's, part's or
  debris's from the payload its GCAT Parent chain leads to, as in `fct__satellite_master`). `reentries_recent` carries
  both and `reentry_status_interpretation`; `reentry_summary` carries `reentry_status_interpretation`. Both contracts
  list the new fields as required; the app reads them with `.get`, so it also draws from files published before.
- **Status wording.** The page shows GCAT's interpretation with only its shorthand resolved for an object that came
  down on its own: "Sep from P at t1, " dropped, " at t2" dropped, "C's" read as "Earth's" (every record here came
  down on Earth). E.g. "Destroyed in Earth's atmosphere after natural decay". The verbatim text is in the data and in
  the description's hover card. `explore_reentries.plain()` holds the rule, with a test per wording. Owner, 5 Dec
  2026: "Yes".
- **The view.** Headline figures; re-entries per year by type; how they came down (switch: all time / last 12
  months); every object of the last 12 months by time in orbit, log scale, with a white median line per type labelled
  "median: …" and a hover card; share still in orbit by launch decade; the map (Equal Earth as the Countries view, but
  to 75°S because many come down in the Southern Ocean; rings for places GCAT marks uncertain; switch: type / how);
  the newest 40 (10 on a phone), with type chips, unlinked. Headings state the figures they show and are computed.
- **Absent data.** No `reentry_summary`: no view, no card, no menu entry (no dead link); the other views draw. No
  `reentries_recent` or no cohorts: their sections are left out. A fault while building it leaves the other views.
- **Explore.** A ninth summary card previewing how they came down as three pictures (re-entered, landed, deorbited)
  with GCAT's names and all-time counts (owner: "needs an icon/preview figure. Never use basic bar charts"); the
  cards now sit three to a row on laptops, 3 x 3 (owner: option 1 of three), two to a row on phones, the last
  card half width like the others (owner: option 2). The menu lists "Re-entries" only when drawn; the FAQ's "Does debris ever come down?" quotes the last
  12 months' count with a link to the view.
- **Home page.** While the view is new, a "New · Re-entries" row above the way into Explore, with the last 12 months'
  count (owner: "need to flag somewhere on overview page or prominent that reentry data is available").
- **Phones.** The most-recent table becomes one card per object, label beside value, with no minimum width (owner's
  screenshot showed values off the screen).

## Evidence
- Mock-up rounds of 5 Dec 2026 (link above); owner's answers quoted above.
- Local build of the changed models on a copy of the 29 Nov GCAT warehouse; the export validated against the updated
  contracts: 1,366 recent re-entries, 548 with GCAT programme family Starlink (the name match gave 549), 245 with no
  programme.
- `tests/app/test_explore_reentries.py`: every figure against plain pandas on the sample; GCAT's wording; median
  label and key; switches' starting state; newest-first unlinked table; no view without the summary.
  `tests/e2e/test_explore_reentries.py`: each switch changes what is shown; median hover card; 390 px with no
  sideways scroll. Pipeline: `test_recent_reentries_carry_gcats_programme_or_null` and the updated record tests.

## Consequences
- The fragment is larger than the other views (about 1,900 dots and 536 map pins on full data).
- The live page shows the old files' fields until the first pipeline run after merge: the descriptions under "How
  they came down" stay empty until then (the `.get` fallback), then fill in.
- The map's colour switch shows little today: of 536 located re-entries, 529 re-entered, 6 deorbited, 1 landed.

## Revisit when
- About a month after release (early January 2027): drop the home page's "New" label, or the row.
- GCAT changes its phases wording or shorthand (the `plain()` test fails or shows shorthand).
- Re-entry predictions (7.5) land: add a "re-entering soon" section or link here.
- Re-entered objects become searchable or get pages (D-064 decision 8): link the table's rows.
- The page's size or start-up time becomes a problem on phones.

## Related
D-010, D-026, D-047, D-059, D-061, D-064, D-072; roadmap 7.5, 7.5b.
