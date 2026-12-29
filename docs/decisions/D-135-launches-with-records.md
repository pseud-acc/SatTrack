# D-135 Upcoming launches: one filtered list beside a globe, with every rocket's record and every failure

**Status:** Accepted (owner, 29 Dec 2026: round 4 "looks good build it") · **Date:** 2026-12-29 · **PRs:** this PR (feature/launches-page)
**Component:** `/events/launches` (`app/layouts/layout_launches.py`, `app/core/launches.py`, `app/core/launch_records.py`,
`static/viewer/launches_page.js`, `assets/08_launches.css`), datasets `launches_past` (pipeline) and `launch_records` (built by the
app) · **Tier:** full
**Replaces:** D-130's layout (one launch at a time, then months). D-130's way of estimating a path, D-118's source, credit and 48-hour rule, and
"the globe never turns from scrolling" stand.

## Context
The page listed what was coming and said nothing about why launches matter, which rockets fail or why. D-133 brought GCAT's full launch
list into the pipeline. People come with four questions: what's next, when do people next fly, when does a given rocket fly, and what is
planned for a month. The owner asked for filters by purpose and rocket, a bigger globe, "which launch vehicles are the most reliable", and
failures with a key and clear controls; then, on the build, for launch sites on the globe that can be pressed.

## Options
| Choice | Options | Chosen, and why |
|---|---|---|
| The list | Tabs by how firm the date is; one list by date | One list. Few people come looking for a kind of date, and tabs would split a filtered list in three. Each row says how firm its date is |
| Past launches in the app | Send every launch to the browser; have the pipeline publish finished records; have the app work them out from one plain dataset | The last. `launches_past` is one row per launch and useful as data; the browser gets one small file (33 KB Brotli) |
| Ranking rockets | By failure rate; by the top of the 95% range of the rate (Wilson) | The range. By rate alone a rocket with 20 good flights ties with one with hundreds. Under 20 flights a rocket is listed apart as too new to judge |
| Satellites on board | Say nothing; estimate for every launch; estimate only where past flights support it | The last: same rocket, same fleet, within 60 km, at least three such flights (the last ten are used). Always called an estimate |
| Causes | Rewrite them in plain words; GCAT's own | GCAT's own (owner, 28 Dec 2026), so they update without anyone reading them |
| Launch sites that overlap | Spread them out; let the nearest win; one marker for sites under 16 px apart | One marker for those that can't be told apart, the nearest marker otherwise. A press opens the soonest launch and says "1 of 17 from" with Previous and Next |

## Decision
- **`launches_past`** (schema 1, optional): every orbital launch attempt since 1957 with its rocket, size, site, maker, outcome, cause and
  payloads, from the marts of D-133 and the satellite catalogue. If it can't be made, the run carries on without it (see Consequences).
- **`launch_records`**: the app works it out at start-up and on each data reload, and serves it at `/data/launch_records.json?v=...`.
  It is not a published dataset.
- **What counts:** a launch failed if GCAT scores it a failure, including those left in an unusable orbit. An explosion before
  lift-off is listed but is not a flight. A partial success is not a failure.
- **The page without `launches_past`** is the list alone under its old heading. With a schedule that is missing or over 48 hours old,
  the list says so and the past sections stay.
- **The globe's markers** are drawn on the canvas, which takes the pointer, so a drag that starts on a marker still turns the globe.
  A button over each marker serves the keyboard and screen readers. A site behind the Earth has no marker.

## Data hygiene
| Input | How it gets here | Kept fresh by | If it stops |
|---|---|---|---|
| Planned launches | Launch Library 2, one request a run (D-118) | Every run | Hidden once over 48 hours old |
| Past launches, outcomes, causes, rocket sizes | GCAT, daily files (D-133) | Every run | The last good file stays; the page says the date it runs to |
| Fleet names for the estimates | The satellite catalogue | Every run | No estimate |
| Rocket outlines (boosters, nose cones, fins) | By hand, `SHAPES` in `launches_page.js`, general knowledge | Nothing: called approximate on the page | A rocket that isn't there gets a plain outline, with boosters if GCAT lists them. Heights are always GCAT's |
| The crew of Challenger | One fixed fact, NASA's page on STS-51-L | Doesn't change | Not applicable |

No one-off download is left behind the page. The tests' copy of `launches_past` was made by the export itself.

## Evidence
Real data, 28 Dec 2026: 7,464 launches and 508 failures since 1957, of which 248 passed 100 km and 83 reached the wrong orbit; with 11 lost before lift-off, 519 are
listed. 55 rockets flew in the past two years: 3,760 flights, 148 failures. The figures match the approved mock-up.

## Consequences
- The past sections appear after the first pipeline run that follows the merge, not at the merge.
- Rocket names are GCAT's in the records and Launch Library 2's in the list. A rule links them, and a rocket it can't link shows no record.
- The estimate says nothing for a new rocket or a fleet's first flights.

- Publishing needs no change to `infra/state/sattrack_state.py`: it uploads every file the export's manifest lists. As with the other optional
  datasets, once the app serves `launches_past` it refuses new data that lacks it, so a run that couldn't make it leaves the whole
  site on the previous run's data until the next good run or a restart. GCAT being unreachable doesn't cause this, because the warehouse
  keeps its last good copy; a broken contract or fewer than 5,000 launches would. `fleet_profiles` avoids it with a rule in that script.

## Revisit when
- A run leaves out `launches_past` (then keep the last one in the pointer, as for `fleet_profiles`).
- Past schedules are kept (the page could then say how far dates usually slip).
- Launch Library 2 gives the number of satellites, or GCAT changes its failure codes.
- The records file passes 100 KB, or a rocket is linked to the wrong record.

## Related
D-118, D-130, D-132, D-133.
