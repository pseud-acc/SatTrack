# D-078 The pipeline runs every 6 hours

**Status:** Accepted for the schedule (owner, 5 Dec 2026: "Yes - go for it"); the numbers that follow from it (gate, alarm, limits, GCAT once a day, names kept) are proposed in this PR for the owner's review · **Date:** 2026-12-05 · **PRs:** this PR (`chore/pipeline-every-6-hours`)
**Component:** `infra/aws/sattrack-scheduler.yaml` (the EventBridge rule and its alarm), `infra/state/sattrack_state.py` (the run gate), `.github/scripts/pipeline_report.py` (age limits), `sattrack_ingest.extractors` (GCAT's fetch guard), the Space-Track source's freshness limits · **Tier:** full (AWS, the Space-Track quota and every source's guard), though one stack update reverses it
**Roadmap:** 4.1, the schedule and gate. **Amends:** D-001 (the gate's length). **Answers:** D-076 open point 2 and its revisit trigger, D-064's "fresher than a day" trigger.

> **Open, and the owner's to decide: a running app does not load what a run publishes.** The app reads its data
> once, when a dyno starts. Nothing restarts it after a run. A visitor who wakes a sleeping dyno gets the latest
> run; visitors on a dyno that is already awake get the data it started with, until Heroku's daily restart or a
> deploy. So this change makes the data in S3 at most 6 hours old, and what a visitor sees at most 6 hours old
> *only when the dyno had been asleep*. On a busy day (the day a re-entry is in the news) the dyno stays awake and
> visitors keep the old forecast for up to a day. See "Open point: the app" below. Not fixed here.

## Context
The pipeline ran once a day, at 03:17 UTC, dispatched by an EventBridge rule (the only trigger). The owner wants
fresher element sets for low orbits and fresher re-entry forecasts (Space-Track's TIP messages, D-076): "We're
planning to do more frequent runs anyways for LEO ... it has a dual benefit", and on 5 Dec 2026, asked whether to
move to a run every 6 hours as its own PR: "Yes - go for it".

The schedule is one line. Seven other numbers were set for a daily run and have to move with it, or the change
either does nothing or emails the owner four times a day:

| Number | Where | Daily value | What happens at 6 hours if left |
|---|---|---|---|
| Run gate | `sattrack_state.py pull` | 12 h | three runs in four are skipped |
| "No dispatch" alarm | scheduler template | 26 h | a dead schedule goes unnoticed for a day |
| Positions age limit | `pipeline_report.py` | 30 h | four missed runs before it alerts |
| GP freshness | Space-Track sources yml | 12 h | a missed run is not a warning |
| Boxscore freshness | the same 12 h | 12 h | warns on two good runs in four (it already warned at 13.2 h on 1 Dec) |
| GCAT fetch guard | `extractors.MAX_AGE_MINUTES` | 6 h | exactly the interval: seconds decide whether a run downloads GCAT |
| CelesTrak guard | `config.CELESTRAK_MIN_HOURS` | 20 h | nothing: D-039 chose it for this case |

What the publishers allow, from the records and never from general knowledge:
- **Space-Track** (CLAUDE.md; D-076 quoting its documentation, read 5 Dec 2026): GP at most once an hour; the `tip`
  class at most once an hour; boxscore once a day; requests off :00 and :30.
- **CelesTrak** (D-039, its usage policy of 16 Nov 2026): once per update, stop on a refusal; SatTrack's own rule
  is at most once in 20 hours and nothing for 20 hours after a refusal.
- **GCAT**: no record in this repo of a limit its publisher asks for. The 6-hour guard was SatTrack's own number.
- **pycountry, geonames**: pinned Python packages, read offline. No request is made.

## Options

**How often.** Every 6 hours was the owner's choice. For the record: hourly is Space-Track's limit and leaves no
room for a manual run; every 12 hours halves the gain for the same amount of change.

**Which times.**

| Option | For | Against |
|---|---|---|
| **03:17, 09:17, 15:17, 21:17 UTC** | Keeps the daily run's time, so nothing timed around 03:17 moves (test fixtures, the log history, the owner's habit of a morning email); minute 17 is off :00 and :30 | None found: no other workflow is on a clock (`celestrak-fetch.yml` runs only on demand) |
| 00:17, 06:17, 12:17, 18:17 | Round | Moves the existing run for no gain |
| `rate(6 hours)` | Shorter | The times drift with whenever the stack was last updated; could land on :00 |

**The run gate** (no run within N hours of the last one whose data went live, D-001).

| Option | For | Against |
|---|---|---|
| **3 hours** | Half the interval, as 12 was of 24. A dispatch that arrives an hour late (EventBridge retries for an hour) followed by an on-time one are 4.9 h apart: passes. Still three times Space-Track's hour | A manual run less than 3 h before a scheduled one makes that scheduled run skip (as today, with 12) |
| 5 hours | Stops more accidental second runs | The late-then-on-time case (4.9 h) is skipped: a run lost for being punctual |
| 1 hour | The publisher's own limit | No margin; the extractor's 55-minute guards already hold that line |
| Remove the gate | Simplest | The second layer goes: a duplicate dispatch would run the whole pipeline again |

**GCAT: every run, or once a day.**

| Option | For | Against |
|---|---|---|
| **Once a day (guard 20 h, like CelesTrak's)** | The extra runs are for element sets and forecasts; GCAT feeds the details, which the owner allows to be 14 days old. 11 requests a day to a site run by one person instead of 44. Deterministic: one run a day fetches, three skip | A GCAT correction published during the day shows up to a day later (as today) |
| Every run (guard under 6 h, e.g. 5) | Details at most 6 hours behind GCAT | 44 requests a day and 33 MB a day more raw history, with no stated need. How often GCAT's files change within a day is not measured (the public log shows only the date of its update line, which moved between most daily runs) |
| Leave 6 h | No change | On the boundary: a run starting a second early skips, a second late fetches |

**The rule's and the alarm's names.**

| Option | For | Against |
|---|---|---|
| **Keep the rule `sattrack-daily-dispatch` (and its logical ID); rename only the alarm to `...-8h`** | The rule is modified in place: same metrics, same history, no gap. The alarm's name is what the owner reads in the email, so it should say 8 hours; replacing an alarm loses nothing | A rule called "daily" that runs four times a day (noted in the template, the README and here) |
| Rename both | Names match | CloudFormation replaces the rule; its CloudWatch metrics start again under a new `RuleName`, so both alarms look at an empty metric until the first dispatch |
| Rename neither | Zero replacements | An email titled "...-26h" about an 8-hour window |

## Decision
1. **Schedule:** `cron(17 3,9,15,21 * * ? *)`: 03:17, 09:17, 15:17 and 21:17 UTC. It is the template's default
   *and* has to be passed as a parameter when the stack is updated, because a deployed stack keeps its own value
   (`infra/aws/README.md`, step 8, "Changing the schedule"). **Nothing changes in production until the owner runs
   that update.**
2. **Gate:** `MIN_HOURS_BETWEEN_RUNS = 3.0` in `sattrack_state.py` (still `--min-hours` for one run, `--force` to
   skip it). The report's skip message names the same number.
3. **Alarm:** no successful dispatch in 8 one-hour periods (was 26), named `sattrack-no-successful-dispatch-8h`.
   One missed dispatch raises it about 2 hours after it was due.
4. **Report:** positions older than 8 hours are a problem (was 30). Details stay at the owner's 14 days.
5. **Freshness limits follow what can be fetched:** `gp` 8 hours (was 12, shared); `boxscore` its own 30 hours
   (it is skipped until its copy is 23 hours old); `tip` stays 3 days (D-076); CelesTrak stays 72 hours (D-008);
   GCAT stays 14 days against GCAT's own update time.
6. **GCAT once a day:** `MAX_AGE_MINUTES["raw_jsr"]` = 20 hours (was 6). Boxscore (23 h) and CelesTrak (20 h) are
   unchanged and also land once a day. Each is fetched by whichever run first finds its copy old enough, then by
   the same run every day.
7. **Names:** the rule keeps `sattrack-daily-dispatch`; only the alarm is renamed.
8. **Not changed:** the workflow's steps, its concurrency group, the 55-minute GP and TIP guards, the 10-day TIP
   look-back, CelesTrak's rules, the lifecycle rules, the app.

## Evidence
**Each source at four runs a day** (`pipeline/ingestion/tests/test_run_cadence.py`, which reads the template, the
state script, the report, the extractors and the sources files):

| Source | Guard | At 4 runs a day | Publisher's limit |
|---|---|---|---|
| Space-Track GP | 55 min | 4 queries a day, 6 h apart | 1 an hour |
| Space-Track TIP | 55 min (call log) | 4 a day; a message is offered to 40 runs before it leaves the 10-day look-back | 1 an hour |
| Space-Track boxscore | 23 h | 1 a day | 1 a day |
| Space-Track session | login backoff | at most 5 requests a run (login, GP, boxscore, TIP, logout), 17 a day | under 30 a minute, 300 an hour |
| GCAT | 20 h | 1 download a day (9 files, 2 pages) | none recorded |
| CelesTrak groups | 20 h; 20 h after a refusal | 1 a day; a refusal is not retried by the next three runs | D-039 |
| pycountry, geonames | none | read from the installed packages every run | no request |

The test simulates two weeks of runs, on time and with late dispatches, and counts fetches per day for each
guard; it also pins the cron, the alarm window against the interval, the gate against the interval and against
Space-Track's hour, and each freshness limit against its guard.

**D-076's revisit trigger** ("check the 55-minute rule and the 10-day look-back still fit"): both fit. Runs are
never closer than the 3-hour gate, so the 55-minute rule is not what spaces them; the look-back overlaps 40 runs.

**Measured** (public Actions logs of the scheduled runs, read 5 Dec 2026):
- A run takes 5 to 7 minutes (the five scheduled runs of 1 to 5 Dec 2026). Public repo: Actions minutes are free.
  Four runs a day is under half an hour a day.
- What one run uploads (run 47472382075, 5 Dec 03:17): warehouse 131.1 MB + ops database 17.8 MB; app files
  14.3 MB; report pages 5.1 MB; raw history 20.3 MB, of which GP 6.7 MB, GCAT 11.1 MB, geonames 1.3 MB, CelesTrak
  1.1 MB.
- The live app at 18:18 UTC on 5 Dec showed "Data updated 05/12/2026, 17:04:05": the 17:03 manual run. A deploy
  finished at 17:12 (the merge of #127), which restarted the dyno; that, not the run, is why the app had it.

**Estimated from those sizes and the bucket's lifecycle rules** (superseded versions of `warehouse/`, `app/`,
`reports/` kept 30 days; raw history 91 days; both age-based, so four times the runs is four times the copies):

| Prefix | Daily run | Every 6 hours |
|---|---|---|
| `warehouse/` (30 days of versions) | 4.5 GB | 17.9 GB |
| `app/` | 0.4 GB | 1.7 GB |
| `reports/` | 0.15 GB | 0.6 GB |
| `raw_history/` (91 days) | 1.8 GB | 4.0 GB (7.1 GB if GCAT were fetched every run) |
| **Total** | **about 6.9 GB** | **about 24 GB** |

At S3 Standard's list price for eu-west-1 as the author recalls it (about $0.023 per GB-month; not checked against
a bill or the price page from here) that is roughly $0.16 a month becoming $0.56, plus about 180 uploads a day
(under $0.05 a month). The stack's budget alert defaults to $5 a month. The local `raw_history_prune` stage is
age-based too (90 days) and finds nothing on a fresh runner; S3's lifecycle rule does the pruning.

**Tests:** state script 33 (the gate at 1, 2.9, 3.1, 4.9 and 5.9 hours, forced, `--min-hours 12`, the fallback
key); report (8.5 h positions alert, 7.5 h pass, the skip message); `test_run_cadence.py` (15).

**Not shown:** the stack update itself (the owner applies it; the change set preview in the README is the check),
and a real 6-hourly day. The claim that `aws cloudformation deploy` keeps an existing stack's parameter values is
from the AWS CLI's documented behaviour, not tested from this machine; passing the parameter is right either way.

## Open point: the app
**How new data reaches a visitor today** (read from the code on `main`, 5 Dec 2026):
- `app/core/state.py` builds everything once per gunicorn worker, at start-up, from `app/current.json`. There is
  no reload on `main`.
- `pipeline.yml` has no Heroku step and no Heroku credential. `HEROKU_API_KEY` exists only in the `heroku`
  environment, used by `heroku-deploy.yml` when a merge changes app files.
- So a dyno gets new data only by starting: a deploy, Heroku's daily restart, or an Eco dyno waking after it slept
  (D-069: "the 30 Nov 14:10 run was live by the 17:07 wake"). The dyno type and its sleeping are taken from D-069;
  Heroku was not queried from here, and how many hours a day the dyno is asleep is not measured.

**What that means for this change.** Fresher data reaches the visitors who wake the dyno, which at low traffic is
most visits. It does not reach visitors while the dyno stays awake. D-069's own trigger, "runs become more
frequent than daily", has fired.

| Option | For | Against |
|---|---|---|
| **A. Un-park PR #108 (D-069): each worker notices a new pointer and restarts itself, one at a time** | Built and tested; no new credential; one worker always serves; a bad publish is refused and the last good run kept; about $0.007 a month in S3 reads | Needs rebasing onto a week of merges; each run costs each worker a 20 to 40 second boot, four times a day; the dyno sits at 449 of 512 MB, so boots already peak over the quota (D-069's table) |
| B. Restart the dynos from the workflow after a promoted run | No app code | The Heroku token would be used by the pipeline workflow as well as the deploy (today only `merge.yml` reaches it); a restart stops both workers at once, so the site is down for the boot four times a day and requests in flight are cut; nothing checks the new data before the restart |
| C. Leave it | Nothing to build | The freshness this PR buys is delivered only to visitors who wake the dyno; a forecast page on a busy day shows data up to a day old |

**Recommended: A**, as the next PR. Until then C is what production does, and it is harmless: the top bar's
"Data updated" time is the loaded data's own, so the app never claims more than it has.

**Visitor-facing wording is not changed here**, because it would not be true for every visitor until the app
reloads (and changing app files deploys). To change with option A, or once the owner is content with C:
`app/core/explore_faq.py` ("SatTrack rebuilds its data once a day"; "...element set for each object, updated
daily"), `app/layouts/layout_pages.py` ("...and updates it daily"; "updated daily; the tracker shows how old each
element set is").

## Consequences
- Element sets and TIP messages in S3 are at most 6 hours old (plus a run's 5 minutes); boxscore, GCAT and
  CelesTrak as before.
- The owner gets a failure email for each failed run: up to four a day during a Space-Track outage, where there
  was one.
- **D-037's trigger fires:** a warning that persists now emails four times a day through the "Pipeline warnings"
  issue. The 5 Dec scheduled run had no warnings, and the boxscore false warning is fixed here, so nothing emails
  today. If a warning lasts, D-037's own alternative applies: email only when the set of warnings changes.
- About 17 GB more in S3 (estimate above), mostly superseded warehouse versions.
- The ops database is downloaded and uploaded by every run and grows with every run (17.8 MB after three weeks of
  daily runs); it will grow about four times as fast. Not measured further.
- Manual runs: one within 3 hours before a scheduled time makes that scheduled run skip; `force` overrides.
- Merge before applying: with the old 12-hour gate on `main`, a 6-hourly rule would run once and skip three times.
  Merged but not applied, the daily run carries on unchanged (GCAT may skip one day while its guard settles).

## Revisit when
- The app reloads published data (option A or B): change the visitor-facing wording, and re-read D-069's memory
  table against four boots a day.
- A warning persists for more than a day (four emails a day): D-037's "only when the set changes".
- The owner wants constellation membership or GCAT details fresher than a day: lower `CELESTRAK_MIN_HOURS`
  (D-039's trigger) or the `raw_jsr` guard, to something clear of the 6-hour boundary.
- S3 passes $1 a month, or the ops database 100 MB: shorten the rollback window for `warehouse/` or trim the ops
  history.
- A run regularly takes more than an hour, or dispatches arrive late often enough that the 3-hour gate skips a
  scheduled run.
- Runs move again (hourly for LEO only, a GP-only mode): every number in the table at the top moves with them;
  `test_run_cadence.py` lists them.
- Space-Track changes its limits for `gp`, `tip` or `boxscore`.

## Related
D-001 (the gate), D-008 and D-039 (CelesTrak), D-037 (warnings email), D-064 and D-076 (re-entry forecasts),
D-069 and PR #108 (the app reload, parked), roadmap 4.1.
