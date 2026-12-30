# D-144 What satellites do, the front page's six uses, and Who it's for

**Status:** Accepted, 2026-12-30 (owner approved the third round of mock-ups, then the preview with one change: point 7)
**Date:** 2026-12-30 · **PRs:** this PR (`feature/what-satellites-do`)
**Component:** `app/core/satellite_uses.py`, `app/core/who_its_for.py`, `static/viewer/satellite_uses.js`, `static/pages/guides.js`,
`assets/08_what_satellites_do.css`, `assets/08_who_for.css`, the top bar, the front page's opening · **Tier:** contained

## Context
The site answered "how many" and "where", not the first question of a casual visitor: "what are they all for?". Someone deciding whether
SatTrack has what they need (a reporter, a teacher, a developer) had to work it out from the menu.

## Decision
1. **What satellites do** is a menu entry after Tracker, a page of six everyday uses beside a live globe, and a page and address for each.
2. **The front page's opening** offers the same six under its button, or in a row to swipe under the globe on a phone. The rest is unchanged.
3. **Who it's for** is reached from the foot of every page, not the menu: a guide for each of seven kinds of visitor, opening with what you get and
   who it comes from, and a full guide for journalists with sentences to quote.
4. **A phone keeps six tabs.** Tools and Data share the last, More.
5. **Everything is counted or chosen by rule.** Each use's satellites are those GCAT gives that purpose, and the four navigation systems are CelesTrak's
   groups; the words and the globe use the same rule. The satellites named are the newest or oldest working ones of a family, or the heaviest telescopes.
   Each quotable sentence is counted from one dataset and carries that dataset's date and citation.
6. **Nothing is promised that isn't there.** A use with no satellites has no page, link or sitemap entry; a guide's row shows only while its page has data;
   a sentence whose data is missing is left out.
7. **What a satellite can see is shading, never a line** (owner, on the preview: the outline round the Earth looked like an orbit). A very transparent cone runs
   from the satellite to its horizon, about 81 degrees round from the point below at 35,786 km, and that part of the Earth is lightly tinted. Only the chosen
   satellite has one. A line on these globes is always a path or a link.

## Alternatives
- *Keep eight tabs on a phone*: each would be 45 px wide at 360 px, too narrow for its name.
- *Take the named satellites from a list*: it would go stale at the next launch or failure.
- *Two pages' worth of counts from the browser*: the page would say nothing to a search engine or without scripts.

## Consequences
- The front page's globe file gains five yes/no columns. No new download and no new pipeline output.
- A few kilobytes more in the app's memory.
- Swapping between uses doesn't load a page, so the visit count sees the first use opened, not each one.
- The visits dashboard shows the new page groups by address until its list of names gains them.

## Data hygiene
| Fact | Where it comes from | Kept up by |
|---|---|---|
| Counts, purposes, launch dates, weights | the `objects` and `object_detail` datasets (GCAT, Space-Track, CelesTrak) | every pipeline run |
| Heights, who is overhead, signal times | worked out in the browser from the current orbits | each view |
| How each use works (four signals, 36,000 km, sunrises) | ESA, NASA, EUSPA, EUMETSAT, the Chandra X-ray Center, named behind the ⓘ | physical facts; checked 30 Dec 2026 |
| Station lived in since November 2000; Hubble serviced by Shuttle | NASA | history; reviewed if the station is ever left empty |
| "Landsat 8 and 9 every 8 days" | NASA | shown only while both are listed as working |
| Four pictures | NASA image library, public domain | fixed; credited beside each |

## Revisit when
- The station is no longer lived in without a break: the sentence and heading on Live up there are the only ones that say so.
- Satellite stories or the FCC filings get pages: they join these.
- A new country's or company's Earth-watching family matters as much as Landsat and Sentinel: `examples()`.

## Related
D-103 (the front page's globe), D-121 (the top bar), D-137 (visit count), D-128 (radio), D-134 (fleets), `docs/UX_RULES.md`.
