"""The Launches pages the server writes as fragments (owner's yes to round 3, 30 Dec 2026; decision D-143):

    /launches/every                 every launch since 1957: one search and one set of choices for the globe and the list
    /launches/every?view=countries  who launched the most, year by year (app/core/explore_over_time.py)
    /launches/<slug>                one launch, by its number: 2021-006, 1958-bet, 1996-f03

The other two tabs are pages of their own: Coming up and Rockets and failures (app/layouts/layout_launches.py) and Left in orbit
(/launches/left-in-orbit). The server writes the words, the facts and the table of what a launch carried; static/viewer/launch_history.js
draws the globe, the list and the lines from /data/launch_list.json (app/core/launch_history.py) and the JSON in the page.
Drawn per request, because how long a satellite has been up depends on the day. Class names start "st-lv-" (assets/08_launch_history.css).
"""
import html
import json
import re
from datetime import datetime, timezone

from app.core.launch_history import AWAY, BEYOND, DOWN, FAILED, LOST, LOST_ON_PAD, NEVER, PART, SATELLITE, STAGE, UP
from app.core.reentry_pages import weight
from app.core.topic_tabs import topic_tabs

esc = html.escape
BASE = "/launches"
EVERY, ROCKETS, COUNTRIES = f"{BASE}/every", f"{BASE}/rockets", f"{BASE}/every?view=countries"
MONTHS = "January February March April May June July August September October November December".split()
OUTCOME = ("Reached orbit", "Partial success", "Failed", "Lost before lift-off", "Stopped before lift-off")
KIND = {STAGE: "Rocket stage", PART: "Other part"}
ROWS = 12        # objects listed before "Show all"
FEW = 8          # up to this many objects, the lines carry their names and the list follows them; over it, a switch
GCAT = '<p>Source: <a href="https://planet4589.org/space/gcat/" target="_blank" rel="noopener">GCAT</a>, the General Catalog of Artificial Space Objects (J. McDowell, planet4589.org), CC BY 4.0.</p>'
INFO = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><circle cx="8" cy="8" r="6.6"/><path d="M8 7.2v4M8 4.6v.9"/></svg>'
PATHS = ("<p>The tilt of each path is the real one: how far the orbit leans from the equator, from the first orbit on record. It is held for almost "
         "every launch that reached orbit.</p><p>Three things are drawn, not recorded. Heights are squeezed so that low and high orbits fit in one view. "
         "Whether a rocket set off to the north or the south is worked out from where the sea lies. A failed launch is a short line, because how far it "
         f"got is rarely known.</p>{GCAT}")
# What two launches are known for, each from the space agency's own account (docs/decisions/D-143). Closed events, so they can't go out of date
STORIES = {
    "1958 BET": ("The oldest satellite still in orbit", "Vanguard I was the first satellite to run on sunlight. Contact was lost in 1964, but tracking it "
                 "showed that the Earth is slightly pear-shaped.", "NASA, history of Vanguard",
                 "https://www.nasa.gov/history/60-years-ago-vanguard-fails-to-reach-orbit/", ""),
    "1996-F03": ("A software error, 37 seconds in", "ESA’s inquiry found that the rocket lost all guidance and attitude information 37 seconds after its main "
                 "engine began to start, because of errors in the design of its navigation software. At about 3,700 m it veered off course, broke up and exploded.",
                 "ESA, Ariane 501: presentation of Inquiry Board report", "https://www.esa.int/Newsroom/Press_Releases/Ariane_501_-_Presentation_of_Inquiry_Board_report",
                 f'ESA built the mission again. Two pairs of new Cluster satellites reached orbit on <a href="{BASE}/2000-041" id="lv-again-1">16 July</a> and '
                 f'<a href="{BASE}/2000-045" id="lv-again-2">9 August 2000</a>, on Soyuz rockets.'),
}


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def n(value):
    return f"{int(value):,}"


def many(count, one, more=None):
    return f"{n(count)} {one if count == 1 else more or one + 's'}"


