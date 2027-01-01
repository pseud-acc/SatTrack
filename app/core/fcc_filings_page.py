"""/data/fcc_filings: the US satellite filings' dataset page (D-151), written by the server like every page of the Data
section (app/core/data_pages.py), in the same order: the title, what it is, the facts, the row count, then the rows.

Two things differ, both the owner's picks (31 Dec 2026). The rows are a list to search and narrow, in place of a preview
table, because the FCC's words are what a visitor comes for. And "Get this data" is the standard card opened over the
list from one button, "Download or use in code" (a sheet from the bottom on a phone).

Every filter is in the address, so a link from the Fleets pages, a shared link and a page with no script all work:
static/pages/fcc_filings.js only saves the reload, moves the card into its drawer and folds the filters on a phone.
"""
from __future__ import annotations

from datetime import date

from app.core import data_pages as dp
from app.core import fcc_filings as fcc
from app.core.page_shell import SITE

esc = dp.esc
PATH = f"{dp.ROUTE}/{fcc.NAME}"
SCRIPT = "fcc_filings.js"
STEP, MOST = 30, 300        # rows shown at first and per "Show more"; the most one page holds
BACK = {"fleets": (("Fleets", "/fleets"),)}
FCC_NAME = "US Federal Communications Commission (FCC)"
HOW = ("Worked out by SatTrack from the filing and the FCC’s own words, by fixed rules, the first that applies. <b>Fleet:</b> a "
       "count of two or more satellites, or the words constellation or non-geostationary system. <b>Single satellite:</b> a "
       "geostationary orbit or one position in it, or a new request that names one craft. A filing that doesn’t say takes the "
       "answer of the others under the same FCC call sign, when they agree. Nothing is guessed: the rest are left as not said. "
       'FCC rules let one application cover either: <a href="https://www.govinfo.gov/content/pkg/CFR-2024-title47-vol2/xml/'
       'CFR-2024-title47-vol2-sec25-114.xml" rel="noopener">47 CFR 25.114</a>.')


def day(iso):
    try:
        d = date.fromisoformat((iso or "")[:10])
    except ValueError:
        return ""
    return f"{d.day} {d:%b %Y}"


def count_words(n, one, many):
    return f"{dp.n(n)} {one if n == 1 else many}"


def notice_name(ident):
    """'DOC-425160' as it is, 'DA-26-1273' as the FCC prints it: DA 26-1273."""
    head, _, rest = ident.partition("-")
    return f"{head} {rest}" if head in ("DA", "FCC") else ident


def intro(ix):
    kinds = [count_words(ix.kinds[k], one, many) for k, one, many in (
        ("new", "for new satellites or networks", "for new satellites or networks"), ("change", "change to a licence", "changes to licences"),
        ("temporary", "short-term permission", "short-term permissions"), ("amendment", "change to a request", "changes to requests"),
        ("owner", "change of owner", "changes of owner"), ("other", "of another kind", "of other kinds")) if ix.kinds[k]]
    listed = ", ".join(kinds[:-1]) + (" and " if len(kinds) > 1 else "") + kinds[-1] if kinds else ""
    since = "since 1960" if ix.caught_up else "that SatTrack has read so far"
    source = (f"{FCC_NAME}: "
              + (f"its filing system, read {day(ix.icfs_read)}" if ix.from_system else "")
              + (", and " if ix.from_system and ix.notices_read else "")
              + (f"its public notices since January 2026, read {day(ix.notices_read)}" if ix.notices_read else "")
              + ". US filings only. Chinese and most European licences don’t appear unless the company asks to serve the US.")
    missing = ["ground stations", "licences from other countries, unless the company asks to serve the US"]
    late = "" if ix.caught_up else " Older filings, back to 1960, are still being added."
    unnamed = f" {count_words(ix.unnamed, 'filing has', 'filings have')} no company name yet." if ix.unnamed else ""
    return (f'<p class="fv-what"><b>Every satellite filing with the US regulator {since}.</b> {count_words(ix.count, "filing", "filings")} from '
            f'{count_words(ix.companies, "company", "companies")}: {listed}. Each has the words of the FCC or the company, and the '
            f'decision where the FCC has listed one. {dp.info("fv-src", esc(source))}</p>'
            f'<p class="fv-fine">Not here: {" and ".join(missing)}.{late}{unnamed}</p>')


