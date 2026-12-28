# D-133 GCAT's launch list: every launch, and why the failed ones failed

**Status:** Accepted, 2026-12-28 (owner: "Load the GCAT data") · **Date:** 2026-12-28 · **PRs:** this PR (chore/gcat-launches)
**Component:** `pipeline/` ingestion and marts `fct__launch`, `fct__launch_failed_payload` · **Tier:** light (contained)

## Context
The pipeline held GCAT's launch log: one row per payload and only a pass or fail. The Launches and Fleets pages need every launch
and the reason a launch failed.

## Decision
1. **Three more GCAT files a day:** the launch list (`launch.tsv`), the objects that failed to orbit (`ftocat.tsv`) and the failure
   codes, read from GCAT's own page at each run, so no list is kept by hand.
2. **Two marts.** `fct__launch` has a row per orbital, near-orbital or deep space launch. `fct__launch_failed_payload` has a row per
   payload lost. Suborbital launches stay in staging.
3. **GCAT's verdict stands.** The outcome follows its letter, not a threshold of ours.
4. **No app dataset yet.** It will be shaped by the redesigned Launches page.

## Options
| Option | For | Against |
|---|---|---|
| Add the failure code to `fct__launch_event` | One table | A row per payload: launches would be counted once per satellite |
| Write our own list of causes | Plainer words | Kept by hand, and not GCAT's |
| **A mart per launch, codes read from GCAT** | Exact, updates itself | GCAT's wording is technical, so pages need plain labels |

## Evidence
- File of 22 Dec 2026: 76,078 launches, no repeated launch tag. All 519 failed orbital launches have a failure code, and every code matches
  one of GCAT's 23.
- Every launch in the launch log is in the list with the same launch code.

## Consequences
- About 14 MB more to download and hold each day.
- If GCAT's code page changes, the last copy is kept. A new code that no entry explains fails the build, and the last good data stays.
- `launch_vehicle_flight_number` is our count, by GCAT's rocket type names.

## Revisit when
- GCAT fills in the orbit columns it added in July 2026.
