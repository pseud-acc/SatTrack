# Data hygiene: every feature with a new source

Owner's rule, 28 Dec 2026: a feature that needs new data isn't finished until each source behind it is written down and
either made part of the pipeline or watched, so that nothing on the site quietly goes stale.

## Before the owner sees the feature

1. **List every pull.** Each file, page or API used, including one-off scripts for mock-ups: address, what was taken,
   when, how, and what the publisher allows.
2. **Say how fast it changes.** Every run, monthly, on an event (a ruling, a contract), or never.
3. **Give each one verdict:**
   - *Pipeline*: it changes and can be read by a program. Load it with a freshness check, and keep the last good copy when it fails.
   - *Watched*: it needs a person to read it, but a program can tell when it changed. Add it to a watcher that reports.
   - *Fixed*: history that can't change. Keep the source, the quoted words and the date.
   - *By hand*: it changes and no program can tell. Give it a date to recheck by, shown in the run report. Use this last.
4. **Say what visitors see when it's old:** the date it was read, or nothing. Never an old figure shown as today's.
5. **Put the table in the pull request** and in the feature's decision record.

A site that refuses automated reads is never worked around. It is listed as not watched, or a source that allows it is used.

## What a program may write, and what it may not

- Figures from the pipeline are worked out by code from the publishers' own files. No language model is used in the pipeline or the app.
- A fact taken from a document may be found and worded with a language model's help, but it is stored with its page, the exact words it
  rests on and a date, and it is reviewed in a pull request. It never goes from a model straight to the site.
- Where a publisher gives its own wording, such as GCAT's launch failure causes, it is shown as given, so it can update itself (owner, 28 Dec 2026).

## Tools

- `pipeline/scripts/watch_fleet_sources.py`, weekly by `.github/workflows/fleet-sources-watch.yml`: new FCC rulings that name an operator
  we follow, new company filings, and whether the words quoted in `app/config/fleet_facts.json` still stand. It changes no fact; what is new
  goes to the GitHub issue labelled `fleet-sources`.
- `pipeline/ingestion/sattrack_ingest/fcc_notices.py`, inside the pipeline: US regulator (FCC) satellite requests, decisions and rulings, read by
  document number (D-140). Once it has caught up on 2026 it can take over the watcher's ruling check.
