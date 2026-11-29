# D-060 Keep the first row of a repeated JCAT in GCAT's Current Catalog

**Status:** Accepted (owner, 29 Nov 2026) · **Date:** 2026-11-29 · **PRs:** this PR
(`fix/gcat-satcat-duplicate-jcat`)
**Component:** dbt `int__jsr__satellite_current`, the staging test on `stg__jsr__currentcat` · **Tier:** light
**Builds on:** D-002 (the same rule for the launch log), D-001.

## Context
The run of 29 Nov 2026 (03:17 UTC) held enrichment: `mh__int__jsr__satellite_current__pk_unique` failed on 2 rows.
Positions stayed fresh; object details stayed at 28 Nov.

GCAT's `currentcat.tsv` (updated 2026 Nov 29 0227:36) gives two temporary catalog keys to two objects each:

| JCAT | First row in the file | Later row |
|---|---|---|
| S100518 | row 70497: Starlink 38323, 2026-197S, active payload, owner SPXS | row 71496: Electron 101 Kick Stage, 2026-268B, owner RLABN |
| S100519 | row 70498: Starlink 38370, 2026-197T, active payload, owner SPXS | row 71497: Electron 101 Stage 2, 2026-268C, owner RLABN |

The S1xxxxx keys are GCAT's temporary numbers for objects not yet in the US catalog; here two were reused for the
stages of the Electron launch of 27 Nov while the Starlink rows of 26 Aug still held them. `satcat100k.tsv` has the
same repeat; `int__jsr__satellite_catalogue` and `int__jsr__satellite_status` already keep the first row there (the
models that read two files each), so only the Current Catalog model failed.

This is the second GCAT key fault to stop enrichment (the first: D-002, the launch log, 15 Nov 2026).

## Options
| Option | For | Against |
|---|---|---|
| **Keep the first row in GCAT's file order** | The rule D-002 set and three GCAT models already follow; fixed, from source order, no hand-kept list; enrichment resumes on the next run | The later object (here the two Electron stages) has no Current Catalog row until GCAT gives it its own key |
| Wait for GCAT to correct the file | No rule change | The owner has seen GCAT take a while to correct; details stay frozen meanwhile and a failure email arrives daily |
| Drop every row of a repeated key | Never keeps a wrong row | Loses the valid, established object as well |
| A manual exclusion list | Exact | Breaks the unattended rule (CLAUDE.md) |

## Decision
Owner, 29 Nov 2026: dedupe in the pipeline and record it as another GCAT data issue.

`int__jsr__satellite_current` keeps the first row per JCAT by `_source_row_number`. The staging key test on
`stg__jsr__currentcat` warns on any repeated JCAT and becomes an error above 10, so a broken file still fails closed.
The row-count test changes from `equal` to `lte` with `min_ratio: 0.999`. When GCAT gives the later objects their own
keys, their rows come back on their own.

## Evidence
- dbt unit test `ut__int__jsr__satellite_current__first_row_of_a_repeated_jcat` (rows shaped like the file of 29 Nov).
- `dbt build` of the staging and intermediate model on a scratch database loaded from GCAT's own `currentcat.tsv` of
  29 Nov: 83,928 rows in, 83,926 out; the staging key test warns (2 rows); the model's key, not-null and row-count
  tests pass; S100518 and S100519 keep the Starlink rows (activity `A`, owner SPXS).
- Not run locally: the full pipeline. The local warehouse copy has no raw GCAT tables, so the downstream models and
  the export were not rebuilt; the next scheduled run is the full check.

## Consequences
- The two Electron stages carry no Current Catalog status until GCAT corrects the keys. Their rows in
  `satcat100k.tsv` are dropped by the same rule in `int__jsr__satellite_catalogue`, as before this change.
- Repeated keys stay visible as a warning in the run report.
- `psatcat`, `satcat` and their 100k files keep their existing warn-only staging tests (no error threshold); bringing
  them to the same "error above 10" setting is a possible follow-up.

## Revisit when
- More than 10 repeated JCATs appear in the Current Catalog (the error threshold fires): a structural GCAT change.
- GCAT documents how it reuses temporary keys, or a later row turns out to be the valid one.
- A third GCAT file stops enrichment the same way: consider one shared "first row" step for every GCAT staging model.

## Related
D-001, D-002; roadmap 7.5b (re-entry history reads the same file).
