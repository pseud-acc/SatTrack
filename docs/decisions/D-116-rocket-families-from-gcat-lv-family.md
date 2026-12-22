# D-116 Rocket families: a brand that starts with its GCAT launch-vehicle family takes the family

**Status:** Accepted · **Date:** 2026-12-22 · **PRs:** feature/rocket-families (number in the PR)
**Component:** `launch_vehicle_brand` (macros `helper__derive_lv_brand`, `helper__derive_lv_family_brand`;
`int__jsr__launch_vehicles` → `int__jsr__launch_events` → `fct__launch_event`, `fct__satellite_master`,
`dim__launch_vehicle`), so every app file with the field: `history_yearly` (`launch_vehicle_brand` breakdown),
`objects`, `satcat_tle.csv` (`LaunchVehicleClass`), and the Launch vehicle filter. **Tier:** light (contained: one rule
in two models, no schema or header change, revert by dropping the family step).

Changes the brand rule decided on 2026-10-25 (dbt migration plan, no D-number then): its name step is kept unchanged
and a family step is added after it.

## Context

The Launches history counts each orbital launch under `launch_vehicle_brand`, described in the app as the rocket's name
with variants and upper stages dropped. The 2026-10-25 rule works on GCAT's vehicle name alone: it drops the upper
stage after `/` and trailing variant words. GCAT writes most Thor and Atlas upper stages after a space ("Thor Agena B",
"Atlas Centaur"), so those vehicles stayed as 9 Thor brands and 11 Atlas brands. Merged, Thor is the leading rocket of
the 1960s (264 orbital launches), which the chart hid; the owner's "life of each leading rocket" view needs real
families.

What GCAT publishes (checked 22 Dec 2026):

- LV list, https://planet4589.org/space/gcat/web/lvs/lv/index.html: `LV_Family` "Launch vehicle family - base stage."
  `GenericName` is not described on the page (the repo's docs already mark it unsourced).
- Families page, https://planet4589.org/space/gcat/web/lvs/family/index.html: "I have grouped stages into 'families' of
  related designs, and launch vehicles into families based on their first stage type. For instance, I consider the Thor
  Agena, Thor Able, and Delta II to be members of the same family, while Atlas Agena, Atlas Able, and Atlas Centaur are
  a second family. [...] The rule I've adopted for defining a new family is a change in the tankage diameter."
- LV Stages table (`tables/lvs.tsv`): stage names are technical ("AJ10-104" for the Ablestar stage, "Centaur D-1A"),
  so it can't be used to strip upper-stage words from names.

Constraints: rules from source data, no hand-maintained lists (CLAUDE.md "Pipeline design"); app CSV/JSON headers and
the breakdown name stay fixed.

## Options

Measured on GCAT lv.tsv and launchlog.tsv of 22 Dec 2026 (data update 21 Dec): 7,235 orbital launches (`Launch_Code`
starting `O`), one per `Launch_Tag`, the vehicle's `LV_Family` from the LV list row the model prefers (no variant
first). Top six per decade.

| Option | Groups | 1960s | 1970s | 2010s | 2020s | For | Against |
|---|---|---|---|---|---|---|---|
| **A** name rule only (2026-10-25) | 138 | Kosmos 119, Voskhod 113, Vostok 78, Thor Delta 68, Thor SLV-2A Agena 63, Thor Agena 60 | Kosmos 270, Soyuz 205, Voskhod 186, Molniya 85, Titan 72, Delta 60 | Chang Zheng 197, Soyuz 163, Falcon 76, Proton 71, Ariane 56, Atlas 53 | Falcon 636, Chang Zheng 360, Soyuz 115, Electron 82, Kuaizhou 31, Gushenxing 26 | no change | Thor and Atlas split into 20 brands; the 1960s leader is hidden |
| **B** GCAT `LV_Family` as is | 91 | Thor 264, R-7 248, Atlas 112, R-12 89, Scout 53, Titan 52 | R-7 531, R-14 195, Thor 110, R-12 75, Titan 72, Atlas 49 | DF5 186, R-7 158, Falcon9 76, Proton 71, Ariane5 56, Atlas5 53 | Falcon9 636, DF5 324, R-7 108, Electron 83, DF-21 54, ZK-1 34 | documented field, no rule | merges publicly distinct rockets (R-7: Soyuz, Voskhod, Vostok, Molniya, Sputnik, Polyot; Thor: Delta, N-1, N-2, H-1; PSLV+GSLV; Zenit+Antares; Chang Zheng+Feng Bao); splits others (Chang Zheng over 6 families, Falcon1/Falcon9, Atlas/Atlas5, Delta/Delta4); code labels ("Falcon9", "DF5") |
| **C** GCAT `GenericName` | 140 | Thor Agena 162, Voskhod 113, Atlas Agena 83, Vostok 78, Delta 68, Scout 52 | Soyuz 205, Kosmos-3M 195, Voskhod 186, Molniya 85, Kosmos-1 75, Delta 74 | Soyuz 163, CZ-3 74, Falcon 9 74, Proton 71, Ariane 5/6 56, Atlas V 53 | Falcon 9 628, Soyuz 115, Electron 83, CZ-2D 65, CZ-4 57, CZ-3 55 | groups some variants | undocumented; 61 launches have none; never forms Thor or Atlas; splits Chang Zheng into CZ-2D, CZ-3, ... |
| **D** A, then `LV_Family` when the brand starts with it (**chosen**) | 113 | Thor 264, Kosmos 119, Voskhod 113, Atlas 112, Vostok 78, Scout 52 | as A | as A | as A | documented field, no list; merges only names that carry their family's name; Soyuz, Vostok, Voskhod, Molniya, Chang Zheng, Falcon, Delta unchanged | Thor Delta counts as Thor (GCAT's undocumented `GenericName` calls it Delta); missile-style labels for R-36O (R-36) |

