# D-132 Every page says what it is before any script runs

**Status:** Proposed (the owner chose better titles and descriptions on 27 Dec 2026; the words await their look) · **Date:** 2026-12-27 · **PRs:** this PR (feature/search-text)
**Component:** `app/core/page_intro.py`, `assets/05_intro.js`, `assets/05_intro.css`, the tab title in `callback_navbar.py` · **Tier:** light (contained: one wrapper on Dash's index, one hook, one route)

## Context
Dash sends one empty shell for every address. Without scripts, each Dash page was two words, "SatTrack Loading...", titled
"SatTrack", with no description. An AI search comparison the owner ran on 27 Dec described SatTrack as text tables for old
devices and missed the 3D globe. The server-written pages (`/fleets`, `/radio`, `/satellite/...`) had 380 to 2,200 words.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A short text beside Dash's element, removed when the page is drawn (chosen)** | Everyone gets the same words, nothing depends on how Dash mounts, no page is rewritten | The words are on screen for a second or two only | Any new Dash page adds one function |
| Rewrite the pages as server-written ones (D-062, D-120) | All the content is readable | Weeks of work; the tracker and Passes are tools, not text | Still right for new text-led pages |
| The page's content inside Dash's element | Fullest | Drawn twice, and relies on Dash's internals (rejected in D-062) | Fragile |
| Different HTML for crawlers | Least visible | Cloaking: search engines penalise it, and it isn't honest | None |

## Decision
1. `interpolate_index` is wrapped once: title, description, canonical, Open Graph and the text, per address, from the data in use.
   A sentence whose figure is missing is left out. Launches are given by date, since the line may be quoted days later.
2. The text covers the empty page and goes when `#page-content` has the page. For a page fetched in a second step it waits for
   that, for at most 6 seconds. If the scripts fail it stays, with its links.
3. The footer is hidden while the page above it is empty, and the text font is preloaded.
4. An address Dash would answer with the front page is a 404. `/explore/<unknown>` and `/events/<unknown>` too.
5. schema.org `WebSite` data on the front page only. It is a data block, which browsers don't run, so the policy (D-041) is as it was.
6. The tab's title follows moves inside the app through one clientside callback, which also tells screen readers.

## Evidence
On a laptop, 27 Dec 2026, live data, slowed to about 10 Mbit/s: the words show at about 0.6 s and the page replaces them at 1.6 to
2.1 s. Words without scripts went from 2 to between 54 and 141.

## Consequences
A new Dash page must be added to `PAGES`, or it answers 404 (`tests/app/test_page_intro.py`).

## Revisit when
- A page's text needs to be longer than a few sentences: write that page on the server instead.
- Search tools still describe the site wrongly some weeks after release.

## Related
D-041, D-062, D-103, D-120, D-121, D-129
