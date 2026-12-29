# D-131 Fleets: growth by day, as running totals

**Status:** Proposed (owner asked for it 27 Dec 2026; awaiting their look) · **Date:** 2026-12-27 · **PRs:** this PR (feature/fleet-daily-growth)
**Component:** `/fleets/<slug>` Over time tab (`app/core/fleet_pages.py`, `static/pages/fleets.js`), dataset `fleet_daily`
(`app__fleet_daily.sql`, `app/contracts/fleet_daily.schema.json`) · **Tier:** light (contained)
**Changes:** D-120's "chart cadence: yearly". The rest of D-120 stands.

## Context
The chart had one step a year and a second panel of yearly bars. Owner: "turn the over time/growth tab into per day growth
(cumulative) rather than by year".

## Decision
1. **One chart, day by day.** Launched so far is a line above what is in orbit, working and not. The gap is what came down or left
   orbit, so the yearly bars go. The card gives the day's totals and what happened that day.
2. **A new optional dataset, `fleet_daily`,** with a record only for days a count changed. Fleets and rules are `fleet_yearly`'s.
3. **The table stays by year end** (a daily one would run to 2,150 rows) with its CSV at the same address; every day is in a new
   CSV, `/fleets/<slug>/daily.csv`.
4. **Vague dates count on their first day,** as in the lifecycle mart, and the page says so.
5. **Until the dataset is published the chart stays by year,** so app and pipeline can go live in either order.

## Options
| Option | For | Against |
|---|---|---|
| Work it out in the app from `object_detail` | No pipeline change | Holds only objects still in orbit: everything that came down would be missing |
| Read Full history in the app | No new dataset | About 400 MB to parse, against 512 MB for the dyno |
| A record for every calendar day | Simplest to read | About 60 times the records, almost all repeats |
| **A record for each day of change** | Exact, 198 kB Brotli | Readers carry the last value forward |
| Leave satellites with a vague end out of `working` | No 1 January steps | Would no longer equal the year-end figures |

## Evidence
- On the live site's data of 27 Dec 2026, all 33,220 `fleet_yearly` rows equal the daily totals at the year end.
- Every payload's launch date is exact to the day. About 1,600 have only a year for the end of operations.
- Store: about 2 MB more per worker; 28 MB at its peak while parsed, then dropped.

## Consequences
- `working` steps down on 1 January for older fleets.
- The home of the figures is unchanged: headline, league table and citation still use `fleet_yearly`.

## Revisit when
- Visitors ask to zoom into a period, or to compare two fleets by day.
- The Fleets store nears its 5 MB budget (D-120).

## Related
D-086 (lifecycle), D-120 (Fleets), D-064 (optional datasets).
