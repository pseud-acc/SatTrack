"""Does a pull request that changes what visitors see set its version and changelog heading? (D-089)

Every merge of app files to main deploys at once, so each visible pull request sets its own version: `feature/` the
next minor number, `fix/` the next patch number, `major/` the next major number, counted from the version on main.
CHANGELOG.md's "How versions work" is the rule; this script is the check, called by version-check.yml from pr.yml.

It applies when the branch starts with feature/, fix/ or major/ AND the pull request changes files that reach the app
(changed-files.yml's `reaches_app`, merge.yml's deploy rule). Any other pull request passes with a line saying why.
It then fails unless:
  (a) pyproject.toml's version is exactly the next number for the prefix after main's (and uv.lock carries it);
  (b) the first `## [...]` heading of CHANGELOG.md is `## [that version] - YYYY-MM-DD` with a real date, not earlier
      than the heading below it and not after tomorrow, with at least one entry, and main's version still has its
      heading;
  (c) CHANGELOG.md has no `[Unreleased]` heading;
  (d) the `## Maintenance` list, if there is one, is well formed: one section, below every version heading, each
      line `- YYYY-MM-DD: what`, newest first.
The Maintenance list is where pull requests WITHOUT a version leave a dated line. It is never a version heading: it
cannot be the "top heading" of (b) and does not stand in for main's. Whether a pull request without a version added
its line is not checked.
A date that is not today's is a warning, never a failure: the date is the merge day, and a pull request may be
checked days before it merges.

Pure functions, no network. Locally:

    git show origin/main:pyproject.toml > /tmp/base.toml
    python .github/scripts/version_check.py --branch "$(git branch --show-current)" --base-pyproject /tmp/base.toml
"""
import argparse
import os
import re
import sys
import tomllib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KINDS = {"feature/": "minor", "fix/": "patch", "major/": "major"}
HEADING = re.compile(r"^##[ \t]*\[(?P<label>[^\]]*)\](?P<rest>.*)$", re.M)
UNRELEASED = re.compile(r"^#{1,6}[ \t]*\[?[ \t]*unreleased\b", re.M | re.I)
SECTION = re.compile(r"^##[ \t]+\S.*$", re.M)                 # any second-level heading: ends a version's entries
MAINTENANCE = re.compile(r"^##[ \t]+Maintenance[ \t]*$", re.M | re.I)
MAINTENANCE_LINE = re.compile(r"[-*] (\d{4}-\d{2}-\d{2}): \S.*")
VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def bump_kind(branch):
    """ "minor", "patch" or "major" for a feature/, fix/ or major/ branch; None for any other."""
    return next((kind for prefix, kind in KINDS.items() if (branch or "").startswith(prefix)), None)


def parse_version(text):
    """(2, 3, 0) for "2.3.0"; None for anything that is not three plain numbers."""
    m = VERSION.fullmatch((text or "").strip())
    return tuple(int(part) for part in m.groups()) if m else None


def show(version):
    return ".".join(str(part) for part in version)


def next_version(base, kind):
    major, minor, patch = base
    return {"major": (major + 1, 0, 0), "minor": (major, minor + 1, 0), "patch": (major, minor, patch + 1)}[kind]


def project_version(pyproject_text):
    """`[project].version` of a pyproject.toml's text, or None."""
    try:
        return tomllib.loads(pyproject_text)["project"]["version"]
    except (tomllib.TOMLDecodeError, KeyError, TypeError):
        return None


def lock_version(lock_text, name="sattrack"):
    """The project's own version as uv.lock records it, or None."""
    try:
        return next((p.get("version") for p in tomllib.loads(lock_text).get("package", []) if p.get("name") == name), None)
    except tomllib.TOMLDecodeError:
        return None


