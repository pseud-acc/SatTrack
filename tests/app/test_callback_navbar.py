"""Callback tests: the navigation bar (app/callbacks/callback_navbar.py), through /_dash-update-component.

Scope: the mobile menu button opens and closes the menu; the link for the current page is highlighted (the Explore
menu for its summary and every view), and any unknown path highlights Overview (the router shows the home page for
it).
"""
import pytest


def test_menu_button(callbacks):
    status, out = callbacks.call("navbar-collapse", "navbar-toggler.n_clicks",
                                 **{"navbar-toggler.n_clicks": 1, "url.pathname": "/", "navbar-collapse.is_open": False})
    assert status == 200 and out == {"navbar-collapse.is_open": True}
    _, out = callbacks.call("navbar-collapse", "navbar-toggler.n_clicks",
                            **{"navbar-toggler.n_clicks": 2, "url.pathname": "/", "navbar-collapse.is_open": True})
    assert out == {"navbar-collapse.is_open": False}
    _, out = callbacks.call("navbar-collapse", None, **{"navbar-toggler.n_clicks": None, "url.pathname": "/",
                                                        "navbar-collapse.is_open": False})
    assert out == {"navbar-collapse.is_open": False}


def test_choosing_a_page_closes_the_menu(callbacks):
    """Owner, 7 Dec 2026: on a phone the open menu stayed open after a page was chosen in it."""
    status, out = callbacks.call("navbar-collapse", "url.pathname",
                                 **{"navbar-toggler.n_clicks": 1, "url.pathname": "/faq", "navbar-collapse.is_open": True})
    assert status == 200 and out == {"navbar-collapse.is_open": False}


@pytest.mark.parametrize("path, active", [
    ("/", "home"), ("/sat_visualisation", "viz"), ("/no-such-page", "home"),
    ("/explore", "explore"), ("/explore/constellations", "explore"), ("/explore/", "explore"),
    ("/events/reentries", "events"), ("/events/reentries/history", "events"), ("/events/reentries/soon/", "events"),
    ("/sources", "sources"), ("/faq", "faq"), ("/about", "about"), ("/explorer", "home"),
    ("/passes", "passes"), ("/passes/", "passes"), ("/passes/x", "home")])
def test_active_link(callbacks, path, active):
    """The look refresh's menu (owner, 12 Dec 2026): Tracker, Fleets, Events, Tools, Explore, Data, Site info. A menu
    is lit for the pages under it: Events for every re-entry page under /events/ (D-115), Tools for Passes over me, Data for Sources,
    Site info for FAQ and About; the brand (nav-home) for the home page."""
    status, out = callbacks.call("nav-home", "url.pathname", **{"url.pathname": path})
    assert status == 200
    assert out == {"nav-home.active": active == "home", "nav-viz.active": active == "viz",
                   "nav-explore.toggleClassName": "active" if active == "explore" else "",
                   "nav-sources.active": active == "sources", "nav-faq.active": active == "faq",
                   "nav-about.active": active == "about", "nav-passes.active": active == "passes",
                   "nav-events.toggleClassName": "active" if active == "events" else "",
                   "nav-data.toggleClassName": "active" if active == "sources" else "",
                   "nav-tools.toggleClassName": "active" if active == "passes" else "",
                   "nav-site.toggleClassName": "active" if active in ("faq", "about") else ""}


def test_the_bar_has_the_menus_of_the_look_refresh(callbacks):
    """Owner's menu B (12 Dec 2026): the brand goes home; Tracker; then the menus Fleets, Events, Tools, Explore, Data
    and Site info. Passes over me is under Tools, Sources under Data, About and FAQ under Site info; Explore lists the
    summary and the six views."""
    assert callbacks.initial("nav-home", "href") == "/"
    links = ("nav-viz", "nav-passes", "nav-sources", "nav-faq", "nav-about")
    assert [callbacks.initial(i, "children") for i in links] == ["Tracker", "Passes over me", "Sources", "FAQ", "About"]
    assert [callbacks.initial(i, "href") for i in links] == ["/sat_visualisation", "/passes", "/sources", "/faq", "/about"]
    menus = ("nav-fleets", "nav-events", "nav-tools", "nav-explore", "nav-data", "nav-site")
    assert [callbacks.initial(i, "label") for i in menus] == ["Fleets", "Events", "Tools", "Explore", "Data", "Site info"]
    keys = ["summary", "constellations", "systems", "countries", "missions", "orbits"]   # Operators: in Missions (D-114)
    hrefs = [callbacks.initial(f"nav-explore-{k}", "href") for k in keys]
    assert hrefs == ["/explore"] + [f"/explore/{k}" for k in keys[1:]]
