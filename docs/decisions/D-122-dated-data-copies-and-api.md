# D-122 Dated data copies and the open JSON API under /data/v1

**Status:** Accepted, 24 Dec 2026 (owner's picks on the review page, round 1: q1 B, q2 to q7 A; with the data
workbench answers of 23 Dec 2026). CelesTrak's usage policy was read the same day (q1's condition met): it is an access
policy that neither permits nor forbids republishing, so CelesTrak-derived names go into v1 with the existing credit · **Amended:** 2026-12-24, every copy kept for good (see "Amendment") · **Date:** 2026-12-24 · **PRs:** #246 (record only; no code)
**Component:** `infra/state/sattrack_state.py` (the publish step), `pipeline/scripts/export_app_csvs.py` (the
envelope's citation), `app/core/data_files.py` and a new `/data/v1` route module, `app/contracts/` (D-010 envelope),
`infra/aws/sattrack-core.yaml` (one lifecycle rule) · **Tier:** full (public addresses people will cite are
promises: once published they cannot be withdrawn without breaking citations; retention and the bucket layout are
hard to change after copies accrue)

## Context
The owner wants SatTrack's data to be downloadable and citable: a Data section with a clear entry point, an open JSON
API, and dated copies so a citation points at the exact data someone used (roadmap 7.24, data workbench rounds 1 to 3,
23 Dec 2026; mocks: [round 3 API page](https://claude.ai/artifact/DUiezFNXZvzpCxVXzDkZP9), research:
[data workbench](https://claude.ai/artifact/HzMUftqnmf59oLWDZd1M8u)).

Today (main at `3f91741`, 24 Dec 2026):
- The pipeline publishes every app file to fixed keys under `app/` in the private bucket and writes `app/current.json`
  last, pinning each file's S3 VersionId and SHA-256 (D-010, D-069). The app loads the files it serves into memory at
  start-up and on reload (D-069 worker restart) and serves `/data/<name>.json` with Brotli/gzip negotiation, an ETag
  and `no-cache` (D-012, `app/core/data_files.py`).
- Superseded `app/` versions are kept for `RollbackDays` (30, `infra/aws/sattrack-core.yaml`, rule
  `app-rollback-window`), then expire. Nobody but the admin may list versions. So **S3 versions cannot be the dated
  copies**: they vanish after 30 days and are not addressable without the version id.
- Two precedents for files read from S3 on demand: per-object orbit history (D-102, D-106; 8 MB cache per worker) and
  close-pass day files (D-111: create-only day files uploaded before the pointer, an index dataset in the pointer
  names each file's SHA-256, a record of what is published kept under `warehouse/`, and "hold back only the history"
  when the files and the index disagree).
- The Full history (`satellite_lifecycle`, D-086 as built in #241) is 139 MB of JSON, 1.81 MB Brotli, 4.13 MB gzip; the
  app serves it and never parses it.
- The bucket is private (public access block on, a bucket policy denying object access to all but the pipeline role,
  the app reader and the admin). The pipeline role may `PutObject` under `app/*` but has no delete; the app reader
  may `GetObject`/`GetObjectVersion` under `app/*` only.
- Constraints: unattended and deterministic, fail closed and keep the last good data (CLAUDE.md); no AWS, Heroku or
  GitHub change without the owner's go; Space-Track fields cite "USSPACECOM via Space-Track.org" with the conjunction
  caution; GCAT is CC BY; CelesTrak's group lists are the first recorded exception (D-008, D-026), credited.
- The dyno: Eco, 512 MB, 2 gunicorn workers × 8 threads (D-068). Last measured total 449 MB at rest (D-069, 30 Nov
  2026); since then #241 adds about 16 MB per dyno, D-102's caches up to 16 MB and D-111's up to 8 MB.

## Decisions so far (owner, data workbench, 23 Dec 2026)
1. **Dataset pages under Data** (round 1 pick A), with "a clear easy access entry point for anyone interested in
   downloading data".
2. **The API is open static JSON files with no key:** "keep files open with no key. Maybe bulk downloads in future may
   need a (paid) key".
3. **JSON only for the API;** "csvs are clickable downloads".
4. **Retention:** `latest` always; per-run copies for 7 days; one copy per day kept indefinitely ("Yes - keep
   indefinitely"); the first of each month kept for good.
5. **Every JSON carries a ready-made "cite as" line with its own dated address** ("Yes - have cite as").
6. **Address patterns as mocked:** `/data/v1/{dataset}/latest.json`, `/data/v1/{dataset}/runs/{YYYY-MM-DDTHHMMZ}.json`,
   `/data/v1/{dataset}/daily/{YYYY-MM-DD}.json`, `/data/v1/{dataset}/monthly/{YYYY-MM}.json`.
7. **Full history (`satellite_lifecycle`) has daily copies only,** no per-run copies.
8. **CelesTrak group names go into bulk files and the API only once CelesTrak's usage policy has been read.**
9. **Bulk files may move to S3 + CDN** if load measurements show trouble (an infra change: the owner's go).

## CelesTrak usage policy: read 24 Dec 2026
**First attempt (24 Dec 2026):** every request to celestrak.org from this machine timed out (`usage-policy.php`,
`webmaster.php`, `columns/`), so the record first said "unread" and the owner chose to hold the API until it was read
(q1 B, below).

**Read later the same day** (the owner pasted the full text, and a fetch then succeeded):
[`https://celestrak.org/usage-policy.php`](https://celestrak.org/usage-policy.php), "by Dr. T.S. Kelso, 2026 May 15,
Updated 2026 Nov 16". It is **an access policy only**. It neither permits nor forbids republishing CelesTrak data or its
group names and memberships, and it states no attribution requirement and no commercial restriction. What it asks of
clients:
- request compressed responses (gzip or Brotli);
- download only once per update (GP data every 2 hours; SupGP no more often than every 2 hours; directory listings at
  most once an hour);
- use `FORMAT=csv`;
- stop immediately on any non-200 answer and report it to a human; on 500 or 503, stop for at least 15 minutes.

Its banner notes that 5-digit catalogue numbers ran out on 2026-07-11, and that `FORMAT=tle` and the legacy URLs now
answer 404 or 301. The pipeline already meets every request: it fetches `gp.php?GROUP=...&FORMAT=csv` and
`sup-gp.php?...&FORMAT=csv` with gzip, once per update (D-008), and stops on any non-200 (`celestrak.Refused`).

**So decision 8's condition is met.** The owner's rule (23 Dec 2026) was CelesTrak names in bulk files and the API
"once its usage policy has been read". The policy has been read and puts no restriction on republishing, so v1 carries
the CelesTrak-derived names: the `groupings` dataset; `satellite_constellation_name`, `primary_satellite_system_name`,
`satellite_system_names` and `flag_space_station` in `objects`; and the programme display name in `satellite_lifecycle`.
Each carries the existing credit "Constellation groups: CelesTrak (Dr T.S. Kelso)" (D-026), which is already in each
envelope's `attribution` and so in its citation line. q1's hold is lifted; nothing waits on it.

## Operations (what has to happen for each copy)
1. **Export** (`export_app_csvs.py`, each run): every dataset's envelope gains the citation (below); nothing else
   changes. The run's address timestamp is the run id's minute (`run_2026-12-22T151829Z` → `2026-12-22T1518Z`).
2. **Publish** (`sattrack_state.py publish_app`, after the export's checks, before the pointer): upload this run's
   copies **create-only** (`If-None-Match: *`, as `raw_history/` and the close-pass day files already do), record each
   copy's S3 ETag and SHA-256, build the copies index (a small dataset), then write the pointer naming the index, then
   the published record under `warehouse/` (the pipeline role cannot read `app/`, D-111).
3. **Day copy:** the first run whose run id falls on a UTC day and whose copies are written becomes that day's kept
   copy. Normally the 03:17 run (D-078 schedule 03:17, 09:17, 15:17, 21:17 UTC), which is also usually the run that
   fetches GCAT (20-hour guard). A day where every run failed has no day copy; it is never filled with another day's
   data. `monthly/{YYYY-MM}` is the first day copy of the month.
4. **Expiry:** per-run copies older than 7 days are deleted by an S3 lifecycle rule (the pipeline role has no delete,
   by design). The index drops them on the same rule.
5. **Serve** (app): `latest` from memory (the bytes `/data/<name>.json` already serves); dated copies read from S3 on
   request, streamed, checked against the index.

## Measurements (24 Dec 2026; no AWS calls)
**Sizes per copy** from the live run `run_2026-12-22T151829Z` (local copy `%LOCALAPPDATA%/sattrack-data/app-live-2026-12-22`;
the 20 Dec copy agrees within 1 %, except close passes, 7 % smaller on 22 Dec); `satellite_lifecycle` from D-086 as
built (#241, 21 Dec build). Every dataset's records changed between 20 and 22 Dec (record hashes compared), groupings
included (its counts move), so there is nothing to save by skipping unchanged copies.

| Dataset (envelope name) | Mock name | Records | Brotli | gzip | JSON | Copies |
|---|---|---|---|---|---|---|
| `objects` | current | 32,787 | 1.77 MB | 2.73 MB | 33.0 MB | per run + day |
| `object_detail` | current_details | 32,787 | 0.72 MB | 1.48 MB | 43.9 MB | per run + day |
| `satellite_lifecycle` | history | 71,886 | 1.81 MB | 4.13 MB | 139 MB | day only (decision 7) |
| `close_passes` | close_passes | 1,226 | 166 KB | 245 KB | 1.8 MB | per run + day |
| `reentry_predictions` | reentry_predictions | 182 | 5 KB | 7 KB | 81 KB | per run + day |
| `reentries_recent` | reentries_recent | 1,368 | 37 KB | 51 KB | 0.97 MB | per run + day |
| `recent_manoeuvres` | recent_manoeuvres | (D-106) | 64 KB | 97 KB | 1.07 MB | per run + day |
| `history_yearly` | history_yearly | 24,178 | 66 KB | 113 KB | 3.4 MB | per run + day |
| `groupings` | groupings | 31 | 2.5 KB | 3.1 KB | 20 KB | per run + day (CelesTrak: on hold) |

- **One run's copies** (8 datasets, both encodings): 2.84 MB Brotli + 4.73 MB gzip = **7.6 MB**. **One day copy**
  (9 datasets): 4.65 + 8.86 = **13.5 MB**. Kept in one encoding only: Brotli 4.65 MB a day, gzip 8.86 MB a day.
- **Copies per dataset per year:** per run 1,460 written (4 a day), about 28 alive at any time; day copies 365, kept;
  monthly 12, no extra bytes (the month's first day copy).
- **Storage:** day copies **4.9 GB a year** (both encodings; 1.7 GB Brotli only); per-run copies standing at about
  0.2 GB. End of year 1 about 5.1 GB; after 5 years about 25 GB, more as the catalogue grows (objects +15 % in 2026).
  At S3 Standard's price of about $0.023 to $0.025 per GB-month (first 50 TB;
  [AWS S3 pricing](https://aws.amazon.com/s3/pricing/); the page did not render the Ireland storage line when fetched
  on 24 Dec, so this is the published US East figure with a margin): **about $0.12 a month at the end of year 1,
  about $0.60 a month after 5 years.** Keeping every per-run copy for good instead would add 11 GB a year (about $0.25
  a month more per year kept). Requests: about 70 create-only PUTs a day (16 per run, the index and the record),
  ~26,000 a year, about $0.13 a year. The account's budget alert is $5 a month.
- **Publish time added per run:** 7.6 MB more upload (13.5 MB on the day-copy run) in 16 to 18 extra PUTs. Not
  measured on the runner (D-106 also left runner-to-S3 transfer unmeasured); estimated 1 to 3 s. No compression is
  added: the copies are the bytes the export already made. (If day copies had to carry a different citation from the
  run's file, the export would have to compress a second variant once a day: on the laptop Brotli 11 took 89 s for
  `objects`, 54 s for `object_detail`, 6 s for `close_passes`; gzip 9 under 8 s.)
- **What D-069 already gives:** exact, checksummed versions of the latest files for 30 days, readable by the app
  reader by version id, listable only by the admin. Raising `RollbackDays` to "for ever" would not do: the parameter is
  shared with `warehouse/`, `state/` and `reports/`, so every warehouse DuckDB version would be kept too, and versions
  still have no readable address. **Day copies must be real objects with their own keys.**
- **Serving from Heroku:** network bandwidth is soft-limited at **2 TB per app per month**; the router buffers 1 MB per
  response, needs a first byte within 30 s and then a byte every 55 s
  ([Heroku limits](https://devcenter.heroku.com/articles/limits), read 24 Dec 2026). A gzip download of `objects` is
  2.7 MB: 1,000 a day is 82 GB a month, 4 % of the soft limit. The risk is uncompressed downloads: a client that sends
  no `Accept-Encoding` (plain `curl`) gets 33 MB for `objects` and 139 MB for `satellite_lifecycle`; 1,000 such
  history downloads a month is 139 GB. Each download holds one of the dyno's 16 threads for its duration (D-012).
- **S3 behind the app:** S3 to a service in the same region is not charged for transfer (AWS S3 pricing; the dyno is
  in the EU region with the bucket, D-069); GETs about $0.0004 per 1,000 (a million dated reads: $0.40).
- **S3 + CloudFront:** S3 to the internet directly is $0.09 per GB from Ireland after the 100 GB a month AWS-wide free
  allowance. CloudFront's flat-rate plans ([CloudFront pricing](https://aws.amazon.com/cloudfront/pricing/), read 24 Dec
  2026): Free $0 a month with 1 million requests and 100 GB; Pro $15 with 10 million requests and 50 TB; "no overage
  charges". Dated copies never change, so they cache for ever at the edge.
- **Memory:** reading a dated copy into memory to check it would cost up to 4.2 MB per request (the `satellite_lifecycle`
  gzip copy); 16 threads at once would be 67 MB, more than the dyno's remaining headroom. Streaming the S3 body in
  64 KB chunks keeps it to about 1 MB per dyno. The copies index: about 400 entries per dataset per year (365 day
  copies plus 28 live runs), about 0.7 MB of JSON a year for all nine datasets, about 70 KB gzip.

## Options

### 1. Where the dated copies live
| Option | For | Against | Reversibility | Cost | Robustness, unattended |
|---|---|---|---|---|---|
| **A. S3 objects under `app/copies/v1/` in the existing bucket (recommended)** | No IAM change: the pipeline role writes `app/*`, the app reader reads `app/*`; bucket stays private; same encryption, versioning and budget | One lifecycle rule to add (infra, owner's go) | High: objects can be copied elsewhere later; addresses are the app's, not S3's | ~$0.12/month after a year | Create-only writes; no delete permission; S3 durability |
| B. S3 object versions of the latest keys (D-069) | Nothing new to write | Expire at 30 days; no address; listing needs admin | — | — | Cannot meet "kept indefinitely" |
| C. The dyno's disk or memory | No S3 reads | Disk is lost on every restart; memory far over budget (13.5 MB a day) | — | — | Fails |
| D. A second, public bucket | Simple static hosting | A public bucket is a new resource and a new exposure; $0.09/GB egress; no cache; addresses tied to S3 | Low: cited URLs would be S3's | Egress grows with use | OK |
| E. Commit copies to a git repository | Free hosting | CLAUDE.md: no data is ever committed; repo size grows by GBs | — | — | Rejected by rule |

**Key layout within A.** S3 lifecycle rules match a key prefix (or tags, which would need `s3:PutObjectTagging` for the
pipeline role), not a pattern in the middle of a key, so the layout puts the retention class first:
`app/copies/v1/runs/{dataset}/{YYYY-MM-DDTHHMMZ}.json.{br,gz}` (expire after 7 days) and
`app/copies/v1/kept/{dataset}/{YYYY-MM-DDTHHMMZ}.json.{br,gz}` (never expire). The day's first run writes its copies to
`kept/` instead of `runs/`, so nothing is stored twice. The public addresses are mapped to keys through the index; the
S3 layout never appears in a URL, so it can change without breaking a citation.

**Both encodings or one.** Keeping Brotli and gzip (as `latest` does) costs 4.9 GB a year instead of 1.7 GB (Brotli
only) or 3.2 GB (gzip only). Brotli only would make every client without Brotli (Python `requests` without the brotli
package, most scripts) get a decompressed 33 MB or 139 MB body from the dyno; gzip only would roughly double the bytes
sent to browsers. Recommended: both (about $0.07 a month more per year kept).

### 2. Who writes them, and atomicity with the pointer
| Option | For | Against |
|---|---|---|
| **A. The publish step in `sattrack_state.py`, before the pointer, D-111's pattern (recommended)** | One actor, one place; copies exist before the index that names them, so the app never serves an index naming a missing copy; reuses `put_file(create_only=True)`, the published record and "hold back only this part" | The publish step grows again (it already handles the CSVs, datasets, close-pass history and orbit history) |
| B. After the pointer, as a separate step | The latest data goes live first | The index then lags the pointer, or names copies not yet written |
| C. An S3 event and a Lambda that copies each new version | Decoupled | New infra (Lambda, IAM, event wiring); a second actor writing `app/`; harder to test locally |
| D. A separate scheduled workflow | Decoupled | A second actor and schedule; copies would not match runs exactly |

**Failure rules (recommended):** if any copy for this run fails to upload or an object with that key already exists
with other bytes, **only the copies are held back**: the index stays the previous one, the run's latest data goes live
as today, and the log says so. A copy is never overwritten and never left half-listed. If the held-back run was to be
the day copy, the next run that day becomes it. The published record (`warehouse/data_copies_published.json`, written
after the pointer) lets the next run rebuild the index without reading `app/`. Server-side `CopyObject` from the version
just written would avoid re-uploading, but whether it honours `If-None-Match` must be checked in the build; if not,
`put_file(create_only=True)` stays.

### 3. How copies are served
| Option | For | Against | Reversibility | Cost |
|---|---|---|---|---|
| **A. App routes: `latest` from memory; dated copies streamed from S3, checked with `If-Match` on the ETag the index recorded (recommended now)** | No infra beyond the lifecycle rule; the S3 read is in-region (free transfer); `If-Match` makes S3 refuse a copy that is not the one the index names, so a mismatch is a 503, never wrong data; constant memory | Uses Heroku bandwidth (2 TB soft) and dyno threads | High: the addresses are the app's; moving later is a redirect | GETs only |
| B. App redirects dated copies to a short-lived presigned S3 link | Offloads bytes from the dyno | D-012 rejected short-lived links (CORS on the private bucket, links tied to the reader key); $0.09/GB egress after 100 GB; no edge cache | High | Egress |
| C. CloudFront in front of `app/copies/` (Origin Access Control), app redirects dated copies to it (decision 9's path) | Bytes and threads off the dyno; immutable copies cache for ever; Free plan $0 up to 100 GB and 1 M requests a month | New distribution and a bucket-policy exception (the current deny names principals; CloudFront needs a service-principal condition); a custom domain needs DNS and a certificate, else a `cloudfront.net` host | High if citations stay on `www.sattrackapp.com` and only redirect | $0 to $15 a month |
| D. Public bucket website | — | As option 1D | Low | Egress |

Recommended: **A now, C as the agreed path** when a revisit trigger below fires. Because citations always name
`https://www.sattrackapp.com/data/v1/...`, moving to C is a redirect, not a change of address.

Headers: dated copies `Cache-Control: public, max-age=31536000, immutable` (their bytes never change), ETag = SHA-256;
`latest` `no-cache` with ETag, as today. Encoding negotiation as `/data/<name>.json` (D-012).

### 4. How `/data/v1` relates to today's `/data/<name>.json`
| Option | For | Against |
|---|---|---|
| **A. Keep `/data/<name>.json` exactly as is (the pages use it); `/data/v1/{dataset}/latest.json` serves the same bytes from the same memory (recommended)** | Nothing breaks; one copy in memory; same ETag on both addresses | Two addresses for the same file (documented: `/data/v1` is the public promise, `/data/<name>.json` is the site's own) |
| B. Redirect the old addresses to `/data/v1` | One address | An extra round trip on every page load; ties the pages to the public API's naming |
| C. Retire the old addresses | Tidy | Breaks anyone already using them (the satellite pages link them) |

**Dataset names in the URL.** The mock used friendlier names (`current`, `current_details`, `history`). The robust
choice is the envelope's own name (`objects`, `object_detail`, `satellite_lifecycle`, ...): a file's address and its
`dataset` field then always agree, with no mapping table (owner rule: self-describing records, no lookup layers); the
Data pages give each dataset its plain title. Owner, 24 Dec 2026 (q2 A): the envelope's names.

### 5. Immutability
| Option | For | Against |
|---|---|---|
| **A. Create-only writes, no delete permission for the pipeline role, versioning on, a 1-day noncurrent rule on `app/copies/` so a mistaken overwrite by the admin is caught but not kept (recommended)** | Already how `orbit_history/` is protected (D-087); no new AWS feature | The admin could still delete (as for everything in the bucket) |
| B. S3 Object Lock (governance or compliance mode) on the copies | Even the admin cannot delete within the retention | Must be enabled on the bucket (an infra change); compliance mode cannot be undone, governance needs special permission to bypass; a mistake in a retention setting is permanent |

### 6. The "cite as" line (decision 5)
Each envelope gains two fields built from what the envelope already holds (no new source wording):
`citation_url` (the copy's own dated address) and `citation` (one line). Example for `objects`:

> SatTrack (2026). objects, run 2026-12-22T1518Z [data set]. https://www.sattrackapp.com/data/v1/objects/runs/2026-12-22T1518Z.json.
> Orbital data: USSPACECOM via Space-Track.org. Launch, owner and mission details: GCAT (J. McDowell, planet4589.org),
> CC BY 4.0. Constellation groups: CelesTrak (Dr T.S. Kelso). Public element sets must not be used for conjunction
> (collision) assessment.

The credits are the envelope's `attribution` list in order and its `caution` when not null (so `satellite_lifecycle`,
with no Space-Track field, carries no caution, and `groupings` none). Adding the fields changes the D-010 envelope: every
contract in `app/contracts/` and D-069's envelope check take them.

Which address a file names:
| Option | For | Against |
|---|---|---|
| **A. Its run address, always; byte-identical copies (recommended)** | `latest`, the run copy and the day copy are the same bytes, so no second compression (0 s); the run address of a day's kept run stays valid for good (served from `kept/`) | A run that is not the day's copy has an address that lives 7 days: after that it answers **410 Gone** with a small JSON body naming that day's kept copy (`daily/{date}`), so a citation never dead-ends silently |
| B. Day copies name `daily/{date}`, other runs their run address | The day copy's citation reads as a day | The day copy differs from the run's file: a second Brotli 11 compression once a day (about 150 s on the laptop for the three big files) and two SHA-256s for one run |
| C. Keep every per-run copy for good, and cite the run address | Every citation stays valid with no 410 path; no lifecycle rule at all (no infra change) | Reverses decision 4's 7 days; +11 GB a year (about $0.25 a month more per year) |

`satellite_lifecycle` has day copies only (decision 7), so its citation names `daily/{date}`; its later runs that day
hold the same GCAT records (GCAT and CelesTrak are fetched once a day) under a different `run_id`.

### 7. Versioned schema and change policy
`v1` names the address scheme and the envelope. Each dataset already carries its own `schema` number (D-010; e.g.
`objects` is at 5). Recommended policy, stated on the API page:
- **Additive changes** (a new field, a new dataset) at any time, with the dataset's schema number raised.
- **Breaking changes** (a field renamed, removed or retyped) raise the schema number and are announced on the API page
  and in `CHANGELOG.md` at least 30 days ahead where SatTrack controls the timing (owner, q4 A); a source that
  changes without notice is handled the same day and noted.
- Dated copies never change, so old schemas stay readable for good; each dataset's contract for each schema number is
  served at `/data/v1/{dataset}/schema/{n}.json`.
- `/data/v2` only if the address scheme or the envelope itself changes; `v1` then keeps serving its copies.

### 8. Index of all copies
`/data/v1/index.json`: every dataset with its title, latest run, schema number, record count, credits and links.
`/data/v1/{dataset}/index.json`: every live copy (kind, timestamp, address, bytes and SHA-256 of each encoding, record
count, schema number), newest first. Built by the publish step from the published record, published as one small
dataset named in the pointer (so it reloads with D-069 and is pinned like every file), served from memory. Expired runs
leave the index; their 410 answer finds the day copy from the timestamp's date.

### 9. Rate limiting and abuse without keys
| Measure | For | Against |
|---|---|---|
| **Caching headers (immutable dated copies, ETag/304 everywhere)** (recommended) | Repeat downloads cost nothing; proxies and browsers cache | Doesn't stop a determined scraper |
| **A cap on concurrent `/data/v1` downloads per worker (e.g. 3 of 8 threads), 503 with `Retry-After` beyond it** (recommended) | The site's pages always keep threads, whatever the API does; deterministic; no state | A burst of API users waits |
| `robots.txt` disallowing `/data/v1/*/runs/` and `/daily/` (recommended) | Crawlers do not walk years of copies | Polite crawlers only |
| A per-IP token bucket in the app | Throttles one heavy user | Two workers keep separate counts; shared IPs (universities) penalised; state to manage |
| Refuse uncompressed bodies for the big files (406) | Caps the worst bandwidth case (139 MB) | Breaks plain `curl` users; the API page can instead say "use `--compressed`" |
| A key for bulk use (decision 2's "maybe later") | Real control | Not now (owner) |

### 10. Deleting per-run copies after 7 days
A lifecycle rule on `app/copies/v1/runs/`: `ExpirationInDays: 7`, `NoncurrentVersionExpiration: 1` (the expiry leaves
a noncurrent version that the existing 30-day `app/` rule would otherwise keep; overlapping rules take the shorter).
Plus `NoncurrentVersionExpiration: 1` on `app/copies/v1/kept/`. An infra change: proposed in the build PR, deployed only
with the owner's go. Until it is deployed, per-run copies simply stay (about 11 GB a year, $0.25 a month per year), and
the app's routes still answer 410 after 7 days, so the public behaviour does not depend on the rule.

## Decision
Copies as real S3 objects under `app/copies/v1/{runs|kept}/` in the existing bucket (1A), written create-only by the
publish step before the pointer with "hold back only the copies" on failure (2A); served by app routes, `latest` from
memory and dated copies streamed from S3 with `If-Match` (3A), with CloudFront as the agreed path when a trigger fires;
`/data/<name>.json` kept unchanged (4A); create-only immutability without Object Lock (5A); a citation naming the
file's run address with a 410 that points to the day copy (6A); the schema policy in section 7; indexes as a pinned
dataset (8); caching headers, a per-worker download cap and `robots.txt` (9); the lifecycle rule (10), go given by
the owner (q7). Addresses use each file's own dataset name (q2): `/data/v1/objects/...`, `/data/v1/satellite_lifecycle/...`;
no mapping table. Breaking changes get 30 days' notice (q4). Every dated copy keeps both Brotli and gzip (q5). The last
30 days of published versions are backfilled once into day copies marked "before v1" (q6, below). CelesTrak-derived
names are included, with CelesTrak's credit: its usage policy, read 24 Dec 2026, does not restrict republishing (q1,
below). The first build PR should be the pipeline half (copies, index, citation), so day copies start to accrue as early as
possible: a day not copied is lost for good, except from the 30-day `app/` versions.

## Decisions log
24 Dec 2026, owner, review page "D-122 data copies review", round 1 (quoted from the pasted picks):
- `d122-q1 (CelesTrak in v1): B`: **hold the whole API until CelesTrak's usage policy has been read.** The build (copies,
  index, citation, routes) may go ahead and day copies start accruing. **Resolved the same day:** the policy was read
  (section "CelesTrak usage policy"), and it is an access policy with no restriction on republishing. Under the owner's
  23 Dec rule the CelesTrak-derived names therefore go into v1 with CelesTrak's credit, and the API does not wait.
- `d122-q2 (Names in the address): A`: the file's own dataset names (`objects`, `object_detail`, `satellite_lifecycle`,
  ...); no mapping table.
- `d122-q3 (Which address the cite-as line names): A`: the file's run address; byte-identical copies; after 7 days a
  410 pointing to that day's copy. Full history (day copies only) cites `daily/{date}`.
- `d122-q4 (Notice for breaking changes): A`: 30 days' notice on the API page and in `CHANGELOG.md`.
- `d122-q5 (Both encodings for dated copies): A`: keep Brotli and gzip (4.9 GB a year).
- `d122-q6 (Backfill from the 30-day versions): A`: backfill once, marked as "before v1" copies (below).
- `d122-q7 (Go-ahead for the lifecycle rule): A`: yes, when the build PR proposes it (deployed on that PR's merge, by the
  owner, as for every infra change).

**The provisional choices become decided** with these answers: copies under `app/copies/v1/{runs|kept}/` (1A); written
by the publish step before the pointer, create-only, holding back only the copies on failure (2A); app routes with
`If-Match` streaming, CloudFront as the agreed path (3A); `/data/<name>.json` unchanged (4A); no Object Lock (5A); the
schema policy (7); the indexes (8); caching headers, the download cap and `robots.txt` (9).

**Backfill ("before v1" copies, q6).** A one-off step run **by the owner from the laptop with the admin AWS profile**
(the pipeline role cannot list versions; D-111's backfill set the precedent): for each UTC day before the first build's
own day copy, take the earliest `app/current.json` version published that day and copy the dataset file versions it
pins, create-only, to `app/copies/v1/kept/`; the index marks them `before_v1: true` (no `citation` field: those files
predate it) and serves them at `daily/{date}` and `monthly/{YYYY-MM}`. Idempotent; a dry run only lists. **Deadline:** a
version expires 30 days after it was superseded (`RollbackDays`), and each day's first run is superseded by the next
run about 6 hours later, so the days go one by one, oldest first: on 24 Dec 2026 the oldest day still held is about
25 Nov (gone about 25 Dec), 18 Dec goes about 17 Jan 2027, and every day before the first build is gone 30 days after
that build. **Run it as soon as the build PR provides it; each day's wait loses a day.** It can run in the same sitting
as D-111's `stage-predictions` step (due before 17 Jan 2027). A day whose pointer or pinned files have already expired is
skipped and listed, never filled from another day.

## Consequences
- The publish step writes 16 to 18 more objects a run; a copy failure never blocks the latest data.
- The D-010 envelope gains `citation` and `citation_url`; every contract and D-069's check change in one PR.
- The app gains `/data/v1` routes, a download cap and S3 reads on demand (third use after D-102 and D-111).
- Public addresses become a promise: no dated copy is ever rewritten or withdrawn, except per-run copies after 7 days,
  which answer 410 with a pointer.
- A data licence for SatTrack's own derived fields is not decided here (the credits follow each source's terms).

## Amendment, 24 Dec 2026: every copy is kept for good
Owner, 24 Dec 2026, on the 7-day rule: "Yes - drop the 7 day rule". This reverses decision 4's 7 days for per-run
copies and the 410 half of q3 = A (and the lifecycle rule section 10 proposed). It is option 6C of this record.
- **What changes:** no copy is ever deleted and there is no S3 lifecycle rule for `app/copies/` (no infra change). A run
  address answers for good, with no 410. The cite-as line still names the run copy (q3 = A otherwise unchanged).
  `runs/` and `kept/` stay as two stores so each day's copy is easy to find.
- **Why:** a citation stays exact for good. Storage costs about $0.25 a month more for each year of copies (+11 GB a
  year, Measurements). Keeping is reversible (a rule can be added later), deleting is not.
- **Index size (new, robust over speed):** with every copy listed, an index of all copies grows by about 12,000 records
  (about 5 MB of JSON) a year. Each app worker would hold that, parsed, for every year of copies. Instead the index the
  app holds lists the **last 31 days** (`recent_days`). Older copies are listed in **one file per UTC month**
  (`app/copies/v1/index/{YYYY-MM}.json.{br,gz}`, contract `data_copies_month`), which the index names by S3 version and
  SHA-256. A month file is deterministic and is rewritten only when a copy joins an old month (a "before v1"
  promotion). The app reads a month file only when asked for an older copy, checks it and keeps a few months.

## As built (pipeline half, 24 Dec 2026)
Choices the build made within the decision, for review in its PR:
- **The day copy is chosen per dataset:** the first run of a UTC day that writes a dataset's copy becomes that
  dataset's day copy, so a dataset an optional step left out of the day's first run still gets one later that day.
- **The citation names the publishing run** (`run_pipeline.py` passes its run id to the export, recorded as the export
  manifest's `copy_run_id`), not the run that built the mart (`run_id`, unchanged); the publish step refuses (holds back
  the copies) when a file's `citation_url` is not the address it is about to write.
- **Datasets without dated copies** (the reference and summary datasets) cite `/data/v1/{dataset}/latest.json`, with
  "latest, generated ..." in the line.
- **The index holds no S3 key:** each record has its public `address` and a `store` (`runs` or `kept`); the app builds
  the key. An ETag is recorded per encoding; it is null only for a "before v1" copy whose key was already taken (an
  earlier attempt that stopped before its record), and the app then checks the copy's stored SHA-256 instead.
- **"Before v1" promotion:** up to 7 staged days per run, oldest first, only days before the first v1 day copy; a
  staged file failing its SHA-256 skips the promotion for that run, never the run's own copies.
- `citation_url` and `citation` are optional in the contracts (envelope fields; schema numbers unchanged), so data
  published before the build still passes the app's checks.
- `recent_manoeuvres` is copied when the orbit-history step made it that run (it is published under `app/history/`).

## As built (app routes, 24 Dec 2026)
- `app/core/data_api.py`. `latest` is the same response as `/data/<name>.json` (same bytes, ETag, encodings).
  `recent_manoeuvres` is served under `/data/v1` only while its pages are on (`SATTRACK_ORBIT_CHANGES`), so the API
  never offers what the site hides.
- Every run address answers for good (amendment above). A copy older than the index's 31 days is found through its
  month file: read only when asked for, at the version the index names, checked against its SHA-256, and kept for
  the next request (4 months per worker). `/data/v1/{dataset}/index/{YYYY-MM}.json` lists an older month. A "before
  v1" copy has no run address (404 there; served at `daily/` and `monthly/`). `monthly/{YYYY-MM}` is the month's
  earliest day copy, "before v1" included.
- Each dated read asks S3 for the index's ETag (`If-Match`) with `ChecksumMode=ENABLED` and compares the stored
  SHA-256 before the first byte. A local data folder (`SATTRACK_APP_DATA_DIR/copies/v1/...`) is hashed whole first.
- The download cap is a per-worker semaphore (`SATTRACK_API_DOWNLOADS`, default 3), held while a body is sent and
  freed when it ends or closes. Index and schema documents are never capped. `Access-Control-Allow-Origin: *` on every
  `/data/v1` answer.
- `/data/v1/{dataset}/schema/{n}.json` serves the current contract only. Older schema numbers answer 404 until their
  contracts are kept (none has changed since v1).

## Revisit when
- Heroku shows more than 500 GB a month of bandwidth (a quarter of the 2 TB soft limit), the download cap returns 503
  on more than 1 % of `/data/v1` requests, or page response times rise during downloads: move dated copies (then
  `latest`) to CloudFront (option 3C, the owner's go).
- Storage passes 50 GB or $2 a month: review keeping both encodings for day copies.
- The copies index or any month file passes 2 MB of JSON: shorten `recent_days`, or split month files by dataset.
- CelesTrak's usage policy changes to address redistribution (republishing, attribution or commercial use): bring the
  owner the change before the next release that carries CelesTrak's names.
- A paid key for bulk files is wanted (decision 2): revisit section 9.
- `RollbackDays` changes, or the bucket gets Object Lock for another reason: re-check sections 1 and 5.

## Related
D-008, D-026 (CelesTrak exception), D-010 (envelope), D-012 (app serves the data files; CloudFront as the revisit path),
D-068 (threads), D-069 (pointer, versions, reload), D-078 (schedule), D-086 (Full history, #241), D-087 (create-only
store), D-102 and D-106 (S3 reads on demand), D-111 (day files before the pointer, published record), D-121 (top bar,
in review); roadmap 7.24.
