"""The shared pieces of the Explore pages' layout (D-109, the owner's picks of 22 Dec 2026).

Every Explore view page has the same head: breadcrumb, title, one sentence stating the page's main finding (computed
from the data when the page is drawn, never typed in), then a tab row, "Now" and "Over time", with a "Get this data"
button at the right end: it opens the Data section's page for the dataset behind the page, with the page's filter
already chosen (data_link). With an Over time tab it follows the tab (assets/09_explore.js). Under it, the clean-up rules every Now page
follows: at most one figures strip, panels whose title states the finding with the legend in their header, a one-line
caption, longer method text folded under "How this is counted", names in normal case, and hover figures on every row.

These are plain functions returning HTML with unprefixed class names: app/core/explore_render.render() prefixes every
class with "x-" (explore_render._prefix) so none can meet Bootstrap's. Names from the data are escaped here.

Over time (a later PR per page, D-109): register a function for a view key in OVER_TIME; page() then shows the two
tabs as buttons (assets/09_explore.js switches them) and draws the Over time pane. Until one is registered the page
shows only "Now", as a label, not a button: no control that does nothing (tests/e2e/test_production_controls.py).
"""
from __future__ import annotations

import html
import math
import re
from typing import Callable

esc = html.escape


def n(value) -> str:
    return f"{value:,}"


KINDS = {"w": "Working satellites", "i": "Inactive satellites", "r": "Rocket bodies", "d": "Debris"}

# The "Get this data" button at the end of the tab row (D-109; shown since the Data section shipped, v2.35.0): a link to
# a Data section page, /data/<dataset>, with only the count fields that page accepts as its query (data_pages.FACETS).
DATA_ROUTE = "/data"

# view key -> draw(agg) -> the Over time pane's HTML. Empty until the Over time PRs (D-109's build order).
OVER_TIME: dict[str, Callable[[dict], str]] = {}

DATA_ICON = ('<svg class="ico dataico" viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="4" width="17" height="16" rx="1.5"/>'
             '<path d="M3.5 9h17M3.5 14h17M9.5 9v11"/></svg>')


# ---------------------------------------------------------------- words
# Words kept in capitals however the catalogue writes them: acronyms that have vowels (an acronym without one, such as
# DMSP or PSLV, is kept by the rule below). Tokens with a digit are kept whole ("FENGYUN 1C" -> "Fengyun 1C", "CZ-6A").
ACRONYMS = frozenset({"NOAA", "ISS", "USA", "NASA", "ESA", "OPS", "GOES", "NOSS", "UK", "US", "USSR", "ASAT", "SES",
                      "ISRO", "JAXA", "CNES", "IRAS", "OAO", "OGO", "SAR", "EOS", "ERS", "ATS", "SL", "CZ"})
_VOWELS = set("AEIOUY")


def _word(part: str) -> str:
    if not part.isalpha() or not part.isupper() or len(part) == 1:
        return part   # already mixed case, a number or a single letter ("AGENA D")
    if part in ACRONYMS or not (set(part) & _VOWELS):
        return part
    return part[0] + part[1:].lower()


def normal_case(name: str | None) -> str:
    """A catalogue name in normal case: "FENGYUN 1C" -> "Fengyun 1C", "THOR ABLESTAR" -> "Thor Ablestar",
    "NOAA 16" and "CZ-6A" unchanged. A word already in mixed case is left as it is."""
    if not name:
        return ""
    out = []
    for token in name.split(" "):
        if any(ch.isdigit() for ch in token):
            out.append(token)
        else:
            out.append(re.sub(r"[A-Za-z]+", lambda m: _word(m.group(0)), token))
    return " ".join(out)


# Shorter names for the long organisations the data names as owners (presentation only; the links keep the data's name)
OWNER_SHORT = {"Russian Federation": "Russia", "European Space Agency": "ESA",
               "International Telecommunications Satellite Organization (Intelsat)": "Intelsat",
               "Orbital Telecommunications Satellite (Globalstar)": "Globalstar",
               "European Telecommunications Satellite Organization (Eutelsat)": "Eutelsat",
               "International Maritime Satellite Organization (Inmarsat)": "Inmarsat",
               "Société Européenne Des Satellites": "SES"}
_THE = ("United States", "United Kingdom", "Netherlands", "Philippines", "United Arab Emirates", "Czech Republic", "USSR")


