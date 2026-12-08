# D-083 Look now: a compass with the sky in it, from the phone's sensors, true north from NOAA's model

**Status:** Accepted for the design the owner chose on 7 Dec 2026 (quoted below); the sensor details marked
"to check outdoors" are proposed until the owner has tried it on a phone · **Date:** 2026-12-07 · **PRs:** (this PR,
stacked on D-081's)
**Component:** `static/passes/look.js`, `static/passes/wmm.js`, the Passes worker's `track` message,
`vendor/cesium.lock` (the WMM entry) · **Tier:** full (device sensors, a new data source)

## Context
D-081's passes say when and where. Look now is for the moment itself: outdoors, on a phone, a satellite about to
cross the sky. The owner reviewed a sky dome and a horizon strip (round 2), then asked (round 3): "B is more intuitive
(maybe also have an arrow - clean, and minimalist) to show the direction in the sky it's going… can B have some kind
of blend to make it look a bit more engaging and compass-like?" and chose the result, the **"B+" compass**, and in
round 4 the **teardrop** as the direction marker.

The owner's decisions: a circle whose top half is the sky ahead and bottom half the ground, the horizon across the
middle, spanning ±90° of bearing; an outer ring with ticks and N/E/S/W that turns with the heading; a fixed teal
marker at the top for straight ahead; a gold mark on the ring always at the satellite's bearing; the path gold, the
travelled part dimmed, the part in shadow grey and dashed; a big instruction by phase ("Rises in m:ss", "Turn
left/right N°" when more than 20° off, "Look up N fists", "Gone into Earth's shadow", "Pass over"); a hint line and a
numbers line; iPhone and Android compasses corrected to true north with NOAA's World Magnetic Model; "Wave your phone
in a figure of 8" when accuracy is worse than ±20°; with no compass, north at the top and a tap for the way you
face; a Night button, the screen kept awake, a buzz at the start. Sensors need a secure context: "Note this; don't
work around it."

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **The B+ compass, drawn as SVG from a per-second path the worker sends once** | The owner's choice; one worker message per pass, then no work but drawing; works with no sensors at all | Redrawn 10 times a second (about 100 SVG nodes: measured cheap) | Magnitudes add a brightness figure to the numbers line |
| Camera view (AR) | The most direct | Heavy, drains the battery, needs camera permission | "A later option, not the first build" (round 2) |
| True north from the device (no model) | No data file | iOS gives a magnetic heading to web pages; Chrome's absolute orientation is magnetic too. Up to 20° wrong in places | – |
| A magnetic-model library from npm | No arithmetic to own | A dependency for 60 lines; the coefficient file still has to come from NOAA | – |

## Decision
1. **The view** (`look.js`) is a screen of the Passes page, opened by a "Look now" button on every pass (the cards,
   the laptop's right pane and tonight's list). The button appears only once `look.js` has loaded. The worker's
   `track` message returns the pass's bearing, angle, distance, lit and seen flags each second, and the Sun's
   position at the start; the view interpolates.
2. **Heading.** Android: `deviceorientationabsolute`; `headingFrom(alpha, beta, gamma)` gives the bearing of the
   phone's back when it is held up (and how far above the horizon it points, from gravity), or of its top edge when
   it lies flat (the back more than 45° downwards). Where `DeviceOrientationEvent.requestPermission()` exists
   (iPhones, and current Chrome) it is called from the tap on "Look now"; if the call fails, a "Turn on the compass"
   button asks again on a tap; a plain "denied" is final and the view carries on without a compass. An iPhone then gives `webkitCompassHeading` and `webkitCompassAccuracy`; the
   tilt comes from `beta` and `gamma`. Headings are smoothed
   (a quarter of the way to each reading). Both are treated as **magnetic** and the declination is added.
3. **True north.** `wmm.js` evaluates NOAA's World Magnetic Model 2025 (degree 12) at the visitor's rounded place and
   today's date. The coefficient file is pinned like D-082's data: `WMM2025COF.zip` from `www.ncei.noaa.gov`,
   SHA-256 in `vendor/cesium.lock`, turned into `wmm.json` (2.5 kB, 0.9 kB Brotli) by the `wmm_cof` transform.
   Public domain (a work of the US Government). Without the file the view still works and uses the compass as it is.
4. **Words.** Before: "Rises in m:ss" (or "Appears" when it leaves the shadow) and "Get ready: face <word>, look
   low". During: "Turn left/right N°" (to the nearest 5°) when more than 20° off; else, with a tilt reading, "Look
   up/down N fists" from where the phone points or "You're pointing at it" within 10°; with no tilt, "Look up N
   fists" from the horizon; with no heading at all, "Look WSW, 3 fists up". One fist at arm's length is 10°.
5. **No compass** (a laptop, a refusal, plain HTTP): north at the top; N, E, S, W buttons under the drawing set the
   way the visitor faces; the teal marker is grey until one is known.
6. **Built for the moment.** Night adds a red filter to the whole page while the view is open; the Screen Wake Lock
   is held and re-taken when the page comes back; `navigator.vibrate([200, 100, 200])` once at the start.
7. **Privacy.** The heading and tilt stay in the page like the place (D-081). The view makes one request: the model
   file.
8. **Controls off the drawing** (owner, 6 Dec 2026): back and Night above it, the compass prompt and the facing
   buttons below. A test fails if any button's box meets the drawing's.

## Evidence
- `wmm.js` against the ten test values NOAA publishes with the coefficients (`WMM2025_TestValues.txt`): declination
  within 0.005° of each (`tests/e2e/test_look_now.py`).
- `headingFrom`: six orientations with known answers (flat, turned, upright, tipped back, facing east and south).
- With mocked sensors and the clock set around a real pass of a sample satellite: the instruction, the ring, the gold
  mark, the teardrop's place and the numbers line agree with the independent Python predictor (bearing within 2.5°,
  angle within 1.5°, distance within 12 km).
- 360 and 390 px and a laptop: no sideways scrolling, 40 px targets, the instruction and drawing on one screen.

## Consequences
- **Not yet tried on a real phone.** Headless Chromium has no sensors; everything above is with mocked events. To
  check outdoors: (a) whether Android Chrome's absolute heading and iOS's `webkitCompassHeading` are magnetic on the
  owner's devices (the declination would otherwise be applied twice: 1 to 2° in the UK, more elsewhere); (b) the
  upright/flat switch at 45°; (c) the smoothing's feel.
- Sensors, geolocation and the wake lock need HTTPS (or localhost). A LAN preview over plain HTTP shows the
  no-compass view; the view says why.
- iPhones don't vibrate from web pages; nothing is shown for it.
- The model is valid to 2030.0. After that it still extrapolates; replace it when NOAA publishes WMM2030.
- The build contacts `www.ncei.noaa.gov` when its cache is cold; a changed file fails the build (the address carries
  the model's year, not a file version).
- The red filter is on `body`, which un-sticks the top bar while Night is on.

## Open for the owner
1. The outdoor check above; the first real test is on the owner's phone.
2. Whether "Look now" should be offered for passes that are not visible (it is: radio users; the hint says so).
3. Moon and planet landmarks ("passes just below the Moon") from round 2 are not built.

## Revisit when
- The outdoor check finds the heading off by the declination, or jumpy: adjust rule 2.
- NOAA publishes WMM2030 (expected December 2029), or an out-of-cycle update.
- Magnitudes arrive (D-081's next PR): add brightness to the numbers line.
- Visitors ask for the camera view.

## Related
D-081, D-082, D-014, D-041; roadmap 7.1; the "controls off the visual" rule (6 Dec 2026).

## Amended 2026-12-07: Replay, and the teardrop's direction
The accepted text above stands; these two changes follow the owner's first look at the live preview on 7 Dec 2026.

1. **Replay.** The owner asked for "a play option to show the pass - e.g. it runs and you can see how the time
   changes, and the motion of the object in the sky", offered three forms (A: this facing view on its own clock;
   B: an overhead sky map; C: watching on the tracker's globe) and chose "All three - but priority is A, test out that
   functionality first, then lets play around with the others". A is built: a **▶ Replay** button beside Look now on
   every pass opens the same view with a clock of its own. It starts playing at the rise at ×10, with Play/Pause, a
   time slider through the pass (to a second past the set, which shows "Pass over") and the speeds Real time, ×10 and
   ×60. It faces the bearing of the pass's highest point (the visible part's, for a visible pass), so the ring shows
   real compass directions and the drawing needs no compass. The instruction names the direction and the fists up
   ("South-south-west, 3 fists up") instead of "Turn left". No sensors are started, no wake lock is held and the
   phone doesn't buzz. B and C are not built.
2. **The teardrop leads with its round head.** The owner: "Teardrop goes in the wrong direction". The shape is
   unchanged; it is turned 180° so the round head leads along the path and the point trails behind, like a comet's
   tail. A test checks the point faces away from where the satellite will be four seconds on.

3. **Visible passes only.** Open point 2 above is settled: the owner did not keep "Look now" on every pass. Look now
   and Replay are offered only on visible passes; a pass that can't be seen keeps its numbers, Remind me and Show on
   globe.

Also from the same session (passes.js, D-081's amendment): the phone's Back button closes Look now and Replay as
"← Passes" does, instead of leaving the page.

Evidence: `tests/e2e/test_look_now.py` (`test_replay_plays_the_pass_on_its_own_clock`: the clock, Play/Pause, the
slider, the speeds and the end; what it shows at a moment against the independent predictor; no wake lock, buzz or
sensor listener; no request), the fit and no-dead-controls tests run in replay too.

Open for the owner: Replay's default speed (×10) and its three speeds; whether it should start playing on open.

## Amended 2026-12-08: the fisheye window
The owner, on a screenshot of a high pass: "most of the path is cut out because the view is circular ... it feels
misleading to call this visible". Of four ways of flattening the sky, the owner chose the fisheye hybrid: "C is best -
works well from a visual perspective". The window (Look now and Replay) now uses an azimuthal equidistant projection
centred on the point on the horizon straight ahead: a direction th degrees from that point, lying in direction psi
(from "to the right" towards "up"), is drawn th / 130 of the radius from the centre (`fisheye()` in look.js,
`THETA_MAX = 130`). The half of the sky ahead fills the inner circle and the outer band, beyond a dashed circle at 90
degrees, is the 40 degrees behind you, faded and labelled "behind you". The horizon stays a straight line across the
middle; the 30 and 60 degree guides become curves, with "3 fists" and "6 fists" on them straight ahead; a dot marks
"overhead". Everything else is unchanged: the ring, N/E/S/W, the teal marker, the gold mark, the teardrop, the dimmed
travelled path, the grey dashed shadow, the words. A path is split where it would jump across the back of the
window.

Evidence: `tests/e2e/test_look_now.py`: the page's projection against the formula written out in the test for 400
directions and headings (to 0.01 px, and off the window beyond 130 degrees); the highest sample pass in 5 days, faced
from its highest point, every above-horizon point (the independent predictor, every 5 s) inside the window; the
teardrop's place and direction in the new projection.

## Amended 2026-12-08 (later): Replay follows the satellite, and can use the phone's compass
The owner: "The replay is a bit confusing. In the look now you centre with the compass - but in the replay you're
fixed", and chose "2. Follow it + use my compass" from the mock-ups. This replaces the first amendment's "It faces
the bearing of the pass's highest point":

1. **Follow.** Replay starts facing where the pass begins (its first visible point) and the way it faces eases
   towards the satellite's bearing as the pass plays: about an eighth of the way each tenth of a second of real
   time (the mock-up's 0.12 a frame at ten frames a second, as a time constant, `FOLLOW_TIME`, so it doesn't depend
   on the frame rate). The satellite stays near the top and the ring turns, as when tracking it with the phone in
   Look now. A jump of the clock (the slider, Play again) faces the satellite at once. Its words: "Look up N fists"
   or "On the horizon" (or "Turn left/right N°" while it catches up), and "Facing <direction> · it's N fists up in
   the <direction>".
2. **Use my compass.** A toggle under the clock, shown only where a compass can work (a secure page and a browser
   with orientation events). On, the phone's compass turns the picture exactly as in Look now: the same sensor code,
   true north from the World Magnetic Model, the figure-of-8 note, iPhones asked from that tap ("Turn on the compass"
   if the first ask fails), and Look now's words ("Turn left/right N°", "Look up N fists", "You're pointing at it");
   the screen is kept awake while it is on. Off, Replay follows the satellite again. Replay never buzzes.

Evidence: `tests/e2e/test_look_now.py`: the facing converges back on the satellite's bearing (independent predictor)
after being turned away; a slider jump snaps to it; the toggle is absent without orientation events; with mocked
Android events the cues, ring and wake lock match Look now, and switching off releases the lock and the sensors; an
iPhone is asked from the tap.
## Amended 2026-12-08: the model is app data from the pipeline (D-082, amended)
The owner (8 Dec 2026): "Can it not be stored in S3 - feels like this is a dataset, no data should be stored as code".
NOAA's `WMM2025COF.zip` (same version and SHA-256) is no longer a `[[data]]` entry in `vendor/cesium.lock`: the
pipeline pins, downloads, verifies and publishes it as the `wmm` dataset (`/data/wmm.json`: an envelope `model` block
with name, epoch, released, valid_until and degree, and one record per coefficient `n, m, g, h, g_change, h_change`).
`wmm.js` reads it through `modelFrom()`; the evaluation is unchanged and still meets NOAA's test values. Without the
dataset Look now uses the compass's magnetic north and says so ("True north isn't available right now, so the compass uses magnetic north (a few degrees off in most places)."). Details
in D-082's amendment.
