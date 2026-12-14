# D-094 Site analytics: a cookieless count served from sattrackapp.com, a server-side baseline, an internal dashboard; Google Analytics kept for a few weeks, then removed

**Status:** Accepted (owner, 14 Dec 2026) for decisions 1 to 6 below; decision 7 (a review of the privacy page
wording) and the privacy of the dashboard on GitHub Pages are **Open** · **Date:** 2026-12-14 · **PRs:** this PR
(`docs/site-analytics-plan`), plan only; each phase is built in its own PR
**Component:** the page shell (`run_app.py` `app.index_string`), the server-rendered satellite pages
(`app/core/satellite_page.py`), the Content-Security-Policy (`app/core/viewer.py` `SHELL_THIRD_PARTIES`), a new
Flask hook for the page-load count, a new privacy page, a new scheduled workflow · **Tier:** light for the plan
(each phase is one PR and can be undone in one PR); the hosting of the self-hosted tool, which costs money every
month and holds the data, gets the full treatment in the PR that builds it (Phase 2)
**Roadmap:** 7.23

## Context
SatTrack measures visits with a plain Google Analytics 4 (GA4) snippet: the standard gtag.js tag with default
settings in the page shell (`run_app.py`) and on the server-rendered satellite pages. There are no custom events, so
nothing records which features people use. The enforced CSP (roadmap 3.6, PR #167) allows `www.googletagmanager.com`
and `*.google-analytics.com` / `*.analytics.google.com` for it. The site has no privacy page and no way to opt out
(no "privacy" or "cookie" text in `app/`, `assets/` or `static/pages/`, checked 14 Dec 2026).

The research note of 14 Dec 2026 (kept outside the repo; its findings and sources are summarised here) found the
numbers both too low and noisy, and a legal gap. Its marks are kept: **[verified]** checked on an official or
primary page; **[secondary]** law firms, vendors, blogs; **[unverified]** not confirmed, test before relying on it;
**[repo]** seen in the code.

**Too low.**
- About 27% of UK internet users block ads (GWI data in eyeo's 2026 report), 28.5% per Backlinko/DataReportal
  [secondary, survey-based]. Tech audiences block more: 26% on one tech site against 6-9% on lifestyle sites
  (Marko Saric, 2020); Plausible's own test found GA missing about 58% on a Hacker News/Reddit-driven site
  [secondary, vendor-authored, single sites; treat 58% as an upper bound].
- uBlock Origin's default lists and Brave's Shields block GA; Firefox blocks it in Strict mode and in private
  windows [secondary]. Safari caps script-set cookies such as `_ga` at 7 days, so a visitor returning after a week
  counts as new [secondary; current WebKit rules not rechecked].
- Working estimate: GA misses **roughly 20-40%** of real visitors, more on days when traffic comes from tech
  communities [estimate from the figures above; Phase 0 measures it].

**Noisy.**
- GA4's enhanced measurement counts a `page_view` on pushState, popState and replaceState [verified: GA Help
  9216061; GA4 single-page application guide]. Dash's `dcc.Link` navigation uses pushState, and
  `static/viewer/selection.js` and `static/passes/passes.js` call `history.replaceState` when a selection or a passes
  screen changes [repo], so feature use may be counted as extra page views [unverified: settle it in DebugView].
- Every page is titled "SatTrack" (`app.title`), and Dash's default `update_title` ("Updating...") is still on
  [repo], so reports by page title say nothing; GA may record "Updating..." [unverified for this app].
- GA drops known bots and cannot show how many [verified: GA Help 9888366]; bots that run scripts still get in.

**The legal gap (UK GDPR and PECR as amended by the Data (Use and Access) Act 2025).** The DUAA's changes to the
cookie rules came into force on 5 Feb 2026 [secondary: Clifford Chance]; the ICO says every stage of the Act is in
force [verified: ICO DUAA page] and published its final storage and access technologies guidance on 29 Apr 2026
[secondary: Hunton, Osborne Clarke, Brodies]. The new statistics exception lets analytics run without consent only
where, in the ICO's words [verified: ICO, "What are the exceptions?"], "the sole purpose ... is to ... collect
information for statistical purposes about how the service is used ... with a view to making improvements to the
service", with "clear and comprehensive information about the purpose" and "a simple means of objecting, free of
charge", and a provider that "must be a processor, not a joint controller". **SatTrack's GA set-up gives neither
the information nor the way to object**, so it does not meet the exception whatever else is true. Whether a
locked-down GA4 could ever meet it is disputed [secondary: conflicting commentary; legal judgement]. A consent
banner would make the undercount worse: Orbit Media found GA4 missed about 55.6% of traffic on sites with banners
[secondary, quoted by Plausible].

**Hosting.** The brief for this record said Eco. Heroku shows the live app on **Basic** (`heroku ps -a
sattrackapp`, 14 Dec 2026), which matches the roadmap's note that the owner moved it on 12 Dec 2026. Basic never
sleeps, so the Eco cold-start loss the research describes (people who give up before the page loads never run any
script [inference]) applies only if the app goes back to Eco, or if the self-hosted tool runs on an Eco dyno.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| Fix GA4 properly (titles, events, Consent Mode v2 and a banner) | Free; GA already installed | Does nothing about blockers; a banner lowers coverage further (above) and adds the kind of clutter the owner rejects; Consent Mode's modelling needs volumes a hobby site is unlikely to reach [secondary/unverified: about 1,000 consented and 1,000 refused events a day]; data goes to Google | Weak: conflicts with the project's habit of self-hosting what it loads (fonts and CSS, D-044) |
| Google server-side (Measurement Protocol, server-side GTM, Google tag gateway) | Recovers some blocked traffic; the gateway is supported by Google [verified: setup guide] | Measurement Protocol is "primarily designed to supplement, not replace" the browser tag [verified: MP docs]; a tagging server costs money; consent problem unchanged; disguised Google tracking looks worse on trust | Poor |
| **Cookieless, open-source analytics on a first-party path, plus a server-side page-load count as the baseline (hybrid)** | No cookies or device storage, so PECR's consent rule is generally not triggered and the statistics exception fits; served from sattrackapp.com, so domain blocklists miss it and the CSP needs no new host; the server count sees every full page load, blockers or not, and gives a measured coverage ratio | Two things to build; self-hosting is a server to run and patch; the server count cannot see in-page navigation | Strong: open source, deterministic, auditable; feature events tell which features to build next (Search or ask, the citable pages) |
| Server logs only (Heroku router logs) | Free, no script | Router lines have no User-Agent or Referer, so no bot filter or browser split; Logplex keeps only the last 1,500 lines, so a log drain is needed for history [verified: Heroku logging doc] | Useful for cold-start failures only |
| Cloudflare Web Analytics | Free | No custom events; Cloudflare says its beacon is blocked by common blockers, Brave and DuckDuckGo included [verified: CF FAQ]; closed source | Poor |

Among the cookieless tools [from the research's vendor table]: Plausible (cloud from about $9 a month for 10k page
views, or the free self-hosted Community Edition, AGPL), Umami (self-hosted, MIT, on Postgres; a free cloud tier
whose event cap is unverified), GoatCounter (free hosted "for reasonable public usage" or self-hosted; run by one
person; its event API is unverified), Fathom ($15 a month, no free plan [verified]), Simple Analytics (free plan
keeps one month only [verified]). The research's default was Plausible Cloud; the owner chose self-hosting
(decision 2).

## Decision
The owner approved the research's recommended hybrid plan on 14 Dec 2026: "happy with your recommendations for
tracking". The seven points put to the owner, with the answers:

1. **Google Analytics: keep it for an overlap, then remove it.** Owner: "Keep GA for a few weeks". GA stays while
   the new count runs beside it, and is removed (snippet, CSP hosts, tests that name them) once the replacement has
   run alongside it for a few weeks; the removal PR names the date. Until then GA needs the privacy page and an
   opt-out (Phase 1) and its Google signals and data-sharing settings turned off (Phase 0 check), because as
   installed it gives neither information nor a way to object.
2. **The tool: self-hosted, cookieless, with a regular dashboard.** Owner: "Self-hosted for now - can revisit
   later, but I want this data being surfaced in a dashboard regularly (e.g. some kind of scheduled workflow that
   will update a github pages html i can access easily)". So: a self-hosted cookieless tool, **Umami or GoatCounter**
   (Plausible Community Edition is also self-hostable and stays a candidate); the Phase 2 PR chooses between them
   with its own decision on hosting and monthly cost. Plus a scheduled GitHub Actions workflow that builds an HTML
   dashboard. Where that page lives is **open** (below): a GitHub Pages page on this public repo is public.
3. **Serve analytics from sattrackapp.com.** Owner: "Yes". The script and the event endpoint are served from a
   path on SatTrack's own domain (a Flask route that forwards to the tool and passes the real client address, or
   the tool behind the same host), so the CSP's `'self'` already covers them and no third-party host is added.
