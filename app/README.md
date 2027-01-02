# SatTrack app (`app/`)

The Dash web app at [www.sattrackapp.com](https://www.sattrackapp.com): live positions of active and
inactive satellites on a 3D globe or a flat map, their orbits, filters, and a list that downloads as CSV. It reads the pipeline's satellite
file once at start-up and computes every position itself with SGP4, from each satellite's OMM element set (the
Space-Track GP fields; TLE lines only as a fallback for an older file). Latitude and altitude are on the WGS 84
ellipsoid, as on maps and other trackers.

- **Stack:** Dash 4 + Dash Bootstrap Components 2 (CYBORG theme), CesiumJS and satellite.js (self-hosted), pandas, sgp4; served by gunicorn on a
  Heroku Eco dyno (1 worker × 8 threads, 512 MB).
- **Data:** the pipeline's `satcat_tle.csv` and `last_data_update.csv` (Space-Track + GCAT), from S3 in
  production. See [pipeline/README.md](../pipeline/README.md) for how they're made.

## Contents

- [How it works](#how-it-works)
- [Directory layout](#directory-layout)
- [Pages and callbacks](#pages-and-callbacks)
- [Data](#data)
- [Running locally](#running-locally)
- [Configuration](#configuration)
- [Testing and deployment](#testing-and-deployment)
- [Known issues](#known-issues)

## How it works

```mermaid
flowchart LR
  S3[(S3 app/<br/>current.json → 2 CSVs)] -->|start-up, per worker| STATE[core/state.py<br/>load, verify SHA-256,<br/>build filters, list rows]
  DIR[(SATTRACK_APP_DATA_DIR<br/>local folder)] -.->|local / CI| STATE
  STATE --> CACHE[app data cache<br/>in each worker]
  UI[Browser: filters, slider,<br/>clicks, timers] -->|callback| CB[callbacks/]
  CACHE --> CB
  CB -->|filter + SGP4 propagate<br/>to now| HELP[helper/]
  HELP -->|counts, chips, list rows| UI
  UI -->|/data/objects.json| VIEWER[static/viewer/<br/>Cesium + satellite.js]
```

1. **Start-up** (`run_app.py`): each gunicorn worker imports the app, which calls `get_app_data()` once. That
   loads the data files, builds the filter options and the filter table, builds one SGP4 propagator (`Satrec`)
   per object for the list from its OMM fields, and keeps them in memory for the life of the worker.
2. **Maps:** the globe and the flat map are one Cesium viewer in the browser (below). It fetches
   `/data/objects.json` and propagates every object itself, so moving positions cost the server nothing.
3. **Requests:** the filter panel's callbacks write the page's filter spec and its counts; the list callback filters
   the objects, propagates their prebuilt `Satrec`s to now in one vectorised SGP4 call, converts to WGS 84
   latitude/longitude/altitude (`helper__satellite_position.py`) and returns the rows. Responses are compressed
   (`Dash(compress=True)`, flask-compress).

New data reaches the app only when a worker starts (a deploy, a restart, or the Eco dyno waking from sleep).

### Cesium globe and flat map

Phase 3 replaced the Plotly views with a CesiumJS globe ([docs/cesium-architecture.md](../docs/cesium-architecture.md),
decisions D-013 to D-029, D-038, D-041, D-052, D-079). Since roadmap 3.6 (D-080) it is the tracker's only map: the
Plotly 2D view and the `SATTRACK_CESIUM_VIEWER` switch are gone. When the map can't be shown, the viewer's area says
so and points to the List tab, which works as usual: the server renders that message when the vendor files are
missing or don't verify, and the viewer writes it when the browser has no WebGL (checked before anything loads) or
the map fails to load.

- **Self-hosted packages:** `vendor/cesium.lock` pins CesiumJS and satellite.js with their npm tarball hashes. The
  Heroku build's `bin/post_compile` hook runs `vendor/fetch.py`, which downloads each tarball from the npm registry,
  checks its sha512, extracts only the listed files into `static/vendor/<package>-<version>/` with Brotli and gzip
  copies, and writes `static/vendor/manifest.json`. These files are never committed. At start-up the app checks the
  manifest against the lock and every file's SHA-256; if anything differs the log says why and the globe's pane says the map is unavailable.
  `GET /static/vendor/<path>` serves only manifest files, pre-compressed, cached for a year (the paths are versioned).
- **Page:** the tracker's first tab, "Globe" (open by default), holds `div#globe`, which no callback writes to; it
  is rendered with only a loading bar inside (D-052), filled by the viewer as it starts, and three stores: `viewer-config` (same-origin URLs and the filter spec's
  rules), `viewer-selection` (from plan 3.4) and `viewer-bridge`. A clientside callback (the bridge,
  `callbacks/callback_viewer.py`) loads `static/viewer/viewer.js` as a module the first time the stores render, and
  hands it the page's `filter-spec` store, which the panel's controls write (plan 3.3a, D-048); the worker masks its
  records with `static/viewer/filter_spec.js`, so a filter change never reloads the data.
  Viewer code lives in `static/viewer/`, never `assets/` (which Dash loads on every page).
- **Viewer:** `static/viewer/worker.js` fetches `/data/objects.json`, builds satellite.js records from the OMM fields
  and returns Earth-fixed positions on a grid of simulation time (1 s, widened up to 10 s when the worker or the frames
  are slow); `viewer.js` interpolates between samples each frame and moves one `PointPrimitiveCollection`. Objects that
  fail SGP4 are NaN and hidden. Payloads show by default; rocket bodies and debris have toggles and "space junk mode";
  `UNKNOWN` is never shown. The clock is corrected from the server's `Date` header; the time bar under the globe
  (`static/viewer/timebar.js`, D-065, D-070) shows it and can pause it, play it faster, skip a day either way or slide it on a tape, and
  everything in the viewer reads that one clock. Every data string is written with
  `textContent`. `window.sattrackViewer` exposes counts, timings and `snapshot(iso)` for the tests.
  The tabs Globe | Flat map | List (D-079) drive one viewer: the Flat map tab has no pane of its own, the globe's
  pane stays shown under it (`assets/04_shell.css`) and a clientside callback (`callback_viewer.py`) morphs the scene
  between Cesium's 3D and 2D modes. On the flat map the camera is kept within the map (`keepFlatOnMap`), the lines
  are ground tracks, Follow moves only the camera's centre and the selected name is an HTML element. The map tools
  are icon buttons the viewer adds to the end of the tabs' row.
- **Headers (every response):** an enforced `Content-Security-Policy` (with `'wasm-unsafe-eval'`, never `'unsafe-eval'`) and
  `Strict-Transport-Security: max-age=86400` (D-041). Cesium's one `eval` is patched to `globalThis` at vendoring
  (`[[package.patch]]` in `vendor/cesium.lock`). The policy is enforced since roadmap 3.6, once Plotly's `blob:` workers went with the 2D map (D-080); inline scripts are
  allowed by hash only, and `tests/e2e/test_csp_enforced.py` opens every page with no violation allowed. No report endpoint:
  a blocked resource shows in the browser console.

### Passes

`/passes` (roadmap 7.1; D-081, D-082) tells a visitor when a satellite passes over them. The server renders one host
element (`layouts/layout_passes.py`) with same-origin addresses in `data-config`; `assets/10_passes.js` then loads
`static/passes/passes.js`, which builds the whole page. **No Dash callback touches the page**, so the visitor's
place can't reach the server: it is rounded to 0.01° (about 1 km), kept in the page, saved to `localStorage` only
while "Remember on this device" is ticked, and never put in the address (a link carries the satellite only:
`/passes?sat=25544`).

- `static/passes/passes_core.js`: the calculations, with no DOM and no clock: pass search (a coarse scan, then rise,
  highest point and set refined to under half a second), the visibility rule (above the chosen angle, the Sun at
  least 6° below the horizon, the satellite lit, for at least 30 s), the star rating, "tonight", and the CSV and
  calendar files. The FAQ's numbers are these constants (a test reads both).
- `static/passes/passes_worker.js`: a Web Worker that fetches `/data/objects.json` (the tracker's file), builds
  satellite.js records for the satellites asked about and answers `passes` and `tonight` messages. "Worth looking
  up" is the passes of the objects with `flag_space_station = 1` (CelesTrak's group, D-043), tonight or for 3, 5 or
  10 days.
- Many satellites at once (D-085): `select` on the worker with the data picks the satellites (Worth looking up, all,
  chosen, a filter on the objects file's fields) and drops those whose orbit can't bring them above the angle here;
  the page splits them into chunks for a pool of workers (one per spare core, at most 6; helpers start without the
  dataset). Above 100 satellites only visible passes are worked out, by `findVisiblePasses()` in `passes_core.js`
  (it skips times when no pass can be visible: the sky not dark, or every reachable point in the Earth's shadow; and
  jumps ahead while the satellite is far from the observer's sky), giving exactly `findPasses()`'s visible passes.
  Above 5,000 the span is tonight or 3 days. Brightness (D-084's `estimated_standard_magnitude`) ranks passes and
  widens Worth looking up; it isn't shown.
- `static/passes/passes.js` and `passes.css`: the screens (location, passes as cards or a table, the picker). The
  satellite picker is the tracker's list, `assets/07_search.js`, with `data-pick="event"`. A screen opened on the
  page (Look now, Replay, the picker, the place) pushes a history entry at the same address, so the phone's Back
  button closes it.
- Reference data (D-082, amended 8 Dec 2026): app datasets the pipeline publishes like objects.json
  (docs/app-data-contract.md), served at `/data/zones.json` (IANA time zones: the "rough guess from your time
  zone"), `/data/places.json` (Natural Earth's populated places: "near <town>" and the big-city chips) and
  `/data/wmm.json` (NOAA's World Magnetic Model, for Look now). The zones and places load only when the location screen
  opens. `passes_config` names one only when the app has loaded it; without it the page leaves out what it feeds
  (no guess; coordinates and no chips; magnetic north, said so). `tests/app_data` holds small samples of all three.
- `static/passes/look.js` and `wmm.js`: **Look now** (D-083), the compass view for the moment of a pass. It is
  loaded after the page and adds its button, and **▶ Replay** (the same view on its own clock), to each visible pass. The worker's `track` message gives the pass's path each
  second; the heading comes from the phone's orientation events (Android `deviceorientationabsolute`; iPhone
  `webkitCompassHeading` after `requestPermission()` on a tap) and is corrected to true north with NOAA's World
  Magnetic Model (the `wmm` dataset, read through `wmm.js`'s `modelFrom`). Without a compass the visitor taps the way they
  face. It holds a Screen Wake Lock while open and has a red Night mode.
- Sensors: "My location", the compass and the wake lock need a secure context (HTTPS, or localhost when
  developing). On plain HTTP over a LAN address the page says so: the location tile points to the map and dials,
  and Look now shows its no-compass view. Headless browsers have no sensors, so `tests/e2e/test_look_now.py`
  dispatches the orientation events a phone would send.

### Radio satellites

`/radio` (D-126, D-128; `core/radio.py`) lists the amateur radio satellites, most recently heard first, and every other
recorded signal one choice away. The list is HTML from the server, so it reads without a script; each row links to the
satellite's page. `static/pages/radio.js` then fetches `/radio/signals.json` (built once per data copy: each satellite's
element set and signals) and works out passes, Doppler and what is overhead in the browser with
`static/passes/passes_core.js`, so the visitor's place stays there, as on Passes. The page shares the place Passes
remembers. Two separate choices, Amateur or All signals (`#all`) and Above me now (`#now`), keep the same columns and
filters. The data is three optional datasets (`transmitters`, `amateur_reports`, `amateur_names`); without
`transmitters` there is no page, menu entry, satellite page section or sitemap line. Figures are checked against
Python's sgp4 in `tests/e2e/test_radio.py`.

Locally: `python vendor/fetch.py` (add `--out <dir>` and set `SATTRACK_VENDOR_DIR=<dir>` to keep the files out of a
synced folder), then `SATTRACK_APP_DATA_DIR=tests/app_data uv run python run_app.py`. Without the vendor files the tracker
still runs, with the "map isn't available" message in place of the globe.

## Directory layout

| Path | What |
|---|---|
| `../run_app.py` | Production entry point: creates the Dash app (`server` for gunicorn), page template, URL routing (with a `validation_layout` covering both pages), registers callbacks |
| `../run_app_dev.py` | Local development server with hot reload |
| `core/state.py` | Loads the data (S3 or local folder), builds filters and the list's rows, caches them (`get_app_data`) |
| `core/list_view.py` | The List tab's columns, rows and its own rules (search, column filters), shared with the download (D-105); the browser half is `assets/14_list.js` |
| `core/lazy_grid.py` | Takes dash-ag-grid's script out of every page; the List tab loads it when first opened (D-105) |
| `layouts/` | Page layouts: `layout_home.py` (landing page, data sources), `layout_sat_visualisations.py` (tracker), `layout_passes.py` (the Passes page's host element), `layout_navbar.py` (the top bar's one definition, D-121: five labels, the search's fleets and pages, the footer's links; drawn for Dash and for the server-written pages) |
| `../static/passes/` | The pass predictor (roadmap 7.1, D-081): `passes.js` (the page), `passes_core.js` (the calculations), `passes_worker.js` (the Web Worker), `passes.css`; `look.js` and `wmm.js` (Look now, D-083); loaded by `../assets/10_passes.js` |
| `layouts/components/` | Tracker building blocks: `header.py` (title, credits, data age), `filter_sidebar.py` + `filters/`, `visualization_area.py` + `visualizations/` (Globe, Flat map and List tabs) |
| `callbacks/` | One module per area (`callback_table.py`, `callback_filters.py`, `callback_navbar.py`, `callback_viewer.py`), registered by `callback_registry.py` |
| `helper/` | `helper__app_data.py` (filter options, the filter spec, the list's objects), `helper__satellite_position.py` (`Satrec`s from OMM with TLE fallback, cached; SGP4; TEME → WGS 84 lat/lon/alt; xyz), `helper__filter_display.py`, `helper__constants.py` |
| `layouts/Archive/` | Earlier layouts, not used |
| `../assets/` | CSS (Bootstrap 5, the font, tokens `03_tokens.css`, shell `04_shell.css`, filter panel `05_panel.css`) and the Earth map image, served by Dash |

## Pages and callbacks

| Route | Page |
|---|---|
| `/` | The front page: the live globe turns to each of up to eight stories (D-129), the search, data sources and their required credits |
| `/sat_visualisation` | Live tracker: filter panel; Globe, Flat map and List tabs |
| `/launches` | Launches' own page (D-147): the next launch with the front page's countdown (`static/viewer/countdown.js`, shared), then a row per Launches page with one figure. Not a Dash page: `core/launches_entry.py` writes the whole document; `static/pages/entry.js` keeps the heading counting. A link to it from a Dash page must be a plain link (`layout_navbar.SERVER_PAGE`). Coming up is `/launches/upcoming` |
| `/re-entries` | Re-entries' own page (D-148, UX rule N8): the next object to fall with its margin (no countdown), then a row per re-entry page. Written by `core/reentries_entry.py` with the builder every such page shares, `core/entry_page.py`. Coming down soon is `/re-entries/soon` |
| `/tracker` | The Tracker's own page (D-154): six well-known spacecraft and six groups beside the front page's globe (`static/viewer/tracker_entry.js`). Written by `core/tracker_entry.py`, which also fills Tracker's two-step list in the bar from the data; add a fleet to the data, never to the list. The tracker itself is still `/sat_visualisation` |
| `/in-orbit` | In orbit's own page (D-153, UX rule N8): the front page's globe with every object coloured by kind (`static/viewer/in_orbit.js`), a tile per live tool, a row per page of totals. Written by `core/in_orbit_entry.py`, whose `groups()` is also In orbit's list in the bar: add a page there and nowhere else. The chart since 1957 is `/in-orbit/growth` (`core/explore_landing.py`), a Dash page |
| `/launches/...`, `/re-entries/...`, `/in-orbit/...` | Each subject's pages under its own name (D-147). The addresses they had before (`/events/...`, `/explore/...`) answer 301 from the one list in `core/addresses.py`, which the redirect and its test both read; add a moved address there and nowhere else. `/explore/fragment/...` is the pages' own file, not a page |
| `/passes`, `/passes?sat=<SATCAT number>` | Passes (D-081): when a satellite passes over the visitor's place. One host element; everything else is `static/passes/` in the browser. No callbacks |
| `/radio`, `/radio/signals.json` | Radio satellites (D-128): which are being heard, where to tune, when they next pass. Written on the server (`core/radio.py`); `static/pages/radio.js` adds passes, Doppler and the filters. No callbacks |
| `/satellite/<SATCAT number>` | One object's page (D-062): the details card's facts with sources and a citation. Not a Dash page: `core/satellite_page.py` writes the whole HTML document on the server, so search engines and link previews can read it; `static/pages/satellite.js` adds the copy buttons |
| `/fleets`, `/fleets/<slug>`, `/fleets/<slug>.csv` | The Fleets section (D-120): league tables of constellations, satellite systems and operators, and a page per fleet with tabs Now, Over time and Data (a CSV of its yearly figures). Written on the server like the object page: `core/fleet_pages.py` (figures kept from the start-up parse of objects, history_yearly and groupings; each page rendered on first request, then cached), `static/pages/fleets.js` (tabs, sorting, the chart, copy buttons), `assets/08_fleets.css`. Both kinds of page share `core/page_shell.py` (head, top bar, ETag responses); the top bar and the footer are drawn from the same definition as the Dash ones (`layouts/layout_navbar.py`, D-121: five labels, no menus) |
| `/privacy` | What is counted, what stays in the browser, what the server and the hosting company handle (D-137). A new localStorage key must be added to `layouts/layout_pages.py` `KEPT_IN_BROWSER` (a test checks) |
| `/llms.txt` | A plain-text guide to the pages (D-132). `core/page_intro.py` also writes every Dash page's title, description and first words, and the 404 for unknown addresses |
| `/sitemap.xml`, `/robots.txt` | Every page the menus lead to, the Data section, the Fleets pages and every object's page; robots names the sitemap (`core/satellite_page.py`) |

| Callback module | Inputs | Updates |
|---|---|---|
| `callback_table` | the `filter-spec` store, tab | the List tab's rows (a store the browser puts into the AG Grid, D-105), the export sheet's spec, position time, whole-list count and how many of those have no position, the credits line; loads the grid's script and places the grid when the tab first opens |
| `callback_filters` | every panel control, chip remove buttons, Clear all, junk switch, toggles | the `filter-spec` store; the live count, type counts, hints, chips and "More filters" summaries (D-051); junk mode, chip removal and Clear all |
| `callback_navbar` | URL | the lit label (Tracker, Passes, Launches, In orbit, Re-entries, Data; More where it holds the page's label; the brand on the home page) |
| `callback_viewer` | the `viewer-config` and `filter-spec` stores, the view tab | loads the viewer and hands it the spec; Globe or Flat map (clientside) |

Filters: object type (payloads, rocket bodies, debris; Space junk mode), status (Active / Inactive / All), orbit
class (D-067: LEO, MEO, GSO, GEO and VHEO, any combination; each button's hover card gives the full name, height and
rule), satellite name, catalogue ID, owner, launch vehicle class, purpose,
launch year range. Defaults (D-049): payloads, Active, every orbit class, the whole year range. Changes apply at once.
A highly elliptical orbit (eccentricity 0.50 or more, GCAT) is not a filter: the details card, the satellite page and
the List View's Shape column say "Highly elliptical" when it applies, and the CSV has `flag_highly_elliptical`.

## Data

The app needs two files with these columns (the contract is in the pipeline's `scripts/export_app_csvs.py`):

| File | Contents |
|---|---|
| `satcat_tle.csv` | one row per satellite: `SatCatId`, `ObjectName`, `LaunchYear`, `OrbitalPeriod`, `LaunchMass`, `Inclination`, `Status`, `LaunchSiteCountry`, `Owner`, `UseType`, `Purpose`, `LaunchVehicleClass`, `TLE1`, `TLE2`, `MeanMotion`, `Eccentricity`, `OrbitClass`, then the OMM elements `Epoch` (`%Y-%m-%dT%H:%M:%S.%f`, UTC), `RaOfAscNode`, `ArgOfPericenter`, `MeanAnomaly`, `Bstar`, `MeanMotionDot`, `MeanMotionDdot`, `RevAtEpoch`, `ElementSetNo`, `EphemerisType`, `ClassificationType`, `ObjectId` (with `MeanMotion`, `Eccentricity`, `Inclination`: everything `sgp4.omm.initialize` reads). Positions come from the OMM columns; `TLE1`/`TLE2` may be empty and are used only for a file without the OMM columns |
| `last_data_update.csv` | `Source`, `Last Download`, `Last Update`; the `SpaceTrack_GP` row's update time is shown as "Last updated" |

The pipeline fills gaps in the descriptive fields with `Unknown` / `-1` and exports only satellites with a full element set. The app drops only satellites SGP4 cannot place. Each element set's SGP4 propagator is built once (at start-up) and reused by every callback. Latitude and altitude are geodetic (WGS 84), as on maps; the 3D globe draws them on a sphere.

From S3 the app reads `app/current.json` first: it names the exact object version and SHA-256 of each CSV from
one pipeline run, so the two files always match. A checksum mismatch or a read error stops start-up with a
message that names only the exception type.

Credits shown on both pages (required by the sources' terms): orbital data from USSPACECOM via Space-Track.org,
launch and owner details from GCAT (J. McDowell), and Space-Track's note that public element sets must not be
used for conjunction assessment.

## Running locally

From the repo root, with [uv](https://docs.astral.sh/uv/) and Python 3.12:

```bash
uv sync                                                      # app + dev tools (pytest, black, ...)
SATTRACK_APP_DATA_DIR=tests/app_data uv run python run_app.py
```

Open http://127.0.0.1:8050/. `tests/app_data/` is a 341-satellite sample, enough to try every filter. For the
full live data, use S3 with an AWS login that can read the bucket:

```bash
AWS_PROFILE=admin SATTRACK_S3_BUCKET=<bucket> uv run python run_app.py
```

or download the bucket's `app/` folder and point `SATTRACK_APP_DATA_DIR` at it. With neither variable set the app
stops with an error naming both.

## Configuration

| Variable | Purpose |
|---|---|
| `SATTRACK_S3_BUCKET` | Private bucket to read `app/` from (Heroku). Takes precedence |
| `SATTRACK_APP_DATA_DIR` | Local folder with the two CSVs (local runs, CI) |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Heroku: the read-only `sattrack-app-reader` key (S3 `app/*` only). Locally, `AWS_PROFILE` instead |
| `AWS_REGION` | Bucket region, default `eu-west-1` |
| `SATTRACK_VENDOR_DIR` | Local runs and tests only: where `vendor/fetch.py` put the vendor files (default `static/vendor`) |
| `SATTRACK_DATA_CHECK_SECONDS` | How often each worker checks for a newly published run, in seconds (default 300; `0` turns checks off). The check is one small GET of `app/current.json` at request time, in the background (D-069) |
| `SATTRACK_DATA_RELOAD` | How a new run is loaded: `auto` (default: `restart` under gunicorn with S3, `swap` otherwise), `restart` (the worker restarts gracefully, one worker at a time), `swap` (built in the worker and swapped in; needs memory for two copies), `off` (D-069) |
| `SATTRACK_VISIT_COUNT` | The cookie-free visitor count (`core/visit_count.py`, D-137). Not set: nothing is counted. `memory` counts in the worker and saves nowhere, for local runs. A store that lasts waits for the owner's choice; the `/privacy` page follows this setting |
| `SATTRACK_RELOAD_STATE_DIR` | Where the workers of one dyno share their reload state (slot, refused runs, last good pointer); default the system temp folder |
| `PORT`, `WEB_CONCURRENCY` | Set by Heroku: gunicorn's port and worker count (each worker runs 8 threads: `--threads 8` in the Procfile, so a slow download of a data file holds one thread, not the worker; D-012, D-068) |

## List download

The List tab's Export sheet (D-105) posts the page's filter spec to `POST /download/objects.csv`
(`app/core/list_download.py`, D-063). The response is a CSV of the objects the spec selects, in SATCAT order. The
sheet also posts the list's state (`list`: its search, column filters, shown columns, and rows "filtered" or "all")
and the time the list placed its objects at (`position_time`): "As filtered" keeps only the rows the list shows
(`app/core/list_view.py` applies the browser's rules), and "As shown" writes only the shown columns, under the
contract's names, heights and positions as the list shows them. `POST /download/objects-preview` returns the file's
first lines as JSON for the sheet's preview. The file is named `sattrack-objects-YYYY-MM-DD-HHMMutc.csv`. Without a
`list` field:

- **Notes** first, in lines beginning with `#`: download time (UTC), rows of total, the filters in words, the as-of
  dates of the element sets and of the GCAT details, the credits and licence (the Sources page's wording, from
  `app/core/sources.py`) and the conjunction caution. `pandas.read_csv(path, comment="#")` skips them; Excel shows
  them above the header row.
- **Columns**: every field of `objects`, then every field of `object_detail` but its key, under the contract's names
  ([docs/app-data-contract.md](../docs/app-data-contract.md)). A field added to a contract must be added to
  `OBJECT_FIELDS` or `DETAIL_FIELDS`; `tests/app/test_list_download.py` fails until it is.
- **Cells**: numbers as in the dataset; text always quoted; lists joined with `"; "`; gaps empty. Text beginning with
  `=`, `+`, `-` or `@` gets a single quote in front (OWASP's CSV injection guidance). UTF-8 with a byte-order mark, so
  Excel reads accented names.
- **Cost**: the rows are rendered once at start-up and kept as compressed blocks (about 3.5 MB per worker for the
  full catalogue); a request streams them, gzip-compressed when the browser accepts it, and holds under 2 MB. The
  full catalogue is 20.7 MB plain, 3.2 MB compressed (28 Nov 2026).

## Testing and deployment

- **Every PR** runs `app tests / unit + integration`: `tests/app`, on the `tests/app_data` sample with the app's
  clock frozen at the sample's download time. Unit tests call the helpers directly (positions against the sgp4
  library, sidebar filters against an independent pandas filter); integration tests call the server and each
  callback over HTTP as the browser does. Every callback must have a test (`test_every_callback_has_a_test`).
  Run locally: `uv run pytest tests/app -q`.
- **Every merge** first runs `app e2e / browser journeys`: `tests/e2e`, four user journeys in headless Chromium
  against the app on the sample (home → tracker; the globe shows what the panel counts; the list
  view; no Plotly view; without WebGL a message and a working list), failing on any JS or console error or failed
  request to the app. Third-party requests are blocked, so the tests need no internet. Run locally:
  `uv run --group e2e playwright install chromium` once, then `uv run --group e2e pytest tests/e2e -q`.
  `tests/e2e/test_passes.py` and `test_passes_layout.py` cover the Passes page: its worker against an independent
  predictor (`_passes_reference.py`: Python sgp4 with its own geometry, Sun and shadow), the journeys, that the
  visitor's place is in no request, phone layouts with real touch events, and a list of every control with the test
  that checks it. The browser's clock is set to the sample's date, so results don't depend on the day.
  `tests/e2e/test_viewer.py` runs against the app with the real vendor files (fetched first, into
  `SATTRACK_VENDOR_DIR` if set): globe journeys, parity of the worker's positions with the Python sgp4 library
  (50 m, same failures), the D-027 budget checks a GPU-less runner can make (main-thread ms per frame, first
  positions, heap) on a full-size synthetic catalogue, and no off-site request or unexpected CSP report. Start-up
  (D-042): fixed budgets (bytes and records before the first positions, heap) and, on pull requests, cold visits to
  this branch and the target branch (checked out into `baseline/`, or set `SATTRACK_BASELINE_DIR` locally)
  interleaved and compared phase by phase; both tables go to the CI job summary.
- **Every PR** also runs `app / Heroku build`: the commit is built with Heroku's own buildpack and images, started
  like an Eco dyno on the `tests/app_data` sample, and the pages are checked
  ([`.github/scripts/heroku_build_check.sh`](../.github/scripts/heroku_build_check.sh)).
- **Every merge** that changes app files deploys automatically through `merge.yml`, then checks the live pages
  and that both workers loaded S3 data. Redeploy by hand: Actions → *merge* → *Run workflow* → `force_deploy`.
- `bash test_heroku_deployment.sh` runs the local pre-deploy checks (files, lockfile, app import).

## Known issues

None open. Report problems as GitHub issues.
