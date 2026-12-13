"""The version and build shown on every page (D-066, D-089).

Scope: the version is pyproject.toml's and matches the newest heading of CHANGELOG.md (so a pull request cannot set
it in one and forget the other) and the lockfile; the changelog has no [Unreleased] section and every version heading
carries a real date, newest first; the Maintenance list (work visitors would not notice, no versions) is one section
below every version heading with dated lines, newest first; the build stamp is read only when git has filled it
in, and git does fill it in when it archives the commit (which is how every deploy is made); the footer is on every
page, links to the changelog and never shows an unfilled placeholder.
"""
import io
import re
from datetime import date
import subprocess
import tarfile
import tomllib

import pytest

from _support import REPO_ROOT
from app.core.version import CHANGELOG_URL, app_version, build, parse_build, version_line

SHA = "44b7c7b2c146fce73f054beeb7e03fc00b7b8ff2"


def test_version_is_the_newest_changelog_heading_and_the_lockfile():
    version = app_version()
    assert re.fullmatch(r"\d+\.\d+\.\d+", version)
    assert tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"] == version
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    released = re.findall(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$", changelog, flags=re.M)
    # D-089: every heading in the list is a dated version; nothing waits under "Unreleased"
    assert len(released) == len(re.findall(r"^## \[", changelog, flags=re.M))
    assert not re.search(r"^#+\s*\[?unreleased", changelog, flags=re.M | re.I)
    dates = [date.fromisoformat(d) for _, d in released]
    assert dates == sorted(dates, reverse=True)
    assert released and released[0][0] == version
    assert [v for v, _ in released] == sorted((v for v, _ in released), key=lambda v: tuple(map(int, v.split("."))), reverse=True)
    lock = tomllib.loads((REPO_ROOT / "uv.lock").read_text(encoding="utf-8"))
    assert next(p["version"] for p in lock["package"] if p["name"] == "sattrack") == version


def test_maintenance_list_sits_below_the_versions_with_dated_lines_newest_first():
    """D-089: pull requests without a version leave one dated line under `## Maintenance`. It is the last section, so
    the top of the file is always the newest version and a reader of the versions stops before it."""
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    parts = re.split(r"^## Maintenance[ \t]*$", changelog, flags=re.M)
    assert len(parts) == 2, "one `## Maintenance` section"
    versions, maintenance = parts
    assert re.search(r"^## \[\d+\.\d+\.\d+\]", versions, flags=re.M) and not re.search(r"^## ", maintenance, flags=re.M)
    lines = [line for line in maintenance.splitlines() if line.startswith(("- ", "* "))]
    assert lines
    dates = []
    for line in lines:
        m = re.fullmatch(r"- (\d{4}-\d{2}-\d{2}): \S.*", line)
        assert m, line
        assert not re.search(r"\bv?\d+\.\d+\.\d+ - \d{4}", line), f"no version heading in a Maintenance line: {line}"
        dates.append(date.fromisoformat(m[1]))
    assert dates == sorted(dates, reverse=True)


def test_build_stamp_is_read_only_when_git_has_filled_it_in():
    assert parse_build(f"{SHA}\n2026-11-29T16:35:47+00:00\n") == {"commit": SHA, "short": "44b7c7b", "date": "29 Nov 2026"}
    assert parse_build(f"{SHA}\n2026-01-05T09:00:00-05:00\n")["date"] == "5 Jan 2026"
    for unfilled in ("$" + "Format:%H$\n$" + "Format:%cI$\n", "", SHA, f"{SHA}\nnot a date\n", f"{SHA[:12]}\n2026-11-29T16:35:47+00:00\n",
                     f"{SHA.upper()}\n2026-11-29T16:35:47+00:00\n", f"{SHA}\n2026-11-29T16:35:47+00:00\nextra\n"):
        assert parse_build(unfilled) is None, unfilled
    assert build(REPO_ROOT / "no-such-file.txt") is None


def test_version_line():
    stamp = parse_build(f"{SHA}\n2026-11-29T16:35:47+00:00\n")
    assert version_line("2.2.0", stamp) == "v2.2.0 · build 44b7c7b · 29 Nov 2026"
    assert version_line("2.2.0", None) == "v2.2.0"


def test_git_fills_the_stamp_in_when_it_archives_the_commit():
    """Every deploy sends `git archive HEAD`; .gitattributes marks the file export-subst. Skipped where there is no
    git history to archive (the Heroku-identical build check runs from an archive already)."""
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.strip()
        archive = subprocess.run(["git", "archive", "--format=tar", "HEAD", "app/build_info.txt"], cwd=REPO_ROOT,
                                 capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("no git checkout with app/build_info.txt committed")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        text = tar.extractfile("app/build_info.txt").read().decode("utf-8")
    stamp = parse_build(text)
    assert stamp is not None and stamp["commit"] == head, text
    assert "export-subst" in (REPO_ROOT / ".gitattributes").read_text(encoding="utf-8")


def walk(node):
    if isinstance(node, list):
        for child in node:
            yield from walk(child)
    elif isinstance(node, dict):
        yield node
        yield from walk(node.get("props", {}).get("children"))


def test_footer_is_on_every_page_and_links_to_the_changelog(client):
    """The footer is part of the page shell, outside the routed content, so every page carries it."""
    import json
    layout = json.loads(client.get("/_dash-layout").data)
    shell = [n.get("props", {}).get("id") for n in layout["props"]["children"]]
    assert shell.index("app-footer") > shell.index("page-content")
    link = next(n for n in walk(layout) if n.get("props", {}).get("id") == "app-version")
    assert link["props"]["href"] == CHANGELOG_URL and link["props"]["rel"] == "noopener noreferrer"
    text = link["props"]["children"]
    assert text.startswith(f"SatTrack v{app_version()}") and "$" not in text and "Format" not in text
    stamp = build()
    assert text == f"SatTrack {version_line(app_version(), stamp)}"
    assert link["props"].get("data-commit") == (stamp["commit"] if stamp else None)
