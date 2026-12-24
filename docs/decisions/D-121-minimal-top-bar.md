# D-121 Minimalist redesign, direction B: five labels and a Tools menu, one search; home, Events and tracker picks

**Status:** Accepted · **Date:** 2026-12-24 · **PRs:** #244 (feature/minimal-top-bar)
**Component:** the top bar (`app/layouts/layout_navbar.py`, `app/callbacks/callback_navbar.py`,
`app/core/page_shell.py`, `assets/13_topsearch.js`, `assets/04_shell.css`), the footer
(`app/layouts/components/footer.py`), the home page (`app/layouts/layout_home.py`, `app/core/home_now.py`
`figures_row`), the Events page (`app/layouts/layout_events.py`), the Fleets index's Space stations card
(`app/core/fleet_pages.py`), the tracker's controls (`static/viewer/viewer.js`, `static/viewer/timebar.js`,
`static/viewer/viewer.css`, `assets/11_rail.js`, `app/layouts/components/filter_sidebar.py`) · **Tier:** light
(contained: no address moves, every page stays reachable; each part can change again in one PR)
**Supersedes:** D-059's top-bar option N2 and the look refresh's menu (owner's menu B, 12 Dec 2026: Tracker, Fleets,
Events, Tools, Explore, Data, Site info, each but Tracker a drop-down); D-103's home "Jump to" row and the W1 story
cards on home; D-112's Events cards (the page and its address stay). The rest of D-059, D-090, D-103 and D-112 stands.

## Context
The bar had seven labels, six opening drop-downs with 39 entries between them: Fleets (18), Explore (9), Events (5), Site
info (4), Data (2), Tools (1). Constellations and systems were listed twice; a phone needed three taps (menu, label,
entry) to reach any page. The owner's minimalist redesign (mocks artifact "Minimalist SatTrack mocks", 23 Dec 2026)
chose direction B "Globe and search" for every screen in round 1 (top bar, home, tracker, Events) and in round 2 Fleets
as its own label, second after Tracker (min2-fleets=A, "Fleets expected here, re. fleet lifecycle and growth"), and the
data-updated time as a thin line in the top bar (min2-stamp=B, accepting that full screen hides it). The owner had also
asked that the tracker and the other Dash pages share the server pages' frame and bar ("Yes, leave for now and wait for
minimalist redesign"); D-120 made the server pages' bar the Dash bar's twin.

On the first preview of this PR (24 Dec 2026) the owner said: "Passes is now buried - almost impossible to find. It
should go back to tools > passes (as other tools may pop up)"; "Space stations is far too hidden - no way a user finds
it unless specifically told about it"; and that the home and Events picks were missing.

