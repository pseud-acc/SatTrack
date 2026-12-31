# CLAUDE.md

Guidance for Claude Code (and anyone else) working in this repo. Keep it short; the READMEs hold the detail.

## What this is

SatTrack (`pseud-acc/SatTrack`, live at https://www.sattrackapp.com) is a free, open-source satellite tracker.
**One repo** holds the app, the pipeline and the infrastructure. Never split it or propose a second repo.

| Path | What | Docs |
|---|---|---|
| `app/`, `run_app.py`, `run_app_dev.py`, `assets/`, `static/`, root `pyproject.toml` + `uv.lock` | Dash + Plotly web app on Heroku (`sattrackapp`, 2 gunicorn workers, 512 MB) | `app/README.md` |
| `pipeline/` | Space-Track GP + GCAT ingestion → dbt on DuckDB → app CSVs. Separate uv project | `pipeline/README.md`, `pipeline/transform/README.md` |
| `infra/` | AWS CloudFormation (`sattrack-core`, `sattrack-scheduler`) and the S3 state helper `infra/state/sattrack_state.py` | `infra/aws/README.md` |
| `.github/` | PR checks, deploy on merge, scheduled pipeline run, docs site | comments at the top of each workflow |
| `tests/app_data/` | 341-row sample of the app CSVs, used locally and in CI | `tests/app_data/README.md` |
| `docs/ROADMAP.md` | The feature roadmap, phases 0–7. Work through it in order unless told otherwise | |
| `docs/DECISIONS.md` | Architecture decisions and why they were made | |
| `docs/architecture.md` | How the pipeline, AWS, GitHub, Heroku and the data publishers connect (diagram) | |

Data flow: EventBridge (every 6 hours, D-078) → GitHub Actions `pipeline.yml` (OIDC role, Space-Track login from Secrets Manager)
→ `pipeline/run_pipeline.py` → private S3 bucket (`app/` CSVs, warehouse, manifest, logs) → the app reads `app/`
at start-up with a read-only key. No data is ever committed to the repo
(an exception needs the owner's yes first). Our own reference files are in the bucket too, pinned in
`pipeline/reference/files.json` (D-136, docs/DATA_HYGIENE.md).

## Commands

App (repo root):

```bash
uv sync                                                        # app + dev tools
SATTRACK_APP_DATA_DIR=tests/app_data uv run python run_app_dev.py   # local, hot reload, sample data
uv lock --check                                                # pyproject.toml and uv.lock in step
uv run pytest tests/app -q                                     # unit + integration (sample data, frozen clock)
uv run --group e2e playwright install chromium                 # once
uv run --group e2e pytest tests/e2e -q                         # browser journeys (offline, headless Chromium)
```

The repo lives in Dropbox, which locks files while uv rewrites them. Keep virtual environments outside it, e.g.
`export UV_PROJECT_ENVIRONMENT="$LOCALAPPDATA/sattrack-venvs/app" UV_LINK_MODE=copy`.

Pipeline (`pipeline/`):

```bash
uv sync                                                        # `pipeline` group: dbt, DuckDB, ingestion
UV_PROJECT_ENVIRONMENT=.venv-bouncer uv sync --only-group bouncer
.venv-bouncer/Scripts/python -m pytest ingestion/tests -q -p no:cacheprovider     # bin/ on Linux
cd transform && ../.venv-bouncer/Scripts/python -m pytest bouncer/tests -q -p no:cacheprovider
.venv-bouncer/Scripts/python -m pytest ../infra/state/tests -q -p no:cacheprovider    # state script (fake S3)
cd transform && uv run dbt parse --profiles-dir . && ../.venv-bouncer/Scripts/dbt-bouncer --config-file bouncer/dbt-bouncer.yml
SATTRACK_DATA_DIR=/path/outside/repo uv run python run_pipeline.py   # a real run: calls Space-Track (see quota)
```

`.github/workflows/pipeline-checks.yml` and `app-build.yml` are the reference for what CI runs.

## Working rules

**Git and review**
- Branch names per `CHANGELOG.md`: `feature/`, `fix/`, `refactor/`, `chore/`, `docs/`, `test/`, `major/`.
  One roadmap task per PR, small enough for a week of the owner's time (10 to 15 hours) including review.
- `main` is protected: merge only through a PR with the required checks green ("app / Heroku build",
  "pipeline / tests + dbt checks"). No manual Heroku test apps; the CI build is Heroku-identical.
- No outside contributor's PR is merged until the CLA check passes (`CLA.md`, `cla.yml`, D-036). The code is
  AGPL-3.0-only; update `THIRD_PARTY_NOTICES.md` in any PR that adds, removes or upgrades a vendored component.
- Merging app files to `main` deploys to Heroku automatically (`merge.yml`). Pipeline-, infra-, test-, CI- and
  docs-only merges don't.
- Versions (D-089, rule in `CHANGELOG.md` "How versions work"): a PR that changes what visitors see or use sets its
  own version, because merging is releasing. `feature/` takes the next minor number, `fix/` the next patch, `major/`
  the next major, counted from `main`: set it in `pyproject.toml`, run `uv lock`, and put the entries under a new
  `## [x.y.z] - YYYY-MM-DD` heading at the top of `CHANGELOG.md`, dated the day it merges. There is no `[Unreleased]`
  section. `docs/`, `test/`, `chore/`, `refactor/` and pipeline-, infra- or CI-only PRs that visitors won't notice
  set no version: they add one line, `- YYYY-MM-DD: what (#PR)`, at the top of the `## Maintenance` list at the end
  of `CHANGELOG.md`. A pipeline change visitors will notice is a `feature/` or `fix/` with a version. The PR check
  "version / version + changelog" (`.github/scripts/version_check.py`) and `tests/app/test_version.py` enforce the
  version rules and the list's format (not that a line was added). If another PR merges first with the same number,
  update the branch and take the next one.
- Commit only verified work. When an assumption turns out wrong, stop and write up options in the PR rather
  than working around it.
- Record every architecture decision in `docs/DECISIONS.md` (context, decision, why, rejected options,
  consequences, evidence) in the PR that makes it. Never rewrite an accepted entry; supersede it with a new one.
- Each decision also gets `docs/decisions/D-NNN-<slug>.md` with the full trade-off analysis (options against planned
  features, evidence, revisit triggers); template in `docs/decisions/README.md`. **Before scoping or building a
  feature, read the records for the components it touches** and raise any "Revisit when" trigger that fires.

**Design and UX**
- Read `docs/UX_RULES.md` before drawing a mock or building any page, and run its checklist before the owner sees
  anything. Brief every UI subagent with it. When the owner flags a new design issue, add it there as a rule.

**New data sources**
- A feature that uses a new source follows `docs/DATA_HYGIENE.md`: list every pull, then put it in the pipeline, watch
  it, or mark it fixed history. The table goes in the PR.

**Dependencies**
- uv only. App: root `pyproject.toml`; pipeline: `pipeline/pyproject.toml`. Commit `uv.lock` with its
  `pyproject.toml`. Heroku installs `uv sync --locked --no-default-groups`, so test-only packages go in `dev`.
- App majors (dash, numpy, pandas, plotly, ...) are planned upgrades, not routine Dependabot merges.

**Security and data**
- Never print, log or commit credentials. No credentials in code, the public Actions log or test fixtures.
- Space-Track: GP at most once an hour. Never add loops or retries that could exceed it; keep the login backoff.
- `infra/` and `.github/workflows/`: propose changes in the PR description. Don't deploy or change AWS
  resources, GitHub settings or Heroku config without the owner's explicit go-ahead.
- Actions are pinned to full commit SHAs from the repo's allow-list; workflows use `pull_request`, never
  `pull_request_target`. One named exception (D-036, pending the owner's go-ahead): `cla.yml` (CLA Assistant Lite)
  runs on `pull_request_target` to comment on fork PRs and record signatures; it must never check out or run PR code.
- Public outputs carrying Space-Track fields cite "USSPACECOM via Space-Track.org" and keep the caution that
  public TLEs must not be used for conjunction assessment. GCAT (J. McDowell, planet4589.org) is CC-BY: cite it.
  Take data only from its original publishers; never republish another tracker's compiled data. Recorded
  exceptions: first (D-026, D-043, D-047): CelesTrak's constellation, satellite system and space station group lists,
  fetched only by the pipeline (D-008) and credited "Constellation groups: CelesTrak (Dr T.S. Kelso)" wherever shown.
  Second (D-096, widened by D-104 to objects that came down in 2026): orbit history for 1 Jan to mid-Nov 2026 from
  Space-Track's own element sets as kept by the IAU CPS SatHub's SatChecker (its `spacetrack`-labelled sets only,
  fetched by hand), analyst views only (never the
  tracker's positions), dropped once Space-Track's 2026 yearly file is loaded; wherever shown it carries "2026
  element sets: USSPACECOM via Space-Track.org, retrieved through the IAU CPS SatHub SatChecker" and SatChecker's
  acknowledgement, verbatim as in D-096.
  Third (D-118): upcoming orbital launches from The Space Devs' Launch Library 2 (`ll.thespacedevs.com/2.3.0/launches/
  upcoming/`), fetched only by the pipeline, one request per run on the free tier (15 an hour), never retried, last good
  data kept on any failure; launches that have not happened only (past launches, objects and orbits stay GCAT and
  Space-Track); credited "Upcoming launches: Launch Library 2 (The Space Devs)" with the fetch time wherever shown.
  Fourth (D-126, widened by D-128 to every satellite): radio frequencies from SatNOGS DB, fetched only by the pipeline, published in their own CC BY-SA 4.0 dataset and never joined into another
  file; credited to SatNOGS DB with its licence, and each entry's last-edited date, wherever shown.
  AMSAT's status reports (original publisher, CC BY 4.0, D-126) are published as counts and times only, never callsigns
  or grid squares, credited "Satellite status data: AMSAT, https://status.amsat.org".
  CelesTrak is the golden source for constellations and systems; a hand-written grouping (the ad-hoc seed
  `manual_satellite_grouping`) is allowed only for one CelesTrak lacks, with a clear quote from its publisher.

**Running tests and reporting progress**
- Order: show the owner a preview, merge `main` into the branch, run the local tests once, then open the PR when the
  owner agrees. Merging `main` halfway through a long run wastes the run.
- Locally, run all of `tests/app` and only the `tests/e2e` files for the pages changed. The full browser suite takes
  about an hour on the owner's laptop, so leave it to the PR checks, even when a change touches every page. This moves
  where the tests run; it never removes one.
- Before a run of more than 10 minutes, say what it covers and how long it should take. If it passes twice that, stop
  waiting and find out why (the laptop may have slept: compare the clock with the test's own time).
- A failure that passes when run alone gets one rerun. If it is still unexplained, report it as open, with what was and
  wasn't ruled out, and watch for it in the PR checks. Don't chase it with repeated long runs.
- Report without being asked: when the work can be previewed, when the local tests finish, when something fails or
  blocks, and at least every 30 minutes during long work. A subagent reports to its coordinator, which tells the owner.
- Each report opens with one status: **building**, **ready to preview**, **PR open, checks running**, **ready to merge**
  or **blocked**. Then what passed, failed and hasn't run, and what is needed from the owner.
- "Ready to merge" means the owner has seen the preview, the branch is up to date with `main`, every required check is
  green and no failure is unexplained. Say so as soon as it is true. Merging still needs the owner's go-ahead.

**Pipeline design**
- Unattended and deterministic: no hand-maintained lists, manual reviews or rate-limited external lookups.
  Rules come from source data. Unknown values degrade gracefully. A failing build keeps the last good data.
- Nothing the app depends on day to day may need a human more often than every 14 days.

**dbt style** (enforced by dbt-bouncer, `pipeline/transform/bouncer/dbt-bouncer.yml`)
- Staging: one `cte_final` that renames and casts from the source. Intermediate and marts: `cte_<ref'd model>`
  per `ref()` with explicit columns, named transform CTEs, then `cte_final` with `{{ helper__audit_fields() }}`,
  then `select * from cte_final`.
- Write every column out. Never generate column lists or casts from contracts or YAML by macro. Marts cast every
  column explicitly. Contracts and `access: public` on marts only; the committed YAML is the source of truth.
- Leading commas, one item per line, no subqueries in `FROM`/`JOIN`, block-style YAML.
- Names: surrogate keys end `_sk`; yes/no columns are `flag_*` integers 1/0; names describe the content, not
  the transform. App CSV headers stay fixed (the export aliases).
- Every new or changed column gets a schema YAML entry and a doc block. Definitions come from the publisher's
  documentation (GCAT, Space-Track, CelesTrak) and cite it: about 30 words, one or two real examples
  (e.g. the ISS, NORAD 25544), the source field named. Never write definitions from general knowledge.

**Tests**
- Add or extend tests with every change. Anything that changes satellite positions needs a parity test.
- Layers: unit (`tests/app/test_satellite_position.py`, `test_filters.py`: helpers called directly),
  integration (`tests/app/test_app.py`, `test_callback_*.py`: the server and each callback over HTTP), E2E
  (`tests/e2e`: browser journeys). Every callback needs a test (`test_every_callback_has_a_test` enforces it).
- Expected results come from independent code (plain pandas, the sgp4 library), never from the app's helpers.
- Known bugs are strict `xfail`s naming the fix; remove the mark in the PR that fixes it.
- Browser tests (`tests/e2e`) are the last check before a deploy, and they are kept from growing back by the rules of
  [D-145](docs/decisions/D-145-browser-test-rules.md). In short:
  - A browser test needs a reason: an interaction, a drawing, a layout, or a problem the owner reported. Words, links,
    redirects, numbers and file contents are checked in `tests/app`.
  - Sizes: one each side of every point where that page's layout changes, plus 320 px, plus any size a reported
    problem showed at. Never a habitual list, and never several sizes the page lays out alike.
  - Layout (nothing wider than the window, cut or overlapping) is checked in one shared check: add a new page to its
    list. Checks on the same page in the same state share one load. No fixed waits.
  - Cheaper, never weaker: to remove or narrow a test, record what checked it before and what checks it now, and show
    a planted fault caught before and after. Read the test first; never judge by its name.
  - The browser tests have a time budget (warn at 40 minutes in total, fail at 45). Don't raise a limit to pass it.
