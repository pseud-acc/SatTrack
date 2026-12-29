# D-112 /events is the Events page: one card per kind of event; the menu and the front page's Next card lead to it

**Status:** Accepted · **Date:** 2026-12-22 · **PRs:** this PR (feature/events-entry, on #215)
**Component:** the router (`app/callbacks/callback_navbar.py` `page_for`, `section_for`; `run_app.py` `display_page`;
`app/layouts/layout_pages.py` `create_events_layout`), the Events menu (`app/layouts/layout_navbar.py`), the page
(`app/layouts/layout_events.py`, `app/core/events_entry.py`), the front page's Next card (`app/core/home_now.py`
`next_card`) and the sitemap · **Tier:** light (contained: one new address, one menu item, one button's target)

## Context
D-108 put every Events page under `/events/` and left `/events` itself as the home page, with a revisit trigger for an
index page there. The front page's Next card and the Events menu sent people straight to Re-entries or Close passes,
so nothing offered the choice between them, and Orbit changes (D-107) is a third kind of event. The owner chose on
22 Dec 2026, from the Events entry options page: "events-entry=A" (three cards in the front page's style),
"next-card-button=events", with the note "On laptop - make sure the stats cards have consistent height and width".

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| Leave `/events` as the home page | No work | No place that offers the choice; the front page's Next card can only pick one section | Each new kind of event needs its own way in |
| **A: `/events` as a page of cards, one per kind of event** (chosen) | Same look as the front page; each card's figures say why to go there; one address for "Events" | One more page to keep in step with the sections | A new kind of event adds a card |
| B: two large panels listing the next few events, Orbit changes as a slim row | Useful on its own | Duplicates the sections' lists; Orbit changes second-class | Lists to keep in step with each section |
| Redirect `/events` to the first Events page | No page to build | The address names a section it doesn't show; no choice offered | Same as leaving it |

## Decision
- `/events` (and `/events/`) draws the Events page: breadcrumb "SatTrack / Events", the title, one line on what Events
  holds, then a card each for Re-entries, Close passes and Orbit changes, in the menu's order. A card is drawn only
  while its section is drawn (the Events menu's own conditions) and its data is held; otherwise it is left out (fail
  closed). With no card the page says so in one sentence. Any other `/events/...` address keeps D-108's rule.
- The cards are the front page's story cards (`story_card`, `assets/06_home.css`), with two small figures each as
  full-width rows; the cards keep the front page's set heights (owner's pick B, 22 Dec 2026), share rows (subgrid)
  from 1000 px and stack below, every row the same width and height.
- `page_for("/events")` is `events`, so the Events menu is lit there. The Events menu's first item is "All events"
  (`nav-events-all`, as Explore's "All views"), shown only when the menu has an Events page to list.
- The front page's Next card button reads "See all events" and opens `/events`; its big figure and small figures keep
  their own links (the "Soon" list, Close passes).
- The close-pass screen's cadence ("screened every 6 hours") is stated from the schedule (D-078) and D-098 (every run
  screens), not from the dataset, which does not carry it.

## Evidence
22 Dec 2026: `tests/app/test_events_entry.py` (every figure worked out with pandas from the sample; each card left
out without its page or data; the route, menu and sitemap); `tests/e2e/test_events_entry.py` (headless Chromium at
1280 and 390 px with two and three cards; rows equal in width and height and the set heights at every width; row and button text inside
their borders at 1280, 1024, 768, 390 and 360 px; every link answers; the menu and the Next card lead here). Local run
on the 22 Dec 2026 15:18 UTC data with Orbit changes on: 21 forecast, 1,108 pairs, 495 orbit changes.

## Consequences
- A new kind of event adds a card in `app/core/events_entry.py` and a menu entry, under the same conditions.
- `/events` is in the sitemap. The sections' own breadcrumbs ("Events / ...") could link to it (not done here; done in
  D-115, which also points the Re-entries card at Coming down soon).

## Revisit when
- A fourth kind of event arrives (three cards side by side is the most the laptop row holds well). *Fired 23 Dec 2026:
  upcoming launches (D-118) take a full-width Coming up strip above the three cards (owner's layout B), so the row stays
  at three.*
- The close-pass screen stops running in every pipeline run, or the schedule changes from every 6 hours.
- The sections' own pages gain an overview that duplicates this page.

## Related
D-108 (its `/events` revisit trigger fired), D-103 and the W1 story cards (#215), D-075/D-077 (re-entries), D-097/D-098
(close passes), D-107 (orbit changes), D-078 (schedule).
