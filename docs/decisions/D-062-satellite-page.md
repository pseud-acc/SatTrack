# D-062 A page per object, written in full by the server

**Status:** Accepted (owner, 29 Nov 2026, after trying the page on a local server: "happy with ... the page for analysts"; the sitemap lists every object, debris included: "do it for all"). The other UX choices listed below stand as built ·
**Date:** 2026-11-29 · **PRs:** `feature/satellite-page`
**Component:** `app/core/satellite_page.py` (the page, its records, `/sitemap.xml`, `/robots.txt`),
`static/pages/satellite.js`, `assets/08_satellite.css`, the details card's "Page" link (`static/viewer/selection.js`)
· **Tier:** light (one module and three routes; removing it leaves the rest of the app as it was), except the
address `/satellite/<SATCAT number>`, which is hard to change once it has been shared and indexed
**Builds on:** D-054 (the details card and `object_detail`), D-055, D-059 (server-drawn Explore views, the `x-`
styles), D-061 (`operator_group_name`), D-024 (the tracker's share link), D-041 (the report-only policy).

## Context
Roadmap 5.4: a shareable page per satellite, built from the details card, linked from the tracker, and indexable by
search engines. The audience is analysts and journalists as well as casual visitors: they need an address for one
object that they can cite and that a search engine or a link preview can read.

Two things about the app shape the answer:
- Every existing page is a Dash page: the server sends an empty shell and the browser builds the page with
  JavaScript. The Explore views (D-059) are drawn on the server at start-up but still arrive through a second request
  made by a script (`assets/09_explore.js`), so the first response for `/explore/orbits` holds no content.
- D-054 chose not to hold the ~33,000 `object_detail` records parsed in each worker (512 MB dyno, two workers), and
  measured the whole-file fetch instead. A page per object has to read one object's record on the server, so that
  trade-off comes back.

## Options

### How the page reaches the reader
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A plain HTML document from a Flask route, no Dash (chosen)** | The facts, title, description and canonical address are in the first response, so the page is indexable and previews work without running scripts; about 8 KB of HTML and no 1 MB+ Dash bundle, so it opens fast on a phone; nothing depends on Dash's internals | The top bar is written a second time as plain links (the Explore menu becomes one "Explore" link); moving to or from the page is a full page load, not Dash's in-page navigation | 5.5 (CSV download) and 7.5 (re-entry pages) can reuse the same shell; a later move to server-rendered pages elsewhere starts here |
| The Explore pattern: a Dash page whose content is fetched as a fragment | Same top bar and navigation as every other page; least new code | The first response is the empty shell: not indexable without a crawler that runs scripts, no link previews; fails the task's "real HTML in the server response" | None |
| The Dash shell with the content also written into it by the server | Indexable, and the Dash top bar takes over once scripts load | The content is drawn twice (server, then Dash replaces it), with a flash between; relies on how Dash mounts into its entry element, which is not a public contract; still loads the whole bundle | Fragile across Dash upgrades |
| Static files written by the pipeline | No per-request work | ~33,000 files a day to publish and serve; a second publishing path; the app's wording would live in the pipeline | Conflicts with one export contract (D-009 to D-012) |

### Where a page's record comes from
| Option | For | Against |
|---|---|---|
| **The fields the page reads, as JSON in zlib-compressed blocks of 32 objects, one block read per request (chosen)** | Keeps D-054's reasoning: a few MB held per worker instead of every record parsed; a lookup is one small decompress and parse | A new in-memory structure built at start-up; a block is parsed again on every request (no cache) |
| Parse `objects` and `object_detail` and keep the records | Simplest lookup | What D-054 rejected: tens of MB per worker, twice |
| Decompress and parse the whole `object_detail` file per request | No new structure | Seconds of CPU per page on the dyno; a crawler would stall the app |
| Draw all the pages at start-up, as Explore does | Nothing to do per request | ~33,000 pages of ~8 KB each is ~270 MB per worker |

## Decision
1. `GET /satellite/<SATCAT number>` returns a complete HTML document written by the server
   (`app/core/satellite_page.py`): the details card's content (name, kind and status line, headline facts, then
   Identity, Organisations, Launch, Orbit, Physical, Status and Group, each with its source and as-of date), a
   citation, the three credits and the conjunction caution. The words, labels and number formats are the card's,
   ported line for line; the orbit names and the one-line orbit definitions are the filter panel's (`ORBIT_HELP`).
   The Operator lines show `operator_group_name` (falling back to `operator_name`); the Owner lines keep GCAT's names.
