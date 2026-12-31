"""One subject's pages as one row of tabs, the same on each of them (owner, 30 Dec 2026: a "two-step approach for history"; D-138).

A subject such as Re-entries has pages in more than one of the top bar's menus. The row puts them side by side, in the same place
and order whichever menu a visitor came from; each tab is a plain link to the page's own address. It is the first level: a page's
own switches (Now and Over time) sit under it and look smaller. Styles: assets/08_topic_tabs.css. The class names start "st-", so
explore_render._prefix leaves them alone and any page can use the row.
"""
import html

# subject: (the row's name for screen readers, ((key, label, address), ...))
SUBJECTS = {
    "reentries": ("Re-entries", (("soon", "Coming down soon", "/events/reentries/soon"), ("history", "Re-entered objects", "/events/reentries/history"),
                                 ("numbers", "In numbers", "/explore/reentries"))),
    "launches": ("Launches", (("up", "Coming up", "/events/launches"), ("every", "Every launch", "/events/launches/every"),
                              ("rockets", "Rockets and failures", "/events/launches/rockets"), ("left", "Left in orbit", "/explore/launches"))),
}


def topic_nav(subject, active=None):
    """The same row for a page Dash draws."""
    from dash import html as dash
    name, pages = SUBJECTS[subject]
    return dash.Nav([dash.A(label, href=href, id=f"st-topic-{subject}-{key}", **({"aria-current": "page"} if key == active else {})) for key, label, href in pages],
                    className="st-topics", **{"aria-label": name})


def topic_tabs(subject, active=None):
    """The row for a subject, `active` the page being shown (None: a page under the subject that is not a tab itself)."""
    name, pages = SUBJECTS[subject]
    links = "".join(f'<a href="{href}" id="st-topic-{subject}-{key}"{" aria-current=\"page\"" if key == active else ""}>{html.escape(label)}</a>'
                    for key, label, href in pages)
    return f'<nav class="st-topics" aria-label="{html.escape(name)}">{links}</nav>'
