"""The shell of every page the server writes in full, without Dash (D-062, moved here by D-120).

Two kinds of page use it: the page per object (/satellite/<SATCAT number>, app/core/satellite_page.py) and the Fleets
section (/fleets, /fleets/<slug>, app/core/fleet_pages.py). D-062's revisit trigger "a second kind of server-written
page" fired with the Fleets section, so the head, the top bar and the cached HTML response live here, once.

- The head carries the same analytics snippet as the Dash pages, byte for byte (so the Content-Security-Policy hash
  covers it), the app's own stylesheets (assets/*.css, each with a content version) and one page script from
  static/pages/.
- The top bar is the Dash bar's twin (owner, 23 Dec 2026: the menus must not change between pages): the same sections,
  menus, entries and ids, drawn from the one definition both use (app/layouts/layout_navbar.py bar_model), the same
  search box (assets/13_topsearch.js, which needs no Dash) and the same "Data updated" time. Each menu is a <details>
  (opens with no script; static/pages/bar.js closes the others, and closes on Escape or a click outside).
- html_response(): a page's bytes with a strong ETag and "Cache-Control: no-cache", answering 304 when the browser
  already holds the same bytes.
"""
import hashlib
import html
import re
from pathlib import Path

from flask import Response
from werkzeug.http import parse_etags

SITE = "https://www.sattrackapp.com"      # the canonical host (the card's share links use the same one)
REPO_ROOT = Path(__file__).resolve().parents[2]
PAGES = REPO_ROOT / "static" / "pages"     # one script per kind of page, served at /static/pages/<name>
TRACKER = "/sat_visualisation"

# The scripts every server-written page loads besides its own: the bar's menus and the top search box (the Dash pages
# load the same search script from assets/)
BAR_SCRIPTS = (("/static/pages/bar.js", PAGES / "bar.js"),
               ("/assets/13_topsearch.js", REPO_ROOT / "assets" / "13_topsearch.js"))


def _versioned(url, path):
    return f"{url}?v={hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]}"


class Shell:
    """Everything around the content: the head (the same analytics snippet and stylesheets as the app's other pages)
    and the top bar, written as plain links. Built once; the bar's "Data updated" time is filled in per page, so it
    follows a data reload (D-069). script: the page script under static/pages/ that document() adds unless told
    another."""

    def __init__(self, app, script="satellite.js"):
        # the snippet exactly as run_app.py's index_string has it, so the page's Content-Security-Policy hash covers it
        found = re.search(r"<head>(.*?)\{%metas%\}", app.index_string, flags=re.S)
        self.analytics = found.group(1).strip() if found else ""
        assets = Path(app.config.assets_folder)
        base = app.get_asset_url("")
        self.css = "".join(f'<link rel="stylesheet" href="{html.escape(_versioned(base + p.name, p))}">'
                           for p in sorted(assets.glob("*.css")))
        self.default_script = script
        self._scripts = {}
        self.bar_scripts = "".join(f'<script src="{html.escape(_versioned(url, path))}" defer></script>'
                                   for url, path in BAR_SCRIPTS)

    @property
    def script(self):
        """The default page script's tag (kept as an attribute for D-062's callers)."""
        return self.script_tag(self.default_script)

    def script_tag(self, name):
        if name not in self._scripts:
            self._scripts[name] = (f'<script src="{html.escape(_versioned("/static/pages/" + name, PAGES / name))}" '
                                   'defer></script>')
        return self._scripts[name]

    def topbar(self, current=None):
        """The bar, drawn per page from the data in use (its menus follow a data reload, D-069). current: the id of
        the section the page belongs to (e.g. "nav-fleets"), marked as the Dash bar marks its own."""
        from app.layouts.layout_navbar import bar_html, data_freshness
        fresh = data_freshness()
        return ('<nav class="st-topbar navbar navbar-expand-md navbar-dark bg-primary sticky-top">'
                '<div class="st-topbar-inner container-fluid">'
                '<a href="/" class="st-brand navbar-brand nav-link" id="nav-home"><span class="st-mark" aria-hidden="true">'
                '</span>SatTrack</a>'
                '<div id="top-search" class="st-topsearch" data-src="/data/search.json"></div>'
                '<button type="button" class="st-toggler navbar-toggler collapsed" id="navbar-toggler" '
                'aria-controls="navbar-collapse" aria-expanded="false" aria-label="Toggle navigation">'
                '<span class="navbar-toggler-icon"></span></button>'
                '<div class="navbar-collapse collapse" id="navbar-collapse"><div class="st-nav navbar-nav">'
                + bar_html(current) + "</div></div>"
                + (f'<span class="st-fresh d-none d-md-inline-flex" id="nav-freshness"><span class="st-dot" '
                   f'aria-hidden="true"></span>{html.escape(fresh)}</span>' if fresh else "")
                + "</div></nav>")

    def document(self, title, body, description=None, canonical=None, index=True, script=None, current=None):
        esc = html.escape
        meta = [f"<title>{esc(title)}</title>"]
        if description:
            meta.append(f'<meta name="description" content="{esc(description)}">')
        if canonical:
            meta.append(f'<link rel="canonical" href="{esc(canonical)}">')
            meta.append(f'<meta property="og:type" content="website"><meta property="og:site_name" content="SatTrack">'
                        f'<meta property="og:title" content="{esc(title)}">'
                        f'<meta property="og:description" content="{esc(description or "")}">'
                        f'<meta property="og:url" content="{esc(canonical)}">')
        if not index:
            meta.append('<meta name="robots" content="noindex">')
        return ('<!DOCTYPE html>\n<html lang="en" data-bs-theme="dark"><head>'
                f'{self.analytics}<meta charset="UTF-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1, shrink-to-fit=no">'
                f'{"".join(meta)}<link rel="icon" type="image/x-icon" href="/_favicon.ico">{self.css}</head>'
                f'<body>{self.topbar(current)}{body}{self.bar_scripts}{self.script_tag(script or self.default_script)}</body></html>')


def html_response(text, if_none_match=None, status=200, mimetype="text/html", extra_headers=None):
    """A written page as a Response: a 404 (or any status other than 200) as it is; a 200 with a strong ETag of its
    bytes and "Cache-Control: no-cache" (the browser asks again each time and gets a 304 while nothing changed)."""
    body = text.encode("utf-8") if isinstance(text, str) else text
    if status != 200:
        return Response(body, status=status, mimetype=mimetype)
    etag = hashlib.sha256(body).hexdigest()[:32]
    headers = {"ETag": f'"{etag}"', "Cache-Control": "no-cache", **(extra_headers or {})}
    if if_none_match and parse_etags(if_none_match).contains_weak(etag):
        return Response(status=304, headers=headers)
    return Response(body, status=200, mimetype=mimetype, headers=headers)
