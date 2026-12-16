# D-095 Fill 2026's orbit history from SatTrack's saved CelesTrak snapshots until Space-Track's 2026 yearly file arrives

**Status:** Superseded by D-096 (16 Dec 2026; the CelesTrak fill; the raw-copy seed stands, under D-087 choice 4) · **Date:** 2026-12-14 · **PRs:** #177, #180
**Component:** the orbit history store (D-087): a new prefix `orbit_history/celestrak_snapshots/`, the seed files in
`orbit_history/spacetrack_gp/`, `pipeline/scripts/backfill_celestrak_snapshots.py` and
`seed_orbit_history_from_raw.py` (logic in `sattrack_ingest/celestrak_snapshots.py` and `orbit_seed.py`) ·
**Tier:** full (a recorded exception to "data only from its original publishers")

## Superseded, 16 Dec 2026
**Owner, 16 Dec 2026**, answering "Shall I drop the CelesTrak snapshots from #177 and mark D-095 as superseded?":
"yes drop the snapshots and supersede D-095". The CelesTrak fill below is dropped: its code, script and tests are
removed from #177 before merge, no `celestrak_snapshots/` file is uploaded, and `CLAUDE.md` does not list it as an
exception. **The raw-copy seed (16 Nov to 13 Dec 2026, Space-Track) is unchanged** and stays in #177; it never
needed this record's exception (D-087 choice 4).

Why, measured on 16 Dec 2026 against D-096's fill (Space-Track's own sets as kept by the IAU CPS SatChecker,
16,119,158 rows, 32,319 of 32,422 objects in scope):
- Under D-096's precedence rule only **1,912 of the 1,713,943** snapshot rows would still be shown.
- The snapshots alone hold **58,886 object-days** (1 Jan to 16 Nov 2026), 0.7% of SatChecker's 7,975,193 and 3.9% of
  their own 1,509,814, nearly all on SatChecker's 11 days without a Space-Track collection (Mar 34,997, Jun 14,473,
  May 6,876, Aug 1,474, Apr 993). They stay gaps, to be filled by Space-Track's 2026 yearly file.
- Every object with snapshot rows also has SatChecker rows, at about twice the snapshots' density in Jan to Mar and
  eight times in Apr to Nov, and from the original publisher's sets rather than a third copy.

The files already built locally stay on disk, unused (records and data are not deleted); the owner decides what to
do with them. The text below is the decision as accepted on 14 Dec 2026, kept unchanged.

## Context
The orbit history store (D-087) holds Space-Track's yearly gp_history archive files for 1959 to 2025 (164.5 million
element sets; uploaded and verified 14 Dec 2026: 801 files and the run report, 11.17 GB, SHA-256 checked by S3) and
the pipeline's own capture from 13 Dec 2026 (D-087 part (a)). That leaves **1 Jan to 13 Dec 2026 empty**. Two
sources can fill it without asking any publisher for anything:

1. **The pipeline's raw GP copies** (`raw_history/raw_spacetrack/gp/<run_id>.parquet`, D-087 Context). 47 are in S3,
   from 16 Nov 2026 23:46 UTC to 13 Dec 2026 21:18 UTC (`RawHistoryDays` is 400 since 12 Dec 2026, so none has
   expired). They are Space-Track GP data SatTrack already fetched, so seeding the store from them is the step D-087
   planned ("Seeding the first run", choice 4) and raises no rule question.
2. **SatTrack's own CelesTrak snapshots.** The old pre-dbt pipeline committed `dat/clean/satcat_tle.csv` to this
   repo about 1,091 times (Apr 2022 to Nov 2026); its `TLE1` and `TLE2` columns are full two-line element sets,
   which the owner confirmed came from CelesTrak. 137 commits are from 2026; 136 hold the file (the last, on
   16 Nov 2026, deletes it with the legacy pipeline).