def day(iso, short=False):
    month = MONTHS[int(iso[5:7]) - 1]
    return f"{int(iso[8:10])} {month[:3] if short else month} {iso[:4]}"


def note(content):
    """The ⓘ: detail and source, opened by a press (static/viewer/launch_history.js)."""
    return f'<button type="button" class="st-lv-in" data-note="{esc(content)}" aria-label="More about this" aria-expanded="false">{INFO}</button>'


def span(days):
    """How long, in words."""
    return ("1 day" if days < 2 else f"{round(days)} days" if days < 60 else f"{round(days / 30.44)} months" if days < 700
            else f"{days / 365.25:.1f}".removesuffix(".0") + " years" if days < 3653 else f"{int(days / 365.25)} years")


def _between(start, end):
    return (datetime.fromisoformat(end[:10]) - datetime.fromisoformat(start[:10])).days


# --- one launch, in words ------------------------------------------------------------------------------------------------

class Launch:
    """A launch's record with what its page says worked out from it, on the day `at`."""

    def __init__(self, r, at):
        self.r, self.at = r, at
        self.name = r["name"] or "Unnamed launch"
        self.objects = r["objects"]
        self.satellites = [o for o in self.objects if o["kind"] == SATELLITE]
        self.others = [o for o in self.objects if o["kind"] != SATELLITE]
        self.lost = r["outcome"] >= FAILED and not r["wrong_orbit"]          # nothing it carried got to orbit
        self.up = [o for o in self.satellites if o["end"] == UP]
        self.works = [o for o in self.up if o["works"]]
        self.down = [o for o in self.satellites if o["end"] == DOWN]
        self.day = day(r["date"])
        self.days = max(0, _between(r["date"], f"{at:%Y-%m-%d}"))
        crewed = r["beyond_earth"] or r["purpose"] == "Human spaceflight"
        self.one, self.more = ("spacecraft", "spacecraft") if crewed else ("satellite", "satellites")
        self.wide = bool(r["payloads"]) and (r["payloads"] - r["satellites"]) / r["payloads"] >= .05   # the two sources differ enough to say so first

    def heading(self):
        return f"{self.name}: lost on {self.day}" if self.lost else self.name

    def outcome(self):
        return "Wrong orbit" if self.r["wrong_orbit"] else OUTCOME[self.r["outcome"]]

    def lead(self):
        """The first sentence or two, as HTML."""
        r, count, rocket, tell = self.r, len(self.satellites) or self.r["satellites"], esc(self.r["version"]), f"on {self.day}"
        if self.lost:
            height = f", about {n(r['reached_km'])} km up" if (r["reached_km"] or 0) > 0 and r["outcome"] == FAILED else ""
            how = "failed" if r["outcome"] == FAILED else "was lost before lift-off" if r["outcome"] == LOST_ON_PAD else "was stopped before lift-off"
            if not count:
                return f"This {rocket} {how} {tell}{height}."
            what = f"<b>{many(count, self.one, self.more)}</b> {'was' if count == 1 else 'were'}"
            return f"{what} {'on board when' if how.endswith('stopped before lift-off') else 'lost when'} this {rocket} {how} {tell}{height}."
        if not self.satellites:
            return f"A {rocket} flew {tell}." + (" The catalogue lists no satellite from it." if r["objects"] is not None else "")
        up, works = len(self.up), len(self.works)
        still = f"<b>{n(up)}</b> {'is' if up == 1 else 'are'} still in orbit"
        if self.wide:
            text = (f"<p>The launch record counts everything carried, including small targets, capsules and satellites lost or never numbered. The satellite "
                    f"catalogue lists only what was tracked in orbit on its own, and holds {n(count)} from this launch, so this page can follow only "
                    f"{'that one' if count == 1 else 'those'}.</p>{GCAT}")
            return (f"<b>{n(r['payloads'])} payloads</b> went up on one rocket {tell}. The catalogue follows {'one' if count == 1 else n(count)} of them, and "
                    f"{still if up else 'none is still in Earth orbit'}.{note(text)}")
        if count == 1:
            o = self.satellites[0]
            if up:
                end = f"After {span(self.days)} it is still in orbit{' and working' if works else ', but no longer working'}."
            elif o["end"] == DOWN:
                end = "It came down" + (f" {self.when(o)}" if o["ended"] else "") + "."
            else:
                end = "It has been lost from tracking." if o["end"] == LOST else "It left Earth orbit."
            return f"One {self.one} went up {tell}. {end}"
        more = note(f"<p>The launch record counts {n(r['payloads'])} payloads. The satellite catalogue lists {n(count)}, so this page uses {n(count)}.</p>{GCAT}") if r["payloads"] else ""
        end = ("All are still in orbit" if up == count else still if up else "All have come down" if len(self.down) == count else "None is still in Earth orbit")
        end += "" if not up else " and working" if works == up else f", and {n(works)} still work{'s' if works == 1 else ''}" if works else ", and none still works"
        return f"<b>{n(count)} {self.more}</b> went up on one rocket {tell}.{more} {end}."

    @staticmethod
    def when(o, short=False):
        """When an object came down, no closer than GCAT dates it."""
        vague = re.match(r"^(month|year|decade|quarter|century)", o["ended_precision"] or "")
        return f"around {o['ended'][:4]}" if vague else ("" if short else "on ") + day(o["ended"], short)

    def carried(self):
        """The heading over what it carried."""
        sats, debris, debris_up = len(self.satellites), *self.r["debris"]
        total, up = len(self.objects) + debris, sum(o["end"] == UP for o in self.objects) + debris_up
        if self.lost:
            return "What was lost"
        if not total:
            return "What it carried"
        if sats < 2:
            return ("It is still up there" if total == 1 else "Both pieces are still up there" if total == 2 else f"All {n(total)} pieces are still up there") if up == total else (
                f"{n(up)} of {many(total, 'piece')} {'is' if up == 1 else 'are'} still up" if up else "All of it has come down")
        if not self.down:
            return "Neither satellite has come down" if sats == 2 and self.more == "satellites" else f"None of the {n(sats)} {self.more} has come down"
        ends = sorted(o["ended"] for o in self.down if o["ended"])
        half = ends[(sats + 1) // 2 - 1] if len(ends) >= (sats + 1) // 2 else None
        if half and sats > 4:
            return f"Half of its {self.more} had come down within {span(_between(self.r['date'], half))}"
        return f"{n(len(self.down))} of {n(sats)} {self.more} {'has' if len(self.down) == 1 else 'have'} come down so far"

    def where_now(self, o):
        if o["end"] == UP:
            return "Still in orbit" + ("" if o["kind"] != SATELLITE else ", working" if o["works"] else ", no longer working")
        if o["end"] == DOWN:
            return f"Came down {self.when(o, True)}" if o["ended"] else "Came down"
        return {NEVER: "Never reached orbit", LOST: "Lost from tracking", AWAY: "Left Earth orbit"}[o["end"]]

    def in_order(self):
        """What it carried, those still up and working first, then stages and parts."""
        return sorted(self.satellites, key=lambda o: (o["end"] != UP, not o["works"], [-ord(c) for c in o["ended"] or ""], o["name"] or "")) + self.others


def _fact(term, value):
    return f"<dt>{term}</dt><dd>{value}</dd>" if value else ""


def _facts(x, total):
    r, (site, where, *_) = x.r, x.r["site"]
    when = f"{x.day}, {r['date'][11:16]} UTC" if len(r["date"]) > 10 else f"{x.day}, time not recorded"
    flight = ""
    if r["flight"]:
        group = "" if r["rocket"] == r["version"] else f" for {esc(r['rocket'])}"
        flight = f', flight {n(r["flight"])} of {n(total)}{group}. <a href="{EVERY}?rocket={_q(r["rocket"])}" id="lv-same-rocket">See them all</a>'
    high = r["reached_km"]
    height = None if not high else ("Beyond the Moon’s distance, or close to it" if high > 99999 else
                                    f"{'About ' if not x.lost or r['reached_estimated'] else ''}{n(high) if high >= 1 else 'under 1'} km")
    tag = note("<p>The launch’s number in GCAT. “2021-006” is the sixth launch of 2021 to reach orbit; F marks a failure. Launches before 1963 have a Greek "
               f"letter in place of a number.</p>{GCAT}")
    return ('<dl class="st-lv-fx">' + _fact("Left" if r["outcome"] < LOST_ON_PAD else "Due to leave", when)
            + _fact("From", esc(site) + (f", {esc(where)}" if where else "") + (f", pad {esc(r['pad'])}" if r["pad"] else ""))
            + _fact("Rocket", esc(r["version"]) + flight)
            + _fact("Launched by", ", ".join(esc(v) for v in (r["agency"], r["launched_by"]) if v and v not in ("Sea Launch company",)))
            + ("" if x.lost and r["outcome"] == FAILED else _fact("Outcome", x.outcome())) + _fact("Highest point", height)
            + _fact("Also listed as", esc(r["other_name"]) if r["other_name"] else None) + _fact("Launch number", esc(r["tag"]) + tag) + "</dl>")


def _q(text):
    from urllib.parse import quote
    return quote(text)


def _story(x):
    r, story = x.r, STORIES.get(x.r["tag"])
    if not story and not r["cause"]:
        return ""
    unsure = "Not certain: " if r["cause_uncertain"] else ""
    said = f"{unsure}{esc(r['cause'])}" if r["cause"] else ""
    out = f"<h2>{esc(story[0]) if story else 'Why it failed' if r['outcome'] >= FAILED else 'What went wrong'}</h2>"
    out += f'<p class="st-lv-p">{esc(story[1])}{note(f"<p>Source: <a href={json.dumps(story[3])} target=_blank rel=noopener>{esc(story[2])}</a></p>")}</p>' if story else f'<p class="st-lv-p">{said}</p>'
    if story and said:
        out += f'<p class="st-lv-p">The catalogue’s wording: {said}{note(GCAT)}</p>'
    elif r["note"]:
        out += f'<p class="st-lv-p">GCAT’s note: “{esc(r["note"])}”.</p>'
    if x.lost and r["again"]:
        slug, name, when, outcome = r["again"]
        gap = _between(r["date"], when)
        out += (f'<p class="st-lv-p">This kind of rocket flew again {"the same day" if gap < 1 else span(gap) + " later"}{", and failed too" if outcome == FAILED else ""}: '
                f'<a href="{BASE}/{slug}" id="lv-again">{esc(name or "Unnamed launch")}, {day(when)}</a>.</p>')
    far = ('<div><h3>How far it got</h3><div class="st-lv-ll" id="lv-far"></div></div>' if x.lost and (r["reached_km"] or 0) > 0 else "")
    return f'<section class="st-lv-sec"><div class="st-lv-w st-lv-two"><div>{out}</div>{far}</div></section>'


def _table(x):
    rows = []
    for i, o in enumerate(x.in_order()):
        name = esc(o["name"] or "Unnamed")
        first = (f'<a href="{o["href"]}">{name}</a>' if o["href"] else f"<b>{name}</b>") + (f"<small>No. {o['satcat_id']}</small>" if o["satcat_id"] else "")
        kind = KIND.get(o["kind"]) or esc(o["purpose"] or "Satellite")
        mass = f"<small>{weight(o['mass_kg'])}{', estimated' if o['mass_estimated'] else ''}</small>" if o["mass_kg"] else ""
        rows.append(f'<tr{" hidden" if i >= ROWS else ""}><td>{first}</td><td>{kind}{mass}</td><td>{esc(_owner(o))}</td><td>{x.where_now(o)}</td></tr>')
    more = f'<button type="button" class="st-lv-tl" id="lv-objects-all">Show all {n(len(rows))}</button>' if len(rows) > ROWS else ""
    return (f'<table class="st-lv-lt st-lv-ob"><thead><tr><th>Object</th><th>Kind</th><th>Owner</th><th>{"What became of it" if x.lost else "Where it is now"}</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>{more}')


def _owner(o):
    return re.sub(r"^SpaceX/Seattle$", "SpaceX", o["owner"] or "Not given")


def _crumbs(last=None):
    """"Launches / Every launch", or "Launches / Every launch / <one launch>": the subject's way in first."""
    here = f'<a href="{EVERY}" id="lv-crumb-every">Every launch</a> / {esc(last)}' if last else "Every launch"
    return f'<nav class="st-lv-cr" aria-label="Where you are"><a href="{BASE}" id="lv-crumb-launches">Launches</a> / {here}</nav>'


def _page(kind, config, body):
    return f'<div class="st-lv" id="page-launch-{kind}" data-page="{kind}" data-config="{esc(json.dumps(config, ensure_ascii=False))}">{body}</div>'


def _sky(label):
    return (f'<div class="st-lv-sky" id="lv-sky"><canvas role="img" aria-label="{esc(label)}"></canvas><canvas aria-hidden="true"></canvas>'
            '<p class="st-lv-off" hidden>Your browser can’t draw the 3D globe. Everything else on this page works without it.</p></div>')


def launch_page(history, slug, records, fallen, at, config):
    """The page of one launch, or None. `records`: the current orbits' store (data_select.RecordStore); `fallen`: the objects with a
    re-entry page (reentry_records.Records). Either may be None: the objects are then listed without links."""
    r = history.get(slug)
    if r is None:
        return None
    x = Launch(r, at)
    wanted = {o["satcat_id"] for o in x.objects if o["satcat_id"]}
    tracked = records.several(wanted) if records is not None and wanted else {}
    drawn, orbits = [], []
    for o in x.objects:
        now_ = tracked.get(o["satcat_id"])
        o["href"] = f"/satellite/{o['satcat_id']}" if now_ else f"/re-entries/{o['satcat_id']}" if fallen is not None and o["satcat_id"] and o["satcat_id"] in fallen else None
        if o["end"] == UP and now_ and now_.get("mean_motion"):
            orbits.append([len(drawn), *(now_[k] for k in ("mean_motion", "eccentricity", "inclination", "ra_of_asc_node", "arg_of_pericenter", "mean_anomaly")), now_["epoch"][:19]])
        drawn.append([o["name"], o["kind"], o["end"], o["ended"], o["works"], _owner(o), int(bool(re.match(r"^(month|year|decade|quarter|century)", o["ended_precision"] or "")))])
    live, debris, lines = len(orbits), r["debris"], len(x.objects)
    shown = next((o for o in x.in_order() if o["end"] == UP and o["satcat_id"] in tracked), None)
    act = ""
    if shown:
        label = "it" if len(x.up) == 1 and shown["kind"] == SATELLITE else esc(shown["name"] or "it")
        act = f'<a class="st-lv-go" id="lv-tracker" href="/sat_visualisation#v=1&amp;sat={shown["satcat_id"]}">See {label} on the tracker</a>'
    flew = r["outcome"] < LOST_ON_PAD and history.has_paths and r["site"][2] is not None
    lift = f'<span class="st-lv-nw"><button type="button" class="st-lv-tl" id="lv-lift">Watch it go up</button>{note(PATHS)}</span>' if flew else ""
    hint = (f'<p class="st-lv-hint">Lines show where {"the object that is still tracked goes" if live == 1 else f"the {n(live)} objects still tracked go"} today. '
            '<span class="is-works">Blue</span> works, grey is silent, <span class="is-part">orange</span> is a rocket stage or other part. High orbits are drawn closer '
            "than they are.</p>") if live else ""
    switch = ('<div class="st-lv-seg" role="group" aria-label="What to show"><button type="button" id="lv-show-lines" aria-pressed="true">How long each lasted</button>'
              '<button type="button" id="lv-show-list" aria-pressed="false">The full list</button></div>') if lines > FEW and not x.lost else ""
    chart = (f'<div id="lv-lines"><p class="st-lv-p">Each line is one object, from launch until it came down{", or until today" if any(o["end"] == UP for o in x.objects) else ""}. '
             'Point at one, or press it, to see which it is.</p><div class="st-lv-ky"></div><div class="st-lv-ll" id="lv-life" tabindex="0" role="group" aria-label="Time in orbit of each object. '
             'The arrow keys move between them."></div><p class="st-lv-cap" id="lv-cap" aria-live="polite"></p></div>') if lines and not x.lost else ""
    pieces = (f'<p class="st-lv-p">Another <b>{n(debris[0])}</b> {"piece" if debris[0] == 1 else "pieces"} of debris {"has" if debris[0] == 1 else "have"} been catalogued from this launch. '
              f'{"It is still in orbit" if debris == [1, 1] else f"<b>{n(debris[1])}</b> of them {"is" if debris[1] == 1 else "are"} still in orbit" if debris[1] else "None is still in orbit"}.</p>') if debris[0] else ""
    story = STORIES.get(r["tag"])
    table = (f'<div id="lv-objects"{" hidden" if switch else ""}>{_table(x)}</div>' if lines else
             f'<p class="st-lv-p">{"The catalogue lists nothing for this launch." if history.has_objects else "The satellite catalogue isn’t available right now, so what it carried can’t be listed."}</p>')
    step = "".join(f'<a href="{BASE}/{v[0]}" id="lv-{k}"><small>{words}, {day(v[2], True)}</small><b>{esc(v[1] or "Unnamed launch")}</b></a>' if v else "<span></span>"
                   for k, words, v in (("before", "Launch before", r["before"]), ("after", "Next launch", r["after"])))
    site, year = r["site"][0], r["date"][:4]
    data = {"slug": slug, "tag": r["tag"], "date": r["date"], "today": f"{at:%Y-%m-%d}", "going": r["going"], "tilt_deg": r["tilt_deg"], "highest_km": r["highest_km"],
            "reached_km": r["reached_km"], "site": r["site"], "shape": r["shape"], "fields": ["name", "kind", "end", "ended", "works", "owner", "ended_vague"], "objects": drawn,
            "orbit_fields": ["object", "mean_motion", "eccentricity", "inclination", "ra_of_asc_node", "arg_of_pericenter", "mean_anomaly", "epoch"], "orbits": orbits, "lifted": flew}
    body = (
        f'<div class="st-lv-w st-lv-hd">{_crumbs(x.name)}{topic_tabs("launches", "every")}</div>'
        f'<section class="st-lv-stage st-lv-one">{_sky(f"Globe turned to {site}, with the paths of what is still in orbit")}<div class="st-lv-w st-lv-side"><h1 id="lv-title">{esc(x.heading())}</h1>'
        f'<p class="st-lv-lede">{x.lead()}</p><div class="st-lv-pan"><div class="st-lv-rdw">{_facts(x, history.rocket_flights.get(r["rocket"], 0))}<figure id="lv-rocket" aria-hidden="true"></figure></div>'
        f'<div class="st-lv-act">{act}{lift}<button type="button" class="st-lv-tl" id="lv-copy">Copy a link to this page</button></div></div></div>{hint}</section>'
        f'{_story(x)}<section class="st-lv-sec"><div class="st-lv-w"><h2>{x.carried()}</h2>{switch}{chart}{pieces}'
        + (f'<p class="st-lv-p">{story[4]}{note("<p>Source: <a href=https://sci.esa.int/web/cluster/-/33313-launch-campaign target=_blank rel=noopener>ESA, Cluster launch campaign</a></p>")}</p>' if story and story[4] else "")
        + f'{table}</div></section><section class="st-lv-sec st-lv-last"><div class="st-lv-w"><nav class="st-lv-pn" aria-label="Launches before and after">{step}</nav>'
        f'<p class="st-lv-lk"><a class="st-lv-tl" id="lv-from-site" href="{EVERY}?site={_q(site)}">Launches from {esc(site)} ›</a><a class="st-lv-tl" id="lv-in-year" href="{EVERY}?year={year}">Launches in {year} ›</a>'
        f'<a class="st-lv-tl" id="lv-coming" href="{BASE}">Coming up ›</a></p><p class="st-lv-fine">Launch, satellites and dates: GCAT (J. McDowell, planet4589.org), CC BY 4.0. Orbits: USSPACECOM via '
        'Space-Track.org. Public element sets must not be used for conjunction (collision) assessment.</p></div></section>'
        f'<script type="application/json" id="lv-data">{json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", chr(92) + "u003c")}</script>')
    return _page("one", config, body)


# --- every launch --------------------------------------------------------------------------------------------------------

def _switch(on, both):
    if not both:
        return ""
    return ('<nav class="st-lv-seg st-lv-views" aria-label="Views of every launch">'
            + "".join(f'<a href="{href}" id="lv-view-{key}"{" aria-current=\"page\"" if key == on else ""}>{label}</a>'
                      for key, label, href in (("every", "Every launch", EVERY), ("countries", "Who launched the most", COUNTRIES))) + "</nav>")


def _head(on, both):
    return f'<div class="st-lv-w st-lv-hd">{_crumbs()}{topic_tabs("launches", "every")}{_switch(on, both)}</div>'


COUNT = ("<p>Every rocket that set off for orbit or beyond, whether or not it got there. Flights that were never meant to reach orbit are left out, and so are "
         "{pad} rockets lost or stopped before lift-off.</p><p>A country here is the one that launched the rocket, so a Soviet rocket from Kazakhstan counts as Soviet. The Soviet "
         f"Union ends in December 1991. Europe is ESA, its member states and Arianespace.</p>{GCAT}")


def every_page(history, countries, config):
    """The Every launch page. `countries`: the other view's HTML, "" when it can't be drawn."""
    if history is None:
        return _page("none", {}, f'{_head("every", bool(countries))}<div class="st-lv-w st-lv-none"><h1 id="lv-title">Every launch</h1><p class="st-lv-lede">The list of past '
                     f'launches isn’t available right now. Reload the page in a few minutes to try again.</p></div>')
    selects = (("by", "Launched by", "Any country"), ("site", "Launch site", "Any site"), ("rocket", "Rocket", "Any rocket"), ("for", "What it was for", "Anything"),
               ("outcome", "What happened", "Every launch"))
    picks = (("beyond", "Moon and planets"), ("crew", "Human spaceflight"), ("many", "50 satellites or more"), ("failed", "Failures"))
    groups = (("year", "Year"), ("rocket", "Rocket"), ("site", "Launch site"), ("by", "Launched by"))
    pad = history.count - history.flights
    body = (
        f'{_head("every", bool(countries))}<div class="st-lv-top"><section class="st-lv-stage st-lv-evs">{_sky("Globe with the path of each launch chosen, from its launch site")}'
        f'<div class="st-lv-w st-lv-side"><h1 id="lv-title">Every launch since {history.first_year}</h1><p class="st-lv-lede"><b>{n(history.flights)}</b> rockets have set off for orbit. '
        f'{"Watch them go, or find one" if history.has_paths else "Find one here"}.{note(COUNT.format(pad=n(pad)))}</p>'
        '<label class="st-lv-sel st-lv-sb" for="lv-find">Find a launch<input id="lv-find" type="search" autocomplete="off" enterkeyhint="search" placeholder="Mission, satellite, rocket or date"></label>'
        '<div class="st-lv-pan" id="lv-panel"><p class="st-lv-fine">Loading every launch…</p></div></div>'
        + (f'<p class="st-lv-hint">Each line is one launch at its real tilt. When there are many, launches on the same path share a line. Heights are squeezed.{note(PATHS)}</p>' if history.has_paths else
           '<p class="st-lv-hint">Each mark is a launch site, with its launches.</p>')
        + '</section><section class="st-lv-bar" aria-label="Narrow it down"><div class="st-lv-w"><div class="st-lv-fb">'
        + "".join(f'<label class="st-lv-sel" for="lv-pick-{k}"{"" if k != "by" or history.has_paths else " hidden"}>{label}<select id="lv-pick-{k}"><option value="">{every}</option></select></label>' for k, label, every in selects)
        + '</div><div class="st-lv-ys" id="lv-years"></div><div class="st-lv-qp"><span>Try:</span>'
        + "".join(f'<button type="button" class="st-lv-tl" id="lv-try-{k}" data-try="{k}">{label}</button>' for k, label in picks)
        + '</div></div></section></div><section class="st-lv-list" id="lv-list"><div class="st-lv-w"><div class="st-lv-rh"><p id="lv-found" aria-live="polite"></p>'
        '<div class="st-lv-seg" role="group" aria-label="Group the list by">'
        + "".join(f'<button type="button" id="lv-group-{k}" data-group="{k}" aria-pressed="{"true" if k == "year" else "false"}">{label}</button>' for k, label in groups)
        + '</div></div><div class="st-lv-act"><button type="button" class="st-lv-tl" id="lv-download">Download this list</button><button type="button" class="st-lv-tl" id="lv-clear">Clear every choice</button></div>'
        f'<div id="lv-rows"></div><p class="st-lv-fine">Figures run to {day(history.newest)}. “Still up” counts satellites, not rocket stages or debris. Most failed launches have no purpose on record. '
        'Where a launch shows two numbers, the launch record counts everything on board, and the satellite catalogue only what was tracked in orbit on its own. Past launches: GCAT (J. McDowell, '
        'planet4589.org), CC BY 4.0. <a href="/data/launches_past" id="lv-data">Get this data</a></p></div></section>')
    return _page("every", config, body)


def countries_page(history, countries):
    if not countries:
        return None
    since = history.first_year if history is not None else 1957
    return _page("countries", {}, f'{_head("countries", history is not None)}<div class="st-lv-w st-lv-cs"><h1 id="lv-title">Who launched the most, since {since}</h1><p class="st-lv-lede">Every rocket '
                 f'that set off for orbit or beyond, by the country it left from.</p><div id="pane-launches-over">{countries}</div>'
                 '<p class="st-lv-fine"><a href="/data/history_yearly?measure=orbital_launches" id="lv-data">Get this data</a></p></div>')


def fragment(part, history, countries, records, fallen, at):
    """/explore/fragment/launches/<part>: every, countries, or a launch's slug; None when there is no such page."""
    from app.core.viewer import launch_history_config
    if part == "countries":
        return countries_page(history, countries)
    if part == "every":
        return every_page(history, countries, launch_history_config(True) if history is not None else {})
    return launch_page(history, part, records, fallen, at, launch_history_config(False)) if history is not None else None


# --- for the head of the page, the sitemap and the 404s (app/core/page_intro.py) -------------------------------------------

def words(history, slug, at):
    """(title, description, heading, [paragraphs]) of a launch's page, or None."""
    r = history.get(slug) if history is not None else None
    if r is None:
        return None
    x = Launch(r, at)
    plain = lambda text: html.unescape(re.sub(r"<button.*?</button>|<[^>]+>", "", text))  # noqa: E731
    lead = plain(x.lead())
    site = ", ".join(v for v in r["site"][:2] if v)
    return (f"{x.name}: {'launch failure' if x.lost else 'launch'}, {x.day} · SatTrack",
            f"{lead} {r['version']} from {site}.",
            x.heading(), [lead, f"It {'flew' if r['outcome'] < LOST_ON_PAD else 'was to fly'} on {_article(r['version'])} from {site}."
                          + (f" {r['agency']} launched it." if r["agency"] and r["outcome"] < LOST_ON_PAD else ""),
                          "See what it carried, what became of each object, and where those still up are now. From GCAT, Jonathan McDowell’s catalogue."])


def _article(name):
    return f"{'an' if name[:1] in 'AEIO' else 'a'} {name}"
