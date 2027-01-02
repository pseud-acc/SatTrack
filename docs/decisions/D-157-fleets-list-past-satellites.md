# D-157 Fleets list the satellites no longer in orbit

**Status:** Proposed (the owner asked for it on 2 January 2027; awaiting their look at the build)
**Date:** 2027-01-02 · **PRs:** v2.62.0 (`feature/fleet-past-satellites`)
**Component:** `app/core/fleet_past.py`, `app/core/fleet_pages.py`, `app/core/launch_history.py`, `app/core/state.py`, `static/pages/fleets.js` · **Tier:** light

Extends D-120 (the Fleets section). Uses D-086's Full history dataset.

## Context
The owner: "operators page (and any fleets page) show the historic satellites (inactive) ones too", with Astrix as the example: one satellite, Copia, which came down in
January 2025. The Satellites tab came from the tracker's objects, so it held only what has a public orbit today. On 2 January 2027, 9,654 payloads were in no list,
and an operator whose satellites had all come down had no list at all.

## Decision
1. A fleet's satellites are the tracker's, as before, and every other payload Full history gives the fleet, by the rules `fleet_yearly` counts with. An operator's are those it
   ran when they came down; for one that runs nothing today, those it launched. The list and the chart so cover the same satellites: checked on every fleet, the number come down is the same.
2. Each says what became of it in the words a launch's page uses: came down (with the date, no closer than GCAT gives it), lost from tracking, left Earth orbit. One still up without
   an element set says "No public orbit".
3. A name is a link only where there is a page: the satellite's, or its re-entry's.
4. A fleet with nothing working shows what it flew on the first tab. A working fleet says there how many are no longer in orbit.
5. A choice above the list (All, Working, Not working, No longer in orbit) never changes the order.

## Trade-offs
| Option | For | Against |
|---|---|---|
| **Read Full history in the pass the launch pages already make** | No new dataset, no second pass over a large file | The Fleets list depends on that dataset; without it the list is the tracker's, as before |
| A new pipeline dataset per fleet | Smaller to read | One more file to keep in step, for records already published |

Constellations and systems with nothing working still have no page of their own (D-120); their satellites are under their operators.

## Revisit when
- A retired constellation should have a page.
- The store's memory matters: the past satellites take about 2 MB in each worker.
