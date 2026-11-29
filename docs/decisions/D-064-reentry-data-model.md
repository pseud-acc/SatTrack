# D-064 Re-entry data model: a history fact from GCAT's Current Catalog, a status dimension, and an append-only prediction fact

**Status:** Proposed (spike, not accepted) · **Date:** 2026-11-29 · **PRs:** spike branch `spike/reentry-data-model`
**Component:** pipeline (GCAT ingestion, dbt `fct__satellite_reentry`, `dim__reentry_status`; later Space-Track
`decay` / `tip` ingestion and `fct__reentry_prediction`), the `reentries` datasets · **Tier:** full (new marts and
datasets that other features will build on)
**Builds on:** D-002 and D-060 (first row of a repeated JCAT), D-010 (dataset envelope), D-040 (raw tables, replaced
all or nothing), D-047 and D-061 (the source's own grouping first, parsed by the pipeline).

## Context
Roadmap 7.5 (predictions of what is about to come down) and 7.5b (history of what has come down). The owner's steer
(29 Nov 2026): persist re-entry data in new fact and dimension tables in the pipeline, and show general re-entry
information in the app (a recent re-entries table on the Space junk Explore page was mocked up and liked).

Three things were found in the spike that shape the model:

1. **GCAT's main catalogue file is not the place to read an object's fate.** `satcat.tsv` lists one phase per object.
   For 779 of the 35,871 catalogued (S) objects that have come down to Earth, that phase is an earlier one: a Dragon
   capsule is "docked" (`DK`) there and "Landed on Earth" in the Current Catalog; 194 objects that were deorbited show
   `DK`. Counting `Status` R, D and L in `satcat.tsv` gives 34,757; the Current Catalog gives 35,539 for the same three
   outcomes (and 35,871 with objects that came down attached).
2. **The Current Catalog gives the fate as text** (`ExpandedStatus`: "Reentered Earth atmosphere"), "derived from the
   Status and Dest fields for the most recent phase" (curcols.html). GCAT documents the status codes (phases.html) but
   not the wording list.
3. **Space-Track's public documentation settles redistribution and cadence for predictions** without a login: decay
   and re-entry data are named as basic SSA data with blanket redistribution approval on citation; `decay` may be
   queried once a day, `tip` once an hour, the 60-day decay forecast once a week.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. History fact from the Current Catalog, status code derived from its wording and checked against `satcat.tsv`; status dimension parsed from phases.html; predictions later as an append-only raw table and fact** | Complete fates; nothing new to download for history; GCAT's own wording in the dimension; the rule is tested on every build against 35,076 objects where both files describe the same phase | A fixed rule over GCAT's wording, which GCAT may change (the build then fails closed or warns); attached objects with a deep-space carrier are left out (56 objects, none catalogued) | Explore re-entry view, recent table, per-satellite pages for objects no longer tracked, `events` |
| B. History from `satcat.tsv` `Status` / `DDate` only | GCAT's code as published, no wording rule | Misses or mislabels 779 catalogued objects (every capsule and cargo ship that docked first); no auxiliary objects | Understates landings and deorbits, the two outcomes the analyst audience asks about |
| C. Ingest GCAT's full phase history (auxcat, event catalogue) and take the last phase | The code, `Primary` and `Dest` of the true last phase for every object | Three or more new files, a phase-chain model; several times the work | Best long-term base for a mission timeline; not needed for 7.5b |
| D. History from Space-Track `decay` | One source with predictions | Needs the login for a history GCAT already gives under CC BY; no "how" (landed, deorbited); 1 query a day | Ties history to the Space-Track quota |
| E. Add re-entry columns to `fct__satellite_master` | No new mart | The master's grain is objects in the GP feed, which excludes everything that has come down | None |

## Decision (proposed)
Option A.

- **`fct__satellite_reentry`**: one row per GCAT object (`jcat`) that has come down to Earth, from
  `int__jsr__satellite_current`. `satcat_id` for objects with their own Space-Track number, null for GCAT's auxiliary
  objects. Descent date with its GCAT precision, the status code, GCAT's status text, days from launch and from first
  separation, GCAT's location (`Dest`) where `satcat.tsv` lists the same phase, owner at re-entry.
- **`dim__reentry_status`**: one row per status code the fact uses (9 on 29 Nov 2026), with GCAT's description,
  interpretation and externality verbatim from phases.html (parsed at ingestion into `raw_jsr.gcat_phase_status`, as
  pcols.html's code tables already are), and `flag_attached`, `flag_landed`, `flag_destructive_reentry`.
- **Status rule**: a fixed mapping from GCAT's wording to GCAT's code, in `int__jsr__satellite_reentry`. Two tests:
  disagreement with `satcat.tsv`'s own code where both describe the same phase is an error; unknown wording that reads
  like a descent to Earth is a warning.
- **Predictions (7.5, not built)**: Space-Track `tip` and `decay` land in `raw_spacetrack`; because both are message
  streams that the source asks clients to store rather than re-download, the raw tables are **append-only** (new
  messages are inserted by message key, never replaced), unlike every other raw table. `fct__reentry_prediction` has
  one row per message; `fct__reentry_prediction_current` (or a flag) marks the newest per object. They join the
  **tracking** unit so a GCAT fault never hides a prediction.

## Evidence
All on GCAT files updated 29 Nov 2026 (01:40 UTC), loaded as the ingest lands them; prototype built with dbt on a copy.

- Fact: 44,948 objects; 35,575 with a Space-Track number. By status: R 35,155 (33,468 with a number), D 3,397 (414),
  L 2,145 (1,362), AR 1,550 (306), AL 1,099 (24), S 691 (0), AL IN 522 (0), AR IN 381 (0), LF 8 (1).
- Status rule against `satcat.tsv`: 35,076 comparable objects, 0 disagreements.
- Descent date precision, catalogued objects: day 30,411; minute 4,936; second 370; month 77; year 60; decade 14;
  quarter 2; 1 unparsed (`2026 nov 21 1802`, a lower-case month the vague-date macro does not read). 2,997 carry `?`.
- Last twelve months (from 29 Nov 2025): 1,368 catalogued objects came down on their own (R 1,342, D 14, L 12).
- Location: 2,461 objects have GCAT's `Dest`; 2,026 as longitude and latitude.
- Space-Track terms and limits: https://www.space-track.org/documentation, read 29 Nov 2026 without a login.

## Consequences
- `gcat_docs.py` parses a second GCAT page; a layout change fails the enrichment unit closed (last good data kept).
- `int__jsr__satellite_current` carries the Current Catalog's identity, launch and separation columns;
  `int__jsr__satellite_catalogue` carries `phase_destination`.
- Counts of "re-entries" must say what they count: SatTrack's headline would be catalogued objects that came down on
  their own (not attached). The fact keeps the rest behind `satcat_id is null` and `dim__reentry_status.flag_attached`.
- `satcat_id` here is GCAT's `Satcat` value, which GCAT defines as the US SATCAT number; the shared column
  definition names Space-Track GP as its source and needs a line added.
- The predictions half needs one new rule in the pipeline: a raw table that is appended to, with its own retention.

## Revisit when
- The status-agreement test fails or the wording warning fires (GCAT changed its Current Catalog wording).
- A feature needs the fate of objects attached to deep-space carriers, or a full mission timeline: ingest GCAT's phase
  history (option C).
- GCAT's `Dest` coverage matters (a re-entry map): 5% of objects have a location today.
- Space-Track changes its redistribution text or the `tip` / `decay` limits.

## Related
Roadmap 7.5, 7.5b; D-010 (`reentries`, `events`, `catalogue_history` datasets), D-053, D-059 (Explore), D-060.
