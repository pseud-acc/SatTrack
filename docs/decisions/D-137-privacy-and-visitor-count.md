> **Changed by D-139 (30 December 2026):** Google Analytics stays, and loads only for visitors who allow it. Totals go to S3 (option a).

# D-137 Google Analytics removed; a privacy page; a cookie-free visitor count, built but off until it has somewhere to save

**Status:** Proposed; the removal, the privacy page and the count were approved by the owner on 2026-12-30, the storage is
**Open** · **Date:** 2026-12-30 · **PRs:** this PR (`feature/privacy-visitor-count`)
**Component:** `run_app.py`, `app/core/page_shell.py`, `app/core/viewer.py`, `app/core/visit_count.py`, `app/core/old_cookies.py`,
`/privacy`, `gunicorn.conf.py` · **Tier:** light for the code (one PR undoes it); the storage changes infrastructure and needs the owner

## Context
D-094 (the site analytics plan, PR #175) decided to keep Google Analytics (GA) beside a new count for a few weeks, then remove it.
Measured on the live site on 30 Dec 2026: GA sets `_ga` cookies that last about 400 days, and the site has no notice, no choice and
no privacy page. The owner was offered a cookie-free count and a privacy page with GA removed in the same change, and said yes. This
replaces D-094's decision 1 and carries out its decision 4. D-094's other decisions (a self-hosted tool, named events, an internal
dashboard) are unchanged.

The count needs somewhere to save. Heroku's disk is wiped at every restart and the app's AWS user can only read `app/*`; the owner
has not approved a store, so nothing in AWS, Heroku, `infra/` or the workflows is changed here.

## Options
### When Google Analytics goes
| Option | For | Against |
|---|---|---|
| Keep GA until the count has run beside it (D-094) | An overlap to compare; no gap in the numbers | Cookies with no notice or choice for weeks more |
| Keep GA behind a consent banner | Lawful basis is clearer | A banner on every first visit; undercounts further (D-094) |
| **Remove it now** | The site sets no cookies at all, and can say so | No visitor numbers from the merge until a store is chosen; no overlap |

### Where the daily totals are saved (open)
All three keep the same thing: per day, page loads by kind of page and result, referring domains, browser classes and an estimate of
visitors. None ever holds an address, a User-Agent, a hash or the key.

| | (a) S3, write-only, one new prefix | (b) A scheduled job collects from a protected address | (c) A small database |
|---|---|---|---|
| Change needed | `infra/aws/sattrack-core.yaml`, below; a store of about 15 lines; the Heroku setting `SATTRACK_VISIT_COUNT=s3` | A new secret in Heroku and GitHub, a new route that checks it, a new hourly workflow, and still a private place to write (the pipeline role on a new S3 prefix), since this repo's workflow files and logs are public | `heroku addons:create heroku-postgresql:essential-0`, a database driver in the app, a table |
| Cost a month | About $0.05: 2 workers, a write every 10 minutes, 8,640 writes at $0.005 per 1,000; storage under $0.01 | $0 for the job (public repo), under $0.01 to store | $5 |
| Lost on a restart | Nothing on an orderly one (saved on the way out). A crash loses up to 10 minutes. Visitors on that day are split into two parts | Everything since the last visit by the job, up to an hour, at every deploy and Heroku's daily restart. One request reaches one worker, so the other worker's counts need sharing first | As (a) |
| Privacy | Totals in the private bucket. The app could add files there and read none back | The same totals, plus a public door that must be guarded | Totals with a second provider service, and its backups |
| Upkeep | None; the key is renewed as now | A secret to renew; GitHub pauses schedules on quiet repos | A database to upgrade; more memory in an app already over its limit |

**(a) exactly**, in `sattrack-core.yaml`:
1. `AppReaderUser`, a second statement: `Effect: Allow`, `Action: s3:PutObject`, `Resource: arn:...:${BucketName}/site_stats/*`. No read, list
   or delete.
2. Bucket policy, `DenyAppReaderOutsideAppPrefix`: `NotResource` becomes a list of `app/*` and `site_stats/*`; and one new statement denies that
   user everything but `s3:PutObject` on `site_stats/*`, and `s3:PutObject` on `app/*`, so the published data stays read-only.
3. Lifecycle, prefix `site_stats/`: superseded versions go after 1 day, since each file is rewritten through its day.

Files: `site_stats/daily/<date>/<part>.json`, where the part names one worker's run. A worker only rewrites its own file, so nothing is ever
read back, merged or locked by the app; whoever reads the numbers adds the parts up.

**Recommendation: (a).** It is the cheapest that works, needs no new service, secret or public address, and a leaked key could at worst add
junk files to one prefix. (c) becomes the better choice only if something else needs a database.

## Decision
1. **GA is removed** from every page, and the Content-Security-Policy now allows no other site for anything.
2. **Old `_ga` cookies are cleared.** A browser that still sends one gets it back expired, on `.sattrackapp.com`, with the next page. The site
   sends no other `Set-Cookie`. Delete `app/core/old_cookies.py` once 400 days have passed (after 3 February 2028).
3. **`/privacy`** says what is counted, kept in the browser, handled by the server and by Heroku, in plain words. It follows the count's setting,
   so it says nothing is counted while nothing is. It makes no legal claim.
4. **The count** (`app/core/visit_count.py`) sees page loads only, never crawlers, link previews, monitors or prefetches. The visitor's mark is
   one bit of a shared tally, picked by a hash keyed with a random key that lives in memory and is replaced each day; the hash is not kept.
   Memory is fixed at about 16 KB a worker plus short lists.
5. **Off unless `SATTRACK_VISIT_COUNT` names a store.** Only `memory` exists, for local runs and tests. Off, it adds nothing to a request.
6. **gunicorn's access log no longer holds the visitor.** Heroku's Python buildpack turns it on in a format with an address, the referring page and the
   User-Agent. It now has the method, path, status, size and time. Heroku's router log, which the app can't change, still has the address.

## Evidence
- [measured, 30 Dec 2026] A browser visiting 20 pages with this change: no cookie, no `Set-Cookie`, no request to another site
  (`tests/e2e/test_privacy.py`). What stays in the browser is exactly the five kinds of key listed on the page
  (`tests/app/test_privacy.py` reads every script).
- [measured, live] The app log had an address, referrer and User-Agent on each line (`heroku logs`). No log drain and no add-on. Heroku adds `NEL`,
  `Report-To` and `Reporting-Endpoints` headers that ask browsers to report 1% of successes and 10% of failures to `nel.heroku.com`.
- [measured, laptop] The count takes about 0.07 ms a page load; 20,000 made-up visitors were estimated within 2%.
- [verified: Heroku, HTTP routing] The router appends the address it saw to the right of `X-Forwarded-For`, so only the last entry is used.
  [verified: Heroku, Logging] Logplex keeps the latest 1,500 lines, about a week. Heroku says network reports follow Salesforce's privacy statement.
- [verified, 30 Dec 2026] Prices: S3 Standard in eu-west-1, $0.005 per 1,000 PUT and $0.023 per GB-month (AWS price list); Heroku Postgres
  Essential-0, $5 a month (Heroku Elements).
- **Not verified:** whether the Google Analytics property still holds data and for how long; whether Heroku's network reports can be turned off
  for one app; Heroku's log time limit to the day (its documentation is unclear).

## Consequences
- **No visitor numbers from the merge until a store is approved**, and none can be recovered later: visitors, pages, referring sites, countries
  and devices all stop. Search Console, if set up, still shows visits from Google Search.
- The count will never show countries, time on page, or pages reached by moving inside the site without a reload, and it undercounts
  people behind one address with the same browser.
- **Visitors are a range, not a number, while there are two workers.** Each has its own key, because sharing one means writing it somewhere.
  Page loads add up; the day's visitors lie between the larger worker's estimate and the sum. Settle this in the PR that adds the store.
- The access log can no longer tell one crawler from another. If that is needed for a while, change `access_log_format` for that while and
  say so on `/privacy`.
- A new `localStorage` key fails a test until it is on the page.
- The owner can delete the Google Analytics property, or keep it for its past figures.

## Revisit when
- The owner picks a store, or wants to: build it, set the setting, and check the page's "counted" text against it.
- The count runs and visitors on two workers differ by more than 20% from page loads per visitor on one: share the key in memory.
- The site adds accounts, payments, a saved watchlist or any third-party script: the privacy page and D-094's decision 7 reopen.
- Someone needs to object to being counted: consider leaving out browsers that send Global Privacy Control (Brave sends it by default, so it
  would hide part of the technical audience).
- 3 February 2028: remove the clearing of old cookies.

## Related
D-094 (the plan, PR #175; its decision 1 is replaced here), D-041 (the enforced policy), D-066 and D-121 (the footer), D-081 (the visitor's place
stays in the browser), D-132 (each page's first words). D-136 is taken by PR #285.
