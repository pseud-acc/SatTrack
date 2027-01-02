"""/fleets, the way into the Fleets section (D-120, entry page round 2, owner 29 Dec 2026): why fleets matter and what the
words mean, then every constellation, satellite system and large operator as a row that opens its page, beside one globe
that lights the group, or the row under the pointer, at once.

The server writes all of it, so it reads and links in full with no script and no WebGL. static/viewer/fleets_entry.js adds
the globe, the filters, the search and the small pictures; static/pages/fleets.js the kinds' tabs (#pane-fleet-...) and the
tables' sorting. Every figure is the one on the fleet's own page (figures()); what each fleet is for and who runs it come
from the fleet_facts dataset and the fleet_profiles dataset. Without that dataset the page is the same, less the filters."""
import json
import re

from app.core.explore_ui import share_of
from app.core.fleet_filings import script_tag as filings_script
from app.core.fleet_profile_pages import facts, title
from app.core.fleet_profile_text import OPERATOR_TITLES, OPERATORS, esc, num
from app.core.viewer import entry_script_url, profile_globe_config

KINDS = ("constellation", "system", "operator")
USES = {"internet": "Internet", "navigation": "Navigation", "augmentation": "Sharper navigation", "weather": "Weather",
        "rescue": "Rescue", "earth": "Earth watching", "messages": "Calls and messages", "relay": "Relay"}
CLASSES = {"B": "Companies", "C": "Space agencies and governments", "D": "Militaries"}   # GCAT's organisation classes
USE_OF = {"Tracking and Data Relay Satellite System (TDRSS)": "relay"}   # filed under messages with its own page's comparisons
MEANS = {
    "constellation": ("Many near-identical satellites working as one network.",
                      "The number and the spacing are what make it work: too few, and there are times with none overhead."),
    "system": ("Satellites that aren’t all alike but give one service together,",
               "such as GPS. Few in number, and used by billions of people."),
    "operator": ("Whoever runs the satellites:", "a company, a space agency or a military. One operator can run several fleets, "
                 "and one system can have several operators."),
}
MISSIONS = {"Imaging (optical)": "Mostly satellites that take pictures", "Imaging (radar)": "Mostly satellites that see with radar",
            "Communications": "Mostly communications satellites", "Signals intelligence": "Mostly satellites that listen for radio signals",
            "Technology and training": "Mostly test satellites", "Navigation": "Mostly navigation satellites",
            "Scientific studies": "Mostly science satellites", "Earth observing science": "Mostly satellites that study the Earth"}
