"""The private visits dashboard: one self-contained page from the site's own daily totals (D-137, D-139, D-141).

The app saves its totals to site_stats/daily/<date>/<part>.json (app/core/visit_count.py). After each committed run
sattrack_state.py calls publish(), which reads them and writes reports/visits.html. Only the bucket's owner can open it.

By hand, from the newest totals, without waiting for a run (an AWS login that can read the bucket):
  python infra/state/visits_page.py            build it and open it in the browser
  python infra/state/visits_page.py --out F    build it into F

Rules:
- Whole days only (UTC). Today is given as "so far", never compared.
- A view is a page that was shown: redirects and errors are not views. Pages that weren't found are counted apart.
- A day's visitors are a range. Each `boot` (the life of the app's memory) has one running estimate, so the largest boot
  is the least there can have been and the sum of the boots the most.
- A file that can't be read or isn't in the expected shape is left out and counted; it never stops the page.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

PREFIX = "site_stats/daily/"
KEY = "reports/visits.html"
DAYS = 180          # the longest range (90 days) and the one before it
HERE = Path(__file__).resolve().parent
FONT = HERE.parents[1] / "assets" / "fonts" / "ibm-plex-sans-latin-wght-normal.woff2"
NAME = re.compile(re.escape(PREFIX) + r"(\d{4}-\d{2}-\d{2})/[0-9a-f]+\.json")

# The page groups of visit_count.page_group(), in the words of the site's menus. One that isn't here shows its address.
PAGES = {
    "/": "Front page", "/sat_visualisation": "Live tracker", "/passes": "Passes over me", "/events": "Events (retired)",
    "/launches": "Launches: the entry page", "/re-entries": "Re-entries: the entry page",
    "/events/launches": "Launches: coming up, and single launches",
    "/events/launches/every": "Launches: every launch", "/events/launches/rockets": "Launches: rockets and failures",
    "/events/reentries/soon": "Re-entries: coming down soon",
    "/events/reentries/history": "Re-entries: re-entered objects", "/events/reentries": "Re-entries: one object",
    "/explore/reentries": "Re-entries: in numbers", "/events/close-passes": "Close passes",
    "/events/orbit-changes": "Orbit changes", "/events/orbit-history": "Orbit history", "/explore": "In orbit",
    "/satellite/*": "Satellite pages", "/fleets": "Fleets", "/fleets/*": "Fleet pages", "/data": "Data and API",
    "/data/*": "Data pages", "/radio": "Satellite radio", "/radio/*": "Satellite radio pages", "/sources": "Sources",
    "/what-satellites-do": "What satellites do", "/what-satellites-do/*": "What satellites do: one use",
    "/for": "Who it's for", "/for/*": "Who it's for: one guide", "/faq": "Questions", "/about": "About", "/privacy": "Privacy", "other": "Any other address"}
SOURCES = {"none": "No referring site", "this site": "SatTrack's own pages", "other": "Any other site"}


def page_name(group):
    if group in PAGES:
        return PAGES[group]
    if group.startswith("/explore/"):
        return "In orbit: " + group.removeprefix("/explore/").replace("-", " ")
    return group


def _count(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("not a count")
    return value


def read_totals(doc, day):
    """One file's totals, checked: a file in another shape raises."""
    if doc["date"] != day:
        raise ValueError("another day's file")
    return {"boot": str(doc["boot"]), "visitors": _count(doc["visitors"]),
            "pages": {str(p): {str(c): _count(n) for c, n in by.items()} for p, by in doc["pages"].items()},
            "referrers": {str(k): _count(n) for k, n in doc["referrers"].items()},
            "browsers": {str(k): _count(n) for k, n in doc["browsers"].items()},
            "events": {str(k): _count(n) for k, n in doc.get("events", {}).items()}}


def load(client, bucket, today, days=DAYS):
    """{date: [totals of each part]} for the last `days` days and today, and how many files were left out."""
    first = (today - timedelta(days=days)).isoformat()
    keys = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=PREFIX, StartAfter=PREFIX + first):
        keys += [(m[1], o["Key"]) for o in page.get("Contents", []) if (m := NAME.fullmatch(o["Key"])) and m[1] <= today.isoformat()]

    def one(item):
        day, key = item
        body = client.get_object(Bucket=bucket, Key=key)["Body"].read()   # a failed read stops the build: the last page stays
        try:
            return day, read_totals(json.loads(body), day)
        except (KeyError, TypeError, ValueError, AttributeError):
            return day, None

    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(one, keys))
    out = defaultdict(list)
    for day, totals in found:
        if totals:
            out[day].append(totals)
    return dict(out), sum(t is None for _, t in found)


