# D-074 Plain HTTP is redirected to HTTPS inside the app (HSTS unchanged)

**Status:** Accepted (owner, 5 Dec 2026: "Happy to merge PRs 117 to 120") · **Date:** 2026-12-05 · **PRs:** this PR (`fix/https-redirect`)
**Component:** every request (`app/core/viewer.py`, registered by `register_viewer`) · **Tier:** light (one hook,
reversed by one PR; the hard-to-undo HSTS step is left to the owner)

## Context
Heroku's router ends TLS and passes every request to the app as plain HTTP, with the visitor's scheme in
`X-Forwarded-Proto`. It does not redirect HTTP to HTTPS itself, so the site is reachable over an unencrypted
connection. Checked 5 Dec 2026 with `curl -sI`:

| Address | Answer |
|---|---|
| `http://www.sattrackapp.com/` | `200 OK`, `Server: Heroku`, with `Strict-Transport-Security: max-age=86400` |
| `http://www.sattrackapp.com/satellites?x=1` | `200 OK` (same) |
| `https://www.sattrackapp.com/` | `200 OK`, `Strict-Transport-Security: max-age=86400` |
| `http://sattrackapp.com/`, `https://sattrackapp.com/` | `302 Found` to `https://www.sattrackapp.com`, `Server: Apache` (the domain's forwarding, not Heroku) |

Browsers ignore HSTS sent over HTTP, so D-041's header protects only someone who has already reached the HTTPS
site. D-041 says HSTS "is raised to a year once every host name is confirmed HTTPS-only"; `www` over HTTP is the gap.

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| **A. A `before_request` hook reading `X-Forwarded-Proto` (chosen)** | No dependency or Heroku setting; a few lines next to the other security headers; tested with the Flask test client | The app trusts the header, which is right only behind Heroku's router (the dyno takes no other traffic) | None affected; works for Dash callbacks and the data files |
| B. Flask-Talisman | Well known; redirect and headers in one | A new dependency that also sets HSTS and CSP, which D-041 already owns in `viewer.py` | Would need D-041's headers moved into it |
| C. `ProxyFix` then redirect on `request.scheme` | `request.url` and `url_for` become HTTPS everywhere | Two pieces for the same result; changes every generated URL, which nothing needs today | – |
| D. Do nothing; rely on HSTS | Nothing to build | First visits by `http://` (typed addresses, old links) stay on HTTP; HSTS can't start | Blocks D-041's HSTS step |

## Decision
Option A. On every request, flag or not (HTTPS is not part of the viewer): when `X-Forwarded-Proto` is `http`
(case-insensitive), answer with a redirect to `https://` + the same host + path + the query string exactly as sent.

- **301** for GET and HEAD: permanent, so browsers and search engines remember the HTTPS address.
- **308** for any other method (POST to `/_dash-update-component`): also permanent, but the browser must repeat the
  same method and body. After a 301 browsers may turn a POST into a GET, which would break a callback silently. In
  practice a Dash page loaded over HTTPS posts over HTTPS, so this only covers odd cases.
- No header (local runs, tests, `run_app_dev.py`) or `https`: the request goes on unchanged.

HSTS is **not** changed here: it stays `max-age=86400`, no `includeSubDomains`, no `preload` (D-041). D-041 doesn't
ask for the redirect and the raise together, and a long max-age is hard to undo. The proposed next step is below.

## Evidence
- `curl -sI` against the live site, 5 Dec 2026 (table above).
- `tests/app/test_app.py`: `http` gives 301 to the HTTPS address with path and query kept (percent-encoding as sent),
  HEAD gives 301, a POST to `/_dash-update-component` gives 308 and the callback does not run; `https`, `HTTPS` and
  no header are served (200) on `/`, `/_dash-layout` and `/data/objects.json`. Full `tests/app` passes.

## Consequences
- After the next deploy every `http://www.sattrackapp.com/...` address answers 301 to HTTPS, so D-041's HSTS
  header then reaches every visitor on their first HTTPS response.
- The app trusts `X-Forwarded-Proto`. On Heroku only the router reaches the dyno, so a visitor can't use it to
  bypass the redirect (they would only be redirecting themselves).
- The apex `sattrackapp.com` is outside the app: the domain's forwarding already answers 302 to `https://www`.

## Revisit when
- The owner decides the HSTS step (D-041's trigger, now unblocked for `www`): proposed `max-age=31536000` after a
  week or so of the redirect live, still without `includeSubDomains` or `preload` until the apex forwarding is checked
  for HSTS too (it is a 302 today, served by Apache, not by the app).
- The app moves off Heroku or behind another proxy or CDN: check which header carries the scheme.
- The apex is moved to Heroku: the hook then covers it too.

## Related
D-041 (security headers, HSTS); roadmap 3.2.
