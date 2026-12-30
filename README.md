# SatTrack

A free satellite tracker: every tracked object in Earth orbit on one live globe, with the catalogue summarised by
owner, mission, orbit and launch.

**Live app: [www.sattrackapp.com](https://www.sattrackapp.com)** · [Changelog](CHANGELOG.md): the footer of every
page shows the version and build that is live ·
[Roadmap](docs/ROADMAP.md) · [Column documentation](https://pseud-acc.github.io/SatTrack/)

![The tracker: every working satellite on the globe, with the filter panel](docs/images/tracker-globe.webp)

## Contents

- [What it does](#what-it-does)
- [Screenshots](#screenshots)
- [Data sources and credits](#data-sources-and-credits)
- [How it works](#how-it-works)
- [Repository layout](#repository-layout)
- [Run it locally](#run-it-locally)
- [Tests](#tests)
- [Deployment](#deployment)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [Contributors](#contributors)
- [Licence](#licence)

## What it does

SatTrack shows about 32,000 tracked objects: working satellites, satellites that have stopped working, used rocket
bodies and debris. Positions are worked out in the browser from the latest public orbit data, so the globe is live.

- **Tracker.** A 3D globe, a 2D map and a list of the same objects. Filter by object type, status, orbit,
  constellation, satellite system, owner, launch vehicle, purpose and launch year. "Space junk mode" adds inactive
  satellites, rocket bodies and debris.
- **Select an object** to see what it is, who owns and operates it, when and where it launched, and its height and
  speed now. Draw its orbit and ground track, follow it, copy a link that reopens it, or copy a citation.
- **Search** by name or catalogue number, or browse the list.
- **Re-entries.** What is forecast to come down, with every message about it, and everything that has come down since 1957,
  each with a page of its own.
- **Explore.** Pages that summarise the catalogue: ownership by country on a world map, launch sites and rockets,
  orbits to scale, missions, constellations, satellite systems, operators and space junk. Selecting a constellation,
  owner or rocket opens the tracker already filtered to it.
- **FAQ.** 29 questions in seven topics, each answered with SatTrack's own figure and links to published sources
  (ESA, NASA, GPS.gov, the UN).
- **Works on a phone**, with a compact details card and a filter drawer.

Behind it, a data pipeline runs every 6 hours, unattended, and publishes the files the app reads.

## Screenshots

| | |
|---|---|
| ![An object selected, with its orbit and ground track drawn](docs/images/tracker-selection.webp) **Select an object:** details, live height and speed, orbit and ground track | ![The globe filtered to one constellation](docs/images/tracker-constellation.webp) **Filter:** one constellation, here OneWeb |
| ![Space junk mode: every object type on the globe](docs/images/tracker-space-junk.webp) **Space junk mode:** inactive satellites, rocket bodies and debris alongside working satellites | ![The Explore summary page](docs/images/explore-summary.webp) **Explore:** eight views of the catalogue |
| ![Working satellites by owner country on a world map](docs/images/explore-countries.webp) **Ownership by country** | ![Rockets sized by the objects they left in orbit](docs/images/explore-launches.webp) **Launch vehicles and sites** |
| ![Constellations drawn as rings of dots](docs/images/explore-constellations.webp) **Constellations:** one dot is ten satellites | ![Satellite systems, each satellite on the ring of its orbit](docs/images/explore-systems.webp) **Satellite systems,** such as GPS and Galileo |
| ![Space junk broken down by kind, orbit and source](docs/images/explore-junk.webp) **Space junk:** what it is, where it is, where it came from | ![The FAQ, topics opening to sourced answers](docs/images/faq.webp) **FAQ** with sources |

On a phone:

<p>
  <img src="docs/images/phone-tracker.webp" alt="The tracker on a phone, with the compact details card" width="260">
  <img src="docs/images/phone-explore.webp" alt="The Explore summary on a phone" width="260">
</p>

Screenshots were taken from the live app on 29 November 2026.

## Data sources and credits

SatTrack takes data only from its original publishers.

| Data | Publisher | Terms |
|---|---|---|
| Orbits (GP element sets) and the list of tracked objects | USSPACECOM via [Space-Track.org](https://www.space-track.org/) | Space-Track's user agreement; cited wherever shown |
| Owners, operators, launch details, status | [GCAT](https://planet4589.org/space/gcat/), the General Catalog of Artificial Space Objects (J. McDowell, planet4589.org) | CC BY 4.0 |
| Constellation and satellite system groups | [CelesTrak](https://celestrak.org/) (Dr T.S. Kelso) | Credited wherever shown |
| Country outlines and globe imagery | [Natural Earth](https://www.naturalearthdata.com/) | Public domain |

**Public element sets must not be used for conjunction (collision) assessment.** The app carries this caution
wherever it shows Space-Track data, and so must anything built from it.

Software the app relies on: [Dash](https://dash.plotly.com/) and Dash Bootstrap Components,
[CesiumJS](https://cesium.com/platform/cesiumjs/) (Apache-2.0) for the globe,
[satellite.js](https://github.com/shashwatak/satellite-js) (MIT) and [sgp4](https://pypi.org/project/sgp4/) for
positions, [dbt](https://www.getdbt.com/) on [DuckDB](https://duckdb.org/) for the pipeline. Every component's
licence and credit is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## How it works

```mermaid
flowchart LR
  subgraph PUB["Data publishers"]
    ST["Space-Track.org<br/>orbits"]
    GC["GCAT<br/>owners, launches, status"]
    CT["CelesTrak<br/>constellation groups"]
  end
  subgraph GH["GitHub Actions"]
    PIPE["Pipeline, every 6 hours<br/>ingest → dbt on DuckDB → tests<br/>→ export and validate"]
    CI["PR checks<br/>merge → deploy"]
  end
  S3[("Private S3 bucket<br/>app files, warehouse, reports")]
  subgraph HK["Heroku"]
    APP["Dash app<br/>pages, filters, Explore views"]
  end
  BR["Visitor's browser<br/>Cesium globe<br/>positions with SGP4"]

  ST --> PIPE
  GC --> PIPE
  CT --> PIPE
  PIPE -- "publishes if every check passes" --> S3
  S3 -- "read at start-up" --> APP
  APP -- "pages and data files" --> BR
  CI -- "on merge to main" --> APP
```

1. **Pipeline** (`pipeline/`). Every 6 hours a scheduled GitHub Actions run downloads the publishers' files (the
   element sets every run, the catalogues once a day), models
   them with dbt on DuckDB, runs its tests, and exports the app's files. Each record is validated against a JSON
   Schema contract. If any check fails nothing is published and the last good files stay live.
2. **App** (`app/`, `run_app.py`). A Dash app on Heroku reads those files once at start-up, builds the filter
   options, and draws the Explore views and FAQ once as HTML.
3. **Browser.** The globe is CesiumJS, served from the app itself (no third-party scripts for the globe). Positions
   are computed in the browser with SGP4 from each object's element set, so they stay current between page loads.

No data is committed to this repository. The fuller diagram, with the AWS pieces and alerts, is in
[docs/architecture.md](docs/architecture.md); the reasons behind each choice are in
[docs/DECISIONS.md](docs/DECISIONS.md).

## Repository layout

| Path | What | More |
|---|---|---|
| `app/`, `assets/`, `static/`, `run_app.py`, `Procfile` | The web app | [app/README.md](app/README.md) |
| `vendor/` | Pins and fetches the self-hosted globe libraries at build time | [app/README.md](app/README.md) |
| `pipeline/` | Ingestion, dbt models and tests, export. Its own uv project | [pipeline/README.md](pipeline/README.md), [pipeline/transform/README.md](pipeline/transform/README.md) |
| `infra/` | AWS CloudFormation stacks for the scheduled pipeline | [infra/aws/README.md](infra/aws/README.md) |
| `.github/` | PR checks, deploy on merge, the scheduled pipeline run, the docs site | Comments at the top of each workflow |
| `tests/` | App tests, browser tests and a small data sample | [tests/app_data/README.md](tests/app_data/README.md) |
| `docs/` | Roadmap, decisions, architecture, the data contract, README images | See [Documentation](#documentation) |

`.slugignore` keeps `pipeline/`, `infra/`, `tests/` and `docs/` out of the Heroku build.

## Run it locally

You need Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/). The repository includes a
small data sample (`tests/app_data`, 384 objects), so no account or credentials are needed.

```bash
git clone https://github.com/pseud-acc/SatTrack.git
cd SatTrack
uv sync                                   # the app and its dev tools, into .venv/
uv run python vendor/fetch.py             # once: download and verify the globe libraries (from the npm registry)
SATTRACK_APP_DATA_DIR=tests/app_data uv run python run_app.py
```

Open http://127.0.0.1:8050/. On Windows PowerShell, set the variable first:
`$env:SATTRACK_APP_DATA_DIR = "tests/app_data"; uv run python run_app.py`.

| Variable | Purpose |
|---|---|
| `SATTRACK_APP_DATA_DIR` | A local folder holding the app's data files, such as `tests/app_data` |
| `SATTRACK_S3_BUCKET` | Read the live data from the private bucket instead (needs AWS access); takes precedence |

With neither data variable set the app stops with an error naming both. More settings are in
[app/README.md](app/README.md).

**The pipeline** is a separate uv project and needs a Space-Track account and a private data folder outside the
repository; see [pipeline/README.md](pipeline/README.md). In normal operation it runs only on GitHub Actions.

## Tests

```bash
uv run pytest tests/app -q                             # unit and integration tests, on the sample data
uv run --group e2e playwright install chromium         # once
uv run --group e2e pytest tests/e2e -q                 # browser journeys, headless and offline
```

Expected results in the tests come from independent code (plain pandas, the sgp4 library), not from the app's own
helpers. The pipeline's checks (ingestion tests, dbt parse, the dbt style rules) are listed in
[pipeline/README.md](pipeline/README.md) and run in CI.

## Deployment

- `main` is protected. Every pull request runs the required checks: a build identical to Heroku's (the same
  buildpack and images, run like the production dyno), the app tests, the browser tests, and the pipeline checks
  when pipeline files change.
- Merging to `main` deploys the app to Heroku automatically when files that reach the app changed. Pipeline-, test-,
  CI- and documentation-only merges do not deploy.
- The pipeline runs every 6 hours from a schedule; a failed run keeps the last good data and sends an alert.

## Documentation

| Document | What it covers |
|---|---|
| [docs/ROADMAP.md](docs/ROADMAP.md) | What is planned, in order |
| [docs/DECISIONS.md](docs/DECISIONS.md) and [docs/decisions/](docs/decisions/) | Each decision: context, options, evidence, when to revisit |
| [docs/architecture.md](docs/architecture.md) | How the pipeline, AWS, GitHub, Heroku and the publishers connect |
| [docs/app-data-contract.md](docs/app-data-contract.md) | The files the pipeline publishes and the app reads |
| [Column documentation](https://pseud-acc.github.io/SatTrack/) | Every column's definition and source, with the data model |
| [CHANGELOG.md](CHANGELOG.md) | What changed in each version, how versions are set, and a dated list of maintenance work |
| [CLAUDE.md](CLAUDE.md) | Commands and working rules, for people and coding assistants |

## Contributing

Issues and pull requests are welcome. Before your first pull request can merge, sign the
[Contributor Licence Agreement](CLA.md) with one comment: [CONTRIBUTING.md](CONTRIBUTING.md) explains how and why.

- **Branch names** start with the kind of change: `feature/`, `fix/`, `docs/`, `refactor/`, `test/`, `chore/`,
  or `major/` for a breaking change. One focused change per pull request.
- **Tests** come with every change, and the required checks must pass before a merge.
- **Changes a visitor would notice** (`feature/`, `fix/`, `major/`) set their own version: the next number in
  `pyproject.toml` and a dated heading with the entries at the top of [CHANGELOG.md](CHANGELOG.md), because a merge
  goes live at once. A check on the pull request confirms it. Other pull requests set no version
  and add one dated line to the changelog's Maintenance list. The rule is in the changelog's "How versions work".
- **Decisions** about architecture or data are recorded in [docs/DECISIONS.md](docs/DECISIONS.md), in the pull
  request that makes them.
- **Data rules:** take data only from its original publisher, keep the credits and the conjunction caution, and
  never commit data or credentials.
- **Dependencies** are managed with uv; commit `pyproject.toml` and `uv.lock` together.

Versions follow [Semantic Versioning](https://semver.org/). The full working rules are in [CLAUDE.md](CLAUDE.md).

## Contributors

Created and maintained by Francis Nwobu.

Thanks to the publishers whose open data makes the app possible: USSPACECOM and Space-Track.org, Jonathan McDowell
(GCAT), and Dr T.S. Kelso (CelesTrak).

## Licence

```
Copyright (C) 2026 Francis Obiora Nwobu
SPDX-License-Identifier: AGPL-3.0-only
```

- **Code:** the [GNU Affero General Public License, version 3 only](LICENSE) (AGPL-3.0-only). If you run a modified
  version for other people over a network, the licence requires you to offer them its source code. The live site's
  About page links to the source of the exact build it is running.
- **Documentation** written for SatTrack (the READMEs, `docs/` and the column definitions): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Data** is not covered by either licence: see [Data sources and credits](#data-sources-and-credits) for each
  publisher's terms (Space-Track's user agreement and citation, GCAT's CC BY 4.0, CelesTrak's credit).
- **Third-party software, fonts and images** keep their own licences: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- **Contributions** are made under the [Contributor Licence Agreement](CLA.md), signed with one comment on your first
  pull request: see [CONTRIBUTING.md](CONTRIBUTING.md). The decision and its reasons are D-036 in
  [docs/DECISIONS.md](docs/DECISIONS.md).

The notice is also in [NOTICE.md](NOTICE.md).
