# D-091 CelesTrak SupGP element sets: land them, choose one set per object, precedence off until the app names the source

**Status:** Proposed · **Date:** 2026-12-13 · **PRs:** (this PR)
**Component:** pipeline (`sattrack_ingest/celestrak_supgp.py`, `config.py`, `run_pipeline.py`, `stg__celestrak__supgp`,
`int__xsrc__tracking_element_set`, `fct__gp_elements`, dbt vars `supgp_precedence_enabled`,
`supgp_max_position_difference_km`) · **Tier:** full (it changes which orbit the app draws, and adds a CelesTrak
product beyond the group lists of D-026/D-043/D-047)

## Context
Roadmap 4.2–4.3: Space-Track's GP sets are fitted from the US Space Surveillance Network's observations. For
satellites whose operators publish their own orbit data (SpaceX, OneWeb, Amazon Kuiper, Planet, Iridium, the GPS
almanac), CelesTrak fits Supplemental GP (SupGP) sets "derived directly from owner/operator-supplied orbital data"
(https://celestrak.org/NORAD/elements/supplemental/). These are often newer, and they follow manoeuvres sooner.

Constraints at the time:
- CelesTrak blocks IP addresses that download more than its usage policy (16 Nov 2026) allows. The owner's home IP was
  blocked in Nov 2026. Roadmap 4.2's rules: never fetch locally; one download per group per CelesTrak update; no
  retries on refusal; warn only after 3 days of refusals (shared runner IPs).
- CLAUDE.md: take data only from its original publishers. CelesTrak's group lists are the one recorded exception.
  SupGP is fitted by CelesTrak from operators' data, so showing positions drawn from it is a **second exception**,
  and the owner has not yet decided it (see Decision 6).
- Pipeline rules: unattended, deterministic, fail closed, keep last good data; CelesTrak only from the pipeline, never retrying a refusal (D-008, D-039).

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. Land SupGP; choose SupGP over GP by a deterministic rule; precedence switch off until 4.4** (chosen) | Data and rule tested on real sets before anyone sees them; one switch turns it on | Two element sources to explain | 4.4 shows the source on the card; 7.20 manoeuvre detection gains operator data |
| B. GP only (no change) | One source, no new exception | Stays behind operators after manoeuvres | Blocks 4.3–4.4 |
| C. SupGP always when present | Simplest | A bad or stale fit would be drawn without a check | Poor fit with the trust bar on accuracy |
| D. JSON (OMM) instead of CSV | Matches roadmap wording | The usage policy: JSON is ~3 times the size | None lost: the CSV has the same OMM fields |

## Decision
1. **What is landed.** The SupGP files `starlink`, `oneweb`, `kuiper`, `planet`, `iridium`, `gps`
   (`CELESTRAK_SUPGP_FILES`) as CSV, every column unchanged, into `raw_celestrak.supgp`, with the file name as `FILE`
   and CelesTrak's `FILE_MTIME` as `_source_updated_at`.
2. **How it is downloaded.** One request for CelesTrak's SupGP directory (`jsonDir.php`), then one request per file
   whose `FILE_MTIME` changed. Nothing at all within 2 hours of the last landing. Any HTTP answer but 200, or a body
   that is not SupGP CSV, is a refusal: never retried, recorded in `audit.source_refusal`, and no CelesTrak request
   (SupGP or groups) during the shared cool-down. A dropped connection is retried once, 30 s later. Each file keeps its
   last good copy. The stage never fails the run and holds no dbt unit. A file not refreshed for 3 days warns.
3. **Precedence rule** (`int__xsrc__tracking_element_set`). For each object in the GP feed, SupGP replaces GP only when
   (a) precedence is on, (b) the SupGP epoch is later than the GP epoch, and (c) the SupGP set's position at its own
   epoch is within `supgp_max_position_difference_km` (**25 km**) of the GP set's position propagated to that epoch.
   Otherwise GP. The distance uses SGP4's secular terms (Vallado et al. 2006, WGS-72), written in SQL.
4. **Several SupGP rows for one object.** Among those that pass, the latest epoch at or before the download wins;
   when every epoch is later, the earliest; then the lower fit RMS; then data source, file and row, by name and number.
5. **Outputs.** `fct__gp_elements` gains `element_source` (`spacetrack_gp` or `celestrak_supgp:<data source>`, e.g. `celestrak_supgp:SpaceX-E`) and `gp_epoch`.
   In the intermediate model, `element_source_reason` always shows what the rule would choose, even while precedence is off.
6. **Precedence is off** (`supgp_precedence_enabled: false`) until the owner decides two things: (i) the
   republishing exception (positions drawn from a CelesTrak-fitted set, credited to CelesTrak and the operator), and
   (ii) roadmap 4.4, which names the element source wherever the app cites orbital data. While it is off, the app
   is unchanged.

## Evidence
- 13 Dec 2026, from one pages-mode fetch on GitHub Actions (run 49152669376, archived with the bytes on the wire; no
  local fetch): 12,495 SupGP/GP pairs. The SQL distance was within 0.25 km of the full `sgp4` library's for 99% of
  them. At 25 km it made the same accept/reject decision as `sgp4` for 12,492 of the 12,495. The largest gap in the
  test sample is KUIPER-00535 (NORAD 101459, BSTAR −0.058): 2.1 km on a 0.19 km distance.
- Tests: `pipeline/ingestion/tests/test_celestrak_supgp.py` and `test_celestrak_fetch.py` (42 passed locally,
  13 Dec 2026), on saved fixtures in `tests/fixtures/celestrak/supgp/`. Expected positions come from the `sgp4` library
  (`make_expected_sgp4.py`), not from the model.
- Not verified: a build on the current production warehouse; any production run of the stage.

## Consequences
- One more CelesTrak request per run (the directory), plus one per changed file. The refusal cool-down is shared with
  the group lists, so a refusal of either stops both.
- `fct__gp_elements` has two new columns. App CSV headers are unchanged until 4.4.
- Turning precedence on is a one-line var change in a PR, made after Decision 6 is settled.

## Revisit when
- CelesTrak refuses SupGP on 3 days in a row, or changes its usage policy or the SupGP CSV header.
- More than 0.1% of pairs disagree with `sgp4` at the bound, or the bound rejects more than 5% of newer SupGP sets
  (re-measure).
- 4.4 is ready, or the owner decides the republishing exception (switch precedence on, or drop the feature).
- 7.20 manoeuvre detection wants operator sets as a separate signal.

## Related
D-008 (CelesTrak only from the pipeline, no retry on refusal), D-026/D-043/D-047 (CelesTrak group lists, the existing exception), D-039 (CelesTrak
refusal cool-down), D-078 (6-hourly runs), D-087 (orbit history), D-092 (manoeuvre thresholds). Roadmap 4.2, 4.3, 4.4.
