# D-087 Orbit history per satellite: keep element sets from every run, and backfill once from Space-Track's gp_history

**Status:** **Accepted (13 Dec 2026, owner).** The owner decided choices 1 to 6 and the sequencing (choice 8) on
12 Dec 2026, and the mart and the backfill choices on 13 Dec 2026 (see "Owner's decisions"). **Part (a), the forward
capture, is merged in PR #160** (see "Part (a) as built"). **Part (b), the backfill, is PR #161**, run locally on
samples, not uploaded (see "Part (b) as built"): the owner runs the full backfill, and the S3 upload waits until they
have seen its summary. The app's history-file design (choice 7) is its own later decision. **Superseded in part
(14 Dec 2026, owner):** the 90-day mart `fct__gp_element_history` and the 2-day table that fed it are removed; the
write-once store `orbit_history/` is the only historical record (see "Superseded in part (14 Dec 2026)") ·
**Date:** 2026-12-12, decisions the same day · **PRs:** #151 (record only. The one infrastructure change
then was the `RawHistoryDays` stopgap, applied 12 Dec 2026; the pipeline made no extra Space-Track call); #160 (part (a):
the capture, the state upload, the template change, not deployed, and the mart); #161 (part (b): the backfill
script, run locally only); the PR on branch `chore/drop-gp-element-history-mart` (the mart and its table removed)
**Component:** pipeline ingestion (`sattrack_ingest/raw_writer.py`, `extractors.py`, `config.py`), a new S3 prefix
and its access and lifecycle rules (`infra/aws/sattrack-core.yaml`), the state script (`infra/state/sattrack_state.py`),
new dbt models in the tracking unit, a new per-object app dataset (`element_history` in `docs/app-data-contract.md`),
the satellite's record card · **Tier:** full (element sets that are not kept cannot be fetched again; Space-Track
allows the archive to be downloaded once; a new long-lived data contract)
**Roadmap:** 7.3 (element history). **Answers:** D-010's revisit trigger (dense time series), D-086's trigger on 7.3
(which key the history hangs off), D-078's "the lifecycle rules" (not changed there).

## Context
The owner wants a height-over-time chart on each satellite's record card, and later alerts when an orbit changes.
On 12 Dec 2026 the owner chose to "plan both together": one record for (a) keeping orbit snapshots from now on and
(b) a one-off backfill, so the chart can launch with decades of history.

What exists today (read from `main` on 12 Dec 2026):

- **The GP query returns only the newest element set per object.** `extractors.GP_QUERY` is
  `/class/gp/decay_date/null-val/epoch/%3Enow-10/`: objects still in orbit whose newest element set is under 10 days
  old. About 32,600 rows a run. Space-Track describes the class as "the newest SGP4 keplerian element set for each
  man-made earth-orbiting object" (https://www.space-track.org/documentation, read 12 Dec 2026). An element set that
  is replaced between two runs is never seen.
- **Each run's raw GP table is copied to `raw_history/raw_spacetrack/gp/<run_id>.parquet`** (`raw_writer._write_history`),
  every column as text. `prune_history()` deletes local files older than `SATTRACK_RAW_HISTORY_DAYS` (90). In S3 the
  rule `raw-history-retention` expires the prefix `raw_history/` after `RawHistoryDays` (91). On a fresh GitHub
  runner the local prune finds nothing; S3's rule does the work (D-078).
- **The pipeline runs every 6 hours** (D-078: 03:17, 09:17, 15:17, 21:17 UTC). The scheduler stack was updated on
  10 Dec 2026 at about 01:00 UTC and four scheduled runs were seen that day (verified in the Actions run list on
  10 Dec 2026). Before that it ran once a day. `CLAUDE.md` still says "daily"; that line is stale.
- **There is no incremental dbt model.** Every model is rebuilt each run. The only appended table is
  `raw_spacetrack.tip` (D-076), appended by the ingestion code, not by dbt.
- **The warehouse file is downloaded and uploaded whole by every run**, and S3 keeps superseded versions for 30 days
  (`RollbackDays`). At four runs a day that is about 120 copies of whatever the warehouse holds (D-078: 131 MB each,
  17.9 GB).
- **The pipeline's role can write to `raw_history/` but cannot read it** (`sattrack-core.yaml`: `GetObject` covers
  `state/manifest.json` and `warehouse/*` only) and cannot delete anything ("retention is done by lifecycle rules").
- **`fct__gp_elements` does not carry `gp_id` or `creation_date`.** The staging model does.
- **The app's dyno has no spare memory** (D-078 quoting D-069: 449 of 512 MB). `docs/app-data-contract.md` already
  lists `element_history` as a planned feature dataset, "One object at a time ... needs a per-object store".

