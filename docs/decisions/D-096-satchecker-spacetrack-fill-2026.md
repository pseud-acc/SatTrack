# D-096 Fill 2026's orbit history with Space-Track's element sets as kept by the IAU CPS SatChecker, until Space-Track's 2026 yearly file arrives

**Status:** Accepted (owner decided, 14 Dec 2026); supersedes D-095's CelesTrak fill (owner, 16 Dec 2026); scope
widened to objects that came down in 2026 by [D-104](D-104-orbit-history-reentered-objects.md) (owner, 17 Dec 2026) · **Date:** 2026-12-14 · **PRs:** #180
**Component:** the orbit history store (D-087): a new prefix `orbit_history/satchecker_spacetrack/` and its reader
precedence, `pipeline/scripts/backfill_satchecker_2026.py` (logic in
`sattrack_ingest/satchecker_fill.py`) · **Tier:** full (a recorded exception to "data only from its original
publishers")

## Context
The store holds Space-Track's yearly gp_history files for 1959 to 2025 and, after PR #177 (not yet uploaded), the
pipeline's own Space-Track GP sets from 16 Nov 2026 (the raw-copy seed and the capture). When this was decided, 1 Jan
to mid-Nov 2026 had only D-095's fill from SatTrack's saved CelesTrak snapshots: **payloads only** (18,615 of 32,422
objects in scope; 2 of 10,125 debris), one set about every 24 h per object Jan to Mar and every 87 h Apr to Nov,
ending 1 Nov. That fill was dropped on 16 Dec 2026 in favour of this one (below, "Supersedes D-095's fill").

**The right long-term source is still Space-Track's own 2026 yearly file**, expected after the year closes (Jan to
Mar 2027 is the working assumption; not confirmed by Space-Track). The owner chose not to ask
Space-Track for a `gp_history` backfill of the gap (its guidance, quoted in D-087 and D-095: "1 / lifetime" per object;
"For queries of many objects or large date ranges, download TLEs bundled as zip files by year").

Three outside sources were looked at on 14 Dec 2026:

