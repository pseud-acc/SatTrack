"""Tests: .github/scripts/version_check.py, the check that a visible pull request sets its version and changelog
heading (D-089; pr.yml's `version` job). Pure functions on text, no git and no network."""
import importlib.util
import tomllib
from datetime import date
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / ".github" / "scripts" / "version_check.py"
spec = importlib.util.spec_from_file_location("version_check", SCRIPT)
vc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vc)

TODAY = date(2026, 12, 14)
OLD = "## [2.3.0] - 2026-12-12\n\n### Added\n- Passes\n\n## [2.2.0] - 2026-11-29\n\n### Fixed\n- A thing\n"


def changelog(version="2.4.0", when="2026-12-14", body="### Added\n- Something new\n", rest=OLD):
    return f"# Changelog\n\n## How versions work\n\nWords.\n\n## [{version}] - {when}\n\n{body}\n{rest}"


def run(branch="feature/x", reaches_app=True, base="2.3.0", version="2.4.0", text=None, lock=None, today=TODAY):
    return vc.check(branch, reaches_app, base, version, changelog() if text is None else text, lock=lock, today=today)


@pytest.mark.parametrize("branch, kind", [("feature/passes", "minor"), ("fix/typo", "patch"), ("major/links", "major"),
                                          ("chore/x", None), ("docs/x", None), ("refactor/x", None), ("test/x", None),
                                          ("dependabot/uv/app-1", None), ("features/x", None), ("my/feature/x", None),
                                          ("", None), (None, None)])
def test_only_three_prefixes_bump(branch, kind):
    assert vc.bump_kind(branch) == kind


def test_versions_parse_and_step():
    assert vc.parse_version("2.3.0") == (2, 3, 0) and vc.parse_version(" 10.0.12\n") == (10, 0, 12)
    for bad in ("2.3", "v2.3.0", "2.3.0rc1", "2.03.0", "", None, "2.3.0.1"):
        assert vc.parse_version(bad) is None, bad
    assert vc.next_version((2, 3, 4), "patch") == (2, 3, 5)
    assert vc.next_version((2, 3, 4), "minor") == (2, 4, 0)
    assert vc.next_version((2, 3, 4), "major") == (3, 0, 0)


@pytest.mark.parametrize("branch, version", [("feature/x", "2.4.0"), ("fix/x", "2.3.1"), ("major/x", "3.0.0")])
def test_the_right_step_with_its_heading_passes(branch, version):
    assert run(branch, version=version, text=changelog(version), lock=version) == (True, [], [])


@pytest.mark.parametrize("branch", ["chore/x", "docs/x", "refactor/x", "test/x", "dependabot/uv/app-1"])
def test_other_branches_need_no_version_whatever_the_files_say(branch):
    applies, errors, warnings = run(branch, version="2.3.0", text="## [Unreleased]\n")
    assert (applies, errors) == (False, []) and "no version needed" in warnings[0]


def test_a_feature_branch_that_reaches_no_app_file_needs_no_version():
    applies, errors, warnings = run("feature/pipeline-only", reaches_app=False, version="2.3.0", text=OLD)
    assert (applies, errors) == (False, []) and "nothing deploys" in warnings[0]


def test_a_missing_bump_fails_and_names_the_number_to_use():
    applies, errors, _ = run(version="2.3.0", text=OLD)
    assert applies and len(errors) == 2
    assert "still main's (2.3.0)" in errors[0] and "2.4.0" in errors[0]
    assert "top heading is `## [2.3.0] - 2026-12-12`" in errors[1] and "## [2.4.0]" in errors[1]


@pytest.mark.parametrize("branch, version", [("feature/x", "2.3.1"), ("feature/x", "2.5.0"), ("feature/x", "3.0.0"),
                                             ("fix/x", "2.4.0"), ("fix/x", "2.3.2"), ("major/x", "2.4.0"),
                                             ("feature/x", "2.2.0"), ("feature/x", "2.4"), ("feature/x", None)])
def test_the_wrong_step_fails(branch, version):
    _, errors, _ = run(branch, version=version, text=changelog(version or "2.4.0"))
    assert errors and "pyproject.toml's version" in errors[0]


def test_two_pull_requests_with_the_same_number_the_second_fails_once_main_has_moved():
    """Both took 2.4.0 from main at 2.3.0. The first merged; the second, updated to main, now compares with 2.4.0."""
    merged_first = changelog("2.4.0", "2026-12-13")
    _, errors, _ = run(base="2.4.0", version="2.4.0", text=merged_first)
    assert any("still main's (2.4.0)" in e and "2.5.0" in e for e in errors)
    rebumped = changelog("2.5.0", "2026-12-14", rest=merged_first.split("Words.\n\n")[1])
    assert run(base="2.4.0", version="2.5.0", text=rebumped) == (True, [], [])


def test_an_unreleased_heading_fails_wherever_it_is():
    for text in (changelog(body="### Added\n- New\n\n## [Unreleased]\n- Later\n"),
                 "## [Unreleased]\n\n- New\n\n" + changelog(), changelog() + "\n## Unreleased\n", changelog() + "\n### [unreleased]\n"):
        _, errors, _ = run(text=text)
        assert any("[Unreleased] heading" in e for e in errors), text
    # the word in a sentence is fine
    assert run(text=changelog(body="### Changed\n- There is no `[Unreleased]` section any more\n"))[1] == []


