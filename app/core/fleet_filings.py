"""The US satellite filings on the Fleets pages (D-151, part 2): the way in on /fleets, a line on a fleet's row, the planned
fleets at /fleets/planned, and the tower on a fleet's page: what it flies, what it may fly, what it has asked for.

A filing is matched to a fleet by fixed rules only (Match); a company no rule matches stays with no fleet, and its requests
are still on the planned page and in the list. What a fleet may fly comes from the regulators' decisions the fleet_facts
dataset holds, each with its document; what is asked for from the filings (app/core/fcc_filings.py). With either missing the
pages leave out what only it says.

The server writes every word and number. static/pages/fleet_filings.js adds the switch that hides the filings (kept in the
browser, the same on every Fleets page), lines each label up with its floor, and enlarges the ruler."""
import re
from collections import namedtuple
from functools import lru_cache
from urllib.parse import quote

from app.core import fcc_filings as fcc
from app.core.explore_ui import and_list
from app.core.fcc_filings import document, notice_name
from app.core.fleet_profile_pages import title
from app.core.fleet_profile_text import OPERATORS, day, esc, num
from app.core.page_shell import PAGES, SITE, _versioned

ROUTE = "/fleets/planned"
LIST = "/data/fcc_filings"
FCC = "FCC (US)"
CREDIT = "US Federal Communications Commission (FCC)"
FROM = f"{CREDIT}, which only covers companies that ask to serve the US or launch under a US licence."
SOME = 12            # planned fleets on the ruler, and requests with no number under it: the largest, the newest
TORN = 3             # a floor more than this many times all the others together is drawn torn, not to scale
LABEL_PX, TALLEST_PX = 150, 1500
WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")

OPENS = '<i class="st-icon st-icon-chevron-down ff-chev" aria-hidden="true"></i>'      # the site's own open and close mark

Floor = namedtuple("Floor", "satellites tone title lines due source fill at_most", defaults=("", (), "", "", 0, False))     # tone: now, ok, ask
Row = namedtuple("Row", "satellites at_most tone who what when status quote source company fleet working id")


def title_of(f):
    return title(f.name)


def word(n):
    return WORDS[n] if n < len(WORDS) else num(n)


def plain(name):
    """A company's name with what differs only by habit taken out: brackets, punctuation, the kind of company."""
    name = re.sub(r"\(.*?\)", " ", (name or "").lower()).replace(".", "")
    name = re.sub(r"\b(llc|inc|ltd|limited|corp|corporation|company|co|pbc|sa|sas|plc|gmbh|ag|bv)\b", " ", name)
    return re.sub(r"[^a-z0-9]", "", name)


def tidy(name):
    """A company's name as people say it: without its legal ending."""
    return re.sub(r",? +(L\.?L\.?C\.?|Inc\.?|Ltd\.?|Limited|Corp\.?|PBC|S\.A\.)$", "", name) or name


def undecided(f):
    """Still asking: no decision in the FCC's lists, and the filing system says pending and has no grant date for it, or doesn't
    hold the filing yet and an FCC notice announces the request. A filing granted in part keeps "Pending Review" there for the
    rest, and one known only from a later notice ("has satisfied the milestone ... this grant") may be decided long ago (D-151)."""
    return not f.said and not f.granted and (f.outcome == "waiting" or bool(not f.state and f.announced))


def about(text):
    """What a planned network is for, from the FCC's or the company's own words; the plain name when they name none of these."""
    if re.search(r"data ?-?cent(?:er|re)", text, re.I):
        return "Data centres in orbit"
    if re.search(r"direct[- ]to[- ](?:device|cell|phone)|connect directly to phones", text, re.I):
        return "Direct to phones"
    return "A new network"


def said_of(d):
    return f"{d['text']} {d.get('quote') or ''}"


def approved(d):
    new = fcc.in_force(d["url"])
    return ("Approved" if d["outcome"] == "granted" else "Partly approved") + f" {day(d['date'])}" + (
        f", reissued {day(new[2])} as {notice_name(new[0])}" if new else "")


def up_to(d):
    return bool(re.search(r"up to [\d,]+", d["text"], re.I))


