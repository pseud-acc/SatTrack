# D-118 Upcoming launches come from Launch Library 2, a third recorded exception, credited; past launches stay GCAT and Space-Track

**Status:** Accepted (owner, 23 Dec 2026); the page layout superseded by [D-130](D-130-launches-on-the-globe.md) · **Date:** 2026-12-23 · **PRs:** this PR (docs/upcoming-launches-source); build in
feature/upcoming-launches
**Component:** a new pipeline ingestion step and dataset (`launches_upcoming`), the Events page (`app/core/events_entry.py`,
`app/layouts/layout_events.py`), a new Events page `/events/launches`, CLAUDE.md "Security and data" ·
**Tier:** full (it would add a third recorded exception to "never republish another tracker's compiled data", a new
external dependency in every pipeline run, and a public data contract other features would build on)
**Fires:** D-112's revisit trigger "A fourth kind of event arrives (three cards side by side is the most the laptop row
holds well)"; answered by layout B below (a strip above the three cards, so the row of cards stays at three).

## Context
The owner wants upcoming launches as a companion to the Events tab (roadmap, 23 Dec 2026: "Future launches - start work
on this in a sub agent, this will be a companion to the events tab on the site"). `/events` today holds cards for
Re-entries, Close passes and Orbit changes (D-112, D-115), each worked out from original publishers' data (Space-Track,
GCAT).

The constraint that decides this feature is CLAUDE.md "Security and data": "Take data only from its original
publishers; never republish another tracker's compiled data." The recorded exceptions are CelesTrak's group lists
(D-026, D-043, D-047) and SatChecker's copies of Space-Track element sets (D-096). A launch schedule is a forecast that
no single original publisher issues for the whole world: each launch provider or state announces its own, in its own
format, if at all. The places that hold one list for every launch are compiled by others (The Space Devs' Launch
Library 2, Next Spaceflight, RocketLaunch.live).

"Pipeline design" also applies: unattended and deterministic, no hand lists or manual reviews, a failing build keeps the
last good data, and nothing the app depends on day to day may need a human more often than every 14 days.

Audiences (owner's list, 13 Dec 2026): kids and casual visitors ("when is the next rocket?"), sky watchers (a launch
they might see), analysts and journalists (what is going up, for whom, how sure the date is), educators. Rivals that
win these people today: Next Spaceflight, RocketLaunch.live, Space Launch Now / Launch Library 2 apps, and the
providers' own sites. SatTrack's case over them: the launch sits beside the same objects on the tracker and their fate
afterwards (re-entries, orbit changes, close passes), with sources and uncertainty shown, which no launch-only site does.

