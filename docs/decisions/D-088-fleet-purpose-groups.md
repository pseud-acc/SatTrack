# D-088 Purpose groups: nine broad purposes from GCAT's mission category, for satellites and for fleets

**Status:** Proposed; the owner decided the groups and the rules around them on 12 Dec 2026 (see "Owner's
decisions"); six choices are open (see "Open choices"); the record as a whole is not yet accepted ·
**Date:** 2026-12-12 · **PRs:** none yet (branch `feature/fleet-purpose-groups`, local, not pushed)
**Component:** pipeline: the macro `helper__classify_purpose_group`, `int__jsr__satellite_status`, a new
`int__xsrc__satellite_grouping_purpose`, `int__xsrc__satellite_constellation_definition`,
`int__xsrc__satellite_system_definition`, the marts `dim__satellite_constellation`, `dim__satellite_system` and
`fct__satellite_master` (new columns), three new tests. No app dataset changes · **Tier:** full (new columns on three
published marts; the Fleets menu of roadmap 3.19 and the scorecards of 7.13 will read them)
**Builds on:** D-047 (constellations and systems, CelesTrak as golden source; not changed), D-053 (rocket bodies and
debris always inactive), D-037 (warnings are emailed). Roadmap 3.20.

## Context
The Fleets menu (roadmap 3.19) lists fleets "grouped by purpose". A fleet here is a constellation or a satellite
system (D-047). The pipeline has no purpose for a fleet. It has, per satellite, GCAT's mission category: "It describes
the general purpose of the satellite. A satellite may have one or two categories" (GCAT psatcat `Category`,
https://planet4589.org/space/gcat/web/cat/pcols.html), as `mission_category_list`. GCAT lists 25 category codes, too
many and too fine for a menu. The seed rows of D-047 carry a hand-written `definition_purpose`, but only for the 11
manual groupings; the CelesTrak ones have none, and a hand-written purpose for every fleet is a list someone must keep
up, which the pipeline rules forbid.

## Owner's decisions (12 Dec 2026)
Quoted as decided; not reopened here.

1. The purpose of a fleet comes from GCAT's mission category of its satellites.
2. Nine higher-level groups ("Happy with the buckets"): Communications (COM), Navigation (NAV), Earth observation
   (IMG, IMG-R, EOSCI), Weather (MET, MET-RO), Science (AST, SCI, BIO, MGRAV, GEOD, PLAN), Technology (TECH, EDU, CAL),
   Defence (SIG, EW, WEAPON, TARG), Human spaceflight (SS), Other.
3. Defined in dbt "with a test warning when new ungrouped fields appear".
4. Communications stays one group: no hand-written split of internet fleets. D-047 is not changed.
5. Hosted systems (payloads carried on other operators' satellites, e.g. SARSAT) get their own "Hosted systems"
   listing and are kept out of the purpose groups.
6. The Fleets menu lists fleets with 10 or more working satellites; counts are working satellites, with an optional
   inactive figure.
7. Pipeline rules: unattended and deterministic, no hand-kept list of fleet names, unknown values degrade gracefully
   (`else 'Other'`).

### What GCAT says each code means
GCAT's own wording, as the pipeline lands it from GCAT's category table on pcols.html
(`gcat_docs.py` → `raw_jsr.gcat_code_labels.gcat_meaning`, "GCAT's text verbatim"). Read from the local warehouse
copy (GCAT files of 27 Nov 2026). The repo's doc blocks do not carry these per-code meanings, and the live page was
not read for this record, so a wording change at GCAT since 27 Nov would not show here.

| Group | Code | GCAT's meaning |
|---|---|---|
| Communications | COM | "Communications" |
| Navigation | NAV | "Navigation, positioning and timing" |
| Earth observation | IMG | "Imaging (optical), except meteorology" |
| | IMG-R | "Imaging (radar)" |
| | EOSCI | "Earth observing science, except imaging" |
| Weather | MET | "Meteorology (imaging)" |
| | MET-RO | "Meteorology (radio occultation)" |
| Science | AST | "Astronomy" |
| | SCI | "Scientific studies, except astronomy and Earth observing" |
| | BIO | "Biology and life sciences" |
| | MGRAV | "Microgravity experiments" |
| | GEOD | "Geodesy" |
| | PLAN | "Deep space related mission" |
| Technology | TECH | "Technology and training" |
| | EDU | "Educational purposes." |
| | CAL | "Calibration (for atmospheric density, space surveillance radars, etc). Usually passive." |
| Defence | SIG | "Signals intelligence" |
| | EW | "Missile early warning, including ballistic missile defence tracking" |
| | WEAPON | "Weapon, including antisatellite experiment and FOBS" |
| | TARG | "Target for missile defense or antisatellite tests" |
| Human spaceflight | SS | "Spaceship, i..e human spaceflight related (including cargo ships)" |
| Other (choice 6) | INF | "Infrastructure (support structures, deployers etc)" |
| | MISC | "Miscellaneous (e.g. burial services)" |
| | RB | "Rocket body (rocket upper stage)" |
| | RV | "Reentry vehicle" |

Every code in the satellite data on that build is on GCAT's list (no undocumented code).

## What the data looks like
Local build of this branch on a copy of the 7 Dec 2026 warehouse (GCAT files of 27 Nov 2026; 32,631 objects in the
GP feed, 16,619 working payloads). Full method under "Evidence".

- Every working payload has a mission category. 16,487 have one; **132 (0.8%) have two**. The pairs: `COM/MET-RO`
  61 (Spire's Lemur satellites, 55 Spire and 6 Deloitte), `NAV/COM` 38 (32 Centispace, 6 QZSS), `COM/TECH` 7, 17
  other pairs with 1 to 3 satellites each. GCAT writes `NAV/COM` 38 times and `COM/NAV` never; `COM/MET-RO` 61
  times and `MET-RO/COM` never.
- **Fleets are almost all single-purpose.** Of 31 groupings (12 constellations, 19 systems), every one that is not a
  hosted system has all its working satellites in one group by first-listed category. The only groupings whose
  satellites name two groups are QZSS (6 working, all `NAV/COM`), and the hosted systems MSAS (the same QZS
  satellites) and SARSAT (hosts are 63 navigation, 17 weather, 3 communications satellites).
- **Hosted systems** on this build: Search & Rescue (SARSAT) 83, EGNOS, WAAS, GAGAN, SDCM, BDSBAS, MSAS 3 each,
  SOUTHPAN 1. No system has both primary and hosted members.

Fleets with 10 or more working satellites (the menu's threshold), as built:

| Fleet | Kind | Working | Inactive | Purpose group | Runner-up | Tie |
|---|---|---|---|---|---|---|
| Starlink | constellation | 11,173 | 13 | Communications | none | no |
| OneWeb | constellation | 651 | 0 | Communications | none | no |
| Kuiper | constellation | 427 | 0 | Communications | none | no |
| Qianfan | constellation | 253 | 22 | Communications | none | no |
| Hulianwang Digui | constellation | 248 | 0 | Communications | none | no |
| PlanetScope | constellation | 117 | 4 | Earth observation | none | no |
| Iridium NEXT | constellation | 80 | 0 | Communications | none | no |
| Beidou | system | 56 | 8 | Navigation | none | no |
| GPS | system | 37 | 42 | Navigation | none | no |
| Globalstar | constellation | 33 | 3 | Communications | none | no |
| Galileo | system | 32 | 1 | Navigation | none | no |
| GLONASS | system | 29 | 113 | Navigation | none | no |
| Orbcomm | constellation | 14 | 0 | Communications | none | no |
| Copernicus Sentinels | system | 11 | 2 | Earth observation | none | no |
| Search & Rescue (SARSAT) | hosted system | 83 | 0 | none (hosted) | n/a | n/a |

So the menu today has three groups with fleets in them: Communications 8, Navigation 4, Earth observation 2, plus
one hosted system. Weather, Science, Technology, Defence, Human spaceflight and Other have no fleet of 10 or more.
(An earlier read-only count gave Navigation 5: it included SARSAT, now listed apart.)

Below the threshold: NavIC 9 (Navigation), TDRSS 8 (Communications), Disaster Monitoring 6 (Earth observation), GOES 6
(Weather), QZSS 6 (Navigation, runner-up Communications), JPSS 3 (Weather), Sentinel-2 3, Sentinel-3 3, Sentinel-1 2
(Earth observation), and the seven small hosted systems.

## Options
The main choice is how a fleet gets one group when its satellites carry more than one. It decides QZSS today and
nothing else; it is a rule for the future.

| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. The first category GCAT lists decides each satellite's group; the fleet takes the group of most working satellites (proposed)** | One rule answers both "two categories" and "which group for the fleet"; each satellite has exactly one group, so counts add up; no tie on this build; QZSS is Navigation | Leans on GCAT's order, which GCAT's page (as quoted in the repo) does not say is meaningful; Spire's 61 `COM/MET-RO` satellites are Communications, not Weather | A single per-satellite field can drive a tracker filter and the lifecycle mart (D-086) with no extra rule |
| B. Every category counts in full; ties broken alphabetically (the preview's rule) | Uses nothing but the codes | QZSS ties 6 to 6 and becomes Communications, which the owner called wrong-looking; a satellite counts in two groups, so group totals exceed the satellite count; alphabetical order is arbitrary | A per-satellite field would have to be a list |
| C. Every category counts; ties go to the group that is rarer across all working satellites | QZSS is Navigation (286 against 14,154); "the more specific purpose wins" | The winner can flip when catalogue totals move, with no change in the fleet; harder to explain | As B |
| D. Every category counts; ties go to a fixed order of the nine groups | Stable | The order is one more hand-set rule; the owner's list order puts Communications first, which gives QZSS to Communications | As B |
| E. A tied fleet gets no group (or a tenth value "Mixed") | Honest | A fleet missing from the menu, or a tenth group, for a case the data can settle | Menu needs a special case |
| F. Use the seed's hand-written `definition_purpose` (QZSS: "Navigation") | Right for QZSS | Hand-written, 11 rows only, CelesTrak fleets have none; against owner's decisions 1 and 7 | None |

Counting rule against each grouping that names two groups (same build):

| Grouping | Working | A: first listed | B: every code, alphabetical | C: every code, rarer wins | D: every code, owner's order |
|---|---|---|---|---|---|
| QZSS | 6 | Navigation (6 to 0) | Communications (6 to 6, tie) | Navigation (tie) | Communications (tie) |
| MSAS (hosted, so no group either way) | 3 | Navigation | Communications (tie) | Navigation (tie) | Communications (tie) |
| SARSAT (hosted, so no group either way) | 83 | Navigation 63, Weather 17, Communications 3 | the same | the same | the same |
| the other 28 | | one group | the same group | the same | the same |

## Decision (proposed)
Decided parts are built as decided. The parts marked **proposed** are the recommended options of the open choices
below, built so the owner can see them work; each is one small change to undo.

**The rule, one place.** The macro `helper__classify_purpose_group(code, unnamed)` holds the owner's nine groups as an
explicit `case`, one line per group, ending `else 'Other'`. (A mapping table was the earlier plan. The bouncer's
lineage rules make a one-use mapping model a violation, LIN-07, and `fct__satellite_master` is already at its limit
of six parents, LIN-06; a macro used by the status model and by the warning test avoids both and keeps one copy of
the rule.)

**Per satellite** (**proposed**, choice 3). `purpose_group` on `int__jsr__satellite_status` and
`fct__satellite_master`: the group of the first category GCAT lists (**proposed**, choices 1 and 5). NULL when the
object has no mission category. Rocket stages and debris take their parent payload's, as `mission_category_list`
already does.

**Per fleet.** A new `int__xsrc__satellite_grouping_purpose` (one row per constellation or system with members)
feeds the two definition models and so `dim__satellite_constellation` and `dim__satellite_system`:

| Column | On | Meaning |
|---|---|---|
| `active_satellite_count`, `inactive_satellite_count` | both dims | Members that are working, and not, by the status the master shows (GCAT's Active; rocket bodies and debris always Inactive, D-053). They add up to `satellite_count` |
| `flag_hosted_system` | `dim__satellite_system` | 1 when no member has the system as its primary system |
| `majority_purpose_group`, `majority_purpose_group_satellite_count` | both dims | The group most working satellites are in, and how many. NULL for a hosted system, and when no working satellite has a category |
| `runner_up_purpose_group` | both dims | The next group, counting any category the working satellites list; NULL when they name one group only |
| `flag_purpose_group_tied` | both dims | 1 when the first two groups have equal counts and the tie-break chose |

**Tie-break** (**proposed**, choice 1): most working satellites by first-listed category; on equal counts, the group
more working satellites name in any category; then the group's name, so the result never depends on row order. A tie
sets `flag_purpose_group_tied`.

**Hosted systems** (decided, 5). The pipeline's definition is per membership: `flag_primary_system = 0` on
`fct__satellite_system`, set for CelesTrak's `sarsat` group, the SBAS systems named in its `sbas` group, and seed rows
with `flag_hosted_system = 1` (D-047). A system is hosted when none of its memberships is primary. That is the same
set as the preview's rule ("in `satellite_system_names` but no object's `primary_satellite_system_name`"), stated on
the pipeline's own flag. Hosted systems keep their counts and get no purpose group.

**Threshold** (decided, 6). Not stored: the menu filters `active_satellite_count >= 10`, so changing 10 needs no
pipeline run.

**Tests.**
- Warning, never a failure (decided, 3): `assert__int__jsr__satellite_status__mission_categories_in_purpose_group`
  lists any code the macro names in no group, from two places: codes satellites carry, and codes on GCAT's own list
  (so a code is seen when GCAT documents it, before a satellite uses it). It is emailed like the other warnings (D-037).
- Failures: the nine names are the only values of `purpose_group` and `majority_purpose_group`; a hosted system has no
  group; each dim's working and inactive counts equal the master's
  (`assert__dim__satellite_constellation__active_count_matches_master`, and the same for systems), because the
  grouping model has to repeat the master's status rule.
- A unit test of the majority rule: a plain majority, a `NAV/COM` fleet, a tie settled by any-category counts, a
  tie settled by name, a hosted system, debris GCAT calls active, an unknown code.

**Not changed:** D-047's rules, names and seed; the app datasets; the app.

## Open choices (for the owner)

### 1. The tie-break rule
When a fleet's working satellites split evenly between two groups, which group does the fleet get? Options A to E
above. Today it only matters for QZSS (6 working satellites, each `NAV/COM`: GCAT "Navigation, positioning and
timing" then "Communications"), which is below the menu's threshold of 10.
**Recommended: A.** Count each satellite once, under the first category GCAT lists; if two groups are still level,
prefer the one more satellites name in any category, then the name. QZSS is Navigation with no tie at all.
Not verified: that GCAT means the first category to be the main one. The pattern in the data fits (`NAV/COM` 38 times,
never `COM/NAV`), but GCAT's page was not read for this.

### 2. Where the fleet's group lives, and its name
Options: (a) columns on `dim__satellite_constellation` and `dim__satellite_system` (built); (b) a new mart with one
row per fleet of either kind. Names: `majority_purpose_group` (built), `purpose_group`, or `fleet_purpose_group`.
**Recommended: (a), named `majority_purpose_group`.** The two dims already are the list of fleets, and the planned
groupings dataset (3.14b) reads them. The name differs from the satellite's `purpose_group` on purpose: the bouncer
requires one definition per column name (DOC-05), and "the group most of the fleet's working satellites are in" is not
the same thing as "this satellite's group". "Fleet" is not a word the pipeline uses yet.

### 3. Is the group also shown per satellite?
Options: (a) yes, `purpose_group` on `fct__satellite_master` (built); (b) keep it inside the pipeline only; (c) a
list per satellite (`purpose_groups`), so a `COM/MET-RO` satellite is in both Communications and Weather.
**Recommended: (a).** The fleet rule needs it anyway; on the master it is one column, and it lets a later tracker
filter or the lifecycle mart (D-086) cut by purpose without a second rule. Its cost: 132 working satellites with two
categories show only the first, so Weather is 157 working satellites by this field against 220 that list a weather
code (Spire's 61 and two others). (c) would fix that and can be added later without changing (a).

### 4. A contract change to an app dataset now, or marts only?
Options: (a) marts only for now (built): three marts gain columns, the app exports name their columns one by one, so
no dataset or CSV changes; (b) add the columns to `objects` or the planned groupings dataset in this change.
**Recommended: (a).** Nothing in the app reads purpose groups until the Fleets menu (3.19) is built; the dataset change
belongs with the first reader (3.14b or 3.19), with its own schema bump, when the menu's needs are known.

### 5. A satellite with two categories
GCAT: "A satellite may have one or two categories." 132 working payloads have two. Options: (a) the first listed
decides (built; the same rule as choice 1's A); (b) the satellite counts in both groups; (c) half in each.
**Recommended: (a)**, for the reasons under choice 1, with the same caveat about GCAT's order. If the owner prefers
(b), choice 1 needs option C or D for QZSS, and choice 3 becomes a list.

### 6. GCAT's four other codes: named as Other, or left to warn?
GCAT's list has four codes outside the owner's eight named groups: INF ("Infrastructure (support structures, deployers
etc)"), MISC ("Miscellaneous (e.g. burial services)"), RB ("Rocket body (rocket upper stage)"), RV ("Reentry vehicle").
One object in the GP feed carries one (MISC); 24 catalogued objects, none in the feed, carry RV. Options: (a) name
them in the rule as Other (built), so the warning fires only for a code that is new; (b) leave them unnamed, so they
fall to Other by default and the warning lists them on every run.
**Recommended: (a).** A warning that always fires hides the one that matters.

## Evidence
All on this machine, 12 Dec 2026; nothing was fetched from Space-Track, CelesTrak, GCAT or AWS.

- **Warehouse.** A copy of `sattrack-data/size-trial-build/sattrack_build.duckdb` (built 7 Dec 2026; GCAT files
  updated 27 Nov 2026; 32,631 GP objects). It predates the `gcat_phase_status` table, so 1 source test errored and 15
  re-entry nodes were skipped in the local build; none is touched by this change.
- **Build.** `dbt build --selector enrichment --indirect-selection buildable` on the copy: 404 passed, 1 warning
  (`fk__dim__org__org_parent_code`, existing), 1 error (the missing table above), 15 skipped. Every new or changed
  model built and every new test passed, including the unit test and the two count checks against the master.
- **The warning fires.** The compiled test, with MISC, RB and RV taken out of the rule's Other line, returned MISC,
  RB and RV (from GCAT's list) and MISC and RV (from the data). With the rule as built it returns nothing.
- **Measurements** (read-only SQL on the same copy, before and after the build): category pairs, the fleet table,
  the option table, hosted systems, counts by group. Working satellites by `purpose_group`: Communications 14,112,
  Earth observation 1,077, Technology 556, Navigation 286, Defence 272, Weather 157, Science 141, Human spaceflight 18.
  7,508 objects (all inactive: debris, rocket bodies, unmatched) have no group.
- **Checks.** `dbt parse` clean; dbt-bouncer 3,574 checks passed, 0 warnings, 0 errors;
  `build_docs_registry.py --check` ok (439 column blocks); pytest: `ingestion/tests` 247 passed, `bouncer/tests` 126
  passed, `infra/state/tests` 33 passed.
- **Not verified.** GCAT's live page (code meanings are the landed copy of 27 Nov 2026; whether the order of two
  categories carries meaning). A build on today's warehouse. Anything in the app.

## Consequences
- Three marts gain columns (contract changes): `fct__satellite_master` +1, `dim__satellite_constellation` +6,
  `dim__satellite_system` +7. Consumers that name their columns are unaffected.
- A new GCAT code never fails a build: its satellites are Other and a warning is emailed. The fix is one line in the
  macro. The group names are checked by error-level tests, so a renamed group must be renamed in the YAML lists too.
- `int__xsrc__satellite_grouping_purpose` repeats the master's working rule (D-053); two error-level tests fail the
  enrichment unit, keeping the last good marts, if the two ever disagree.
- Six of the nine groups have no fleet of 10 or more today, so the menu shows three groups and the hosted listing
  unless it also shows smaller fleets or empty groups: a design point for 3.19, not for the pipeline.
- Hosted systems have counts but no group; the menu lists them by `flag_hosted_system`.
- A fleet with no working satellite has no group. None exists today.
- The seed's `definition_purpose` (D-047) stays as descriptive text; it plays no part in the groups.

## Revisit when
- The warning test fires: GCAT has added a code. Put it in a group.
- `flag_purpose_group_tied` is 1 for any fleet, or a fleet's `runner_up_purpose_group` holds more than a third of
  its working satellites: the first real mixed fleet; check the rule gives the group a person would.
- GCAT's documentation is read and says the order of two categories carries no meaning (or the opposite): settle
  choices 1 and 5 on that.
- A fleet with no working satellites needs a group (7.13's scorecards for retired fleets).
- The Fleets menu (3.19) or the groupings dataset (3.14b) is built: decide the app contract (choice 4), and whether
  to split Communications after all (decision 4 would need reopening by the owner).
- D-086's lifecycle mart is built: it reads `int__jsr__satellite_status`, so it can carry `purpose_group`.

## Related
D-047 (constellations and systems), D-026 and D-043 (CelesTrak groups, station flag), D-053 (always-inactive types),
D-061 (operator groups), D-086 (lifecycle mart), D-037 (warning emails). Roadmap 3.20, 3.19, 3.14b, 7.13.
