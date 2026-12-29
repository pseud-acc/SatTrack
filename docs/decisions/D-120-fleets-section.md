# D-120 The Fleets section: /fleets and a server-written page per fleet

**Status:** Accepted for the parts the owner decided (23 Dec 2026, mock round "Fleet dashboards mocks", picks
`fleet1-*` and answers Q5 to Q10; the four follow-up questions and two additions, same day, quoted in the Decisions
log); Proposed for the parts marked *Proposed* below · **Date:** 2026-12-23 ·
**PRs:** #239 (this record), the pages (#240), the Galileo family rule (#237)
**Component:** `app/core/fleet_pages.py`, `app/core/page_shell.py` (the shared page shell, moved out of
`app/core/satellite_page.py`), `static/pages/fleets.js`, `assets/08_fleets.css`, the sitemap, the Fleets menu ·
**Tier:** full (URLs and the count rule are hard to reverse once cited)

## Context
Analysts and journalists in communications, technology and space want a fleet's figures they can cite: how many
satellites a constellation, satellite system or operator has working, how that changed each year, where the figures
come from and the series behind a chart. Today they are spread over the tracker (a filtered globe or list), Explore's
Missions and operators and Over time views (D-109, D-114) and the Fleets menu (3.20, D-088), none of which gives one
fleet's figures, history, sources and download on one address. Roadmap 7.13 (a scorecard per large fleet) and 7.16
(pages built to be cited) describe the same page.

Constraints: one Heroku dyno, two workers, 512 MB, every dataset in each worker (D-069); the pipeline keeps no hand
lists (no licensed-fleet sizes: no machine-readable source exists); groupings come from CelesTrak (D-026, D-047) with
the credit wherever shown; GCAT is CC BY; Space-Track's citation and the conjunction caution wherever orbital data
shows. The history the pages can draw today is `history_yearly` (D-109): yearly, per constellation (8), satellite
system (11) and the 30 largest operator groups, the operator group being the operator at launch (D-061).

Two counts disagree. The tracker counts payloads with a public orbit and "Active" status; GCAT counts every payload
it lists as working. GPS: tracker 37 working, GCAT 35. NRO: tracker 0 (none has a public orbit), GCAT 345.