2. The address is keyed on the SATCAT number, written as the share link's hash writes it (`[1-9][0-9]{0,8}`, no
   leading zeros). Anything else under `/satellite/` is a 404 page marked `noindex`.
3. The head carries `<title>` ("NAME (SATCAT N) · SatTrack"), a description built from the same facts, a canonical
   address on `https://www.sattrackapp.com`, and Open Graph title, description and address. No image.
4. The page uses the app's own stylesheets (the `x-` Explore styles and the tokens; `assets/08_satellite.css` adds
   layout only, no colours) and the same analytics snippet as every other page, byte for byte, so the existing
   Content-Security-Policy hash covers it. One small script (`static/pages/satellite.js`) opens the phone menu and
   wires the two copy buttons, which stay hidden until it has loaded.
5. Links: the page's main button opens `/sat_visualisation#v=1&sat=<n>` (the tracker with the object selected); the
   details card gets a "Page" link to the page. A search pick opens the card, so the page is one step from a search
   result.
6. The card's live values (height, speed, the longitude under a GEO object) are not on the page: they need the
   globe. The page gives apogee and perigee and links to the globe.
7. Records: `PageStore` keeps, per object, the 16 `objects` fields and 37 `object_detail` fields the page reads, as
   value lists in compressed blocks of 32, plus the constellation and system counts. An object without a detail
   record gets a page from its `objects` fields; without the `object_detail` dataset every page does.
8. `/sitemap.xml` lists the site's pages and every object's page; `/robots.txt` allows everything and names the
   sitemap.

## Evidence
Measured on 29 Nov 2026 with the full data snapshot of 28 Nov 2026 (32,631 objects), on a laptop that was busy with
other work (a fixed 2-million-step Python loop took 366 ms), so the times are upper bounds:

| What | Figure |
|---|---|
| Page store, all objects: compressed blocks | 2.53 MB in 1,020 blocks; 2.72 MB held in all (Python's `tracemalloc`) |
| The same `object_detail` records held parsed (the option D-054 and this record reject) | 120.6 MB |
| Building the store at start-up | under 10 s with `tracemalloc` on, beside 5.6 s to parse the two datasets, which start-up already does |
| One record lookup (decompress and parse one block) | 0.43 ms |
| Lookup and drawing one page | 6.7 ms; the content is 4.5 KB on average before the head and top bar |
| A page on the wire (sample object 51653) | 8.1 KB of HTML, 2.4 KB with Brotli |
| `/sitemap.xml` | 2.15 MB, 89 KB gzipped, built in 126 ms per request |

Not measured: the worker's whole memory on Heroku before and after (the store is ~3 MB against a 512 MB dyno), and
real crawl load.

Tests: `tests/app/test_satellite_page.py` (every sample object's page against plain pandas over the two datasets;
a hostile record; links, buttons, credits, 404s, the sitemap) and `tests/e2e/test_satellite_page.py` with
`tests/e2e/test_selection.py` (the page with JavaScript off; each control's effect; the card's link; a phone).

## Consequences
- A third way of drawing a page (Dash components, Explore fragments, and now a plain document). The top bar exists
  twice; a change to the links in `app/layouts/layout_navbar.py` must be made in `Shell` as well.
- The card's wording now exists in JavaScript (`selection.js`) and Python (`satellite_page.py`). A change to one
  must be made in the other; the tests pin the Python side to the data, not to the JavaScript.
- An object that leaves Space-Track's element-set feed (it re-entered) loses its page: the address returns 404 from
  the next data update. Pages for past objects need `catalogue_history` (app-data-contract, planned).
- Search engines are invited to fetch ~33,000 pages. Each costs one small block read and no globe; the Eco dyno
  sleeps when idle and a crawl will wake it.
- New data reaches the pages when a worker starts, like everything else in the app.
- The card's "Link" and "Cite" are unchanged: they still give the tracker's hash link.

## Revisit when
- The page-store's block read shows up in response times, or `object_detail` grows several-fold with 5.1's
  physical fields (re-measure; consider a small cache of recent blocks).
- A second kind of server-written page arrives (7.5 re-entries, operator or constellation pages): move `Shell` out
  of this module and decide whether the Dash pages should share it.
- `catalogue_history` is published: pages for decayed objects instead of a 404.
- Search Console (or the server log) shows crawl load the dyno cannot carry, or thin debris pages being a problem:
  limit the sitemap to payloads, or add `noindex` by type.
- The owner wants the card's "Link" and "Cite" to give the page's address instead of the tracker's.

## Related
D-009 to D-012, D-024, D-041, D-044, D-054, D-055, D-059, D-061; roadmap 5.4, 5.1, 5.5, 7.5.