def link(params, rows=None):
    return dp.link(PATH, {**params, **({"rows": rows} if rows else {})}) + "#filings"


def segments(ix, filters, came):
    rest = {k: v for k, v in filters.items() if k != fcc.SIZE_FIELD}
    now = filters.get(fcc.SIZE_FIELD, "")

    def one(value, label, count):
        params = {**({fcc.SIZE_FIELD: value} if value else {}), **rest, **came}
        return (f'<a id="fv-size-{value or "all"}" href="{esc(link(params))}"{" aria-current=\"true\"" if value == now else ""}>'
                f'{label} <b>{dp.n(count)}</b></a>')
    neither = ix.count - ix.sizes["fleet"] - ix.sizes["single_satellite"]
    return ('<div class="fv-seg" id="fv-seg" role="group" aria-labelledby="fv-seg-l"><p class="fv-lab" id="fv-seg-l">Fleet or single satellite'
            f'{dp.info("fv-how", HOW, "How this is worked out")}</p><div>{one("", "All", ix.count)}'
            + "".join(one(k, label, ix.sizes[k]) for k, label in fcc.SIZES.items())
            + f'</div><p class="fv-fine" id="fv-neither">{dp.n(neither)} of the {count_words(ix.count, "filing is", "filings are")} in neither group: '
            'nothing in them says.</p></div>')


def select(ident, name, label, any_label, options, now):
    opts = "".join(f'<option value="{esc(v)}"{" selected" if v == now else ""}>{esc(t)}{f" ({dp.n(c)})" if c else ""}</option>'
                   for v, t, c in options)
    return (f'<label>{label}<select id="{ident}" name="{name}"><option value="">{any_label}</option>{opts}</select></label>')


def form(ix, filters, came):
    top = list(ix.top)
    chosen = filters.get("company")
    if chosen and chosen not in dict(top):
        top.insert(0, (chosen, 0))
    hidden = "".join(f'<input type="hidden" name="{k}" value="{esc(v)}">' for k, v in
                     ({fcc.SIZE_FIELD: filters[fcc.SIZE_FIELD]} if fcc.SIZE_FIELD in filters else {}).items() | came.items())
    most = "" if ix.companies <= len(ix.top) else f'<p class="fv-fine fv-most">The {len(ix.top)} companies with the most filings. Search finds the rest.</p>'
    return (f'<form class="fv-tools" id="fv-form" method="get" action="{PATH}#filings" role="search" aria-label="Filings">{hidden}'
            '<div class="fv-find"><label for="fv-q">Search</label><div><input type="search" id="fv-q" name="q" autocomplete="off" '
            f'placeholder="A company, a satellite, a word" value="{esc(filters.get("q", ""))}">'
            '<button type="submit" class="dt-btn" id="fv-go">Search</button></div></div>'
            '<button type="button" class="dt-btn" id="fv-fbtn" aria-expanded="false" aria-controls="fv-filters" hidden>Filters</button>'
            '<div class="fv-filters" id="fv-filters">'
            + select("fv-company", "company", "Company", "Any company", [(c, c, k) for c, k in top], chosen)
            + select("fv-kind", "kind", "Kind of filing", "Any kind", [(k, t, ix.kinds[k]) for k, t in fcc.KINDS.items() if ix.kinds[k]], filters.get("kind"))
            + select("fv-outcome", "outcome", "Outcome", "Any outcome",
                     [(k, t, ix.outcomes[k]) for k, t in fcc.OUTCOMES.items() if ix.outcomes[k]], filters.get("outcome"))
            + select("fv-year", "year", "Year asked", "Any year", [(y, y, c) for y, c in sorted(ix.years.items(), reverse=True)], filters.get("year"))
            + most + '</div></form>')