What Space-Track says (https://www.space-track.org/documentation and
https://www.space-track.org/auth/createAccount, both read 12 Dec 2026 without a login; quotes are verbatim):

- `gp_history`: "GP_History has the complete set of historical ephemerides, totaling over 138 Million elsets."
- Its allowed frequency is "1 / lifetime". "Once you download an object's history, you need to store it on your own
  servers; do not download it again." "**Do NOT use this class to retrieve current ephemerides**; use the GP class."
- "For queries of many objects or large date ranges, download TLEs bundled as zip files by year from our cloud
  storage site". The page links to a file-sharing site. When this record was first written the link had not been
  opened. The owner downloaded the files later on 12 Dec 2026: see "The archive as downloaded" under Evidence.
- Limits: "Limit API queries to less than 30 requests per 1 minute(s) and 300 requests per 1 hour(s)". "Do not send
  hundreds of individual /class/gp/ or /class/satcat/ queries ... with one request per satellite"; combine objects
  "using a comma-delimited list where appropriate". GP is "1 / hour".
- The detailed sections for each class (`#api`, `#howto`) say "Please login to view this content." They were not read.
- The user agreement: "The User agrees not to transfer any data or technical information received from this
  website, or other U.S. Government source, including the analysis of data, to any other entity without prior
  express approval." And: "A TLE AVAILABLE TO THE PUBLIC SHOULD NOT BE USED FOR CONJUNCTION ASSESSMENT PREDICTION."
  It does not mention historical data.
- The blanket approval, as quoted in D-064 from the documentation page on 29 Nov 2026: "USSPACECOM has provided
  express blanket approval for transfer/redistribution of basic SSA data and services accessed via
  www.Space-Track.org conditioned on appropriate citation. Publications of analysis based on USSPACECOM data also
  require appropriate citations. Basic SSA data are Two-Line Elements (TLEs) and Orbital Mean-element Messages
  (OMMs); SATCAT; and Satellite Decay and Reentry Data." On 12 Dec this sentence fell in the part of the page that
  was not read word for word, so D-064's quote is relied on. It does not mention historical element sets either.

Other sources looked at on 12 Dec 2026 (second-hand; none was re-checked for this record):

- The `tl3` package on PyPI is reported to say the whole archive is about 28 GB of TLE text and takes about 5 hours
  within the limits. **Unverified**: PyPI returned a challenge page instead of the project page.
- CelesTrak's archive request form (reported as 10 requests a day, 100 satellites each) needs a person. It does not
  suit an unattended pipeline, and D-008 limits CelesTrak fetches to the pipeline.
- J. McDowell's per-object TLE archive states no licence, and marks elements after 2005 as under Space-Track's
  restrictions. CLAUDE.md: take data only from its original publisher. So Space-Track is the source.
- GCAT gives one early-life orbit per object, not a series.

## The operations involved
**(a) Keeping snapshots, every run, unattended:**
1. The run lands the GP response in `raw_spacetrack.gp` and copies it to `raw_history/` (today).
2. New: pick the rows to keep (choice 1), with the kept columns (choice 2), typed.
3. New: write them once to a store that is never pruned (choices 3 and 4) and upload it.
4. New: a dbt model with a contract and tests over the kept rows (choice 4).
5. Later: an export that turns the store into what the app reads (choice 7).

**(b) The backfill, once, by hand:**
1. Settle the terms questions (choice 6; decided 12 Dec 2026).
2. The owner signs in to Space-Track and downloads the archive (choice 5). There are no Space-Track credentials on
   the development machine (by design), and the scheduled run must not do this.
3. The untouched download goes to a private S3 prefix, with a checksum list.
4. A script in the repo reads that stored copy, keeps the chosen objects, grain and columns, and writes the same
   store as (a). It can be run again from the stored copy. It never calls Space-Track.
5. Rows from the archive and rows from runs are told apart and de-duplicated (choice 5).

## Options
The main choice is whether to do this at all, and in what order. The eight detailed choices follow.

| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. Keep element sets from every run now; backfill once later, into the same store (proposed)** | Stops losing data at once; (a) needs no answer from Space-Track; the chart can launch with what has been kept and gain decades when (b) lands | Two sources in one series (choice 5); a new store, prefix and access rule | Height chart (7.3); orbit-change alerts; decay plots for the Re-entries views (D-075, D-077); D-086's lifecycle mart can join by `satcat_id` |
| B. Backfill only, repeat it now and then | One source | Against Space-Track's "1 / lifetime" and "do not download it again"; needs a person each time | Breaks the unattended rule |
| C. Keep snapshots only, never backfill | Fully unattended; no terms question | The chart starts with weeks of data, not decades; the owner asked for both | A thin chart at launch |
| D. Raise the 90-day window and read `raw_history/` as the history | One parameter | 207 bytes a row, every column as text, every run in full: about 9.9 GB a year (Evidence); GCAT and the other raw copies are kept too; no contract or tests | A stopgap at most (see choice 8) |
| E. Fetch history per object from Space-Track when a visitor opens a card | No store | A Space-Track call from the app, per visitor; against "1 / lifetime" and the rate limits; the app has no Space-Track login and must not have one | Rejected outright |

## Decision (accepted 13 Dec 2026)
Option A. Keep, from every run, the element sets not seen before, in a typed, append-only store outside the
versioned warehouse file, with no expiry. Backfill it once from a stored copy of Space-Track's archive. Each of the
points below was open when this was written. "Recommended" is the engineer's view, not a decision. The owner has
since decided choices 1 to 6 and 8 (marked under each, and set out in "Owner's decisions"); the design in choice 7
is left to a later decision.

## Open choices (for the owner)

### 1. Grain of the kept history
**Decided 12 Dec 2026:** each element set once, keyed by `GP_ID` (Owner's decisions, 1).

Measured on five local copies of `raw_spacetrack.gp` (Evidence): 71.7% of objects on average had an element set
published in the 6 hours before the run (range 56.3% to 91.7%), and about 90% in the 24 hours before.

| Option | Rows a year (estimated) | Typed Parquet a year (estimated) | For | Against |
|---|---|---|---|---|
| Every run, every row | 47.6 million | 2.9 GB | Simplest rule | About 28% of rows repeat the last run's element set; no gain |
| **Each element set once, by `GP_ID` (Recommended)** | about 34 million (27 to 44) | about 2.1 GB (1.6 to 2.7) | Keeps everything the runs see; no rule to choose "the day's" set; thinning can still be done later, but dropped rows cannot be recovered; feeds alerts at 6-hour resolution | Three times the daily option's size |
| One row per object per UTC day | at most 11.9 million; about 10.8 million | about 0.7 GB | Smallest; enough for a height chart | Needs a rule for which set stands for the day; throws away up to three sets a day that GP will never return; a manoeuvre is seen up to a day late |

- "Only when the epoch changes" is nearly the same as "by `GP_ID`", but not quite. Between the 20 Nov and 21 Nov
  copies, 118 objects had the same `EPOCH` with a new `GP_ID` (a re-issued set). `ELEMENT_SET_NO` cannot be the key:
  it was 999 on every row, and Space-Track's FAQ confirms it ("Why do all ELSETs have a constant element number of
  999?"). So the key is `GP_ID`.
- **Not measured:** distinct epochs per object per day. No two local copies are from the same day. The publication
  rate above is a stand-in. The first week of kept runs will give the real figure.
- The daily grain can still be what the chart is served at (choice 7) and what the backfill is thinned to (choice 5).
  The recommendation is only about what is stored.
- The cost gap between the options is about 1.4 GB a year, roughly $0.03 a month more for each year kept (choice 3).

### 2. Columns to keep
**Decided 12 Dec 2026:** the full element set, the 18 typed fields, plus `_run_id` and the source flag (Owner's
decisions, 2).

Field names are Space-Track's. Types are from its public field list for `gp_history`
(https://www.space-track.org/basicspacedata/modeldef/class/gp_history/format/html, read 12 Dec 2026), which has the
same 40 fields as the GP response landed today. Wording is Space-Track's own from its documentation page unless
marked. The repo already has a sourced doc block for each (`pipeline/transform/docs/columns/spacetrack__gp.md`,
e.g. `col__apoapsis`, `col__epoch`); the new model would reuse them and add none from general knowledge.

| Field (type) | Space-Track's wording (12 Dec 2026) | Keep? |
|---|---|---|
| `NORAD_CAT_ID` (int) | "Sequential number assigned by the US Space Force as objects are cataloged." | Yes: the object |
| `GP_ID` (int, not null) | Not found in the public part of the page on 12 Dec. The repo's `col__gp_id` quotes Space-Track as "Unique ephemerides identifier" | Yes: the key |
| `EPOCH` (datetime(6)) | "Element Set Epoch" | Yes: the time axis |
| `CREATION_DATE` (datetime) | "use the CREATION_DATE field ... to differentiate when the ephemerides was published to Space-Track.org" | Yes: when it was published |
| `APOAPSIS` (double) | "Apogee": "Point in the orbit where an Earth satellite is farthest from the Earth. Units are kilometers." Computed: "apogee = (a * (1 + e))- 6378.135" | Yes: the chart |
| `PERIAPSIS` (double) | "Perigee": "Point in the orbit where an Earth satellite is closest to the Earth. Units are kilometers." Computed: "perigee = (a * (1 - e))- 6378.135" | Yes: the chart |
| `SEMIMAJOR_AXIS` (double) | No legend entry. The FAQ gives the formula from mean motion and says the value "may not match exactly". Units not stated on the page | Yes |
| `PERIOD` (double) | "The number of minutes an object takes to make one full orbit." Computed: "period = 1440/n" | Yes |
| `MEAN_MOTION` (decimal) | Named as the object's mean motion "n"; units not in the part read word for word | Yes |
| `ECCENTRICITY` (decimal) | "A constant defining the shape of the orbit (0=circular, Less than 1=elliptical)." | Yes |
| `INCLINATION` (decimal) | "Orbit Inclination (Degrees)": "The angle between the equator and the orbit plane." | Yes: plane changes |
| `RA_OF_ASC_NODE` (decimal) | "Is the angle of the ascending node measured EAST of the vernal equinox along the celestial equator." | Yes |
| `ARG_OF_PERICENTER` (decimal) | "The angle between the ascending node and the orbit's point of closest approach to the earth (perigee)." | Yes |
| `MEAN_ANOMALY` (decimal) | "The angle, measured from perigee, of the satellite location in the orbit referenced to a circular orbit with radius equal to the semi-major axis." | Yes |
| `BSTAR` (decimal) | "B* Drag Term" | Yes: drag, for decay views |
| `MEAN_MOTION_DOT` (decimal) | "First Derivative of the Mean Motion" | Yes |
| `MEAN_MOTION_DDOT` (decimal) | Not in the part read word for word | Yes (see below) |
| `REV_AT_EPOCH` (int) | "The number of orbits the object has completed at Epoch Time." | Yes |
| `ELEMENT_SET_NO` | Always 999 (measured, and the FAQ) | No |
| `OBJECT_NAME`, `OBJECT_ID`, `OBJECT_TYPE`, `COUNTRY_CODE`, `LAUNCH_DATE`, `SITE`, `RCS_SIZE`, `DECAY_DATE` | Catalogue fields, repeated on every element set | No: they are the object's, held in `fct__satellite_master`. Renames over time would be lost (accepted; choice 8's stopgap keeps them for now) |
| `TLE_LINE0/1/2`, `CCSDS_OMM_VERS`, `COMMENT`, `ORIGINATOR`, `CENTER_NAME`, `REF_FRAME`, `TIME_SYSTEM`, `MEAN_ELEMENT_THEORY`, `EPHEMERIS_TYPE`, `CLASSIFICATION_TYPE`, `FILE` | The same values in another form, or constants | No. To check first: that `EPHEMERIS_TYPE`, `CLASSIFICATION_TYPE` and the four constants really are constant across the local copies |

| Option | Bytes a row (measured, zstd Parquet) | For | Against |
|---|---|---|---|
| **The 18 fields marked Yes, plus SatTrack's `_run_id` and a source flag (Recommended)** | 61 to 66 (measured with `ELEMENT_SET_NO` in and the flag out) | A full element set: any past position can be worked out (replay, D-065; decay plots; alerts on plane or drag changes), not only height | Three times the height-only size |
| Height only: `NORAD_CAT_ID`, `GP_ID`, `EPOCH`, `APOAPSIS`, `PERIAPSIS`, `INCLINATION` | 17 to 20 | Smallest | A later feature that needs another field has no past to draw on, and the forward data cannot be fetched again |
| Every field, as text (today's `raw_history` copy) | 181 to 207 | Nothing to decide | Nine to ten times the height-only size; untyped |

In the warehouse the columns take the repo's names (`satcat_id`, `gp_id`, `epoch`, `apoapsis`, `orbital_period`, ...)
exactly as `stg__spacetrack__gp` already renames them.

### 3. Retention and storage
**Decided 12 Dec 2026:** keep for ever, in a new prefix that never expires; `raw_history` stays at 91 days (Owner's
decisions, 3). The template change is still the owner's to apply.

Estimates use the row counts of choice 1, 61 bytes a row, and $0.023 per GB-month for S3 Standard in eu-west-1. That
price is the one D-078 recalled. It was **not verified**: AWS's price page did not show the regional table when
fetched on 12 Dec. The owner's bill, or the page in a browser, settles it. The catalogue is growing (32,404 objects
on 25 Oct, 32,631 on 27 Nov), so later years will be larger.

| What is kept | A year | After 10 years | Monthly cost after 10 years |
|---|---|---|---|
| Each element set once, 18 fields | 2.1 GB | 21 GB | about $0.48 |
| One per object per day, 18 fields | 0.7 GB | 7 GB | about $0.16 |
| One per object per day, height only | 0.2 GB | 2 GB | about $0.05 |
| `raw_history` GP copies kept for ever (option D) | 9.9 GB | 99 GB | about $2.28 |
| The backfill, 138 million sets at 61 bytes (if all were kept) | 8.4 GB once | 8.4 GB | about $0.19 |
| The untouched download (size unknown; 28 GB is the unverified figure) | unknown | unknown | about $0.64 if 28 GB |

Today's bucket is about 24 GB, about $0.56 a month (D-078's estimate). The budget alert is $5. D-078's own trigger is
"S3 passes $1 a month". Forward rows alone add about $0.05 a month for each year kept, so they would cross it
after about nine years. The backfill would cross it at once if the download is near 28 GB ($0.56 + $0.19 + $0.64).

| Option | For | Against |
|---|---|---|
| **Keep for ever at the stored grain (Recommended)** | No job that deletes; fits the pipeline role, which cannot delete; about $1.90 a month for the whole bucket after a decade on these estimates, the download included | Grows without limit; review at the triggers below |
| Thin old data (e.g. weekly after 5 years) | Smaller | Needs a job with delete rights the role does not have by design, or rewriting files; a lifecycle rule can only expire by prefix and age, it cannot thin; the saving is cents |
| Expire after N years | Simple rule | Loses the history the backfill bought, which cannot be downloaded again |

**The infrastructure change this would need (described, not made; the owner applies it):**
- A new prefix, e.g. `orbit_history/`, added to the pipeline role's `WriteOwnPrefixesNoDelete` statement, and
  `GetObject` on it for the later export. No expiry rule for it. A one-day `NoncurrentVersionExpiration` like
  `raw_history/` has, since files are written once.
- A second prefix for the untouched backfill download, e.g. `source_archive/spacetrack_gp_history/`, written only by
  the admin identity, readable by the pipeline role, never expired.
- `raw-history-retention` stays at 91 days. `prune_history()` and `SATTRACK_RAW_HISTORY_DAYS` stay as they are: they
  only walk `raw_history/`. The new local folder is not pruned.
- `sattrack_state.py push` uploads the new folder with `create_only=True`, as it does for `raw_history/`, also when a
  build is held.
- A cheaper storage class by lifecycle transition is possible. Prices were not verified and the sums are small. Not
  proposed.

### 4. Model design
**Decided 12 Dec 2026:** option C, a write-once Parquet store outside dbt plus a small incremental dbt mart for a
rolling recent window (Owner's decisions, 4).

| Option | For | Against |
|---|---|---|
| A. A dbt incremental model in the warehouse holding all history | All in dbt: contract, tests, lineage | The warehouse is uploaded whole each run and 120 versions are kept: 2.1 GB a year of rows becomes about 250 GB of versions after a year (about $5.80 a month), and every run downloads and uploads it. The backfill could never live there. A `--full-refresh`, a rename or the orphan clean-up (stage 4b) would wipe data that cannot be fetched again. DuckDB's own table size was not measured; Parquet's was used |
| B. Parquet files appended outside dbt; dbt only declares them as a source | Small warehouse; write-once files match the role (put, no delete) and the `raw_history` pattern; nothing in a dbt run can delete them | The kept rows have no contract or tests unless added; the runner does not hold old files |
| **C. B as the permanent store, plus a small dbt incremental mart for a rolling recent window (Recommended)** | The permanent copy is safe from dbt; the recent window (what alerts and the chart's newest part need) has a contract and tests; the mart can always be rebuilt from the store | Two places; the first incremental model in the project (dbt-bouncer rules and the held-unit restore need checking against it) |

How C would work, precisely enough to build:

- **Store.** After landing GP, the ingestion step writes one file per run,
  `orbit_history/spacetrack_gp/<run_id>.parquet`: the rows whose `GP_ID` is not in the previous landing (the working
  copy still holds it before it is replaced), the columns of choice 2, typed, sorted by `NORAD_CAT_ID`, `EPOCH`.
  Nothing else is ever written to that file. Rules come from the data only.
- **Duplicates are possible and harmless.** If a run fails after writing, the next run writes some of the same
  `GP_ID`s again. Every reader de-duplicates on `GP_ID`.
- **Key.** `satcat_id` (Space-Track's `NORAD_CAT_ID`) with `gp_id`. This answers D-086's trigger: element history
  hangs off the NORAD number, because Space-Track keys element sets by it and the tracker's card is keyed by it.
  `fct__satellite_lifecycle` carries `satcat_id`, so the two join.
- **Mart.** In the tracking unit, e.g. `fct__orbit_history_recent`: one row per object per UTC day for the last 90
  days (the last element set by `epoch` in each day), `materialized: incremental`, `full_refresh: false`, a contract,
  `access: public`, every column cast and written out, `cte_<model>` per `ref()`, named transform CTEs, `cte_final`
  with `{{ helper__audit_fields() }}`, `select * from cte_final`. Yes/no columns are `flag_*` integers, e.g.
  `flag_from_gp_history` (1 = from Space-Track's archive, 0 = seen by a SatTrack run). Tests: unique
  (`satcat_id`, `epoch_date`), not null, `apoapsis >= periapsis`. At 6 columns and about 2.9 million rows it is about
  50 MB (estimated from 17 bytes a row), so about 6 GB of warehouse versions. The names and the 90 days are
  provisional. The model also needs `gp_id` and `creation_date` carried from staging.
- **A failed or missed run.** The run fails closed, as today: a held tracking unit keeps its last good marts, and the
  window mart keeps its last good rows. A missed run cannot be made up: GP only holds the newest set, so sets
  replaced in the gap are gone for good. At 6-hourly runs one missed run widens the sampling to 12 hours. A daily
  chart shows a gap only when a whole day of runs is missed. The chart must draw a gap as a gap, never a line
  across it. Objects whose newest set is over 10 days old drop out of the query; their last set was already kept.
- **A run that lands GP but fails in dbt** still writes and uploads its store file (as `raw_history` is uploaded on a
  held build). The store is raw material; the checks sit on the mart and on the export. To decide at build time:
  whether a basic check (row count, non-null key) should gate the store file too.
- **Seeding the first run.** The up-to-90 days of `raw_history/raw_spacetrack/gp/*.parquet` already hold every past
  run's rows. A one-off, deterministic script reads them in run order, keeps each `GP_ID` once, and writes the same
  store files. **Whether those files exist in S3, and from what date, was not checked** (no AWS call was made). Each
  file expires 91 days after it was written, so the first expiry is 91 days after production's first upload. That
  date was not checked. D-078 speaks of "three weeks of daily runs" on 5 Dec; if that is when uploads began, the
  first files are from mid-November 2026 and go around mid-February 2027. Runs were daily until 10 Dec 2026 and four
  a day since, so the seed has about one file a day before that date and four a day after. The pipeline role cannot read `raw_history/`, so the seed needs the admin
  identity or a read rule. At least ten local `raw_history` GP files (25 Oct to 15 Nov) and later landings to 27 Nov exist on the
  development machine (spike and trial runs); they could seed earlier days, if the owner accepts files from outside production.

### 5. Backfill scope and method
**Decided 12 Dec 2026:** the yearly zip files; objects in orbit today first (Owner's decisions, 5).

The backfill is **a manual one-off outside the scheduled run**: an exception to the "unattended" rule, done once, by
the owner. It is made deterministic and repeatable by storing the untouched download and deriving everything from
that copy with a script in the repo. The app never depends on it day to day.

**Method.**

| Option | For | Against |
|---|---|---|
| **The yearly zip files (Recommended, if the terms allow and the format suits)** | What Space-Track's page tells users to do "for queries of many objects or large date ranges"; no API calls, so no rate-limit risk; one stored copy covers every scope below, so scope can be widened later without downloading again | Size, format and access **not seen**. "download TLEs" suggests TLE text: then `GP_ID`, `CREATION_DATE`, `APOAPSIS`, `PERIAPSIS`, `SEMIMAJOR_AXIS` and `PERIOD` are not in the files and the last four must be computed with Space-Track's published formulas (choice 2), which "may not match exactly" |
| `gp_history` API in batches (comma-delimited lists) | OMM fields exactly as the forward rows, `GP_ID` included | Under 300 requests an hour; response sizes for many objects over decades are unknown; a failed batch must not be asked for again without care ("do not download it again"); needs the account's login in a script, on a machine that has none by design |
| One request per object | – | Space-Track says not to. Rejected |

**Scope** (a filter on the stored copy; with the zips it does not change what is downloaded):

| Option | Objects | For | Against |
|---|---|---|---|
| Active payloads only | Not counted for this record | Smallest | Leaves out the junk the app is about; "active" changes over time |
| **Every object in orbit today (Recommended first)** | 32,631 on 27 Nov 2026 (19,776 payloads, 10,125 debris, 2,221 rocket bodies, 509 unknown) | Exactly the objects that have a card today | No decay curves for objects that have come down |
| Also objects that have come down | Space-Track's whole catalogue | Decay curves for the Re-entries views; pairs with D-086's lifecycle mart | No card to show them on yet (D-062: `catalogue_history` not published); the largest |

How many of the 138 million sets belong to objects in orbit today is **unknown** until the files are read. The
objects in orbit today add up to about 559,000 object-years since launch (measured from `LAUNCH_DATE`), or 204
million object-days. That is more than the whole archive, so past sets were on average fewer than one a day per
object, and thinning to a day may remove little.

**Thinning.** The backfill is thinned to the grain chosen in choice 1 for stored rows (recommended: not thinned,
each archived set once). The stored download is untouched either way.

**Telling the two apart, and duplicates.** Every row carries `flag_from_gp_history`. Forward rows also carry
`_run_id`; backfilled rows carry the source file's name. Across the two sources `GP_ID` may be missing from the
archive, so the rule is: one row per (`NORAD_CAT_ID`, `EPOCH`); where both exist, the forward row wins (it has
Space-Track's own derived values); within the archive, the later row in file order wins. A dbt test asserts the pair
is unique.

**Where the download lives.** Private S3 only (`source_archive/...` above), with a SHA-256 list committed to the
repo (hashes, not data). Never in the repo, never on Heroku.

### 6. Terms to settle before the backfill
**Decided 12 Dec 2026:** rely on the blanket approval, without asking Space-Track first (Owner's decisions, 6). This
is not what the table below recommended; the table is kept as what was weighed. The gap-fill row was not put to the
owner: it stays a design assumption.

| Question | Options | Recommended |
|---|---|---|
| Does a later gap-fill for the same object count as downloading "again"? | (i) Assume yes: never ask `gp_history` for a gap; gaps are permanent. (ii) Ask Space-Track | (i) now, and design for it (choice 4). Ask as part of (iii) below |
| Is a public height series per object "basic SSA data", or "analysis of data" needing approval? | (i) Rely on the blanket approval: the series is TLE/OMM fields (`APOAPSIS`, `PERIAPSIS`, `EPOCH`) with the citation, as D-064 did for TIP. (ii) Get written confirmation first | (ii) before the backfill is published. The agreement and the approval do not mention historical data. (a) can ship on (i): it republishes the same fields the app shows today |
| Does bulk historical data change anything? | Unknown | Ask in the same message; keep the reply in the repo's records (no personal details) |
| Citation and caution | – | Every chart and dataset: "USSPACECOM via Space-Track.org" and the caution that public element sets must not be used for conjunction assessment, in the dataset envelope (D-010) and beside the chart. Not a choice: CLAUDE.md already requires it |

How to ask: through the contact route Space-Track gives its account holders. The address was not looked up for this
record.

### 7. How the app would receive it (outline only; its own decision before it is built)
**Decided 12 Dec 2026, in part:** the chart waits for the backfill (Owner's decisions, 8). The design of the app's
history file below is still an outline and remains its own later decision.

- D-010's trigger fires: "dense time series for orbit history: consider a binary feature dataset inside the same
  envelope rules". The dataset is `element_history`, one object at a time.
- It cannot be one file. At one row a day, 32,600 objects over decades is hundreds of millions of values.
- It cannot be held in the dyno's memory (449 of 512 MB in use). D-062's page store (compressed blocks, one block
  read per request) is the pattern to look at: blocks of objects, read from disk on demand.
- A likely shape: history up to the end of last year in frozen blocks, rebuilt only at the backfill and once a year;
  the recent window from the mart of choice 4, rebuilt each run. The card joins the two.
- Size on a phone, by arithmetic, not measured: the ISS (launched 1998) at one point a day is about 10,200 points;
  as three plain JSON arrays about 215 KB before compression. Vanguard 1 (1958) about 25,000 points, about 520 KB.
  A 360 px wide chart cannot show more than a few hundred positions, so a per-object series thinned to about 700 to
  1,500 points (lowest and highest per bucket) is about 15 to 30 KB before compression, with a "last 90 days" view at
  full daily detail. Compressed sizes and parse times need measuring on a real series.
- Column arrays under real field names (`epoch`, `apoapsis`, `periapsis`), with the envelope's `attribution` and
  `caution`; no lookup layer (D-009, D-010).
- The chart itself (look, controls, where it sits on the card) is a UX decision for discussion and a local
  mock-up first. Nothing here settles it.

### 8. Sequencing
**Decided 12 Dec 2026:** apply the `RawHistoryDays` stopgap; build (a) first; the chart waits for the backfill
(Owner's decisions, 7 and 8). Point 3 below was therefore not chosen; it is kept as what was weighed.

1. **A stopgap the owner can apply now, if wanted:** raise the stack parameter `RawHistoryDays` (e.g. 91 to 400). It
   is a parameter update, no template change. It stops the first raw GP copies expiring (91 days after production's first
   upload; probably mid-February 2027, not checked) while the rest is decided. Cost: it keeps every raw copy, GCAT
   included; about 9.9 GB a year for GP alone at four runs a day.
2. **(a) ships first and on its own.** It needs choices 1 to 4, the prefix and access rule applied by the owner, and
   the seed from `raw_history`. It needs nothing from Space-Track beyond the GP query already made, and no extra
   request.
3. **The chart can launch on (a) alone**, with weeks or months of data, if the owner prefers that to waiting.
4. **(b) is blocked on:** the owner signing in to see the zips' size and format; the archive prefix; and, to be
   useful, the app design of choice 7. (As first written it also waited on the terms answers and on choices 1, 2
   and 5; the owner settled those on 12 Dec 2026.) It is not blocked on (a), but
   doing (a) first means the two sources overlap, which checks the backfill's computed heights against Space-Track's
   own.
5. **Alerts come last.** They read the recent-window mart. What counts as an orbit change is its own decision.

## Superseded in part (14 Dec 2026): the 90-day mart and its 2-day table removed
The owner, 14 Dec 2026: "Yes, drop the 90 day mart and 2-day table, seems redundant now. Keep upload state push."

This replaces the owner's decision 9 ("90 days, full kept columns", 13 Dec 2026) and the mart of choice 4 (option C,
"How C would work"). Everything else in part (a) stands.

**Why it is redundant.** The write-once store `orbit_history/` (stage 2a writes one Parquet file a run; `sattrack_state.py
push` uploads it create-only) already holds every kept element set for good. The tracker reads `fct__gp_elements`,
which is unchanged. Nothing read `fct__gp_element_history`: the chart's export (choice 7) is still to be designed and
can read the store, as the record already intended for the backfill. The mart would have made the warehouse about
620 MB at 90 days (see "Sizes" below), downloaded and uploaded whole every run.

**Removed:** `fct__gp_element_history` (its contract, tests, post-hook and the var `gp_element_history_days`),
`int__spacetrack__gp_element_recent` (and its unit test), `stg__orbit_history__spacetrack_gp` and the dbt source
`orbit_history` (so its freshness check goes too), the table `raw_orbit_history.spacetrack_gp` that stage 2a filled
(`ORBIT_HISTORY_RECENT_DAYS`), the source and table doc blocks, the dbt-bouncer rules added for them (the
`orbit_history` staging folder and its name pattern; MAT-02 back to "intermediate models and marts are tables";
MAT-06 removed). The sourced definitions of `flag_from_gp_history` and `flag_without_checksum` (Batch 20) stay: they
describe columns of the store files.

**Kept unchanged:** stage 2a's store file (layout, columns, `GP_ID` de-duplication, write-once, failure handling),
the push of `orbit_history/` in the state script, the template change, the backfill (part (b)). "Not kept before"
never depended on the 2-day table: it comes from the seen-GP_ID list `ingest_state.orbit_history_seen_gp_id`, which
is still replaced only after the file is written and read back, in one transaction. So the failure table under "Part
(a) as built" still holds, with "the warehouse transaction" now being the replacement of that list alone.

**The production warehouse.** It still holds the four objects. Stage 4b's orphan cleanup (`run_pipeline.drop_orphans`)
drops tables and views in the dbt schemas that no current model builds, and tables in `raw_*` schemas that no source
or seed declares, then any `raw_*` schema left empty. So the first run after merge drops
`marts_tracking.fct__gp_element_history`, `intermediate.int__spacetrack__gp_element_recent`,
`staging.stg__orbit_history__spacetrack_gp`, `raw_orbit_history.spacetrack_gp` and the `raw_orbit_history` schema,
and lists them in the run report's `orphan_cleanup` line; later runs find nothing (tested in `test_drop_orphans.py`).
A held tracking unit restores the old mart from the live file first, and the same cleanup then drops it.
`ingest_state` is not a `raw_*` or dbt schema, so the seen list is never touched.

**Revisit when** a feature needs recent element sets in the warehouse (orbit-change alerts, for example): build that
mart from the store or a small window then, sized for its use, rather than restoring this one.

## Part (a) as built (13 Dec 2026, PR #160)
What was built follows choices 1 to 4 and the owner's decision 9. Where it differs from "How C would work" (choice 4),
the reason is given.

**The store.** `sattrack_ingest/orbit_history.py`, run as its own stage (`orbit_history`) after ingestion in
`run_pipeline.py`. Layout, locally and in S3 (same relative path):
`orbit_history/spacetrack_gp/year=YYYY/month=MM/<run_id>.parquet`, one file per run, zstd Parquet, the 18 fields in
Space-Track's names and types (INTEGER, BIGINT, TIMESTAMP, DOUBLE; `decimal` fields as DOUBLE, as
`stg__spacetrack__gp` casts them), `_run_id` and `flag_from_gp_history` (BOOLEAN, false), sorted by `NORAD_CAT_ID`,
`EPOCH`, `GP_ID`. Why this layout:
- **One file per run** is the only write-once shape: S3 objects cannot be appended to, and the role cannot delete or
  overwrite (uploads are create-only). About 1,460 files a year of 1 to 2 MB.
- **Folders by the run's UTC month (hive style)**, not by epoch month: one run's rows span up to 10 days of epochs, so
  epoch folders would split a run across two files at month ends and could write into a month already "closed". By
  run month, a month's folder is never touched again once it ends, and a reader that wants a period lists or reads one
  folder per month (DuckDB and Arrow read `year` and `month` from the folder names and skip the others). A flat folder
  (the record's first sketch, `orbit_history/spacetrack_gp/<run_id>.parquet`) would need a list of every file ever
  written to read any month. The backfill can use its own sibling folder (e.g. `spacetrack_gp_history/`), keyed by
  epoch year, since it is written once from the archive.

**"Not kept before", without reading S3.** The pipeline role cannot read `raw_history/` and the runner holds no old
store files, so the store itself cannot be checked. The record's sketch compared with "the previous landing" in the
working copy. Built: a small list in the warehouse, `ingest_state.orbit_history_seen_gp_id` (the GP_IDs of the last
landing whose rows are safely written; about 32,600 numbers, under 1 MB). GP returns only the newest set per object,
so a GP_ID not in the latest landing never returns, and comparing with that list is enough. The difference from "the
previous landing": the list is replaced only after the run's file is written and read back, in one transaction with
the warehouse rows below. If the write fails, the list is not moved on, and the next run keeps the same sets (if GP
still returns them) instead of skipping them as "already landed". The order of events, and what each failure leaves:

| Failure | Store | Seen list | Next run |
|---|---|---|---|
| Before or while writing the file | No file (the temporary file is removed) | Unchanged | Keeps the same sets again |
| After the file, in the warehouse transaction | The file | Unchanged (rolled back) | Writes some of the same GP_IDs again: duplicates, harmless |
| The run's warehouse is not promoted (pipeline error, crash, upload error) | File uploaded or not | The old list stays in S3 | Same as above |
| The store upload is refused (`AccessDenied`, the template change not applied) | Skipped with a warning | Moves on | Those sets are not in S3; `raw_history/` (400 days) still holds them for the seed |

A row without `GP_ID`, `NORAD_CAT_ID` or `EPOCH` cannot be keyed: it is left out and counted; a non-empty value that
does not cast becomes NULL and is counted. Either makes the stage warn; neither stops the rest. A failure of the
stage is a warning and holds no unit: the app never reads the store.

**The warehouse side and the mart.** Reading the Parquet store from dbt directly does not work on the runner: it holds
only this run's file, and a run that keeps nothing (or skips GP as fresh) has no file, so the read would fail and
hold the tracking unit. So the stage also adds the kept rows to `raw_orbit_history.spacetrack_gp`, which keeps the
last 2 days of kept rows (`ORBIT_HISTORY_RECENT_DAYS`) and is declared as the dbt source `orbit_history`. Two days
cover up to seven runs in a row whose tracking unit was held: the next good run still merges their rows. Then
`stg__orbit_history__spacetrack_gp` (renames to the repo's names) → `int__spacetrack__gp_element_recent` (one row
per `GP_ID`, the first run's; epoch in the window) → `fct__gp_element_history`: `materialized: incremental`,
`delete+insert` by `gp_id`, `full_refresh: false`, a contract, a post-hook that deletes rows whose epoch has left the
window. `on_schema_change` is `append_new_columns`: `fail` stopped every incremental run in dbt 2.0.8 because it
compared type names (`integer` against `INTEGER`) on an unchanged table; the contract still fixes every type. dbt-bouncer:
marts may now be `incremental` (MAT-02), and MAT-06 requires `full_refresh: false` set on this mart. A held tracking
unit restores the mart from the live file, so it keeps its last good rows. Tested locally on a copy of the 28 Nov
warehouse: the first build, a second landing merged (32,631 then 49,000 rows, unique by `gp_id`), a rebuild with
nothing new (unchanged), and the window shortened by the var (35,525 left, the oldest epoch inside it).

**Sizes (13 Dec 2026).** Measured: one real landing kept whole is 32,631 rows in a 2,141,098-byte file (65.6 bytes a
row); ten local `raw_history` landings (25 Oct to 15 Nov), one row per `GP_ID`, are 247,924 rows: 60.9 bytes a row in
Parquet and 58.2 in a DuckDB table with the mart's columns. Estimated from those and choice 1's rates:

| What | Rows | Size |
|---|---|---|
| The store, a year | about 34 million (27 to 44) | about 2.1 GB (1.6 to 2.9); about $0.05 a month more for each year kept (S3 price not verified) |
| A run's file | about 23,500 (16,000 to 30,000) | about 1.5 MB |
| `raw_orbit_history.spacetrack_gp` (2 days) | about 190,000 | about 11 MB |
| `fct__gp_element_history` at 90 days | about 8.4 million (6.7 to 10.8) | **about 490 MB (390 to 630)** |
| the same at 30 / 14 / 7 days | 2.8 M / 1.3 M / 0.66 M | about 165 / 77 / 38 MB |

The 90-day mart would make the warehouse (131 MB, D-078) about 620 MB. Every run downloads and uploads it whole, and
S3 keeps about 120 superseded versions (30 days at four runs a day): about 74 GB, about $1.70 a month at the
unverified price, which passes D-078's $1 trigger and this record's "warehouse passes 250 MB because of the window
mart" trigger. It grows by about 5.4 MB a day, so it reaches 250 MB about 45 days after the first run. **This is put
to the owner** (the window is one var; shortening it trims the table at the next run).

**The template change (not deployed; the owner applies it after merge).** `infra/aws/sattrack-core.yaml`:
`orbit_history/*` added to `WriteOwnPrefixesNoDelete`; a new statement `ReadOrbitHistoryAndItsSource` with `GetObject`
on `orbit_history/*` (the later export) and `source_archive/spacetrack_gp_history/*` (the backfill script; listing is
already allowed by `ListOwnBucket`, so no new `ListBucket`); a lifecycle rule `orbit-history-kept-for-ever` with only
`NoncurrentVersionExpiration` of 1 day. `source_archive/` has no rule of its own (the bucket-wide rules that abort
unfinished multipart uploads and remove expired delete markers apply to it, as to every prefix; neither expires a
current object). cfn-lint passes. Until the change is deployed, the state script skips `orbit_history/` with a
warning and the run is otherwise unchanged.

**Not built here.** The seed from `raw_history/` (choice 4: needs the admin identity or a read rule); lowering
`RawHistoryDays` after it; the backfill (b); the export and the chart (choice 7); `fct__gp_elements` gaining `gp_id`
and `creation_date` (not needed: the new mart carries both).

## Part (b) as built (13 Dec 2026, PR #161; run locally, nothing uploaded)
`pipeline/scripts/backfill_gp_history.py` (logic in `sattrack_ingest/orbit_backfill.py`, parser in
`sattrack_ingest/tle_format.py`). Run by hand; it never calls Space-Track and never writes to S3.

**Input.** A local copy of `source_archive/spacetrack_gp_history/`: the 29 yearly files (`tle2004_1of8.txt.zip` to
`tle2004_8of8.txt.zip`, `tle2005.txt.zip` to `tle2025.txt.zip`) and `SHA256SUMS` (`sha256sum` format). `TLEs.zip`
is never read: **all 29 of its inner zips are damaged**, not 14 as first recorded (see Evidence); the owner re-fetched
all 29 files separately on 13 Dec 2026. The scope comes from a GP landing given on the command line (a warehouse
`.duckdb`, opened read-only, or a `raw_history` GP Parquet file): the objects without a decay date. The summary
records its object count and a SHA-256 of the sorted IDs, so a re-run can use the same scope.

**Checks, each failing closed (no store file is written).** Every file the run reads must be listed in `SHA256SUMS`
and match it. Every source is read to the end of each entry, which checks its CRC; a damaged source stops the run
(`--sources` picks a subset). Each element set must pass: both lines present and in order, length, line numbers,
**the per-line checksum** (Space-Track's FAQ rule: digits count their value, a minus sign 1, the rest 0, modulo 10, in
column 69), the same catalogue number on both lines (Alpha-5 decoded), and every field parsing at its column. A set
that fails is counted by reason in the summary and left out, never repaired.

**Lines without a checksum column (investigated 13 Dec 2026).** The archive holds element sets in two layouts,
mixed in blocks within each file (3 blocks in `tle2004_1of8`, 715 in `tle2016`, 1,435 in `tle2019`):
- the standard layout, 69 characters a line, with the checksum in column 69 and Space-Track's element number;
- a padded layout, 68 characters a line: every field zero-padded (`034.2512`, `00.96673706`), explicit `+` signs,
  columns 65 to 68 holding a zero-padded element number (mostly `0001`), and **no column 69**:

      1     5U 58002B   15365.81284519 +.00000112 +00000-0 +11793-3 0 0001
      2     5 034.2512 207.7451 1847943 219.9986 124.9000 10.8472700002827

It is not a parsing fault. Every field sits at the standard column (a padded set read without the checksum gives its
checked twin's elements exactly, below); the lines are not cut short, shifted or stripped (lengths are exactly 68
on both lines, LF endings, no trailing spaces lost: the last character is a digit of the revolution number); and
their last digit agrees with a checksum of columns 1 to 67 about 1 time in 10, which is chance (`tle2019`: 418,454
of 4,189,171 line 1s), so no checksum moved one column left. The lines genuinely have no checksum. Space-Track's
FAQ ("Do all ELSETs have checksums?", https://www.space-track.org/documentation, read 13 Dec 2026) says it "has
updated its code to include checksums for all current and historical ELSETs", over "8 Million ELSETs that did not
previously include one"; the yearly zips evidently hold the older rendering. The page says nothing about the zips'
layout. Counts, full passes over four files (`no checksum` = padded sets; every one also passes every other check
and has the same catalogue number on both lines, except 1 short line in `tle2020`):

| File | Checked sets | Padded sets | of which objects in orbit today | Padded keys also present checked | Padded epochs |
|---|---|---|---|---|---|
| `tle2004_1of8` | 92,769 | 1,723,290 | 1,371,842 | 0 | 2001 (all but 87) |
| `tle2016` | 3,335,414 | 3,271,716 | 2,759,952 | 144,829 (4.4%) | 2016 (99.7%) |
| `tle2019` | 3,694,480 | 4,189,171 | 3,395,163 | 153,503 (3.7%) | 2019 (99.8%) |
| `tle2020` | 4,705,989 | 6,932,921 | 5,444,713 | not measured | 2020 (99.7%) |

In the run's per-file log (files 1 to 24) padded sets are 0 to 31 a file for 2006 to 2014, and large in the 2004
parts 1 to 5 and 2015 to 2020. Read the other way: for 2016 to 2020 the padded sets are about half the archive's
element sets, and 96% of their (object, epoch) keys exist only in that layout, so rejecting them removes roughly
half the history in those years (and almost all of 2001). Where both layouts hold the same key (a sample of 29,944
keys in `tle2019`), the orbital elements agree on about 99% of keys (each of mean motion, eccentricity, inclination,
node, perigee, mean anomaly and B* differs on 139 to 306), but **the revolution number differs on 80%** (24,052),
by more than 50 on 9,000, and the element number is a placeholder. Accepting them means: no transmission check on
at least 35.3 million sets (files 1 to 24; 2021 to 2025 not yet read) (a corrupted digit would go undetected; field and catalogue checks still apply);
`REV_AT_EPOCH` on those rows is not trustworthy; and where a padded set and a checked set share a key, "later in
file order wins" would sometimes keep the padded one.

**As decided (owner, 13 Dec 2026, decision 13: keep them, prefer checked, blank the revolution number, flag them).**
- **Recognised strictly.** A set is padded only if both lines are 68 characters and match the padded shape column for
  column (`tle_format.PADDED_LINE1/2`: signed derivative fields on line 1, zero-padded angles and mean motion on line
  2, a right-aligned element number, Alpha-5 or right-aligned catalogue number). Measured: 99.97% of the 68-character
  sets of `tle2004_1of8` and `tle2004_3of8` match, 98.7% of `tle2019` and 98.1% of `tle2020`. The rest stay
  rejected as `no_checksum_not_padded_layout` and counted (with how many would parse, `no_checksum_valid`): a few
  dozen with an international designator one digit short (`0133B`), and analyst objects (80000 to 89999; 53,477 in
  `tle2019`, 133,620 in `tle2020`) whose line 2 is space-padded, a standard line without its checksum. Any line that
  is neither a valid standard nor a valid padded line is rejected by reason as before.
- **Prefer checked.** Where a padded and a checksummed set share (`NORAD_CAT_ID`, `EPOCH`), the checksummed one is kept
  whatever the file order; among sets of the same kind the later in file order wins, within a unit and across units.
- **`REV_AT_EPOCH` NULL** on padded rows (not a guess). The placeholder element number is not a kept field, so there
  is nothing to blank.
- **Flagged** with a new store column, `flag_without_checksum` (BOOLEAN; 1/0 in the warehouse): true on padded sets,
  false on every other backfilled row and on every forward-capture row (GP's sets all carry checksums). Definition in
  `col__flag_without_checksum`, citing the FAQ above. It is added to `STORE_COLUMNS` after `flag_from_gp_history`, so
  the forward capture's files and `raw_orbit_history.spacetrack_gp` carry it too (an older warehouse's table gets the
  column, false on its rows); `stg__orbit_history__spacetrack_gp` passes it through (accepted values: 0). It is not
  carried into `int__spacetrack__gp_element_recent` or `fct__gp_element_history` (mart columns are decision 9; their
  rows are all forward, so it would always be 0).
- **The default.** `--reject-padded` rejects them instead (`padded_layout_rejected`). The summary's `padded_layout`
  counts padded sets parsed, in scope, kept, dropped as duplicates of a checked set, dropped as duplicates of a later
  padded set, and rejected.

**Fields.** The 16 of D-087's 18 that TLE text carries, under Space-Track's GP names and the capture's types
(`KEPT_FIELDS`, imported, not redefined). `GP_ID` and `CREATION_DATE` are NULL. `EPOCH` from the two-digit year (57 to
99 = 19xx, else 20xx, as Space-Track's glossary says) and the day fraction, to the microsecond, rounded half up.
`MEAN_MOTION_DOT` as printed (Space-Track's GP value is the same number); `MEAN_MOTION_DDOT` and `BSTAR` from the
implied-decimal form.

**Derived fields (owner, 13 Dec 2026: "Compute them, flagged").** `PERIOD`, `SEMIMAJOR_AXIS`, `APOAPSIS` and
`PERIAPSIS` by the formulas in Space-Track's FAQ ("Why did you add period, apogee, perigee, and semi-major axis to the
TLE and TLE_latest API classes and how do you calculate them?", https://www.space-track.org/documentation, read
13 Dec 2026): `period = 1440/n`; `a = (mu/(n*2*pi/(24*3600))^2)^(1/3)` with mu "the standard gravitational parameter
for the earth (398600.4418)"; `apogee = (a * (1 + e)) - 6378.135`; `perigee = (a * (1 - e)) - 6378.135`. The FAQ is
written for the TLE classes and says values "may not match exactly"; it does not say GP uses the same formulas, so
they were checked against GP (below). "Flagged": every backfilled row has `flag_from_gp_history = true`, which marks
both that the row came from the archive and that its four derived values were computed by SatTrack. There is no
separate column for the second meaning (the store's schema is the capture's).

**Validation of the derived fields** (`backfill_gp_history.py validate-derived`, 13 Dec 2026). The archive ends in
2025 and the local GP landings are from Oct to Nov 2026, so the two do not overlap. Instead, the landings' own
`TLE_LINE1`/`TLE_LINE2` were parsed exactly as the backfill parses the archive and compared with the same rows' GP
fields: 358,231 rows from 11 landings (ten `raw_history` files, 25 Oct to 15 Nov 2026, and the 27 Nov warehouse
landing). No line was rejected; `NORAD_CAT_ID` and `EPOCH` matched on every row; `MEAN_MOTION`, `INCLINATION`,
`RA_OF_ASC_NODE`, `ARG_OF_PERICENTER`, `MEAN_ANOMALY`, `MEAN_MOTION_DOT` and `REV_AT_EPOCH` matched exactly.
Absolute differences, computed against Space-Track's value:

| Field | Max | Mean | From GP's own `MEAN_MOTION` and `ECCENTRICITY`: max / mean |
|---|---|---|---|
| `PERIOD` (min) | 0.0043 | 0.00025 | 0.0043 / 0.00025 |
| `SEMIMAJOR_AXIS` (km) | 0.030 | 0.00025 | 0.030 / 0.00025 |
| `APOAPSIS` (km) | 0.043 | 0.00034 | 0.039 / 0.00025 |
| `PERIAPSIS` (km) | 0.025 | 0.00035 | 0.022 / 0.00025 |

By orbit size, from TLE text (the worst of the three km fields): semi-major axis under 10,000 km (286,048 rows)
0.00096 km at most; 10,000 to 50,000 km (39,301) 0.0031 km; over 50,000 km (251) 0.043 km. A mean of 0.00025 is what
rounding to Space-Track's three printed decimals gives, so the formulas and constants are Space-Track's. The extra
differences come from TLE text holding 7 eccentricity digits where GP holds 8, and, for the very high orbits, from the
8-decimal mean motion. `ECCENTRICITY` itself differs by at most 5e-8, `BSTAR` by at most 4.9e-5 (GP holds more
digits) and `MEAN_MOTION_DDOT` by at most 2.6e-7, all from TLE text's shorter fields.

**Grain and duplicates** (owner, 13 Dec 2026). Each element set once. TLE text has no `GP_ID`, so the backfill's key
is (`NORAD_CAT_ID`, `EPOCH`); within the archive a checksummed set beats a padded one whatever the file order
(decision 13), and among sets of the same kind the later in file order wins (sources in year and part order, then
line order). Duplicates do cross files: in files 1 to 24 of the stopped full run (checked sets of objects in
orbit today, 79.2 million rows), 978,817 keys were repeated, 13,197 of them across files (14,554 extra rows, mostly in
neighbouring files, e.g. 8,350 between `tle2008` and `tle2009`), and 673 of those carried different values, so the
rule matters. Store files are unique on that pair (checked when each file is read back). `_run_id` is the fixed
backfill id `backfill-gp_history-<date>`; the run refuses a different shape.

**Where it goes, and the overlap with forward rows.** A sibling of the capture's folder, as "Part (a) as built"
suggests: `orbit_history/spacetrack_gp_history/year=YYYY/month=MM/<run_id>.parquet`, the folders being the element
set's **epoch** month (the capture's are the run's month). Written once, zstd, sorted by `NORAD_CAT_ID`, `EPOCH`.
The same archive copy and scope give byte-identical files (tested, and checked on `tle2004_1of8`). Overlap with forward
rows: the archive ends with 2025 and the store starts in Dec 2026, so none today. The rule for readers stays as in
choice 5: one row per (`NORAD_CAT_ID`, `EPOCH`), the forward row (`flag_from_gp_history = false`) winning, because it
carries `GP_ID`, `CREATION_DATE` and Space-Track's own derived values. No reader of the backfill folder exists yet: the
mart (`fct__gp_element_history`) reads only the capture's recent rows; the export for the chart (choice 7) will apply
the rule.

**Resumable run (13 Dec 2026, after two stopped full runs).** The first design staged all 29 files in one DuckDB and
wrote the store only at the end; both full runs were stopped (a restart, then Claude Code's low-memory stop) while
reading `tle2021`, file 25, and wrote nothing. The run now works in two phases with its state in a work folder
(`--work-dir`; removed when the run finishes, `--keep-work` keeps it):
1. **One unit per source file.** Parse to a CSV, stage in a DuckDB file of the unit's own (512 MB cap, 2 threads,
   spilling to disk), de-duplicate within the file (checked first, then the later line), write one zstd Parquet file per epoch month,
   delete the CSV and the DuckDB file, then write the unit's manifest (source SHA-256, the run's settings, counts,
   each file's rows and SHA-256) and rename the folder from `<source>.partial` to `<source>`.
2. **One store file per epoch month**, once every unit is done: the month's unit files are read together and
   de-duplicated across files (checked first, then the later source in (year, part) order); the store file is written once, with
   a record (its SHA-256) written before it is moved into place.
This gives the same rows as one pass over the archive: a key's winner has the greatest (checked, source order, line
order), so no set in its own file beats it on (checked, line order) (phase 1 keeps it) and no other file's winner
beats it on (checked, source order) (phase 2 keeps it); tested on fixed and randomised archives. A restart (the same command) skips units whose manifest matches the plan
and whose files match their hashes, deletes an unfinished `.partial` unit and redoes it, and skips store months
already written and checked. It fails closed, never overwriting, on a changed source, a changed scope or checksum
rule, a damaged unit file, a store file without a record, or a work folder it did not create. Until the first store
file is written the source list may change (to leave out a damaged file), finished units being reused. Same copy in,
same bytes out, including across a stop and restart (tested). Only one unit is in memory at a time.

**Runs (13 Dec 2026, laptop, DuckDB 2.0.0, memory limit 1 GB, 2 threads; the resumable runs 512 MB).** Scope: the 27 Nov 2026 landing, 32,631
objects.

The full run (all 29 files) was cut off by a laptop restart while reading `tle2021` and wrote nothing (the store was
then written only at the end). Restarted clean on 13 Dec 2026, it was stopped again at the same file for low system
memory (process peak 1,024 MB; 2.4 to 4.2 GB free on the machine), having parsed files 1 to 24 (figures in its log).
That led to the resumable design above. A resume test on a sample (`tle2004_1of8` and `tle2019`, scratch output, 13 Dec 2026): the run was killed (process
stopped by force) while parsing `tle2019`, after the first unit's manifest was written; the restart verified and
skipped `tle2004_1of8`, deleted the unfinished `tle2019.partial`, redid it and wrote the store: 3,787,249 checked
sets, 2,867,816 in scope, 24,143 duplicates within files, 0 across (the two files do not overlap in epoch), 2,843,673
rows, 13,914 objects, 22 store files, 202 MB; 5,912,466 padded sets rejected (4,767,005 of them objects in orbit
today). Peak memory 603 MB (the process, DuckDB included; 65 MB while parsing; at least 2.9 GB free on the machine
throughout), against 1,024 MB with the old design. `tle2019` took 234 s. An uninterrupted run of the same sample gave byte-identical store files (all 22 SHA-256s equal).A second start of the
finished run is refused (its summary exists).

The same sample again after decision 13 (padded sets kept; 13 Dec 2026; killed after the first unit while parsing
`tle2019`, then resumed): unit 1 (`tle2004_1of8`) 1,816,007 sets, 1,723,238 of them padded; the restart skipped it and
redid `tle2019` (7,830,173 sets). Totals: 9,646,180 sets parsed, 7,613,518 in scope, 7,471,595 rows written (14,221
objects, 92 store files, 505 MB). Padded sets: 5,858,931 parsed, 4,745,702 in scope, **4,627,922 kept**, **114,482
dropped as duplicates of a checked set**, 3,298 dropped for a later padded set, 0 rejected (`--reject-padded` off).
Checked sets dropped for a later checked set: 24,143. Rejected: 53,535 not in the padded layout (21,303 of them
objects in orbit today, all numbered 80000 to 89999), 1,472 checksum mismatches, 41 too long. Rows by epoch year:
2001 1,371,805, 2004 70,059, 2018 7,441, 2019 6,022,169, the rest under 100. Peak memory 639 MB (the process; at
least 1.9 GB free on the machine, with the test suite running beside it); `tle2019` took 445 s. An uninterrupted run
gave byte-identical files (all 92 SHA-256s equal).

**Numbers 80000 to 89999 (found 13 Dec 2026; decided: decision 14).** Today's GP landing (27 Nov 2026) lists 209 objects in orbit
numbered 80000 to 89999, named "TBA - TO BE ASSIGNED" with object id UNKNOWN. In the 2019 archive the same numbers are analyst
objects (no international designator). The scope matches them by number, so the sample kept 16,734 rows for 199 such
numbers (16,704 padded). Whether a 2019 analyst number is the same object as today's is not known. Decided: left out
(decision 14).The full run has not been started again: the owner
starts it.

**Not done.** Nothing uploaded (the store prefix's template change is not deployed). The owner's questions below.
The published archive's own span and completeness were not checked against any other source.

## Evidence
**Measured, 12 Dec 2026, read-only, on local DuckDB copies of `raw_spacetrack.gp`** (five distinct landings: runs of
25 Oct, 15 Nov, 20 Nov, 21 Nov and 27 Nov 2026, in `%LOCALAPPDATA%\sattrack_spike`, `sattrack-omm` and
`sattrack-data`). No production data was read; no AWS or Space-Track call was made.

| Landing (UTC) | Rows | Published in the last 6 h | last 24 h | last 48 h | Epoch after the load time |
|---|---|---|---|---|---|
| 25 Oct 22:43 | 32,404 | 91.7% | 91.7% | 95.9% | 8 |
| 15 Nov 12:49 | 32,658 | 71.9% | 91.7% | 95.8% | 14 |
| 20 Nov 03:17 | 32,676 | 70.4% | 87.5% | 92.8% | 15 |
| 21 Nov 14:23 | 32,652 | 68.1% | 91.7% | 95.3% | 13 |
| 27 Nov 20:38 | 32,631 | 56.3% | 90.4% | 95.2% | 12 |

("Published" is `CREATION_DATE` against the landing's `_loaded_at`. One row per object in every landing.)

- **Change between landings.** 20 Nov to 21 Nov (35.1 hours): 32,605 objects in both; 30,598 (93.8%) had a new
  `EPOCH`; 118 more had the same `EPOCH` with a new `GP_ID`. 21 Nov to 27 Nov (6.3 days): 32,124 of 32,392 (99.2%)
  had a new `EPOCH`. 25 Oct to 27 Nov: all 32,001.
- **By type, 27 Nov, published in the last 24 hours:** payloads 97.6%, rocket bodies 95.7%, debris 77.2%, unknown
  50.5%.
- **`ELEMENT_SET_NO`** was 999 on every row of every landing.
- **A few epochs are in the future** (8 to 15 rows a landing, up to days ahead). A day-grain rule must expect them.
- **Parquet bytes a row** (DuckDB `copy`, 27 Nov landing, 32,631 rows; and the five landings stacked, one row per
  object and epoch, 160,194 rows, sorted by object and epoch):

| Columns | One landing | Five stacked |
|---|---|---|
| All 46, as text (as `raw_history` writes it) | 6,768,624 bytes, 207 a row | 181 a row |
| 20 typed (the 18 of choice 2, `ELEMENT_SET_NO`, `_run_id`), zstd | 66 a row (90 with DuckDB's default compression) | 61 a row |
| 6 typed (height only), zstd | 20 a row | 17 a row |

  The ten local `raw_history` GP files are 6.62 to 6.79 MB each; D-078 measured 6.7 MB in a production run.
- **ISS (25544), from the five landings:** apogee 424.2 km on 25 Oct to 422.8 km on 27 Nov; perigee 414.8 to 412.8.
  So the fields do draw a height curve.
- **Objects in orbit by launch decade** (27 Nov): 1950s 8; 1960s 1,260; 1970s 2,562; 1980s 2,306; 1990s 4,831;
  2000s 1,652; 2010s 2,202; 2020s 17,301; no launch date 509.

**Estimated** (arithmetic on the above; none observed): rows a year for each grain (32,631 objects × 1,460 runs, ×
the measured rates); GB a year (rows × 61 bytes); every dollar figure; the warehouse-versions sums (× 120); the
backfill's 8.4 GB (138 million × 61 bytes); the 50 MB window mart; every app payload size.

**Read on 12 Dec 2026 without a login:** Space-Track's documentation page (the first part word for word, the rest
summarised by the fetch tool), its user agreement, and the `gp_history` field list. All quotes above are from those.

**The archive as downloaded (owner, 12 Dec 2026; read locally, nothing uploaded or published):**
- One download, `TLEs.zip`, 5.18 GB, holding 29 inner zips: `tle2004_1of8.txt.zip` to `tle2004_8of8.txt.zip`, then
  one a year, `tle2005.txt.zip` to `tle2025.txt.zip`. There is no file for 2026.
- **The format is two-line element text**, one element set on two lines (line 1 ends with a backslash). So the files
  carry no `GP_ID` and no `CREATION_DATE`, as choice 5's table expected: backfilled rows are keyed by object and
  epoch, and `APOAPSIS`, `PERIAPSIS`, `SEMIMAJOR_AXIS` and `PERIOD` must be computed.
- **14 of the 29 inner zips arrived truncated** (no end-of-directory record; they cannot be opened): 2004 parts 1,
  5, 6 and 8, and 2006, 2007, 2008, 2010, 2011, 2013, 2015, 2017, 2020 and 2022. The 15 intact ones unpack to about
  21.5 GB of text.
- The owner fetched `tle2004_1of8.txt.zip` again on its own as a test: 98,535,452 bytes (the truncated copy was
  31,448,640), every entry passes its CRC check, 252,632,381 bytes of text. So the files on the share are whole
  and the first transfer was cut short. The other 13 are still to be fetched.
- **Corrected 13 Dec 2026: the other 15 inner zips are damaged too.** Each has an end-of-directory record, so it can
  be listed (the "21.5 GB" above is what their directories claim), but holds far fewer bytes than its directory says
  (e.g. `tle2004_4of8`: 17.2 MB stored, 53.9 MB claimed; `tle2025`: 880 MB against 1,135 MB), and inflating
  `tle2004_2of8`, `2004_4of8`, `2009` and `2014` fails with a data error after 10 to 17 MB. The outer `TLEs.zip`
  itself is consistent. The owner re-fetched all 29 files separately on 13 Dec 2026; those are whole (every entry
  passes its CRC check) and are what the backfill reads. `TLEs.zip` is kept in the archive prefix untouched, unused.
- **What the files hold (13 Dec 2026, from the backfill runs).** Two layouts: standard 69-character lines with a
  checksum, and a padded 68-character layout without one (measured under "Part (b) as built"). The yearly files are by publication, not
  by epoch: `tle2006` holds a set with a 1994 epoch and `tle2007` one from 1963 (9 such sets before 2004 in the
  three-file sample, all with mean motion under 5 revolutions a day). They are kept as published.
- Not checked: how far back the 2004 parts go, rows per file, and how many sets belong to objects in orbit today.
- The copy is on the owner's development machine for now. "Where the download lives" (choice 5) still stands: the
  untouched copy belongs in private S3 only, with its SHA-256 list in the repo, before the backfill is built.

**Verified after the record was first written (12 Dec 2026):** the stopgap was applied (`RawHistoryDays` 91 to 400,
stack `sattrack-core`, rule `raw-history-retention` on `raw_history/` now 400 days); S3 held 40 raw GP copies, about
264 MB, the oldest from 16 Nov 2026.

**Could not be verified:**
- The yearly zips: whether the 13 files still to be fetched arrive whole, and how far back the archive goes.
- `tl3`'s 28 GB and 5 hours; CelesTrak's form limits; McDowell's archive notes (all second-hand, from the 12 Dec
  research pass).
- The redistribution sentence on the page as it stood on 12 Dec (D-064's quote of 29 Nov is used). The exact
  citation wording Space-Track wants, beyond "appropriate citation".
- Space-Track's own definitions of `GP_ID`, `MEAN_MOTION_DDOT` and the units of `MEAN_MOTION` and `SEMIMAJOR_AXIS`
  (the class sections need a login). The repo's doc blocks cite CCSDS for these.
- S3's price for eu-west-1.
- Distinct element sets per object per day, and DuckDB's table size for these rows.

## Consequences
If accepted as proposed:
- A second place where pipeline data lives for good, outside the warehouse file. It needs its own line in
  `docs/architecture.md`, `pipeline/README.md` and `infra/aws/README.md`.
- A template change the owner applies (a prefix, a read rule, no expiry). The pipeline role still cannot delete.
- The first incremental dbt model, with `full_refresh: false`. dbt-bouncer's rules and stage 4b's orphan clean-up
  must be checked against it before it merges.
- `fct__gp_elements` or a sibling gains `gp_id` and `creation_date` (additive).
- History has permanent gaps wherever runs were missed. The chart shows them as gaps.
- One recorded exception to "unattended": the backfill, once, by the owner, from a stored copy.
- The chart's launch date now depends on the backfill: on the owner seeing and downloading the zips, the archive
  prefix, and the app's history-file decision.
- While the stopgap is in force every raw copy is kept, GCAT's included (about 9.9 GB a year for GP alone). Lowering
  `RawHistoryDays` again after the seed is a step someone must remember: it belongs in the seed PR's checklist.
- A risk the owner has accepted: backfilled history is published on the blanket approval alone. Neither the
  agreement nor the approval mentions historical data, and the agreement restricts "the analysis of data".
- S3 cost rises by cents a month for (a). The backfill and its stored download would take the bucket past D-078's
  $1 trigger (estimate; the download's size is unknown). Accepted or revisited there.
- `CLAUDE.md`'s "EventBridge (daily)" should be corrected in a docs PR.
- D-086 merged first (PR #149); this record's entry follows it in `docs/DECISIONS.md`.

## Revisit when
- Space-Track changes its wording on `gp_history`, the zips, the rate limits, the user agreement or redistribution,
  or objects to the published history: stop publishing the backfilled rows until it is settled (they are flagged,
  so they can be left out by rule), and ask for written confirmation.
- A gap-fill from `gp_history` is ever wanted: that is a new question for the owner and for Space-Track (the
  design assumes it is not allowed).
- The owner sees the zips: their size, format and span replace every "unknown" in choice 5.
- The store has been seeded from `raw_history`: lower `RawHistoryDays` again (owner's decision 7).
- The zips turn out unusable or far larger than expected, so the backfill stalls: put the choice of launching the
  chart on snapshot data alone back to the owner.
- The first week of kept runs is in: replace choice 1's stand-in rate with real sets per object per day, and
  re-work the yearly sizes.
- The store passes 20 GB, or S3 passes $1 a month (D-078's trigger): consider thinning or a cheaper storage class.
- ~~The warehouse passes 250 MB because of the window mart: shorten the window.~~ The mart was removed (14 Dec 2026).
- Runs move again (D-078's trigger: hourly for LEO, a GP-only mode): the rows a year move with them.
- `catalogue_history` or D-086's lifecycle mart reaches the app: widen the backfill's scope to objects that have
  come down (from the stored copy, no new download).
- A feature needs a field that was not kept: it has no past. This is the cost of the height-only option, and the
  reason it is not recommended.
- A phone test of a real per-object series fails on size or parse time: thin harder, or move to a binary dataset
  (D-010).

## Owner's decisions (12 Dec 2026)
Given by the owner through the question dialog in the main session. The owner accepted the record as a whole on
13 Dec 2026. The option tables above are kept as the record of what was weighed.

1. **Grain: each element set once, keyed by `GP_ID`** (choice 1). Not thinned in the store. The daily grain remains
   available for what the app is served (choice 7, open).
2. **Columns: the full element set** (choice 2): the 18 typed fields marked "Yes", plus `_run_id` and the source
   flag (`flag_from_gp_history`). `ELEMENT_SET_NO`, the catalogue fields and the TLE lines are not kept in the store.
3. **Retention: keep for ever, in a new prefix that never expires** (choice 3). `raw_history/` stays at 91 days;
   `prune_history()` and `SATTRACK_RAW_HISTORY_DAYS` are unchanged. The template change described under choice 3 is
   still to be proposed in a PR and applied by the owner.
4. **Model: option C** (choice 4): a write-once Parquet store outside dbt, plus a small incremental dbt mart for a
   rolling recent window. The mart's name, its window (90 days proposed) and its columns were not ruled on.
5. **Backfill: the yearly zip files, objects in orbit today first** (choice 5). The download is stored untouched, so
   objects that have come down can be added later from that copy. The files have since been seen (two-line element
   text, 2004 to 2025; 13 files still to be fetched whole: "The archive as downloaded" under Evidence); if they turn
   out not to suit (not complete), that comes back to the owner.
6. **Terms: rely on the blanket approval** (choice 6). Backfilled history is published under Space-Track's existing
   blanket approval for basic SSA data, with the citation "USSPACECOM via Space-Track.org" and the conjunction
   caution, **without asking Space-Track first**. The engineer had recommended written confirmation first. The risk
   stays as stated: the user agreement restricts transfer "including the analysis of data", and neither it nor the
   approval mentions historical data. A revisit trigger covers a change of terms or an objection.

**An assumption, not an owner decision.** The gap-fill question was not put to the owner. The design assumes a later
gap-fill from `gp_history` counts as downloading "again" and is not allowed, so gaps in the kept history are
permanent and the chart shows them as gaps.

7. **Stopgap: raise `RawHistoryDays`** (choice 8, point 1), so the oldest raw GP copies do not expire while the store
   is built. The value is to be confirmed when it is applied (400 proposed). It is to be lowered again once the store
   has been seeded from those files. Applied on 12 Dec 2026 with the owner's go: 91 to 400 (see Evidence).
8. **The height chart waits for the backfill** (choices 7 and 8). It does not launch on snapshot data alone.
   Snapshot-keeping (a) is still built first, so no more element sets are lost and the two sources overlap.

9. **Mart: "90 days, full kept columns"** (owner, 13 Dec 2026; choice 4 had left the mart's window and columns open).
   **Superseded 14 Dec 2026** (owner: "Yes, drop the 90 day mart and 2-day table, seems redundant now"): the mart was
   removed; see "Superseded in part (14 Dec 2026)".
   `fct__gp_element_history` holds every kept element set (one row per `GP_ID`, not one per object per day) whose
   epoch is in the last 90 days, with all 18 fields, `_run_id` and `flag_from_gp_history`. The window is the dbt var
   `gp_element_history_days`. Its size is set out under "Part (a) as built": it passes this record's 250 MB trigger.

## Owner's decisions (13 Dec 2026, for the backfill)
Relayed to the backfill build through the main session on 13 Dec 2026.

10. **Backfill grain and key.** Each element set once; TLE text has no `GP_ID`, so the backfill is keyed by
    (`NORAD_CAT_ID`, `EPOCH`) and de-duplicated within the archive; its rows carry `flag_from_gp_history = true` and a
    fixed `_run_id` (`backfill-gp_history-<date>`); where a forward row has the same object and epoch, the forward
    (GP) row wins. As built: "Part (b) as built".
11. **Derived fields: "Compute them, flagged"** (owner, 13 Dec 2026). `PERIOD`, `SEMIMAJOR_AXIS`, `APOAPSIS` and
    `PERIAPSIS` are computed from mean motion and eccentricity with Space-Track's published formulas and checked
    against GP values; the flag is `flag_from_gp_history`. Validation figures: "Part (b) as built".
12. **The archive files.** Use only the 29 separately fetched yearly files; `TLEs.zip` is ignored (all its inner zips
    are damaged). Scope: objects in orbit today first.
13. **Sets without a checksum: the middle option** (owner, 13 Dec 2026, relayed through the main session). Keep the
    archive's padded layout, recognised strictly by its exact shape; where a padded and a checksummed set share
    (`NORAD_CAT_ID`, `EPOCH`) keep the checksummed one regardless of file order; `REV_AT_EPOCH` NULL on padded rows;
    flag them with a new boolean column, `flag_without_checksum`, with a sourced definition; forward rows false; the
    default, with `--reject-padded` as the opt-out. As built: "Lines without a checksum column" under "Part (b) as
    built". Revisit if Space-Track publishes the yearly files with checksums: the run is repeatable from a new copy.
14. **Analyst objects are out of the backfill's scope** (owner, 13 Dec 2026, relayed through the main session).
    Element sets numbered 80000 to 89999 are left out, by one named rule (`ANALYST_OBJECT_RANGE` in
    `orbit_backfill.py`), with `--in-orbit-from` and with `--all-objects`, and counted in the summary as
    `out_of_scope_analyst_object` (`out_of_scope_by_reason`), apart from the rejects. Why: Space-Track's FAQ ("What are
    analyst objects?", https://www.space-track.org/documentation, read 13 Dec 2026) describes them as objects
    "tracked by the U.S. Space Surveillance Network (SSN) with insufficient fidelity for publication in the public
    satellite catalog (SATCAT)"; "The analyst range, which is denoted by a satellite number from 80,000-89,999, is used
    like an analytical sandbox"; "analyst numbers can be constantly reused for different objects". And ("How will I
    know if an object moves from the analyst object range to the SATCAT?"): "USSPACECOM will not typically announce
    movement of objects from the analyst object range to the SATCAT". So an archived analyst number cannot be linked
    to today's object (the 27 Nov 2026 GP landing lists 209 in-orbit objects numbered 80000 to 89999, "TBA - TO BE ASSIGNED"). The
    forward capture (part (a), #160) is unchanged: it keeps whatever GP publishes, analyst objects included. The
    source archive stays untouched in S3 and on the owner's machine, so the backfill can be re-run with another rule.
    Measured on `tle2019` alone (13 Dec 2026): 44,278 valid sets left out as analyst objects, none of them in the
    store; 6,154,331 sets in scope, 6,012,973 rows written (14,017 objects); padded 3,239,389 kept, 114,482 dropped
    for a checked twin; peak memory 654 MB. Revisit if Space-Track publishes a mapping from analyst numbers to
    catalogue numbers.

**Put to the owner (13 Dec 2026, not decided).** (i) Decided: decision 13. (ii) Whether `flag_from_gp_history` is enough to mark computed derived values, or a
separate column is wanted. (iii) The GP landing that defines "in orbit today" for the run that is uploaded.

**Still open.** The design of the app's history file (choice 7: blocks, thinning, format, the route). It remains its
own later decision, with its own measurements and a UX discussion and mock-up for the chart.

## Related
D-003 (elements in the tracking mart), D-008 (CelesTrak only from the pipeline), D-009 to D-012 (datasets, their
envelope and delivery), D-054 and D-062 (the detail file and the page store), D-064 and D-076 (Space-Track's terms;
appending by key), D-069 (the dyno's memory), D-078 (every 6 hours; storage sums; the $1 trigger), D-086 (the
lifecycle mart, PR #149); roadmap 7.3; `docs/app-data-contract.md` (`element_history`).