def headings(changelog):
    """The changelog's `## [label] ...` headings in order: [{"label", "date" (a date or None), "line", "body"}]."""
    text = changelog.replace("\r\n", "\n")
    found = list(HEADING.finditer(text))
    out = []
    for i, m in enumerate(found):
        rest = re.fullmatch(r" - (\d{4}-\d{2}-\d{2})[ \t]*", m["rest"])
        try:
            when = date.fromisoformat(rest[1]) if rest else None
        except ValueError:
            when = None
        following = SECTION.search(text, m.end())   # the next heading of any kind, e.g. `## Maintenance`
        body = text[m.end():following.start() if following else len(text)]
        out.append({"label": m["label"].strip(), "date": when, "line": m[0].strip(), "body": body})
    return out


def maintenance_lines(changelog):
    """The Maintenance list's lines as [(date or None, text)], in file order; None when there is no such section."""
    text = changelog.replace("\r\n", "\n")
    start = MAINTENANCE.search(text)
    if not start:
        return None
    following = SECTION.search(text, start.end())
    out = []
    for line in text[start.end():following.start() if following else len(text)].split("\n"):
        if not re.match(r"[ \t]*[-*] ", line):
            continue
        m = MAINTENANCE_LINE.fullmatch(line.strip())
        try:
            out.append((date.fromisoformat(m[1]) if m else None, line.strip()))
        except ValueError:
            out.append((None, line.strip()))
    return out


def maintenance_problems(changelog):
    """What is wrong with the `## Maintenance` list, as messages; [] when it is fine or absent."""
    text = changelog.replace("\r\n", "\n")
    sections = list(MAINTENANCE.finditer(text))
    if not sections:
        return []
    problems = []
    if len(sections) > 1:
        problems.append("CHANGELOG.md has more than one `## Maintenance` section: keep one, at the end of the file")
    below = HEADING.search(text, sections[0].end())
    if below:
        problems.append(f"CHANGELOG.md has `{below[0].strip()}` below `## Maintenance`: version headings go above it, "
                        "newest at the top; Maintenance stays last")
    lines = maintenance_lines(changelog)
    for when, line in lines:
        if when is None:
            problems.append(f"CHANGELOG.md's Maintenance line `{line[:60]}` should read `- YYYY-MM-DD: what was done (#PR)` "
                            "with a real date")
    dates = [when for when, _ in lines if when]
    if dates != sorted(dates, reverse=True):
        problems.append("CHANGELOG.md's Maintenance list is not newest first: add new lines at its top")
    return problems


