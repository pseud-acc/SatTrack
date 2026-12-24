# D-123 Re-entries in numbers moves under History at /explore/reentries; the Events page groups its cards

**Status:** Accepted (owner, 24 Dec 2026) · **Date:** 2026-12-24 · **PRs:** #244 (feature/minimal-top-bar)
**Component:** `app/callbacks/callback_navbar.py` `moved_to` (the redirect), `app/core/explore_forecasts.py` `NUMBERS`,
`app/core/explore_reentries.py` (crumbs), `app/layouts/layout_pages.py` `explore_links`, `app/layouts/layout_navbar.py`
(History preview), `app/layouts/layout_events.py` `GROUPS` · **Tier:** light (one address with a permanent redirect,
one page layout)
**Supersedes:** D-108's address for Re-entries in numbers (`/events/reentries`) and D-115's "every page under
`/events/` is an Events page" for that one view. The rest of D-108 and D-115 stands: Coming down soon
(`/events/reentries/soon`, `/soon/<id>`) and Re-entered objects (`/events/reentries/history`) stay under Events.

## Context
After D-121's Events rows the owner, on the 24 Dec preview, opened `/events/reentries`: "shouldnt this be in the
explore page? Since it's an aggregated view of data?" and then "Yes - move it asap". This is the owner's 12 Dec rule
(Explore/History is aggregations, Events is dated records) applied to the one aggregate still living under `/events/`.
About the Events page itself: "the events page - feels v. listy. The events should be grouped in someway to enable a
horizontal divider - e.g. both reentries events in one group".

## Decision
- Re-entries in numbers lives at `/explore/reentries`, with the crumbs "Explore / Re-entries in numbers" (as
  every other History view), and the History label lit. It is on the History page and first in the History preview menu, followed by Missions and operators, Orbits,
  Launches and Space junk; Countries gives way in the menu (owner: "would prefer that space junk takes the place of
  countries - it's a key aspect of the app") and stays on the History page.
- `/events/reentries` (that exact address, with or without a trailing slash, query kept) answers with a permanent
  redirect (301 for GET and HEAD, 308 otherwise) to `/explore/reentries`. `/explore/reentries/<sub>` keeps redirecting to
  `/events/reentries/<sub>` (D-108).
- The two Events re-entry pages keep their "Re-entries in numbers" link (now to `/explore/reentries`), and the numbers
  page keeps its links to Coming down soon and Re-entered objects, so the pages still link both ways. It leaves the
  Events page (no row, no Also link).
- The Events page keeps its list of rows and groups them under three headings, one divider above each group: Coming
  up (Upcoming launches), Coming down (Coming down soon, Re-entered objects), In orbit now (Close passes, Orbit
  changes). 32 px above each divider, the heading 12 px below it and 12 px above its first row; inside a group the rows
  keep their separators. (A first try with side-by-side cards was withdrawn: "not a fan of the cards, the list format
  was fine, it just needed separators for the different groupings".) The Events preview menu follows the same order.
- The Close passes row counts the pairs passing in the next 24 hours, as the home page does ("Pairs passing within
  1 km in the next 24 hours"), never "SatTrack's latest screen".

## Trade-offs
- An address change: old links and bookmarks reach the page through the redirect; search engines follow the 301.
- Two menus now reach re-entry pages (Events for the dated ones, History for the numbers). Each page links to the others.

## Revisit when
- Another aggregate view appears under `/events/`, or a dated view under `/explore/`.
- Visitors look for the yearly re-entry numbers under Events (click counts or a first-click test).
