# D-063 The list download: a CSV of the filtered objects that carries its own sources

**Status:** Proposed (built 29 Nov 2026; the choices under "For the owner" are open) · **Date:** 2026-11-29 ·
**PRs:** this PR (`feature/list-download`)
**Component:** the List View (`viz_table.py`, `callback_table.py`), `app/core/list_download.py`
(`POST /download/objects.csv`), `app/core/sources.py`, `app/core/state.py` · **Tier:** light (contained; the file's
layout becomes hard to change once people script against it)
**Builds on:** D-009/D-010 (field names are the contract's), D-012 (threaded workers), D-031/D-048 (one filter spec
for every view), D-054 (`object_detail`), D-057 (the list shows every type), D-061 (`operator_group_name`).

## Context
Roadmap 5.5 (added 28 Nov 2026 for analysts and journalists): download the objects matching the current filters as
CSV, with the data contract's field names, the as-of dates and the citation in the file.

What existed: the List View's `DataTable` had `export_format="csv"`, Dash's own "Export" button. It wrote the table
in the browser: 11 columns under display labels ("SATCAT Number", "Year of Launch"), positions rounded for display,
only objects SGP4 could place, no sources, no dates, no caution, and no guard against spreadsheet formulas.

Constraints: a 512 MB dyno with 2 workers of 4 threads; the server holds `object_detail` only as compressed bytes
(D-054 rejected holding ~33k parsed records per worker); Space-Track's terms need the USSPACECOM citation and the
conjunction caution on public outputs; GCAT is CC BY 4.0; names and filter values come from outside.

## Options

**Where the file is made**

| Option | For | Against |
|---|---|---|
| **A server route that streams rows rendered at start-up (chosen)** | Flat memory per request; every field of both datasets; one code path, tested over HTTP; works without script | ~3.5 MB kept per worker; start-up renders the rows (see Evidence) |
| Keep the DataTable's export | No work | Display labels, 11 columns, no sources or dates, no formula guard, drops unplaceable objects |
| `dcc.Download` from a Dash callback | Conventional in Dash | The whole file travels as one JSON string: built, escaped and compressed in memory per request (tens of MB for the full catalogue); needs a callback |
| Build the file in the browser's worker | No server cost | The browser has `objects` but fetches `object_detail` only on a selection; a second implementation of quoting and the formula guard, in JavaScript |
| Parse `object_detail` on each download | Nothing kept | ~1 s and >100 MB per request on a 512 MB dyno |

**How the notes travel in a CSV**

| Option | pandas | Excel | Other |
|---|---|---|---|
| **Lines beginning `#` above the header (chosen)** | `read_csv(path, comment="#")` | The notes fill the first rows, the header row follows them; sorting and filtering need the header row selected | The notes cannot be missed; the convention of NASA's Exoplanet Archive and USGS files |
| The same lines after the data | Same | Header in row 1 | Nobody scrolls 32,000 rows to find the caution |
| A second file (zip, or a README download) | Plain `read_csv` | Clean | The citation and caution separate from the data the moment the CSV is forwarded |
| Extra columns repeating the notes on every row | Plain `read_csv` | Clean | Megabytes of repetition; filters in words do not fit a column |

## Decision
- **Control.** A "Download CSV" button above the List View's table, with a line saying how many objects the file
  will hold. It is a plain HTML form that posts the filter spec the list was built for; the DataTable's "Export"
  button is removed. No control is shown when the filters select nothing.
- **Route.** `POST /download/objects.csv`, form field `spec` (the filter spec, validated against its schema; anything
  else is 400, a body over 64 kB is 413, GET is 405). POST because a spec with many picked values can exceed
  gunicorn's 4,094-byte request line.
- **Rows.** The objects `filter_spec.apply` selects on the filter table: the panel's count, in SATCAT order. Objects
  SGP4 cannot place are included (the list leaves them out).
- **Columns (76).** Every field of `objects` (31), then every field of `object_detail` but its key (45), under the
  contract's names and in the contract's order, written out in `list_download.py`. No positions: latitude, longitude
  and altitude at the moment of download are not contract fields and are stale at once; the element sets are there.
- **Cells.** Numbers as in the dataset (`repr`, never rounded); text always in double quotes; a list joined with
  `"; "`; a gap is an empty cell; CRLF line ends.
- **Notes.** Lines beginning `# ` above the header: download time (UTC); rows of total; each filter clause in words
  with its field name; "Orbital elements as of" (the Space-Track download time the top bar shows); "Details as of"
  (the newest `gcat_updated_at`); the pipeline's publish time and run id; the three credits in the Sources page's
  wording (now shared from `app/core/sources.py`) with CC BY 4.0; the conjunction caution; where the column
  definitions are; how lists and formula-like text are written; the pandas call.
- **CSV injection (OWASP).** A text cell that begins with `=`, `+`, `-` or `@` (after any spaces) gets a single quote
  in front; control characters, tab and carriage return included, become spaces; every text cell is quoted and its
  quotes doubled. The same quote goes in after a semicolon inside a cell, and in the notes after each comma,
  semicolon or tab, because those are where a spreadsheet starts a new cell (Excel separates on semicolons in
  locales with a decimal comma). Numbers are written bare only when they are numbers in the dataset.
- **Encoding.** UTF-8 with a byte-order mark. Without it Excel opens the file in the Windows code page and shows
  "SociÃ©tÃ© EuropÃ©enne Des Satellites" for 131 objects' owner (28 Nov 2026 data). pandas and Python's `utf-8-sig`
  skip the mark.
