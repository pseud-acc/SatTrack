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

## Where the data is kept

Never in the repository, whatever its size (owner, 29 Dec 2026: "S3 should be the gold standard for any data storage/access"). An
exception needs the owner's yes first. The fleets' facts were once kept in the repository without it; D-136 closed that.

- Data a publisher offers is loaded by the pipeline.
- Data of our own, kept by hand or measured by a script run by hand, is a file in the bucket under `warehouse/reference/`, pinned in
  `pipeline/reference/files.json`. To change one:
  1. Edit a copy outside the repository and take its SHA-256.
  2. Open a pull request that changes `version` and `sha256` in the pin, and list every changed fact with its source in the description.
  3. Once it is approved, the admin uploads the file to its new address, then merges. Never overwrite an uploaded version.
- Small samples for the tests may stay in the repository.
- One exception, agreed by the owner on 2 Jan 2027: the finished sea-ice picture, `static/ice/sea-ice-march.png` (D-155). Not its source downloads.

## What a program may write, and what it may not

- Figures from the pipeline are worked out by code from the publishers' own files. No language model is used in the pipeline or the app.
- A fact taken from a document may be found and worded with a language model's help, but it is stored with its page, the exact words it
  rests on and a date, and it is reviewed in a pull request. It never goes from a model straight to the site.
- Where a publisher gives its own wording, such as GCAT's launch failure causes, it is shown as given, so it can update itself (owner, 28 Dec 2026).

## Tools

- `pipeline/scripts/watch_fleet_sources.py`, weekly by `.github/workflows/fleet-sources-watch.yml`: new FCC rulings that name an operator
  we follow, new company filings, and whether the words quoted in the `fleet_facts` dataset, and for plans in `satellite_stories`, still
  stand. It changes no fact; what is new goes to the GitHub issue labelled `fleet-sources`.
- `pipeline/ingestion/sattrack_ingest/fcc_notices.py`, inside the pipeline: US regulator (FCC) satellite requests, decisions and rulings, read by
  document number (D-140). Once it has caught up on 2026 it can take over the watcher's ruling check.
- `pipeline/ingestion/sattrack_ingest/fcc_icfs.py`, inside the pipeline: every US satellite filing with its status and dates, from the FCC's own
  filing system (D-146). How it gets here: the newest page every run, the older pages a few at a time (at most 6 requests a run). Kept fresh by:
  the newest three and a half months every run, the rest about every 15 days; a warning after 72 hours without an answer. If it stops: the last
  good copy stays and each filing shows when it was last read. Credit: "Source: FCC, International Communications Filing System (ICFS)". The
  FCC publishes no terms for this address, so a refusal is never worked around.
