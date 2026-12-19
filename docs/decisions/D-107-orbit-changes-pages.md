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

Gradual climbs and descents (owner, 19 Dec 2026: design round 3, option E, "drift-r3=E"): manoeuvre detection
(D-092) finds steps, so a slow, continuous climb or descent is mostly missed. STARLINK-3560 (NORAD 51859), for example,
fell about 69 km over 26 Jun to 21 Jul 2026 with only two small steps found. Both height charts (the card's past year
and the history's whole life, every span) now shade each such stretch with a faint amber band (`--st-gradual`, #E6A23C,
13% opacity; 32% on hover, focus or tap) the full height of the plot, behind the line and the steps, which are
unchanged. There is no text on or under the chart for them: a tap, hover or keyboard focus on a band shows a small
tooltip ("Climbed 37 km in 2 weeks" / "3 Sep to 18 Sep 2026"; "Descending: 31 km in 2 weeks so far" when it runs to the
last day of data; days when under 2 weeks, rounded weeks otherwise, as in the mock), and one muted line under the chart,
"Shaded: a gradual climb or descent. Tap or hover one for details.", shows only when the chart has a band (its line is
kept, blank, otherwise, so the card doesn't change height). Each band is focusable with an accessible name.
Earlier rounds rejected text on the chart (A, B), text under the chart (C) and a list (D), which grows long for a
satellite with many changes.

The rule is worked out in the browser (`gradualStretches` in `static/viewer/orbit_changes.js`, named constants
`GRADUAL_*`) from the daily mean heights the history route already returns, once over the whole life; a span shows the
stretches that end inside it. No pipeline or data-contract change, and it is separate from manoeuvre detection:
- Rate: over a window of 3 daily points ahead, the height moves at least 0.5 km a day.
- Join: such days at most 3 days apart join one stretch (it then runs 3 points past its last such day).
- Keep: a stretch is kept if it lasts at least 5 days and moves at least 10 km net.
- Merge: kept stretches in the same direction less than 8 days apart become one.
It matches the design round's script exactly: STARLINK-3560's past year gives 2 stretches (26 Jun to 21 Jul, -69 km;
18 Nov to 30 Nov, -31 km, ongoing) and QIANFAN-215 (NORAD 69814) since launch gives 4 (31 Jul +25 km, 3 Sep +37 km,
20 Sep -16 km, 14 Oct to the end +129 km, ongoing). About says the shading shows gradual changes found by this rule, that
they are not counted as manoeuvres and that the chart doesn't say why a satellite moved.

Note, 19 Dec 2026 (shells round 1, option B, with the owner's changes): "Where it flies" names every line. Each
label takes the first clear spot as before; a name with no clear spot goes into a small key under the drawing (one
row per kind of line: "This satellite", "Busy heights") instead of being dropped, and a scale line breaks around a name
rather than block it. Hover, tap or keyboard focus on a line shows what it is, its height and its date in the gradual
bands' tooltip. Busy heights (the ISS, GPS, geostationary) are drawn only inside the drawn range; a space station's
range takes in the ISS. On Orbit history a date slider runs over the height chart's span (Whole life / Past 5 years /
Past year; changing the span puts it back at "Now"), with Previous / Next manoeuvre buttons that jump to the day after
each manoeuvre, a tick per manoeuvre and amber marks for the gradual stretches. The range drawn covers every height
the slider can reach in the span (each day's mean height, the height held at its start and the height now, with room),
so the satellite's line never leaves the view; a day with no reading holds the last height seen and says when. The
manoeuvre card keeps a simpler drawing (named lines and tooltips, no slider). The "before" line stays out (#202);
matching a satellite to its own constellation's typical height is left to #201.

Note, later on 19 Dec 2026 (owner, on the first build: "weird captions" while clicking through; stops "only take you
through 15%"; the Starlink label "moves ... like it's tracking"): the drawing has three label places that never meet.
The busy heights' short names sit, muted, beyond the left ends of their lines ("ISS", "Starlink"; the tooltip says
"Typical Starlink height"; neighbours closer than a label share one, "ISS · Starlink", else only the one nearest the
middle of the range is drawn), placed from
the span's range alone, so they never move with the slider. The scale takes one even step, the smallest with room for
every label, all labelled on the right. The satellite's height sits next to its dot and dodges. Scale and busy-height
lines break under the satellite's label. The sentence above describes the day shown ("On 2 Jul 2026 it flew at 520 km,
..."; "Flies at ..." at Now). Previous / Next now step through stops in date order: the day after each manoeuvre, the
middle of each gradual change, and steady spells, where the daily mean height stays within ±2 km of the middle of its
band for at least 7 days (readings at most 5 days apart; `STABLE_*` in `orbit_changes.js`), one stop at the middle,
or one per 30% of the span for a longer spell. The middle, not the start, because the start is the day after the
manoeuvre that began it, which is already a stop. On the sample no two stops are more than 30% of the span apart. The
shells fill the width the labels leave (about 70 to 85% of the drawing, owner: "closer to 2/3", no empty space), with
a flatter Earth so its surface always spans the drawing. Side by side on a laptop, the height chart grows to fill its
panel to the height of "Where it flies", so neither panel has empty space at its foot. Both panels, and the card's drawing, keep one height at each screen
width whatever the satellite, span or day (owner): the sentence takes two lines, the key one line (an absent row is
kept, unseen), the readout two lines and the buttons' row a fixed height.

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
- Gradual climbs and descents: faint amber bands from the browser-side rule above, details in a tooltip, not counted
  as manoeuvres.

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
- The gradual-change rule is wanted elsewhere (lists, counts, the API) or in the pipeline: then move it there with
  its constants and tests, so there is one implementation; or visitors read the bands as manoeuvres.

## Related
D-092 (thresholds), D-102 (delivery), D-106 (data build), D-097 (close passes), roadmap 7.3, 7.20.
