"""The shell of every page the server writes in full, without Dash (D-062, moved here by D-120).

Two kinds of page use it: the page per object (/satellite/<SATCAT number>, app/core/satellite_page.py) and the Fleets
section (/fleets, /fleets/<slug>, app/core/fleet_pages.py). D-062's revisit trigger "a second kind of server-written
page" fired with the Fleets section, so the head, the top bar and the cached HTML response live here, once.

- The head carries the same analytics snippet as the Dash pages, byte for byte (so the Content-Security-Policy hash
  covers it), the app's own stylesheets (assets/*.css, each with a content version) and one page script from
  static/pages/.
- The top bar is written as plain links. The Dash top bar (app/layouts/layout_navbar.py) is the other copy: a change to
  its links must be made in LINKS as well (D-062's consequence, unchanged).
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

# The top bar's links. Fleets follows the Tracker, as in the Dash bar (and in the owner's minimalist direction B,
# 23 Dec 2026)
LINKS = (("Overview", "/"), ("Tracker", TRACKER), ("Fleets", "/fleets"), ("Passes", "/passes"), ("Explore", "/explore"),
         ("Sources", "/sources"), ("FAQ", "/faq"), ("About", "/about"))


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
        self.bar = (
            '<nav class="st-topbar navbar navbar-expand-md navbar-dark sticky-top">'
            '<div class="st-topbar-inner container-fluid">'
            '<a class="st-brand navbar-brand" href="/"><span class="st-mark" aria-hidden="true"></span>SatTrack</a>'
            '<button type="button" class="st-toggler navbar-toggler" id="navbar-toggler" aria-controls="navbar-collapse" '
            'aria-expanded="false" aria-label="Toggle navigation"><span class="navbar-toggler-icon"></span></button>'
            '<div class="collapse navbar-collapse" id="navbar-collapse"><ul class="st-nav navbar-nav">'
            + "".join(f'<li class="nav-item"><a class="nav-link" href="{href}">{label}</a></li>' for label, href in LINKS)
            + "</ul></div>")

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
        from app.layouts.layout_navbar import data_freshness
        fresh = data_freshness()
        bar = self.bar
        if current:   # the section the page belongs to, marked for screen readers and styled as the Dash bar does
            bar = bar.replace(f'<a class="nav-link" href="{current}">', f'<a class="nav-link active" aria-current="page" href="{current}">', 1)
        return (bar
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
                f'<body>{self.topbar(current)}{body}{self.script_tag(script or self.default_script)}</body></html>')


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