- **File name.** `sattrack-objects-YYYY-MM-DD.csv`, the UTC date of the download.
- **Serving.** Rows are rendered once at start-up, a column at a time, 4,000 rows at once, and kept as
  zlib-compressed blocks of 500 rows. A request decompresses the blocks it needs and streams them, gzip-compressed on
  the way when the browser accepts gzip. `Cache-Control: no-store`.

## Evidence
Measured on the full 28 Nov 2026 snapshot (32,631 objects; `object_detail` schema 1, so `operator_group_name` is
empty there) on the Windows laptop, through Flask's test client, while other work was running on the machine: CPU
time, with the time to parse the `objects` dataset in the same process (0.62 to 0.77 s) as the yardstick.

| Selection | Rows | Size, plain | Size, gzip | CPU, plain | CPU, gzip |
|---|---|---|---|---|---|
| Every object (no clauses) | 32,631 | 20.70 MB | 3.22 MB | 0.05–0.17 s | 0.45–1.2 s |
| Every offered type, any status | 32,122 | 20.53 MB | 3.19 MB | 0.06–0.09 s | 0.45–0.69 s |
| The tracker's default (active payloads) | 16,619 | 11.23 MB | 1.48 MB | 0.11–0.16 s | 0.31–0.47 s |
| Starlink | 11,186 | 7.72 MB | 0.82 MB | 0.03–0.06 s | 0.17–0.23 s |

- Row counts equal plain pandas counts over the raw dataset (32,631 / 32,122 / 16,619 / 11,186).
- Per request: Python allocations peak at 1.9 MB (gzip) and 1.6 MB (plain); the largest chunk sent is 80 kB (gzip) or
  342 kB (plain). The response is larger than Heroku's 1 MB router buffer when uncompressed, so a slow client holds
  one of a worker's four threads (D-012), not the worker.
- Kept per worker: 3.27 MB of compressed rows and 0.26 MB of ids (20.7 MB if the rows were kept uncompressed, the
  first version).
- Start-up: rendering the rows takes 1.5 to 2.7 s of CPU in these runs (2 to 4 times the `objects` parse), with a
  transient peak of 25 MB. Rendering cell by cell took 4 to 8 s; all rows at once peaked at 98 MB.
- In the full file, 16 cells get the quote (GCAT `flight_id` values such as `-          /?`); 131 cells are not
  ASCII (`owner_country`). No value holds `;`, `|` or `#`.
- **Not measured:** wall-clock time on the dyno, memory on Linux, or a real download through Heroku's router. Excel
  itself was not run; what it does is taken from its documented behaviour (CSV import, the BOM, leading-quote text).

Tests: `tests/app/test_list_download.py` (rows against plain pandas for five filter states and a dropdown filter;
columns against the two JSON Schemas; every cell against the raw datasets; the notes' dates against the sample's own
files; pandas with `comment="#"`; hostile names and a hostile filter value split the way a spreadsheet splits them,
on comma, semicolon and tab; gzip; refusals), `tests/app/test_callback_table.py` (the control and its spec),
`tests/e2e/test_production_controls.py` (pressing the button in the production page saves the right file).

## Consequences
- The file's layout (notes, 76 columns, `"; "`, the BOM, the quote) is now something people may script against:
  change it with a CHANGELOG entry, and add contract fields at the end of their dataset's group.
- A field added to either contract needs adding to `OBJECT_FIELDS` or `DETAIL_FIELDS`; a test compares them with the
  schemas and fails until it is.
- 16 real values start with a quote they do not have at the source; the notes say so.
- Start-up is 1.5 to 2.7 s longer per worker on the laptop.
- A third public route that costs CPU per request (up to about a second for the full catalogue, compressed). There is
  no rate limit.

## For the owner
1. **Rows:** the filter's selection (the panel's count), including objects SGP4 cannot place, which the list omits
   (D-057 measured 32,120 placeable among the 32,122 objects of the offered types on 28 Nov, so about 2).
   Alternative: only what the list shows.
2. **Columns:** all 76 fields, contract order. Alternatives: a curated set (about 30: identity, status, owner,
   operator, launch, mass, orbit) or a reading order with the element set last.
3. **Notes:** `#` lines above the header. Alternatives in the table above.
4. **Button:** "Download CSV" above the table with a one-line note. Alternatives: in the filter panel under the
   count; a "Download" link in the credits line; an icon button.
5. **File name:** `sattrack-objects-2026-11-29.csv` (download date). Alternative: the data's date, or date and time.
6. **BOM:** on, for Excel. Alternative: off (cleaner for R's base `read.csv` and shell tools).
7. **Lists:** `"; "`. Alternative: a JSON array in the cell.

## Revisit when
- Start-up nears Heroku's 60 s boot limit, or `object_detail` gains the plan 5.1 physical fields (more columns to
  render): render lazily or trim the columns.
- The route is scraped or shows in dyno load: add a rate limit or serve a pre-built full file like `/data/`.
- Roadmap 3.6 or a later task moves the list into the browser: the control only needs the spec.
- A dataset with another licence is joined in (SatNOGS, CC BY-SA, plan 7.4): it must not go into this file.

## Related
D-009, D-010, D-012, D-031, D-048, D-054, D-057, D-061; roadmap 5.5, 5.4 (page per satellite), 5.3.
