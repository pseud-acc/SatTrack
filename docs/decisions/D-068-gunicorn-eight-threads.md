# D-068 Eight threads per gunicorn worker, so slow downloads cannot fill a worker

**Status:** Accepted (owner, 29 Nov 2026: "Yes - raise small PR on threads to 8.") · **Date:** 2026-11-29 ·
**PRs:** this PR (`fix/gunicorn-threads-8`)
**Component:** `Procfile` (gunicorn `--threads`) · **Tier:** light (one setting, reversed by one line)
**Amends D-012** (which chose `--threads 4`). D-067 is held for the orbit-class decision under discussion.

## Context
PR #105's first CI run failed the "app / Heroku build" check: during the check's 4 slow downloads, `/_dash-layout`
answered in 0.0016 s and `/_dash-dependencies` got no answer in 20 s (`000 20.002196`). No worker restarted or ran
out of memory. The re-run passed (both pages in about 0.001 s).

gunicorn runs 2 workers (`WEB_CONCURRENCY` on the 512 MB dyno) of 4 threads. Each worker accepts connections from the
shared socket, so which worker gets each connection is not controlled. When all 4 slow downloads land on one worker,
its 4 threads are busy and any request that worker accepts waits in its queue while the other worker is idle. With
2 workers that is 2 of 16 placements, and the page request then reaches the full worker half the time: about one run
in sixteen. Production has the same exposure: four slow clients (e.g. phones on weak connections downloading the
`/data/*.json` files) on one worker stall the visitors routed to it.

## Options
| Option | For | Against |
|---|---|---|
| **`--threads 8`** | 4 slow clients can never fill a worker; threads share the worker's memory (a stack each, no copy of the data) | A worker still fills with 8 slow clients |
| Keep 4, retry the check | No change | Hides a real production stall; a flaky required check |
| More workers | Isolates more | Each worker holds its own copy of the data; 512 MB allows 2 (D-012) |
| An async worker class (gevent) | Many slow clients per worker | New dependency and monkey-patching under Dash; a larger change than the problem |

## Decision
`web: gunicorn run_app:server --threads 8`. The build check keeps 4 slow clients, now fewer than one worker's threads,
so it passes whatever the placement; a test ties the two numbers together.

## Evidence
`tests/app/test_data_files.py::test_one_worker_has_more_threads_than_the_build_checks_slow_clients` reads the
Procfile's `--threads` and counts the check's slow-client loop. CI's Heroku-identical build runs the slow-client check
with the new setting.

## Revisit when
- Memory per worker rises near the dyno's limit (threads add a little each), or
- slow downloads are seen holding workers in production logs, or larger data files are served (consider gevent or a
  CDN for `/data/*`).
