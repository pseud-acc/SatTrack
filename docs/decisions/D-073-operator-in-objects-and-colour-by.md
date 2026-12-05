# D-073 The operator in the globe's data file, and "Colour by" operator and system

**Status:** Accepted (owner, 5 Dec 2026) · **Date:** 2026-12-05 · **PRs:** this PR (`feature/colour-by-operator`)
**Component:** the objects dataset (`pipeline/transform/analyses/app_export/app__objects.sql`,
`pipeline/scripts/export_app_csvs.py`, `app/contracts/objects.schema.json`), the Colour tab
(`app/layouts/components/filters/colour_by.py`), the viewer (`static/viewer/viewer.js`, `worker.js`), the List View
download (`app/core/list_download.py`) · **Tier:** contained (one field added to a versioned file; one more choice)
**Amends:** D-072 (a sixth Colour by choice). **Builds on:** D-061 (`operator_group_name`).

## Context
D-072 shipped Colour by status, type, orbit, owner country and constellation. Colouring by the organisation that runs
each object (SpaceX, OneWeb, China SatNet) was left out because `operator_group_name` (D-061) was only in
`object_detail`, the large file the globe never loads. The owner, 5 Dec 2026: "Start work on the next PR now
(operator name) - so this can feed into colour selection", and later the same day: "in this PR, should be a small
change, can you add colour by system as well?".

## Options
| Option | For | Against |
|---|---|---|
| **A. Add `operator_group_name` to `objects` (schema 4) (chosen)** | Recolouring stays in the browser with no server round trip, like the other choices; one short text per object | The globe's file grows a little (full 28 Nov data: +19 KB brotli, +1.1%) |
| B. Fetch `object_detail` when Operator is chosen | `objects` unchanged | About 0.7 MB more (brotli, 28 Nov data) and a wait on first use, slower on phones; a second load path for one choice |
| C. Replace Owner (country) with Operator | Five choices, as now | Loses the country view, which covers ~91% of objects in six colours |

## How owner and operator compare (30 Nov 2026 warehouse, 32,631 objects with orbit data)
| | Owner (country) | Operator |
|---|---|---|
| Distinct values | 111 | 974 |
| Objects with a value | 32,122 | 32,122 (the same objects) |
| Largest | United States 52.5% | SpaceX 34.5% |
| Covered by the six largest | ~91% | ~63% (payloads only: ~90% vs ~69%) |

They answer different questions: SpaceX is 83% of US payloads, China's payloads split across China SatNet, SSST and
PLA ASF (13–16% each), and an operator can span countries (VVKO VKS across USSR and Russia; Planet, Globalstar, ISRO).
Debris carries the operator of the object it came from.

## Decision
- **Data.** `app__objects` adds `operator_group_name` from `fct__satellite_master` (D-061); the objects file is
  schema 4. `object_detail` keeps it too. The List View CSV gives it once, in `object_detail`'s place, so the file's
  columns are as before for users.
- **Colour by.** A sixth choice, **Operator**, between Owner and Constellation: the six operators with the most objects
  shown, the rest grey ("Other operators"), credited to GCAT (J. McDowell), as Owner is.
- **System.** A seventh choice, after Constellation: `primary_satellite_system_name` (D-047), the system the object
  was built for (e.g. GPS, Galileo), not every system it serves (the System filter's `satellite_system_names`), so each
  dot has one colour. The field has been in `objects` since schema 2, so this needs no data change and shows at once.
  Six largest shown, the rest grey ("Other or none"), credited as constellations are: "CelesTrak groups (Dr T.S. Kelso),
  completed from GCAT" (D-026, D-047).
- **Keep both** Owner and Operator (owner, 5 Dec 2026: "keep both"), after the comparison above.
- **No dead control.** The app offers Operator only when the served objects file has the field (`offered()`), so it
  stays hidden on schema 3 data until the first pipeline run after merge publishes schema 4. A `?colour=operator` link
  opened before then falls back to status.

## Evidence
- Comparison above (local warehouse copy of 30 Nov 2026, `marts.fct__satellite_master`, objects with a TLE).
- `pipeline/ingestion/tests/test_export_app_csvs.py`: `test_objects_carry_the_grouped_operator`, schema 4.
- `tests/app/test_callback_viewer.py`: Operator offered only with the field; the button hidden on schema 3 data.
- `tests/e2e/test_panel_tabs.py` (dot colours and key counts for Operator against the sample with pandas);
  `test_production_controls.py` (colour-by-operator and colour-by-system work; the CSV's columns). System is in the
  same parametrized test as Owner, Operator and Constellation.

## Consequences
- Seven choices in the Colour tab; on a phone sheet the list scrolls further (checked at 390 px: no sideways scroll,
  the compact key fits).
- Under System most dots are grey in the opening view: 174 of 16,616 active payloads have a system (28 Nov data),
  mostly navigation satellites in MEO, so the colours show best zoomed out.
  Accepted by the owner (5 Dec 2026): "Yes - as a user can use the filters to select only systems".
- With 974 operators, about a third of objects are grey under Operator, more than under Owner.
- The `objects` file is about 19 KB (brotli) larger for every visitor, whether or not they use Operator.

## Revisit when
- Visitors ask for a fixed colour per operator, or the grey share confuses people.
- The `objects` file's size becomes a load-time problem on phones (then consider option B for this field).
- An eighth choice is added (check the phone sheet, D-072).
- The mostly grey globe under System (or Constellation) confuses people; e.g. dim the objects with none.
- GCAT changes how it codes owners or operators (D-061's grouping).

## Related
D-050, D-061, D-063, D-072; roadmap 3.13.