**Where Passes has sat.** D-081 gave Passes its own tab. The 20 Dec navigation research (artifact "SatTrack
navigation", 20 Dec 2026) argued "No vague containers (Tools, Explore, Site info)" and the owner chose content labels
with Passes among them. D-103 lists "Tools › Passes". `docs/ROADMAP.md` (Tools) defines a tool as something that takes
the visitor's input (a place, a satellite, a date) and works out an answer: Passes now; later height history (7.3),
compare and the embed builder (7.17). Round 1 B moved Passes into Events; the owner reversed that on 24 Dec.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| Keep the menus (look refresh) | No work | 39 entries in drop-downs; three taps on a phone; duplicates | Every new page lengthens a menu |
| A · Quiet bar: six plain labels (Tracker, Fleets, Passes, Events, History, Data) | Each label a page | Six labels crowd 768-900 px; phone labels in two rows | Passes keeps a label; later tools have no home |
| B as first built: five labels, Passes inside Events | Fewest controls | Passes "almost impossible to find" (owner, 24 Dec) | Later tools have no home |
| **B with Tools: five labels plus one Tools menu holding Passes over me** (owner, 24 Dec; chosen) | Passes one tap from the bar; later tools slot in under a defined rule (ROADMAP), so Tools is no vague container | The bar's only drop-down; six tabs on a phone (60 px each at 360) | Height history, compare and the embed builder join Tools |

## Decision
- **One definition** (`layout_navbar.py` `SECTIONS`, `TOOLS`, `bar_model`): Tracker `/sat_visualisation`, Fleets
  `/fleets`, Events `/events`, History `/explore`, Tools (a menu: Passes over me `/passes`), Data `/sources`; the brand
  goes home. The Dash bar (`create_navbar`) and the server pages' bar (`topbar_html`) draw it with the same ids. Tools is
  the bar's **only drop-down**: a button (`aria-expanded`, `aria-controls`) opening a short list; Enter, Space or a tap
  opens it and moves to the first entry, the arrow keys move, Esc or a tap elsewhere closes it (`13_topsearch.js`). Its
  rule: a tool takes the visitor's input and works out an answer (ROADMAP). The lit label is the page's (`section_for`):
  Events for `/events` and every page under `/events/` (D-115); Tools for Passes; History for the Explore pages; Data for
  Sources; none for FAQ and About. A lit link carries `aria-current="page"`.
- **Widths.** One line from 768 px: brand, search box (160 to 480 px), the labels, update time. Below 900 px the search is
  an icon; below 1100 px the time reads "Updated 22 Dec, 15:18 UTC". On phones (under 768 px) the labels and Tools are six
  tabs along the bottom (56 px, an icon over each name). While Tools holds one entry its tab goes straight to Passes over
  me (owner, 24 Dec 2026: "go straight to Passes for now"); with a second tool it opens its list above the tabs (one tap
  to open, one to choose, the same control as on a laptop; built and tested now, assets/13_topsearch.js). A phone on its side (under 500 px tall) keeps the labels in
  the bar. The tracker's full screen covers the bar and the tabs.
- **Search** (`13_topsearch.js`): before anything is typed, five first suggestions (home pick B: the old "Jump to"
  links): ISS, Hubble, Tiangong (each only when the data holds it; they open the tracker with it selected), Starlink's
  fleet page and Space stations. Typed: Fleets (up to 3), Satellites (up to 8), Pages (up to 3); names that start with
  the text first, then a word that does ("iss" or "station" finds Space stations first). Placeholder "Search satellites,
  fleets and pages".
- **Space stations, always shown** (owner, 24 Dec): pinned card at the top of `/fleets` above the tabs; first fleet in
  search; the "Space stations only" switch moves to the top of the tracker's Filter panel, beside the count. All three open or set
  D-103's existing filter (`?stations=1`, `preset_from`) from CelesTrak's station list (`flag_space_station`, D-043).
  The switch and the flag were already in the filter spec (12 Dec preview), so no filter-contract change is needed here.
  The "only when one is working" rule is gone: the ISS is always up.
- **Home pick B**: the hero keeps the headline, the line of live figures, a bigger search and one button (Open the
  tracker); "See today's events" and the Jump to row go (the row of figures and the search's suggestions replace them).
  Under it, one row of four figures, each a link: Now, objects in orbit (and how many are debris); Next, coming down
  soon (and the next one); Next, close passes within the screen's cut-off (closest, hours left); History, catalogued
  since 1957 (how many have come back down). Each only while its data and page exist, counted as before
  (`home_now.figures_row`), dated by the run. The story cards leave home.
- **Events pick B**: one list of rows (18 px icon, name, one line, figure with its unit, "See … →"; the whole row is the
  link), every kind of event at the same level (owner, 24 Dec 2026, after the first preview: "all events should get
  equal billing on the entry point. Doesn't make sense to hide functionality in this way"): Upcoming launches, Coming
  down soon, Re-entered objects (GCAT's record since 1957) and Re-entries in numbers (each a row of its own rather than
  a link under the rows), Close passes, Orbit changes (live in production, SATTRACK_ORBIT_CHANGES=1). One satellite's
  orbit over time stays on the Also line with Passes over me. The Events preview menu holds six entries, so it leaves
  out Re-entries in numbers (the page, "All events", lists it). The Coming up strip (D-118) is replaced by the
  launches row, which is always drawn: without the schedule, or with one older than 48 hours, its line says so ("Schedule
  not available right now") and it still opens `/events/launches`. The Events preview menu lists them in the same order. The cards' other links (Re-entered
  objects since 1957, Re-entries in numbers, one satellite's orbit over time) and Passes over me (in Tools) are one quiet
  "Also:" line under the rows, so nothing the cards linked is lost.
- **Tracker pick B**: the globe fills the screen. The rail (Filter, Colour, Find) stays at the top left, the colour key
  under it, as before this change (owner, 24 Dec 2026, after the first preview: "I much prefer the old positioning of the
  filter. Bottom half of screen feels cluttered with new version"; the first build's bottom-left **Show** chip, carrying
  the key and opening the drawer, is withdrawn). On phones the rail starts at the top, as the view switch is now the
  column at the right. **One time chip** at the bottom centre: pause, LIVE and the time; a tap
  on the time opens the day back and forward, the date, the speed and the tape. A **slim column at the top right**:
  Globe, Flat map, List, Full screen and More, which opens zoom in and out (mouse screens; touch screens pinch), Reset
  view and Sources. The data-updated line stays in the top bar (min2-stamp=B), hidden in full screen.
- **Preview menus** (owner, 24 Dec 2026, after the first preview: "yes, add the short fleets menu ... Should be similar
  for other tabs - events should also show preview options"). This reverses round 1's "no drop-down menus" for the
  labels, for previews only: each label still opens its landing page, so the context stays there, while its most used
  pages are one click away. Fleets, Events, History and Data each get a chevron button beside the label
  (`aria-expanded`, `aria-controls`, "More in Fleets"); with a mouse, hovering the label or the list opens it too and
  leaving both closes it; Enter, Space or a tap on the chevron opens it, Esc closes it, one list at a time
  (`13_topsearch.js`). At most six entries (`PREVIEW_MAX`), the last "All … →" (the label's page), each picked by a rule
  from the data, never a hand list (`layout_navbar.preview_items`): Fleets, Space stations then the four constellations
  and systems with the most satellites working now (ties by name); Events, Upcoming launches, Coming down soon (else
  Re-entries), Close passes and Orbit changes, each only when the data has it; History, its views but the summary,
  Re-entries and the fleet views; Data, the data definitions (until the Data section lands). Tracker stays a plain link;
  Tools keeps its menu. Phones (tabs) have no previews: the tab opens the page.
- **Footer** on every page: Sources, FAQ, About, Data definitions, Changelog, Report a problem, above the version line.

| Old place | Now |
|---|---|
| Fleets menu › each fleet | Rows on `/fleets` (Fleets label); search |
| Fleets menu › Space stations | Pinned card on `/fleets`; first in search; switch at the top of the tracker's Filter panel |
| Fleets menu › All constellations, All satellite systems | Linked on `/fleets`; History's rows |
| Events menu › every entry | Equal rows on `/events` (Events label), Upcoming launches first; the Events preview menu; search |
| Events cards' small figures (Re-entered objects, Re-entries in numbers, orbit history) | "Also:" line on `/events`; the event pages' own tabs |
| Tools › Passes over me | Tools › Passes over me (kept); search |
| Explore menu › summary and views | History label; its rows open each view; search |
| Data menu › Sources, Data definitions | Data label; footer; search |
| Site info menu › About, FAQ, Changelog, Report a problem | Footer; search |
| Home › Jump to ISS, Hubble, Tiangong, Starlink | The search box's first suggestions |
| Home › See today's events, story cards | The row of four figures (each opens its page) |
| Tracker › rail Filter, Colour, Find | Unchanged (top left); Find is also the top bar's search |
| Tracker › zoom, Reset view, Sources | More in the top-right column |
| Tracker › −1 day, +1 day, date, speed | Tap the time chip |

## Evidence
24 Dec 2026, on the sample data and the 22 Dec live copy: `tests/app/test_top_bar.py` (the definition with Tools, the
time's wording, the footer, the search's fleets, pages and suggestions, every old menu address answering and one click
from a label, Tools or the footer), `tests/app/test_callback_navbar.py`, `tests/app/test_fleet_pages.py`; E2E
`tests/e2e/test_top_bar.py` (1440 to 360 px and a phone on its side: nothing off the side, labels on screen and not cut
off, 44 px tabs; the search; the time hidden in full screen), `tests/e2e/test_production_controls.py` (every bar,
footer and tracker control has an effect check). Click counts for the round-2 seven tasks: in the PR description.

## Consequences
- Tools is a drop-down again, but with one rule for what goes in it; anything that isn't a tool joins a label's page.
- Four labels carry preview lists; they add a chevron each, so the 768 to 1099 px bar is tighter (chevrons 16 px wide,
  tested at every width). A fleet that grows past another changes the Fleets list on the next data run.
- History's page is the Explore summary at `/explore`; the Data label opens Sources until a Data page exists.
- The story cards' pictures are no longer on home or Events; the event pages keep their own figures.
- The tracker's controls moved but none was removed: each has one place (table above).

## Revisit when
- A question-answering search ships (the placeholder becomes "Search or ask").
- A Data page with the catalogue download exists (the Data label moves to it; owner, 24 Dec 2026: "Build data section
  first", in its own PR).
- A second tool joins Tools: the phone's Tools tab then opens its list instead of going straight to Passes.
- A fourth tool joins Tools (check the phone's six tabs and the list's length), or a proposed entry isn't a tool by the
  ROADMAP rule.
- Click counts or a first-click test show visitors missing Space stations or Passes.

## Related
D-059, D-081 (Passes), D-090 (look refresh), D-103 (front page, Tools › Passes, Space stations link), D-043
(`flag_space_station`), D-108, D-112, D-115 (Events), D-118 (Coming up strip), D-120 (Fleets, shared page frame).
