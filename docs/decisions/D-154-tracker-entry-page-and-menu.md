# D-154 Tracker opens a page of what to watch; its list has two steps, filled from the data; the tracker keeps its address

**Status:** Proposed: the owner chose each part from the mock-ups on 2 Jan 2027; awaiting their look at the preview
**Date:** 2027-01-02 · **PRs:** this branch (`feature/tracker-entry`)
**Component:** `app/core/tracker_entry.py` (the page, and the rules that fill the list), `static/viewer/tracker_entry.js`, `assets/08_tracker_entry.css`,
`app/layouts/layout_navbar.py`, `assets/13_topsearch.js`, `assets/04_shell.css` · **Tier:** hard to reverse (a public address; what the first label in the bar does)

## Context
Tracker was the only label whose press gave a tool with no introduction: some 16,700 dots and a filter panel. It had no list either, so nobody could see from the bar
that the tracker can show Starlink alone, or only the weather satellites. The owner asked for an entry page, for a list like the one a rival site has, and, on
the first drawing, that the page show the 3D globe and not a flat map, because that is what it leads to.

## Options
What pressing Tracker does:

| Option | For | Against |
|---|---|---|
| **The page of what to watch** (chosen) | A first visit starts with something to follow; the page can be found in a search engine | Someone who comes for the globe each day has one more press, or keeps `/sat_visualisation` as a bookmark |
| The tracker, with the page in its list | Nothing changes for regular visitors | The page is found by few |

The list:

| Option | For | Against |
|---|---|---|
| **Two steps: what satellites are for, then what there is of each** (chosen) | Short at every moment; the same on a phone | The second step has to be reached with a mouse, a thumb and a keyboard |
| One wide panel with everything | No second step | About 45 entries at once; a long scroll on a phone |

Which fleets are in it:

| Option | For | Against |
|---|---|---|
| **A rule over the data** (chosen) | New fleets appear and empty ones leave by themselves; counts cannot go stale | Some names people know may be missing until the data gives them a purpose |
| A list kept by hand | Exactly the names we would choose | Goes stale; the site runs unattended |

## Decision
1. **The label opens `/tracker`**, written by the server in full. **`/sat_visualisation` is still the tracker**: every link, bookmark, search result and shared view opens it as
   before, nothing in it has changed, and it stays in the sitemap. "Full tracker" is the first entry of the list, and the page's one main button.
2. **The page** asks what to watch. On the left, six well-known spacecraft and six whole groups; on the right the front page's globe with the whole Earth in view. A spacecraft
   shows one trip round the Earth, what it is over, its height, and when it next passes above a place the visitor chooses. A group lights up. Every choice is a link into the tracker
   until the globe can answer, so the page works without scripts and without WebGL.
3. **The list has two steps.** The first names eight things satellites are for; the second holds what the tracker can show of one. With room the second is beside the first and
   stays while the pointer crosses other groups on its way to it. On a phone it takes the first one's place, with a way back. Arrow keys work in both.
4. **What is in a group is a rule.** Fleets are the constellations, satellite systems and operators to which `fleet_profiles` gives the group's service, when most of their working
   satellites have the matching GCAT purpose; largest first, eight at most, none twice. Then the satellites `satellite_uses` picks by rule. Then all with that purpose. What has nothing to show is left out.
5. **A count is what the tracker shows when the entry is opened.** Space stations has none: the filter shows the stations' parts and the craft that visit them, and a number would be read as the
   number of stations.
6. **The place** is read from Passes' saved place when there is one, stays in the browser, and is never sent.
7. This is an exception to D-147's limit of six entries in a list, as In orbit's is (D-153): eight groups, each with a short list.

**Supersedes** D-147 and D-153 where they say Tracker has no list and stays a link.

## Evidence
- Each count and each fleet in the list is worked out again with plain pandas in `tests/app/test_tracker_entry.py`, through the same query the tracker reads.
- The page and the list are measured at seven widths, and the list is worked by mouse, touch and keyboard, in `tests/e2e/test_tracker_entry.py`.

## Consequences
- What the page shows is not carried into the tracker beyond the choice itself: the tracker opens at its own distance, without the path and without the chosen place.
- "Choose your own filters" and "only space junk" are not in the list: the tracker has no address that does either.
- A fleet that `fleet_profiles` does not hold, or calls "other", is missing from the list. The fix belongs in that dataset, not here.
- The outlines of the countries (`/tracker/lands.json`) are read by the browser, so the page can say what a spacecraft is over every second without asking the server.

## Revisit when
- Visits to the tracker fall after this ships: the extra press costs more than the page gives.
- The tracker gains an address that opens its filter panel or shows junk alone: add the entry.
- A group has more than eight fleets people ask for by name.

## Related
D-129 (the front page's globe), D-144 (the same globe on What satellites do), D-147 (the menu), D-148 (UX rule N8), D-153 (In orbit and the lists on a phone), D-134 (fleet_profiles).
