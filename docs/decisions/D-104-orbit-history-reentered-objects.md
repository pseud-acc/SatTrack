# D-104 Widen the orbit history store to objects that have come down, and extend D-096's SatChecker fill to those that came down in 2026

**Status:** Accepted (owner decided, 17 Dec 2026) · **Date:** 2026-12-17 · **PRs:** #192
**Component:** the orbit history store (D-087): `orbit_history/spacetrack_gp_history/` (a second backfill run) and
`orbit_history/satchecker_spacetrack/` (a second fill run); `pipeline/ingestion/sattrack_ingest/orbit_backfill.py`
(`--complement-of`) and `satchecker_fill.py` (a NORAD ID list as scope) · **Tier:** full (widens D-096's recorded
exception)

Extends D-087 (scope) and D-096 (scope of the exception). Neither is superseded: their rules, credits and precedence
stand unchanged.

## Context
The store's scope was the objects in orbit in the 27 Nov 2026 GP landing (32,631 objects; D-087, D-096). D-102
(PR #189, orbit history delivery) decision 3 asks for re-entered objects to get history too before launch, and sets
out the plan: re-read the stored copy of Space-Track's yearly `gp_history` files with a complement scope. No new
download and no Space-Track request: D-087 chose the yearly files so that "one stored copy covers every scope below,
so scope can be widened later without downloading again", and Space-Track's own guidance is that "once you download
an object's history, you need to store it on your own" (quoted in D-087).

That leaves 2026 for objects that came down in 2026 before the 27 Nov landing: D-096's SatChecker fill fetched only
objects in the landing, so their history would end on 31 Dec 2025 until Space-Track's 2026 yearly file arrives
(expected Jan to Mar 2027; not confirmed).

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. Complement backfill from the stored yearly files (chosen)** | Same files, terms and credit as D-087; no download; never repeats a row already kept | 2 to 3 hours locally; about 3.4 GB more in S3 (D-102 estimate) | Orbit history (D-102) covers re-entered objects |
| B. Re-run the backfill with `--all-objects` | No code change | Would write the 164.5 million rows already kept a second time | None better |
| **C. Second SatChecker fetch for the 2026 re-entries (chosen)** | Their 2026 history now, at D-096's density | Widens D-096's exception | 2026 re-entries complete in orbit history and orbit changes |
| D. Wait for Space-Track's 2026 yearly file for them | No new exception | Their history ends 31 Dec 2025 until then | Page notes the gap meanwhile |

## Decision
**Owner, 17 Dec 2026**, answering three questions:
- "Widen orbit history to re-entered objects: re-read the Space-Track yearly files already on the laptop ... A small
  script-change PR first, then a 2-3 hour local run. No download, no Space-Track request. Go ahead?": **"Yes, PR +
  local run"**.
- "After the local run: upload the new files to the orbit-history store (create-only ...). You'd get a summary first
  ... Approve the upload in principle?": **"Yes, after I see the summary"**.
- "1,152 objects re-entered during 2026 would have history only up to 31 Dec 2025 ... How should that gap be filled?":
  **"Second SatChecker fetch now"**.

So:

1. **Complement backfill.** `backfill_gp_history.py run --complement-of <landing>` keeps every element set whose
   object is **not** in that landing's objects in orbit; analyst objects 80000-89999 stay out (D-087 decision 14).
   Run with the 27 Nov 2026 landing (the same SHA-256 of sorted IDs as the 13 Dec run,
   `147aeb835d9eca9eff8cb7e429e86930fb9e91b26abcd299a3ff105a3ead6adf`), run id `backfill-gp_history-2026-12-17`.
   Every other rule of D-087's backfill applies unchanged (checks, padded sets kept flagged, de-duplication, resumable
   and fail-closed). The two runs' objects never overlap, so no (NORAD_CAT_ID, EPOCH) is in both.
2. **Second SatChecker fetch** under D-096's rules unchanged (one request a second, `spacetrack`-labelled sets only,
   checked like the archive, the same window and per-object cut-off, earliest `date_collected` wins), for the objects
   GCAT dates as ending in 2026 (`DDate` like `2026%` in `raw_jsr.satcat` of the same 27 Nov landing file) that are
   **not** among that landing's objects in orbit (those were in the first fetch), analyst objects out: **1,147
   objects** (GCAT lists 1,152 with a 2026 end date; 5 were in the first fetch). The list is a text file of NORAD
   IDs (`satchecker_fill.py` takes a `.txt` scope), run id `backfill-satchecker_spacetrack-2026-12-17`.
