# D-121 The top bar: five labels, each a page, one search, no menus; site info in the footer

**Status:** Accepted · **Date:** 2026-12-23 · **PRs:** this PR (feature/minimal-top-bar)
**Component:** the top bar (`app/layouts/layout_navbar.py`, `app/callbacks/callback_navbar.py`,
`app/core/page_shell.py`, `assets/13_topsearch.js`, `assets/04_shell.css`), the footer
(`app/layouts/components/footer.py`), the Events page's Passes link (`app/layouts/layout_events.py`), the Fleets index's
links (`app/core/fleet_pages.py`) · **Tier:** light (contained: no address moves, every page stays; the bar can change
again in one PR)
**Supersedes:** D-059's top-bar option N2 and the look refresh's menu (owner's menu B, 12 Dec 2026: Tracker, Fleets,
Events, Tools, Explore, Data, Site info, each but Tracker a drop-down). The rest of D-059 and D-090 stands.

## Context
The bar had seven labels, six opening drop-downs with 39 entries between them: Fleets (18), Explore (9), Events (5), Site
info (4), Data (2), Tools (1). Constellations and systems were listed twice (Fleets and Explore); Tools held one entry; a
phone needed three taps (menu, label, entry) to reach any page. The owner's minimalist redesign (mocks artifact
"Minimalist SatTrack mocks", 23 Dec 2026) chose, in round 1, direction B "Globe and search" (four labels and a search
that finds satellites, fleets and pages; site info and the update time in the footer), and in round 2: Fleets as its own
label, second after Tracker (min2-fleets=A, "Fleets expected here, re. fleet lifecycle and growth"), and the data-updated
time as a thin line in the top bar (min2-stamp=B, accepting that full screen hides it). The owner had also asked that the
tracker and the other Dash pages share the server pages' frame and bar ("Yes, leave for now and wait for minimalist
redesign"); D-120 had made the server pages' bar the Dash bar's twin, drawn from one definition.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| Keep the menus (look refresh) | No work | 39 entries in drop-downs; three taps on a phone; duplicates | Every new page lengthens a menu |
| A · Quiet bar: six plain labels (Tracker, Fleets, Passes, Events, History, Data), labels on show on phones | Each label a page; no search change | Six labels crowd 768-900 px; a phone shows labels in two rows | Passes keeps a label of its own |
| **B · Globe and search, round 2: five labels (Tracker, Fleets, Events, History, Data), a search that also finds fleets and pages, tabs on phones** (owner's pick, chosen) | Fewest controls; one tap to any label on a phone; search reaches every page and fleet | Passes moves one click deeper (via Events or search); the search's fleets and pages travel with each page (about 10 KB uncompressed) | New pages join a label's page and the search list, never the bar |

## Decision
- **One definition** (`layout_navbar.py` `SECTIONS`): Tracker `/sat_visualisation`, Fleets `/fleets`, Events `/events`,
  History `/explore`, Data `/sources`, in that order; the brand goes home. The Dash bar (`create_navbar`) and the server
  pages' bar (`topbar_html`, through `page_shell.Shell.topbar`) draw it with the same ids, classes and links. No
  drop-downs: each label opens a page. The lit label is the page's (`section_for`): Events for `/events`, every Events
  page under `/events/` (D-115) and Passes; History for the Explore pages; Data for Sources; none for FAQ and About. The
  lit label carries `aria-current="page"` (server pages write it; on Dash pages `13_topsearch.js` sets it from the class).
- **Widths.** One line from 768 px: brand, search box (160 to 480 px), labels, update time. Below 900 px the search is an
  icon that opens the box under the bar; below 1100 px the time reads "Updated 22 Dec, 15:18 UTC" instead of "Data
  updated 22 Dec 2026, 15:18 UTC" (screen readers get the full line at every width). On phones (under 768 px) the labels
  are five tabs along the bottom (56 px, an icon over each name; `--st-tabs-h`, which the tracker's height subtracts) and
  the bar keeps the brand, the short time and the search icon. A phone on its side (under 500 px tall, e.g. 740 x 360)
  keeps the labels in the bar as from 768 px instead: tabs would take a sixth of the screen and squeeze the tracker's
  card. The tracker's full screen covers the bar and the tabs; the tracker's card and sheets sit on the tabs.
- **Search** (`13_topsearch.js`): results grouped Fleets (up to 3), Satellites (up to 8, as before), Pages (up to 3);
  names that start with what was typed first. Fleets: each constellation, system and operator with a page on `/fleets`,
  largest first, and Space stations (the tracker's filter) when any is working; choosing one opens its page (round 2's
  knock-on change). Pages: every page the bar, the footer and their pages lead to, only those the data has, each with a
  few more words (its old menu name among them, e.g. "passes over me"). The fleets and pages travel in the box's
  `data-extra` attribute (`search_extras`), so they show before the satellite list loads. The placeholder says "Search
  satellites, fleets and pages" (see the open question in Consequences).
- **Footer** on every page, Dash and server-written: Sources, FAQ, About, Data definitions, Changelog, Report a problem
  (`FOOTER_LINKS`), above the version line.
- **Where each old menu entry went** (no address moves, so nothing redirects; every old address still answers 200):

| Old menu entry | Now |
|---|---|
| Tracker | Tracker label |
| Fleets › each fleet, Space stations | Rows on `/fleets` (Fleets label) and search results; Space stations linked on `/fleets` when the data has any |
| Fleets › All fleets | Fleets label |
| Fleets › All constellations, All satellite systems | Linked on `/fleets` ("compared in History") and rows on History's page |
| Events › All events | Events label |
| Events › Coming down soon, Re-entered objects, Close passes, Orbit changes | Cards on `/events` (as before) and search |
| Events › Upcoming launches | The Coming up strip on `/events`, or a plain link there when the strip is not drawn; search |
| Tools › Passes over me | "Passes over you" link on `/events` (Passes joins Events) and search; Passes lights Events |
| Explore › summary and each view, Re-entries in numbers | History label (the summary), whose rows open each view; search |
| Data › Sources | Data label and footer |
| Data › Data definitions | Footer; linked on Sources; search |
| Site info › About, FAQ, Changelog, Report a problem | Footer; search |

## Evidence
23 Dec 2026, on the sample data and the 22 Dec live copy: `tests/app/test_top_bar.py` (the definition, the time's
wording, the footer on both kinds of page, the search's fleets and pages, every old menu address answering and one click
from a label or the footer), `tests/app/test_callback_navbar.py` (the lit label per address),
`tests/app/test_fleet_pages.py` (the server bar and footer are the Dash ones), E2E `tests/e2e/test_top_bar.py` (at
1440, 1366, 1280, 1024, 900, 768, 390 and 360 px on a Dash and a server page: nothing off the side, the five labels on
screen, uncovered and not cut off, 44 px tall or more on phones, the search box or icon by width, the time on screen;
each label opens its page lit with `aria-current`; the search finds a fleet, a page and a satellite by mouse, touch and
keyboard; the time goes in full screen and comes back; the footer's links lead somewhere),
`tests/e2e/test_production_controls.py` (every bar and footer control has an effect check).

## Consequences
- Passes is one click deeper than when it had a label in the 20 Dec order; the search finds it by "passes over me".
- History's page is the Explore summary at `/explore`; the address stays (no redirect needed). The Data label opens
  "Sources and credits" until a Data page with downloads exists.
- The placeholder does not say "ask": the search matches names, it does not answer questions. "Search or ask" waits for
  the question feature (roadmap direction, 12 Dec 2026).
- Later PRs of the redesign (not here): the tracker's full-screen globe with corner controls, the home page's row of
  four figures, the Events list redesign.

## Revisit when
- A question-answering search ships (the placeholder becomes "Search or ask").
- A Data page with the catalogue download exists (the Data label moves to it; Sources stays in the footer).
- A sixth top-level area is proposed: it joins a label's page or the search, or this record is superseded.
- Click counts or a first-click test show visitors missing Passes under Events.

## Related
D-059 (top-bar option N2 superseded here), D-090 (the look refresh), D-108 and D-115 (Events addresses and lit label),
D-112 (the Events page), D-120 (the Fleets section and the shared page frame), D-044 (design tokens).
