# D-065 A time bar on the globe: live clock first, then time controls

**Status:** Proposed (spike, 29 Nov 2026; nothing here is decided, and the number is provisional) · **Date:** 2026-11-29 · **PRs:** the draft "Spike: globe time bar"
**Component:** the viewer (`static/viewer/`) · **Tier:** full treatment for the time model; light for the bar's look
**Builds on:** D-015 (worker samples, interpolation), D-020 (scrubber of ±1 day), D-024 (share links), D-025 (phone
sheet), D-027 (budget), D-052 (the globe draws only when something changes), D-055 (full screen).

## Context
The globe always shows "now", and the time is a small line in the status box ("170 objects shown · 2026-11-29
18:27:36 UTC"). Roadmap 3.15 asks for a slim, always-visible clock bar ("LIVE · 28 Nov 2026 02:44:52 UTC") that
becomes the home of 3.5's time controls (Now, play/pause, 1×–1000×, a scrubber of ±1 day; D-020). The owner asked
for a spike before either is built.

## How time works today (read from the code)
- One clock: Cesium's `widget.clock`, set once at start-up to this device's time plus the offset from the server's
  `Date` header, then advanced by Cesium at 1× on every animation frame. `Viewer.simTime()` reads it, and everything
  in the viewer reads `simTime()`: the worker's sample times, the status line, the card's live height and speed
  (once a second), the orbit and ground-track lines (redrawn once a second), the hover orbit, the element-set age.
- Positions: the worker propagates every shown object (plus a pinned selection) at sample times a "step" apart
  (0.25–10 s, 1 s on a laptop); the main thread interpolates in a straight line between the two samples around the
  time shown, only on frames that are drawn (four a second when nothing else changes, D-052).
- A jump in time is already handled: `frame()` resamples when the time leaves the samples (written for a tab that
  was hidden). The step controller already reads the clock's multiplier (D-015 planned for play speeds).
- The 2D View and List View tabs do not share this clock: the server places their objects at its own time on each
  request. Share links carry the satellite only (`#v=1&sat=...`).

So simulated time needs no new clock: a play speed is `clock.multiplier`, pause is `clock.shouldAnimate`, a jump is
`clock.currentTime` plus a resample. What needs work is everything that assumed 1× (below).

## Options
| Option | What it is | For | Against |
|---|---|---|---|
| A. Clock bar only (3.15) | LIVE, date and UTC time along the bottom of the globe; no controls | Small; no change to positions; fixes "what time is this?" at a glance | No replay |
| B. A plus Pause/Play, speeds, Back to live | The bar gains controls; no slider | "Watch it move" works; modest | Without a slider, a time is reached only by playing to it; needs every time-reading part made speed-aware |
| C. B plus a slider of ±1 day (D-020) | Full 3.5 time controls | Jump straight to a time | The most to get right on phones; needs the wording for "not now" and the link question settled |

## What the spike measured (29 Nov 2026)
- **Parity with a moved clock.** Paused 6 h ahead and 24 h behind (set with the slider), the positions the dots are
  drawn at match the Python sgp4 library at the time the bar shows to 7.6 m and 8.3 m (170 sample objects, 50 m
  tolerance; `tests/e2e/test_timebar.py`).
- **Drift with time from the element epoch** (`docs/time-bar-spike/accuracy.py drift`, two full exports of 26 and
  28 Nov 2026, 30,615 objects whose element set changed; the older set run forward to the newer set's epoch and
  compared with the newer set there):

  | Span from the epoch | Objects | Median | 90th percentile |
  |---|---|---|---|
  | 9–18 h | 345 | 0.15 km | 4.2 km |
  | 18–30 h | 2,470 | 0.47 km | 15 km |
  | 30–60 h | 25,656 | 1.2 km | 38 km |
  | 2.5–5 days | 1,729 | 1.1 km | 33 km |
  | 5–10 days | 335 | 4.5 km | 32 km |

  Active low-orbit payloads, which manoeuvre, are worse: median 5.9 km at about a day and 9.4 km at about two days
  (90th percentile 26 and 78 km). Run backwards, the newer set is closer: median 0.28 km at a day, 0.63 km at two.
  Element sets were a median of 17.5 h old when the export was made (90th percentile 37 h), and the export is up to
  a day old when viewed. For scale, one pixel is about 15 km at whole-globe zoom.
- **Straight-line interpolation at long steps** (`accuracy.py interp`, 4,661 objects): worst distance from the true
  path 0.1 km at 10 s, 1.1 km at 30 s, 4.2 km at 60 s, 17 km at 120 s, 105 km at 300 s.
- **Play speeds**, full-size synthetic catalogue (32,652 objects), headless Chromium with software WebGL on a
  laptop that other work was loading at the time, so worker passes were several times slower than the Cesium spike
  measured (14–52 ms). Six seconds per speed (`tests/e2e/test_timebar.py`):

  | Shown | Speed | Sample spacing | Worker ms/pass | Main ms/drawn frame | Frames drawn past the newest sample |
  |---|---|---|---|---|---|
  | 9,860 | 1× | 2 s | 48 | 1.3 | 0 % |
  | 9,860 | 10× | 5 s | 57 | 2.5 | 0 % |
  | 9,860 | 100× | 60 s | 61 | 2.4 | 0 % |
  | 9,860 | 1000× | 120 s | 66 | 2.4 | 1 % |
  | 32,140 | 1× | 2 s | 121 | 1.9 | 0 % |
  | 32,140 | 10× | 30 s | 310 | 4.1 | 0 % |
  | 32,140 | 100× | 120 s | 306 | 3.7 | 0 % |
  | 32,140 | 1000× | 120 s | 368 | 2.4 | 100 % |

  The main thread stays inside D-027's 5 ms a drawn frame at every speed, but above 1× the globe draws every frame
  (D-052's four draws a second no longer applies while playing fast). The rule that decides smoothness: a worker
  pass must take less wall time than one sample spacing lasts at that speed (120 s of spacing lasts 120 ms at
  1000×). When it doesn't (the last row), every frame is drawn past the newest sample: the dots hold, then jump.
  A second run with the laptop's GPU while the machine was at 100 % CPU showed the same rule with slower passes.
  Not measured: the reference laptop unloaded, or any phone.

## Proposal (the spike's recommendation, for the owner to decide)
1. Ship A first (3.15) as its own small PR: the bar, the status line shortened to the count.
2. Then B and C together in 3.5, with: the range ±1 day (D-020 stands); speeds 1×, 10×, 100×; 1000× only once the
   worker is shown to keep up on the reference laptop and a mid-range phone, or with a guard that lowers the speed to
   what the device can compute; "NOT LIVE / PAUSED", the distance from now and "estimate" wording whenever the time
   is not now; one "Back to live".
3. The time model stays Cesium's clock, with "live" as an explicit state that is re-pinned to the wall clock.

## Open questions for the owner
See the spike's report in the draft PR: where the bar sits, UTC and local time, the wording away from now, whether
1000× ships, what Follow does at high speeds, whether links carry a time, what the other tabs show, and how the bar
and D-025's phone sheet fit together.

## Revisit when
- Element history (replays) or fresher elements (Phase 4) change what the range can honestly be.
- The WASM engine (D-029) lands: it is 2–3× faster per pass and changes what 1000× costs.
- Pass prediction (Phase 7) needs a longer look-ahead than a day.

## Related
D-007, D-015, D-020, D-024, D-025, D-027, D-029, D-052, D-055, D-058; roadmap 3.15, 3.5, 3.17.