def reissue(f):
    """', reissued 28 Dec 2026 as DA 26-1384': the first decision keeps its date, and the document in force is named."""
    return f", reissued {day(f.reissued)} as {notice_name(f.decision)}" if f.reissued else ""


def status(f):
    if f.said:
        when = f" {day(f.decided)}" if f.decided else ""
        out = fcc.SAID.get(f.said, "Decided") + when + reissue(f)
    elif f.ruling:
        out = (f"An FCC order of {day(f.ruled)}, {notice_name(f.ruling)}, names this filing: what it decided is in its text"
               + (f". The FCC’s system lists it as {f.state.lower()}" if f.state else ""))
    elif f.outcome == "waiting":
        out = "Still with the FCC"
    else:
        out = "No outcome given" + (f". The FCC’s system lists it as {f.state.lower()}" if f.state else "")
    asked = f". Asked {day(f.asked)}" if f.asked else ""
    tone = {"approved": " s-good", "partly": " s-good", "ended": " s-bad"}.get(f.outcome, "")
    return f'<p class="fv-st{tone}">{esc(out)}{asked}</p>'


def row(f, i):
    count = f": {'up to ' if f.at_most else ''}{dp.n(f.satellites)} satellites" if f.satellites > 1 else ": 1 satellite" if f.satellites else ""
    text = f.text or (f"Satellite: {f.satellite}." if f.satellite else "No description given.")
    said = ""
    if fcc.only_points_to_a_document(f.text):
        said = f" The company’s own words: “{esc(f.text)}”"
        text = (f"Satellite: {f.satellite}. " if f.satellite else "") + "The description is in a document attached to the filing."
    decided = ""
    if f.decision_url and f.decision != f.notice:
        decided = f' Decision: <a href="{esc(f.decision_url)}" rel="noopener">{esc(notice_name(f.decision))}</a>'
        decided += f", in place of {esc(notice_name(f.replaced))}, which the FCC withdrew." if f.replaced else "."
    if f.ruling_url and f.ruling != f.notice:
        decided = f' Order: <a href="{esc(f.ruling_url)}" rel="noopener">{esc(notice_name(f.ruling))}</a>.'
    source = (f'File {esc(f.file)}. {FCC_NAME}'
              + (f', <a href="{esc(f.notice_url)}" rel="noopener">{esc(notice_name(f.notice))}</a>.' if f.notice_url else ", filing system (ICFS).")
              + decided + said + (f" Satellite: {esc(f.satellite)}." if f.satellite and f.text and not said else "") + (f" Call sign {esc(f.call_sign)}." if f.call_sign else ""))
    return (f'<li><span class="fv-day">{day(f.last)}</span><b class="fv-who">{esc(f.company) or "Company not given"}</b><div class="fv-say">'
            f'<p>{fcc.KINDS[f.kind]}{count}. {esc(text)}</p>{status(f)}</div><span class="fv-i">{dp.info(f"fv-{i}", source)}</span></li>')


def results(ix, chosen, filters, came, rows):
    shown = chosen[:rows]
    out = f", out of {dp.n(ix.count)}" if len(chosen) < ix.count else ""
    said = (f'Showing <b>{dp.n(len(shown))}</b> of <b>{count_words(len(chosen), "filing", "filings")}</b>{out}, newest first.' if chosen else
            "Nothing matches. Try fewer filters, or a shorter word.")
    clear = f'<a id="fv-clear" href="{esc(link(came))}">Clear</a>' if filters else ""
    left = len(chosen) - len(shown)
    more = ""
    if left and rows < MOST:
        more = f'<p class="fv-more"><a class="dt-btn" id="fv-more" href="{esc(link({**filters, **came}, rows + STEP))}">Show {min(STEP, left)} more</a></p>'
    elif left:
        more = f'<p class="fv-more fv-fine" id="fv-end">These are the newest {dp.n(rows)}. Narrow the list to see others, or download every row.</p>'
    return (f'<div id="fv-results"><p class="fv-take" role="status"><span>{said}</span>{clear}</p>'
            f'<ul class="fv-log" id="fv-list">{"".join(row(f, i) for i, f in enumerate(shown))}</ul>{more}</div>')


