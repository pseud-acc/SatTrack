# D-082 Reference data for the pass predictor: IANA time zones pinned; GeoNames not yet pinnable

**Status:** Accepted for the IANA Time Zone Database and the pinning mechanism (owner, 7 Dec 2026: add the time-zone
suggestion; "follow how `vendor/fetch.py` pins and verifies Cesium"); **open** for GeoNames (see below)
**Amended 2026-12-08:** place names from Natural Earth instead of GeoNames, and all three reference files published by the pipeline as app data (see the end)
**Date:** 2026-12-07 · **PRs:** (this PR)
**Component:** `vendor/cesium.lock`, `vendor/fetch.py`, `static/vendor/`, the Passes page's location screen
**Tier:** full (new data sources and a new build-time host)

## Context
The owner chose (7 Dec 2026) a "Rough guess from your time zone" and place names "near <town>" with big-city chips:
"IANA for the time-zone suggestion, plus GeoNames cities15000 for names and chips, credited". Both are new data
sources. The brief: "a pinned version and hash; fetched at build; git-ignored; nothing committed that the project
rules forbid" and "If GeoNames can't be fetched reproducibly with a hash, stop and report the options."

CLAUDE.md: take data only from its original publishers; no data committed to the repo.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **`[[data]]` entries in `vendor/cesium.lock`: one versioned file from the publisher's host, pinned by SHA-256, turned into a small JSON file by a named transform in `vendor/fetch.py`** | Same lock, cache, manifest, start-up check and serving as Cesium (D-014); the download is never served; a wrong hash fails the build and keeps the live release | A new host per publisher in the build | WMM (Look now, D-083) and McCants magnitudes use the same mechanism |
| Commit the trimmed files | No build-time fetch | "No data is ever committed"; unreviewable diffs | – |
| Fetch in the browser from the publisher | Nothing to build | An outside host at run time: breaks the CSP and tells the publisher who visits | – |

## Decision
1. **Mechanism.** A `[[data]]` entry has `name`, `version`, `url` (HTTPS, a host in `DATA_HOSTS`, and the address
   must contain the version), `sha256`, `licence`, `dest` (a folder name containing the version) and `transform`.
   `vendor/fetch.py` downloads it (or reuses a cached copy that still matches), checks the SHA-256, runs the
   transform and writes its output into `static/vendor/<dest>/` with Brotli and gzip copies and manifest entries.
   The app serves it like any vendor file (immutable, a year). The page config names a file only if the manifest has
   it.
