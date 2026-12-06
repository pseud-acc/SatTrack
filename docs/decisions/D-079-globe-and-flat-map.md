# D-079 The tracker's two views: Globe and Flat map, with "Only this" (amends D-021, D-019, D-023)

**Status:** Accepted for the points the owner decided on the local previews, 6 Dec 2026 (quoted below); the points under "Open" are proposed · **Date:** 2026-12-06 · **PRs:** #131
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

### Second round: where the switch and the map tools go (6 Dec 2026, phone and laptop previews)
The owner then reviewed the switch's place in three rounds of mock-ups on the real app (artifact "Globe and flat map
switch", screenshots at 1280 x 800 and 390 x 844), then a working build on a phone.

| Found or asked | Decision | Owner's words |
|---|---|---|
| The joined Globe / Flat map buttons in the status box: square inner corners against rounded outer ones | Rethought rather than restyled | "All designs look messy/cluttered or not consistent. Might need a rethink" |
| The view choice is the main control; Reset view and Full screen are secondary | The view choice gets its own clear place; the tools go a step back | "Globe vs. flat view are key viewer functionallity so they should sit somewhere clear and obvious ... The reset view/full screen are subset features" |
| A pill over the top of the map (round 1's pick) | Rejected: controls should cover as little of the map as possible | "might be frustrating for users trying to see satellites in the location that's covered. For any visual, the intent should be to minimise any overlap of functionality/feature buttons with the visual itself" |
| Switching in full screen must stay one step | Full screen keeps the view tabs' row, so it is one tap there too | "users may want to toggle between views easily but we've effectively created a multi step process" |
| **Tabs Globe \| Flat map \| List, with the map tools at the end of the same row** | Chosen; the old Plotly 2D tab goes when the viewer is on | "Tabs and tools in row looks good. Also retain the globe and flat view icons in both phone and laptop modes" |
| The phone row looked cluttered with four boxed tools | Plain icons, muted until pressed; on touch screens no + / -, as pinching zooms (option B of three) | "Preference is B - intuitive to pinch on a phone for zooming in/out" |
| A black band above the flat map on a tall phone | The flat map opens filling the viewer from top to bottom and can't slide past the poles | "not a fan of the huge gap on phone in 2d view" |
| Zoom out did nothing on the flat map | Zoom out goes as far as the whole world, which then stays centred; Reset view returns to the opening view | "you cant zoom out in 2d view" |
| The open details card wouldn't scroll when swiped from its name | Once open, the name and status lines scroll the card; the bar at its top still drags it | "it wouldn't scroll up to more satellite details" |
| The folded pill covered the colour key (coloured by operator) | On phones the pill sits bottom right, beside the key | "when folded into just satellite name, the pill overlaps with the colour key" |
| In full screen the time bar ran into the phone's rounded corners | On touch screens in full screen the bottom bars keep 14 px from the sides and the credits end 16 px or more above the bottom | "it assumes a phone screen is perfectly rectangular" |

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
- **The tabs.** Apple's guidance prefers tabs for switching a window's main view, and Nielsen Norman's progressive
  disclosure puts the frequent choice first and secondary tools a step back. The tabs' row is already above the map
  and already kept in full screen, so it costs no map at all; a pill or tile over the map hides satellites under it.
  The Flat map tab is the same Cesium viewer (one canvas, one WebGL context), so switching keeps the selection, the
  time and the filters.
- **Pinch on phones.** Every phone zooms a map by pinching; with + and - gone, Reset view and Full screen get a full
  40 px touch target and the row fits a 360 px phone even in full screen.

## Options
| Question | Options | Chosen |
|---|---|---|
| Views | Globe, flat map and tilted map (D-021); **Globe and Flat map** | Two (owner) |
| One object without the rest | **A button on the card**; automatic on the flat map; fade the others | The button, as tried by the owner; the other two are noted under "Open" |
| Lines on the flat map | Orbit and ground track (as on the globe); **ground track only** | Ground track only |
| Follow on the flat map | The globe's camera (zoom locked); not offered; **slide the map, zoom free** | Slide the map |
| Selected name on the flat map | Cesium's label (cut at 180°); **page text** | Page text |
| Where the switch sits | Joined buttons in the status box; a pill over the top of the map; a corner tile; **the view tabs** | The tabs (owner, after three rounds) |
| Where the map tools sit | A column on the map's left edge; a "more" menu; **icons at the end of the tabs' row** | The tabs' row; no + / - on touch screens |
| The flat map's opening view on a phone | The whole world fitted to the width (a thin strip); **filling the height, sliding sideways** | Filling the height (owner: "not a fan of the huge gap") |
| Nearby names (D-023) on the flat map | Cesium's labels (cut at 180°, and "near" needs a camera height the flat map lacks); page text for up to 20 names; **none for now** | None for now |

## Decision
With the viewer on, the tracker's tabs are **Globe | Flat map | List**, each with its icon on phones and laptops. Globe
and Flat map are one viewer: both show the same objects, colours, filters, hover names, selection and time; the Flat
map tab has no pane of its own, and the viewer morphs to its 2D mode under it. The old Plotly "2D View" tab is offered
only with the viewer switched off, beside the list. The map tools (zoom in, zoom out, Reset view, Full screen, and in
full screen the Filters drawer) are plain icons at the end of the tabs' row, hidden on the List tab; touch screens
have no + or -. The globe's status line shows only a slow-device warning or a failed load (the count is in the panel
header and the colour key). Each mount opens on the globe.

