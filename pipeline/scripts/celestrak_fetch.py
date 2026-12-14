"""Download CelesTrak's GP group lists once, for analysis and local testing (run by .github/workflows/celestrak-fetch.yml).

    python pipeline/scripts/celestrak_fetch.py <out dir> [--groups a,b,c] [--pause 5]
    python pipeline/scripts/celestrak_fetch.py <out dir> --pages usage-policy.php     (pages only, no groups)
    python pipeline/scripts/celestrak_fetch.py <out dir> --pages "NORAD/elements/supplemental/sup-gp.php?FILE=x&FORMAT=json"

Lists the groups linked from CelesTrak's GP index page, then downloads each group once as CSV, in order, with a pause
between requests. Follows D-008 and CelesTrak's usage policy (updated 2026-11-16): any non-200 response, redirects included, or a
body that isn't CSV stops the whole run (no retries, no further requests); what was fetched so far is kept. Writes
index.html (the GP index page), <group>.csv per group and manifest.json
(source URLs, statuses, row counts, times). Standard library only (HTTP rules in sattrack_ingest/celestrak.py). Never run from a machine whose IP CelesTrak has
blocked; the workflow runs it on GitHub's runners.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))
# The HTTP rules live in the shared client (also used by the pipeline's constellation groups, D-026).
from sattrack_ingest.celestrak import (GROUP_URL, INDEX_URL, SITE, Refused, _open, check_csv,  # noqa: E402,F401
                                       groups_on_index)
from sattrack_ingest.celestrak import get as _get  # noqa: E402

USER_AGENT = "SatTrack-analysis/1.0 (+https://github.com/pseud-acc/SatTrack)"


def get(url: str, opener=_open) -> str:
    return _get(url, opener, user_agent=USER_AGENT)


# A page path: plain characters, or a SupGP download (plan 4.2) with its query string, e.g.
# NORAD/elements/supplemental/sup-gp.php?FILE=starlink&FORMAT=json . Nothing else may carry a query.
_PLAIN_PAGE = re.compile(r"[A-Za-z0-9_./-]+")
_SUPGP_PAGE = re.compile(r"NORAD/elements/supplemental/sup-gp\.php\?[A-Za-z0-9_=&-]+")


def _page_ok(page: str) -> bool:
    return ".." not in page and bool(_PLAIN_PAGE.fullmatch(page) or _SUPGP_PAGE.fullmatch(page))


def page_file_name(page: str) -> str:
    """A file name an artifact upload accepts (no ? or &): NORAD/elements/supplemental/sup-gp.php?FILE=x&FORMAT=json
    becomes NORAD_elements_supplemental_sup-gp.php__FILE-x_FORMAT-json."""
    return page.replace("/", "_").replace("?", "__").replace("&", "_").replace("=", "-")


class _Counted:
    """Wraps a response so the bytes on the wire (before gunzip) and two headers are recorded."""

    def __init__(self, response, seen: dict):
        self._r, self._seen = response, seen
        self.status = getattr(response, "status", 200)
        self.headers = getattr(response, "headers", None)
        if self.headers is not None:
            seen["content_encoding"] = self.headers.get("Content-Encoding")
            seen["last_modified"] = self.headers.get("Last-Modified")

    def read(self):
        body = self._r.read()
        self._seen["bytes"] = len(body)
        return body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        close = getattr(self._r, "close", None)
        if close:
            close()
        return False


def _counting(opener, seen: dict):
    return lambda request, timeout: _Counted(opener(request, timeout), seen)


def run(out: Path, wanted: list[str] | None, pause: float, opener=_open, sleep=time.sleep) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    manifest = {"index_url": INDEX_URL, "started_at": datetime.now(timezone.utc).isoformat(), "groups": [],
                "stopped": None}
    try:
        index_html = get(INDEX_URL, opener)
        (out / "index.html").write_text(index_html, encoding="utf-8")   # kept so the title parser can be checked
        listed = groups_on_index(index_html)
        manifest["groups_on_index"] = listed
        todo = [g for g in listed if wanted is None or g in wanted]
        manifest["not_on_index"] = sorted(set(wanted or []) - set(listed))
        for group in todo:
            sleep(pause)
            url = GROUP_URL.format(group=group)
            body = get(url, opener)
            rows = check_csv(body, url)
            (out / f"{group}.csv").write_text(body, encoding="utf-8")
            manifest["groups"].append({"group": group, "url": url, "rows": rows,
                                       "fetched_at": datetime.now(timezone.utc).isoformat()})
    except Refused as e:
        manifest["stopped"] = str(e)
    manifest["finished_at"] = datetime.now(timezone.utc).isoformat()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def save_pages(out: Path, pages: list[str], pause: float, opener=_open, sleep=time.sleep) -> dict:
    """Archive a few CelesTrak pages (e.g. the usage policy) as HTML, with the same stop-on-refusal rule."""
    out.mkdir(parents=True, exist_ok=True)
    manifest = {"pages": [], "stopped": None, "started_at": datetime.now(timezone.utc).isoformat()}
    try:
        for i, page in enumerate(pages):
            if not _page_ok(page):
                raise ValueError(f"bad page path: {page!r}")
            if i:
                sleep(pause)
            url = SITE + page
            seen: dict = {}
            body = get(url, _counting(opener, seen))
            name = page_file_name(page)
            (out / name).write_text(body, encoding="utf-8")
            manifest["pages"].append({"page": page, "url": url, "file": name, "bytes": len(body.encode()),
                                      "bytes_transferred": seen.get("bytes"),
                                      "content_encoding": seen.get("content_encoding"),
                                      "last_modified": seen.get("last_modified"),
                                      "fetched_at": datetime.now(timezone.utc).isoformat()})
    except Refused as e:
        manifest["stopped"] = str(e)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--groups", help="comma-separated group names; default: every group on the index page")
    parser.add_argument("--pause", type=float, default=5.0, help="seconds between requests (default 5)")
    parser.add_argument("--pages", help="comma-separated page paths under celestrak.org to archive instead of groups")
    args = parser.parse_args(argv)
    if args.pages:
        m = save_pages(args.out, [p.strip() for p in args.pages.split(",") if p.strip()], args.pause)
        print(f"{len(m['pages'])} pages; stopped: {m['stopped']}")
        return 1 if m["stopped"] else 0
    wanted = [g.strip() for g in args.groups.split(",") if g.strip()] if args.groups else None
    m = run(args.out, wanted, args.pause)
    print(f"{len(m['groups'])} groups, {sum(g['rows'] for g in m['groups'])} rows; stopped: {m['stopped']}")
    return 1 if m["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())
