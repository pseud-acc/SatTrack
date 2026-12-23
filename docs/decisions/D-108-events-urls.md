# D-108 The Events pages live under /events/; the old /explore/ addresses redirect permanently

**Status:** Accepted; its menu bullet for `/events/reentries` superseded by [D-115](D-115-events-pages-light-events.md) · **Date:** 2026-12-19 · **PRs:** this PR (fix/events-urls)
**Component:** the router (`app/callbacks/callback_navbar.py`: `EVENT_VIEWS`, `moved_to`, `view_key`, `page_for`,
`section_for`; `run_app.py`: `redirect_moved_pages`, `display_page`) and every link to these pages · **Tier:** light
(contained: one rule in one place; the redirect can be kept indefinitely)

## Context
Re-entries began as an Explore view at `/explore/reentries` (D-075). The forecast pages were added under it as
`/explore/reentries/soon`, `/soon/<SATCAT number>` and `/history` (D-077), and Close passes (design round 19) was
added as `/explore/close-passes`. The menu chosen on 12 Dec 2026 split dated records (Events) from aggregates
(Explore), so most of these pages sat under an Explore address but in the Events menu. Orbit changes (#196) is being
built directly on `/events/`. Shared links and search engines already know the old addresses. The owner chose on
19 Dec 2026: "Move to /events/, redirect old".

## Options
| Option | For | Against | Fit with planned features |
|---|---|---|---|
| Leave the addresses as they are | No work; no redirect to keep | Address and menu disagree; each new Events page must pick a scheme | Orbit changes would be the odd one out on `/events/` |
| Only new Events pages under `/events/` | Old pages untouched | Two schemes in one menu, forever | Same mismatch, growing |
| **Move to `/events/`, permanent server redirect from the old addresses** (chosen) | One scheme matching the menus; old links and search entries keep working; search engines move their entries to the new address | A redirect rule to keep; one extra hop for old links | Orbit changes and later Events pages join `/events/` by adding a key |
| Move, with a client-side redirect in Dash | No server code | Search engines and link previews see a 200 page at the old address; the page draws twice | Weak for shared links |
| Move, temporary redirect (302/307) | Easy to undo | Search engines keep the old address | No reason to expect a move back |

## Decision
- New addresses: `/events/reentries` (Re-entries in numbers, or the D-075 view when no forecasts are published),
  `/events/reentries/soon`, `/events/reentries/soon/<SATCAT number>`, `/events/reentries/history`,
  `/events/close-passes`.
- `/explore/reentries[/anything]` and `/explore/close-passes[/anything]` answer with a permanent redirect before Dash
  renders (a Flask `before_request`, registered after the HTTPS redirect of D-074 so plain HTTP goes to HTTPS first):
  301 for GET and HEAD, 308 for other methods. The rest of the path, a trailing slash and the raw query string are
  kept; the browser carries the `#hash` over (RFC 9110 section 10.2.2, when the `Location` has none).
- The pages are still drawn by the Explore layout under the same view keys; `/events/<key>` serves only the keys in
  `EVENT_VIEWS` (`reentries`, `close-passes`); any other `/events/...` address shows the Explore summary, as an
  unknown `/explore/<view>` does.
- Menus: `/events/reentries` lights Explore (Re-entries in numbers is an aggregate, 12 Dec 2026); the other Events
  pages light Events.
- The internal fragment endpoints `/explore/fragment/...` are not pages and stay where they are.

## Evidence
19 Dec 2026, local run of `run_app.py` on `tests/app_data` (see the PR for the status codes); `tests/app/test_events_urls.py`
(redirects with sub-paths and query strings, HEAD and POST, HTTP to HTTPS first, other addresses untouched, new
addresses render, menus lit, no old address in the shell, any page, any Explore fragment, the sitemap or a shipped
source file); E2E: headless Chromium lands on the new address with the query and `#hash`
(`tests/e2e/test_explore_forecasts.py`, `tests/e2e/test_close_passes.py`).

## Consequences
- New Events pages go under `/events/` and add their key to `EVENT_VIEWS` (#196 for Orbit changes).
- The redirect has no end date; it costs one string check per request.
- Search engines replace the old entries with the new ones over time; the sitemap lists `/events/reentries`.

## Revisit when
- A page in `EVENT_VIEWS` moves between menus again (e.g. Re-entries in numbers moves into Events, or out of the
  `/events/reentries` tree). **Fired 22 Dec 2026:** every `/events/` page lights Events and says Events in its crumbs;
  see D-115.
- An Events index page at `/events` is wanted (today `/events` alone is the home page, like any unknown address).
  **Fired 22 Dec 2026:** the owner chose an Events page at `/events`; see D-112.
- Search Console shows the old addresses still getting traffic a year on, or none at all (then the rule could go).

## Related
D-074 (HTTPS redirect, same 301/308 rule), D-075, D-077, D-059 (Explore pages), #196 (Orbit changes on `/events/`).