def _shown(parts):
    return sum(by.get("2xx", 0) for t in parts for by in t["pages"].values())


def summarise(by_day, today, left_out=0, now=None):
    """What the page draws: a list per name, one number per whole day from the first day counted to yesterday."""
    past = sorted(d for d in by_day if d < today.isoformat())
    dates = []
    if past:
        d = date.fromisoformat(past[0])
        while d < today:
            dates.append(d.isoformat())
            d += timedelta(days=1)
    at = {d: i for i, d in enumerate(dates)}
    lists = {k: defaultdict(lambda: [0] * len(dates)) for k in ("pages", "sources", "devices", "events")}
    low, high, missing, failed = ([0] * len(dates) for _ in range(4))
    for day in past:
        i, boots = at[day], defaultdict(int)
        for t in by_day[day]:
            boots[t["boot"]] = max(boots[t["boot"]], t["visitors"])
            for group, by in t["pages"].items():
                if by.get("2xx"):
                    lists["pages"][page_name(group)][i] += by["2xx"]
                missing[i] += by.get("4xx", 0)
                failed[i] += by.get("5xx", 0)
            for kind, names in (("referrers", "sources"), ("browsers", "devices"), ("events", "events")):
                for name, n in t[kind].items():
                    lists[names][SOURCES.get(name, name) if names == "sources" else name][i] += n
        low[i], high[i] = max(boots.values()), sum(boots.values())
    so_far = by_day.get(today.isoformat(), [])
    return {"dates": dates, "low": low, "high": high, "missing": missing, "failed": failed,
            "today": {"date": today.isoformat(), "views": _shown(so_far)} if so_far else None,
            "left_out": left_out, "updated": (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%MZ"),
            **{k: [{"n": n, "v": v} for n, v in sorted(got.items())] for k, got in lists.items()}}


def render(data):
    """The page. Names reach it as data only: "<" is escaped here, and the script writes them as text."""
    font = base64.b64encode(FONT.read_bytes()).decode() if FONT.exists() else ""
    page = (HERE / "visits_page.html").read_text(encoding="utf-8")
    return page.replace("__FONT__", font).replace("__DATA__", json.dumps(data, separators=(",", ":")).replace("<", "\\u003c"))


def build(client, bucket, now=None):
    now = now or datetime.now(timezone.utc)
    by_day, left_out = load(client, bucket, now.date())
    return render(summarise(by_day, now.date(), left_out, now)), sum(map(len, by_day.values())), left_out


def publish(client, bucket, log=print, now=None):
    """Build the page and put it in the bucket. Before anything has been counted there is no page. Never raises: a run
    that has committed its data must not fail for this, and the last page stays."""
    try:
        page, files, left_out = build(client, bucket, now)
        if not files:
            return log("visits page: nothing counted yet")
        client.put_object(Bucket=bucket, Key=KEY, Body=page.encode(), ContentType="text/html; charset=utf-8")
        log(f"uploaded {KEY} ({len(page):,} characters, {files} files of totals{f', {left_out} left out' if left_out else ''})")
    except Exception as exc:  # noqa: BLE001 - its type only: this log is public
        log(f"WARNING: visits page not updated ({type(exc).__name__}) - the last one stays")


def main():
    ap = argparse.ArgumentParser(description="Build the private visits dashboard from the newest totals")
    ap.add_argument("--out", type=Path, help="write it here instead of opening it")
    args = ap.parse_args()
    import boto3
    session = boto3.Session()
    region = session.region_name or "eu-west-1"
    bucket = os.environ.get("SATTRACK_S3_BUCKET")
    if not bucket:   # the stack knows its own bucket
        stack = session.client("cloudformation", region_name=region).describe_stacks(StackName="sattrack-core")["Stacks"][0]
        bucket = next(p["ParameterValue"] for p in stack["Parameters"] if p["ParameterKey"] == "BucketName")
    page, files, _ = build(session.client("s3", region_name=region), bucket)
    if not files:
        sys.exit("Nothing has been counted yet.")
    out = args.out or Path(tempfile.gettempdir()) / "sattrack-visits.html"
    out.write_text(page, encoding="utf-8")
    print(out)
    if not args.out:
        import webbrowser
        webbrowser.open(out.resolve().as_uri())


if __name__ == "__main__":
    main()