## Evidence
Read on 23 Dec 2026, 17:30-18:30 UTC, from a residential connection, with no login and no API key (four Launch Library 2
calls in all). The owner chose from an options page with a mock on that day's data
(https://claude.ai/artifact/29S7F4d94MbsZJcoZvdUCv).

### What each candidate publishes

| Source | Kind | Coverage of the next 30 days | Machine-readable | Cadence | Terms for public reuse | Determinism and failure modes | Needs a human |
|---|---|---|---|---|---|---|---|
| **Launch Library 2** (The Space Devs), `https://ll.thespacedevs.com/2.3.0/launches/upcoming/` | Compiled by others | 14 upcoming launches in the next 30 days (the yardstick for this table); 471 upcoming in all, the furthest in FY 2027. Past check: its 27 launches of Nov 2026 match GCAT's 27 orbital launches of Nov 2026 one for one (within 3 hours) | Yes: documented JSON API (OpenAPI docs at `https://ll.thespacedevs.com/docs/`), versioned (2.3.0 supported, 2.4.0 unreleased) | "updated as often as needed, which means multiple times within an hour during launches or events", otherwise "a few times per day" (FAQ) | **None published.** `thespacedevs.com/llapi`: "The whole database is open to everyone, for free." No licence, terms or attribution text on `llapi`, the docs, the FAQ or the privacy page (updated Dec 2026); `/terms` is a 404. The FAQ asks for "a descriptive and identifiable User-Agent" | 15 calls an hour per IP without a key (`/api-throttle/` answered `your_request_limit 15, limit_frequency_secs 3600`). GitHub's runners share IPs, so a 429 is possible on any run. Day-to-day data from "1st-party", "2nd-party" (journalists) and "community" sources (FAQ): its own `status` says how sure each date is | No (one call a run). A key (Patreon) needs a payment and a secret |
| **Launch providers' own pages** | Original publisher | Of the 14: SpaceX 4, ULA 1, Rocket Lab 1, Avio/Arianespace 1, MHI/JAXA 1, Space One 1 publish something; CASC 3, China Rocket 1 and the Russian Space Forces 1 (5 of 14, 36%) publish no schedule | Mostly no. SpaceX's site reads an undocumented feed (`content.spacex.com/api/spacex-website/launches-page-tiles/upcoming`): 3 entries today, two of them Starlink missions dated 18 and 21 Dec still marked "upcoming" (stale), times without a time zone (USSF-494 "20:48" is 01:48 UTC, i.e. US Eastern). ULA's next-launch page is HTML: "Jan. 19, 2027 at 2:35 p.m. EST (1935 UTC)", which matches LL2 to the minute. Arianespace: press releases ("Flight VA272: Launch rescheduled", 18-22 Dec). Rocket Lab, JAXA, Space One, ISRO: not verified (404, no schedule text found, or certificate error from this machine) | Each its own | Each its own; mostly silent on reuse of schedules | Six or more page scrapers, each breaking when its site changes; no common identifiers; undocumented feeds can vanish | Yes: each broken scraper needs a fix, likely more often than every 14 days across six sites |
| **Maritime and air hazard notices** (US NGA NAVAREA IV/XII and HYDROPAC/HYDROLANT; Japan's NAVAREA XI; China MSA; FAA NOTAMs) | Original publisher (the state issuing the warning) | The only original source for Chinese launches; covers most launches over sea. A window of hours to days and a hazard area, normally no payload and often no rocket | NGA has a JSON API (`msi.nga.mil/api/publications/broadcast-warn?output=json`, documented only by third parties); it answered **503** to every request from here (unverified). NAVAREA XI pages: 404 at the URLs tried. FAA NOTAM API needs a key (not called). Free text throughout | Issued days before each launch | US government works are public domain (NGA, FAA); others unstated | Free-text parsing ("ROCKET LAUNCHING", coordinates, windows) is a rule set that drifts; one launch appears in several notices; drop zones are not launches | A text rule that will misread new wordings; a reviewer would want to check matches |
| **FAA Office of Commercial Space Transportation** (`faa.gov/data_research/commercial_space_data/launches`) | Original publisher (licensing) | US-licensed operations only | The page is a script-drawn dashboard; the HTML holds no data ("Last updated: Tuesday, September 22, 2026"); WebFetch got 403. Past operations, not a forward schedule (unverified beyond that) | Unknown | Public domain | Not a schedule | n/a |
| **GCAT** (J. McDowell, planet4589.org) | Original publisher (CC BY) | 0: the launch list (`launch.tsv`, "Updated 2026 Dec 22") holds launches that happened; the site's contents list no planned-launch file | TSV | Weekly or so | CC BY 4.0 | Already in the pipeline | No |
| **Space-Track** (`space-track.org/documentation`, public part) | Original publisher | 0: nothing forward-looking for launches. The only "upcoming launch" text is form R-15, which operators send *to* USSPACECOM ("Provide detailed parameters on an upcoming launch"), not published | n/a | n/a | Its terms (D-064) | n/a | n/a |
| **RocketLaunch.live** (`rocketlaunch.live/api`) | Compiled by others | "The next five launches are accessible freely"; full API for Premium members | JSON, key required for every call | Unknown | No licence; "humbly request" the text "Data by RocketLaunch.Live"; "for informational purposes only" | Five launches is too few | Key and paid tier |
| **Next Spaceflight** (`nextspaceflight.com/api_access/`) | Compiled by others | n/a | "a free, limited API for launch names and dates for community and personal projects"; "we currently don't have an ETA on when this may be available" | n/a | Not stated | Not available | n/a |

### How sure the dates are (LL2 today)
LL2 gives every launch a `status` and a `net_precision` (its own definitions, quoted from the API):
- status Go: "Current T-0 confirmed by official or reliable sources." TBC: "Awaiting official confirmation - current
  date is known with some certainty." TBD: "Current date is a placeholder or rough estimation based on unreliable or
  interpreted sources."
- precision: to the second, minute or hour; "expected on the given day"; "in the given month"; a quarter (Q1-Q3); a
  half (H1); "the given fiscal year of the launch country".

Of the 14 launches in the next 30 days: 9 Go, 4 TBC, 1 TBD; 7 to the minute or second, 6 to the hour, 1 to the month
(Soyuz-2.1b from Plesetsk, "Kosmos (EKS 7/Tundra 7?)", December). Beyond 30 days the first 100 listed launches thin out
fast: of the 85 after 22 Jan, 34 have a month, 3 a day, 2 a time, and 46 only a quarter, a half or a fiscal year.
Three Chinese launches carry "Unknown Payload".

### Coverage of a composite of original publishers, against the same 14 launches
- A documented, structured first-party feed: **0 of 14**. Undocumented but structured (SpaceX's feed): 1 of 14
  matched today (USSF-494); the feed missed SpaceX's other three and held two stale entries.
- Any first-party page at all (HTML or press release, one scraper per provider): at most **9 of 14 (64%)**, of which 2
  were confirmed today (ULA, SpaceX USSF-494).
- No first-party schedule: **5 of 14 (36%)**: every Chinese and Russian launch. Their only original-publisher trace is a
  hazard notice, which could not be read from here (NGA 503).

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. Original-publisher composite**: scrape each provider's page or feed, plus hazard notices for launches no provider announces | Keeps the repo rule with no new exception; every row cites its publisher | At most 64% of next month from providers, 0% from a documented feed; the other 36% (China, Russia) only as hazard windows with no rocket or payload, from a source not reachable here; six or more scrapers that break on every site change (fails the 14-day rule); free-text parsing of notices is a drifting rule; no shared IDs, so de-duplicating a launch seen by a provider and two notices is guesswork | A world list a journalist would trust less than the rivals'; heavy upkeep |
| **B. Launch Library 2 as a third recorded exception, credited** (owner-approved, chosen): one documented call per pipeline run, upcoming launches only; once a launch has happened SatTrack shows it from GCAT and Space-Track as today | 14 of 14 of next month; matched GCAT 27 of 27 for Nov 2026; documented JSON, stable versions; its own status and precision words label how sure each date is; one call a run is 4 a day against 15 an hour; nothing to maintain by hand | Republishes another site's compiled data (needs the owner's exception, like D-026); **no published licence or terms**, so permission rests on "open to everyone, for free" and silence, as D-026 did for CelesTrak; shared runner IPs can hit the 15-an-hour limit (fail closed); its day-to-day sources include journalists and community reports | Events card and list page; later: link a launch to its objects by COSPAR designator (`launch_designator`) once Space-Track catalogues them; "launched this week" on the front page |
| C. Hybrid: B for the list, plus first-party checks (ULA page, SpaceX feed, NGA notices) that flag disagreements | Shows where the provider and LL2 differ; a journalist sees both | All of A's scrapers come back, only to second-guess a list that agreed with ULA to the minute; disagreements need someone to judge them (a manual review) | Possible later for one provider with a documented feed |
| D. Not doing it | No exception, no new dependency | Events has no "next"; kids and casual visitors keep going elsewhere for "when is the next rocket?" | Leaves the companion the owner asked for undone |

### What the page would show under each
| | A (composite) | B (LL2) | C (hybrid) |
|---|---|---|---|
| Events card | "N launches announced in the next 30 days" counting provider-announced launches; a second figure "M launch hazard windows" for the rest | "14 launches in the next 30 days"; "Next: Falcon 9, Starlink Group 15-21, today 22:49 UTC"; rows "9 dates confirmed", "next from China: Long March 2C, 24 Dec" | As B, with "1 date differs from its provider" when one does |
| Fields per launch | Provider's own: rocket, mission name, date and time as the provider writes it (time zone as published), site; hazard rows: window, area, issuing office | Rocket, mission, provider, site and pad, orbit, date and time in UTC, status word, precision; "payload not announced" for LL2's "Unknown Payload" | As B, plus the provider's date where read |
| How far ahead | As far as each provider says (most: next launch only); hazard notices: days | Next 30 days by day and time; then grouped: "January 2027 (9 launches, day not set)", "First quarter 2027 (18)", "First half 2027 (11)", "Fiscal year 2027 (5)" | As B |
| Uncertain dates | Provider's own words; hazard rows as a window "between 14:00 and 15:00 UTC on 24 Dec" | Time shown only to LL2's precision: "22:49 UTC" (minute), "about 14:00 UTC" (hour), "on 12 Jan, time not set" (day), "some time in December" (month); a status label: Confirmed (Go), Expected (TBC), Rough date (TBD) | As B |
| Credit | Each provider by name | "Upcoming launches: Launch Library 2 (The Space Devs), compiled from providers, agencies and press reports" on the card, list and Sources page; dates "as of <fetch time>" | As B plus providers |

## Pipeline fit (for option B; A in brackets)
- **Step:** a new ingestion step after the GP pull in every 6-hourly run (D-078): one GET of
  `/2.3.0/launches/upcoming/?limit=100&mode=normal` with an identifiable User-Agent (no personal details), raw JSON to
  the warehouse's raw tables (D-040), then dbt `stg_ll2__launch_upcoming` (rename and cast) and a mart
  `fct__launch_upcoming` (one row per LL2 launch id; columns written out; contract; `flag_*` for confirmed and for
  time-known), exported as dataset `launches_upcoming`. Fields kept: id, name, mission name and type, rocket full name,
  provider name, pad and location names, latitude and longitude, net, net precision, window start and end, status
  abbreviation, orbit, last updated. Images, webcasts and descriptions are left out (images carry their own rights).
  [A: one step per provider and per notice service, each with its own parser.]
- **Cadence:** 4 calls a day, against 15 an hour allowed. Never retried within a run (the D-008 pattern: a 429, a 5xx
  or an HTML body means "no update this run").
- **Fail closed:** contract tests on the raw file (JSON parses; `count` > 0; every row has id, net and status;
  `net` parses; at least one launch in the next 14 days). A failure keeps the last good dataset. The card and page carry
  "as of <fetch time>"; a dataset older than 48 hours hides the card and the page says the schedule is out of date (a
  schedule goes wrong within days). Three failed days in a row reach the owner's same-day email for pipeline issues
  (owner, 18 Nov 2026).
- **Determinism:** the output is a pure function of the fetched file; no hand lists. Unknown status or precision
  values show the raw code (graceful degradation).
- **Definitions:** column doc blocks quote LL2's own definitions (status and precision descriptions above, from the
  API); the rest cite `ll.thespacedevs.com/docs/`.
- **Human touchpoints:** none day to day. One-off: the owner's exception, optionally a note to The Space Devs. A
  Patreon key would add a secret and a renewal date (credential renewals file).

## Decision
Option B, with the owner's answers (decisions log below):
- **Source.** Upcoming orbital launches come from The Space Devs' Launch Library 2 (LL2), API 2.3.0, endpoint
  `https://ll.thespacedevs.com/2.3.0/launches/upcoming/`. This is the third recorded exception to "never republish another
  tracker's compiled data" (CLAUDE.md). Scope: launches that have not happened yet. A launch that has happened is shown
  from GCAT and Space-Track as today; LL2 data is never used for past launches, objects or orbits.
- **Fetch.** Only the pipeline fetches LL2 (as D-008 for CelesTrak): one request per run (every 6 hours, D-078), on the
  free tier without a key, with an identifiable User-Agent naming SatTrack and its site and no personal details, a
  timeout, and no retry within a run. A 429, a 5xx, a timeout or a body that is not the expected JSON means "no update
  this run": the last good dataset is kept.
- **Credit**, wherever the data is shown (the Events strip, the launches page, the Sources page): "Upcoming launches: Launch
  Library 2 (The Space Devs)", with the fetch time. No permission was asked first (owner: as D-026 did).
- **Page.** `/events` gets a full-width "Coming up" strip above the three event cards (layout B). `/events/launches` lists
  the next 30 days by day, then later launches grouped by month, quarter, half and fiscal year as LL2's precision gives
  them. A launch's time is shown only as exactly as LL2's `net_precision` says; its status is shown in plain words from
  LL2's own status (Go, TBC, TBD). A launch whose payload LL2 lists as "Unknown Payload" is listed, as "payload not
  announced".
- **Cross-checks** against providers' own schedules (option C) are not built now; kept as a revisit trigger.

## Decisions log
| # | Question | Owner's answer (23 Dec 2026, pasted picks) | Why / trade-off accepted |
|---|---|---|---|
| 1 | Which source? | `source=B`: Launch Library 2 | Only source with the whole month (14 of 14); providers give at most 9 of 14 and none for China or Russia |
| 2 | Accept LL2 as a third recorded exception? | `exception=yes` | Permission rests on "open to everyone, for free" with no licence, as D-026 rested on CelesTrak's silence |
| 3 | Ask The Space Devs first, or go ahead? | `permission=go` | As D-026 did; if they object, the strip and page are switched off |
| 4 | Free tier or a paid key? | `key=free` | 4 calls a day against 15 an hour; no secret or renewal; a refused run on a shared runner IP keeps the last good data |
| 5 | How far ahead? | `horizon=30+later` | Next 30 days by day; later launches grouped as LL2's precision allows |
| 6 | Fourth kind of event on `/events` (D-112 trigger) | `layout=B`: a Coming up strip above the three cards | Keeps the three-card row D-112 set; launches read as "what's next" above the event cards |
| 7 | Launches with an unannounced payload | `payload=show` | Most Chinese launches; leaving them out would hide a third of next month |
| 8 | Option C cross-checks | `crosscheck=later` | Revisit trigger, not built |

## As built
Built in the feature PR on `feature/upcoming-launches` (version 2.24.0), 23 Dec 2026.

- **Ingestion**: `pipeline/ingestion/sattrack_ingest/launch_library.py`, stage `launch_library` in `run_pipeline.py`,
  holding no unit. One GET of `https://ll.thespacedevs.com/2.3.0/launches/upcoming/?limit=100&mode=normal` per run,
  60 s timeout, never retried, with an identifying User-Agent and no personal details; no request at all if the table
  was landed less than an hour ago (4 requests a day at most against the 15-an-hour free tier). Every call is written
  to `audit.ingestion_call`. Lands 22 fields, all text, in `raw_ll2.launch_upcoming`.
- **Check (changed from the design above)**: the design asked for "at least one launch in the next 14 days". The build
  instead refuses an answer that is not HTTP 200, is not JSON, has no results, lacks `id`, `net` or `status.abbrev` on
  any row, or repeats an `id`. The 14-day rule was dropped because it would depend on the clock at fetch time, and a
  genuine quiet fortnight is possible. Any refusal keeps the last landed copy, and the stage never fails the run.
- **dbt**: `stg__ll2__launch_upcoming` → `int__ll2__launch_upcoming`, which drops `Success`, `Failure`,
  `Partial Failure` and `In Flight` and adds `flag_payload_announced` and `flag_date_confirmed` →
  `fct__launch_upcoming`, a contracted public mart in the enrichment unit. A failed unit restores the last good mart.
  Column definitions are in `pipeline/docs/column_definitions/ll2__launches.md` (Batch 27) and `sattrack__derived.md`
  (Batch 28). They quote LL2's status and precision descriptions; fields LL2 shows but does not define are marked as such.
- **Dataset**: `launches_upcoming` (optional, schema 1, key `ll2_launch_id`, no floor), with contract
  `app/contracts/launches_upcoming.schema.json`. Its attribution reads "Upcoming launches: Launch Library 2 (The Space
  Devs)", and `fetched_at` is the load time.
