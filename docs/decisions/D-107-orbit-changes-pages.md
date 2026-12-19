# D-107 Events > Orbit changes pages: trails from the tracker's element sets, history on demand

**Status:** Proposed · **Date:** 2026-12-18 · **PRs:** this PR
**Component:** app pages (`app/core/orbit_changes.py`, `static/viewer/orbit_changes.js`) · **Tier:** light (contained)

## Context
The owner signed off the designs in rounds 23 and 24 (17-18 Dec 2026): Events > Orbit changes with two tabs, "Recent
manoeuvres" (the close-pass house style: full-screen globe, Filter rail, key, band, one-third card) with the M2 trail
mark and S1 shells, and "Orbit history" (one satellite's whole life). The data comes from D-102 and D-106: a small
recent-manoeuvres file and a per-satellite history route, both held back behind `SATTRACK_ORBIT_CHANGES`. The app has
512 MB and two workers; D-102 keeps history out of memory. The recent-manoeuvres records carry no position.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. Trails drawn in the browser from the tracker's own element sets** (`/data/objects.json`, satellite.js, as the tracker does) | No new data or server work; the same positions as the tracker; the browser usually has the file cached from the tracker | One ~2 MB fetch on a cold visit; satellites that have left the catalogue get no trail | Same engine as the tracker and Passes |
| B. Positions added to the recent-manoeuvres file by the pipeline | Smaller page | Positions go stale between runs; a contract change to D-106's file | Duplicates the tracker's propagation |
| C. Trails drawn at the manoeuvre's place in the past | Shows where it moved | Needs the old element set per event; the owner asked for "when and how much", not where | Could come later from the history files |

For the reference shells in S1 (the busy heights beside an orbit): **computed from the tracker's current element
sets** (the ISS, the typical, median, height of working Starlink and GPS satellites and of the
satellite's own constellation, and the geostationary height from the Earth's sidereal day), each a thin band of
±1.5 km so the satellite's own line stands out (owner, 18 Dec 2026), rather than figures typed into the page, because no published source for those bands was verified.

The shells band sits above a curved strip of the Earth's surface, with a break mark for the space between the ground
and the band that isn't drawn (round 26, owner, 18 Dec 2026: option A, "Earth's edge", over B, a small globe with a
lens). It replaces the earlier whole-range strip. Trails on the globe are 1 to 5 minutes of track (owner, 18 Dec
2026: shorter and less pixelated), drawn at the screen's own resolution.

Orbit history (owner, 18 Dec 2026): the picker shows one row of up to five suggestions (the ISS, Hubble and Tiangong
when they are in the data, then the two biggest recent movers) with "Browse more" opening three short lists of five.
An opened history comes first on the page and the page lands on it, from any link. "Where it flies" is a panel about
a third wide beside the height chart on a laptop, with one sentence from the data (its height against the nearest
busy height), and no label in the shells picture overlaps another label or a line: each label takes the first clear
spot from a list of candidates, and a browser test measures every label against every other and every line.

Addresses (owner, 19 Dec 2026: Events pages move from /explore/ to /events/): the pages ship at `/events/orbit-changes`
and `/events/orbit-history[/<SATCAT number>]` from the start, with no /explore/ address at all, so they need no
redirects; an /explore/ address for them shows the Explore summary like any unknown view. Re-entries and Close passes
move to /events/ in their own pull request, with permanent redirects from their old addresses.

## Decision
- Option A. Each satellite with a likely manoeuvre in the chosen window is a dot where it is at page load with a trail
  behind it along its track: length from the size of the change (2 to 12 minutes of track, log scale, 50 m to 200 km),
  opacity from its age over 30 days. One trail per satellite (its latest change in the window).
- "How long ago" counts from the data's own `generated_at` (the pipeline refreshes it every run), so the page and its
  counts agree with the file however old the visitor's cached copy is.
- Orbit history fetches `/data/history/<id>.json` when a satellite is opened; the address is
  `/events/orbit-history/<SATCAT number>` (replaced, not pushed, since Dash's router owns the history stack). The
  picker uses the tracker's `/data/search.json` (browsable lists: space stations, moved most, recently moved not
  Starlink).
- Cross-links: the close-pass card shows "Orbit history →" per satellite only when the page exists (`data-oh`); a
  history page's close passes open Events > Close passes at `#sat-<id>`, which selects that object's soonest pass.
- Pages and menu entry exist only with `SATTRACK_ORBIT_CHANGES=1`, as the routes (D-106).

## Evidence
Local preview, 18 Dec 2026, real data (local build of the store, manoeuvres to 30 Nov 2026): 2,717 recent
manoeuvres; with "Last 7 days" 790 manoeuvres by 705 satellites, 697 drawn (the rest no longer in the 15 Dec catalogue).
Globe ready with no console errors in headless Chromium on the laptop GPU at 1366 x 860 and 390 x 844. The ISS shows
224 likely manoeuvres since 2004.

## Consequences
- A cold visit fetches the tracker's objects file (about 2.2 MB Brotli) and satellite.js.
- Trails picture the change, not the burn; the About section says so (owner, 17 Dec 2026).

## Revisit when
- The objects file grows past about 5 MB, or the page's first trails take over 3 s on a mid phone.
- Manoeuvres older than 30 days are wanted on the globe (the file holds 30 days; D-102).
- A published source for constellation shell heights is verified (then cite it instead of computing).

## Related
D-092 (thresholds), D-102 (delivery), D-106 (data build), D-097 (close passes), roadmap 7.3, 7.20.
