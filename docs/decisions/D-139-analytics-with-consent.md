# D-139 Google Analytics only after a yes, beside our own cookie-free count

**Status:** Accepted, 2026-12-30 (owner: "go for C - google analytics tracks things that we cant"). Applying the AWS and Heroku changes is a separate yes.
**Date:** 2026-12-30 · **PRs:** this PR (`feature/analytics-choice`); #290 removed Google Analytics, #294 undid that
**Component:** `assets/12_analytics_choice.js`, `/privacy`, `app/core/visit_count.py`, `gunicorn.conf.py`, `infra/aws/sattrack-core.yaml` · **Tier:** full (privacy, infrastructure)
**Replaces:** decisions 1 (Google Analytics removed) and 2 (old cookies cleared by the server) of D-137. The rest of D-137 stands.

## Options
| Option | For | Against |
|---|---|---|
| A. Our count only (D-137) | No question to answer, no cookies, nearly everyone counted | No countries, time on page or returning visitors |
| B. Google Analytics after a yes | Those three, for people who agree | A question on the first visit; many say no, so its totals are far too low |
| **C. Both** | Reliable totals, and detail from those who agree | The question, and Google on the privacy page |
| A notice while Google Analytics already runs | Nobody is lost | Not a choice: UK and EU rules ask for agreement first. Whether it could use the UK's statistics exception is disputed (D-094) |

## Decision
1. **Nothing from Google before "Allow".** One script holds the tag. A strip under the menu asks (owner's pick over a corner card, which
   hid the tracker's time controls on phones). Both buttons look the same, and nothing on the page waits for an answer.
2. **A no is kept**, stops the tag and deletes `_ga` cookies. `/privacy` has the same two buttons. Global Privacy Control counts as a no, unasked.
3. **Google sees page addresses without `?` or `#`.** A Passes link can hold a place. Google signals and ad personalisation are off.
4. **The tag loads only on sattrackapp.com**, so previews and tests can't add visits.
5. **Google's hosts are back in the security policy on every page.** A header can't follow a choice kept in the browser; the script decides.
6. **Our count saves to S3**, `site_stats/daily/<date>/<part>.json`. The app can add files there and nothing else. The pipeline can read them.
7. **The day's tally outlives a worker.** The app restarts its worker when new data arrives, which would have counted the day's visitors again each time.
   gunicorn's own process now holds the key and tally in memory. They are still never written down. A deploy or Heroku's daily restart starts a new
   `boot`, so that day's visitors lie between the largest boot's figure and the sum.

## To switch the count on, after merging
1. Deploy `infra/aws/sattrack-core.yaml` (preview the change set first).
2. Set `SATTRACK_VISIT_COUNT=s3` on Heroku. The privacy page's words follow the setting.
3. Check that a file appears under `site_stats/daily/`, and that the app's key still can't write to `app/`.

## Consequences
- The two sources won't agree: one counts page loads for everyone, the other only people who said yes and don't block it.
- From #294 going live until this does, Google Analytics runs without asking, as it did before 2.49.0.
- Estimated cost of the count: $0.02 to $0.05 a month (D-137's prices; one worker, a write at most every 10 minutes).

## Not verified
- What share of visitors will say yes.
- That Google's own page-view listener always uses the shortened address when a page changes without a reload. The first page view does (tested with a
  stand-in for Google's script). Check in Google's DebugView after release.
- The policy change hasn't been run against AWS.

## Revisit when
- Fewer than about 1 in 5 visitors say yes: the question may cost more than the detail is worth.
- The site adds accounts, payments or another outside script.

## Related
D-094, D-137, D-069 (the worker's restart), D-041 (the security policy).
