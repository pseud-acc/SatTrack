# D-115 Every page under /events/ is an Events page: Events crumbs and menu; Re-entries on /events opens the dated pages

**Status:** Accepted · **Date:** 2026-12-22 · **PRs:** this PR (fix/events-reentries-links)
**Component:** the top bar's lit menu (`app/callbacks/callback_navbar.py` `section_for`), the crumbs of the Events pages
(`app/core/explore_reentries.py` `CRUMBS` and the numbers page through `app/core/explore_ui.py` `page(section=...)`,
`app/core/explore_forecasts.py` `tabs`, `app/core/close_passes.py`, `app/core/orbit_changes.py`), the Events page's
Re-entries card (`app/core/events_entry.py` `reentries_card`) · **Tier:** light (contained: one rule, a few strings)
**Supersedes:** D-108's menu bullet ("`/events/reentries` lights Explore"); the rest of D-108 stands.

## Context
D-108 kept Re-entries in numbers at `/events/reentries` but lit the Explore menu there and gave it the crumbs
"Explore / Re-entries in numbers", because it is an aggregate listed in the Explore menu (12 Dec 2026). D-112 then made
`/events` a page of cards whose Re-entries button opened `/events/reentries`. The owner, 22 Dec 2026, on the live site
(2.12.0): "for the events entry page - its odd that clicking on reentries take you to explore. Should it take the user to
one of the events reentry pages?" Close passes and Orbit changes buttons open Events pages; only Re-entries did not.
D-108's revisit trigger "a page in `EVENT_VIEWS` moves between menus again" fired.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| Leave it | No work | The Events page sends people to a page that says Explore | Every new Events card must avoid the trap |
| Repoint the card only | Smallest change | The numbers page, reached from the card's last-year row and the Events page tabs, still says Explore | Half a fix |
| **Repoint the card and make every `/events/` page say Events (crumbs and menu)** (owner-approved, chosen) | Address, crumbs and lit menu agree; "Events" in the crumbs returns to `/events` (D-112's open consequence) | The numbers page stays listed in the Explore menu while Events is lit on it | New Events pages get it by living under `/events/` |
| Move Re-entries in numbers to `/explore/...` | It is an aggregate | Undoes D-108's move and its redirect; more churn | Not asked for |

## Decision
- The Events page's Re-entries card: button "See what's coming down" and big figure open `/events/reentries/soon`; the
  row "N objects have come back down since <first year>" opens `/events/reentries/history`; the row "came down in
  <last year>" keeps opening `/events/reentries`.
- Every Events page's crumbs read "Events / ..." with "Events" a link to `/events`: Re-entries in numbers
  ("Events / Re-entries in numbers"), the D-075 view drawn at `/events/reentries` when no forecasts are published,
  Coming down soon, Re-entered objects, a forecast's own page, Close passes and Orbit changes. Explore pages keep
  "Explore / ..." linking to `/explore`.
- `section_for`: every address under `/events/` that is an Events page lights Events, `/events/reentries` included. An
  `/events/` address that is no Events page still shows the Explore summary and lights Explore (D-108).
- Re-entries in numbers stays at `/events/reentries` and stays listed in the Explore menu (not asked to move).
- Re-entries in numbers is not served at any `/explore/` address: `/explore/reentries` redirects (D-108).

## Evidence
22 Dec 2026: `tests/app/test_events_urls.py` (crumbs text and links of every Events fragment, a forecast's page, the
D-075 view, three Explore pages; menus lit on every Events and Explore address; `/explore/reentries` redirects),
`tests/app/test_events_entry.py` (the card's button, figure and row links), `tests/app/test_callback_navbar.py`;
E2E `tests/e2e/test_events_entry.py` (the Re-entries button lands on Coming down soon with Events lit; the numbers
page's crumbs lead back to `/events`), `tests/e2e/test_journeys.py` (Explore > Re-entries in numbers lights Events).

## Consequences
- A page listed in the Explore menu (Re-entries in numbers) lights Events when opened. If that reads oddly, move its
  menu entry to Events (a revisit trigger below).
- New Events pages say Events in their crumbs and link it to `/events`.

## Revisit when
- Visitors or the owner find Re-entries in numbers' place in the Explore menu confusing now that it lights Events.
- An Explore copy of the re-entry aggregates is wanted at an `/explore/` address.

## Related
D-108 (menu bullet superseded here), D-112 (its "crumbs could link to `/events`" consequence done here), D-075, D-077.