def test_the_top_heading_must_be_the_new_version_with_a_real_date_and_entries():
    assert "top heading is `## [2.3.0]" in run(text=OLD)[1][0]                                    # no new heading
    below = OLD.replace("## [2.2.0]", "## [2.4.0] - 2026-12-14\n- New\n\n## [2.2.0]")             # not at the top
    assert any("above every other version" in e for e in run(text=below)[1])
    for bad in ("2026-13-01", "2026-02-30", "14 Dec 2026", "2026-12-1", "TBD"):
        assert any("needs a real date" in e for e in run(text=changelog(when=bad))[1]), bad
    assert any("needs a real date" in e for e in run(text=changelog().replace("## [2.4.0] - 2026-12-14", "## [2.4.0]"))[1])
    assert any("no entries" in e for e in run(text=changelog(body="### Added\n"))[1])
    renamed = changelog(rest="## [2.2.0]" + OLD.split("## [2.2.0]")[1])               # 2.3.0's heading reused
    assert any("no longer has main's `## [2.3.0]`" in e for e in run(text=renamed)[1])


def test_the_date_is_the_merge_day_stale_dates_warn_and_impossible_ones_fail():
    assert run(text=changelog(when="2026-12-14")) == (True, [], [])
    applies, errors, warnings = run(text=changelog(when="2026-12-12"))                            # written two days ago
    assert applies and errors == [] and "day of the merge" in warnings[0]
    assert run(text=changelog(when="2026-12-15"))[1] == []                                        # tomorrow: time zones
    assert any("in the future" in e for e in run(text=changelog(when="2026-12-16"))[1])
    assert any("before the version below it" in e for e in run(text=changelog(when="2026-12-11"))[1])
    assert run(text=changelog(when="2026-12-12"), today=None) == (True, [], [])                   # no clock, no warning


def test_the_lockfile_must_carry_the_version():
    assert any("run `uv lock`" in e for e in run(lock="2.3.0")[1])
    assert run(lock="2.4.0")[1] == [] and run(lock=None)[1] == []
    assert vc.lock_version('[[package]]\nname = "dash"\nversion = "4.5.1"\n\n[[package]]\nname = "sattrack"\nversion = "2.4.0"\n') == "2.4.0"
    assert vc.lock_version("not toml [") is None and vc.project_version("[project]\nname = 'x'\n") is None


def test_windows_line_endings_read_the_same():
    assert run(text=changelog().replace("\n", "\r\n")) == (True, [], [])
    assert any("[Unreleased]" in e for e in run(text=(changelog() + "\n## [Unreleased]\n").replace("\n", "\r\n"))[1])


def test_main_reads_the_files_and_exits_0_or_1(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    base, head, log, lock = (tmp_path / n for n in ("base.toml", "pyproject.toml", "CHANGELOG.md", "uv.lock"))
    base.write_text('[project]\nname = "sattrack"\nversion = "2.3.0"\n', encoding="utf-8")
    head.write_text('[project]\nname = "sattrack"\nversion = "2.4.0"\n', encoding="utf-8")
    lock.write_text('[[package]]\nname = "sattrack"\nversion = "2.4.0"\n', encoding="utf-8")
    log.write_text(changelog(), encoding="utf-8")
    common = ["--base-pyproject", str(base), "--pyproject", str(head), "--changelog", str(log), "--lock", str(lock),
              "--today", "2026-12-14"]
    assert vc.main(["--branch", "feature/x", *common]) == 0
    assert "version check passed: 2.4.0 is the next minor number after main's 2.3.0" in capsys.readouterr().out
    assert vc.main(["--branch", "fix/x", *common]) == 1
    assert "FAIL: pyproject.toml's version is 2.4.0, but the next patch number" in capsys.readouterr().out
    assert vc.main(["--branch", "chore/x", *common]) == 0
    assert "version check skipped" in capsys.readouterr().out
    assert vc.main(["--branch", "feature/x", "--reaches-app", "false", *common]) == 0
    assert "nothing deploys" in capsys.readouterr().out
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert vc.main(["--branch", "fix/x", *common]) == 1
    assert "::error::pyproject.toml's version" in capsys.readouterr().out


def test_the_repo_itself_passes_as_a_feature_after_the_version_before():
    """The real files: CHANGELOG.md's top heading is pyproject.toml's version and nothing is Unreleased. Checked as a
    step from the heading below (a minor, patch or major step, whichever it was)."""
    version = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    found = vc.headings(text)
    assert found[0]["label"] == version and all(h["date"] for h in found)
    previous = vc.parse_version(found[1]["label"])
    branch = next(p for p, kind in vc.KINDS.items() if vc.next_version(previous, kind) == vc.parse_version(version)) + "x"
    lock = vc.lock_version((REPO_ROOT / "uv.lock").read_text(encoding="utf-8"))
    assert vc.check(branch, True, found[1]["label"], version, text, lock=lock, today=None) == (True, [], [])
