"""The page footer (D-066): which SatTrack this is, on every page, linked to the changelog.

"SatTrack v2.2.0 · build 44b7c7b · 29 Nov 2026". The version is pyproject.toml's, set by each visible pull request (D-089); the build is the commit
the deploy was made from and its date (app/core/version.py). Without a build stamp (a working copy) it shows the
version alone.
"""
from dash import html

from app.core.version import CHANGELOG_URL, app_version, build, version_line


def create_footer():
    stamp = build()
    return html.Footer(
        html.A(f"SatTrack {version_line(app_version(), stamp)}", href=CHANGELOG_URL, target="_blank",
               rel="noopener noreferrer", id="app-version", title="What changed in each version",
               **({"data-commit": stamp["commit"]} if stamp else {})),
        className="st-footer", id="app-footer")
