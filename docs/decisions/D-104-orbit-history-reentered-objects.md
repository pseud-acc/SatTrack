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
EVIDENCE_PENDING

## Consequences
- The store's coverage is every catalogued, non-analyst object in Space-Track's yearly files, not only those in
  orbit on 27 Nov 2026. Readers need no change: the new files sit under the same prefixes with new run ids.
- Objects that came down between 27 Nov 2026 and the capture are covered by the first fill and the capture already.
- SatChecker keeps only what it polled: objects that came down early in 2026 may have few or no sets (measured above).
- GCAT's end dates choose who is fetched, not what is kept: every row kept is Space-Track's (through SatChecker), and
  an object GCAT dates wrongly simply returns no sets.

## Revisit when
- Space-Track's 2026 yearly file is loaded: drop every `satchecker_spacetrack` row with a 2026 epoch (D-096).
- Space-Track publishes yearly files for years the stored copy lacks, or the stored copy fails its checksums.
