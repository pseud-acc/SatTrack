# D-079 The tracker's two views: Globe and Flat map, with "Only this" (amends D-021, D-019, D-023)

**Status:** Accepted for the points the owner decided on the local preview, 6 Dec 2026 (quoted below); the points under "Open" are proposed · **Date:** 2026-12-06 · **PRs:** the `feature/globe-flat-map` PR
**Component:** the tracker's viewer (`static/viewer/viewer.js`, `selection.js`, `viewer.css`) · **Tier:** light (viewer only; no data, contract or server change)

## Context
D-021 decided one Cesium viewer with three scene modes (3D, 2D and Columbus) in place of the two Plotly tabs.
Roadmap 3.5 still owed the switch. The viewer had only the globe, and the old Plotly "2D View" tab was the only way
to see one satellite's path over a map.

The owner tried a local preview of the switch on 6 Dec 2026 (full data, laptop) and raised five things, each fixed
in the preview and kept here.

## What the owner found, and what was decided
| Found on the preview | Decision | Owner's words |
|---|---|---|
| Follow on the flat map locked the zoom and jumped | Follow there slides the map so the object stays in the middle; only the centre moves, so the zoom stays the visitor's | "2d map doesnt allow me to zoom in or out when following a satellite and its slight glitchy" |
| Find only rings an object among 16,000 others | An **Only this** button on the details card hides every other object, in both views, and switches the ground track on if no line is drawn | "a user will likely want a 2d view on a single satellite without all the noice" |
| The line on the flat map was the orbit, not the path over the map | The flat map draws ground tracks only: the Orbit button is not offered there, an orbit switched on over the globe becomes the ground track, and resting the pointer on a dot draws its ground track | "This might be confusing for the user if they expect the 2d view to show them what path a satellite follows on the actual map" |
| A third, tilted view (Columbus) | Dropped. The switch is Globe / Flat map | "Wouldnt a user just be concerned with globe and 2d view?", then "Remove it" |
| The name vanished east of Australia | On the flat map the selected object's name is page text placed on the dot after every frame | "the object name disappears when you cross the map split (i.e. near australia) - is this a feature or a bug?" |

## Why
- **The orbit line on a flat map.** The orbit is an ellipse fixed among the stars, drawn in the Earth's frame of one
  moment. Flattened, it ignores the Earth turning under the satellite, so it lies beside the real path over the
  ground and follows no path anyone can use. The ground track is that path.
- **Follow.** The globe's Follow is a camera held in the object's own frame (D-019). On Cesium's 2D map that frame
  disables zooming. Moving the camera's centre each frame needs no frame of its own.
- **The name.** Cesium draws the 2D map as two halves that meet at 180° longitude and cuts labels off at that line
  (seen on the preview: "SKYSA" for SKYSAT C9 at 176.7°E). Page text is not part of that drawing.
- **Columbus.** It shows height on a flat map, which the globe already does, and it would have needed its own
  answer to each of the points above. Cesium still supports it, so it can be added later.

## Options
| Question | Options | Chosen |
|---|---|---|
| Views | Globe, flat map and tilted map (D-021); **Globe and Flat map** | Two (owner) |
| One object without the rest | **A button on the card**; automatic on the flat map; fade the others | The button, as tried by the owner; the other two are noted under "Open" |
| Lines on the flat map | Orbit and ground track (as on the globe); **ground track only** | Ground track only |
| Follow on the flat map | The globe's camera (zoom locked); not offered; **slide the map, zoom free** | Slide the map |
| Selected name on the flat map | Cesium's label (cut at 180°); **page text** | Page text |
| Nearby names (D-023) on the flat map | Cesium's labels (cut at 180°, and "near" needs a camera height the flat map lacks); page text for up to 20 names; **none for now** | None for now |

## Decision
The status box has a **Globe / Flat map** switch. Both views show the same objects, colours, filters, hover names,
selection and time. Each mount opens on the globe. On the flat map: the whole world on opening and on Reset view;
ground tracks only; Follow slides the map; the selected name is page text; no nearby names. **Only this** on the
card works in both views and ends when it is pressed again or the card is closed.

## Evidence
`tests/e2e/test_selection.py`, the five tests under "the flat map": the same objects in both views, laid out by
longitude and latitude at one scale (60 objects, within 3 px, from positions the same file checks against the sgp4
library); the ground-track rule for the card and for hover; Follow centred within 2 px after + and a wheel zoom;
Only this in both views; the name present, beside the dot, and visible in a screenshot. Both dead-control checks
list the three new controls.

On the preview with full data (16,615 objects, 6 Dec 2026): no page errors at 1280 and 390 px wide; the name shown
for objects at 174°E and 175°W.

Not shown: a satellite watched across the 180° line in real time; pinch-zoom on a real phone; frame rates on the
flat map against D-027's budget.

## Consequences
- D-021 stands except for Columbus. D-019's Follow has a second form on the flat map. D-023's nearby names are
  globe-only for now.
- While Only this is on, the globe's status box counts 1 object, but the filter panel's match count and the colour
  key still count what the filters match.
- Share links (D-024) carry neither the view nor Only this: a shared link opens on the globe.
- The old Plotly "2D View" tab is still there. Roadmap 3.6 removes it, now that the viewer covers what it did.

## Open (proposed, not yet decided by the owner)
1. Dot size on the flat map: at the globe's size, 16,000 dots nearly cover the map when the whole world is in view.
2. The opening view on a phone: the whole world fitted to the width is a thin strip; the alternative fills the
   height and slides sideways.
3. Whether "Only this" is the right wording and place, against hiding the others automatically on the flat map or
   fading them.
4. Camera presets (Earth, LEO close-up, GEO belt), the rest of the share link and the phone bottom sheet: the rest
   of roadmap 3.5.

## Revisit when
- Analysts ask for heights on a flat map (Columbus).
- Nearby names are wanted on the flat map.
- Share links gain more fields (D-024): add the view then.

## Related
D-019, D-021, D-023, D-024, D-027, D-058.
