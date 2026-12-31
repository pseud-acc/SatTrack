"""The page footer on every page: the site's links and which SatTrack this is (D-066).

The links (minimalist redesign, D-121; owner, 23 Dec 2026): Sources, FAQ, About, Privacy (D-137), Data definitions, Changelog and
Report a problem, moved here from the top bar's Data and Site info menus (app/layouts/layout_navbar.py FOOTER_LINKS,
the one list both the Dash pages and the server-written pages draw).

The version line: "SatTrack v2.2.0 · build 44b7c7b · 29 Nov 2026". The version is pyproject.toml's, set by each
visible pull request (D-089); the build is the commit the deploy was made from and its date (app/core/version.py).
Without a build stamp (a working copy) it shows the version alone.
"""
from html import escape

from dash import dcc, html

from app.core.version import CHANGELOG_URL, app_version, build, version_line


def _links():
    from app.layouts.layout_navbar import FOOTER_LINKS
    return FOOTER_LINKS


def create_footer():
    stamp = build()
    from app.layouts.layout_navbar import SERVER_PAGES
    links = [html.A(label, href=href, id=ident, target="_blank", rel="noopener noreferrer") if new_tab
             else html.A(label, href=href, id=ident) if href in SERVER_PAGES   # a full page load
             else dcc.Link(label, href=href, id=ident) for ident, label, href, new_tab in _links()]
    return html.Footer([
        html.Nav(links, className="st-footer-links", **{"aria-label": "Site"}),
        html.A(f"SatTrack {version_line(app_version(), stamp)}", href=CHANGELOG_URL, target="_blank",
               rel="noopener noreferrer", id="app-version", title="What changed in each version",
               **({"data-commit": stamp["commit"]} if stamp else {})),
    ], className="st-footer", id="app-footer")


def footer_html():
    """The same footer for a page the server writes in full (app/core/page_shell.py)."""
    stamp = build()
    links = "".join(f'<a id="{escape(i)}" href="{escape(href)}"'
                    + (' target="_blank" rel="noopener noreferrer"' if new_tab else "") + f">{escape(label)}</a>"
                    for i, label, href, new_tab in _links())
    commit = f' data-commit="{escape(stamp["commit"])}"' if stamp else ""
    return (f'<footer class="st-footer" id="app-footer"><nav class="st-footer-links" aria-label="Site">{links}</nav>'
            f'<a href="{escape(CHANGELOG_URL)}" target="_blank" rel="noopener noreferrer" id="app-version" '
            f'title="What changed in each version"{commit}>SatTrack {escape(version_line(app_version(), stamp))}</a>'
            '</footer>')
