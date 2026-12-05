# D-076 Re-entry forecasts: Space-Track TIP messages appended by ID, one fact row per message, a dataset of every message of recently forecast objects

**Status:** Accepted (owner, 5 Dec 2026: source and view; the data model below follows D-064) · **Date:** 2026-12-05 · **PRs:** this PR (`feature/reentry-predictions`)
**Component:** pipeline: `sattrack_ingest.extractors` (the `tip` query), `raw_writer.append_records`, `raw_spacetrack.tip`, `stg__spacetrack__tip`, `int__spacetrack__reentry_prediction`, `fct__reentry_prediction`, the export and the dataset `reentry_predictions` with its contract · **Tier:** full (a new raw table that is never rebuilt, a new mart and a dataset the app's forecast pages will be built on)
**Roadmap:** 7.5, the data half. **Builds on:** D-064 (decisions 5 to 7: TIP's terms, daily fetch, appended raw rows, a one-row-per-message fact in the tracking unit), D-010 (datasets), D-040 (raw tables in the warehouse).

## Context
D-064 recorded how re-entry forecasts would be taken from Space-Track and left the build for roadmap 7.5. On 5 Dec
2026 the owner chose the source ("option A": TIP messages only, one query per run) and, on a mock-up and a clickable
prototype, where and how the app will show them (below). This record is the data those views need. Nothing can be
fetched from a laptop (no Space-Track calls outside the scheduled run), so the build is made against Space-Track's
own published example of the class and proves itself in the first scheduled run after the merge.

What Space-Track publishes about the class, read on 5 Dec 2026:
- The example, https://www.space-track.org/documents/TIP%20message%20example.pdf: 14 fields with a line on each,
  and eight messages for object 40589 over three days. `WINDOW` is "Uncertainty in predicted reentry time in
  minutes" and runs 2880, 2880, 1440, 960, 540, 300, 120, 1; `NEXT_REPORT` is "Time of next report in hours"; the
  last message was generated 80 minutes after its own predicted time, with a window of 1 minute.
- The modeldef (https://www.space-track.org/basicspacedata/modeldef/class/tip/format/html): the same 14 fields and
  their types; no key is marked.
- The documentation (https://www.space-track.org/documentation): the `tip` class may be asked at most once an hour;
  "In the TIP class, LAT / LON values show the location above which an object is predicted to arrive at 10km
  altitude during its descent, not the predicted Earth impact location"; the predicted time is written
  "+/- XX Hours".

## Options
| Question | Options | Chosen |
|---|---|---|
| Source | A. TIP messages only; B. also the 60-day decay forecast, weekly | **A** (owner, 5 Dec 2026: "Source - option A") |
| What one query asks for | messages since the last successful run; a fixed look-back, new IDs kept | **A fixed look-back of 10 days, appended by `ID`**: a missed or failed run loses nothing, there is no "last run" state to keep right, and the request is the same every run |
| Message key | `ID`; (`NORAD_CAT_ID`, `MSG_EPOCH`) | **`ID`** ("Unique ID assigned by JSpOC mission system"); a message without one is not landed |
| A message Space-Track later changes | update the landed row; keep the first copy | **Keep the first copy** (D-064, decision 7: insert by key, never replace) |
| A TIP failure in the shared session | fail the Space-Track stage; a warning | **A warning**: GP and boxscore are fetched first and kept; the stage reports "TIP forecasts not updated ... kept the messages already landed" |
| Unit | the tracking unit (D-064); a third unit of its own | **Tracking**, as decided. To keep a surprising message from holding the tracker's positions, the mart's value checks (direction, ranges, flags) are warnings; only the key checks and the contract are errors, and the models guarantee those |
| Dataset shape | one record per object, messages nested; one record per message | **One per message**, keyed by `tip_message_id`, with `flag_latest_message`: self-describing records under the marts' names (D-010) |
| Which messages are published | the latest per object; every message of objects forecast recently | **Every message of each object whose latest message is from the 10 days before the newest element-set download**: the app shows how a forecast narrowed |
| A day without forecasts | no file (dataset skipped); a file with no records | **A file with no records**, so the app can say there are none |
| Longitude | convert to ±180; keep Space-Track's value | **Keep it** (the example holds 215.5 and 209.6); see the open point |

## Decision
- **Ingest.** In the Space-Track session, after GP and boxscore: one request,
  `/basicspacedata/query/class/tip/INSERT_EPOCH/%3Enow-10/format/json`, with no retry. Messages whose `ID` is not
  in `raw_spacetrack.tip` are appended (all VARCHAR, the raw metadata columns); landed rows are never changed or
  removed; a field Space-Track adds gets its own column. The table is created empty, with the 14 documented columns,
  before anything is asked, so the tracking models can always read it. At most one query in 55 minutes, judged from
  `audit.ingestion_call` (the table itself only changes when a message arrives); if the log cannot be read, no query.
  A raw-history Parquet copy is written only on a run that added messages.
- **Models.** `stg__spacetrack__tip` (rename and `try_cast`, so a value in an unexpected form becomes null and is
  reported, never a failed build) → `int__spacetrack__reentry_prediction` (messages with an ID and an object;
  `flag_high_interest` from Y/N; `flag_latest_message` = 1 for each object's latest `message_epoch`, then highest ID)
  → `fct__reentry_prediction` in `marts_tracking`, contracted. Column definitions quote Space-Track's example
  (`pipeline/docs/column_definitions/spacetrack__tip.md`, Batch 16; the two flags in Batch 17).
- **Dataset.** `reentry_predictions`, schema 1, key `tip_message_id`, optional: every message of each object whose
  latest message is from the 10 days before the newest GP download, with Space-Track's `object_name` and
  `object_type` while the object is still in the element sets (null afterwards). Attribution "Re-entry forecasts:
  USSPACECOM via Space-Track.org (TIP messages)"; `caution` is Space-Track's 10 km sentence, verbatim.
- **Not in this PR.** No app page reads the dataset yet. No workflow, AWS or Heroku change: the fetch rides the
  existing scheduled run.

**The app views decided on the prototype (owner, 5 Dec 2026), for the next PR** (their own record then):
Explore → Re-entries opens an overview split into "Coming down soon" and "History" ("Technically this is still an
explore functionality. Also it keeps the top bar lean for phones"); a re-entry mode on the tracker plus a map on the
page ("A + C looks good"); forecasts past their window stay, marked as awaiting confirmation ("Keep them"); the map
is always shown, with the latitude band and the orbit path ("I still think it's worth showing the map even for longer
time periods ... We can show orbit path as well"), the path quieter than the band while the window is wide; a line
on the satellite details ("worth it"). Prototype: https://claude.ai/artifact/U1LA6yccQRgzZPKs3siaQo.

## Evidence
- Space-Track's pages above, read 5 Dec 2026; the example is the test fixture
  (`pipeline/ingestion/tests/fixtures/spacetrack/`), typed out with no value changed.
- `test_spacetrack_tip.py` (18 tests, a fake session, no network): append by ID, landed rows unchanged, new field,
  each kind of TIP failure a warning with GP kept, the table present after a failure or a blocked login, one query
  per interval in three time zones, no query when the log is unreadable.
- A local build on a copy of the warehouse with the eight example messages: the three models, 25 data tests and the
  unit test pass; dbt-bouncer 3,511 checks pass.
- `test_export_app_csvs.py`: scope, names, nulls, the empty file, the missing mart and a contract breach each
  leaving only this dataset out.
- **Not yet shown:** a real response. The live API's value formats and the number of messages a day are unknown
  until the first scheduled run.

## Consequences
- `raw_spacetrack.tip` is the only raw table that is not rebuilt from its source each run: it lives in the warehouse
  file the state script carries between runs. Losing the warehouse loses the messages older than 10 days.
- One more Space-Track request a run (a few kilobytes), inside the session that already exists.
- The tracking unit gains three models. Their error-level checks cannot fail on a message's content.
- The source's freshness limit is 3 days (it only moves when a message arrives); it warns, never blocks.

## Open points
1. **Which way `LON` is measured** is not on Space-Track's public pages. The app needs it to draw the point. To be
   settled from the first real messages (the point must lie on the object's own ground track, which the element
   sets give) or from the logged-in documentation, before the app PR draws anything; never guessed.
2. **Freshness.** Daily for now (D-064). The owner plans more frequent full runs, which also serve LEO element sets
   ("We're planning to do more frequent runs anyways for LEO ... it has a dual benefit"); every 6 hours is inside
   Space-Track's limits. A workflow change of its own, with the owner's go-ahead.
3. **Names after an object comes down** are null in the dataset once it leaves the element sets; GCAT's name could
   be added from the enrichment marts if the "Just came down" view needs it.

## Revisit when
- The first scheduled run shows values the staging casts do not read (the staging `not_null` warnings fire), or far
  more messages than expected (the dataset passes a few hundred kilobytes).
- Space-Track changes the `tip` limits, fields or its redistribution text.
- The run moves to every 6 hours: check the 55-minute rule and the 10-day look-back still fit.
  (Fired 5 Dec 2026: checked in [D-078](D-078-pipeline-every-6-hours.md); both fit.)
- The 60-day decay forecast is wanted (option B): a second class with its own weekly limit.

## Related
D-064 (re-entry data, the terms for TIP), D-075 (the Re-entries view), D-010 (datasets), roadmap 7.5.