1. **IAU CPS SatHub SatChecker** (https://satchecker.cps.iau.org; docs https://satchecker.readthedocs.io; code
   https://github.com/iausathub/satchecker, BSD-3-Clause). Run by the International Astronomical Union Centre for the
   Protection of the Dark and Quiet Sky from Satellite Constellation Interference with NOIRLab and university partners,
   funded by the NSF, hosted at NSF NOIRLab. It polls Space-Track and CelesTrak and keeps every set it collects with
   its source label (`data_source` = `spacetrack`, `celestrak`, or `generated` for its own fits) and its
   `date_collected`. `/tools/get-tle-data/` returns every stored set of one object in an epoch range.
2. **COMSPOC Spacebook.** Dropped on its terms. COMSPOC Terms of Use (https://comspoc.com/legal/terms-of-use, which
   cover spacebook.com; read 14 Dec 2026), section 6 "Confidentiality and Ownership": "You acknowledge and agree that
   the COMSPOC Websites and Content may not be (i) used for Your commercial use, (ii) produced or copied in any form or
   by any means or translated into another language without the prior written consent of COMSPOC, (iii) distributed
   to non-licensed users, (iv) disassembled, decompiled, reverse-engineered, copied, translated, or used to make
   derivative works, (v) used in any manner that could damage, disable, overburden, or impair the COMSPOC Websites,
   related servers or networks."
3. **A Hugging Face mirror of TLE history.** Dropped: lossy, drops Alpha-5
   catalogue numbers (objects above 99,999), and is gated behind an account.

**Measured before the decision** (14 Dec 2026, 20 objects, late Nov to early Dec 2026, against the store's own
Space-Track rows): on 507 epochs both hold, SatChecker's Space-Track-labelled sets agreed on mean motion at TLE
precision for 99.2%; every checksum was valid; Alpha-5 numbers were kept; it held about twice the store's density for
the same objects (SatChecker polls about every 8 hours; the pipeline runs every 6 hours, but GP returns only each
object's newest set).

Using SatChecker's copies is a recorded exception (the second in `CLAUDE.md`'s list, after the CelesTrak groups;
D-095's would-be exception was dropped) to `CLAUDE.md`'s "Take data only from its original
publishers; never republish another tracker's compiled data": the sets are Space-Track's (the original publisher's),
but they reach SatTrack through a third party's collection, not from Space-Track.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| A. Keep D-095 alone until Space-Track's 2026 file | No new exception | Debris and rocket bodies (12,346 objects in scope) have no 2026 history; payloads have one set a day at best, every 3 to 4 days after March, and nothing 2 to 16 Nov | Height chart covers payloads only; orbit-change detection (7.20) weak for 2026 |
| **B. Add SatChecker's Space-Track-labelled sets, analyst views only, over the CelesTrak rows, superseded by the 2026 file (chosen)** | Space-Track's own sets (labelled so); every object type; several sets a day; checked like the archive; no request to Space-Track | A new exception (through a third party); no published data licence; one call per object to a grant-funded service; lines from 13 Jul 2026 are SatChecker's re-rendering of Space-Track's OMM values | Height chart and orbit changes get all of 2026 at about Space-Track's density; credit and caveats as below |
| C. Ask Space-Track for a `gp_history` backfill of 2026 | The original publisher | Owner chose not to; against Space-Track's published guidance for many objects | None |
| D. COMSPOC Spacebook | Possibly complete | Its terms forbid redistribution (above) | None |
| E. Hugging Face mirror | Bulk download | Lossy, no Alpha-5, gated | None |

## Decision
**Owner, 14 Dec 2026**, answering "how do you want to proceed?": "Approve now, credit them". The owner also dropped
COMSPOC Spacebook on its terms. Option B:

- **Fetch (once, by hand, never by the scheduled pipeline).** For every object in the backfill's scope (objects in
  orbit in the 27 Nov 2026 GP landing, the same SHA-256 of IDs as D-087's backfill and D-095; analyst objects
  80000-89999 out), one request for epochs 1 Jan 2026 00:00 to 17 Nov 2026 00:00 UTC. SatChecker's query filters on
  epoch with no cap or paging (its `_lookup_all_for_date_range_by_satellite_number`, read 14 Dec 2026), so one call
  per object covers the window. At most one request starts per second (SatChecker's own limit is "100 per second,
  2000 per minute"), with up to three in flight because a response takes 1 to 3 seconds; 429 and 5xx responses,
  timeouts, connection errors and a 200 that is not the documented JSON are retried after 5, 15, 60, 180 and 600
  seconds, and an object that still fails stops the run (fail closed; a rerun resumes). Each response is saved
  untouched with its SHA-256 (`%LOCALAPPDATA%/sattrack-backfill/satchecker_raw/`) and never fetched again.
- **Keep only `data_source = 'spacetrack'`.** `celestrak` sets (not the original publisher) and `generated` sets
  (SatChecker's own fits, not a publisher's data) are counted and dropped.
- **Check and derive as the archive is.** Lines parsed by `tle_format.parse_pair` (layout, line numbers, checksums,
  catalogue number on both lines, every field; padded layout rejected); the lines' catalogue number and the record's
  `satellite_id` must equal the object asked for, and the lines' epoch must match the record's to the second; period,
  semi-major axis, apogee and perigee from Space-Track's FAQ formulas with the backfill's constants (mu 398600.4418,
  Earth radius 6378.135 km). Rejected sets are counted by reason, never repaired.
- **Window per object**: epoch from 1 Jan 2026 to just before that object's first Space-Track set in the store's
  `spacetrack_gp/` files (seed and capture); an object without one ends at the first seed run's start (16 Nov 2026
  23:46:48 UTC). So no object has two Space-Track-derived sources at once.
- **One row per (object, epoch)**: the earliest `date_collected` wins (then the lines' text, for a stable order);
  later texts of the same set are counted by field in the report.
- **Own prefix**: `orbit_history/satchecker_spacetrack/year=YYYY/month=MM/<run_id>.parquet` (epoch month). Columns:
  the store's (`GP_ID` and `CREATION_DATE` null, `flag_from_gp_history` and `flag_without_checksum` false), plus
  `source` = `satchecker_spacetrack`, `date_collected` (SatChecker's collection time, UTC) and
  `flag_tle_rendered_from_omm`: true for epochs from 13 Jul 2026, which SatChecker keeps as OMM values and returns as
  lines written by the sgp4 library's `exporter.export_tle` (`ORBITAL_ELEMENTS_CUTOFF` in its
  `orbital_data_utils.py`; `tools_service._tle_lines`), not as the text Space-Track sent. Their values are
  Space-Track's, printed at TLE precision; the pre-decision sample (late Nov to early Dec) was all in this period.
- **Use: analyst views only** (the height chart, orbit changes: 7.3, 7.20). Never the tracker's positions (positions
  use the newest GP set, D-004/D-091), never a download, API or page built to be cited without a new decision.
- **Credit.** Wherever SatTrack shows data from this fill it carries both (a) the Space-Track credit, "2026 element
  sets: USSPACECOM via Space-Track.org, retrieved through the IAU CPS SatHub SatChecker", with the conjunction caution
  `CLAUDE.md` requires for Space-Track fields, and (b) SatChecker's acknowledgement. Its page,
  https://satchecker.readthedocs.io/en/latest/acknowledgements.html (read 16 Dec 2026), says "If you use SatChecker
  in your work, please include the following acknowledgement:" and gives this text, copied verbatim (line breaks as
  on the page):

  > This research made use of data and/or services provided by the International Astronomical Union Centre for the Protection of the Dark and Quiet Sky (IAU CPS) SatHub.
  > The development of SatChecker has been supported by the National Science Foundation (NSF) under grant numbers: AST 2332735 and AST 2332736.
  > SatChecker is hosted at the NSF NOIRLab. Any opinions, findings, and conclusions or recommendations expressed in this material are those of the author(s) and
  > do not necessarily reflect the views of the NSF, IAU, NSF NOIRLab, SKAO, ESO, or any host or member institution of the IAU CPS.

  The page asks only for this acknowledgement. It states no licence, redistribution terms or permission
  requirement, and it does not credit upstream sources (it names neither Space-Track nor CelesTrak), so the
  USSPACECOM/Space-Track credit in (a) is SatTrack's own addition, required by `CLAUDE.md`.

- **Precedence (a reader rule; the store is create-only).** Per object, the first source in this order that holds
  rows for a stretch of time wins:
  1. `spacetrack_gp_history/` (Space-Track's yearly files). **Once a 2026 yearly file is loaded, every
     `satchecker_spacetrack` row with a 2026 epoch is dropped from all views.**
  2. `spacetrack_gp/` (capture and seed). This fill already ends before each object's first row here, so the two
     never overlap.
  3. `satchecker_spacetrack/`.

  No other source fills 2026. Readers take the source from the prefix or `source`, never from
  `flag_from_gp_history` (false here, as for forward rows).
- **Supersedes D-095's fill (owner, 16 Dec 2026):** "yes drop the snapshots and supersede D-095", answering "Shall I
  drop the CelesTrak snapshots from #177 and mark D-095 as superseded?". The CelesTrak-snapshot rows are not
  uploaded and no reader uses them; D-095's raw-copy seed stands. **Accepted gaps:** SatChecker's 11 days with no
  Space-Track collection (Evidence) and the 58,886 object-days only the snapshots held stay gaps until Space-Track's
  2026 yearly file; the height chart draws them as gaps (D-087).
- **Upload**: the owner saw the summary and approved the upload on 16 Dec 2026: the `backfill-satchecker_spacetrack-
  2026-12-16` files and report, written once and uploaded create-only like the backfill's (not by this PR).

## Evidence
Run locally 14 to 16 Dec 2026 (DuckDB `memory_limit` 1 GB, 2 threads); nothing was fetched from Space-Track or
CelesTrak and nothing was written to S3. Report: `orbit_history/_reports/backfill-satchecker_spacetrack-2026-12-16.json`;
the analyses below are `analysis-satchecker-*-2026-12-16.json` beside it.

**Fetch.** 32,422 objects (every object in scope), 32,694 calls (one per object plus 272 retries: 131 HTTP 503, 103
HTTP 502, 28 connection errors, 5 SSL errors, 3 read timeouts, 2 broken transfers), no object failed. At most one
request started a second; about 13.5 hours of fetching between 14 Dec 20:50 and 16 Dec 01:19 UTC (the computer slept
for about 14.7 hours in between). Two sessions: the first was stopped by hand after 2,418 objects to restart in the
owner's priority order (mock-up objects, active payloads, inactive payloads, rocket bodies, debris, unknown); its
statistics were rebuilt from the fetch log, and no object was fetched twice. 12.5 GB of responses, all API version
1.9.0.

**Build** (`backfill-satchecker_spacetrack-2026-12-16`; rebuilt on 16 Dec from the same saved responses after the snapshot rule was removed, so its report names no other 2026 source; the 14 Dec build is kept aside locally, not uploaded).

| Measure | Value |
|---|---|
| Objects with any record / with `spacetrack` records | 32,328 / 32,328 of 32,422 |
| Records by label | `spacetrack` 16,184,280; `celestrak` 18,264,599 and `generated` 3,657,255 (dropped) |
| Rejected | 39: 37 the lines' epoch differs from the record's by a second or more, 2 `line_too_long` |
| Out of window | 51,662 at or after the object's first Space-Track set in the store |
| Duplicates removed | 11,103 the same lines collected again; 2,318 the same object and epoch in another text (1,311 with identical values, 30 beyond one unit in the last digit) |
| **Rows written** | **16,119,158** in **11 files** (one per epoch month), 1.03 GB |
| Rows a month | Jan 1,384,735; Feb 1,457,836; Mar 1,413,871; Apr 1,634,007; May 1,629,870; Jun 1,114,250; Jul 1,561,496; Aug 1,654,356; Sep 1,666,240; Oct 1,686,013; Nov 916,484 |
| Rows from SatChecker's OMM store (epoch from 13 Jul, `flag_tle_rendered_from_omm`) | 6,918,960 |
| Epochs | 1 Jan 2026 00:00 to 16 Nov 2026 23:23 |
| **Objects** | **32,319 of 32,422 in scope (99.7%)**: 19,695 of 19,776 payloads, 2,218 of 2,221 rocket bodies, 10,108 of 10,125 debris, 298 of 300 unknown |
| Density (median of per-object median spacing) | Jan–Mar 11.2 h (quartiles 9.6–14.1); Apr–Nov 11.1 h (9.7–14.1). Mean 2.0 sets per object per day with data in both bands. D-095's dropped snapshots: 23.9 h and 86.9 h |
| Days SatChecker collected nothing for any object | 28 Jan, 15–16 Mar, 1–2 May, 31 May–1 Jun, 17–20 Jun (11 days) |
| Longest gap per object | median 5.0 days; 6,489 objects over 7 days, 1,051 over 30 days |

**Against D-095's CelesTrak snapshots** (the basis for dropping them; object-days, 1 Jan to 16 Nov 2026): SatChecker rows cover 7,975,193
object-days, the snapshots 1,509,814; 1,450,928 both; **58,886 only the snapshots** (3.9% of theirs; 58,852 payload,
26 rocket body, 8 debris), concentrated on SatChecker's outage days: Mar 34,997, Jun 14,473, May 6,876, Aug 1,474, Apr
993, and fewer than 40 in each other month. Every one of the 18,615 objects with snapshot rows also has SatChecker
rows. Under the span rule first proposed here (a snapshot row dropped when its epoch lies within its object's
first-to-last SatChecker epoch), only **1,912 of the 1,713,943** snapshot rows would still have been shown. The 58,886
object-days are 0.7% of SatChecker's 7,975,193.

**After 16 Nov, against the store's own seed** (a sample of 1,014 objects, every 32nd in scope, fetched separately for
16 Nov 23:46 to 13 Dec 21:18 UTC; outside the fill, trim rule unchanged): SatChecker 53,028 sets (2.26 a day, median
spacing 10.2 h), the seed and capture 31,564 (1.37 a day, 18.8 h); 27,172 epochs in both, 25,856 only in SatChecker,
4,392 only in the store.

**Parity.** (a) SatChecker's `spacetrack` sets against the store's own Space-Track rows (seed and capture) on the
60,622 (object, epoch) pairs both hold from 6 Nov 2026 (32,159 objects; all in SatChecker's OMM-rendered period):
mean motion identical in 99.33% and within one unit of its 8th decimal in 99.99%; eccentricity identical in 99.79%
(99.99% within one unit of the last digit); inclination identical in 99.91%; right ascension of the node in 99.40%;
largest mean-motion difference 3.4e-6 rev/day. (b) The written rows against D-095's CelesTrak rows on 1,447,133
shared pairs (18,615 objects): mean motion identical in 99.51% (99.98% within one unit), eccentricity identical in
73.3% but within one unit of the last digit in 99.99% (a rounding difference between the two renderings), inclination
99.94%.

- Tests: `pipeline/ingestion/tests/test_satchecker_fill.py` (fake HTTP and clock; fixture responses written in the
  test; no network, no real data committed).

## Consequences
- **No published data licence.** SatChecker's acknowledgements page asks only for the acknowledgement above and
  states no licence, redistribution terms or permission requirement (its code is BSD-3-Clause; that covers the
  software, not the data). The owner chose to proceed with both credits, for analyst views only. **No email is
  planned**: nothing on the page asks for one.
- The sets are Space-Track's, so `CLAUDE.md`'s Space-Track rules apply to them too: cite "USSPACECOM via
  Space-Track.org" and keep the caution that public TLEs must not be used for conjunction assessment.
- **The service may change or disappear.** Nothing depends on it after this one fetch: the raw responses are kept
  locally with their SHA-256 and the store files are written once. If a rerun were ever needed and the service had
  changed (other fields, other labels, refused requests), the fetch and build fail closed and the last good files
  stay.
- **Some sets are missing.** SatChecker polls about every 8 hours, so sets Space-Track issued and replaced between
  polls are not there; service outages leave gaps (measured below); objects that decayed before 27 Nov are out of
  scope, as in D-087's backfill. Orbit-change results for 2026 must still state their spacing, though it is close to
  Space-Track's own.
- **From 13 Jul 2026 the lines are SatChecker's rendering of Space-Track's OMM values.** Same values at TLE
  precision; `flag_tle_rendered_from_omm` marks them, and a parity check against Space-Track's 2026 yearly file is
  part of loading it.
- **Accepted gaps until Space-Track's 2026 yearly file:** SatChecker's 11 outage days and the 58,886 object-days
  only D-095's dropped snapshots held (mostly payloads in Mar, May and Jun). D-095's locally built snapshot files
  are kept on disk, unused and not uploaded; the owner decides what to do with them.
- `CLAUDE.md` names this exception next to the CelesTrak groups one.
- No dbt model reads the store yet; the reader rule above is what the first staging model over these prefixes
  implements.

## Revisit when
- **Space-Track's 2026 yearly file is published**: load it into `spacetrack_gp_history/` with the backfill script;
  every SatChecker 2026 row then drops out of all views. Compare the two on shared epochs first and
  record the result.
- **SatChecker publishes a data licence, terms or a changed acknowledgement**, or the IAU CPS asks for something
  different: follow it, or drop the rows.
- **Any public use beyond analyst views** (the tracker, a download, an API, a page built to be cited, 7.16): a new
  decision first.
- Orbit-change detection (7.20) shows gaps in SatChecker's span give misleading 2026 results.
- A 2027 gap opens the same way (for example the capture stops): this is not a standing source; a new decision.

## Related
D-087 (the store, its scope and backfill), D-095 (the CelesTrak snapshots fill, superseded by this record; its seed stands),
D-026/D-043/D-047 (the first exception), D-091 (SupGP, analysis only), D-092 (manoeuvre thresholds, Proposed),
D-004 (positions from the newest GP set). Roadmap 7.3, 7.20.