def address(args):
    """(filters, where the visitor came from, rows to show) from the address."""
    came = {"from": args["from"]} if args.get("from") in BACK else {}
    try:
        rows = min(MOST, max(STEP, int(args.get("rows", STEP)) // STEP * STEP))
    except ValueError:
        rows = STEP
    return fcc.filters_from(args), came, rows


def page(shell, filters, came, rows):
    ix = fcc.index()
    title = f"{fcc.TITLE} · Data · SatTrack"
    what = dp.WHAT[fcc.NAME]
    if ix is None or not ix.count:
        return missing(shell, title, what)
    everything = ix.filings()
    chosen = [f for f in everything if fcc.matches(f, filters)] if filters else everything
    cat, _ = dp._fields_of(fcc.NAME)
    back = ('<p class="fv-back">' + "".join(f'<a href="{h}">‹ {t}</a>' for t, h in BACK[came["from"]]) + "</p>") if came else ""
    content = (dp.crumb(("Datasets", dp.ROUTE))
               + f'<h1 class="x-ptitle">{fcc.TITLE}</h1><p class="x-finding" id="data-finding">{esc(what)}</p>'
               f'<p class="dt-facts" id="data-facts">{dp.n(ix.count)} rows · {cat} fields · sources '
               f'{dp.info("data-sources", dp.credits_html(ix.head), "Sources")}</p>'
               '<div class="dt-ds fv-ds"><div class="dt-a-chosen">'
               f'<p class="dt-chosen" id="data-chosen">All {dp.n(ix.count)} rows, newest first. Search and narrow them below.</p>'
               '<button type="button" class="dt-btn dt-main" id="fv-open" aria-haspopup="dialog" aria-expanded="false" '
               'aria-controls="fv-drawer" hidden>Download or use in code</button></div>'
               f'<div class="dt-a-table"><div id="filings">{back}<h2 class="fl-h2">The filings</h2></div>{intro(ix)}{segments(ix, filters, came)}'
               f'{form(ix, filters, came)}{results(ix, chosen, filters, came, rows)}'
               f'<p class="x-cap" id="data-fields">What each of the {cat} fields means: '
               f'<a id="data-to-dictionary" href="{dp.ROUTE}/dictionary/{fcc.NAME}">data dictionary →</a></p></div>'
               f'<div class="dt-a-get" id="fv-get">{dp.get_panel(fcc.NAME, ix.head, filters, len(chosen))}</div></div>'
               + shell.script_tag(SCRIPT))
    return shell.document(title, dp.frame(f"page-data-{fcc.NAME}", "datasets", content, dataset=fcc.NAME), current="nav-data",
                          description=f"{what} Search {dp.n(ix.count)} filings, or download them as CSV or JSON.",
                          canonical=f"{SITE}{PATH}", index=not filters and rows == STEP)


def missing(shell, title, what):
    content = (dp.crumb(("Datasets", dp.ROUTE)) + f'<h1 class="x-ptitle">{fcc.TITLE}</h1><p class="x-finding" id="data-finding">{esc(what)}</p>'
               '<p class="fv-what" id="fv-off">The filings are not available right now. They are back after the next data update. '
               'Everything else on SatTrack works as usual.</p>'
               f'<p class="dt-gbtns"><a class="dt-btn" id="data-open-index" href="{dp.ROUTE}">All datasets</a></p>')
    return shell.document(title, dp.frame(f"page-data-{fcc.NAME}", "datasets", content), current="nav-data", description=what, index=False)