class Match:
    """Which company's filings belong to which fleet, by the first of these that says so. Nothing is matched by hand.
      1. an FCC document that fleet_facts cites for one fleet only, and that names one company in the filings;
      2. a company whose exact name is in the words fleet_facts quotes for one fleet only;
      3. a company with the name of an operator, as the operators' dataset has it: that operator, and the fleet it runs;
      4. a company under the same FCC registration number as one already matched."""

    def __init__(self, ix, facts, operators):
        self.of = {}                          # company -> (kind or None, fleet or operator name)
        cited, quoted = {}, {}
        for name, record in facts.items():
            for d in record.get("decisions", []):
                cited.setdefault(document(d.get("url")), set()).add(name)
                for company in ix.names:
                    if len(company) > 8 and company in (d.get("quote") or ""):
                        quoted.setdefault(company, set()).add(name)
        for doc, fleets in cited.items():
            got = ix.by_notice.get(doc) or set()
            if len(fleets) == 1 and len(got) == 1 and "" not in got:
                self.of.setdefault(next(iter(got)), (None, next(iter(fleets))))
        for company, fleets in quoted.items():
            if len(fleets) == 1:
                self.of.setdefault(company, (None, next(iter(fleets))))
        named = {}
        for o in operators.values():
            named.setdefault(plain(o.get("organisation_name")), []).append(o)
        for company in ix.names:
            got = named.get(plain(company)) if plain(company) else None
            if got and len(got) == 1:
                o = got[0]
                self.of.setdefault(company, (o["main_fleet_kind"], o["main_fleet_name"]) if o.get("main_fleet_name") else ("operator", o["operator_name"]))
        for names in ix.one_registration:
            got = {self.of[n] for n in names if n in self.of}
            if len({name for _, name in got}) == 1:
                for n in names:
                    self.of.setdefault(n, next(iter(got)))