For 1 Jan to mid-Nov 2026 only the second exists. **The right long-term source is Space-Track's own 2026 yearly
file**: it is the original publisher's complete record (every set, not one a snapshot), and it would arrive by the
same route as the 1959-2025 files. It is expected after the year closes; that is not verified. Asking Space-Track's
API for the gap instead is ruled out by its own guidance (https://www.space-track.org/documentation, read 12 Dec 2026,
quoted in D-087): `gp_history`'s allowed frequency is "1 / lifetime" ("Once you download an object's history, you
need to store it on your own servers; do not download it again"), and "For queries of many objects or large date
ranges, download TLEs bundled as zip files by year from our cloud storage site".

Using CelesTrak's sets as history is a third exception to `CLAUDE.md`'s "Take data only from its original
publishers": the first (D-026, D-043, D-047) is CelesTrak's group lists; D-091 lands CelesTrak's SupGP sets for
analysis only, so no position comes from them.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| A. Leave Jan to mid-Nov 2026 empty until Space-Track's 2026 file | No exception; one source | The height chart (7.3) and orbit changes (7.20) show a 10-month hole in the most recent year, the one analysts look at first, for at least weeks | The chart must draw the gap |
| **B. Fill it from the saved CelesTrak snapshots, analyst views only, superseded by the 2026 file (chosen)** | No network call; data already in the repo's history; covers 94% of payloads in orbit today; rows say where they came from | An exception to the publisher rule; snapshots about a day apart (Jan to Mar) and about 3.6 days apart per object (Apr to Nov), so orbit changes are found later or missed; payloads only | Height chart and orbit changes get 2026; must carry the credit and the weaker-detection note |
| C. Query Space-Track's API for 2026 | The original publisher | Against Space-Track's guidance (above); `gp_history` is "1 / lifetime" per object | None |
| D. Fetch CelesTrak's archives or another tracker's history | Possibly denser | A network call to a third party; republishing another tracker's compiled data is what the rule forbids | None |

## Decision
**Owner, 14 Dec 2026:** "Happy to mix - considering this is for analyst data rather than the tracker". Option B,
with the raw-copy seed (no rule question) done in the same PR:

- **Seed, 16 Nov to 13 Dec 2026 (Space-Track).** The 46 raw copies whose run has no store file are typed exactly as
  the capture types `raw_spacetrack.gp` and written in its layout and schema, one file per raw copy, folder by the
  run's UTC month: `orbit_history/spacetrack_gp/year=YYYY/month=MM/seed-raw_history-<run_id>.parquet`. The prefix
  keeps them apart from a real run's `<run_id>.parquet`. Each `GP_ID` is kept once across the store (D-087 decision
  1): the first run that saw it keeps it, and a `GP_ID` already in the 13 Dec 21:18 run's store file is not written
  again. `_run_id` is the run that landed the row.
- **Fill, 1 Jan to early Nov 2026 (CelesTrak).** Every 2026 commit of the snapshot file, parsed by the backfill's
  checked parser (`tle_format.parse_pair`: layout, line numbers, checksum, catalogue number on both lines, every
  field), with period, semi-major axis, apogee and perigee from the same Space-Track FAQ formulas and constants as
  the 1959-2025 rows. Scope as the backfill's: objects in orbit today (the same 27 Nov 2026 landing, same SHA-256 of
  IDs), analyst objects 80000-89999 out. Window: epoch from 1 Jan 2026 to just before **that object's first epoch in
  the Space-Track rows** (seed and capture), so no object has a CelesTrak row once Space-Track's sets for it begin;
  an object without Space-Track rows ends at the first seed run's start (16 Nov 2026 23:46:48 UTC). Kept once per
  (object, epoch), the earliest snapshot's text winning (below). Written to their **own prefix**,
  `orbit_history/celestrak_snapshots/year=YYYY/month=MM/<run_id>.parquet` (epoch month), never into
  `spacetrack_gp_history/` or `spacetrack_gp/`. Columns: the store's (`GP_ID` and `CREATION_DATE` null,
  `flag_from_gp_history` and `flag_without_checksum` false), plus `source` = `celestrak_snapshot`, `snapshot_commit`
  (the git SHA) and `snapshot_committed_at`.
