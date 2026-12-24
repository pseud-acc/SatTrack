# D-124 Data downloads as URLs, organised by intent

**Status:** Accepted · **Date:** 2026-12-24 · **PRs:** #259 (this record); built in #255 (routes) and #256 (pages)
**Component:** `app/core/data_api.py` (`/data/v1`), `app/core/data_pages.py` (the Data section),
`app/core/list_download.py` (the catalogue CSV), `app/core/fleet_pages.py` (fleet and operator CSVs), the satellite
pages · **Tier:** full (public addresses are a promise once published: D-122 decision 4)

## Context
The Data section's first two designs put downloads in a panel of buttons ("download what you see", "download
everything"), with Object details offered either as a separate dataset (round 4, option A) or as a slice inside the
catalogue (option B). The owner found both cluttered and reframed downloads by what the visitor wants (24 Dec 2026):

> "There's two intents here - a user downloading details for a specific satellite vs. a use downloading details for a
> group of satellites. It should be clear for a user to be able to download (e.g. via API) with a specific link details
> for a given satellite (this is generally the expectation), rather than a generic naming. For a group of satellites,
> similar questions to ask. I think the challenge here is - does the request detail come in the request payload or in
> the url itself. Which is the more standard practice?"

Answer, same day: **"Yes - should go in as URLs."** The owner then picked the page designs from round 5 of the Data
section mocks (https://claude.ai/artifact/CZ5e68rNYhyZvyUTbJqgEU): **dw5-sat B**, a "Get this satellite's data" button
under the satellite page's title that opens the box in place, and **dw5-group B**, "Your link" at the top of the dataset
page's side panel, with Cite and Use in code below it.

Constraints: 512 MB and 2 gunicorn workers (D-063's budgets); the D-122 addresses (`/data/v1/{dataset}/latest|runs|
daily|monthly`) and their citations stay valid; the file's own field and dataset names, no mapping layers (D-010,
D-030, D-122 q2); no new storage or infrastructure.

## Options

**Where the request lives**

| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. Everything in the URL** (path for identity, query string for filters) | The standard for reading data (HTTP GET is safe, cacheable, bookmarkable). A link can be pasted into a paper, a notebook, `curl`, Excel's "From Web", R's `read.csv(url)` or a browser. The citation can carry the exact link. CDN and browser caches work on GET. Works with no script | Long filter sets make long links (browsers and servers accept at least 8 KB; our filters are a few dozen bytes). Every filter needs a stable, documented name | Natural-language search (Phase 6) can answer with a link. CloudFront (D-122 revisit trigger) caches GETs by URL |
| B. Filters in a request payload (POST body, as the tracker's list download does today) | No length limit; the tracker's filter spec (D-033) can be posted as it is | Not linkable, bookmarkable or citable. Not cacheable. Needs a form or code, not a pasted link. POST suggests the request changes something | The tracker's export keeps POST for its long, many-clause specs (unchanged) |
| C. Static files per satellite (`app/copies/.../objects/25544.json` written by the pipeline) | Cheapest to serve; works from any static host | About 33,000 more files a run (ten times that per day with dated copies), against D-122's create-only, list-in-index design; S3 PUT cost and publish time grow with the catalogue | Poor: every new field multiplies files |
| D. Routes that cut one satellite from the dataset in memory (chosen with A) | No new storage; always in step with the dataset it came from; can cite that dataset's dated copy | A lookup per request (measured below) | Same route serves satellite pages' "Get this satellite's data" |

**Filter names**

| Option | For | Against |
|---|---|---|
| **The file's own field names** (`?satellite_constellation_name=Starlink&operational_status=Active`); provisional: the owner has not answered this one, so the recommendation stands until they do | Self-describing; the name in the link is the column in the file and in the dictionary; no mapping layer to keep in step (owner's rule: robust data contracts over speed) | Longer links |
| Short aliases (`?constellation=Starlink&status=Active`) | Shorter, friendlier | A second set of names to document, test and keep stable forever; drifts from the columns |

## Decision

1. **One satellite, by its catalogue number, in the path.** `/data/v1/objects/{satcat_id}.json` and `.csv`: that
   object's catalogue fields and detail fields together, cut from the latest copy. Dated forms follow D-122:
   `/data/v1/objects/{satcat_id}/runs/{YYYY-MM-DDTHHMMZ}.json`, `/daily/{YYYY-MM-DD}.json`, `/monthly/{YYYY-MM}.json`
   (and `.csv`), cut from that dated copy. JSON keeps each dataset's record whole and labelled:
   `{"satcat_id": 25544, "objects": {...}, "object_detail": {...}, "citation_url": ..., "citation": ...}`, so no
   field is renamed and the two `span_m` and `operator_group_name` fields can't collide. The CSV is the tracker's list
   download row for that object (same columns and notes as every catalogue CSV). An unknown number answers 404 with a
   plain message. The citation names the dated copy the record came from.
2. **Named groups as paths.** A fleet or an operator already has a page and a CSV of its satellites
   (`/fleets/{slug}/satellites.csv`, `/fleets/operator/{slug}/satellites.csv`, D-120). They get API forms:
   `/data/v1/fleets/{slug}/satellites.json|csv` and `/data/v1/fleets/operator/{slug}/satellites.json|csv`, the same
   rows. The fleet pages link to them.
3. **Any other group as query filters on the dataset's address.** `/data/v1/objects/latest.csv?…` and
   `/data/v1/objects/latest.json?…`, and the same on every dated address. The filters are the tracker's filterable
   fields (`app/contracts/filter_fields.yml`, D-033) by their own names: `object_type`, `operational_status`,
   `orbit_class`, `owner_country`, `launch_year`, `satellite_constellation_name`, `primary_satellite_system_name`,
   `satellite_system_names`, `mission_category_labels`, `launch_vehicle_brand`, `flag_space_station` (and any field
   later added there). These names are provisional (the owner did not pick between field names and short aliases);
   changing them before the routes are announced costs nothing. Semantics:
   - exact match on the value as the file holds it (case and spelling); a list field matches when the list holds it;
   - the same name twice means either (`?orbit_class=LEO&orbit_class=MEO`); different names must all hold;
   - an empty value selects a gap (`?satellite_constellation_name=` = not in a constellation);
   - an unknown name, or a value that isn't a valid one for a field with fixed values, answers **400** with a plain
     message naming the problem and the accepted names;
   - rows in catalogue order; columns in a fixed order, the same with or without filters.
   The other datasets (close passes, re-entries, history, groups) take filters the same way on the fields their
   dataset page offers as counts.
4. **Pages show the link** (round 5, B and B). The dataset page's side panel starts with **"Your link"**: the exact URL
   for the filter in use, with Copy link, CSV and JSON; Cite and Use in code follow below it. Each satellite's page
   gets a **"Get this satellite's data"** button under its title that opens a box in place with its
   `/data/v1/objects/{satcat_id}` addresses (JSON, CSV, the day's copy) and its citation, each with Copy link. The API page's examples use
   these URLs.
5. **Object details stops being a separate dataset in the Data section.** Its fields come through 1-3 with the
   catalogue's. The dictionary lists them under the Current catalogue (as "Details"), so the catalogue's field count
   is one number everywhere. `/data/v1/object_detail/...` stays (D-122 promised it), but gets no card or page.
6. **No upcoming-launches dataset.** D-118 allows Launch Library 2 data for display with its credit, not as a
   SatTrack download.

## Evidence
Measured 24 Dec 2026 on the 22 Dec live data (32,787 objects) in one app process with everything loaded, as a worker
holds it (Windows, Python 3.12; working-set figures, so compare the change, not the total, with Heroku's RSS):

| Request | Rows | CSV | gzip | Time | Memory added |
|---|---|---|---|---|---|
| One satellite (ISS, 25544) | 1 | under 1 kB | under 1 kB | 6 ms | none measurable |
| Starlink (`satellite_constellation_name=Starlink`) | 11,136 | 8.1 MB | 0.82 MB | 35 ms | about 1 MB |
| Working satellites (`object_type=PAYLOAD&operational_status=Active`) | 16,629 | 11.9 MB | 1.5 MB | 59 ms | about 1 MB |
| One country (`owner_country=United Kingdom`) | 759 | 0.5 MB | 0.06 MB | 35 ms | none measurable |
| Everything | 32,787 | 21.9 MB | 3.3 MB | 38 ms | none measurable |

- Filtered CSVs need nothing held beyond what the app already loads: the tracker's filter table and the list
  download's pre-rendered, compressed CSV blocks (about 3 MB a worker, D-063). The response is streamed block by
  block, so a request holds under 2 MB.
- A satellite's JSON (decision 1) can't come from the CSV blocks (they hold text, not typed records). Streaming the
  compressed dataset files to find one record took 53 ms (objects) and 65 ms (object_detail) for the ISS, and 315 ms
  for a number that isn't there (a full pass). Before building, measure a small in-memory index (catalogue number to
  position in compressed blocks of records, like the list download's) against that budget; expected a few MB a
  worker.
- Dated forms read the dated copy from S3 first (2.7 MB gzip for objects): about the cost of one D-122 dated
  download, under the same download cap.

## Consequences
- New public addresses under `/data/v1`, promised like D-122's (30 days' notice for a breaking change).
- A 400 path with plain messages, and tests that every documented filter name works and every other name is refused.
- The catalogue CSV is the one file for catalogue and detail fields, in every route.
- The tracker's list download keeps its POST form for long specs (unchanged).
- The Data section's "Get this data" panel and the Object details slice (#256, on hold) are rebuilt to this.

## Revisit when
- A filter set people use often exceeds about 2,000 characters (move that use to a POST form, keep GET for the rest).
- A satellite's JSON costs over 100 ms at the 95th percentile, or the index over 10 MB a worker.
- CloudFront arrives (D-122 trigger): cache the GET routes by URL.

## Related
D-010 and D-030 (contract field names), D-033 (filter spec), D-063 (list download), D-118 (upcoming launches),
D-120 (fleet pages), D-122 (dated copies and `/data/v1`); roadmap 5.5.
