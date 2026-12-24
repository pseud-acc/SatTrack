"""The download controls shared by the Data pages' "Get this data" panel and each satellite page's "Get this
satellite's data" box (Data section round 5, then the owner, 24 Dec 2026: sectioned groups, one row of controls each):
the CSV | JSON switch, the "Your link" field with its copy button, and the closed "Use in code" block. The switch and
the copy buttons need the page's script (static/pages/fleets.js, satellite.js), so they start hidden; with no script
the download and the link are the CSV's.
"""
from __future__ import annotations

from html import escape as esc

ROUTE = "/data"

COPY_ICON = ('<svg class="dt-ico" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><rect x="8" y="8" width="12" '
             'height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg>')


def format_switch(prefix, has_json):
    """The CSV | JSON switch (one segmented control). It needs the script, so it starts hidden: with no script the
    download and the link are the CSV's."""
    if not has_json:
        return ""
    return (f'<div class="dt-seg" id="{prefix}-fmt" role="radiogroup" aria-label="File type" data-seg hidden>'
            f'<button type="button" role="radio" aria-checked="true" id="{prefix}-fmt-csv" data-fmt="csv">CSV</button>'
            f'<button type="button" role="radio" aria-checked="false" id="{prefix}-fmt-json" data-fmt="json">JSON</button></div>')


def link_field(prefix, csv_url, json_url):
    """"Your link": one read-only single-line field, cut off with an ellipsis (the whole address in its title and when
    copied), with one copy button at its right end. It follows the CSV | JSON switch."""
    alt = f' data-json="{esc(json_url)}" data-csv="{esc(csv_url)}"' if json_url else ""
    return (f'<div class="dt-field"><input class="dt-url" id="{prefix}-link" type="text" readonly value="{esc(csv_url)}" '
            f'title="{esc(csv_url)}" aria-label="Your link"{alt}>'
            f'<button type="button" class="dt-iconbtn" id="{prefix}-link-copy" data-copy="{esc(csv_url)}"{alt} hidden '
            f'aria-label="Copy link" title="Copy link">{COPY_ICON}</button></div>')


def code_block(prefix, name, csv_url, json_url):
    """"Use in code": a closed disclosure with the curl line for the address in the link field."""
    csv_code = f'curl --compressed -o {name}.csv "{csv_url}"'
    json_code = f'curl --compressed -o {name}.json "{json_url}"' if json_url else ""
    alt = f' data-csv="{esc(csv_code)}" data-json="{esc(json_code)}"' if json_url else ""
    return (f'<details class="dt-g dt-code" id="{prefix}-code-box"><summary id="{prefix}-code-open">Use in code</summary>'
            f'<pre class="dt-pre" id="{prefix}-code"{alt}><code>{esc(csv_code)}</code></pre>'
            f'<p class="dt-gsmall"><button type="button" class="dt-btn" id="{prefix}-code-copy" data-copy-from="{prefix}-code" hidden>'
            f'Copy</button><a class="dt-go" id="{prefix}-to-api" href="{ROUTE}/api">API guide →</a></p></details>')