Option D's other decades: 1950s Thor 13, Vanguard 11, Jupiter 6, NOTS 6, Juno 4, Sputnik 4; 1980s and 1990s as A except
Atlas 42 and 62. Thor by decade: 13, 264, 45, 1 (1950s to 1980s). Full per-decade tables for all four options were
produced from the same data during the investigation.

## Decision

Owner, 22 Dec 2026: "yes build rule D with Thor Delta as Thor".

`launch_vehicle_brand` = the name brand from `helper__derive_lv_brand` (unchanged), then
`helper__derive_lv_family_brand`: when the vehicle's own GCAT `LV_Family` is not NULL and the name brand starts with it
(DuckDB `starts_with`, case-sensitive, a plain prefix with no word boundary), the brand is the family value; otherwise
the name brand is kept. It is applied once, in `int__jsr__launch_vehicles` (one row per name, the no-variant row's
family); `int__jsr__launch_events` takes the brand from there by vehicle name and falls back to the name brand for a
launch-log name the LV list lacks.

**Boundary.** A plain prefix, not a whole word: of the 231 GCAT vehicle names whose brand changes, every match without a
space or hyphen after the family name is a lettered variant of the family's base vehicle (Thorad = Thor, R-36O = R-36,
R-11M = R-11, UR-100M = UR-100, Topol' = Topol). For orbital launches this adds Thorad SLV-2G/2H Agena (43 launches) to
Thor and R-36O 8K69/8K69M (18) to R-36; a whole-word match would leave them apart and Thor at 236 in the 1960s instead
of the 264 the owner was shown. Case-insensitive matching changes nothing in today's data (MERA/Mera and SyLEx/Sylex
already equal their family case-insensitively and aren't orbital).

**Every orbital brand that changes** (launches, all years): Thor ← Thor Delta 82, Thor Agena 68, Thor SLV-2A Agena 63,
Thorad SLV-2G Agena 30, Thor Burner 24, Thor Ablestar 19, Thorad SLV-2H Agena 13, Thor SLV-2 Agena 11, Thor Able 6;
Atlas ← Atlas SLV-3 Agena 43, Atlas Agena 37, Atlas SLV-3D Centaur 28, Atlas SLV-3A Agena 12, Atlas SLV-3C Centaur 10,
Atlas G Centaur 7, Atlas Centaur 5, Atlas Able 3, Atlas Burner 2, Atlas E Altair 1; Mu ← Mu-3S-II 5, Mu-3C 4, Mu-4S 4,
Mu-3S 4, Mu-3H 3; R-36 ← R-36O 8K69 16, R-36O 8K69M 2; N-1 ← N-1 11A52 4; Vulcan ← Vulcan Centaur 3; Astra ← Astra
Rocket 7. Unchanged by the rule: Delta (family Thor), Soyuz, Vostok, Voskhod, Molniya (R-7), Chang Zheng (DF5 and
others), Falcon (Falcon9), Tsiklon and Dnepr (R-36), Kosmos, Proton, Ariane, Atlas V (already Atlas).

## Evidence

- Investigation 22 Dec 2026 on GCAT's public lv.tsv, launchlog.tsv and orgs.tsv (data update 21 Dec), the brand macro
  run unchanged in DuckDB; counts above.
- Local dbt build of `+int__jsr__launch_events +int__jsr__launch_vehicles` on those files landed with
  `raw_writer.land_delimited` (no Space-Track, no pipeline run): all tests on the two models pass, including the new
  ones; the built brands give the counts in the table (Thor 264 in the 1960s, 113 groups).
- Tests: singular `assert__launch_vehicle_brand_macros__gcat_examples` (21 real GCAT name/family pairs),
  `assert__int__jsr__launch_vehicles__brand_family_step_applied`, `assert__int__jsr__launch_events__brand_matches_launch_vehicle`;
  unit test `ut__int__jsr__launch_events__brand_from_the_launch_vehicle_list`; pipeline test
  `pipeline/ingestion/tests/test_launch_vehicle_brand.py` (models rendered from the committed files).

## Consequences

- The Launch vehicle filter (field allowlisted by D-033; values come from the data) offers 113 rockets instead of 138
  after the next pipeline run: "Thor Agena", "Atlas Centaur" and the other merged names leave the list and their objects
  appear under Thor, Atlas, Mu, R-36, N-1, Vulcan and Astra. A selection of a removed value kept in a visitor's browser
  matches nothing until changed. No field, header or breakdown name changes.
- `dim__launch_vehicle` (1,640 GCAT vehicle names, sounding rockets included) gets the same rule: 231 names change brand
  (e.g. Nike Cajun → Nike, Terrier Orion → Terrier).
- `tests/app_data` brand values (`objects`, `history_yearly`, `satcat_tle.csv`) were relabelled with the same rule so the
  sample matches what the pipeline now publishes.
- A new GCAT family named after its base vehicle merges its variants automatically; a variant named differently from
  its family (Delta, Soyuz) keeps its own name.

## Revisit when

- GCAT documents `GenericName`, or adds a published rocket/brand field: compare it with this rule.
- GCAT renames a family so it no longer starts the vehicle names (e.g. "Thor" becomes "Thor-DM"): the step stops
  merging; `assert__launch_vehicle_brand_macros__gcat_examples` fails if the examples change meaning.
- A prefix match merges vehicles the public knows as different rockets (check the brand list after GCAT adds families).
- The owner wants Thor Delta under Delta (the only owner choice inside the rule).

## Related

D-033 (filter allowlist), D-109 (Explore Over time; the "By rocket" lifelines view follows in its own PR),
`pipeline/docs/column_definitions/sattrack__derived.md` row 17.
