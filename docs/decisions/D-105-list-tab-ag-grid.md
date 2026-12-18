# D-105 The List tab on AG Grid Community, with an export sheet and phone cards

**Status:** Proposed (owner's answers of 18 Dec 2026 recorded below) · **Date:** 2026-12-17 · **PRs:** this PR (roadmap 2.4)
**Component:** the tracker's List tab (`app/layouts/components/visualizations/viz_table.py`,
`app/callbacks/callback_table.py`, `app/core/list_view.py`, `assets/14_list.js`, `assets/14_list.css`) and the
list download (`app/core/list_download.py`, amends D-063) · **Tier:** light (contained; the download's new options
add to D-063's public file format without changing its default)

## Context
Roadmap 2.4: the List tab used Dash's `dash_table.DataTable`, deprecated in Dash 3.3 and due to go in a future major,
with 20-row pages, no column filters and its own Export button that D-063 replaced. The owner chose the design on
13 Dec 2026 (round 13 of the options page, section "List and export"): **export B, "Export as a sheet"**, and
**phone cards**. Default columns (owner): Name, NORAD id, Type, Status, Orbit class, Height, Owner, Constellation,
Launch date; latitude and longitude offered but hidden; keep the ±180° longitudes (#41) and the Type column.

Constraints: the CSP is enforced without `unsafe-eval` (D-041, enforced in roadmap 3.6); the app runs in 512 MB per dyno with two
workers (D-069 measured 449 MB); the code is AGPL-3.0 and only components we may ship under it are allowed; every
download carries its own sources (D-063).

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **AG Grid Community via `dash-ag-grid` (chosen)** | MIT; virtual scrolling of the whole list; sorting, resizing, pinned Name; custom filter and cell components; maintained by Plotly as Dash's table | 1.2 MB script (315 KB gzip) on every page; its Set filter and Columns tool panel are Enterprise | Close passes' and orbit changes' tables can reuse the same grid, theme and filters |
| AG Grid Enterprise | Set filter, Columns tool panel, Excel export built in | Commercial licence per developer; not AGPL-compatible to ship | — |
| Keep `DataTable` | No new dependency | Deprecated; pages of 20; no filters | Removal in a Dash major would force this later |
| A hand-written virtual list | Smallest script | A grid's worth of code (sorting, keyboard, resizing, accessibility) to own | Reinvents what Community gives |
| The grid's own CSV export (browser) | No server work | A second file format next to D-063's; no `object_detail` fields; no notes | Breaks "one download, with its sources" |

## Decision
1. **AG Grid Community only** (`dash-ag-grid` 34.3.0, AG Grid v34). Enterprise is never loaded. The Type, Status and
   Orbit "Show (any of)" filter, the "Contains" and "From / To" filters and the Columns panel are SatTrack's own
   components (`assets/14_list.js`).
2. **CSP-safe**: grid functions are named (`{"function": "stListNum(params, 0)"}`, read by dash-ag-grid's own parser,
   not `eval`); no string `valueGetter`s (AG Grid compiles those with `new Function`); no HTML templates (dash-ag-grid
   refuses them); the theme is AG Grid's theming API with the site's tokens (`var(--st-*)`), no hex.
3. **One set of list rules, written twice and tested against each other**: the browser (search, column filters) and
   the server (`app/core/list_view.py`) apply the same rules, stated in `list_view`'s docstring, so "As filtered"
   writes exactly the rows the grid shows (`tests/e2e/test_list_grid.py` downloads the file and compares). Search
   looks in the name, NORAD id, owner, operator (GCAT's `operator_name`, an optional hidden column; owner, 18 Dec
   2026) and constellation. Ranges filter the value as shown (heights in whole km,
   latitudes to 2 dp; Launch date by year), both ends included; a gap never matches a text or range filter;
   "– (none)" is a choosable value in "Show (any of)".
4. **The export sheet** (side sheet on laptops, bottom sheet on phones) posts the panel's spec, the list's state and
   the time the list placed its objects at (`position_time`) to D-063's route. **Rows**: "As filtered" (the panel's
   filters, then the list's search and column filters) or "Whole list" (the panel's selection, D-063's rows,
   including objects SGP4 can't place). **Columns**: "As shown" (the grid's visible columns, in the file under the
   contract's names; heights, latitudes and longitudes as the grid shows them, at the list's time) or "Every field"
   (D-063's 80 columns). A live preview (`POST /download/objects-preview`) shows the file's first lines and the notes.
   Without a `list` field the route is exactly D-063's.
5. **The file name** carries the minute: `sattrack-objects-YYYY-MM-DD-HHMMutc.csv` (two downloads the same day no
   longer share a name).
6. **Phones** (≤ 640 px): one card per object, no sideways scroll; Sort… replaces Columns… in the ⋯ menu. A row click
   or tap, or Enter on a cell, opens the object on the globe with its card (`sattrackViewer.selectSatcat`).
7. The list's rows are built on the server per filter change (as before) and sent whole; the grid only draws what is
   on screen.

8. **The grid's script loads only when the List tab opens** (owner, 18 Dec 2026: "load the grid only on the tracker
   page"). The site moves between pages without reloading, so "only on the tracker page" is done as "only when the
   List tab is first opened": `app/core/lazy_grid.py` takes dash-ag-grid's `<script>` out of every page and leaves its
   (fingerprinted) address in a meta tag; a clientside callback adds the script when the tab opens and, once it has
   run, the server sends the grid into `list-grid-slot`. No callback names the grid: its rows go through a store
   (`list-rows`) that `assets/14_list.js` puts into the grid, and the validation layout doesn't hold it (the browser
   reads that layout too, and would stop on a component whose library isn't loaded). The script is served by the app,
   so the CSP (`script-src 'self'`) is unchanged.
9. **Owner's answers, 18 Dec 2026:** yes to the time in the file name (`-HHMMutc`) and to the "As shown" layout;
   keep the objects SGP4 can't place in "Whole list", and say so in the sheet ("Whole list includes N objects
   without a current position"; N is the panel's count less the grid's rows, from the data); the search box's
   placeholder ("Name, NORAD id, owner, operator") fits whole at 1366, 390 and 360 px, and its title names every field
   searched.

## Evidence
17 Dec 2026, laptop, full catalogue from the 17 Dec snapshot (32,648 objects; 16,615 working):
- The grid holds 16,583 rows (working objects SGP4 placed); filtering, sorting and the search run in the browser
  without a round trip. Headless Chromium at 1366, 390 and 360 px: no console or CSP errors, no sideways scroll on
  phones.
- Script weight: `dash_ag_grid.min.js` 1,174 KB (315 KB gzip, 255 KB brotli) and `async-community.js` 850 KB
  (239 KB gzip); `async-enterprise.js` (2.8 MB) is never requested. With the grid on every page (as Dash does by
  default), 18 Dec 2026, headless Chromium, bytes transferred after load (local server, compressed): home 863 KB of
  script (1,043 KB in all), Events (`/explore/reentries`) 863 KB (1,176 KB). With it loaded on demand: home 540 KB
  (721 KB), Events 540 KB (854 KB), so about 323 KB less on each; the tracker fetches nothing of the grid until the
  List tab opens.
- Memory: the two new list columns (launch date, constellation) add 0.41 MB per worker as categoricals; the removed
  column map was negligible. Not measured on the dyno.
- Slug: the package adds 20.6 MB unpacked, of which 18.5 MB is source maps and the Enterprise chunk (never served).
  The Heroku-identical CI build reports the slug.
- Tests: `tests/app/test_list_view.py` (the rules), `test_list_download.py` (the sheet's four row and column
  combinations against the List callback's own rows, the preview, refusals), `test_callback_table.py`,
  `tests/e2e/test_list_grid.py` (every control), `test_production_controls.py` (the download in production).

## Consequences
- D-063's public file format gains two optional layouts ("As shown" columns, and positions computed at the list's
  time); the default ("Every field", no list state) is unchanged. The file name changes (adds `-HHMMutc`).
- The rules exist in Python and JavaScript; a change to one must change the other, and the E2E comparison fails
  until it does.
- Pages don't carry the grid's script; the first opening of the List tab waits for it (about 590 KB compressed,
  cached after). Meanwhile the list's area shows the globe's loading box (`.sattrack-loading`, centred, muted) and
  the header (count, search, Export) is already there; measured 18 Dec 2026, local server, cold cache, headless:
  1.5 to 2.1 s from the List tab's click to the rows at 1366, 390 and 360 px; going back to the tab later shows the
  rows with no loading box. A failure to load shows the globe's error box in the list's place, and opening the tab
  again retries.
- `dash_table` is no longer used by the app (only `app/layouts/Archive/`), so a Dash major that removes it won't
  break the list.

## Revisit when
- Dash lets component libraries load on demand itself (then drop `lazy_grid.py`), or a Dash upgrade changes how it
  writes the page's script tags (`tests/app/test_lazy_grid.py` fails if the tag is no longer taken out).
- A table elsewhere (close passes, orbit changes) needs the grid: move the filter components to a shared asset.
- AG Grid changes its Community licence or moves the features used here to Enterprise.
- The list's rows (sent whole) exceed about 5 MB per filter change, e.g. if analyst objects join the list.

## Related
D-063 (the list download), D-041 (CSP), D-069 (memory), D-089 (versions), D-090 (tokens), roadmap 2.4 and 5.5.