3. **D-096's exception is widened to these objects, nothing else.** Credit unchanged, wherever shown: "2026 element
   sets: USSPACECOM via Space-Track.org, retrieved through the IAU CPS SatHub SatChecker", with the conjunction
   caution, and SatChecker's acknowledgement verbatim as in D-096. Analyst views only. **Dropped once Space-Track's
   2026 yearly file is loaded**, as D-096 says.
4. **Upload** create-only with SHA-256, after the owner has seen the summary and given the go (owner signs in with
   `aws sso login --profile admin`). Not done by this PR.

## Evidence
Run locally on 17 Dec 2026 (DuckDB 512 MB, 2 threads); nothing fetched from Space-Track, nothing written to S3.
Reports: `orbit_history/_reports/backfill-gp_history-2026-12-17.json` and
`backfill-satchecker_spacetrack-2026-12-17.json`.

**Complement backfill** (`backfill-gp_history-2026-12-17`), from the same 29 yearly files and `SHA256SUMS` as the
13 Dec run (every hash checked):

| Measure | Value |
|---|---|
| Element sets parsed | 231,799,298 (the same as the 13 Dec run) |
| Kept for the complement | 53,952,600 (13 Dec run's 177,722,964 + these + 123,734 analyst sets = every valid set parsed) |
| Duplicates removed | 4,381,608 |
| **Rows written** | **49,570,992** in **802 files** (one per epoch month), 3.68 GB |
| **Objects** | **36,509**; none also in the 13 Dec run (checked on the written files) |
| Epochs | 11 Jan 1959 to 31 Dec 2025 |
| Padded sets (no checksum, kept flagged) | 6,036,730 kept; 297,854 dropped for a checked twin, 49,755 for a padded one |
| Rejected | as in the 13 Dec run (the rejects are counted before scope): 484,399 no checksum outside the padded layout, 48,747 checksum mismatch, 47,686 unparseable field, 423 line too long, 7 other |
| Time, memory | 5,057 s; peak 627 MB |

D-102 estimated about 50 million rows, 30,000 to 36,000 objects and about 3.4 GB: the run gave 49.6 million, 36,509
and 3.68 GB.

**Second SatChecker fetch and build** (`backfill-satchecker_spacetrack-2026-12-17`), list SHA-256 of sorted IDs
`3ba3a53e1614b1f9f60cb2a11ecfb8a8e5bfe04ab2144815b1c8733cefbcd8d3`:

| Measure | Value |
|---|---|
| Fetch | 1,147 objects, 1,147 calls, **0 retries, 0 failed**, 22 minutes (17 Dec 02:11 to 02:33 UTC), one request a second, 276 MB of responses |
| Objects with records / with `spacetrack` records | 1,114 / 1,114 of 1,147 (97.1%) |
| Records by label | `spacetrack` 318,733; `celestrak` 477,348 and `generated` 47,413 (dropped) |
| Rejected | 0 |
| Out of window | 53 at or after the object's first Space-Track set in the store (objects that came down after 16 Nov) |
| Duplicates removed | 146 the same lines again; 14 the same object and epoch in another text |
| **Rows written** | **318,520** in **11 files**, 23.7 MB; 58,217 from SatChecker's OMM store (epoch from 13 Jul) |
| Objects a month | Jan 1,027, Feb 933, Mar 849, Apr 742, May 633, Jun 557, Jul 452, Aug 352, Sep 255, Oct 158, Nov 67 (falling as objects come down) |
| Overlap with the 16 Dec fill | no object in both (checked on the written files) |

1,039 of the 1,114 objects also have archive history from the complement backfill; the other 75 have no sets in the yearly
files: by GCAT's launch dates 61 were launched in 2026, 12 in 2025 (catalogued too late for the 2025 file, presumably;
not checked), 1 in 2024 and 1 in 2023 (not investigated).

Tests: `pipeline/ingestion/tests/test_orbit_backfill.py` (complement, scope option, restart refusal) and
`test_satchecker_fill.py` (list scope, empty or bad list).

## Consequences
- The store's coverage is every catalogued, non-analyst object in Space-Track's yearly files, not only those in
  orbit on 27 Nov 2026. Readers need no change: the new files sit under the same prefixes with new run ids.
- Objects that came down between 27 Nov 2026 and the capture are covered by the first fill and the capture already.
- SatChecker keeps only what it polled: 33 of the 1,147 listed objects have no Space-Track sets there (above).
- GCAT's end dates choose who is fetched, not what is kept: every row kept is Space-Track's (through SatChecker), and
  an object GCAT dates wrongly simply returns no sets.

## Revisit when
- Space-Track's 2026 yearly file is loaded: drop every `satchecker_spacetrack` row with a 2026 epoch (D-096).
- Space-Track publishes yearly files for years the stored copy lacks, or the stored copy fails its checksums.