4. **Build the server-side, cookieless page-load counter.** Owner: "Yes". A Flask hook counts HTML document
   requests only (not `/_dash-*` callbacks, assets or `/static/vendor`): date, path group, status, referrer domain,
   a coarse browser class and a daily visitor hash, `sha256(daily salt + IP + User-Agent)`, with the salt rotated
   daily and never stored with the counts (Plausible's published method [verified: Plausible data policy]). A bot
   filter drops known crawler User-Agents, requests without `Accept-Language`, and health checks. Only daily
   aggregates are kept.
5. **Named feature events.** Owner: "Yes". About ten, named in plain words, documented in the repo, with no free
   text, no coordinates and no per-visitor browsing histories. The research's starting list (12 names, to be
   trimmed and fixed in the Phase 3 PR so trends stay comparable): `satellite_selected` (source: search, list or
   globe), `follow_on`, `orbit_on`, `ground_track_on`, `only_this_on`, `filter_applied` (filter name only),
   `list_tab_opened`, `csv_exported` (a row-count band), `passes_run` (country or region only, never coordinates),
   `reentry_viewed`, `fleet_opened`, `event_opened`. The list predates the look refresh (3.19), whose seven-tab menu
   may rename or move some of these controls; fix the names after it.
6. **Public dashboard: no, for now.** Owner: "Keep internal for now".
7. **A review of the privacy page wording: Open.** Owner: "Is this worthwhile considering other roadmap items".
   **Recommendation:** write the privacy page from the ICO's guidance (the statistics exception's conditions above)
   and the chosen tool's published data-policy wording, and do not pay for a legal review. For a free,
   non-commercial site with no cookies and aggregate-only data the risk is low and a paid review is not
   proportionate. Revisit if the site takes money, adds accounts or a stored watchlist (roadmap 7.18), or collects
   any personal data beyond the transient IP address and User-Agent the count uses.