- **App**: the Coming up strip on `/events` (layout B) and `/events/launches` (the next 30 days by day, a month-only
  launch after them, then Later by month, quarter, half and year). The credit and fetch time appear on both pages, and
  the Sources page has its own entry. The list is hidden once it is more than 48 hours old. A launch stays listed until
  its precision period ends.
- **Measured** on the real fetch of 23 Dec 2026, 17:33 UTC: 100 rows came back, and 99 remained after the launched
  filter (the Electron of 05:16 UTC had flown). The trimmed real fixture is
  `pipeline/ingestion/tests/fixtures/ll2/`. The app sample is `tests/app_data/launches_upcoming.json.*`, built through
  the same ingest, SQL and envelope check.
- **Licence note**: LL2 publishes no data licence or terms. Its OpenAPI document (`/2.3.0/json`) states
  "Apache License 2.0", which covers the API description and not clearly the data. The credit and the exception
  rest on the owner's go-ahead, not on a licence.

## Consequences
- CLAUDE.md "Security and data" records the third exception with its scope and credit wording.
- `/events` gets the Coming up strip; the three-card row stays (D-112's fourth-kind trigger answered by layout B).
- The Sources page and the pages that show the data credit LL2. No code from LL2 is vendored, so `THIRD_PARTY_NOTICES.md`
  is unchanged.
- Risk accepted: permission rests on "open to everyone, for free" with no licence. If The Space Devs object, the strip
  and page are switched off and option A's provider pages are the fallback.
- A schedule goes wrong within days: the strip and page carry "as of" and hide when the dataset is too old.

## Revisit when
- The Space Devs publish terms or a licence, change the free tier's rate limit, or ask SatTrack to stop.
- LL2 refuses or fails often: more than 3 runs in 7 days without an update, or the dataset goes stale on the site.
- A launch provider or state publishes a documented machine-readable schedule (then it can replace or check LL2 for its
  launches).
- Option C: cross-checks against providers' own schedules are wanted (owner: `crosscheck=later`).
- NGA's broadcast-warn API is confirmed reachable from GitHub's runners (a hazard-area layer).
- LL2 2.3.0 is marked unsupported (2.4.0 is "Unreleased" today).
- A fifth kind of event arrives on `/events`.

## Related
D-008 (fetch only from the pipeline; never retry a refusal), D-026/D-043/D-047 and D-096 (the existing exceptions),
D-064 (re-entry data model; pipeline-issue email), D-078 (every 6 hours), D-112 and D-115 (Events page and pages),
D-116 (rocket families from GCAT, for naming rockets consistently after launch).