def check(branch, reaches_app, base_version, version, changelog, lock=None, today=None):
    """(applies, errors, warnings). `applies` is False when the pull request needs no version, with the reason as
    the only warning. `lock` is uv.lock's version of the project (None: not checked); `today` a date (None: the
    date's distance from today is not checked)."""
    kind = bump_kind(branch)
    if kind is None:
        return False, [], [f"branch '{branch}' is not feature/, fix/ or major/: no version needed"]
    if not reaches_app:
        return False, [], ["no changed file reaches the app (nothing deploys): no version needed"]

    errors, warnings = [], []
    base, new = parse_version(base_version), parse_version(version)
    if base is None:
        return True, [f"main's pyproject.toml version {base_version!r} is not x.y.z: cannot work out the next number"], []
    want = next_version(base, kind)
    prefix = branch.split("/")[0] + "/"

    # (a) the version
    if new is None:
        errors.append(f"pyproject.toml's version {version!r} is not x.y.z")
    elif new != want:
        if new == base:
            errors.append(f"pyproject.toml's version is still main's ({show(base)}). A {prefix} pull request sets the next "
                          f"{kind} number: {show(want)} (then run `uv lock`)")
        else:
            errors.append(f"pyproject.toml's version is {show(new)}, but the next {kind} number after main's {show(base)} "
                          f"is {show(want)}. If another pull request merged first, take {show(want)}")
    if lock is not None and lock != version:
        errors.append(f"uv.lock records version {lock}, pyproject.toml {version}: run `uv lock`")

    # (c) no Unreleased section
    if UNRELEASED.search(changelog.replace("\r\n", "\n")):
        errors.append("CHANGELOG.md has an [Unreleased] heading. Changes go live on merge: put the entries under a "
                      f"`## [{show(want)}] - YYYY-MM-DD` heading instead")

    # (b) the top heading
    found = headings(changelog)
    if not found:
        errors.append("CHANGELOG.md has no `## [x.y.z] - YYYY-MM-DD` heading")
        return True, errors, warnings
    top = found[0]
    if parse_version(top["label"]) != want:
        errors.append(f"CHANGELOG.md's top heading is `{top['line']}`; it should be `## [{show(want)}] - YYYY-MM-DD`, "
                      "above every other version")
    elif top["date"] is None:
        errors.append(f"CHANGELOG.md's top heading `{top['line']}` needs a real date: `## [{show(want)}] - YYYY-MM-DD`")
    else:
        earlier = next((h["date"] for h in found[1:] if h["date"]), None)
        if earlier and top["date"] < earlier:
            errors.append(f"CHANGELOG.md's top heading is dated {top['date']}, before the version below it ({earlier})")
        if today and top["date"] > today + timedelta(days=1):
            errors.append(f"CHANGELOG.md's top heading is dated {top['date']}, which is in the future (today is {today})")
        elif today and top["date"] != today:
            warnings.append(f"CHANGELOG.md's top heading is dated {top['date']} and today is {today}: the date is the "
                            "day of the merge, so set it in the last push before merging")
        if not re.search(r"^[ \t]*[-*] \S", top["body"], re.M):
            errors.append(f"CHANGELOG.md's `{top['line']}` has no entries under it")
    if parse_version(top["label"]) == want and not any(parse_version(h["label"]) == base for h in found[1:]):
        errors.append(f"CHANGELOG.md no longer has main's `## [{show(base)}]` heading below the new one: add a heading, "
                      "don't rename the last one")

    # (d) the Maintenance list, where pull requests without a version leave a line: well formed, never a version
    errors.extend(maintenance_problems(changelog))
    return True, errors, warnings


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--branch", required=True, help="the pull request's branch name, e.g. feature/passes")
    ap.add_argument("--base-pyproject", required=True, type=Path, help="main's pyproject.toml, saved to a file")
    ap.add_argument("--reaches-app", default="true", choices=("true", "false"),
                    help="does the pull request change files that reach the app? (changed-files.yml)")
    ap.add_argument("--pyproject", default=Path("pyproject.toml"), type=Path)
    ap.add_argument("--changelog", default=Path("CHANGELOG.md"), type=Path)
    ap.add_argument("--lock", default=Path("uv.lock"), type=Path, help="uv.lock; skipped when the file is missing")
    ap.add_argument("--today", type=date.fromisoformat, default=None, help="YYYY-MM-DD; default: today in UTC")
    args = ap.parse_args(argv)

    today = args.today or datetime.now(timezone.utc).date()
    read = lambda path: path.read_text(encoding="utf-8")
    lock = lock_version(read(args.lock)) if args.lock.is_file() else None
    applies, errors, warnings = check(
        args.branch, args.reaches_app == "true", project_version(read(args.base_pyproject)),
        project_version(read(args.pyproject)), read(args.changelog), lock=lock, today=today)

    in_actions = os.environ.get("GITHUB_ACTIONS") == "true"
    if not applies:
        print(f"version check skipped: {warnings[0]}")
        return 0
    for w in warnings:
        print(f"::warning::{w}" if in_actions else f"warning: {w}")
    for e in errors:
        print(f"::error::{e}" if in_actions else f"FAIL: {e}")
    if errors:
        print(f"version check failed ({len(errors)}). The rule is in CHANGELOG.md, \"How versions work\".")
        return 1
    print(f"version check passed: {project_version(read(args.pyproject))} is the next "
          f"{bump_kind(args.branch)} number after main's {project_version(read(args.base_pyproject))}, "
          "with its changelog heading")
    return 0


if __name__ == "__main__":
    sys.exit(main())
