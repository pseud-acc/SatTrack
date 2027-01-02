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
   ran when they came down; for one that runs nothing today, those it launched. So one rule says what is a payload and whose it is, for the satellites the tracker holds too: GCAT's.
   On 2 January 2027 all 1,458 lists had the same total, working, not working and came-down counts as the figures over time.
2. Each says what became of it in the words a launch's page uses: came down (with the date, no closer than GCAT gives it), lost from tracking, left Earth orbit. One still up without
   an element set says "No public orbit".
3. A name is a link only where there is a page: the satellite's, or its re-entry's.
4. A fleet with nothing working shows what it flew on the first tab. A working fleet says there how many are no longer in orbit.
5. A choice above the list (All, Working, Not working, No longer in orbit, and the rarer kinds below) never changes the order.

## Where two totals came from
The first build took the tracker's rows as they were, and 37 lists differed from the figures over time, by 14 at most. Each is now settled by rule, with no list of names.

| Why they differed | Satellites | Which was right | Rule |
|---|---|---|---|
| Space-Track types a stage, an adapter, a part or a piece of debris as a payload | 77, such as four Starlink deployment rails and an Ariane 5 stage | The figures over time | Left out |
| Of those 77, the largest piece of a satellite that broke up (Kosmos-2251, Iridium 33 and four others); GCAT types it as debris | 6 | Both: the satellite flew, and what is left is debris | Listed as "Broke up", outside the total, with a sentence saying so |
| Space-Track types a payload as the stage it is bolted to, or as debris | 29, such as KS-1Q | The figures over time | Listed, with no link: the page under that number is the stage's |
| CelesTrak's list hasn't got a satellite yet that its programme's others are in | 6: OneWeb 3, Starlink, Kuiper and Hulianwang Digui 1 each | The figures over time | Listed |
| CelesTrak's Globalstar list keeps 3 of the first generation; the figures over time name a programme by what most of it is (D-086) | 3 | Neither is wrong | The list follows the figures over time. All three are in the Globalstar operator's list |

Two more differences on the same page:
- **Working.** The tracker's status counts a satellite that still transmits after its mission ended (114 of them); the figures over time don't (D-120). The status stays as on the
  satellite's own page, and a sentence on the list says how many and why.
- **Joined to another craft.** A module or a visiting ship is in no count of satellites in orbit, so the list has it as a kind of its own.

The tracker itself still goes by Space-Track's types and CelesTrak's lists, so "See these on the globe" can show a few more or fewer than the page's list.

## Trade-offs
| Option | For | Against |
|---|---|---|
| **Read Full history in the pass the launch pages already make** | No new dataset, no second pass over a large file | The Fleets list depends on that dataset; without it the list is the tracker's, as before |
| A new pipeline dataset per fleet | Smaller to read | One more file to keep in step, for records already published |

Constellations and systems with nothing working still have no page of their own (D-120); their satellites are under their operators.

## Revisit when
- A retired constellation should have a page.
- The store's memory matters: the past satellites take about 3 MB in each worker.
