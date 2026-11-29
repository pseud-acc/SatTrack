# D-064 Re-entry data: a history fact from GCAT's Current Catalog, a status dimension, three small datasets keyed by `jcat` or by an aggregate's fields; predictions later from Space-Track

**Status:** Accepted (owner, 29 Nov 2026) · **Date:** 2026-11-29 · **PRs:** this PR (`feature/reentry-history-data`);
spike in draft #101 (closed)
**Component:** pipeline (GCAT ingestion of the phases page; dbt `fct__satellite_reentry`, `dim__reentry_status`,
`fct__satellite_launch_cohort`; the export and the datasets `reentries_recent`, `reentry_summary`,
`reentry_launch_cohorts`); later Space-Track `decay` / `tip` · **Tier:** full (new marts and datasets other features
build on)
**Builds on:** D-002 and D-060 (first row of a repeated JCAT), D-040 (raw tables in the warehouse), D-047 and D-061
(the source's own grouping first). **Amends D-010** for these datasets: the key and the caution (below).

## Context
Roadmap 7.5 (predictions of what is about to come down) and 7.5b (history of what has come down). The owner asked for
re-entry data as new fact and dimension tables in the pipeline (29 Nov 2026) and for general re-entry information in
the app; a recent re-entries table on the Space junk Explore page was mocked up and liked.

A spike measured GCAT's files of 29 Nov 2026 and read the publishers' pages. What shaped the model:

1. **GCAT's main catalogue file is not the place to read an object's fate.** `satcat.tsv` lists one phase per object.
   For 779 of the 35,871 standard-catalogue objects that have come down to Earth, that phase is an earlier one: a
   Dragon capsule is "docked" (`DK`) there and "Landed on Earth" in the Current Catalog; 194 deorbited objects show
   `DK`. Counting `Status` R, D and L in `satcat.tsv` gives 34,757; the Current Catalog gives 35,539.
2. **The Current Catalog gives the fate as text** (`ExpandedStatus`: "Reentered Earth atmosphere"), "derived from the
   Status and Dest fields for the most recent phase" (curcols.html). GCAT documents the status codes (phases.html) but
   not the list of wordings.
3. **An object can come down before Space-Track numbers it.** 296 standard-catalogue objects in the fact have no
   SATCAT number in GCAT (its temporary S1xxxxx keys and a few `NNA` entries), 64 of them among the last twelve
   months' re-entries. `satcat_id` cannot identify a re-entry record.
4. **Space-Track states its redistribution terms and query limits publicly** (https://www.space-track.org/documentation,
   read 29 Nov 2026 without a login).

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. History fact from the Current Catalog, status code derived from its wording and checked against `satcat.tsv`; status dimension parsed from phases.html** | Complete fates; nothing new to download for the history; GCAT's own wording in the dimension; the rule is tested on every build against the 35,076 objects where both files describe the same phase | A fixed rule over wording GCAT may change (the build then fails closed, or warns); 56 auxiliary objects attached to a deep-space carrier are left out | Explore re-entry tab, recent table, pages for objects no longer tracked, `events` |
| B. `satcat.tsv` `Status` / `DDate` only | GCAT's code as published, no wording rule | Misses or mislabels 779 standard-catalogue objects (every capsule and cargo ship that docked first); no auxiliary objects | Understates landings and deorbits |
| C. Ingest GCAT's full phase history (auxiliary and event catalogues) and take the last phase | Code, `Primary` and `Dest` of the true last phase for every object | Several new files and a phase-chain model; several times the work | Best base for a mission timeline; not needed for 7.5b |
| D. History from Space-Track `decay` | One source with the predictions | Needs the login for a history GCAT gives under CC BY; no "how" (landed, deorbited); one query a day | Ties history to the Space-Track quota |
| E. Re-entry columns on `fct__satellite_master` | No new mart | The master's grain is objects in the GP feed, which excludes everything that has come down | None |

## Decision
Owner, 29 Nov 2026 (numbers are the spike report's open decisions). Items marked *lead's default* were not answered
explicitly and follow the lead engineer's recommendation; the owner is asked to confirm them in the PR.

**History (built in this PR)**

1. **Source of fate: the Current Catalog, with the tested wording rule** (option A). `fct__satellite_reentry` has one
   row per GCAT object (`jcat`) that has come down to Earth; `dim__reentry_status` has one row per status code in use,
   with GCAT's description, interpretation and externality verbatim from phases.html. The rule that maps GCAT's
   wording to GCAT's code lives in `int__jsr__satellite_reentry`; a disagreement with `satcat.tsv`'s own code where
   both describe the same phase is an error, and unknown wording that reads like a descent to Earth is a warning.
2. **Headline figures count standard-catalogue objects that came down on their own**, with landings shown as their own
   kind. "Standard catalogue" is GCAT's S catalogue (`flag_standard_catalogue`), the Space-Track catalogue; "on their
   own" excludes objects that came down attached to or inside another (`dim__reentry_status.flag_attached`); landings
   are `flag_landed`. The fact keeps auxiliary and attached objects behind those flags.
3. **The datasets are keyed by `jcat`, with `satcat_id` as a field. This amends D-010**, which keys every dataset by
   `satcat_id`: a re-entry record's key is GCAT's `jcat`, and an aggregate dataset's `key` is the list of fields that
   identify a record together. The envelope's `caution` is `null` for these datasets and their `attribution` is
   GCAT's citation alone, because they carry no Space-Track field. D-010's other rules stand (the envelope, the
   marts' field names, one JSON Schema per dataset, additive changes).
8. **Re-entered objects are summarised only, not searchable in the tracker.** The owner's view: it is not a live
   view; for now it is another tab on the Explore page. A tracker view of decaying orbits may be mocked up later.
   No tracker change.
4. *Lead's default.* **A failure to fetch or parse the phases page keeps the last landed copy** and is recorded
   (`audit.ingestion_call`, the run's GCAT result); the copy's age shows in the `jsr` source's freshness check. Only
   a first run with no copy fails the GCAT ingest. The pcols.html code labels keep their fail-closed behaviour.
9. *Lead's default.* **Names:** "reentry" for the tables and the status (the roadmap's and the app's word);
   "descent" for the date and location columns (GCAT's word for `DDate`).
10. *Lead's default.* **Small follow-ups done here:** the vague-date macros read a month written in lower case
    (`2026 nov 21 1802`, Starlink 1465); the definition of `flag_gcat_descended` says that a descent date also covers
    ends other than a descent to Earth.

Also the lead's default, as part of the export: **the three re-entry datasets are optional.** If their marts are not
in the database yet, or their records fail their checks, they alone are left out of that export (named in the
manifest's `skipped_datasets`); the tracker's files are published as usual. A re-entry fault must never stop
positions from updating.

**Predictions (roadmap 7.5; recorded for that work, nothing built here)**

5. **TIP messages are treated as covered by Space-Track's blanket redistribution approval, cited to USSPACECOM**
   (owner's decision). The sentence relied on, from https://www.space-track.org/documentation (read 29 Nov 2026):
   "USSPACECOM has provided express blanket approval for transfer/redistribution of basic SSA data and services
   accessed via www.Space-Track.org conditioned on appropriate citation. Publications of analysis based on USSPACECOM
   data also require appropriate citations. Basic SSA data are Two-Line Elements (TLEs) and Orbital Mean-element
   Messages (OMMs); SATCAT; and Satellite Decay and Reentry Data." The sentence does not name TIP; the same page lists
   "TIP Message - Prediction" among the decay message types. Any view of TIP data also carries Space-Track's
   wording that the location is where the object is "predicted to arrive at 10km altitude during its descent, not
   the predicted Earth impact location".
6. **Predictions are fetched daily with the existing run, for now.** Caveat to state wherever they are shown: a
   "re-entering soon" view can be up to a day old, so it shows the time of the message. Every 6 hours is possible
   later, within Space-Track's published limits (TIP once an hour; decay once a day; the 60-day forecast once a week).
7. *Lead's default.* **Prediction messages persist as appended rows in the warehouse's raw tables** (insert new
   messages by key, never replace), not in the ops database: Space-Track asks clients to store messages rather than
   download them again. A one-row-per-message `fct__reentry_prediction` in the tracking unit.

## Evidence
GCAT files updated 29 Nov 2026 (02:27 UTC), downloaded by the pipeline's own GCAT ingest into a scratch warehouse and
built with dbt (this PR's models).

- Fact: 44,948 objects; 35,871 in the standard catalogue (35,575 with a SATCAT number). By status, all objects
  (standard catalogue): R 35,155 (33,763), D 3,397 (414), L 2,145 (1,362), AR 1,550 (307), AL 1,099 (24), S 691 (0),
  AL IN 522 (0), AR IN 381 (0), LF 8 (1).
- Status rule against `satcat.tsv`: 35,076 comparable objects, no disagreement; no unknown wording.
- Descent date precision, standard catalogue: day 30,411; minute 4,937; second 370; month 77; year 60; decade 14;
  quarter 2. 2,997 carry GCAT's `?`.
- Location (`Dest`): 2,462 objects; 2,026 as longitude and latitude.
- Datasets from the real export (29 Nov data): `reentries_recent` 1,366 records, 33 kB Brotli; `reentry_summary` 424
  records, 2.7 kB; `reentry_launch_cohorts` 31 records, 0.6 kB.
- Share still in orbit by decade of launch (standard catalogue): 1960s 28.6%, 1970s 32.1%, 1980s 25.3%, 1990s 45.3%,
  2000s 41.4%, 2010s 49.4%, 2020s 78.8%.

## Consequences
- `gcat_docs.py` parses a second GCAT page, landed as `raw_jsr.gcat_phase_status`.
- `int__jsr__satellite_current` carries the Current Catalog's identity, launch and first-separation columns;
  `int__jsr__satellite_catalogue` carries `phase_destination`.
- The export has optional datasets, composite keys and per-dataset attribution and caution; the manifest lists
  `skipped_datasets`.
- The app loads and serves any dataset the pipeline publishes, so the three files appear at `/data/<name>.json`
  before any page reads them (about 36 kB more held in memory). A page that reads them must cope with their absence.
- `satcat_id` in the fact is GCAT's `Satcat` value, which GCAT defines as the US SATCAT number; the shared column
  definition names Space-Track GP as its source.
- Attached objects whose carrier has a deep-space catalogue number (56, none in the standard catalogue) are left
  out: the Current Catalog does not say on which world they came down.

## Revisit when
- The status-agreement test fails or the wording warning fires (GCAT changed its Current Catalog wording).
- The Explore re-entry tab is built: confirm the three datasets hold what the agreed design needs, and that the tab
  copes with a dataset being absent.
- A "re-entering soon" view needs to be fresher than a day: move the prediction fetch to every 6 hours, within
  Space-Track's limits (decision 6); that needs a workflow change.
- A tracker view of decaying orbits is wanted, or re-entered objects should be searchable (decision 8).
- A feature needs objects attached to deep-space carriers, or a full mission timeline: ingest GCAT's phase history
  (option C).
- A re-entry map is wanted: GCAT gives a location for 5% of objects.
- Space-Track changes its redistribution text or its `tip` / `decay` limits.

## Related
Roadmap 7.5, 7.5b; D-010 (amended here), D-053, D-059 (Explore), D-060; docs/app-data-contract.md.
