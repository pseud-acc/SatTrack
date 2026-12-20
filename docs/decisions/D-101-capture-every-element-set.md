# D-101 Capture every element set: an hourly GP capture beside the 6-hourly run, and raw history back to 91 days

**Status:** Accepted for option (a) and `RawHistoryDays` = 91 (owner, 17 Dec 2026); (b) is to be revisited after
the per-pass error measurement (the test bench). **Not implemented or deployed:** the workflow, the EventBridge rule
and the stack parameter come in a separate implementation PR, and each AWS step needs the owner's go · **Date:** 2026-12-17 · **PRs:** #188
**Component:** the GP fetch (`sattrack_ingest.extractors`, its 55-minute guard), the orbit history capture (D-087),
the scheduler stack (`infra/aws/sattrack-scheduler.yaml`), `pipeline.yml`, the `raw-history-retention` rule
(`RawHistoryDays`, `infra/aws/sattrack-core.yaml`) · **Tier:** full (the Space-Track quota, a new scheduled job and an
AWS lifecycle rule; element sets not captured are only recoverable from Space-Track's yearly file)
**Roadmap:** 7.3 (orbit history), 7.20 (manoeuvre detection), 7.6 (close passes). **Answers:** D-087's revisit trigger
"lower `RawHistoryDays` again once the store is seeded" (the seed was uploaded 16 Dec 2026).

The number is D-101 because D-097 to D-100 are taken by open PRs (#185, #186, the per-pass error PR, #187). Renumber at
merge if needed.

## Context
GP returns only the newest element set per object (D-087). A set that Space-Track replaces between two of SatTrack's
fetches is never seen by the pipeline. The orbit history store keeps every set the runs see (`GP_ID` once, D-087)
and gets the rest only once a year, from Space-Track's yearly file (D-087 part (b), D-096 for 2026).

The density analysis of 16 Dec 2026 (`orbit_history/_reports/analysis-satchecker-density-16nov-13dec-2026-12-16.json`,
local) was read as "our 6-hourly capture misses about 40% of sets" (1.37 against SatChecker's 2.26 sets per
object-day). **That figure was measured on a window that was mostly a daily schedule**, not 6-hourly (Evidence,
"What the 1.37 figure measured"). This record measures again against Space-Track's own complete archive.

What the publisher allows (quoted in D-087 and D-078, from https://www.space-track.org/documentation): GP "1 / hour";
"Limit API queries to less than 30 requests per 1 minute(s) and 300 requests per 1 hour(s)"; requests off :00 and
:30; `gp_history` "1 / lifetime" ("Once you download an object's history, you need to store it on your own"). The
login backoff stays (CLAUDE.md).

## Options

| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **(a) Hourly GP-only capture job, full pipeline still 6-hourly (recommended)** | Keeps 88 to 96% of all published sets instead of about 78% (Evidence); a small job (log in, one GP query, log out; write the new sets to the store and the raw copy); the 6-hourly run, its dbt build and the app's data are unchanged; failure only loses that hour's sets | A second scheduled job, a second EventBridge rule, and a GP guard both jobs must share; no fresher close passes or positions unless the screen also moves | Orbit history (more complete), manoeuvre detection (more sets, so steps are found nearer when they happened); close passes unchanged |
| (b) The full pipeline every hour | One job; positions, re-entry forecasts and the close-pass screen up to 5 hours fresher | 24 full runs a day (about 15 min each with #186's screen): about 6 hours of runner time a day; 6 times the warehouse versions, raw copies, reports and uploads; the 3-hour gate and the alarm move again (D-078); GCAT, boxscore and CelesTrak guards still hold them to once a day | Freshest close passes; heaviest on every cost |
| (c) `gp_history` deltas (ask Space-Track for the sets published since the last fetch) | Would return every set, not only the newest | Against "1 / lifetime" and "do not download it again": rejected | – |
| (c′) No change; top up completeness once a year from the yearly file | Nothing to build; the yearly file has every set | Up to a year late; manoeuvre detection and the height chart run on the thinner series until then | Already planned for 2026 (D-096): keeps doing that every year |

(c′) stays in every case: the yearly file is the completeness backstop. The choice is how complete the series is
*before* the yearly file arrives, which is what the recent views (the last 7 to 30 days of orbit changes) run on.

**Why (a) and not (c′) alone.** The gain is moderate (about 78% to 88–96% of sets) and costs one small job and about
$0.30 a month; the recent views cannot wait for the yearly file. **Why (a) and not (b).** (b) would also make close
passes about 2.5 h fresher on average (11%), for about six times the runner time and every other cost; whether 2.5 h
is worth it is for the per-pass error measurement (the test bench) to say, not this record.

## Decision
1. **Option (a).** A capture job runs at minute 17 of every hour except the pipeline's own hours (03, 09, 15, 21 UTC),
   20 times a day. It logs in, runs the same GP query (`extractors.GP_QUERY`), logs out, and appends the sets whose
   `GP_ID` it has not kept to `orbit_history/spacetrack_gp/` with the capture's schema and `_run_id`, plus the raw
   landing copy to `raw_history/raw_spacetrack/gp/` (the ingestion standard: land raw first).
2. **One GP guard for both jobs.** The 55-minute guard moves from "age of the last landed copy in this runner's
   warehouse" to the state the two jobs share (the run log in S3), so the pipeline's fetch and the capture's can
   never fall in the same hour.
3. **Fail closed.** A failed capture writes nothing and changes nothing; the next hour's run fetches again. It never
   retries within the hour. Its failures go into the pipeline report; three failed hours in a row raise the report's
   warning. It holds no unit of the 6-hourly build.
4. **`RawHistoryDays` back to 91** (separate section below). The local `SATTRACK_RAW_HISTORY_DAYS` stays 90.
5. **Not changed:** the 6-hourly run and its schedule, the 3-hour gate, the close-pass screen (it still runs in the
   6-hourly run on that run's fetch), GCAT, boxscore, CelesTrak and TIP fetches, the app.
6. **Nothing is built in this PR.** The job, the EventBridge rule, the workflow and the template change come in the
   implementation PR below, and the AWS steps need the owner's go.

## Implementation PR (to come; not this PR)
A pipeline and infra PR (`chore/gp-hourly-capture`), no visitor-visible change, so a Maintenance line
and no version:
1. **Capture entry point:** `run_pipeline.py --capture-only` (or a small `scripts/capture_gp.py`). It runs login → GP
   query (`extractors.GP_QUERY`) → logout, the raw landing (`raw_writer`, so the raw copy goes to `raw_history/`), and
   the D-087 capture append to `orbit_history/spacetrack_gp/` with its `GP_ID` list. No dbt, no export, no app files.
2. **Shared GP guard:** the 55-minute rule reads and writes the last GP fetch time in the S3 state (the run log), read
   by both the 6-hourly run and the capture job; a fetch is refused if the last one is under 55 minutes old.
3. **Workflow:** `.github/workflows/gp-capture.yml`, `workflow_dispatch` only, the same OIDC role and `production`
   environment as `pipeline.yml`, its own concurrency group, `timeout-minutes: 10`, pinned actions. It joins
   `pipeline.yml`'s concurrency group so the two never run at once.
4. **Report and alarm:** the capture's result goes in the run log; the pipeline report warns after three failed
   captures in a row.
5. **Template changes (proposed in that PR, applied by the owner):**
   - `infra/aws/sattrack-scheduler.yaml`: a second `AWS::Events::Rule`, `sattrack-gp-capture-dispatch`, parameter
     `CaptureScheduleExpression` default `cron(17 0-2,4-8,10-14,16-20,22-23 * * ? *)` (20 a day, never the run's
     hours, minute 17), targeting the same API destination with `gp-capture.yml`; a "no successful capture" alarm
     over 4 hours.
   - `infra/aws/sattrack-core.yaml`: `RawHistoryDays` default 91 (description updated).
6. **Tests:**
   - The schedule test (`test_run_cadence.py`) proves the two crons never share an hour, at most one GP query an
     hour over two simulated weeks with late dispatches, and under 300 requests an hour.
   - The guard refuses a second GP fetch within 55 minutes across both jobs.
   - A failed capture writes nothing.
   - The state script's raw-history upload is unchanged.

**AWS steps the owner would approve and run** (after the implementation PR merges; the SSO session first:
`aws sso login --profile admin`):
1. **Core stack, raw history to 91 days.** Review a change set first, then apply it:
   ```bash
   aws cloudformation deploy --profile admin --region eu-west-1 --stack-name sattrack-core \
     --template-file infra/aws/sattrack-core.yaml --capabilities CAPABILITY_NAMED_IAM \
     --parameter-overrides RawHistoryDays=91 --no-execute-changeset
   aws cloudformation describe-change-set --profile admin --region eu-west-1 --stack-name sattrack-core \
     --change-set-name <name from the output>     # expect only the raw-history-retention rule to change
   aws cloudformation execute-change-set --profile admin --region eu-west-1 --stack-name sattrack-core \
     --change-set-name <name>
   ```
   Unnamed parameters keep their deployed values. S3 then expires `raw_history/` objects older than 91 days (copies
   from 16 Nov 2026 are about 31 days old, so nothing is removed until mid-February 2027; the seed is already in the
   store).
2. **Scheduler stack, the capture rule.** The deployed stack keeps its own `ScheduleExpression`, so pass both:
   ```bash
   aws cloudformation deploy --profile admin --region eu-west-1 --stack-name sattrack-scheduler \
     --template-file infra/aws/sattrack-scheduler.yaml --capabilities CAPABILITY_NAMED_IAM \
     --parameter-overrides "ScheduleExpression=cron(17 3,9,15,21 * * ? *)" \
       "CaptureScheduleExpression=cron(17 0-2,4-8,10-14,16-20,22-23 * * ? *)" --no-execute-changeset
   ```
   Review the change set (expect one new rule, its target and one alarm; the existing rule unchanged), then execute it.
   Expect one "no successful capture" alarm email until the first capture succeeds.
3. **Check:** after a day, `gh run list --workflow gp-capture.yml` shows about 20 runs, and the report shows no
   guard refusals.

## Evidence
All measured 17 Dec 2026, read-only, on the local copy of the store
(`%LOCALAPPDATA%/sattrack-backfill/orbit_history/`), DuckDB with one thread. Script:
`measure.py` (kept outside the repo; method below so it can be rerun).

**Method.**
- **Truth:** Space-Track's 2025 `gp_history` archive in the store (every published set), October 2025, the objects
  with NORAD number divisible by 10 (a deterministic 1-in-10 sample): 176,943 sets.
- **Publication time.** The archive has no `CREATION_DATE`. SatTrack's own captured rows do (1,081,583 rows, 7 Nov
  to 13 Dec 2026). The median lag from `EPOCH` to `CREATION_DATE` is 7.5 h in LEO (perigee under 2,000 km), 5.9 h for
  periods 1,300 to 1,600 min, 9.6 h for the rest. Two models, to bracket it: (i) every set published at its regime's
  median lag; (ii) each set's lag drawn from its regime's measured distribution (99 quantiles) by a fixed hash.
- **A poller keeps a set** if a poll falls between the set's publication and the next set's publication for the same
  object. Polls at 03:17, 09:17, 15:17, 21:17 UTC (today) or at :17 every hour.
- **Staleness at screen time:** at every screen time from 5 to 25 Oct, the age of the newest published set
  (screen time minus `EPOCH`) for each object, over the last 10 days.

**Share of all published sets kept** (October 2025, 1-in-10 objects):

| Regime | Sets | 6-hourly, median lag | 6-hourly, sampled lag | Hourly, median lag | Hourly, sampled lag |
|---|---|---|---|---|---|
| All | 176,943 | 77.6% | 78.8% | 87.9% | 96.0% |
| LEO | 163,296 | 77.9% | 78.7% | 88.3% | 96.0% |
| Periods 1,300–1,600 min | 10,399 | 74.4% | 77.9% | 85.0% | 95.3% |
| Other | 3,248 | 74.1% | 84.5% | 76.8% | 97.3% |

By object type (median lag): LEO payloads 77.6% → 89.6%, LEO debris 78.6% → 85.7%, LEO rocket bodies 77.4% → 87.6%.
The archive holds **2.5 sets per object-day** (2,694 objects, 70,852 object-days). So today's 6-hourly capture keeps
about 1.9 to 2.0 of them; hourly about 2.2 to 2.4. The two lag models bracket the truth: with a fixed lag, two sets
published close together cannot both be caught even hourly; with a varied lag they spread out.

**Age of the newest set at screen time** (hours since epoch):

At any moment, the newest published set is on average **22.4 h** past its epoch (median 14.9 h, 90th percentile 40.1
h; LEO 21.5 h). How often SatTrack fetches does not change that: averaged over the day it is the same for a 6-hourly
and an hourly fetch (measured: 22.4 h both ways, sampled lag). What changes is how long a screen's result is used
before the next one replaces it: on average 3 h for a 6-hourly screen, 0.5 h for an hourly one. So an hourly screen
would make the sets behind the close passes on screen about **2.5 h fresher on average**, about 25 h past epoch
becoming about 23 h (11%). Under (a) the screen stays 6-hourly, so close passes gain nothing.

**What the 1.37 figure measured.** Runs per day in the store, from `_run_id`: one a day (two on manual-run days) from
16 Nov to 9 Dec 2026, four a day from 10 Dec (the scheduler update, D-078). The density analysis behind 1.37 covered
16 Nov to 13 Dec, so it measured mostly the daily schedule. Its comparison, SatChecker (2.26), is not complete
either: D-096 notes SatChecker polls about every 8 hours, and 4,392 of the store's epochs were not in SatChecker. New
sets kept per day since 10 Dec: 72,206 (11 Dec) and 82,361 (12 Dec), about 2.2 to 2.5 a day for each of about 32,600 objects. That is close to the
2025 archive's 2.5 and above the simulation's 1.9 to 2.0, so the true loss today may be smaller than simulated (the
catalogue and its publication pattern in December 2026 differ from October 2025; not measured further). Either way,
**the "misses about 40%" figure does not describe the 6-hourly schedule**: the simulated loss is about 21 to 22%.

**Request budget under (a)** (from the limits above):

| | Today (6-hourly) | (a) | (b) |
|---|---|---|---|
| GP queries a day | 4 | 24 (4 + 20) | 24 |
| Space-Track requests a day | about 17 (D-078) | about 77 (17 + 20 × 3) | about 120 |
| Most in any hour | 5 | 5 | 5 |
| Limit | GP 1 an hour; under 300 an hour, under 30 a minute | met | met |

**Runner time** (GitHub Actions; minutes from the public logs D-078 read, plus D-098's estimate for the screen): today
about 4 × 10 to 15 min = 40 to 60 min a day. (a) adds about 20 × 2 min = about 40 min a day (log in, one query of about
6.7 MB, a Parquet write and two uploads; an estimate, not measured). (b) is about 24 × 15 min = 6 hours a day. The
repo is public; GitHub's pricing for standard runners on public repos was not checked here.

**S3 volume** (estimates from D-078's and D-087's measured sizes: a raw GP copy is 6.7 MB; the store is about
61 bytes a set):

| | Today | (a) | (b) |
|---|---|---|---|
| Store growth a year | about 2.1 GB (D-087) | about 2.4 to 2.6 GB (more sets kept) | the same as (a) |
| `raw_history/` at 91 days | about 4.0 GB (D-078) | about 16 GB (24 GP copies a day; other sources unchanged) | about 16 GB, plus 6 × the other raw tables |
| `warehouse/`, `app/`, `reports/` versions | about 20 GB (D-078) | unchanged | about 6 × |

At the S3 price D-078 used (about $0.023 per GB-month, "as the author recalls it", not checked against a bill), (a)
adds roughly $0.30 a month.

## RawHistoryDays: measure, then propose
**What reads `raw_history/` now.** Nothing in the pipeline: the pipeline role can write the prefix but cannot read
it (`sattrack-core.yaml`), and the runner starts empty, so `prune_history()` finds nothing (D-078). The only readers
are hand-run tools on an admin machine: the seed (`orbit_seed.py`, used once, uploaded 16 Dec 2026) and
`orbit_backfill.py --in-orbit-from`, which can take a raw GP copy *or* a warehouse file to set its scope. Since #181
there is no mart built from raw history either. Its remaining job is a **safety net**: if the store upload is refused
or skipped, the raw copies still hold those sets (D-087: "`raw_history/` (400 days) still holds them for the seed").

**Cost.** Storage only; S3's lifecycle rule does the pruning, so the window costs no run time.

| Window | Today (4 runs a day) | With (a) (24 GP copies a day) |
|---|---|---|
| 30 days | about 1.3 GB | about 5 GB |
| **91 days** | **about 4.0 GB** (D-078) | **about 16 GB** |
| 400 days (now) | about 17.6 GB | about 70 GB |

These scale D-078's measured 91-day figure by days (and by GP copies for (a)); not measured in S3: the admin SSO
session had expired on 17 Dec, so the bucket was not listed.

**Proposal: 91 days**, as before the stopgap: D-087 decision 3 already said `raw_history` "stays at 91 days" and the
trigger to lower it has fired. 91 days gives about three months to notice and repair a failed store upload (the report
warns on the first one) and matches the local 90-day prune. 30 days would save little (about $0.25 a month under (a))
and shortens the safety net to a month.

## Consequences
- The store keeps 88 to 96% of sets instead of about 78% between yearly files. That matters for the recent views (Events › Orbit changes shows the last 7 days to 30 days), which the yearly file cannot help: a manoeuvre's "when" window is the gap between the last set before it and the first after, and more sets narrow it.
- A second scheduled job to watch: the report gains a line for it; the "no dispatch" alarm covers both rules.
- The GP guard becomes shared state; a test must prove the two jobs can never fetch GP in the same hour.
- Close passes and positions do not get fresher under (a). If that becomes the goal, revisit (b) or move only the
  screen to the capture job.

## Revisit when
- The per-pass error measurement (the test bench) shows that a fresher set at screen time shrinks the close-pass
  error bar enough to matter: then compare (b), or running the screen in the capture job.
- Space-Track changes the GP limit or the query's behaviour.
- The capture job fails three days in a row, or its runner time passes 60 min a day.
- Space-Track's yearly files stop arriving: the store would depend on capture alone.
- The bucket bill passes the stack's $5 budget alert.

## Related
D-078 (schedule, gate, guards), D-087 (orbit history store; `RawHistoryDays` stopgap), D-091 (SupGP: the same
landing pattern), D-092 (manoeuvre thresholds, #170), D-096 (2026 fill; yearly file precedence), D-098 (close-pass
screen in the run, #186).
