# D-134 Fleets: a full page per fleet, from a dataset of its own

**Status:** Proposed · **Date:** 2026-12-28 · **PRs:** none yet
**Component:** `/fleets/<slug>`, `fleet_profiles`, `app/config/fleet_facts.json` · **Tier:** full

## Context
The owner chose a much deeper fleet page (growth and plans, sky, orbits, coverage, launches, risks, comparison, story).
Several of its figures take minutes to work out (coverage over a day from orbits, sunlit passes, past heights), and its plans
come from regulators and operators, not from our feeds. The app has two workers in 512 MB.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| One dataset, one record per fleet, built by the pipeline | The page reads one record; slow sums run once; the contract is checked before anything is published | A new export step; about 3 MB of JSON | New sections add fields; alerts and embeds can read the same record |
| Work it out in the browser from `objects` | No new dataset | Minutes of sums on a phone; no history; blank without scripts | Poor |
| Work it out on the server | No new dataset | Too slow and too large for 512 MB | Poor |

## Decision
- `pipeline/scripts/export_fleet_profiles.py` writes `fleet_profiles` (schema 1) from the app's published datasets. Its other
  inputs are optional: element sets from past dates, the objects file of a month ago, and GCAT's launch records. Without
  one, its part of the page is left out; nothing is guessed.
- Facts we can't measure are in `app/config/fleet_facts.json`, each with its address, the source's own words and a date.
  This is the one hand-kept input. A fact that is missing hides its line; no figure depends on it.
- The server writes every section in words and tables (D-132). `static/viewer/fleet_profile.js` draws the pictures from
  `/fleets/<slug>/profile.json`.
- Launches and satellites are matched by launch designator as well as catalogue number.
- The forecast is a straight line at two paces, the past year's and the past three months', with how far off it was a year ago.

## Evidence
On this machine, 28 Dec 2026, local copies of the data: 39 fleets, 3.1 MB of JSON, 250 KB as Brotli. Starlink's page is
441 KB of HTML and its record 1.6 MB before compression. A worker holds 1.3 MB of it (26 MB at its peak while loading). The figures match the approved mock for every fleet, apart from those
the matching by designator corrects and two operators now counted by their exact group.

## Consequences
- Until the pipeline publishes the dataset, visitors see the shorter pages.
- Two catalogues disagree on what works for seven fleets; the page says so beside the count.
- The 2026 element sets come through SatChecker (D-096) and carry its credit and acknowledgement.
- `fleet_facts.json` goes stale: each fact shows its date.

## Revisit when
- Space-Track's 2026 yearly file is loaded (drop SatChecker's sets).
- A fleet's record passes 5 MB, or the export takes over 10 minutes.
- A fact in `fleet_facts.json` is over a year old, or a regulator publishes a machine-readable list.

## Related
D-096, D-120, D-131, D-132.
