"""The List tab's grid script only where it is used (owner, 18 Dec 2026; D-105).

Dash puts every component library's main bundle on every page. dash-ag-grid's is 1.2 MB (315 KB gzip), and only the
tracker's List tab uses it. So:

- `install(app)` takes dash-ag-grid's `<script>` out of every page Dash writes and leaves its address in
  `<meta name="st-grid-script">` instead (the fingerprinted URL Dash itself chose, so caching works as before).
- When the List tab is first opened, a clientside callback (`callback_table.py`) adds that script to the page and
  waits for it; only then does the server send the grid (`list-grid-slot`), so Dash never meets a component whose
  library isn't loaded. The site moves between pages without reloading, so loading on demand, not per page, is the
  only way the tracker is reached safely from any page.

The script comes from the app itself, so the CSP (`script-src 'self'`) allows it; nothing is evaluated.
"""
from __future__ import annotations

import html
import re

META_NAME = "st-grid-script"
GRID_SCRIPT = re.compile(r'<script src="([^"]*/_dash-component-suites/dash_ag_grid/dash_ag_grid\.[^"]*\.js)"></script>\s*')


def take_grid_script(page: str) -> str:
    """The page without dash-ag-grid's script tag, its address in a meta tag in the head instead. Unchanged when the
    page has no such tag."""
    found = GRID_SCRIPT.search(page)
    if not found:
        return page
    page = page[:found.start()] + page[found.end():]
    meta = f'<meta name="{META_NAME}" content="{html.escape(found.group(1), quote=True)}">'
    return page.replace("</head>", meta + "</head>", 1)


def install(app):
    """Serve every page of `app` without the grid's script (see the module docstring)."""
    original = app.interpolate_index

    def interpolate_index(**kwargs):
        return take_grid_script(original(**kwargs))

    app.interpolate_index = interpolate_index