class FleetFilings:
    """The Fleets pages' filings for one data copy. store: app/core/fleet_pages.py FleetStore; info: its ⓘ."""

    def __init__(self, store, ix, info, facts):
        self.store, self.ix, self.info, self.facts = store, ix, info, facts
        self.match = Match(ix, facts, store.profiles.operators if store.profiles else {})
        by_name = {}
        for f in store.fleets + store.operators:
            by_name.setdefault((None if f.kind != "operator" else "operator", f.name), f)
        self.companies, self.fleet_of = {}, {}
        for company, (kind_, name) in self.match.of.items():
            f = by_name.get(("operator" if kind_ == "operator" else None, name))
            if f:
                self.fleet_of[company] = f
                self.companies.setdefault((f.kind, f.name), []).append(company)
        ruled = {document(d["url"]) for r in facts.values() for d in r.get("decisions", []) if d["outcome"].startswith(("granted", "refused"))} - {None}
        open_ = [f for f in ix.fleets if undecided(f) and not ruled & ix.papers[f.file]]      # a decision fleet_facts holds counts too
        self.asked = [f for f in open_ if f.satellites > 1]
        self.read = max(ix.icfs_read, ix.notices_read)[:10]
        self.rows = self._rows()
        self.unnumbered = [f for f in open_ if not f.satellites]

    # ---- what a fleet may fly and has asked for ----
    def working(self, f):
        return self.store.figures(f)[0]

    def who(self, f):
        """Who runs it, in the short form the site uses."""
        if f.kind == "operator":
            return title_of(f)
        runs = f.facts.get("operators") or []
        return OPERATORS.get(runs[0][0], runs[0][0]) if runs else title_of(f)

    def asked_by(self, f):
        mine = self.companies.get((f.kind, f.name), ())
        return sorted((a for a in self.asked if a.company in mine), key=lambda a: a.last)

    def licensed(self, f):
        """The steps of the US licence fleet_facts holds, smallest first."""
        return sorted((t for t in self.facts.get(f.name, {}).get("targets", []) if (t.get("deadline_meaning") or "").startswith("US licence")),
                      key=lambda t: t["satellites"])

    def extra(self, f):
        """Networks the FCC has approved beside the ones the licence steps count: an approval with a number of satellites that
        either has every date to fly them by still ahead, or answers a named request for a new system. One that shares a date
        with a licence step is inside it already."""
        ends = {t["deadline"] for t in self.licensed(f) if t["deadline"]}
        out = []
        for d in self.facts.get(f.name, {}).get("decisions", []):
            due = [x for x in d["deadlines"] if "in orbit" in x["text"]]
            if d["regulator"] != FCC or not d["outcome"].startswith("granted") or not d.get("satellites") or ends & {x["date"] for x in due}:
                continue
            if (due and all(x["date"] > self.store_day() for x in due)) or (not due and re.search(r"SAT-(?:LOA|PDR|LOI)-\d{8}-\d{5}", d.get("document") or "")):
                out.append((d, due))
        return out

    def store_day(self):
        return self.store.profiles.as_of if self.store.profiles else self.read

    def floors(self, f):
        """The tower, bottom first: ([Floor], the torn one or None). Empty when nothing is allowed or asked for beyond what flies."""
        now, steps, floors = self.working(f), self.licensed(f), []
        if steps:
            top = steps[-1]
            ahead = [t for t in steps if t["deadline"] and t["deadline"] > self.store_day()]
            due = "; ".join(f"{'all ' if t is top and len(ahead) > 1 else ''}{num(t['satellites'])} flying by {day(t['deadline'])}" for t in ahead)
            said = "<br>".join(f"{esc(t['label'])}: {num(t['satellites'])}. {self.paper(t)}" for t in steps)
            floors.append(Floor(top["satellites"], "ok", "Its main network", (), due, f"{said}<br>US licences: {CREDIT}.", fill=min(now, top["satellites"])))
        elif now:
            floors.append(Floor(now, "now", "Flying now", (), "", f"Working satellites counted by SatTrack on {day(self.store_day())}, as on the rest of this page."))
        for d, due in self.extra(f):
            when = "; ".join(f"{x['text'].removesuffix(' in orbit')} flying by {day(x['date'])}" for x in ([due[0], due[-1]] if len(due) > 1 else due))
            floors.append(Floor(d["satellites"], "ok", about(said_of(d)), (f"{approved(d)}. {d['text']}",), when[:1].upper() + when[1:] or "No deadline in our data",
                                self.paper(d), at_most=up_to(d)))
        for a in self.asked_by(f):
            floors.append(Floor(a.satellites, "ask", about(a.text), (self.asked_on(a) + ". " + self.no_decision(a),), "", f"<q>{esc(a.text)}</q><br>{self.filing_source(a)}", at_most=bool(a.at_most)))
        if len(floors) < 2 and not steps:
            return [], None
        torn = next((x for x in floors if x.satellites > TORN * sum(y.satellites for y in floors if y is not x)), None) if len(floors) > 1 else None
        return [x for x in floors if x is not torn], torn

    # ---- words ----
    def asked_on(self, a):
        return f"Asked {day(a.asked)}" if a.asked else f"In a notice of {day(a.last)}"

    def no_decision(self, a):
        return f"No decision found up to {day(self.read)}."

    def paper(self, fact):
        new, name = fcc.in_force(fact["url"]), esc(fact.get("document") or "FCC document")
        if new:
            says = "It says" if document(fact["url"]) == new[0] else "The first version says"
            quote_ = f' {says}: <q>{esc(fact["quote"])}</q>' if fact.get("quote") else ""
            return f'<a href="{esc(new[1])}" rel="noopener">{esc(notice_name(new[0]))}</a>, {day(new[2])}, in place of {esc(notice_name(new[3]))}, {day(fact["date"])}, which the FCC withdrew.{quote_}'
        quote_ = f' It says: <q>{esc(fact["quote"])}</q>' if fact.get("quote") else ""
        return f'<a href="{esc(fact["url"])}" rel="noopener">{esc(fact.get("document") or "FCC document")}</a>, {day(fact["date"])}.{quote_}'

    def filing_source(self, a):
        link = f', <a href="{esc(a.notice_url)}" rel="noopener">{esc(a.notice.replace("DA-", "DA ", 1))}</a>' if a.notice_url else ", filing system (ICFS)"
        return f"File {esc(a.file)}. {CREDIT}{link}."

    def line(self, f):
        """What a fleet's row adds: what it has asked for on top, else what it may fly beside its main network."""
        asked = self.asked_by(f)
        if asked:
            total = sum(a.satellites for a in asked)
            when = f", {day(asked[0].asked)}" if len(asked) == 1 and asked[0].asked else f", in {word(len(asked))} requests" if len(asked) > 1 else ""
            return f'<small class="ff-line"><i class="ff-k ff-ask"></i>US filings: <b>{num(total)}</b> more asked for{when}</small>'
        extra = self.extra(f)
        if extra:
            total = sum(d["satellites"] for d, _ in extra)
            return f'<small class="ff-line"><i class="ff-k ff-ok"></i>US filings: <b>{num(total)}</b> new satellites allowed, not flying yet</small>'
        return ""

    def row_line(self, f):
        """The same line on the operator that runs the fleet."""
        if f.kind == "operator" and self.store.profiles and not self.companies.get(("operator", f.name)):
            o = self.store.profiles.operators.get(f.name) or {}
            main = self.store._fleet_by_key_get(o.get("main_fleet_kind"), o.get("main_fleet_name")) if o.get("main_fleet_name") else None
            return self.line(main) if main else ""
        return self.line(f)

    # ---- the planned fleets ----
    def _rows(self):
        out = [Row(a.satellites, a.at_most, "ask", self.who(f) if (f := self.fleet_of.get(a.company)) else tidy(a.company) or "Company not given", about(a.text),
                   self.asked_on(a), self.no_decision(a), a.text, self.filing_source(a), a.company, f, self.working(f) if f else None, a.file) for a in self.asked]
        for f in {id(x): x for x in self.store.fleets if self.facts.get(x.name)}.values():
            for d, _due in self.extra(f):
                if d["satellites"] <= self.working(f):
                    continue            # as many as it already flies: not a fleet that is mostly on paper
                company = max(self.companies.get((f.kind, f.name), [""]), key=lambda c: self.ix.names.get(c, 0))
                out.append(Row(d["satellites"], up_to(d), "ok", self.who(f), about(said_of(d)), approved(d), "", d["text"], self.paper(d),
                               company, f, self.working(f), document(d["url"]) or d["date"]))
        return sorted(out, key=lambda r: (-r.satellites, r.who, r.id))

    def list_link(self, words, params="", ident=""):
        return (f'<a class="ff-btn"{f" id={chr(34)}{ident}{chr(34)}" if ident else ""} href="{LIST}{f"?{params}" if params else ""}#filings">{words} '
                '<span aria-hidden="true">›</span></a>')

    def company_link(self, company, came, ident=""):
        n = self.ix.names.get(company, 0)
        return self.list_link(f"Every filing by {esc(tidy(company))} ({num(n)})", f"company={quote(company)}&amp;from={came}", ident) if n else ""

    def switch(self, label, ident):
        return (f'<p class="ff-sw"><span id="{ident}-l">{label}</span><button type="button" class="ff-swb" id="{ident}" role="switch" aria-checked="true" '
                f'aria-labelledby="{ident}-l" hidden><i></i></button><span class="ff-sws" aria-hidden="true" hidden>On</span></p>')

    def hidden(self, words):
        return f'<p class="ff-hid">US filings are hidden: {words}. <button type="button" class="ff-lk" data-ff-show>Show them</button></p>'

    def way_in(self):
        """/fleets: what the filings are, the ways into them, and the switch for the lists below."""
        n, k = self.ix.count, len(self.rows)
        planned = f" and <b>{num(k)}</b> planned {'fleet' if k == 1 else 'fleets'}" if k else ""
        return ('<section class="ff ff-way" aria-labelledby="ff-way-h"><div class="ff-txt"><span class="ff-ic"><svg viewBox="0 0 24 24" aria-hidden="true">'
                '<path d="M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h5"/></svg></span><div><h2 id="ff-way-h">US satellite filings</h2>'
                f'<p>What companies have asked the US regulator to launch, and what it said. <b>{num(n)}</b> filings{planned}, with a file to download.</p></div></div>'
                f'<div class="ff-act"><div class="ff-btns">{self.list_link(f"All {num(n)} filings", "from=fleets", "ff-all")}'
                + (f'<a class="ff-btn" id="ff-planned" href="{ROUTE}">Planned fleets <span aria-hidden="true">›</span></a>' if k else "")
                + f'</div>{self.switch("Filings in the lists below", "ff-switch")}</div></section>')

    def key(self, *tones):
        names = {"now": "In orbit", "ok": "Allowed, not flying yet", "ask": "Asked for, no decision yet"}
        return '<p class="ff-key">' + "".join(f'<span><i class="ff-k ff-{t}"></i>{names[t]}</span>' for t in tones) + "</p>"

    def new_companies(self, kind_, rows):
        """/fleets, under a list: the requests from companies with no fleet above, and the way to all of them."""
        lines = [self.row_line(f) for f in rows]
        some = [r for r in self.rows if r.tone == "ask" and r.fleet is None][:SOME]
        if not some and not any(lines):
            return ""
        tones = [t for t in ("ask", "ok") if any(f"ff-{t}" in x for x in lines) or (t == "ask" and some)]

        def one(r):
            return (f'<li><details id="ff-new-{kind_}-{esc(r.id)}"><summary><b>{esc(r.who)}</b><span class="ff-n">{self.amount(r)}<em>asked for</em></span>'
                    f'<span>{r.what}</span><small>{r.when}. {r.status}</small>{OPENS}</summary><div><p><q>{esc(r.quote)}</q></p>'
                    f'<p class="ff-fine">Source: {r.source}</p></div></details></li>')
        group = ""
        if some:
            note = self.info(f"ff-new-{kind_}-note", FROM + " A request is not a launch: it may be approved in part, refused or dropped. Each number is one company’s "
                             "request, and they are never added up.", label="What this shows")
            group = (f'<h3 class="ff-sub">Planned, by companies with no fleet above {note}</h3><p class="ff-fine">{word(len(some)).capitalize()} '
                     f'{"request" if len(some) == 1 else "requests"} to the US regulator.</p><ul class="ff-new">{"".join(map(one, some))}</ul>')
        with_lines = sum(bool(x) for x in lines)
        what = and_list([x for x in (f"{word(with_lines)} {'row' if with_lines == 1 else 'rows'} with a filing" if with_lines else "",
                                     f"{word(len(some))} planned {'fleet' if len(some) == 1 else 'fleets'}" if some else "") if x])
        go = f'<p class="ff-btns"><a class="ff-btn" id="ff-compare-{kind_}" href="{ROUTE}">Compare the planned fleets <span aria-hidden="true">›</span></a></p>' if self.rows else ""
        return f'<div class="ff ff-shown">{self.key(*tones)}{group}{go}</div><div class="ff">{self.hidden(what)}</div>'

    def amount(self, r):
        return ("up to " if r.at_most else "") + num(r.satellites)

    def page(self):
        """/fleets/planned: one bar for each planned fleet on one ruler, with everything working today marked on it."""
        rows, now = self.rows[:SOME], self.store.working_public
        waiting = [r for r in rows if r.tone == "ask"]
        most = scale(rows[0].satellites)
        done = len(rows) - len(waiting)
        say = (f'{word(len(rows)).capitalize()} plans put before the US regulator say how many satellites a new fleet would have: '
               + and_list([x for x in (f"{word(len(waiting))} still waiting for a decision" if waiting else "", f"{word(done)} approved, whole or in part" if done else "") if x])
               + ". " + self.info("ff-what", FROM + " A request may be approved in part, refused or dropped, and a fleet may never be built in full. The numbers are never "
                                  "added up, because they are separate requests at different stages. Each number is from the FCC’s own document.", label="What this shows"))
        big = [r for r in waiting if r.satellites >= 2 * now]
        why = ""
        if big and now:
            each, times = "each " if len(big) > 1 else "", big[-1].satellites // now
            lead = f"The {word(len(big))} biggest requests still waiting are" if len(big) > 1 else "The biggest request still waiting is"
            why = (f'<p class="ff-why"><b>Why it matters.</b> {lead} {each}for at least {"twice" if times == 2 else f"{word(times)} times"} as many satellites as '
                   "everyone has working today.</p>")
        bars = "".join(self.bar(r, i, most, now) for i, r in enumerate(rows))
        tick = lambda top: "".join(f'<span style="left:{i * 25}%">{num(top * i / 4)}</span>' for i in range(5))
        tenth = f'<button type="button" data-scale="10" aria-pressed="false">First tenth, enlarged</button>'
        left = len(self.rows) - len(rows)
        plot = (f'<div class="ff-top">{self.key(*(t for t in ("ask", "ok") if any(r.tone == t for r in rows)))}<div class="ff-scale" role="group" aria-label="Scale of the ruler" hidden>'
                f'<span>Scale</span><button type="button" data-scale="1" aria-pressed="true">Whole ruler</button>{tenth}</div></div>'
                f'<div class="ff-plot" id="ff-plot" data-most="{most}" data-now="{now}"><div class="ff-main"><div class="ff-head"><div class="ff-now" style="--x:{min(100, 100 * now / most):.3f}%">'
                f'<span>Everything working today: <b>{num(now)}</b> satellites '
                + self.info("ff-line", "Every working satellite with a public orbit, from every country, counted by SatTrack. The line marks that number on this ruler, so each bar "
                            "can be read against it.", label="What the blue line is")
                + f'</span></div><div class="ff-ax" aria-hidden="true">{tick(most)}</div></div><ul class="ff-rows">{bars}</ul>'
                f'<p class="ff-fine" id="ff-note" role="status">The ruler runs from 0 to {num(most)}.</p>'
                + (f'<p class="ff-fine">These are the {SOME} largest. {num(left)} smaller ones are in the list of filings.</p>' if left > 0 else "")
                + '</div></div>')
        none = self.unnumbered[:SOME]
        listed = "".join(f'<li><b>{esc(tidy(f.company)) or "Company not given"}</b><p><q>{esc(f.text) or "No description given."}</q></p><p class="ff-fine">{self.asked_on(f)}. '
                         f'How many satellites: see the filing. File {esc(f.file)}.</p></li>' for f in none)
        rest = ""
        if none:
            more = len(self.unnumbered) - len(none)
            rest = (f'<h2 class="ff-h2">{"Fleets" if len(none) > 1 else "A fleet"} with no number from the FCC yet</h2><p class="ff-fine">Requests for more than one satellite. No FCC '
                    f'document we hold says how many. Some companies give a number in their own words, as quoted here.{f" The newest {len(none)} of {num(more + len(none))}." if more else ""}</p><ul class="ff-log">{listed}</ul>')
        size, single = fcc.SIZE_FIELD, self.ix.sizes["single_satellite"]
        fleets = self.ix.sizes["fleet"]
        also = (f'<div class="ff-also"><div><h2 class="ff-h2">Every US satellite filing</h2><p>This page is the planned fleets only. The full list has all {num(self.ix.count)} filings, '
                f'{num(single)} of them about a single satellite, with a file to download.</p></div><p class="ff-btns">{self.list_link(f"All {num(self.ix.count)} filings", "from=planned", "ff-all")}'
                f'{self.list_link(f"Single satellites ({num(single)})", f"{size}=single_satellite&amp;from=planned", "ff-single") if single else ""}'
                f'{self.list_link(f"Fleets ({num(fleets)})", f"{size}=fleet&amp;from=planned", "ff-fleets") if fleets else ""}</p></div>')
        return self.frame(f'<h1 class="x-ptitle">Fleets that exist mostly on paper</h1><p class="fe-say">{say}</p>{why}{plot}{rest}{also}'
                          f'<p class="x-cap">Source: {CREDIT}. In orbit: SatTrack’s count of working satellites.</p>')

    def bar(self, r, i, most, now):
        times = r.satellites / now if now else 0
        beside = (f"{num(times)} times everything working today" if times >= 9.5 else f"{times:.1f} times everything working today".replace(".0 ", " ") if times >= 1.5
                  else f"{max(1, round(100 * times))}% of everything working today")
        flying = (f"{esc(title_of(r.fleet))} has {num(r.working)} working." if r.fleet else "SatTrack matches no fleet to this company’s name.")
        page = f'<a class="ff-btn" href="/fleets/{esc(r.fleet.slug)}">{esc(title_of(r.fleet))}’s page <span aria-hidden="true">›</span></a>' if r.fleet else ""
        return (f'<li><details class="ff-row" id="ff-bar-{i}"><summary><span class="ff-who"><b>{esc(r.who)}</b><span>{r.what}</span></span>'
                f'<span class="ff-num"><b>{self.amount(r)}</b> {"asked for" if r.tone == "ask" else "approved"}</span><span class="ff-track">'
                f'<i class="ff-bar ff-{r.tone}" data-n="{r.satellites}" style="width:{max(.4, 100 * r.satellites / most):.2f}%"></i><u style="left:{min(100, 100 * now / most):.3f}%"></u></span>{OPENS}</summary>'
                f'<div class="ff-det"><p>{f"<q>{esc(r.quote)}</q>" if r.tone == "ask" else esc(r.quote)}</p><dl><div><dt>Next to today</dt><dd>{beside} ({num(now)})</dd></div><div><dt>Where it stands</dt><dd>{r.when}. {r.status}</dd></div>'
                f'<div><dt>Flying now</dt><dd>{flying}</dd></div></dl><p class="ff-fine">Source: {r.source}</p><p class="ff-btns">{page}{self.company_link(r.company, "planned")}</p></div></details></li>')

    def frame(self, inner):
        return ('<div class="x-frame"><main class="x-page x-sat fl-page fe ff ff-page" id="page-planned-fleets"><div class="x-crumbs"><a id="fleet-crumb-section" href="/in-orbit">In orbit</a> '
                f'<span>/</span> <a id="fleet-crumb-index" href="/fleets">Fleets</a> <span>/</span> <span>Planned fleets</span></div>{inner}</main></div>{script_tag()}')

    # ---- a fleet's page ----
    def tower(self, f):
        """What it flies, what it may fly and what it has asked for, one floor each, to scale."""
        floors, torn = self.floors(f)
        if not floors:
            return ""
        name, now = esc(title_of(f)), self.working(f)
        allowed = sum(x.satellites for x in floors if x.tone == "ok")
        asked = sum(x.satellites for x in floors if x.tone == "ask")
        apart = f", and a separate network of {"up to " if torn.at_most else ""}{num(torn.satellites)} {'allowed' if torn.tone == 'ok' else 'asked for'}" if torn else ""
        parts = [f"<b>{num(allowed)}</b> allowed" if allowed else "", f"<b>{num(now)}</b> in orbit", f"<b>{num(asked)}</b> more asked for" if asked else ""]
        if floors[0].tone == "now":
            parts = [parts[1], f"<b>{num(allowed)}</b> new satellites allowed" if allowed else "", parts[2]]
        head = ", ".join(p for p in parts if p) + apart
        total = sum(x.satellites for x in floors)
        k = min(TALLEST_PX / total, max(420 / total, LABEL_PX / min(x.satellites for x in floors)))
        rows = [self.floor(x, i, k) for i, x in enumerate(floors)][::-1]
        cap = self.floor(torn, "torn", None) if torn else ""
        tones = [t for t in ("now", "ok", "ask") if any(x.tone == t or (t == "now" and x.fill) for x in floors + ([torn] if torn else []))]
        company = max(self.companies.get((f.kind, f.name), [""]), key=lambda c: self.ix.names.get(c, 0))
        source = (f"{CREDIT}: the documents are named in the ⓘ beside each floor. In orbit: SatTrack’s count of working satellites. {FROM.split(', which')[0]} filings cover only what is asked "
                  "of the US. A company may never launch all it is allowed.")
        n = len(floors) + bool(torn) - (floors[0].tone == "now")
        text = re.sub(r"<[^>]+>", "", head)
        say = ("What it may fly under its US licences, and what it has asked for on top." if allowed and asked else "What it flies now, and what it may add under its US licences." if allowed
               else "What it flies now, and what it has asked the US regulator for on top.")
        compare = f'<a class="ff-btn" id="ff-compare" href="{ROUTE}">Compare the planned fleets <span aria-hidden="true">›</span></a>' if self.rows else ""
        scale_ = "Floors are drawn to scale" + (", except the torn one at the top" if torn else "")
        return (f'<section class="fp-block ff ff-asked" id="fleet-asked"><div class="ff-hline"><h3>{head}</h3>{self.switch("US filings", "ff-switch")}</div>'
                + self.hidden(f"{word(n)} {'licence or request' if n == 1 else 'licences and requests'} for {name}")
                + f'<div class="ff-shown"><p class="fp-p">{say} {self.info("ff-what", source, label="What this shows")}</p>'
                f'{self.key(*tones).replace("</p>", f"<span>{scale_}</span></p>")}<div class="ff-tower" id="ff-tower" role="group" aria-label="{esc(text)}">{cap}{"".join(rows)}</div>'
                f'<p class="ff-btns">{self.company_link(company, "fleets", "ff-company") if company else ""}{compare}</p></div></section>')

    def floor(self, x, i, k):
        words = {"now": "in orbit", "ok": "allowed", "ask": "asked for"}[x.tone]
        size = f' style="--h:{x.satellites * k:.1f}px" data-n="{x.satellites}"' if k else ""
        fill = f'<i style="height:{100 * x.fill / x.satellites:.2f}%"></i>' if x.fill else ""
        part = (f'<p class="ff-part"><i class="ff-k ff-now"></i><b>{num(x.fill)}</b> in orbit now, {round(100 * x.fill / x.satellites)}% of this floor</p>' if x.fill else "")
        note = '<p class="ff-fine">Not drawn to scale: it is far taller than everything below it together.</p>' if k is None else ""
        return (f'<div class="ff-floor{" ff-torn" if k is None else ""}"{size}><div class="ff-f ff-{x.tone}" aria-hidden="true">{fill}</div><div class="ff-lab"><div><p class="ff-tn">'
                f'<i class="ff-k ff-{x.tone}"></i>{"up to " if x.at_most else ""}<b>{num(x.satellites)}</b> {words} {self.info(f"ff-floor-{i}", x.source)}</p><h4>{esc(x.title)}</h4></div><div>'
                + "".join(f'<p class="ff-s">{esc(line)}</p>' for line in x.lines) + (f'<p class="ff-due"><i></i>{esc(x.due)}</p>' if x.due else "") + part + note + "</div></div></div>")


