"""Events > Orbit changes (design rounds 23 and 24; the owner's picks of 17-18 Dec 2026: M2 trail, S1 shells, G2).

Two tabs under one menu entry (owner, 17 Dec 2026: orbit history is per-satellite events, so it lives in Events,
packaged with manoeuvres, not in Explore):

* page_recent() -> /events/orbit-changes, "Recent manoeuvres": the round 22 house style (full-screen globe with
  nothing selected, a Filter rail top left, a small key bottom right, a band of filter chips, a one-third card on
  selection) with each likely manoeuvre drawn as a short trail behind the satellite (M2: longer = moved more,
  fainter = longer ago), coloured by operator or the visitor's choice, never by direction; then a table grouped by
  how recent (G2) or by operator, in sections that fold.
* page_history() -> /events/orbit-history[/<SATCAT number>], "Orbit history": pick one satellite (search or a
  browsable list) and see its whole life: the height chart with its manoeuvres as labelled steps, where it flies
  among the busy shells (S1: a zoomed band drawn to scale above the Earth's edge), its manoeuvres and its
  close passes.

Both are HTML fragments (the "x-" classes of the Explore fragments) with a slot that static/viewer/orbit_changes.js
fills from /data/recent_manoeuvres.json, /data/history/<id>.json (app/core/orbit_history.py, D-102, D-106) and the
tracker's /data/objects.json and /data/search.json. They exist only when SATTRACK_ORBIT_CHANGES is "1" (held back
until the pages ship, as the data routes are); without the flag neither the pages nor their menu entry exist.
"""
import html

from app.core import orbit_history

esc = html.escape
SLOT = 'data-cesium=""'   # filled per request with the self-hosted Cesium's address (run_app.py), as close passes do
SAT_SLOT = 'data-satjs=""'   # the tracker's self-hosted satellite.js (run_app.py): where each satellite is now
VIEWS = ("orbit-changes", "orbit-history")

SPACE_TRACK = "Orbital data: USSPACECOM via Space-Track.org"
CAUTION = "Public element sets must not be used for conjunction (collision) assessment."


def _src(label, url):
    return f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(label)}</a>'


def _tabs(active):
    """The two tabs, as links (each tab is its own address, so it can be shared and the back button works)."""
    out = []
    for key, title, href in (("orbit-changes", "Recent manoeuvres", "/events/orbit-changes"),
                             ("orbit-history", "Orbit history", "/events/orbit-history")):
        on = key == active
        out.append(f'<a class="x-oc-tab" href="{href}" role="tab" aria-selected="{"true" if on else "false"}"'
                   f'{" aria-current=\"page\"" if on else ""}>{title}</a>')
    return f'<nav class="x-oc-tabs" role="tablist" aria-label="Orbit changes">{"".join(out)}</nav>'


