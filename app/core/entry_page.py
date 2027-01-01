"""A subject's own page: the way in to an area with several pages (UX rule N8, D-148; first built for Launches, D-147).

The bar's label opens it in one press. The server writes it in full, so it reads with scripts off and a search engine
gets the whole page. It is short on purpose: a title, description and heading that say what is there, one focal thing (the
next launch, the next object to fall), then one row for each of the subject's pages (app/core/topic_tabs.py) with one
figure the app already holds and what is there. No row of tabs (the rows are the list), no chart, no control.

Each subject's module (launches_entry.py, reentries_entry.py) gives its words; everything they share is here, once.
Styles: the "le-" rules in assets/08_launches.css and the In orbit page's rows (assets/08_explore_landing.css).
"""
import html

from flask import request

from app.core.page_shell import SITE, Shell, html_response
from app.core.state import get_app_data

SCRIPT = "entry.js"   # static/pages/: keeps a countdown heading counting, where a page has one
esc = html.escape


def n(v):
    return f"{v:,}"


def b(v):
    """A row's one figure."""
    return f"<b>{n(v)}</b>"


def said(words):
    """A sentence with its **figures** in bold, as HTML."""
    return "".join(f"<strong>{esc(part)}</strong>" if i % 2 else esc(part) for i, part in enumerate(words.split("**")) if part)


def focal(name, heading, body, go=None, attrs=""):
    """The one focal thing. name: what it is ("Next launch"); heading: plain text; body: HTML paragraphs with ids of their
    own; go: (words, address) for its one button, or None; attrs: more attributes for the heading (a countdown's)."""
    button = f'<a class="x-cta" id="le-next-go" href="{esc(go[1])}">{esc(go[0])}</a>' if go else ""
    return (f'<section class="le-next" id="le-next"><p class="le-name">{esc(name)}</p>'
            f'<h2 id="le-next-title"{attrs}>{esc(heading)}</h2>{body}{button}</section>')


def rows(pages, facts, icons):
    """One row per page. pages: (key, label, address) in the tabs' order; facts: {key: the row's words as HTML, one
    figure each}; icons: {key: the inside of a 24 x 24 line drawing}."""
    return '<div class="x-lrows le-rows" id="le-rows">' + "".join(
        f'<a class="x-lrow" id="le-row-{key}" href="{esc(href)}"><svg class="x-lico" viewBox="0 0 24 24" aria-hidden="true">{icons[key]}</svg>'
        f'<strong class="x-lname">{esc(label)}</strong><span class="x-lfact">{facts[key]}</span></a>'
        for key, label, href in pages) + "</div>"


def page(page_id, heading, lede, focal_html, rows_heading, rows_html, sources):
    """The whole of <main>. sources: HTML, the short credit; the All sources link is added."""
    listed = f'<h2 class="le-h" id="le-pages">{esc(rows_heading)}</h2>{rows_html}' if rows_html else ""
    return (f'<div class="x-frame"><main class="x-page le-page" id="{page_id}">'
            f'<h1 class="x-ptitle">{esc(heading)}</h1><p class="x-finding" id="le-lede">{esc(lede)}</p>'
            f'{focal_html}{listed}<p class="x-cap" id="le-sources">{sources} <a href="/sources">All sources</a></p></main></div>')


def count_words(count):
    """"Three ways into re-entries": the rows' heading says how many there are."""
    return {1: "One way", 2: "Two ways", 3: "Three ways", 4: "Four ways", 5: "Five ways", 6: "Six ways"}[count]


def register(app, route, name, current, title, description, render, clock):
    """GET `route`. More specific than Dash's catch-all route, so it takes the address; the pages under it stay Dash's.
    render(data, at): the page's <main>; clock(): the time it is drawn for; current: the bar label it lights."""
    server, shell = app.server, Shell(app, script=SCRIPT)

    def view():
        text = shell.document(title, render(get_app_data()["data"], clock()), description=description, canonical=f"{SITE}{route}", current=current)
        return html_response(text, request.headers.get("If-None-Match"))
    server.add_url_rule(route, endpoint=name, view_func=view, strict_slashes=False)
