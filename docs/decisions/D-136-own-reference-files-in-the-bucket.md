# D-136 SatTrack's own reference files are kept in the bucket, not in the repository

**Status:** Proposed (the owner approved the move and the upload; the files are in the bucket; the merge waits for their yes) · **Date:** 2026-12-29 · **PRs:** #285
**Component:** `pipeline/reference/files.json`, `warehouse/reference/`, `fleet_facts` · **Tier:** full

## Context
"No data is ever committed to the repo" is a written rule. Three files broke it: the fleets' facts (`app/config/fleet_facts.json`,
178 KB, live since 2.45.0), the measured prediction error (`prediction_error.csv`, 60 KB) and the manoeuvre detection's yearly
precision (`manoeuvre_precision_by_year.csv`, 7 KB). D-134 kept the facts in the repository so that each change would be reviewed in a
pull request. That was an exception to the rule, made without asking the owner. They asked about it on 29 Dec 2026 ("S3 should be the
gold standard for any data storage/access") and approved the move ("Yes - move in separate PR and raise any AWS change before
making it"). The exception is closed.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| Files in the bucket, pins in the repository (chosen) | Follows the rule and D-082's pattern; a change is still a reviewed pull request; needs no new permission | A pull request shows a new hash, not the changed words: the author must list the changes in it | Any later hand-kept or measured file is one more pin |
| Files in the bucket, the newest one used | No pull request to change a fact | Nothing is reviewed; a bad upload goes live | Poor |
| Leave them in the repository | Changes show line by line | Breaks the rule | Poor |

## Decision
- **Where.** `warehouse/reference/<dataset>/<version>_<first 12 digits of the SHA-256>.<ext>` in the private bucket. A version is
  uploaded once by the admin and never changed. `pipeline/reference/files.json` holds the pins: dataset, version, SHA-256, what it is.
- **How a run gets them.** `sattrack_state.py pull` fetches the pinned versions while the run's credentials are valid. The `reference`
  step checks each file's hash and form, stores it in the warehouse (`reference_data.source_file`, as D-082) and writes it to
  `DATA_DIR/reference/`, where later steps read it.
- **When one is missing, changed or broken**, the last good copy in the warehouse is used and the run report warns. It never fails the run.
- **The facts reach the site as a dataset**, `fleet_facts`, beside the others. `fleet_profiles` is made from the same run's copy.
  The two tables are not published.
- **The weekly watch** reads the facts from `https://www.sattrackapp.com/data/fleet_facts.json`, so its workflow needs no AWS access. Like
  every dataset the app loads, the file can be downloaded by anyone. It was already public in the repository.
- `manoeuvre_thresholds.csv` (1 KB) stays: it holds settings the owner chose (D-092), which code review should show line by line.

## Evidence
Read from `infra/aws/sattrack-core.yaml`: the pipeline role may already read `warehouse/*`, only the admin and that role may write
there, and the current version of a file under `warehouse/` never expires. The three pinned files pass their checks. The error table's
forward rows still have method 1's hash (D-119).

## Consequences
- **Upload before the merge.** Without the files the first run finds no last good copy: close passes lose their distance ranges, and
  the Fleets pages stay as last published.
- **From the deploy to the first good run** the Fleets pages lack plans, licences, sources and some names. Start a run as soon as the
  pull request is merged. The run and the deploy each take about 14 minutes (28 and 29 Dec 2026), and the app looks for new data every
  five minutes, so the gap should be a few minutes at most. If the run fails, it lasts until one succeeds.
- If the run finishes first, the version still live refuses its data, because it has no contract for `fleet_facts`. It keeps what
  it has until the deploy, minutes later.
- The old copies stay in the repository's history.

## Revisit when
- A fact's review needs its words side by side: add a script that prints the difference between two versions.
- A regulator publishes its rulings in a form a program can read.

## Related
D-082 (the pattern), D-092, D-099, D-106, D-119, D-134.
