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

## Tools

- `pipeline/scripts/watch_fleet_sources.py`: new FCC rulings that name an operator we follow, and whether the words
  quoted in `app/config/fleet_facts.json` still stand on their pages. It changes nothing; it writes a report.
