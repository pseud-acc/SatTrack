# D-134 Fleets: a full page per fleet, from a dataset of its own

**Status:** Proposed · **Date:** 2026-12-28 · **PRs:** none yet
**Component:** `/fleets/<slug>`, `fleet_profiles`, `fleet_facts` · **Tier:** full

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
- The pipeline's last step, `pipeline/scripts/fleet_profiles_stage.py`, makes `fleet_profiles` (schema 1) from that run's own
  app datasets (the owner, 28 Dec 2026: "Yes add it to the daily run"). It runs `export_fleet_profiles.py`, which checks the
  contract, then lists the files in the export's manifest. A part whose input is missing is left out; nothing is guessed.
- Facts we can't measure are in the `fleet_facts` dataset, each with its address, the source's own words and a date.
  This is the one hand-kept input. Its file was kept in the repository until D-136, an exception to the rule against data there
  that the owner had not been asked about. A fact that is missing hides its line; no figure depends on it.
- The server writes every section in words and tables (D-132). `static/viewer/fleet_profile.js` draws the pictures from
  `/fleets/<slug>/profile.json`.
- Launches and satellites are matched by launch designator as well as catalogue number.
- The forecast is a straight line at two paces, the past year's and the past three months', with how far off it was a year ago.

## Evidence
On this machine, 28 Dec 2026, local copies of the data: 39 fleets, 3.1 MB of JSON, 250 KB as Brotli. Starlink's page is
441 KB of HTML and its record 1.6 MB before compression. A worker holds 1.3 MB of it (26 MB at its peak while loading). The figures match the approved mock for every fleet, apart from those
the matching by designator corrects and two operators now counted by their exact group.

## In the pipeline
| Input | From | How fresh | Without it |
|---|---|---|---|
| Satellites, counts by day, history, close passes, booked launches, re-entries | The run's own export | This run | No dataset; the last one stays |
| Orbits 30 days ago | The orbit history store (D-087), downloaded before the run | 30 days before each run | No change in a month, no coverage then |
| Orbits on the first of each quarter since 2005 | The same store. Each date is read once and kept as a small file (`orbit_history/_derived/quarter_starts/`), four dates a run, newest first: 88 dates take 22 runs, about six days | A new date a week after each quarter starts | No height or coverage history; what rose or fell since January |
| Failed launches and causes | `fct__launch`, `fct__launch_failed_payload` (D-133) | GCAT, daily | No failure listed; rockets and sites come from `fct__launch_event` |
| Satellite models | GCAT's catalogue, `int__jsr__satellite_catalogue` | GCAT, daily | No models |
| Plans, licences, deadlines, contracts | `fleet_facts`, by hand, kept in the bucket (D-136) | Each fact has its date | Its line is hidden |

- **2026 before mid-November is only in SatChecker's copies** (D-096): our own capture starts on 16 November. All four quarter dates
  of 2026 use them, with the credit. Those files are written once: when Space-Track's 2026 file is loaded, give the folder a new
  name so they are made again.
- **Never fails the run.** On any problem, or past its 15 minutes, the step warns and the pointer keeps naming the last dataset
  published (`warehouse/fleet_profiles_published.json`). It needs no new permission and no workflow change.
- **The facts file is checked every run** against our own data: a target date or licence deadline gone by, more satellites working
  than planned, more launches than booked, a model without a plain name, a fleet without an entry, or 180 days since the last
  check. Each fleet is one warning in the run report. Moving `checked_on`, for the file or one fleet, says it was looked at.
  Outside sources are watched as [DATA_HYGIENE.md](../DATA_HYGIENE.md) sets out.
- **Operators by rule** (owner, 28 Dec 2026: every operator listed on /fleets opens the new design). The dataset's `operators` lists the
  50 with most working satellites, as the Operators tab does, and any with facts of their own. One with 85% or more of its
  working satellites in one constellation or system has no record: its page is short and leads to that fleet's. Hosted search and
  rescue equipment doesn't count as a fleet. One with fewer than five public orbits has no record either, and its page says so (the NRO: 343
  working, none public). Its name is the one GCAT gives the owner of its newest satellite. Operators need no entry in the facts
  file; plans and rulings show only where there is one. Smaller operators keep the shorter page. With them: 72 records, 7.1 MB of JSON,
  440 KB as Brotli, about 3 minutes with two workers on the same laptop.
- **Failed launches go to fleets by rule**, not by a list: by the first word of a lost satellite's name, its model or, for an
  operator, its owner's code, when nine in ten satellites that share it are that fleet's. Causes are GCAT's own words.

**Measured** on 28 Dec 2026 on this laptop, on local copies with all 88 quarter dates: 3 to 6 minutes with two workers, 3.6 GB of
memory at most, 1.2 GB for the largest process; 39 fleets, 4.1 MB of JSON, 253 KB as Brotli. A run on GitHub uses four workers,
about 6 GB by the same figures, of the runner's 16 GB. The date files are 21 MB in all. Not yet run on a GitHub runner.

## Consequences
- Until the first run after the merge, visitors see the shorter pages. The history charts fill over the next six days.
- A warning that stands is posted to the warnings issue on every run (D-037) until the file is corrected or checked.
- Two catalogues disagree on what works for seven fleets; the page says so beside the count.
- The 2026 element sets come through SatChecker (D-096) and carry its credit and acknowledgement.
- The facts go stale: each fact shows its date.

## Revisit when
- Space-Track's 2026 yearly file is loaded (drop SatChecker's sets).
- A fleet's record passes 5 MB, or the export takes over 10 minutes.
- A fact is over a year old, or a regulator publishes a machine-readable list.

## Related
D-096, D-120, D-131, D-132, D-136.
