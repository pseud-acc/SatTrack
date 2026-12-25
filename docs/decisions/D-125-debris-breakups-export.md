# D-125 Debris grouped by break-up, named from GCAT's Parent field: the debris_breakups export

**Status:** Accepted (owner, 24 Dec 2026: "yes, add the named break-ups in this PR") · **Date:** 2026-12-25 ·
**PRs:** the Space junk page PR (branch merged from `feature/debris-breakups-export`)
**Component:** a new mart `pipeline/transform/models/marts/satellite/fct__satellite_parent.sql` (GCAT `Parent` per
object with the parent's satcat name), `pipeline/transform/analyses/app_export/app__debris_breakups.sql`,
`pipeline/scripts/export_app_csvs.py` (`DATASETS`), `app/contracts/debris_breakups.schema.json`, `docs/app-data-contract.md` · **Tier:** light (one new optional dataset,
one small new mart; additive, reversible by dropping both)
· Amended 25 Dec 2026 (owner, on review of the PR): Full history (`satellite_lifecycle`) carries `parent_jcat` and
`parent_gcat_name` too (additive, schema 1 kept). The parent rule moved to the intermediate
`int__jsr__satellite_parent_name`, which both `fct__satellite_parent` and `fct__satellite_lifecycle` read (option G's
columns, without a second copy of the rule); the 50-piece threshold and GCAT's spellings stay.

## Context
The Space junk page's numbered break-up notes ("2007 · Feng Yun 1C: 3,572 pieces, 2,126 still in orbit") need the
debris counted by the event that made it and a name for that event. The pipeline rules (CLAUDE.md) forbid hand-kept
lists and names from general knowledge, so the grouping and the name must both come from GCAT by rule. The lifecycle
mart already had what the grouping needs (international designator, launch and separation dates, type, whether in
Earth orbit now), but not GCAT's `Parent` field, which GCAT defines as "the 'parent object' which the object is
attached to at the start of the phase" (cols.html). Staging and `int__jsr__satellite_parent_payload` already parse it
(`parent_jcat`); it stopped short of the mart, and the export may read marts only.

## Decision
- **Carry the parent through in its own mart.** `fct__satellite_parent` (public, contract), one row per GCAT object
  of `int__jsr__satellite_parent_payload`: `parent_ref` (GCAT `Parent` as written), `parent_jcat` (its leading JCAT
  ID) and `parent_gcat_name` (that object's GCAT satcat `Name`, from `int__jsr__satellite_catalogue`). The satcat name,
  not the current catalogue's, because GCAT renames a parent after a break-up: currentcat calls S25730 "FY-1C main
  debris", satcat "Feng Yun 1C". A separate mart rather than two more columns on `fct__satellite_lifecycle`, because
  Full history (`satellite_lifecycle`) publishes every column of that mart (its export test enforces it): adding them
  there would change a visitor-facing download, its contract, the committed sample and the data dictionary, which is
  the owner's call (see Revisit). dbt tests: key unique and not null, row count equal to the intermediate, accepted
  types, and a warning if any standard-catalogue debris object loses its Parent.
- **Debris only.** GCAT type D. Components (C) are left out: GCAT gives that type to parts released on purpose, and
  the large component groups are the West Ford needles (1963-014, 145), Salyut 7 (1982-033) and Mir (1986-017)
  releases, which are not break-ups.
- **The group** is (launch, separation year): the launch part of the international designator (`1999-025` from
  `1999-025ABC`; for the pre-1963 Greek-letter form the designator less its trailing piece number, `1961 OMI`), and
  the later of launch and GCAT separation date (`SDate`), the entry rule `history_yearly` already uses.
- **Threshold:** groups of at least 50 catalogued pieces (87 groups on the 27 Nov 2026 GCAT files).
- **The name:** the group's most common `parent_jcat` (ties to the lower ID), named by its `parent_gcat_name`; when
  no piece has a parent, or the parent is in no GCAT catalogue, the launch's COSPAR id. `parent_owner_state` is the
  parent's owner State at launch, or the pieces' most common one for a parent outside the standard catalogue.
- **Published** as optional dataset `debris_breakups`, schema 1, key `["launch_cospar_id", "separation_year"]`,
  floor 20 records, GCAT's citation only (no CelesTrak or Space-Track field), no caution, no dated copies (D-122's
  list is unchanged).

## Options considered
| Option | Fits the rules | Name quality | Cost |
|---|---|---|---|
| **A. Parent field, satcat name (chosen)** | Yes: GCAT fields, deterministic | "Feng Yun 1C", "Kosmos-1408", "CZ-6A Y2 Stage 2" | One small mart |
| B. Parent field, current name (`gcat_name` of the parent in the mart) | Yes | "FY-1C main debris", "Iridium 33 main debris": the debris descriptor, not the object | None beyond the parent link |
| C. Name of the launch's first payload (`cospar_id` `A` piece) | Yes | Wrong whenever the broken object is not piece A: every stage break-up (CZ-6A Y2, Pegasus F05) and any payload of a multi-payload launch | No new columns |
| D. Strip "main debris" from the current name | Text rule on GCAT's wording | Fragile: GCAT also writes "main deb" | None |
| E. Hand-kept list of famous break-ups | No (forbidden) | Best | A human, forever |
| G. A and B's columns on `fct__satellite_lifecycle` instead of a new mart | Yes | As A | Changes Full history (download, contract, sample, data dictionary): the owner's call |
| F. Group by parent instead of launch + year | Yes | Same names | Splits secondary fragments (debris whose parent is a debris piece) away from their event |

Components in (count C with D): rejected, as above; it would add intentional releases as "break-ups" (West Ford).

## Evidence
27 Nov 2026 GCAT files (local warehouse built with this branch's models), checked against the owner's figures from the
22 Dec 2026 lifecycle file (plain Python, `cospar_id[:8]` and separation year):

| Group | Parent (GCAT) | Pieces | Still up (27 Nov / 22 Dec) | Owner's figure |
|---|---|---|---|---|
| 1999-025, 2007 | S25730 Feng Yun 1C | 3,572 | 2,117 / 2,126 | 3,572 / 2,126 |
| 1982-092, 2021 | S13552 Kosmos-1408 | 1,805 | 3 | 1,805 |
| 1993-036, 2009 | S22675 Kosmos-2251 | 1,722 | 602 | 1,722 |
| 2022-151, 2022 | S54236 CZ-6A Y2 Stage 2 | 800 | 611 | 800 |
| 1994-029, 1996 | S23106 Pegasus F05 Stage 4 | 754 | 56 | 754 |
| 2024-140, 2024 | S60397 CZ-6A Y21 Stage 2 | 705 | 573 | 705 |
| 1997-051, 2009 | S24946 Iridium 33 | 680 | 125 | 680 |

Piece counts match exactly; the in-orbit difference for Feng Yun 1C is the GCAT file date (27 Nov against 22 Dec; the
22 Dec file gives 2,126). Every one of the 28,031 standard-catalogue debris objects has a GCAT Parent; 129 point to an
object in no GCAT catalogue. 44 debris pieces carry a designator whose launch differs from GCAT's own launch tag
(single strays, e.g. ISS-released objects with `1998-067` designators); the dataset follows the designator, as the
notes quote it.

## Trade-offs
- Two break-ups of one launch in the same year share a record named after the commoner parent.
- A smaller event (under 50 catalogued pieces) is not published; the page cannot name it.
- The name is GCAT's spelling ("Feng Yun 1C", "Kosmos-1408"), not the press's ("Fengyun-1C", "Cosmos 1408").
- GCAT's satcat name is usually the object's own, but not always: S01822 is "Transtage 4 main debris" there too, so
  that note reads as GCAT wrote it.
- One more public mart (`fct__satellite_parent`, about 71,500 rows) to keep; the export joins it to the lifecycle
  mart by jcat.

## Revisit when
- GCAT changes how it fills `Parent` for debris, or its satcat names stop matching the object (the export's parity
  test and the evidence table above would show it).
- The page needs events under 50 pieces, or two same-year events of one launch apart.
- Full history (`satellite_lifecycle`) should carry `parent_jcat` / `parent_gcat_name` (an additive change to its
  contract; the owner decides): then fold `fct__satellite_parent` into `fct__satellite_lifecycle`.
