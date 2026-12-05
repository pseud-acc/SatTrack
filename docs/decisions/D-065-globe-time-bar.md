# D-065 A time bar under the globe: live clock, play speeds and a slider of ±1 day

**Status:** Accepted (owner, 29 Nov 2026, after trying the prototype: "ship all features"); controls and phone fold amended by D-070 (1 Dec 2026) · **Date:** 2026-11-29 · **PRs:** `feature/globe-time-bar` (spike: draft #102)
**Component:** the viewer (`static/viewer/timebar.js`, `viewer.js`, `selection.js`, `worker.js`, `viewer.css`) · **Tier:** full for the time model; light for the bar's look
**Builds on:** D-015 (worker samples, interpolation), D-020 (range of ±1 day), D-024 (share links), D-025 (phone
sheet), D-027 (budget), D-052 (the globe draws only when something changes), D-055 (full screen), D-058 (hover orbit).

## Context
The globe always showed "now", and the time was a small line in the status box. Roadmap 3.15 asked for a slim,
always-visible clock bar; roadmap 3.5 for time controls (Now, play/pause, 1×–1000×, a scrubber of ±1 day; D-020).
The owner asked for a spike of both (29 Nov 2026), tried the prototype on a local server, and approved shipping
everything, on by default.

How time worked before, read from the code: one clock, Cesium's `widget.clock`, set at start-up to the device's time
plus the offset from the server's `Date` header and advanced at 1×; `Viewer.simTime()` reads it and everything in the
viewer reads `simTime()` (the worker's sample times, the status line, the card's live values, the orbit and
ground-track lines, the hover orbit, the element-set age). A jump in time was already handled (written for a tab that
was hidden). The 2D View and List View tabs do not share the clock: the server places their objects at its own "now".

## Options
| Option | What it is | For | Against |
|---|---|---|---|
| A. Clock bar only (3.15) | LIVE, date and UTC time; no controls | Small; changes no positions | No replay; the bar would be reworked when the controls came |
| B. A plus Pause/Play, speeds, Back to live | Controls, no slider | "Watch it move" | A time is reached only by playing to it; carries nearly all of C's cost |
| **C. B plus a slider of ±1 day (chosen)** | The full time controls of 3.5 | Jump straight to a time; one piece of work on everything that reads the time | The most to get right on phones |

Where the bar sits:

| Option | For | Against |
|---|---|---|
| Floating over the bottom of the globe (the spike's first version) | No change to the globe's size | The owner found satellite hover text getting in the way of the bar, or taking priority over it |
| **A strip of its own: the canvas ends above the bar and the credits (chosen; owner, 29 Nov 2026)** | Nothing is drawn or hoverable under the bar; pointing at the bar never points at a satellite | The globe is 40–60 px shorter; on phones the canvas changes height when the controls unfold |

## Decision
1. **The bar.** A strip under the globe, above the credits: a state badge (LIVE / NOT LIVE / PAUSED, with a filled,
   hollow or two-bar mark, so never colour alone), the date and time on the second, a zone button, Pause/Play, speeds
   1×, 10×, 100×, 1000×, a slider from one day before now to one day after (D-020 stands), and "Back to live" (shown
   only when not live). On phones the controls fold behind a "Time controls" button. The status box keeps the count
   only. The canvas ends above the bar; the hover label is kept inside the canvas and goes when the pointer leaves it.
2. **The time model.** Cesium's clock stays the one clock. "Live" is an explicit state (the wall clock at 1×, put
   back on the wall clock if it drifts, for example after the device sleeps); pausing, a speed or a jump leaves it and
   only "Back to live" (or the slider's middle) returns to it. Every change of time, play state or speed fetches
   fresh samples at the spacing the new speed needs: slower, paused or moved takes effect at once and the dots are
   exact as soon as the samples arrive (paused, they are a second apart); faster takes effect only once the
   wider-spaced samples are in, so the dots never run past the last sample. Playing forward pauses at +1 day; Play
   there starts again from now.
3. **Sample spacing above 1×.** Up to 300 s (D-015 stopped at 10 s). Between samples more than 10 s apart each dot is
   placed on the straight line and then moved out to its interpolated distance from the Earth's centre, because the
   straight line cuts inside a round orbit.
4. **Keep-up guard.** The dots move smoothly only while a worker pass takes less wall time than one sample spacing
   lasts at that speed. The speed kept is the highest of 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000 that is no more
   than the speed asked for and no more than 300 s / (2 × the pass time); it is lowered one more step whenever more
   than a quarter of the frames in two seconds were drawn past the newest sample, and raised again only with 25 %
   to spare or when a speed is chosen. The status box says "Playing at 500×, not 1000×: the fastest this device can
   keep smooth", the bar shows "500× (slowed from 1000×)", and screen readers are told. 1000× is offered everywhere;
   no speed is shipped that holds and jumps.
5. **Everything that reads the time.** The orbit line is drawn in the Earth-fixed frame of one moment and turned by
   the Earth's rotation on every frame (as is the hover orbit); the orbit and ground-track lines are redrawn when the
   object has moved 1/90 of its orbit (they were redrawn every second); the card's live values refresh four times a
   second while playing fast; the element set's age is its age at the time shown ("1.3 days old at the time shown",
   or "measured 0.4 days after the time shown"); the hover orbit is cleared by a jump.
6. **Follow above 100×** is switched off, and its button disabled until the speed comes down, with a note in the
   status box: at 1000× the camera would circle the Earth every five seconds for a low orbit.
7. **Wording away from now:** "NOT LIVE" or "PAUSED", how far the time shown is from now ("6 h 20 min ahead of now"),
   and "estimated": positions at any time are worked out from the latest orbit data, forwards or backwards. Nothing
   is a recording, so the word "replay" is not used.
8. **Lead's defaults, for the owner to confirm:** UTC by default, with one press on the zone for local time
   (remembered by the browser); share links carry no time; the 2D View and List View keep showing "now"; with
   "reduce motion" asked for, 100× and 1000× are not offered; no keyboard shortcuts and no reverse play.

## Evidence (29 Nov 2026)
- **Parity with a moved clock** (`tests/e2e/test_timebar.py`, 170 sample objects, 50 m tolerance): paused 6 h ahead
  and 24 h behind, the positions the dots are drawn at match the Python sgp4 library at the time the bar shows to
  about 8 m; paused straight after playing at 1000×, also about 8 m.
- **Drift with time from the element epoch.** Two full exports (26 and 28 Nov 2026), 30,615 objects whose element
  set changed; the older set run forward to the newer set's epoch with the Python sgp4 library and compared with the
  newer set there (where a set is at its best). The distance is the prediction error over that span, to within the
  sets' own fit error.

  | Span from the epoch | Objects | Median | 90th percentile |
  |---|---|---|---|
  | 9–18 h | 345 | 0.15 km | 4.2 km |
  | 18–30 h | 2,470 | 0.47 km | 15 km |
  | 30–60 h | 25,656 | 1.2 km | 38 km |
  | 2.5–5 days | 1,729 | 1.1 km | 33 km |
  | 5–10 days | 335 | 4.5 km | 32 km |

  Active low-orbit payloads, which manoeuvre, are worse: median 5.9 km at about a day and 9.4 km at about two days
  (90th percentile 26 and 78 km). Run backwards, the newer set is closer: median 0.28 km at a day, 0.63 km at two.
  Element sets were a median of 17.5 h old when the export was made (90th percentile 37 h). One pixel is about 15 km
  at whole-globe zoom, so ±1 day keeps most objects within about a pixel; the exports are 46 h apart, so spans under
  9 h have few objects and ±1 h and ±6 h could not be filled in.
- **Interpolation between samples** (full export of 28 Nov, every fifth object, 6,527; largest distance from the true
  Earth-fixed path at seven points between two samples):

  | Spacing | Straight line: median | 99th pct | With the distance from the Earth's centre interpolated: median | 99th pct | max |
  |---|---|---|---|---|---|
  | 10 s | 0.10 km | 0.1 km | 0.01 km | 0.01 km | 0.03 km |
  | 60 s | 3.5 km | 4.0 km | 0.27 km | 0.5 km | 2 km |
  | 120 s | 13.9 km | 15.8 km | 1.1 km | 2.0 km | 9 km |
  | 300 s | 86.7 km | 98.7 km | 6.9 km | 12.5 km | 52 km |
  | 600 s | 344 km | 392 km | 35.5 km | 52.6 km | 220 km |

SPEEDTABLE
- **Keep-up guard** (`test_a_speed_the_worker_cannot_keep_is_lowered_and_says_so`): with every worker pass made
  250 ms longer, 1000× asked for plays at 500×, with no frame drawn past the newest sample in 5 s; the speed asked
  for comes back when the passes are fast again.
- **Orbit line**: with redraws held off, a low orbit satellite played at 1000× for about 3,400 s of its time (the
  Earth turned about 1,700 km at that height) stayed within 25 km of its line.
- **Contrast** (`tests/app/test_design_tokens.py`): the bar's text and marks on the panel colour pass (text 4.5:1,
  marks 3:1). Its buttons use `--st-raised` with a `--st-control` border: text on `--st-control` itself is 4.499:1,
  a hair under 4.5, which the globe's older "Reset view" and "Full screen" buttons still use.

Not measured: any phone; a screen reader; the D-027 frame rates as a release check.

## Consequences
- The globe's canvas is shorter by the bar and the credits, and changes height when the phone controls unfold.
- While time plays above 1× the globe draws every frame (D-052's four draws a second apply only at 1× and paused).
- Positions between samples at fast play are some kilometres off (table above); paused and at 1× they are as before.
- The worker has a test-only message that makes passes slower; the viewer exposes the clock's state for the tests.
- Every control in the bar is listed with its test in `tests/e2e/test_timebar.py` (no dead controls).
- The `?timebar=` switch of the spike is gone: it had no use once the bar was on by default.

## Revisit when
- The WASM engine (D-029) lands: passes 2–3× faster change what the guard allows.
- Element history (replays of what was really tracked) or fresher elements (Phase 4) change what the range can be.
- Pass prediction (Phase 7) needs a longer look-ahead than a day.
- The phone bottom sheet (D-025) is built: the bar's controls belong in its peek.
- Visitors ask for a time in share links, or are confused by the 2D and List tabs showing "now".

## Related
D-007, D-015, D-020, D-024, D-025, D-027, D-029, D-052, D-055, D-058; roadmap 3.15, 3.5, 3.17.