NOT_A_COUNTRY = re.compile(r"Organi[sz]ation|Globalstar|Networks|Soci|Orbital|Agency")   # Space-Track's owners include organisations
WORDS = {"1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "9": "nine", "10": "ten"}


def listing(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def mission(f):
    label = f.facts.get("purpose")
    return "" if not label else MISSIONS.get(label) or ("Mostly weather satellites" if label.startswith("Meteor") else f"Mostly {label.lower()}")


class Entry:
    """The page for one data copy. store: app/core/fleet_pages.py FleetStore."""

    def __init__(self, store, info):
        self.store, self.info = store, info
        self.filings = store.filings()      # the US filings on these pages (D-151), or None
        by_size = lambda f: (-store.figures(f)[0], title(f.name).lower(), f.name)
        self.rows = {"constellation": sorted(store.of_kind("constellation"), key=by_size), "system": sorted(store.of_kind("system"), key=by_size),
                     "operator": store.index_operators()}
        self.kinds = [k for k in KINDS if self.rows[k]]
        self.named = {(f.kind, f.name): f for k in self.kinds for f in self.rows[k]}

    # ---- one row ----
    def dataset(self, f):
        return (self.store.profiles.operators.get(f.name) if self.store.profiles else None) or {}

    def use(self, f):
        """The filter a row is under: what a fleet is for, or what kind of organisation an operator is; None when unknown."""
        if f.kind == "operator":
            got = self.dataset(f).get("organisation_class")
            return got if got in CLASSES else None
        got = USE_OF.get(f.name) or (self.store.profiles.peers[(f.kind, f.name)]["service"] if self.store.has_profile(f) else None)
        return got if got in USES else None

    def why(self, f):
        """What it is, in one line."""
        known = facts()["fleets"].get(f.name, {})
        if known.get("headline"):
            return known["headline"]
        if f.kind != "operator":
            text = (known.get("purpose") or {}).get("text", "")
            return text.split(". ")[0].rstrip(".") or mission(f)
        if f.working and not f.working_now:
            return "Its orbits aren’t public"
        main = self.dataset(f).get("main_fleet_name")
        if main:
            return f"Runs {title(main)}"
        runs = [(g, c) for g, c in self.store.own_fleets(f) if c >= g.working_now / 2][:3]   # its own, not a satellite or two in another's
        if runs:
            rest = ", among others" if sum(c for _, c in runs) < .95 * f.working_now else ""
            return f"Runs {listing([title(g.name) for g, _ in runs])}{rest}"
        return mission(f)

    def who(self, f):
        """Who runs a fleet; where an operator is from, with its full name when the short one doesn't say it."""
        if f.kind != "operator":
            runs = f.facts.get("operators") or []
            names = list(dict.fromkeys(OPERATORS.get(n, n) for n, _ in runs))
            if not names or names[0] == title(f.name):
                return ""
            others = " and others" if len(names) > 1 and runs[0][1] < .8 * f.working_now else ""
            name = f"the {names[0]}" if names[0].startswith(("US ", "European Union")) else names[0]
            return ("Aboard satellites run by " if f.hosted else "Run by ") + name + others
        full = re.sub(r" \(.*\)$", "", self.dataset(f).get("organisation_name") or "")
        plain = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
        if f.name in OPERATOR_TITLES or plain(full).startswith(plain(title(f.name).split(" (")[0])):
            full = ""
        country = (f.facts.get("owners") or [("", 0)])[0][0].replace("Russian Federation", "Russia")
        return ", ".join(x for x in (full, "" if NOT_A_COUNTRY.search(country) or country in full else country) if x)

    def row(self, f):
        use, why, who = self.use(f), self.why(f), self.who(f)
        find = " ".join(x for x in (f.name, USES.get(use) or CLASSES.get(use), f.facts.get("purpose")) if x)
        return (f'<li><a id="fleet-row-{f.key}" href="/fleets/{esc(f.slug)}" data-fleet="{esc(f.slug)}" data-use="{use or ""}" data-find="{esc(find)}">'
                f'<b>{esc(title(f.name))}</b><span class="fe-n">{num(self.store.figures(f)[0])}</span>'
                + (f"<span>{esc(why)}</span>" if why else "") + (f"<small>{esc(who)}</small>" if who else "")
                + (self.filings.row_line(f) if self.filings else "")
                + '<span class="fe-go" aria-hidden="true">›</span></a></li>')

    # ---- the top ----
    def top(self):
        """The finding: one company's share of all working satellites, or, should that end, the largest fleet."""
        store, fleets = self.store, [f for k in ("constellation", "system") for f in self.rows[k]]
        if not fleets:
            return "Fleets", "Constellations, satellite systems and operators, each with a page of its own."
        big = max(fleets, key=lambda f: (store.figures(f)[0], f.name))
        rest = ("The rest belong to rival networks, navigation systems, space agencies and militaries. Pick any fleet to see where it "
                "flies and where it’s heading.")
        name, working = title(big.name), num(store.figures(big)[0])
        runs = big.facts.get("operators") or []
        if big.commercial and runs and runs[0][1] >= .95 * big.working_now and big.working_now > .2 * store.working_public:
            share = re.sub(r"^(\d+) in (\d+)", lambda m: f"{WORDS[m[1]]} in {WORDS[m[2]]}", share_of(big.working_now, store.working_public, "working satellites"))
            return f"One company runs {share}", f"{esc(OPERATORS.get(runs[0][0], runs[0][0]))}’s {esc(name)} has <b>{working}</b>. {rest}"
        return "Who runs the satellites", f"The largest fleet, {esc(name)}, has <b>{working}</b>. {rest}"

    def context(self):
        """Four short answers, one at a time."""
        store, rows = self.store, self.rows
        lit = {k: set().union(*(f.lit for f in rows[k])) for k in self.kinds}
        panes = []
        go = lambda ident, words, kind, use="": f'<button type="button" class="fe-js" id="{ident}" data-kind="{kind}" data-use="{use}">{words}</button>'
        why = ""
        if "constellation" in lit:
            added = sum(store.figures(f)[1] or 0 for f in rows["constellation"])
            made = f" added <b>{num(added)}</b> working satellites this year. They now" if added > 0 else ""
            why += (f"<p>The {len(rows['constellation'])} constellations{made} make up <b>{round(100 * len(lit['constellation']) / max(1, store.working_public))}%</b> "
                    "of all the working satellites with public orbits, so a few organisations largely decide how crowded space gets.</p>")
        if "system" in lit:
            why += (f"<p>The {len(rows['system'])} systems have only <b>{num(len(lit['system']))}</b> satellites between them, yet maps on phones, weather "
                    "forecasts and distress calls depend on them.</p>")
        star = self.named.get(("constellation", "Starlink"))
        links = (f'<a id="fleet-why-starlink" href="/fleets/{star.slug}">See how Starlink got so big</a>' if star else "")
        if any(self.use(f) == "navigation" for f in rows["system"]):
            links += go("fleet-why-navigation", "Show the navigation systems", "system", "navigation")
        panes.append(("why", "Why it matters", why + f'<p class="fe-links">{links}</p>'))
        oneweb, beidou, esa = (self.named.get(key) for key in (("constellation", "OneWeb"), ("system", "Beidou"), ("operator", "ESA")))
        cards = [("Constellation", "constellation", oneweb, "Near-identical satellites working as one network." + (
                      f" OneWeb’s {num(store.figures(oneweb)[0])} all fly the same way, so one is always coming over." if oneweb else "")),
                 ("Satellite system", "system", beidou, "Different satellites, one service." + (
                      " BeiDou mixes satellites that circle the Earth with others that stay over Asia." if beidou else "")),
                 ("Operator", "operator", esa, "Whoever runs them." + (
                      f" The European Space Agency’s {num(store.figures(esa)[0])} do many jobs, in many different orbits." if esa else ""))]
        words = "".join((f'<div>{f"""<canvas class="fe-js" data-fleet="{esc(f.slug)}" aria-hidden="true"></canvas>""" if f else ""}<h3>{label}</h3><p>{text}</p>'
                         f'{go(f"fleet-words-{kind}", "Show " + {"constellation": "constellations", "system": "systems", "operator": "operators"}[kind], kind)}</div>')
                        for label, kind, f, text in cards if kind in lit)
        galileo, rescue = (self.named.get(("system", n)) for n in ("Galileo", "Search & Rescue (SARSAT)"))
        both = (" Galileo satellites also carry search and rescue equipment, so they belong to two systems, and they have an operator as well."
                if galileo and rescue and set(galileo.lit) & set(rescue.lit) else "")
        panes.append(("words", "What the words mean", f'<div class="fe-words">{words}</div><p>A satellite can count in more than one.{both}</p>'))
        dark = next((f for f in rows["operator"] if f.working and not f.working_now), None)
        hidden = ""
        if dark:
            whose = "America’s spy satellite agency, the NRO," if dark.name == "NRO" else esc(title(dark.name))
            hidden = f" Some have none: {whose} runs {num(store.figures(dark)[0])} that can be counted but not drawn."
        panes.append(("how", "How we group them", (
            '<p>Constellations and most systems come from the groups kept by <a id="fleet-how-celestrak" href="https://celestrak.org/NORAD/elements/">CelesTrak</a>. '
            'Operators come from <a id="fleet-how-gcat" href="https://planet4589.org/space/gcat/">GCAT</a>, Jonathan McDowell’s catalogue, which records who owns each '
            f"satellite{' today' if store.current else ''}.</p><p>The globe shows satellites with a public orbit.{hidden}</p>")))
        panes.append(("inside", "What’s on each page", (
            "<p>Where the fleet is right now, and how many are over your home. How fast it’s growing, and how many more it’s allowed to launch. "
            "Every launch in order, with the failures. Its close passes, and which of its satellites are coming down.</p>"
            "<p>Plans and rulings appear where a regulator or the operator has published them."
            + (" For US licences, each decision by the FCC (Federal Communications Commission), the US regulator, links to the FCC’s own document."
               if store.lists_fcc_decisions() else "") + "</p>")))
        buttons = "".join(f'<button type="button" id="fleet-about-{k}" data-about="{k}" aria-pressed="{"true" if i == 0 else "false"}">{label}</button>'
                          for i, (k, label, _) in enumerate(panes))
        return (f'<section class="fe-about" aria-label="About fleets"><div class="fe-tabs fe-js" role="group" aria-label="About fleets">{buttons}</div>'
                + "".join(f'<div class="fe-pane" data-about="{k}"><h2 class="fe-nojs">{label}</h2>{body}</div>' for k, label, body in panes) + "</section>")

    # ---- the kinds ----
    def pane(self, k, more, notes):
        """A kind: what the word means, its filters, the globe's place, its rows, and the same fleets as a table."""
        store, rows = self.store, self.rows[k]
        lead, rest = MEANS[k]
        d = store.definition(k)
        ident = f"fleet-what-{k}"
        source = self.info(f"{ident}-src", f'{esc(d["text"])} Source: <a id="{ident}-src" href="{esc(d["url"])}">{esc(d["source"])}</a>')
        labels = CLASSES if k == "operator" else USES
        have = [u for u in labels if any(self.use(f) == u for f in rows)]
        uses = ("" if len(have) < 2 else f'<div class="fe-tabs fe-uses fe-js" role="group" aria-label="Narrow it down">' + "".join(
            f'<button type="button" id="fleet-use-{k}-{u or "all"}" data-use="{u}" aria-pressed="{"false" if u else "true"}">{labels.get(u, "All")}</button>' for u in ["", *have]) + "</div>")
        plural = store.plural(k)
        planned = self.filings.new_companies(k, rows) if self.filings and k != "system" else ""
        return (f'<div class="x-tabpane fl-pane fe-kind" id="pane-fleet-{k}s" data-kind="{k}" role="tabpanel" aria-labelledby="tab-fleet-{k}s">'
                f'<p class="fl-what" id="{ident}"><b>{lead}</b> {rest} {source}</p>{store.heading(k, len(rows))}{uses}'
                f'<div class="fe-two"><div class="fe-slot"></div><div><ul class="fe-list">{"".join(map(self.row, rows))}</ul>{more}{planned}</div></div>'
                f'<details class="fe-table" id="fleet-compare-{k}s"><summary>{plural} in a table: growth this year, how many have stopped working, and the trend</summary>'
                f'<p class="x-cap">{esc(notes)}</p>{store.league(k, rows)}</details></div>')

    def render(self, stations, more, notes, foot):
        h1, say = self.top()
        config = {"globe": profile_globe_config(), "members": "/fleets/index.json", "land": "/fleets/land.json"}
        tabs = "".join(f'<a class="fe-big" role="tab" id="tab-fleet-{k}s" href="#pane-fleet-{k}s" aria-controls="pane-fleet-{k}s" '
                       f'aria-selected="{"true" if i == 0 else "false"}">{self.store.plural(k)} <span>{len(self.rows[k])}</span></a>' for i, k in enumerate(self.kinds))
        return ('<div class="x-frame"><main class="x-page x-sat fl-page fl-index fe" id="page-fleets" '
                f'data-config="{esc(json.dumps(config, separators=(",", ":")))}"><div class="fe-top"><div><h1>{h1}</h1>'
                f'<p class="fe-say" id="fleet-finding">{say}</p></div>{stations}</div>{self.context()}'
                f'<div class="fe-pick"><div class="fl-tabs fe-switch" role="tablist" aria-label="Kinds of fleet">{tabs}</div>'
                '<input class="fe-find fe-js" id="fleet-find" type="search" autocomplete="off" placeholder="Find any fleet or operator" aria-label="Find any fleet or operator"></div>'
                + (self.filings.way_in() if self.filings else "") +
                '<div class="fe-kind" id="fleet-found" hidden><p class="fl-what" role="status" id="fleet-found-count"></p><div class="fe-two"><div class="fe-slot"></div><div id="fleet-found-rows"></div></div></div>'
                + "".join(self.pane(k, more if k == "operator" else "", notes[k]) for k in self.kinds)
                + '<div class="fe-globe fe-js" id="fleet-globe" hidden><p id="fleet-caption" role="status"></p><div class="fe-sky" aria-hidden="true"><canvas></canvas><canvas></canvas></div></div>'
                f'{foot}</main></div><script type="module" src="{entry_script_url()}"></script>' + (filings_script() if self.filings else ""))

    def members(self):
        """{address: the working satellites with a public orbit, each number less the one before}, for the globe."""
        steps = lambda ids: [b - a for a, b in zip([0, *ids], ids)]
        return json.dumps({f.slug: steps(list(f.lit)) for f in self.named.values()}, separators=(",", ":")).encode()