On the flat map: it opens filling the viewer from top to bottom, can be zoomed out to the whole world (then centred)
and can't slide past the poles; Reset view returns to the opening view; ground tracks only; Follow slides the map;
the selected name is page text; no nearby names. **Only this** on the card works in both views and ends when it is
pressed again or the card is closed.

## Evidence
`tests/e2e/test_selection.py`, the tests under "the flat map": the tabs Globe | Flat map | List with their icons; the
same objects in both views, laid out by longitude and latitude at one scale (objects in view, within 3 px, from
positions the same file checks against the sgp4 library), pole to pole on opening; the ground-track rule for the
card and for hover; Follow centred within 2 px (or held at the map's edge) after + and a wheel zoom; on a phone the
map filling the viewer, zooming out to the whole world centred, Reset view and drags stopping at the poles; Only this
in both views; the name present, beside the dot, and visible in a screenshot; the open card scrolling when swiped
from its name (real touch events). `tests/e2e/test_zoom_clear_of_key.py`: for every colouring, on laptops, a phone
and in full screen, the tools sit in the tabs' row above the map with nothing over them, + zooms on a laptop, no + / -
on a phone; the folded pill beside the Operator key; full screen's bottom bars clear of the corners.
`tests/e2e/test_journeys.py`: no Plotly graph or script with the viewer on, and no second canvas for the flat map.

On the preview with full data (16,615 objects, 6 Dec 2026): no page errors at 1280 and 390 px wide; the name shown
for objects at 174°E and 175°W.

On the owner's phone (6 Dec 2026, local preview over the home network): the tabs, tools, zoom-out, card scroll, pill
and full-screen corners, each after its fix ("Looks good").

Not shown: a satellite watched across the 180° line in real time; frame rates on the flat map against D-027's budget;
devices that can't run the globe, which now have only the List tab.

## Consequences
- D-021 stands except for Columbus. D-019's Follow has a second form on the flat map. D-023's nearby names are
  globe-only for now.
- While Only this is on, the globe's status box counts 1 object, but the filter panel's match count and the colour
  key still count what the filters match.
- Share links (D-024) carry neither the view nor Only this: a shared link opens on the globe.
- With the viewer on, the old Plotly "2D View" tab is gone (half of roadmap 3.6). Its callbacks are registered only
  with the viewer off, where it is still the fallback map; 3.6 removes it and its server-side positions for good.
- A device that loads the page but can't run the globe has the List tab only (it had the Plotly 2D tab before).
- The view isn't in the address: reloading or sharing opens on the globe (D-024).
- The tabs' row has the tools re-attached each second, as Dash re-renders the row when a tab changes.

## Open (proposed, not yet decided by the owner)
1. Dot size on the flat map: at the globe's size, 16,000 dots nearly cover the map when the whole world is in view.
2. Whether "Only this" is the right wording and place, against hiding the others automatically on the flat map or
   fading them.
3. A fallback map for devices that can't run the globe (they have the List tab only). Proposed answer in D-080: no
   fallback map; the viewer's area says the map needs WebGL and points to the List tab.
4. Camera presets (Earth, LEO close-up, GEO belt), the rest of the share link and the phone bottom sheet: the rest
   of roadmap 3.5.

## Revisit when
- Analysts ask for heights on a flat map (Columbus).
- Nearby names are wanted on the flat map.
- Share links gain more fields (D-024): add the view then.
- Visitors on devices without WebGL report a blank tracker (open point 3).

## Related
D-019, D-021, D-023, D-024, D-027, D-058.
