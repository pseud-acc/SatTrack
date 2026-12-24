"""Renamed fleets keep their old addresses (D-120 decision 11; owner, 23 Dec 2026: "keep old addresses and redirect").

The fleet_names dataset (docs/app-data-contract.md, app/contracts/fleet_names.schema.json) lists every name each
constellation, satellite system and operator group has had, keyed by the code its publisher keeps when only the name
changes (CelesTrak's group code, GCAT's operator group code), with the fleet's current name on each record. The
pipeline fills it automatically, run after run (dim__fleet_group_name); nothing here is a hand list.

aliases() turns it into {old slug: the live Fleet}, which /fleets/<old slug> answers with a 301 to the current page.
The rules, so a redirect is always one hop and never wrong:
  * the old slug is made from the former name by the same rule as the live pages' slugs (slug_of);
  * a slug a live page has is never redirected: the fleet that has the name now wins (a reused name shows the fleet
    that carries it today, never a redirect away from it);
  * a fleet whose current name has no live page (no working satellite today, or the latest run did not see it) has no
    target, so its old addresses stay 404s;
  * a former name whose slug is the current slug (a change of case or punctuation) needs no redirect;
  * an old slug two fleets once had goes to the fleet that had it most recently (last_seen_at), then by code.
Targets are live pages and live slugs are never aliases, so there are no chains and no loops.
"""
from __future__ import annotations

import gzip
import json

NAME = "fleet_names"
SCHEMAS = {1}
KINDS = ("constellation", "system", "operator")


def load(dataset):
    """The dataset's records, or None when it is absent, unreadable, of an unknown schema or inconsistent: the section
    then redirects nothing (an old address is a 404, as before)."""
    try:
        doc = json.loads(gzip.decompress(dataset["gzip"]["body"]))
    except Exception:   # absent or unreadable: optional
        return None
    if not isinstance(doc, dict) or doc.get("dataset") != NAME or doc.get("schema") not in SCHEMAS:
        return None
    records = doc.get("records")
    if not isinstance(records, list) or doc.get("count") != len(records):
        return None
    try:
        if any(r["fleet_group_kind"] not in KINDS or not r["fleet_group_code"] or not r["fleet_group_name"]
               for r in records):
            return None
    except (KeyError, TypeError):
        return None
    return records


def aliases(records, live, slug_of):
    """{old slug: Fleet} from the fleet_names records. live: {(kind, name): Fleet} of every page the section serves;
    slug_of(kind, name): the slug the section gives that name."""
    live_slugs = {f.slug for f in live.values()}
    current = {}
    for r in records or []:
        if r.get("flag_current_name") == 1 and r.get("current_fleet_group_name"):
            current[(r["fleet_group_kind"], r["fleet_group_code"])] = r["current_fleet_group_name"]
    best = {}   # old slug: ((last_seen_at, code), Fleet); the most recent holder wins, ties by code
    for r in records or []:
        kind, code = r["fleet_group_kind"], r["fleet_group_code"]
        target = live.get((kind, current.get((kind, code))))
        if target is None or r.get("flag_current_name") == 1:
            continue
        old = slug_of(kind, r["fleet_group_name"])
        if not old or old in live_slugs or old == target.slug:
            continue
        rank = (str(r.get("last_seen_at") or ""), _desc(code))
        if old not in best or rank > best[old][0]:
            best[old] = (rank, target)
    return {old: target for old, (rank, target) in best.items()}


def _desc(text):
    """A sort key that orders strings in reverse, so the larger tuple prefers the smaller code on a tie."""
    return tuple(-ord(c) for c in text) + (1,)