def about_html():
    """How satellites manoeuvre (owner, 17 Dec 2026: the "how" belongs on the page), every fact from the publisher's
    own page (design round 24's text), then how SatTrack finds them and what it misses (D-092)."""
    return (
        '<details class="x-cp-about x-oc-about" id="oc-about"><summary><b>How satellites manoeuvre, how these are found, '
        'and the sources</b></summary><div class="x-cp-in">'
        '<p class="x-cp-warn"><b>Estimates from public data.</b> SatTrack compares public element sets before and after; '
        'it never sees an engine fire. ' + esc(CAUTION) + '</p>'
        "<p><b>How satellites manoeuvre.</b> A satellite changes its orbit by firing thrusters. Chemical thrusters give a "
        "strong push for seconds or minutes; electric thrusters push gently but use much less propellant, and may run for "
        "hundreds or thousands of hours to make the same change ("
        + _src("NASA, In-Space Propulsion", "https://www.nasa.gov/smallsat-institute/sst-soa/in-space_propulsion/") + "; "
        + _src("ESA, What is electric propulsion?",
               "https://www.esa.int/Enabling_Support/Space_Engineering_Technology/What_is_Electric_propulsion") + ").</p>"
        "<p>Starlink satellites carry electric thrusters fuelled by argon. They use them to climb to their working height "
        "after launch, to manoeuvre in orbit and to bring themselves down at the end of their life ("
        + _src("Starlink, Technology", "https://starlink.com/technology") + "), and they move to avoid collisions ("
        + _src("Starlink, Conjunction Avoidance with Crewed Space Stations",
               "https://starlink.com/public-files/space_station_conjunction_avoidance.pdf") + ").</p>"
        "<p>The International Space Station is pushed higher by the engines of cargo ships docked to it, such as Russia's "
        "Progress and Northrop Grumman's Cygnus, because the thin air at its height slowly drags it down ("
        + _src("NASA, Cygnus XL reboost",
               "https://www.nasa.gov/blogs/spacestation/2026/09/25/nasa-northrop-grumman-complete-cygnus-xl-space-station-reboost-2/")
        + "; " + _src("NASA, Station orbits higher",
                      "https://www.nasa.gov/blogs/spacestation/2026/04/16/station-orbits-higher-as-crew-runs-new-science-experiments/")
        + "). It also moves out of the way of tracked debris ("
        + _src("NASA, Station maneuvers to avoid orbital debris",
               "https://www.nasa.gov/blogs/spacestation/2025/04/30/station-maneuvers-to-avoid-orbital-debris/") + ").</p>"
        '<p class="x-oc-hownote">The trail on the globe is a picture of the change SatTrack found, not of the burn itself: '
        "we compare public element sets before and after, and never see the thruster firing, so we cannot say which of "
        "these reasons applies.</p>"
        "<p><b>How a likely manoeuvre is found.</b> Each satellite's height is followed set by set. A change is flagged "
        "when the next three element sets all differ from the three before by more than the satellite's own usual noise "
        "times its band's threshold; its size is the difference between the median heights after and before, and its "
        "time is a window between the last set showing the old orbit and the first showing the new one (decision D-092). "
        "Satellites only: debris and rocket bodies have no engines.</p>"
        "<p><b>What it misses, and how sure it is.</b> Slow, continuous raising, such as a new Starlink climbing to its "
        "working height over weeks, is mostly not detected. "
        "The height charts shade such gradual climbs and descents in faint amber, found by a simple rule: over three "
        "days the height moves at least 0.5 km a day, such days at most three days apart join up, and a stretch counts "
        "if it lasts at least five days and moves at least 10 km (stretches in the same direction less than eight days "
        "apart become one). They are not counted as manoeuvres, and the chart does not say why a satellite moved. "
        "Where it flies steps through manoeuvres, these gradual changes and steady spells, where the height stays within "
        "2 km either side of its middle for at least a week. In the band below 650 km the threshold is set strictly "
        "(k = 200), so a flagged change is very likely real but small manoeuvres are missed."
        '<span class="x-oc-lowband" hidden></span>'
        " Each band's measured false-alarm rate is on every card. Geostationary and medium-orbit satellites are not shown yet (their false alarms are too frequent); "
        "highly elliptical orbits are shown only in years when the method reaches 90% precision.</p>"
        "<p><b>Heights</b> are the average of perigee and apogee above a spherical Earth of radius 6,378.135 km (WGS-72, "
        "the model element sets use). Each day's point is the mean of that day's sets.</p>"
        '<p class="x-srcline x-oc-credits">' + esc(SPACE_TRACK) + ". " + esc(CAUTION)
        + " Globe: CesiumJS (Apache-2.0); imagery: Natural Earth (public domain). The busy heights beside each orbit (the ISS, "
        "the typical height of Starlink, GPS and the satellite's own constellation, the geostationary height) are worked "
        "out from the tracker's current element sets.</p>"
        '<p class="x-srcline x-oc-extra" hidden></p>'   # the 2026 SatChecker credit, filled from the data when it applies
        "</div></details>")


def page_recent():
    """Events > Orbit changes > Recent manoeuvres, or None when the pages are held back."""
    if not orbit_history.enabled():
        return None
    return ('<div class="x-frame"><div class="x-page x-cp-page x-oc-page">'
            '<div class="x-crumbs"><a href="/events">Events</a> <span>/</span> Orbit changes</div>'
            '<h1 class="x-ptitle">Orbit changes</h1>' + _tabs("orbit-changes")
            + '<p class="x-plede x-oc-lede">Satellites that changed their orbit in the last 30 days, found by comparing '
            "public element sets. Estimates, not engine firings.</p>"
            f'<div class="x-oc-ev" id="oc-ev" data-oc-view="recent" {SLOT} {SAT_SLOT}><div class="x-cp-wait">Loading the orbit changes…</div></div>'
            + about_html() + "</div></div>")


def page_history():
    """Events > Orbit changes > Orbit history, or None when the pages are held back."""
    if not orbit_history.enabled():
        return None
    return ('<div class="x-frame"><div class="x-page x-cp-page x-oc-page">'
            '<div class="x-crumbs"><a href="/events">Events</a> <span>/</span> Orbit changes</div>'
            '<h1 class="x-ptitle">Orbit changes</h1>' + _tabs("orbit-history")
            + '<p class="x-plede x-oc-lede">Pick a satellite to see how its orbit has changed over its whole life.</p>'
            '<div class="x-oc-ev" id="oc-ev" data-oc-view="history"><div class="x-cp-wait">Loading…</div></div>'
            + about_html() + "</div></div>")


def pages():
    """{view: html} for the views that exist (none while held back)."""
    out = {"orbit-changes": page_recent(), "orbit-history": page_history()}
    return {k: v for k, v in out.items() if v}