def owner_label(name: str, start: bool = False) -> str:
    """An owner's name as a sentence uses it: "the United States", "Russia"; "The ..." at the start of a sentence."""
    short = OWNER_SHORT.get(name, name)
    if short in _THE:
        return ("The " if start else "the ") + short
    return short


def and_list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


_FRACTIONS = ((1, 2), (1, 3), (2, 3), (1, 4), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5), (1, 10), (9, 10))


def share_of(part: int, whole: int, noun: str, half: str | None = None) -> str:
    """A share in words, for a finding: "2 in 3 working satellites", "half of tracked objects", or "95% of working
    satellites" when no simple fraction is within two percentage points. A share above 50% and up to 55% reads "just
    over half of ..." (owner, 22 Dec 2026). half: the noun for the "half of" forms, when another reads better there
    ("everything in orbit")."""
    if whole <= 0:
        return f"none of the {noun}"
    s = part / whole
    if 0.5 < s <= 0.55:
        return f"just over half of {half or noun}"
    a, b = min(_FRACTIONS, key=lambda f: abs(s - f[0] / f[1]))
    if abs(s - a / b) <= 0.02:
        return f"half of {half or noun}" if (a, b) == (1, 2) else f"{a} in {b} {noun}"
    return f"{round(100 * s)}% of {noun}"


