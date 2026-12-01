# D-071 An About page: who made SatTrack, the code, how to get in touch

**Status:** Accepted (owner, 1 Dec 2026) · **Date:** 2026-12-01 · **PRs:** this PR (`feature/about-page`)
**Component:** `app/layouts/layout_pages.py`, `layout_navbar.py`, `callback_navbar.py`, `run_app.py`, the satellite
page's top bar (`app/core/satellite_page.py`) · **Tier:** light (one plain page and one link, reversed by one PR)
**Amends D-059** (the N2 top bar: Overview, Tracker, Explore, Sources, FAQ) by adding About after FAQ.

## Context
The owner asked for "a really basic About page for the app - that links the github repo and mentions me as the
creator/contributor". The first mock-up repeated the Sources page's credits and caution; the owner flagged the
duplication ("sources page and about page have duplicated info").

## Options
| Option | For | Against |
|---|---|---|
| **A. Keep both pages, one job each (chosen)** | About is people, code and contact; Sources keeps the credits, licences, caution and citing that analysts come back for; no link to `/sources` changes | A sixth item in the top bar |
| B. Merge Sources into About | Five items in the bar | Moves the owner's N2 Sources tab under About; `/sources` would need a redirect and the Cite, FAQ and CSV links would change |

## Decision
Option A ("A is preference"). The page has: a one-sentence intro; "Who made it": **Francis Nwobu**, "Creator and
maintainer" (owner: "Yes"; the line "Builds the app and its data pipeline" removed at the owner's request), and a line
that SatTrack is independent; "The code": a link to github.com/pseud-acc/SatTrack; "The data": one line naming
Space-Track.org, GCAT and CelesTrak and pointing to Sources; "Get in touch": GitHub Issues. No picture or initials
(owner: "Remove it - doesn't need anything"), no LinkedIn or email (owner: "Leave off linkedin - feels corny"). No
"open source" wording until the licence task (3.7).

## Evidence
`tests/app/test_pages.py::test_about_names_the_creator_links_the_repo_and_leaves_the_credits_to_sources` (exact
creator text, the three links, none of the Sources credits or caution repeated, no image);
`test_every_link_leads_somewhere` and `test_no_claim_the_app_cannot_back` include `/about`; the router and active-link
tests include it; the e2e Explore journey clicks About and its Sources link, and the phone-fit test checks `/about`
at 390 px.

## Revisit when
- The licence task (3.7) lands: the page may then say "open source" and name the licence, or
- more contributors join (the "Who made it" section becomes a list), or
- the top bar gains another item and needs regrouping.
