# D-061 A grouped operator name, from GCAT's own organisation codes plus a small seed

**Status:** Accepted (owner, 29 Nov 2026: "1 for operators seems best") · **Date:** 2026-11-29 · **PRs:** this PR
(`feature/operator-group-name`)
**Component:** seed `manual_operator_group`, dbt `int__xsrc__org_operator_group`,
`int__jsr__org_satellite_org_lists`, `fct__satellite_master.operator_group_name`, the `object_detail` dataset
(schema 2) · **Tier:** contained (one additive field; a data contract version)
**Builds on:** D-047 (source first, an ad-hoc seed only for what the source lacks), D-054 (object_detail), D-059.

## Context
GCAT names an organisation once per phase and per site: Starlink's owner is "SpaceX/Seattle", OneWeb's satellites sit
under "One Web", "One Web (NAA)" and "Eut. One Web". `operator_name` carries those names as they are. D-059's
Operators view needs one name per operator; its first build joined names with a hand-written rule inside the app
(strip what follows "/" or sits in brackets, plus a first-word list). The owner asked for the grouping to be present
in the pipeline instead (29 Nov 2026): a manual seed "or something similar".

GCAT's orgs table already groups phases. Its documentation (https://planet4589.org/space/gcat/web/orgs/index.html):
`UCode` is the "unified Org Code for all phases for this organization"; "each code is paired with a UCode, so that
all the codes with a common UCode can be identified"; the UCode is "usually, but not necessarily, the Org Code of the
first phase".

## Measurements (working satellites, 28 Nov 2026 warehouse)
| Operator | The app's interim rule | GCAT UCode alone |
|---|---|---|
| OneWeb | 652 | 652 (three phases joined) |
| PLA | 179 | 179 |
| Planet | 129 | 129 |
| VVKO | 81 | 92 (GCAT also joins KVR) |
| SpaceX | 11,176 | 11,175: GCAT keeps SpaceX/Seattle (SPXS) apart from SpaceX (SPX), with no parent link |
| US Air Force | 74, US Space Force apart | 67: one organisation through its USAF and USSF phases |

805 organisation codes operate a working satellite; 122 of them have a UCode different from their own code.
The UCode names a group after its first phase (Planet's is Cosmogia, ESA's is ESRO, JAXA's is NASDA), so the UCode's
own name cannot be the label.

## Options
| Option | For | Against |
|---|---|---|
| **1. GCAT's UCode, a small seed for the gaps** | The source does the grouping; new phases join on their own; the seed is three rows; same shape as D-047 | A few groups differ from the first build (below); the seed needs a look when a major operator changes shape |
| 2. Seed only | Exactly the groups chosen by hand | Every join hand-kept; new variants stay apart until someone adds them; against the unattended rule's spirit |
| 3. UCode only | No seed at all | SpaceX stays split from its Seattle site; OneWeb is labelled "Eut. One Web" |

## Decision
Option 1.

- **Group:** an organisation's GCAT `UCode`, unless the seed moves that UCode into another group.
- **Name:** the seed's name for the group if it gives one; else GCAT's name for the group's **current phase**: a phase
  still in operation first, then the latest start date, then the Org Code (phases GCAT leaves unnamed are passed
  over). So Planet, ESA, JAXA and CNSA take their present names without a seed row.
- **Seed** (`pipeline/transform/seeds/manual_operator_group.csv`), three rows, each with a plain note of what GCAT
  lists and what SatTrack does instead: SpaceX/Seattle and SpaceX/McGregor into SpaceX; OneWeb's name.
- **Field:** `operator_group_name` on `fct__satellite_master` and in `object_detail`, for the same organisation
  `operator_name` names (the first in GCAT's `Owner`). It falls back to `operator_name` when GCAT's orgs table lacks
  the code, and is null when there is no owner. `operator_name` is unchanged.
- **Contract:** `object_detail` moves to schema 2 (a new required field). No reader checks the schema number today,
  and the live app ignores a field it does not know, so the pipeline can publish it before the app uses it.

## What changes against the first build's rule
- **Phases take the current name.** An object launched under an earlier phase is grouped under what the organisation
  is called now: Comsat's satellites under Intelsat's general entity, GUKOS's under "VVKO VKS", ESRO's under ESA. That
  is GCAT's lineage, and right for "who operates this today"; `operator_name` still gives the name at the time.
- **USAF and USSF** units GCAT treats as one organisation's phases are one group, named "USSF SSC".
- **NASA centres, ICEYE US, O3b and SES** and similar stay separate: they are different organisations with a parent
  link in GCAT, not phases. Rolling up to parents is a different question (OneWeb's parent is Eutelsat).
- Names are GCAT's short names ("USSF SSC", "PLA ASF", "Intelsat SA (US)"), not cleaned.

## Evidence
- dbt unit test `ut__int__xsrc__org_operator_group__ucode_seed_and_current_phase` (rows from GCAT's orgs table).
- `dbt build` of `int__jsr__org_satellite_org_lists` and all its parents on a scratch database loaded from GCAT's nine
  public files of 29 Nov, the way the ingest lands them: 4,147 organisation codes into 3,136 groups, 7 codes named by
  the seed; 71,519 objects, every one with a grouped name, 36,745 of them different from `operator_name`. SpaceX and
  SpaceX/Seattle give "SpaceX"; the three One Web names give "OneWeb"; Cosmogia, Planet Labs and Planet give
  "Planet"; ESRO and ESA give "ESA". The models' own tests pass. The first run caught one organisation GCAT leaves
  unnamed; the model now passes over unnamed phases and falls back to the Org Code.
- Seed tests: unique UCode, the group is a real GCAT Org Code, one name per group.
- `pipeline/ingestion/tests` (the export with the new field, schema 2): 150 pass. dbt parse and dbt-bouncer pass.
- **Not run locally:** `fct__satellite_master` and the export against a real warehouse (they need Space-Track raw
  data). The mart only passes the column through; the next scheduled run is the full check.
- The committed `tests/app_data/object_detail` sample carries the field, filled by the model's own output.

## Consequences
- The app's Operators view (D-059) reads `operator_group_name` and drops its hand-written rule, in the app PR.
- A new major operator split across GCAT codes that are not phases needs a seed row to show as one; until then its
  parts appear separately (nothing breaks).
- If GCAT renames a seeded UCode, the seed row stops matching (a relationship test fails on the group code; a stale
  `org_ucode` row is simply unused).

## Revisit when
- An operator in the Explore view's top twelve is visibly split or oddly named.
- The owner wants parent roll-ups (NASA centres under NASA, O3b under SES): a separate field, from GCAT's `Parent`.
- GCAT changes how UCode works, or adds a current-name field.

## Related
D-047, D-054, D-059; roadmap 3.14b.