**Open: the dashboard on GitHub Pages versus "keep internal".** Decision 2 asks for a GitHub Pages page; decision 6
asks for the numbers to stay internal. On this repo they conflict:
- `pseud-acc/SatTrack` is a public repo owned by a user account (`gh api`, 14 Dec 2026). GitHub says "To publish a
  GitHub Pages site privately, your organization must use GitHub Enterprise Cloud" [verified: GitHub Docs, "Changing
  the visibility of your GitHub Pages site", read 14 Dec 2026]. So anything this repo publishes to Pages is public.
- A path nobody links to is not private: the workflow that writes it is in the public repo, so the path is readable
  in the code.
- GitHub allows "one pages site per repository" [verified: GitHub Docs, "About GitHub Pages"], and that site is the
  dbt docs (`.github/workflows/docs.yml`, which uploads the whole site as one Pages artifact on each push to
  `pipeline/transform/**`). A second workflow deploying to Pages would very likely replace the docs site [inference
  from how `actions/deploy-pages` publishes one artifact; not tested], so a Pages dashboard has to be built into the
  same artifact as the docs.
- Scheduled workflow logs on a public repo are public, so the workflow must not print the numbers.

Options for the owner (the Phase 4 PR builds whichever is chosen):
| Option | For | Against |
|---|---|---|
| A. Aggregate-only page on the existing Pages site (e.g. `/stats/`), built in the docs workflow | Exactly "a github pages html i can access easily"; daily totals, top pages, feature counts and the coverage ratio carry no personal data | Public, so it reverses decision 6; the numbers become a public statement about traffic |
| B. Same page, password-encrypted in the browser (a static page that decrypts with a passphrase) | Stays on Pages, one bookmark | The encrypted file is public; only as strong as the passphrase; adds a library to vet |
| C. **HTML written to the private S3 bucket** (a new `site_stats/` prefix) by the scheduled workflow, opened from the AWS console or a short-lived signed link (recommended until decision 6 changes) | Really private; uses the bucket and OIDC role the pipeline already has | Not GitHub Pages; one more click to open; needs a role and bucket-policy change (infra, owner's go-ahead) |
| D. The self-hosted tool's own login-protected dashboard, with the scheduled page holding only what the tool cannot show (coverage ratio, server counts) | Internal by default, no extra build for most charts | Two places to look; the tool's login is one more credential to renew |

Recommendation: **C now, A later** if the owner decides to make the numbers public (the research noted a public
dashboard would make the numbers visibly trustworthy). Kept open until the owner chooses.

## Evidence
- [repo, 14 Dec 2026, origin/main at #171] the gtag snippet with default `config` in `run_app.py`
  `app.index_string`; the GA hosts in `app/core/viewer.py` `SHELL_THIRD_PARTIES` and the CSP tests
  (`tests/app/test_viewer.py`, `tests/app/test_satellite_page.py`, `tests/e2e/test_passes.py`); `app.title =
  "SatTrack"` in `app/layouts/layout_sat_visualisations.py`; no privacy or cookie text in the app.
- [measured] Heroku dyno type Basic (`heroku ps -a sattrackapp`, 14 Dec 2026). Repo public, owner type User (`gh
  api repos/pseud-acc/SatTrack`, 14 Dec 2026).
- Sources (from the research note, 14 Dec 2026): GA4 SPA guide
  (developers.google.com/analytics/devguides/collection/ga4/single-page-applications); enhanced measurement
  (support.google.com/analytics/answer/9216061); bot exclusion (support.google.com/analytics/answer/9888366);
  Measurement Protocol (developers.google.com/analytics/devguides/collection/protocol/ga4); Google tag gateway
  (developers.google.com/tag-platform/tag-manager/gateway/setup-guide); ICO, "What are the exceptions?"
  (ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/guidance-on-the-use-of-storage-and-access-technologies/what-are-the-exceptions/);
  ICO on the DUAA
  (ico.org.uk/about-the-ico/what-we-do/legislation-we-cover/data-use-and-access-act-2025/the-data-use-and-access-act-2025-what-does-it-mean-for-organisations);
  GOV.UK DUAA commencement (gov.uk/guidance/data-use-and-access-act-2025-plans-for-commencement); commentary from
  Clifford Chance, Hunton, Osborne Clarke and Brodies; eyeo 2026 ad-blocking report; Backlinko; markosaric.com;
  plausible.io/blog/google-analytics-adblockers-missing-data; simplyexplained.com; Brave's blocking policy wiki;
  Mozilla ETP support; simoahava.com and digital.gov on Safari ITP; plausible.io/data-policy and
  plausible.io/docs/proxy/introduction; docs.umami.is; goatcounter.com; Cloudflare Web Analytics FAQ;
  usefathom.com/pricing; simpleanalytics.com/pricing; Heroku logging and Eco dyno docs (devcenter.heroku.com).
- GitHub Pages: docs.github.com, "Changing the visibility of your GitHub Pages site" and "About GitHub Pages", read
  14 Dec 2026.
- **Not verified** (test or check before relying on it): whether a replaceState that does not change the URL fires
  a GA `page_view`; whether GA records "Updating..." titles for SatTrack; Consent Mode's modelling thresholds;
  Umami Cloud's free-tier cap, current Plausible prices beyond the homepage figure, GoatCounter's event API;
  current WebKit cookie rules; whether a locked-down GA4 could meet the statistics exception; whether a second
  Pages deployment replaces the docs site; who can download Actions artifacts from a public repo (so artifacts are
  not proposed as a private store).

## Consequences
- **Phases, each one PR** (sizes and order in roadmap 7.23): Phase 0 measure the gap (GA DebugView check, the
  server count beside GA for 1-2 weeks); Phase 1 the privacy page with an opt-out, real page titles, `update_title`
  off; Phase 2 the self-hosted tool on a first-party path; Phase 3 the feature events; Phase 4 the scheduled
  dashboard and a weekly coverage ratio (analytics visitors divided by server-counted visitors) with an alert when
  it drops sharply; then GA removed after the overlap.
- **CSP:** none needed for the first-party path. Removing GA takes its three hosts out of `SHELL_THIRD_PARTIES` and
  out of the CSP tests in the same PR.
- **The opt-out** must stop both GA (during the overlap) and the new tool. Keeping the visitor's choice in the
  browser is storage on the device, but for honouring an objection [judgement: strictly necessary; confirm in the
  Phase 1 PR against the ICO guidance].
- **The page-load count across two gunicorn workers:** the daily salt must be the same in both workers and through
  a restart within the day, yet never stored with the counts. The Phase 0 PR designs this, and where the daily
  aggregates live: the app reads S3 with a read-only key today, so writing aggregates needs a new write-scoped
  credential or prefix, or the self-hosted tool's database. Either is an infra change for the owner's go-ahead.
- **Self-hosting costs money and time:** a server or second app plus a database, patched by the owner. If it runs
  on a Heroku Eco dyno it sleeps, and beacons sent while it wakes may be lost; Phase 2 decides the host and its
  monthly cost.
- **The scheduled workflow** needs read access to the tool's API (a GitHub secret) and to the aggregates; it must
  print no numbers in its public log; actions pinned to full SHAs per the repo's rules; workflow and infra changes
  proposed in the PR, applied only with the owner's go-ahead.
- **Who it serves.** Kids and casual visitors get no banner, no cookies and nothing to dismiss. Analysts and
  journalists get a site whose privacy statement is short and true. The owner gets numbers that say which features
  are used, to steer the roadmap (Search or ask, the citable pages, passes), with a measured figure for how much the
  analytics misses.
- Not in the roadmap's hour totals; sizes are first estimates.

## Revisit when
- The self-hosted tool needs patching or restarting more often than every 14 days (the repo's limit for anything
  needing a human), or costs more each month than Plausible Cloud would: reconsider a hosted tool (the owner: "can
  revisit later").
- The owner decides the numbers may be public: move the dashboard to option A.
- The site takes money, adds accounts or a stored watchlist (7.18), or collects any personal data: reopen
  decision 7 (a privacy review) and this record.
- The coverage ratio of the new tool sits well below the server count (say under 85%) for more than two weeks:
  the first-party path is being blocked or broken; investigate before trusting the dashboard.
- The ICO's guidance on the statistics exception changes, or a regulator comments on analytics like SatTrack's.
- The app moves back to Eco: cold-start losses return; add Heroku router-log H12/H20 counts to the dashboard.
- The look refresh (3.19) changes the controls the feature events name: rename before launch, not after.

## Related
D-041 and roadmap 3.6 (the enforced CSP); D-044 (self-hosted fonts and CSS); D-089 (versions: the Phase 1 privacy
page is visible, so it takes a version); D-008 and the pipeline's OIDC role (the private bucket for option C);
roadmap 3.19 (look refresh), 7.18 (watchlist, accounts), Phase 6 (Search or ask), 7.16 (citable pages); roadmap 7.23.
