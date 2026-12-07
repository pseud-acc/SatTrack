# D-082 Reference data for the pass predictor: IANA time zones pinned; GeoNames not yet pinnable

**Status:** Accepted for the IANA Time Zone Database and the pinning mechanism (owner, 7 Dec 2026: add the time-zone
suggestion; "follow how `vendor/fetch.py` pins and verifies Cesium"); **open** for GeoNames (see below)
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