def scale(most):
    """A round end for the ruler: the first of 1, 2, 2.5 or 5 times a power of ten that holds the longest bar."""
    p = 10 ** (len(str(most)) - 1)
    return next(int(m * p) for m in (1, 2, 2.5, 5, 10) if m * p >= most)


@lru_cache(maxsize=1)
def script_tag():
    return f'<script src="{esc(_versioned("/static/pages/fleet_filings.js", PAGES / "fleet_filings.js"))}" defer></script>'


def missing_page():
    return ('<div class="x-frame"><main class="x-page x-sat fl-page" id="page-planned-fleets"><div class="x-crumbs"><a id="fleet-crumb-section" href="/in-orbit">In orbit</a> <span>/</span> '
            '<a id="fleet-crumb-index" href="/fleets">Fleets</a> <span>/</span> <span>Planned fleets</span></div><h1 class="x-ptitle">Planned fleets</h1>'
            '<p class="x-plede" id="ff-off">The US satellite filings are not available right now, so there are no planned fleets to show. They are back after the next data update. '
            'Everything else on SatTrack works as usual.</p><p class="x-sat-actions"><a class="x-cta" id="fleet-open-index" href="/fleets">All fleets</a></p></main></div>')


def document_of(shell, plans, script):
    """/fleets/planned in full, or the page that says the filings are missing."""
    title = "Planned fleets: satellites asked for but not flying yet · SatTrack"
    if plans is None or not plans.rows:
        return shell.document(title, missing_page(), index=False, script=script, current="nav-orbit")
    big = plans.rows[0]
    about_ = (f"The satellite fleets companies have put before the US regulator, drawn on one ruler: the largest is {plans.amount(big)} satellites, by {big.who}. Each links to the FCC’s document.")
    return shell.document(title, plans.page(), description=about_, canonical=f"{SITE}{ROUTE}", script=script, current="nav-orbit")