## Options
| Question | Options (mocked on real data, A/B) | Owner's pick |
|---|---|---|
| Layout of a fleet's page | A tabs Now / Over time / Data, like Explore; B one long page | **A** |
| The index | A a sortable league table; B cards | **A** |
| Which count | A the tracker's everywhere; B GCAT's everywhere | **B**, with the change this year set small beside one headline figure, not a second big number |
| Chart cadence | A yearly now (history_yearly); B wait for monthly | **A** |
| Where it lives (Q5) | its own section at `/fleets`; under Explore; inside the tracker | **its own section at `/fleets`** |
| Which operators get pages (Q6) | top 30 now; every operator once the lifecycle dataset lands | **every operator, once the lifecycle dataset lands** |
| Operator counted by (Q7) | operator at launch; current operator | **current operator, with a note about the operator at launch** |
| Galileo's family (Q8) | keep GCAT's family as is; Earth-orbit objects only | **Earth-orbit objects only** (#237, a pipeline fix) |
| Fleets without history (Q9) | no page; a now-only page | **now-only pages**; filling them is high priority once the lifecycle mart lands |
| How pages are built (Q10) | Dash pages; server-written like `/satellite/<id>` (D-062) | **server-written** |

## Decision
1. **A Fleets section** at `/fleets` (the index) and `/fleets/<slug>` (one page per fleet). Slugs are the fleet's
   name in lower case, letters and digits joined by hyphens (`/fleets/starlink`, `/fleets/gps`,
   `/fleets/search-rescue-sarsat`); a clash between a constellation and a system takes a `-system` suffix. `/fleets/`
   is the index too; anything else under `/fleets/` is a 404 with `noindex`. The yearly series is at
   `/fleets/<slug>.csv` for fleets with history.
2. **Server-written pages** like the page per object (D-062): the whole document from the server, readable with no
   script; `static/pages/fleets.js` adds tabs, sorting, the chart and the copy buttons; ETag and `no-cache` with
   304s. **D-062's revisit trigger fired** ("a second kind of server-written page arrives"): `Shell` moves to
   `app/core/page_shell.py`, shared by both kinds. The Dash pages keep their own shell for now; they adopt the shared
   one in the minimalist top-bar PR (owner: "Yes, leave for now and wait for minimalist redesign").
3. **Pages**: a page per constellation and satellite system with at least one working payload in the objects
   dataset, tabs **Now** (headline figure, change this year, who runs it, orbit, first launch),
   **Over time** (yearly: in orbit at each year end, working and not; entered orbit and came down each year) and
   **Data** (the yearly table, the CSV, a citation to copy). Fleets with no `history_yearly` rows get a now-only page
   (Now and Data, no chart). "See these on the globe" sits above the tabs, on every tab, at every width (owner: "have
   a see on globe button in easy reach").
4. **The count rule** (owner, pick `fleet1-count: B`): the headline is GCAT's working payloads at the end of the latest
   year in `history_yearly` (the year to date, labelled "(to DD Mon)"), with the change since the end of the year
   before set small beside it. Where a fleet has no history, the tracker's count of working payloads with public
   orbits is shown and marked (†, "the tracker's count") so the two are never mixed silently.
5. **Operators**: `history_yearly`'s operator groups (the 30 largest), counted by the **operator at launch** with a
   note saying so (owner's answer (a)), until the lifecycle data's current-operator field lands (Q7); then they
   switch. Each operator row opens `/fleets/operator/<slug>` with Now, Over time and Data like a fleet (owner: "the
   operator tab - should have clickable rows similar to constellations that open out into an over time tab and
   now"); its Now tab lists the fleets it runs, linked to their pages. An operator page has no globe button: the
   tracker has no operator filter, and a button that cannot work is not shown. Every operator gets a page once the
   lifecycle dataset lands (Q6).
6. **Sources on every page**: "GCAT (J. McDowell, planet4589.org), CC BY 4.0" for status, history, operators and
   missions; "Constellation groups: CelesTrak (Dr T.S. Kelso)" for the groupings (or the publisher of a recorded
   manual grouping, D-047); "USSPACECOM via Space-Track.org" for orbits, with "Public element sets must not be used
   for conjunction (collision) assessment." The citation and each copied figure carry their source and date.
7. **Memory**: the store keeps only the figures it draws (no records, no history index after start-up) and renders
   each page once, on its first request, then serves it from a per-worker cache.
8. **Navigation**: Fleets > "All fleets" opens `/fleets`; the server pages' top bar links to it; each fleet in the
   Fleets menu opens its `/fleets/<slug>` page (owner: "Yes, but have a see on globe button in easy reach"), whose
   top button opens the tracker filtered as the menu did (3.20). The minimalist nav (redesign B, Fleets second in the
   bar) is a separate PR that waits for these pages.
10. **What the words mean** (owner: "should be some kind of description/about to tell a user what constellation,
   satellite system and operator actually means"): about 30 words each with real examples, on `/fleets` (each kind's
   tab) and one line on each page, each from a space source (a space agency or space-data publisher), never a
   third-party reference such as Wikipedia (owner, 23 Dec 2026: "Only verified space sources - never wikipedia").
   Satellite system: EUSPA "What is GNSS" ("any satellite constellation that provides global positioning");
   operator: GCAT's column descriptions ("the owner/operator of this object"). No space agency page defines
   "constellation" word for word (ESA, UNOOSA, NASA checked 23 Dec 2026), so that one is SatTrack's own plain wording,
   supported by CelesTrak, whose groups SatTrack uses. Each source sits behind a small ⓘ bubble, opened by click, tap,
   keyboard or hover (owner: "a clickable hovertext info bubble at most"). A test fails if any Fleets page, CSV or
   this record links to wikipedia.org.
11. **Renamed groups** (owner: "Yes, keep old addresses and redirect"): an old address answers 301 with the current
   one, never from a hand list. The app half is built: a groupings record's `former_grouping_names` give the old
   slugs (a live page's slug is never taken over). *Proposed*, a pipeline follow-up: fill `former_grouping_names`
   automatically, keyed by CelesTrak's own group code (`celestrak_group`, which a title change leaves alone): each
   run compares each code's display name with the one in the last published groupings file and carries the list
   forward. Until then no group has former names, so nothing redirects (no rename has happened). It is a separate
   pipeline PR, not part of the app PR (#240): it needs state carried from one run to the next, which the pipeline
   has never kept (every model is rebuilt from the day's sources), so how that state is stored is its own decision;
   it also has to export `celestrak_group`, which the app datasets do not carry today, and it is tested and deployed
   by the pipeline's checks, not the app's.
9. **Sitemap**: `/fleets`, every fleet page and every operator page.

## Evidence
- Mock round, 23 Dec 2026: "Fleet dashboards mocks" artifact, Starlink, GPS, an operator and the index on the live
  datasets of 22 Dec 2026, at 1440 to 360 px, A/B per question; the owner's picks above.
- Live data, 22 Dec 2026 (`app-live-2026-12-22`): 31 fleets with a working payload (12 constellations, 19 systems),
  19 with yearly history, 29 operator groups. Starlink 11,104 working at the end of 2026 (to 21 Dec) by GCAT, +2,066
  on 2025.
- Memory, same data, `tracemalloc` (feature/fleets-pages): the store's build 144 ms; every page and CSV rendered 21 ms
  (0.4 ms each); 0.36 MB of rendered pages and 0.40 MB for the whole store (figures plus every cached page), per
  worker. Peak during the build is the objects parse the app already holds.
- The Galileo family in GCAT includes the 1989 Jupiter probe (S20298, orbit class EEO); on the 28 Nov 2026 warehouse
  it is the only non-Earth-orbit object among the twelve system families. #237 counts Earth-orbit payloads only.

## Consequences
- A second page kind shares `page_shell.py`; a third (countries, orbits: 7.16) adds a module, not a copy.
- Fleet URLs are public and cited: a renamed CelesTrak group changes a slug, and the old one redirects (decision 11).
- GCAT's figures and the tracker's differ on purpose; every page says which it shows.
- New tests: unit and HTTP (`tests/app/test_fleet_pages.py`), browser journeys and widths
  (`tests/e2e/test_fleet_pages.py`), and every control mapped to its effect check (`test_production_controls.py`).

## Decisions log
| Date | Question | Owner's answer (quoted) | Recorded as |
|---|---|---|---|
| 23 Dec 2026 | Layout, index, count, cadence (round 1 picks) | `fleet1-layout: A`, `fleet1-index: A`, `fleet1-count: B` (one headline, the change small beside it), `fleet1-cadence: A` | decisions 3, 4 |
| 23 Dec 2026 | Q5 to Q10 | own section at /fleets; every operator once the lifecycle dataset lands; current operator with a note about the operator at launch; Galileo Earth orbit only; now-only pages; "wait for the fleet pages, go with server-written" | decisions 1, 2, 3, 5 |
| 23 Dec 2026 | Operators counted by launch operator until the current-operator field exists? | "go with (a)" | decision 5 |
| 23 Dec 2026 | Fleets menu entries open the fleet pages? | "Yes, but have a see on globe button in easy reach" | decisions 3, 8 |
| 23 Dec 2026 | Dash pages share the page frame? | "Yes, leave for now and wait for minimalist redesign" | decision 2 |
| 23 Dec 2026 | CelesTrak renames a group? | "YEs, keep old addresses and redirect" | decision 11 |
| 23 Dec 2026 | (addition) | "the operator tab - should have clickable rows similar to constellations that open out into an over time tab and now" | decision 5 |
| 23 Dec 2026 | (addition) | "should be some kind of description/about to tell a user what constellation, satellite system and operator actually means" | decision 10 |
| 23 Dec 2026 | (addition) | "Remove any wikipedia source. Only verified space sources - never wikipedia (as its a 3rd party reference). Also, the citation is too obtrusive. Should be a clickable hovertext info bubble at most." | decision 10 |
| 24 Dec 2026 | Start fleets on the current operator (Q6, Q7, Q9 once fleet_yearly landed, #241) | "start fleets on current operator" | As built (current operator) |
| 24 Dec 2026 | (bug) an operator page has no way to the tracker | "no click through to tracker" | As built (current operator), point 5 |
| 24 Dec 2026 | (addition) a list of a fleet's satellites | "would it make sense to have a list of the satellites in a fleet somewhere? At present two clicks are required (>tracker > list view)" | As built (current operator), point 6 |
| 24 Dec 2026 | Pages for operators found only at launch; keep Satellites its own tab | "yes add today's operator, give launch-only operators pages, keep the tab" | As built (current operator), points 7 and 6 |
| 24 Dec 2026 | Today's operator in the objects file; operator pages, Satellites and the Operator filter by it | "yes add today's operator" | As built (current operator), point 9 |
| 24 Dec 2026 | The globe's Colour by operator by today's operator | "yes, switch colour by operator to today's operator" | As built (current operator), point 9 |
| 24 Dec 2026 | The fleet Data tab: recommendation A (no Data tab; its contents beside what they describe; one link to the site's Data entry) | "Happy with recommendation A" | As built (current operator), point 8 |
| 24 Dec 2026 | The satellite details card: today's operator? | "1. Yes it should show today's operator" | As built (current operator), point 10 |

## As built (current operator), 24 Dec 2026
Appended after acceptance; the decisions above are unchanged. Built on `fleet_yearly` (D-086, "As built: the app
dataset", #241), which counts each CelesTrak constellation, satellite system and operator group per year, operators
both by GCAT's current owner (`current_operator`) and by the owner at launch (`launch_operator`).

1. **Operators by today's operator (Q7).** With `fleet_yearly` published, every operator figure (league table, page,
   CSV, citation) is by the current owner, said in one line on each page ("Counted by today's operator: the current
   owner GCAT records for each satellite..."). The note the owner asked for ("leave a note re. operator at launch"):
   where the two counts differ at the latest year end, one quiet line under the headline ("By operator at launch: N
   working. Both counts, year by year, are under Data"); the Data tab's yearly table has a sixth column, working at
   year end by operator at launch, and the CSV carries all four figures both ways (`launch_operator_*`). The index and
   /fleets/operator say how many operators' figures differ (61 on the sample). Without `fleet_yearly` (older data) the
   section falls back to decision 5 as first built, said so. The "operator at launch" stopgap notes are gone wherever
   the current operator is used.
2. **Every operator gets a page (Q6).** Every operator group `fleet_yearly` counts by current owner: 1,374 on the
   sample (27 Nov 2026 GCAT files), including those with nothing in orbit today (their history stays). Addresses
   from the name alone, never from order: the slug; a name with GCAT's "?" (an uncertain owner, e.g. "CAS?") takes
   `-uncertain`; a clash left takes six hex digits of the name's SHA-1 (none on the sample). The 30 earlier addresses
   are unchanged. The index's Operators tab shows the 50 with the most working satellites (with their trend lines)
   and links to **/fleets/operator**, every operator in one sortable table (no trend lines, so 1,374 rows are 458 kB
   of HTML, about 40 kB compressed), with a column for the count by operator at launch. Operator groups found only
   at launch (50: every satellite since sold or handed on, e.g. Contel) have no page. The sitemap lists every page.
3. **Fleets without history (Q9).** `fleet_yearly`'s constellations and systems are the same 19 `history_yearly`
   covers (the lifecycle mart carries one system per object), so the 12 now-only fleets (Orbcomm, the three Sentinels,
   seven augmentation systems and SARSAT) stay now-only with their note; constellations and systems take their series
   from `fleet_yearly` (equal to `history_yearly` on the sample, checked).
4. **Memory and speed** (live objects of 22 Dec 2026 with the sample `fleet_yearly`, `tracemalloc`): the store 2.75 MB
   per worker (a fleet's four yearly series packed in one integer array; its payloads as an array of SATCAT numbers);
   rendered pages and CSVs in a least-recently-used cache of 1.5 MiB per worker, plus the index and the operator list
   (0.55 MB) always kept, so at most about 4.8 MB per worker, under this record's 5 MB trigger. A page dropped from
   the cache renders again byte for byte (same ETag); every one of 1,407 pages and 1,393 CSVs rendered in 22 s through
   Flask (under 8 ms each). Build 1 to 2 s at start-up, peak 23 MB while `fleet_yearly` is parsed, then dropped.
5. **Operator pages open the tracker** (owner, 24 Dec 2026: "no click through to tracker"; decision 5's "no globe
   button" is superseded here). The tracker gains an **Operator** filter ("More filters"), on the objects dataset's
   `operator_group_name` (D-061; added to `app/contracts/filter_fields.yml` with its label "Operator" from the dbt
   schema; the browser's filter reads the same generated schema), and a tracker link `?operator=<name>`. An operator
   page's "See these on the globe" opens it, above the tabs on every tab like a fleet's. The objects dataset names
   each satellite's operator **at launch** only, so the button shows "the satellites it launched" beside it where the
   two counts differ, and there is no button where the tracker has none of its satellites.
6. **The Satellites tab** (owner, 24 Dec 2026). Every fleet and operator page with satellites in the tracker's
   catalogue has a Satellites tab between Over time and Data: name (opening `/satellite/<id>`), catalogue number,
   status, launch day, orbit class with middle altitude, operator (GCAT's), newest launch first. The server writes
   the first 100 rows (the tab reads with no script); the page script loads the whole list from
   `/fleets/<slug>/satellites.json` when the tab first opens, sorts by any heading and pages 100 at a time. Starlink:
   11,136 rows, 833 kB of JSON, 77 kB compressed, built per request in under 0.3 s (never cached, so it costs no
   memory). "Download this list (CSV)" (`/fleets/<slug>/satellites.csv`) has every row and each column's definition
   and source. An operator's list is the satellites it launched (said so). A tab rather than Data: Data holds the
   yearly figures behind the charts and the citation; a list of thousands of rows below them would bury both on a
   phone. Object type is not a column: a fleet is its payloads only, which the tab says.
7. **Operators found only at launch** (owner, 24 Dec 2026: "give launch-only operators pages"). The operator groups
   `fleet_yearly` has by operator at launch but not by today's operator (50 in the 22 Dec data, such as Contel) each
   get a page and a row in every operator's list, with 0 working today and a plain first line: it no longer runs any
   satellite in GCAT's catalogue, the satellites it launched having come down, stopped working or passed to other
   operators (and how many of those still work, run by others). Over time charts and tabulates the satellites it
   launched, by operator at launch. Their addresses never take one of today's operators' (a clash takes the name's
   SHA-1 digits), so no existing page moves.
8. **No Data tab** (owner, 24 Dec 2026: "Happy with recommendation A"). Point 6's Data tab is gone from every fleet and
   operator page; nothing it held is lost. The yearly table is a "Show as table" toggle (a native `<details>`, by
   mouse, tap or keyboard, with no script) under the Over time chart, with the operator's column by operator at
   launch and its note; "Download this chart's data (CSV)" (the same CSV, every figure both ways for an operator) and
   one quiet "Cite this page" line (the citation behind its ⓘ, with Copy citation and Copy link) sit under it. A fleet
   with no yearly history has the citation line under Now; its old "Open the list in the tracker" is covered by the
   Satellites tab, its CSV and "See these on the globe". The "By operator at launch" line under the headline links to
   the table (`#fleet-table-toggle` opens Over time and the toggle). Each page ends with one "All SatTrack data ›"
   link to the site's Data entry: the Sources page, the top bar's Data menu's first entry, until the Data section
   exists. An old `#pane-fleet-data` link opens the page on Now.
9. **Today's operator in the tracker's data** (owner, 24 Dec 2026: "yes add today's operator"; a PR stacked on the
   one above). `fct__satellite_master` gains `current_operator_group_name` (the lifecycle intermediate's, GCAT
   currentcat `Owner` grouped by the D-061 rule, carried by `jcat` through `int__jsr__org_satellite_org_lists`, which
   keeps the mart within its six parent models; definition `col__current_operator_group_name`, from
   GCAT) and the objects file carries it (schema 6). Operator pages then go by today's operator on one basis: the
   facts ("What it runs"), the Satellites tab (its Operator column today's operator, with "launched by ..." under it
   where the operator at launch differs; the JSON and CSV add `launch_operator`) and the tracker's Operator filter
   (filter spec field `current_operator_group_name`, label "Operator"; `?operator=` links unchanged), so "See these
   on the globe" opens exactly the satellites the page counts. The "By operator at launch" line and the yearly
   table's column stay where the counts differ. An operator found only at launch (point 7) has no globe button (it
   runs nothing in the tracker today); its Satellites tab lists the satellites it launched, said so. The globe's
   "Colour by operator" and its key colour by today's operator too (owner, 24 Dec 2026: "yes, switch colour by
   operator to today's operator"), so the colours and the Operator filter agree; the selection card's Operator line
   still reads object_detail's operator at launch.
   Deploy order: the app is merged before the pipeline publishes schema 6, so it first starts on a schema 5 file with
   a contract warning (as for D-073 and D-084); until then every reader uses `operator_group_name` in its place
   (`state.upgrade_pre_today_operator`, the worker's same rule), tested in
   `tests/app/test_data_reload.py::test_schema_5_objects_load_with_operators_at_launch_then_schema_6_swaps_in`.
   Remove the fallback 14 days after schema 6 data.
10. **Today's operator on the details card** (owner, 24 Dec 2026: "1. Yes it should show today's operator"; follows
   point 9, whose last sentence it supersedes). `object_detail` carries `current_operator_group_name` too (the same
   mart column as objects; an additive field, so the file keeps schema 2; contract and export test updated). The
   tracker's details card and the page per object (`/satellite/<id>`) show today's operator on the Operator line and
   in the line under the name, with a muted "Launched by X" on its own line underneath only where the operator at
   launch differs, so the card, the colour key and the Operator filter name the same operator. Until the next run
   publishes the field, a details record without it takes the objects record's value, else the operator at launch
   (`selection.js` `operatorToday`, `satellite_page.operator_today`; no "Launched by" line then). The list download
   gives the field once, in object_detail's place, with the objects value. Tested on the sample's changed-hands
   satellite with the longest names at 1440 to 360 px (`tests/e2e/test_selection.py`, `test_satellite_page.py`) and
   card, colour key and filter together (`tests/e2e/test_panel_tabs.py`).

## Revisit when
- The lifecycle dataset (D-086) reaches the app: operator pages for every operator (Q6), by current operator (Q7),
  history for the now-only fleets (Q9), monthly cadence, and roadmap 7.13's launches and re-entries in the last year.
  (Fired 24 Dec 2026 for Q6 and Q7, see "As built (current operator)"; Q9 needs the systems an object belongs to in
  the lifecycle mart; monthly cadence and 7.13 remain.)
- The objects dataset carries each satellite's current operator: the operator pages' facts, Satellites tab and globe
  link switch from the operator at launch to it.
- The store passes 5 MB per worker, or rendering a page passes 50 ms: render at start-up or trim the cache.
- A published, machine-readable licensed-fleet source appears: add the licensed size (7.13).
- The Dash pages adopt the shared shell (minimalist nav PR).

## Related
D-062 (server-written page per object; its trigger fired here), D-026, D-047 (CelesTrak groupings), D-061
(operator group), D-069 (memory), D-073, D-086 (lifecycle mart), D-088 (Fleets menu purpose groups), D-109
(Explore Over time), D-114 (Missions and operators), D-116; roadmap 7.13, 7.16, 3.20.

## As built (rename redirects)
*24 Dec 2026, PR `feature/fleet-rename-redirects` (owner, 24 Dec 2026: "start the automatic rename redirects"). Decision
11's pipeline half, built as proposed with these choices; decision 11's accepted text above is unchanged.*

**What a fleet's identity is.** `int__xsrc__fleet_group_identity`, one row per fleet the run names, with a code its
publisher keeps when only the name changes, prefixed by who sets it:

| Fleet | Code | Example |
|---|---|---|
| CelesTrak constellation or system | `celestrak:` + CelesTrak's `GROUP` query parameter | `celestrak:gps-ops` (GPS) |
| System named by an SBAS member's token (D-047 step 4) | `celestrak:` + umbrella group + token | `celestrak:sbas:EGNOS` |
| Seed grouping (D-047) | `seed:` + its name (the seed has no code) | `seed:QZSS` |
| Operator group (D-061) | `gcat:` + GCAT's UCode, or the seed's group | `gcat:ONEWEB` |

On the 7 Dec 2026 warehouse: 12 constellations, 19 systems, 3,136 operator groups, every code unique (a test). Every
operator group is listed, not only those with a page, so a group that gains a page later already has its history.

**State between runs** (the decision this record left open). One dbt model keeps state:
`int__xsrc__fleet_group_name_history`, `materialized: incremental`, `delete+insert` on (kind, code, name),
`full_refresh: false`, `on_schema_change: append_new_columns` (D-087's lesson with dbt 2.0.8). Each run adds the names
it sees for the first time (`first_seen_at`, `first_seen_run_id`) and moves the last seen run of the names it sees again
(`last_seen_at`, `last_seen_run_id`); no row is ever deleted. `int__xsrc__fleet_group_name` marks the latest run's names
as current (the largest `last_seen_at`; every row a run touches carries the same UTC timestamp), and the mart
`dim__fleet_group_name` (contract, public) carries them to the export. dbt-bouncer: MAT-02 excludes this one model and
MAT-06 allows it `incremental` and requires `full_refresh: false`.

| Failure | What happens |
|---|---|
| A model or test of the enrichment unit fails | The unit is put back from the live warehouse (`restore_unit_from_live`): the history as the last good run left it |
| The run fails as a whole | The state script never promotes the warehouse: the same |
| CelesTrak refuses or is skipped (D-039, D-040) | The last landed group list is used: same names, nothing changes |
| A run sees no fleets at all (not expected) | Nothing is added, so the previous run's names stay current |
| `dbt build --full-refresh` | The model is skipped by `full_refresh: false`: the table stays |
| The export fails its checks | `fleet_names` alone is left out; the app refuses a reload that drops a dataset it serves, so it keeps the last good copy |

| Options for the state | For | Against |
|---|---|---|
| **dbt incremental model (chosen)** | In the warehouse already carried run to run; dbt's tests, docs and lineage; restored with its unit | A named exception to "intermediate models are tables" |
| A Python table written after dbt | No dbt exception | Outside dbt's tests and lineage; a second write path into the warehouse |
| Compare with the last published groupings file in S3 (this record's first idea) | No warehouse state | Needs the bucket at build time; operators are not in that file; the file is replaced each run, so names older than one run are lost |

**What is published.** A new optional dataset `fleet_names` (schema 1, key kind + code + name): every name each fleet
has had, with `current_fleet_group_name` and `flag_current_name` on each record and when each name was first and last
seen. About 3,200 records. Not `former_grouping_names` inside `groupings`, as proposed: operators are not in
`groupings`, and one flat, self-describing record per name needs no lookup to say where an old address goes. The
history keeps names, not slugs: the slug rule lives in the app (with the constellation/system clash suffix), and a
second copy in SQL could drift from it; the app makes each former name's slug by the same rule as the live pages'.

**How the app answers** (`app/core/fleet_redirects.py`, called by `FleetStore`; the route code in `fleet_pages.py` is
unchanged but for the CSV and Satellites-list rules):
- `/fleets/<old slug>` and `/fleets/operator/<old slug>` answer 301 with the current page; `<old slug>.csv` answers 301
  with the current CSV only where the current fleet has one;
- a slug a live page has is never redirected: **the fleet that has a name now wins**. A reused name (group A renamed
  away from "X", group B later called "X") shows B at `/fleets/x`; A's old links then reach B's page, which is what the
  address now means;
- a fleet whose current name has no page (no working satellite today, or the latest run did not see it) has no target,
  so its old addresses stay 404s; so does any slug never seen;
- a former name whose slug equals the current one (a change of case) needs no redirect;
- an old slug two fleets once had goes to the one that had it most recently (`last_seen_at`), then the smaller code;
- every target is a live page and no live slug is an alias, so a redirect is always one hop and never loops.

**Limits.** The history starts at the first run after this merges: renames before then were never recorded. A seed
grouping's code is its name, so renaming a seed row (a PR) reads as a new fleet. If CelesTrak changes a group's code
(a config change, D-026) the code changes too; usually the title, and so the address, stays. A seed change that moves
a UCode into another operator group (D-061) retires the old group: its pages, if any, are not redirected.

**Evidence.** On a copy of the 7 Dec 2026 warehouse with dbt 2.0.8: first build 3,167 names, all current; a second run
after changing gps-ops's title to "NAVSTAR GPS Operational" and Planet's current GCAT phase name to "Planet Labs PBC"
gave 3,169 rows, "GPS" and "Planet" kept as former names of `celestrak:gps-ops` and `gcat:COSMOG`; the models' 19 data
tests passed; `dbt run --full-refresh` left the 3,169 rows as they were. Tests: `pipeline/ingestion/tests/
test_fleet_names.py` (the models' SQL run by DuckDB over simulated runs: a CelesTrak rename, an operator rename, a
rename and back, a reused name, a fleet gone, determinism), `test_export_app_csvs.py` (the envelope, left out alone
when missing or broken), `tests/app/test_fleet_pages.py` (redirects for each kind, the collision rule, one hop, 404s,
a broken dataset, and the live route over HTTP).

**With the current-operator pages (#248, merged first).** Every operator `fleet_yearly` covers has a page, including
those that only launched satellites (launch-only operators), all D-061 operator groups and so all in the history. A
former operator name's slug is made by `operator_slugs([name])` (the name as a slug, `-uncertain` for GCAT's "?"); a
clash slug with a hash suffix belongs to a live page, so it is never an alias. A former name's Satellites list
(`/fleets/<old slug>/satellites.json|csv`) redirects to the current page's list too.

**27 Dec 2026:** the Over time chart is by day once `fleet_daily` is published: D-131.

## As built: the way in (2.46.0, 29 December 2026)

The owner picked version A of the entry page (28 December 2026), asking for a globe that answers at once, the three kinds
back with what the words mean, and a fuller introduction; round 2 was approved on 29 December 2026.

- **One page, two states.** `app/core/fleet_entry.py` writes every row, link and answer; `static/viewer/fleets_entry.js`
  adds the globe, filters and search. Without the script, WebGL or `fleet_profiles` the page still lists and links everything.
- **One count per fleet.** A row, the table and the fleet's own page give the same figure (`FleetStore.figures`).
- **An operator's filter is GCAT's organisation class** (`organisation_class`, added to `fleet_profiles`' operators), not
  its satellites' ownership labels, which would call the Italian Space Agency a company. The filter waits for the first
  pipeline run with the field.
- **Kept:** the `#pane-fleet-...` addresses, the sortable tables with their trend lines (folded under each list), the
  History comparisons, the space stations card, every operator's list, and the definitions' sources.
- **The globe starts with the page** (`fleet_preload_header`; the worker no longer waits for the fleet's record).
