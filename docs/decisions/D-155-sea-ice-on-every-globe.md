# D-155 Measured sea ice on every globe: one picture over Natural Earth

**Status:** Accepted (owner, 2 Jan 2027: March ice, from the mock-ups, and the picture kept in the repository; approved on the preview)
**Date:** 2027-01-02 · **PRs:** v2.60.0 (`feature/sea-ice`)
**Component:** `static/ice/sea-ice-march.png`, `vendor/sea_ice.py`, `static/viewer/story_globe.js`, `static/viewer/globe_look.js` (the picture's address, written once), `app/core/viewer.py` · **Tier:** light

Builds on D-022 (Natural Earth II, self-hosted with Cesium).

## Context
The owner asked, "why is there no white arctic circle on the globe?" Natural Earth II draws land and open water only. The same map reaches the site twice: as
`static/home/earth.jpg` (the front page's globe and the pages that share it) and as the tiles inside the vendored CesiumJS, which are locked by hash and are not edited.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **One picture of ice with transparency, over both** | One source; the Earth's pictures stay as published; can be changed or dropped alone | One more small file | Any new globe takes it in one line; a test fails if one doesn't |
| Ice painted into `earth.jpg`, and a new set of tiles | No extra file on the front page | Two copies to keep alike; replaces vendored files | Poor |
| Another Earth picture that has ice (NASA Blue Marble) | One step | Changes the look of every globe (D-022) | Poor |

| Month | For | Against |
|---|---|---|
| **March** | The Arctic's fullest month, so a cap shows from the opening views. Nearly the least ice round Antarctica, whose land is white already | More than there is in summer |
| September | The ice that lasts all year | Hardly visible from the opening views; draws a wide belt round Antarctica |
| Today's ice | True to the day | A daily feed for a backdrop. This record ended on 1 September 2025 |

| Source | Verdict |
|---|---|
| **NASA AMSR2 sea ice (AU_SI12), through NASA's picture service GIBS** | Used. Free with citation, and the service is built for programs to read |
| NSIDC Sea Ice Index (G02135) | Not used. Its terms allow it, but its file server's robots.txt refuses every program |

## Decision
1. `vendor/sea_ice.py` builds one 2048 x 1024 picture: the mean of 36 March days from 2013 to 2024, clear below 15% ice, whitest from 80%, over sea only. What it
   fills in (the last degree round the Pole, and water against a coast) is listed in the script.
2. Both Poles show the same month. Leaving Antarctica's sea ice out would suggest it has none, and March there is a narrow, honest amount.
3. Full ice is as bright as Greenland in the same picture, so dots read on it as they do there.
4. The site's own globe blends it in its shader. The four Cesium globes add it as a layer above the Earth and under the city lights. The close passes replay and
   the Passes map, which use the same tiles, lay it over them.
5. Without the file every globe draws open sea, as before.
6. The Sources page says it is a typical March, not today's ice.

**An exception to "data is kept in S3", agreed by the owner on 2 Jan 2027.** The picture is committed in `static/ice/`. It is made from measured data, so
docs/DATA_HYGIENE.md needed the owner's yes. Why: it is a finished picture that never changes, 46 KB, and it sits beside `earth.jpg`, the sky and the city
lights, which are kept the same way. The exception covers this one picture. The downloads it is made from, and any other data file, stay out of git.

| Pull | Taken | When, how | Terms | Changes | Verdict |
|---|---|---|---|---|---|
| `gibs.earthdata.nasa.gov`, layer `AMSRU2_Sea_Ice_Concentration_12km` | 36 March pictures (and 36 of September for the mock-up), its colour table and layer list | 2 Jan 2027, by script, one at a time | "freely, openly, and fully available to use without restrictions, provided that you cite the data"; GIBS asks for an acknowledgement | Never (past dates) | Fixed |

## Evidence
- Colour distance (CIE76) of each kind of dot from the surface in full sun, Greenland today against the ice: working 25 and 25, orange 75 and 75, violet 46 and
  45, grey 7 and 8. Over open sea: 33, 93, 43 and 21. Grey dots are faint on ice by day, as they already are on Greenland.
- 46 KB, against 271 KB for `earth.jpg` and 225 KB for the city lights.

## Consequences
- Every globe downloads 46 KB more, once. The front page asks for it with the Earth and waits for both, so the ice never pops in.
- In midwinter the Arctic has no sunlight, so the ice is grey, not white, from about October to March.

## Revisit when
- The Earth's picture changes (the coast is taken from `earth.jpg`), or a page needs today's ice.

## Related
D-022, D-028 (day and night), D-129 (the front page's globe), D-136 (data in the bucket).