- **Use: analyst views only.** The height chart and orbit changes (7.3, 7.20) may show these rows. The tracker's
  positions never come from them (positions use the newest GP set, D-004/D-091).
- **Credit** wherever a CelesTrak row is shown: "2026 element sets (Jan–Nov): CelesTrak (Dr T.S. Kelso), from
  SatTrack's saved snapshots".
- **Precedence**: Space-Track wins. When Space-Track's 2026 yearly file is loaded into `spacetrack_gp_history/`,
  every CelesTrak 2026 row is excluded from all views automatically (a reader rule on `source`, not a deletion: the
  store is create-only). Readers must take the source from the prefix or the `source` column, not from
  `flag_from_gp_history`: CelesTrak rows carry false there, as forward rows do, and D-087's "the forward row wins"
  must not pick a CelesTrak row over an archive row.
- **Upload**: nothing is in S3 yet. The owner sees the summary (this record's Evidence, the two run reports) before
  any upload; the files are written once and uploaded create-only like the backfill's.

## Evidence
Run locally on 14 Dec 2026 (DuckDB `memory_limit` 1 GB, 2 threads); nothing was fetched from Space-Track or
CelesTrak and nothing was written to S3. Raw copies downloaded read-only with the admin identity to
`%LOCALAPPDATA%/sattrack-backfill/raw_history_copy/`; reports in `orbit_history/_reports/`.

**Seed** (`seed-raw_history-2026-12-14.json`). 47 raw copies found, 46 used (16 Nov 2026 23:46 to 13 Dec 2026 15:18
UTC; the 13 Dec 21:18 run has its own store file and was skipped), 1,483,361 landing rows, none without a key, no
value failed to type, 401,778 already kept by an earlier run or the 13 Dec store file, **1,081,583 rows written** in
**45 files** (the 19 Nov 03:17 copy was a 14,562-row re-landing with nothing new), 33,154 objects, 70.6 MB, epochs
6 Nov to 17 Dec 2026 (GP's query returns each object's newest set under 10 days old, so the first copy reaches back
to 6 Nov; a few sets carry epochs ahead of the run).

**Fill** (`backfill-celestrak_snapshots-2026-12-14.json`).

| Measure | Value |
|---|---|
| Snapshots used | 136 (1 Jan 2026 16:16 to 1 Nov 2026 20:51 UTC); the 16 Nov commit deletes the file |
| Snapshots a month | Jan 35, Feb 37, Mar 28, Apr 4, May 7, Jun 3, Jul 11, Aug 4, Sep 1, Oct 5, Nov 1 |
| Spacing between snapshots | Jan–Mar: median 22.5 h, mean 20.5 h, max 69.8 h; Apr–Nov: median 62.5 h, mean 146.5 h, max 666 h (27.8 days) |
| Spacing between an object's kept sets (median of per-object medians) | Jan–Mar 23.9 h (quartiles 23.5–24.1); Apr–Nov 86.9 h (77.9–98.1) |
| Rows read / sets parsed | 2,372,813 / 2,372,812; rejected: 1 (`line_too_long`) |
| Out of scope | 83,915 not in orbit today; 18,416 epoch before 2026; 0 analyst objects; 0 at or after the object's Space-Track rows |
| In scope and window | 2,270,481 |
| Duplicates removed | 541,650 the same text in a later snapshot; 14,888 the same object and epoch in another text |
| **Rows written** | **1,713,943** in **11 files** (one per epoch month, Jan to Nov), 115.7 MB |
| Rows a month | Jan 409,625; Feb 420,178; Mar 356,857; Apr 63,951; May 74,246; Jun 47,749; Jul 166,574; Aug 61,904; Sep 18,532; Oct 79,861; Nov 14,466 |
| Epochs | 1 Jan 2026 00:00 to 2 Nov 2026 23:25 |
| Objects | 18,615 of the 32,422 objects in scope (57.4%): 18,599 of 19,776 payloads (94.0%), 14 of 2,221 rocket bodies, 2 of 10,125 debris, 0 of 300 unknown |

- **The snapshots hold payloads only** (about 18,600 rows each), so debris and rocket bodies get no 2026 history
  until Space-Track's 2026 file.
- **The seam.** The last snapshot is from 1 Nov and the Space-Track rows start with each object's newest set at
  16 Nov (epochs 14 to 16 Nov for 90% of objects). Per object, the gap between its last CelesTrak epoch and its first
  Space-Track epoch has a median of 15.3 days (5% 14.7, 95% 71.1).
- **The same set in two texts.** 14,888 later texts give an epoch already kept with different values. In 14,748 the
  line-2 elements (eccentricity, inclination, node, perigee, mean anomaly, mean motion) agree to within one unit of
  their last printed digit (CelesTrak rendered the set again; e.g. NORAD 271, epoch 3 Feb 2026 07:20, eccentricity
  0.0327404 then 0.0327403; B* or the mean-motion derivative also differ in a few); 140 differ by more (largest: argument of
  perigee and mean anomaly about 22 degrees, mean motion 0.00092 rev/day), which are refits under the same epoch. The
  earliest snapshot's text is kept, as "the first run that saw it" for GP_IDs; the report counts the differences by
  field. Revolution numbers never differed.
- **Derived fields** use the constants the backfill validated against GP (D-087 "Part (b) as built"): mu 398600.4418,
  Earth radius 6378.135 km.
- Tests: `pipeline/ingestion/tests/test_orbit_seed.py`, `test_celestrak_snapshots.py` (fixture repos and files built
  in the test; no network, no real data committed).

## Consequences
- **Orbit-change detection is weaker for Jan to Nov 2026 and must say so.** With one set a day per object (Jan to
  Mar) or one every 3 to 4 days (Apr to Nov), against several a day from Space-Track, a manoeuvre is placed only to
  within the spacing, short manoeuvres and their reversal can fall between sets, and noise thresholds measured on
  Space-Track's sets (D-092, Proposed) may not hold. Any 2026 orbit-change result built on these rows states it.
- The 2 Nov to mid-Nov seam is a real gap for most objects; the chart draws it as a gap (D-087).
- A reader that unions the prefixes must apply the precedence: Space-Track rows (`spacetrack_gp/`,
  `spacetrack_gp_history/`) over `celestrak_snapshots/`, and drop every CelesTrak row once a 2026 Space-Track yearly
  file is in the store. No dbt model reads the store files yet; a staging model for the CelesTrak rows waits for
  the app's history file (D-087 choice 7).
- D-087 assumed "a later gap-fill is treated as not allowed, so gaps are permanent". That was about asking
  Space-Track again; neither part here asks anyone for anything, so the assumption is untouched.
- After the seed is uploaded, D-087's trigger fires: lower `RawHistoryDays` again (owner's decision 7).
- `CLAUDE.md` names this exception next to the CelesTrak groups one.

## Revisit when
- **Space-Track's 2026 yearly file is published**: load it with the backfill script into `spacetrack_gp_history/`,
  then every CelesTrak 2026 row drops out of all views (this record is then historical; the files stay, create-only).
- **Any public use of these rows beyond analyst views** (the tracker, a download, an API, a page built to be cited,
  7.16): a new decision first.
- CelesTrak's terms or attribution request change.
- Orbit-change detection (7.20) shows the snapshot spacing gives misleading results for 2026: hide 2026 orbit
  changes from CelesTrak rows instead of caveating them.

## Related
D-096 (supersedes the CelesTrak fill), D-087 (the store; the seed is its choice 4), D-026/D-043/D-047 (the first CelesTrak exception), D-091 (SupGP,
analysis only), D-092 (manoeuvre thresholds, Proposed), D-008 (CelesTrak only from the pipeline: nothing is fetched
here). Roadmap 7.3, 7.20.