def pct(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 0


def sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


# ---------------------------------------------------------------- the page head and its tabs
def data_link(available, dataset: str, **filters: str) -> str:
    """The escaped address of a Data section page with these filters chosen, e.g. /data/objects?operational_status=
    Inactive; "" when `available` (the dataset names the app holds; None: not known) lacks the dataset, so a page
    never links to a missing one (no button is drawn then)."""
    from urllib.parse import urlencode
    if available is not None and dataset not in available:
        return ""
    query = urlencode(filters)
    return esc(f"{DATA_ROUTE}/{dataset}" + (f"?{query}" if query else ""))


def page(view: str, agg: dict, crumb: str, title: str, finding: str, data_href: str, now: str, sub: str = "",
         section: tuple[str, str] = ("In orbit", "/in-orbit"), data_over_href: str = "", topic: str = "") -> str:
    """One Explore view page: head, tab row, then the Now pane (and the Over time pane once one is registered).
    finding and sub are HTML (callers escape names); data_href (the Now view's data) and data_over_href (the Over time
    view's, if different) are already escaped (data_link). section: the
    crumbs' first item, its name and address: In orbit, or the site's name for a page of Launches or Re-entries (D-147). topic: the row of tabs of a page that is one of a subject's
    (app/core/topic_tabs.py); it takes the place of the lone "Now" label."""
    over = OVER_TIME.get(view)
    over_html = over(agg) if over else ""
    head = (f'<div class="crumbs"><a href="{section[1]}">{section[0]}</a> <span>/</span> {crumb}</div>{topic}'
            f'<h1 class="ptitle">{title}</h1>'
            f'<p class="finding" id="finding-{view}">{finding}{f"<em>{sub}</em>" if sub else ""}</p>')
    tabbed = bool(over_html)
    return head + tab_row(view, data_href, tabbed, data_over_href, bare=bool(topic)) + pane(view, "now", now, tabbed) + (
        pane(view, "over", over_html, tabbed) if tabbed else "")


def tab_row(view: str, data_href: str, with_over_time: bool, data_over_href: str = "", bare: bool = False) -> str:
    if with_over_time:
        tabs = ('<div class="xtabs" role="tablist" aria-label="Views of this page">'
                + "".join(f'<button type="button" role="tab" class="xtab{" on" if key == "now" else ""}" id="tab-{view}-{key}" '
                          f'aria-controls="pane-{view}-{key}" aria-selected="{"true" if key == "now" else "false"}">{label}</button>'
                          for key, label in (("now", "Now"), ("over", "Over time"))) + "</div>")
    else:   # one view only: a label, not a control
        tabs = "" if bare else f'<div class="xtabs"><span class="xtab on" id="tab-{view}-now" aria-current="page">Now</span></div>'
    # the shared button (.st-btn, kept unprefixed by explore_render._prefix); with an Over time tab, the tab switch
    # swaps the address between the two views' datasets (assets/09_explore.js)
    swap = (f' data-now-href="{data_href}" data-over-href="{data_over_href}"'
            if with_over_time and data_over_href and data_over_href != data_href else "")
    data = (f'<a class="st-btn databtn" id="data-{view}" href="{data_href}"{swap} '
            f'title="Open the data behind this page in the Data section">{DATA_ICON}Get this data</a>'
            if data_href else "")
    return f'<div class="tabrow">{tabs}{data}</div>'


def pane(view: str, key: str, body: str, tabbed: bool) -> str:
    """A tab's pane; with two tabs each is a tabpanel and only Now starts shown."""
    attrs = f' role="tabpanel" aria-labelledby="tab-{view}-{key}"' if tabbed else ""
    return f'<div class="tabpane" id="pane-{view}-{key}"{attrs}{" hidden" if key != "now" else ""}>{body}</div>'


# ---------------------------------------------------------------- the clean-up pieces
def figures(items: list[tuple[str, str, str, str, str]]) -> str:
    """The page's one figures strip: (icon svg, tone class, number, label, sub) per figure. The tone class colours the
    icon (w, i, r, d, com, civ, def, aca)."""
    return '<div class="figs">' + "".join(
        f'<div class="fig"><span class="figico tone-{tone}">{icon}</span><p><b>{num}</b><span>{label}</span>'
        f'{f"<em>{sub}</em>" if sub else ""}</p></div>' for icon, tone, num, label, sub in items) + "</div>"


def chips(items: list[tuple[str, str]]) -> str:
    """Legend chips for a panel's header: (swatch class, label)."""
    return '<div class="legend">' + "".join(f'<span><i class="sw {cls}"></i>{esc(label)}</span>' for cls, label in items) + "</div>"


def kind_chips(keys: str) -> str:
    return chips([(k, KINDS[k]) for k in keys])


def caption(text: str) -> str:
    return f'<p class="cap">{text}</p>'


def how(text: str) -> str:
    """Longer method text, folded (D-109)."""
    return f'<details class="how"><summary>How this is counted</summary><p>{text}</p></details>'


def panel(title: str, body: str, legend: str = "", cap: str = "", method: str = "", pid: str = "") -> str:
    """A panel: its finding as the title (left), legend chips (right), the drawing, a caption and the method."""
    ident = f' id="{pid}"' if pid else ""
    return (f'<section class="panel"{ident}><div class="phead"><h2>{title}</h2>{legend}</div>{body}'
            + (caption(cap) if cap else "") + (how(method) if method else "") + "</section>")


def squares(row: dict, keys: str, per: int) -> str:
    """Counted squares, one per `per` objects of each kind; any kind with at least one object shows a square."""
    return "".join(f'<i class="sq {k}"></i>' * (max(1, round(row.get(k, 0) / per)) if row.get(k, 0) > 0 else 0) for k in keys)


def square_rows(rows: list[dict], keys: str, per: int, icon: str = "", labels: dict | None = None) -> str:
    """Rows of counted squares with hover figures. A row is {"name", one count per key, optional "label" (shown in
    place of the name), optional "href"}."""
    labels = labels or KINDS
    out = ['<div class="sqrows">']
    for r in rows:
        total = sum(r.get(k, 0) for k in keys)
        shown = r.get("label", r["name"])
        tip = "|".join([shown] + [f"{n(r.get(k, 0))} {labels[k].lower()}" for k in keys] + ([f"{n(total)} in all"] if len(keys) > 1 else []))
        tag = "a" if r.get("href") else "div"
        href = f' href="{r["href"]}"' if r.get("href") else ""
        out.append(f'<{tag} class="sqrow"{href} data-tip="{esc(tip)}"><span class="sq-name">{icon}{esc(shown)}</span>'
                   f'<span class="sq-sq">{squares(r, keys, per)}</span><span class="sq-num">{n(total)}</span></{tag}>')
    return "".join(out) + "</div>"


def dot_field(blocks: list[tuple[str, int, str, str]], per: int = 10) -> str:
    """A field of dots, one per `per` objects, a block per group: (label, count, colour class, hover text). A group
    with any objects shows at least one dot."""
    out = ['<div class="dotf">']
    for label, count, cls, tip in blocks:
        dots = max(1, round(count / per)) if count > 0 else 0
        cols = 44 if dots > 400 else (math.ceil(math.sqrt(dots * 1.4)) if dots > 40 else max(min(dots, 8), 1))
        out.append(f'<div class="blk" data-tip="{esc(tip)}"><div class="blk-g" style="grid-template-columns:repeat({cols},5px)">'
                   + f'<i class="{cls}"></i>' * dots
                   + f'</div><div class="blk-lab"><b>{n(count)}</b><span>{esc(label)}</span></div></div>')
    return "".join(out) + "</div>"