2. **IANA Time Zone Database 2026f**, `https://data.iana.org/time-zones/releases/tzdata2026f.tar.gz`, public domain.
   Transform `tz_zones`: `zone1970.tab` and `zone.tab` (zone.tab's one-country rows win) give each zone's principal
   place (the last part of the zone's name), country code and coordinates rounded to 0.01°; names in `backward` that
   aren't in the tables get the entry of the zone they link to. 549 names, 48.9 kB (7.9 kB Brotli).
3. **GeoNames cities15000: not pinned.** GeoNames publishes one address,
   `https://download.geonames.org/export/dump/cities15000.zip`, and rewrites it daily (Last-Modified 6 Dec 2026 when
   checked on 7 Dec). There is no versioned or dated file, so a hash pinned today fails tomorrow's build. Per the
   brief this stops here for the owner's choice. What is built and tested so the choice is a few lines of lock:
   the transform `geonames_cities` (name, country, latitude, longitude, population; the most populous first), the
   page's "near <town>" naming and big-city chips (the six most populous places of the time zone's country), and
   their tests with a stand-in file. With no file in the build the page shows coordinates, and the time zone's place
   by its IANA name; nothing else changes.

## Options for GeoNames (for the owner)
| Option | Reproducible with a hash | Original publisher | Notes |
|---|---|---|---|
| A. Internet Archive snapshot of GeoNames' own file (`web.archive.org/web/20261122185603id_/…/cities15000.zip`) | Yes (checked: 3,369,104 bytes, sha256 `a15729cf…f4da1`) | GeoNames' bytes, served by the archive | A build-time dependency on archive.org; a refresh means choosing a newer snapshot |
| B. An npm package that repackages the list | Yes | No: a third party's compilation | Against the "original publishers" rule without a recorded exception |
| C. Keep a dated copy in the project's S3 bucket, fetched by the build | Yes | GeoNames' bytes, our copy | Needs AWS and build changes: the owner's go-ahead |
| D. Commit the trimmed file (3.1 MB, 0.47 MB Brotli) | Yes | – | Against "no data committed" |
| E. Natural Earth populated places instead (versioned on GitHub, public domain, about 7,300 places) | Yes | Yes | The owner's "safe middle choice"; a tap in a small town names a farther city |
| F. No place names | – | – | What ships today |

Measured with option A's file: 34,249 places; the trimmed JSON is 3.1 MB (474 kB Brotli) as self-describing records,
or 1.3 MB (430 kB Brotli) as arrays. The records form is kept (robust contracts over speed; 10% more on the wire).

## Evidence
- `python vendor/fetch.py` on 7 Dec 2026: tzdata 2026f downloaded (483,310 bytes), verified, 1 file written.
- `tests/app/test_vendor_fetch.py`: a data file is verified, transformed, listed and cached; a wrong hash fails the
  build and leaves nothing behind; an unversioned address or unknown transform is refused; only `DATA_HOSTS` over
  HTTPS; the committed lock pins tzdata from `data.iana.org`; both transforms on synthetic files.

## Consequences
- The Heroku build contacts `data.iana.org` when its cache is cold. An outage fails the build; the live release
  stays (as for npm, D-014).
- Editing `vendor/cesium.lock` invalidates every existing `static/vendor` folder: run `python vendor/fetch.py`.
- The time-zone guess is rough by design: a UK device is offered London. The page labels it so.
- Credits: the Sources page credits the IANA database. A GeoNames credit ("GeoNames", CC BY 4.0) goes on the Sources
  page and in the FAQ in the PR that pins the list; until then neither page claims it.

## Revisit when
- The owner chooses a GeoNames option (add the lock entry, the host and the credit).
- IANA publishes a release that changes a zone's place: bump the entry (yearly is enough).
- `data.iana.org` outages fail builds more than occasionally.
- Slug size nears Heroku's limit (D-014): the place list is the largest of these files.

## Related
D-008, D-014, D-038, D-041, D-081, D-083 (which adds NOAA's World Magnetic Model by this mechanism); CLAUDE.md
"Security and data".

## Amended 2026-12-08: Natural Earth for place names; all three files are app data from the pipeline
**Status of this amendment:** Accepted (owner). Two decisions:
1. 7 Dec 2026, place names from Natural Earth instead of GeoNames (option E above): "Yes - queue Natural Earth after
   #133 and #134".
2. 8 Dec 2026, on where the files come from: "Can it not be stored in S3 - feels like this is a dataset, no data
   should be stored as code". The owner chose to move **all three** reference files (IANA time zones, Natural Earth's
   places, NOAA's World Magnetic Model of D-083) from the build-time `[[data]]` entries to the pipeline → S3 path that
   objects.json takes, in one PR.

This replaces Decision points 1 and 3 above (the `[[data]]` mechanism in `vendor/cesium.lock` and `vendor/fetch.py`,
and GeoNames' open status). The choice of the IANA database and its transform (point 2) stand, as does the "take
data only from its original publisher, pinned by version and SHA-256" rule; only where the pin lives and who
fetches it change. `vendor/cesium.lock` pins code only again (Cesium, satellite.js).

**How it works now.**
- *Pins:* `pipeline/ingestion/sattrack_ingest/config.py`, `REFERENCE_FILES`: per dataset the publisher, title,
  version, HTTPS address naming the version, SHA-256, licence and credit link. Hosts allowed: `REFERENCE_HOSTS`
  (`data.iana.org`, `raw.githubusercontent.com`, `www.ncei.noaa.gov`).
- *Ingest* (`sattrack_ingest/reference_data.py`, stage `ingest:reference`, holds no dbt unit): the warehouse keeps
  each publisher's file as downloaded (schema `reference_data`, table `source_file`, one row per dataset with its
  version, address, SHA-256 and the run that fetched it). A pin whose version, address and hash match the stored row
  makes no request. Otherwise the file is downloaded once, checked against the pin's SHA-256 and read by its transform;
  only then does it replace the row. A network error, a wrong hash or an unreadable file keeps the row that is there
  (the last good version) and reports the stage as `warn`; the next run tries again. The warehouse travels from run to
  run through `infra/state/sattrack_state.py` (pull/push), which is why the stored copy lives there: the runner starts
  with no app files. About 2.1 MB of the DuckDB file (measured).
- *Export* (`scripts/export_app_csvs.py`): the stored files become the datasets `zones`, `places` and `wmm`: the usual
  envelope (dataset, schema, count, generated_at, run_id, key, attribution, caution `null`) plus a `source` block
  (publisher, title, version, url, sha256, licence, homepage), and for `wmm` a `model` block (name, epoch, released,
  valid_until, degree). Each is validated against its new contract in `app/contracts/` (key unique and sorted) and
  written as `<name>.json.br/.gz`; the manifest entry carries `source_version`, `source_sha256` and `source_url`. They
  are optional like the re-entry datasets: missing or failing, one is left out and named in `skipped_datasets`.
- *Publish:* unchanged. `sattrack_state.py push` already uploads every file the export's manifest lists under `app/`
  and names them in `app/current.json`; the pipeline role's `app/*` permission covers them. No workflow, IAM or
  infrastructure change.
- *App:* loads them at start-up and on a data reload like every listed dataset (`SATTRACK_APP_DATA_DIR` locally) and
  serves them at `/data/zones.json`, `/data/places.json` and `/data/wmm.json` with objects.json's compression and
  caching (Brotli or gzip as published, ETag, `no-cache`). `passes_config` names a route only when the dataset is
  loaded: without `zones` there is no time-zone guess, without `places` places show coordinates and no chips, and
  without `wmm` Look now uses the compass's magnetic north and says so.

**Natural Earth's file.** 1:10m Populated Places, "simple" variant, release **v5.1.2** (tagged 13 May 2022, commit
`f1890d9f`), from Natural Earth's own repository at the release tag:
`https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_populated_places_simple.geojson`,
4,932,147 bytes, sha256 `fd3fa867a320cbd5c5b6bb5bc550afeec2939fb2cef688e508007282a55ac42f`, public domain
(naturalearthdata.com terms of use). Two downloads on 8 Dec 2026 gave the same hash.

| Address considered | Versioned | Notes |
|---|---|---|
| **Natural Earth's repository at the release tag (raw.githubusercontent.com)** | Yes: the tag is in the address | A moved tag would fail the hash check and keep the last good copy, never change the data |
| naciscdn.org (Natural Earth's download CDN) | No: `/naturalearth/10m/cultural/ne_10m_populated_places_simple.zip` names no version | A new release would change the bytes behind the address |
| The repository's release archive (`archive/refs/tags/v5.1.2.zip`) | Yes | The whole repository (every scale and format) for one 5 MB file |
| The full `ne_10m_populated_places` (19.4 MB) | Yes | Same places; its extra fields (names in other languages, ranks) are not needed |

Records (`places`, key `ne_id`): `ne_id`, `name`, `country` (its `iso_a2`; `null` where it gives `-99`), `latitude`
and `longitude` (the feature's point rounded to 0.01°; not the older `latitude`/`longitude` attributes, which differ by
over 0.1° for 98 places: Lisburn's attribute is 6.67° W, its point 6.05° W) and `population` (`pop_max`, the larger of
the city and its urban area; 0 for the 10 places without one). 7,342 places in 225 countries and territories with an
ISO code; 12 have none (Somaliland 7, Kosovo 3, Northern Cyprus 2): named, never offered as chips. 800 kB as JSON,
120 kB Brotli, 160 kB gzip. The page sorts a country's places by population for the six chips.

**The other two.** `zones`: tzdata 2026f as before, 549 zone names, key `zone`, 8.2 kB Brotli. `wmm`: NOAA's
`WMM2025COF.zip` (42,887 bytes, sha256 `2e765693…af460d03`, as D-083 pinned it), 90 coefficients, key `[n, m]`,
1.2 kB Brotli.

**The owner's answers on the Natural Earth build (8 Dec 2026, all "Yes").** Keep Natural Earth's coarse coverage
(51.20° N 0.50° W in Surrey is "near London", 42 km; Guildford is not listed; more than 100 km from any listed place
shows coordinates); "near London" for the time-zone guess; the calendar title "<satellite> passes near <town>" for a
named place ("passes over <city>" for a chip); six chips, without the places that have no ISO code.

**Options weighed for where the files come from (8 Dec 2026).**
| Option | For | Against |
|---|---|---|
| **Pipeline → S3 app data (chosen)** | Data is data: versioned and published with the rest, checked against a contract, credited in the file itself; the Heroku build no longer contacts three publishers; a failed fetch keeps the last good copy instead of failing a deploy | ~2 MB more in the warehouse; a new pin goes live with the next pipeline run, not the next deploy; the reference data depends on the pipeline like objects.json does |
| Build-time `[[data]]` entries (as built on 7 Dec) | Fewer moving parts; a pin and its code change ship together | "No data should be stored as code" (owner); the build depends on three outside hosts |
| Store only the trimmed JSON in the warehouse | Smaller (~0.2 MB) | A transform change would need a new download; the original file is the evidence the hash pins |

**Consequences.** The first pipeline run after merge downloads the three files (5.5 MB in all), later runs make no
request until a pin changes. Until that run publishes them the live site has no time-zone guess, place names or
true-north correction: the page leaves them out and Look now says it uses magnetic north. Upgrading a file is a pin
change in `config.py` (version, url and sha256 together), live after the next run. `vendor/fetch.py` contacts only the
npm registry again.

**Evidence.** `pipeline/ingestion/tests/test_reference_data.py`: the committed pins (exact addresses and hashes, HTTPS
on the listed hosts); a good hash is stored with its version; an unchanged pin makes no request; a bad hash, a network
error or an unreadable file keeps the last good copy (or stores nothing on a first run) and warns; the three transforms.
`test_export_app_csvs.py`: the three datasets are published with their source and pass their contracts; one not
fetched yet or failing its contract is left out alone. App: `tests/app/test_passes.py` (served from `/data/` with
ETag and `no-cache`, the sample files meet their contracts, the page renders without them). E2E: the time-zone guess,
"near <town>" against plain Python over the sample file, the UK chips, NOAA's test values through the dataset, Look
now without the model, no new host and no CSP report. The real files run through the pipeline's code on 8 Dec 2026:
549 zones, 7,342 places, 90 coefficients, every record valid.

**Revisit when.** Natural Earth publishes a new release, IANA a release that changes a zone's place, NOAA WMM2030
(due before 2030.0): change the pin. Visitors or the owner want finer place names (GeoNames options A or C above, now
through the same pipeline step). The warehouse's size matters for the run's pull and push.
