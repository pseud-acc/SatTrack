# D-070 The time bar as a player: skip a day either side of play, and a tape you slide (amends D-065)

**Status:** Accepted (owner, 1 Dec 2026) · **Date:** 2026-12-01 · **PRs:** `feature/timebar-skip-tape`
**Component:** the time bar (`static/viewer/timebar.js`, `static/viewer/viewer.css`) · **Tier:** light (the bar's
controls and layout; the time model of D-065 is unchanged)
**Amends:** D-065 decision 1 (the bar's controls and the phone fold). D-065's time model, range (±1 day, D-020), live
state, keep-up guard and own strip under the globe all stand. (D-069 is used by the unmerged, parked PR #108.)

## Context
D-065 shipped a bar with Pause/Play, four speed buttons, a ±1 day slider and "Back to live" on one line, folded behind
a "Time controls" button on phones; PR #110 was a spacing stopgap so the folded line fitted the owner's phone (412 px,
~115% text). The owner then asked for a rework for laptop and phone (30 Nov 2026): "the controls need a rework
altogether in terms of UX design (laptop + mobile)", with separators between the sections, collapsible parts, clear
icons for what each toggle opens, and the same behaviour on every device.

Mock-ups, tried by the owner on the phone and laptop at a local server (v1, v2, v3):
- v1 (three layouts) → "B on phone is best" (a player bar), but "the arrow down for fast forward isn't intuitive...
  Should be an icon"; on a laptop, "all on one line is messy"; "The user should be able to toggle - on any device - and
  have clear icons to show what feature they're expanding/collapsing".
- v2 (player bar, Speed and Time toggles with icons) → "I'm fine with the fast forward, but the +/- 1 day isn't great.
  Can we mock up more designs - maybe even have the button as a +/-1 day".
- v3: five ways to move through the day (below), then three rounds on the owner's mix.

What was wrong with the slider, measured in the mock-ups: 48 hours on a ~250 px phone track is ~12 minutes a pixel, so
a chosen time can't be hit and "now" is hard to land on; it says nothing about where you are until you read the clock;
the timeline icon didn't say what it opened.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| T1. The slider, made usable (readout, marks, 15-min snap, ‹ › nudges) | Any time in one drag; smallest change | Still a thin track on a phone; busier | Pass prediction (Phase 7) would need a wider range than a slider can resolve |
| T2. Step buttons (−1d −6h −1h Now +1h +6h +1d) | Big exact taps; kids | "09:40 this morning" takes several taps; 7 buttons tight at 360 px | Neutral |
| T3. Skip a day either side of play (podcast-style) | Simplest; known icons | Only yesterday / now / tomorrow; no rewind | Neutral |
| T4. A tape that slides under a pointer, 1 h = 120 px | ~10× finer than the slider on a phone; natural on touch | A whole day is several drags | Scales to a longer range (more tape) |
| T5. Type or pick an exact time | Exact for analysts | No feel of moving through time; the browser's picker can't be styled | Could come back for pass prediction |
| T6a. T3 + T4, the tape behind a third (tape icon) button | Consistent with Speed | **Overflowed the owner's phone** (412 px, 115% text) whenever not live: "NOT LIVE" pushed the button off the edge | — |
| **T6b. T3 + T4, the clock is the tape's button (chosen)** | Fits; "tap the time to change it"; skips, clock and tape are one thing | A clock doesn't look like a button: the caret has to say so (and a skip opens the tape, which teaches it) | Same as T4 |

## Decision
1. **The player row** (owner: "B on phone is best", on every device): skip back a day · play/pause · skip forward a
   day, the state badge (LIVE / NOT LIVE / PAUSED), the clock, and Speed (the fast-forward icon with a caret; the
   speed playing beside it on wide bars). Owner: "I'm fine with the fast forward".
2. **T3 + T4, as T6b** (owner, 1 Dec 2026: "Mixture of T3 (1 day ahead buttons on left hand side) + time slider in
   T4. Preference is to be able to slide but can click ahead"; then "6b or 6a?", answered: T6b).
   - A skip moves exactly a day from the time shown ("same time tomorrow"), kept within a day of now; within ten minutes
     of now is live again. A skip at the end of the range is greyed out.
   - **The tape is foldable** (owner: "I don't like the fact it's always visible - should be foldable"). The clock is
     its button: a caret under or beside it flips, and the clock is tinted while the tape is open.
   - **A skip opens the tape** (owner: "Can the 1 day clicks open up the slider as well - seems weird that it has the
     same functionality as the clock but opens a different view"). Only the clock folds it.
   - The tape: 1 hour = 120 px, a mark every 15 minutes, **labelled in clock times** ("22:00", and the date at
     midnight) in the zone shown, a line at now, hatching beyond a day either side. Drag (mouse, finger, pen); keys:
     arrows 15 min, Page Up / Page Down 1 hour. A drag snaps to 5 minutes when let go; within ten minutes of now is live.
     Clock times rather than "hours from now": the away line already says how far from now ("3 h behind now"), so the
     marks say what it can't: the time you land on, and where yesterday ends.
   - UTC / Local sits beside the tape on wide bars and on its own line under it on narrow ones. The clock's date line
     shows the zone ("1 Dec · UTC") when the tape is folded.
3. **Back to live keeps the tape open** (owner, 1 Dec 2026: "Back to live - keep tape open. Agree"). Only the clock
   folds it, as with the skips.
4. **Every row starts folded, on every device** (owner, 1 Dec 2026: "Bands start folded - agree"). Rows push the globe
   up as before (D-065: nothing is drawn under the bar).
5. **Narrow bars** are laid out by the bar's own width (a container query at 560 px), so raised text behaves like a
   narrower screen: the clock goes onto two lines ("1 Dec · UTC" over "01:14:02"), the year and Speed's words go, the
   away line ("1 day behind now · estimated" and Back to live) takes a line of its own, and the gaps tighten.
6. Removed: the slider (`#sattrack-time-scrub`), the "Time controls" fold (`#sattrack-time-more`), the single zone
   button (`#sattrack-time-zone`, now `#sattrack-time-zone-utc` / `-local`), and PR #110's stopgap spacing.

## Evidence
- Mock-ups v1-v3, served locally, measured with Playwright at 360/390/412 px and 100/115/130% text (1 Dec 2026).
- The built bar, `tests/e2e/test_timebar.py` (CSS zoom stands in for Android's text size):

| Player row on one line | 100% text, live | 100%, NOT LIVE | 115%, live | 115%, NOT LIVE |
|---|---|---|---|---|
| 360 px | yes | yes | yes | **no**: needs ~300 px of ~275 (Speed wraps; strict xfail) |
| 390 px | yes | yes | yes | yes (about 4 px to spare) |
| 412 px (the owner's phone) | yes | yes | yes | yes |
| Laptop (1366 px), paused a day back | one line, ≤ 44 px tall | | | |

- Parity: dots drawn at +6 h (set by keys on the tape) and −24 h (two skips back) match the Python sgp4 library within
  7.3 m (limit 50 m), 170 objects.
- The tape's labels sit at their time's distance from the pointer (2 px a minute, within 3 px), in UTC and in
  Asia/Kolkata (UTC+5:30, where local whole hours sit half an hour off UTC's).

## Consequences
- Every control has an effect test and is listed in `BAR_CONTROLS` (no dead controls).
- A drag seeks at most once a frame; the viewer's fetches already collapse while time moves (D-065).
- 360 px phones with large text see Speed on a second line when not live (known, strict xfail naming the fix).
- The skip and play buttons are 31 px wide on the narrowest bars (36 px tall on touch screens).

## Revisit when
- Visitors don't find the tape (it opens from the clock or a skip only): consider a hint on first use or T6a's button.
- 360 px phones with raised text matter (analytics or reports): a shorter badge or clock for that width.
- The range grows beyond a day (D-020; pass prediction, Phase 7): the tape scales, but skips of a day may want a
  bigger step, and T5's exact-time field may come back.
- The phone bottom sheet (D-025) is built: the player row may belong in its peek.

## Related
D-065 (the bar, the time model), D-020 (range), D-052 (draw on demand), D-025 (phone sheet); PR #110 (stopgap);
roadmap 3.5, 3.15.
