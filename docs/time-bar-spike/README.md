# Time bar spike (roadmap 3.15 and 3.5's time controls)

Throwaway tooling and notes for the spike of 29 Nov 2026. The write-up is the proposed record
[`../decisions/D-065-globe-time-bar.md`](../decisions/D-065-globe-time-bar.md) and the draft pull request
"Spike: globe time bar". Nothing here is part of the app.

- `accuracy.py drift OLDER NEWER`: how far positions drift with time from the element epoch, from two published
  `objects.json.gz` exports of different days (no service is called).
- `accuracy.py interp ANY`: the cost of straight-line interpolation between worker samples at long steps.

The prototype itself is `static/viewer/timebar.js` (plus the time methods in `viewer.js` and the rules at the end of
`viewer.css`), loaded only when the tracker is opened with `?timebar=clock`, `?timebar=rates` or `?timebar=full`.
Its tests are `tests/e2e/test_timebar.py`; set `SATTRACK_SHOT_DIR` for screenshots and `SATTRACK_GPU=1` for the
play-speed measurement drawn by the machine's GPU.
