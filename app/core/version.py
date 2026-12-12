"""Which SatTrack this is: the version and the build (D-066, D-089).

- Version: `[project].version` in pyproject.toml, the number of the newest CHANGELOG.md heading (a test keeps the
  two in step). Every pull request that changes what visitors see or use sets the next one (D-089), so it is the
  version that is live; a deploy that changes nothing visible moves only the build.
- Build: the commit a deploy was made from and that commit's date. Every deploy sends `git archive HEAD`
  (.github/scripts/heroku_deploy.sh), and git fills in app/build_info.txt as it archives (`export-subst` in
  .gitattributes), so the stamp needs no build step, no Heroku setting and no network. In a working copy the file
  still holds its placeholders, and the build is unknown: the footer then shows the version alone.
"""
from __future__ import annotations

import re
import tomllib
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BUILD_INFO = REPO_ROOT / "app" / "build_info.txt"
CHANGELOG_URL = "https://github.com/pseud-acc/SatTrack/blob/main/CHANGELOG.md"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def app_version(pyproject: Path = REPO_ROOT / "pyproject.toml") -> str:
    """The version, e.g. "2.3.0"."""
    return tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"]


def parse_build(text: str) -> dict | None:
    """{"commit": 40 hex characters, "short": the first 7, "date": "29 Nov 2026"} from build_info.txt's two lines
    (commit, then its ISO 8601 date), or None when git has not filled them in or they are not what git writes."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) != 2 or not re.fullmatch(r"[0-9a-f]{40}", lines[0]):
        return None
    try:
        when = datetime.fromisoformat(lines[1])
    except ValueError:
        return None
    return {"commit": lines[0], "short": lines[0][:7], "date": f"{when.day} {MONTHS[when.month - 1]} {when.year}"}


def build(path: Path = BUILD_INFO) -> dict | None:
    try:
        return parse_build(path.read_text(encoding="utf-8"))
    except OSError:
        return None


def version_line(version: str | None = None, stamp: dict | None = None) -> str:
    """ "v2.2.0 · build 44b7c7b · 29 Nov 2026", or "v2.2.0" when the build is unknown."""
    version = version or app_version()
    return f"v{version} · build {stamp['short']} · {stamp['date']}" if stamp else f"v{version}"
