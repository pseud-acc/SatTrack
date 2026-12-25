# D-109 Explore pages get Now and Over time tabs; Now keeps today's pictures, cleaned up

**Status:** Accepted · **Date:** 2026-12-22 · **PRs:** this PR (docs); build PRs to follow
· Amended 22 Dec 2026: the Data button stays hidden until the data workbench ships (owner) · Amended 24 Dec 2026: shown again as "Get this data", opening the matching Data section page (`/data/<dataset>` with the page's filter; on Over time the yearly history), v2.35.0
· Amended 25 Dec 2026: the last five pages' Over time (Orbits, Space junk, Re-entries in numbers, Constellations,
Satellite systems) built together in one PR at the owner's request, v2.36.0: stacked panels on one year axis
(`app/core/explore_panels.py`) from `history_yearly`, `fleet_yearly`, the re-entry datasets and `debris_breakups`
(D-125), picked over six mock rounds (https://claude.ai/artifact/ReoNzK7RAg1zP9nTjFFvMR). Every text of a chip's view
describes that chip's set; where the two tabs count different sets (GCAT's catalogue against Space-Track's tracked
objects) both numbers stay, with an ⓘ beside each total saying why they differ (owner).
**Component:** the Explore layout and renderers (`app/core/explore_render.py`, `app/core/explore_data.py`,
`app/layouts/`), the History landing page, the `history_yearly` and `history_summary` datasets (#208, #209)
· **Tier:** full (it sets the structure of every Explore page and the History narrative)

## Context
On 20 Dec 2026 the owner set the site's narrative: the lifecycle of everything in orbit, and the growth of
humanity's footprint in space since 1957, told for both casual visitors and specialist readers (a telecoms analyst,
an environmental researcher, a defence journalist). The nine Explore pages describe only what is in orbit now, as
nine unrelated tiles. Mock rounds held on 21 and 22 Dec 2026 settled the structure and each page:
- History and Over time mocks: https://claude.ai/artifact/SDon8ZWbHRreJWK25a4PCL (rounds 1 to 7).
- Explore Now mocks: https://claude.ai/artifact/F2vDSRh5KWyWCvdzu7qFZG (rounds 1 to 4).
- Owners page options (superseded by the Countries pick): https://claude.ai/artifact/WYnmTjqAJuxcH1qmAj7Go8.

The data for the Over time views is published by the pipeline as `history_yearly` (#209, first exported
21 Dec 2026 23:16 UTC) and `history_summary` (#208).

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| Keep Explore as nine "now" pages | No work | No history; tiles without a story | History would need a separate section |
| Toggle between now and all time on each chart | One chart per idea | The reader sees then and now in isolation, never side by side (owner, 21 Dec) | Hard to compare |
| **Two tabs per page, Now and Over time, plus a Data button** (chosen, "T2") | Now keeps today's strong pictures; Over time adds growth; Data opens the rows behind the page | Two views to maintain per page | The data workbench replaces the Data target later without a new control |
| Three tabs, the third opening the data | Same content | A tab that leaves the page surprises people | Same |
| New pictures for every Now page | Fresh look | Round 2 mocks lost information the current pictures carry; owner preferred today's pages | — |

## Decision
**Structure**
- Every Explore view page has a header (title, one sentence stating the main finding with its figure), then two tabs,
  **Now** and **Over time**, and a **Data** button at the end of the tab row. Data opens the tracker list with the
  page's filters set (today's `flt()` links); it will open the data workbench, with the same groupings, once that
  exists. It is never a dead control.
- The Explore landing is the lifecycle page approved in History round 3: stage counts (catalogued, working, left in
  orbit, came down), the main chart with hover notes for key years, and the views grouped by stage.
- Over time follows the History round 6 style: yearly bands from real yearly figures (no smoothed joins), labels with
  icons and counts on the right, a labelled totals strip, measure chips, and boxed small charts with dashed decade
  lines and hover values. The round 7 restyles were rejected.
- Countries are counted by **owner at launch** in Over time, so the USSR stays the USSR.
- Debris is dated from the break-up that created it (GCAT separation date), not from its parent's launch (#209).
- No ring, donut or radial-gauge designs, and no basic bar charts, in new work (owner, 5 and 21 Dec); the existing
  Satellite systems cards are kept by the owner's choice (below).

**Now tab, page by page** (owner's picks, 22 Dec 2026)
| Page | Now tab |
|---|---|
| Countries | Four small world maps, one per kind (working, inactive, rocket bodies, debris), log shading, top three owners under each; owners with no country listed under the maps; then today's "What each owner has in orbit" squares card. Replaces today's shaded map, owner tiles and treemap. |
| Operators | A dot field of working satellites (one dot per 10, grouped by operator, coloured by kind of operator) with a strip of the four operator-kind counts; the twelve largest. |
| Missions | Today's page, cleaned up. Each picture must say something the others do not. |
| Orbits | Today's to-scale Earth drawing and colours, with each band's number in its label colour; today's working-by-altitude chart; the all-objects card as grouped bars per orbit band (owner's request), not stacked. |
| Constellations | Today's page, cleaned up. |
| Satellite systems | Today's page (system cards), with a small clean-up. |
| Launches | Today's rocket drawings unchanged; the launch-site map cleaned up; today's launches-by-year chart kept, cleaned up, with notes for Fengyun 1C and the first Starlink launches. |
| Space junk | One figures strip (replacing the three figures and three repeated cards); junk by orbit band, debris sources and junk by owner as square rows; names in normal case. |
| Re-entries | Today's page, cleaned up; its by-year and by-decade charts move to Over time. |

**The clean-up, applied to every Now page**
- Panel titles state the finding ("54% of what's in orbit today went up since 2020"), not the chart type.
- At most one figures strip per page; no figures repeated in cards.
- Legend in the panel header; a one-line caption; longer method text folded under "How this is counted".
- Names in normal case ("Fengyun 1C", not "FENGYUN 1C"); every bar, row and year has hover figures.
- The "Show on the globe" button gives way to the Data button; rows still open the globe filtered.
- Phone layouts are designed per drawing: SVG drawings must not shrink their text below the site minimum.

## Evidence
Mock pages above, built on the live data of 20 and 21 Dec 2026 and checked headless at 1280 and 390 px with no
script errors. Figures checked against `build_explore` on that data (for example 32,735 tracked objects; the United
States owns 17,140, 75% of working satellites; China owns 3,679 debris pieces; Falcon carried 12,768 of 16,630
working satellites; 54% of objects in orbit were launched since 2020). Over time coverage per page: #209's body.

## Consequences
- Build order: Now clean-up and tab shell first (one PR per two or three pages), then the landing page, then Over
  time one page per PR.
- E2E tests cover both tabs and the Data button on every page; no coverage is cut.
- Findings sentences are computed from the data at render time; none are typed in.

## Revisit when
- The data workbench ships (the Data button's target changes).
- A page's finding sentence stops being true on fresh data in a way the rule does not cover.
- Phone testing shows a kept drawing cannot be made legible at 360 px.

## Related
D-059 (Explore pages), D-075 and D-077 (Re-entries), D-086 (lifecycle table), D-061 (operator groups), D-108,
#208, #209.
