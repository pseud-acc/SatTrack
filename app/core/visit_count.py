"""The cookie-free visitor count (D-137, from D-094 decision 4). Off unless SATTRACK_VISIT_COUNT names a store.

What it does, once per page load, after the response is made:
- counts page loads only: a GET a browser made to show a page (never data files, scripts, Dash's own requests, fetched
  parts of pages, prefetches, crawlers, link previews, uptime checks). Moving on inside the site without a reload makes
  no page load, so it isn't seen;
- adds one to a few totals for the day (UTC): the kind of page and how it was answered, the site the visitor came from
  (its domain only), a coarse browser class;
- marks one bit of a tally for the visitor. The bit is picked by a keyed hash of the address and User-Agent; the key is
  random, held only in this process's memory and replaced each day. The hash itself is not kept, and many visitors
  share a bit, so the tally gives an estimate of how many there were and nothing about who.

The address and the User-Agent are read, used and dropped inside record(): never stored, never logged.

Memory is fixed: TALLY_BITS bits, a closed list of page groups and browser classes, at most MAX_REFERRERS domains and
at most KEEP_DAYS days waiting to be saved. Saving runs on a thread of its own. Nothing here can fail a page: every
error is swallowed, named once in the log by its type alone.

Each gunicorn worker counts for itself, with its own key (sharing a key would mean writing it somewhere). Page loads
add up across workers; visitors don't: the true figure is between the largest worker's and the sum. See D-137.
"""
import atexit
import hashlib
import math
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from flask import request

ENV = "SATTRACK_VISIT_COUNT"      # the name of a store below; absent, empty or unknown: nothing is counted
SAVE_SECONDS = 600                # totals are handed to the store at most this often
TALLY_BITS = 1 << 17              # 16 KB: within about 1% up to 200,000 visitors a day
MAX_REFERRERS = 200               # a day; any further domain counts as "other"
KEEP_DAYS = 3                     # finished days kept while the store can't be reached

NOT_PAGES = ("/_", "/static/", "/assets/", "/explore/fragment/", "/download/")
# Crawlers, link previews, monitors and HTTP libraries. "(?<!cu)bot": Cubot is a phone maker
BOTS = re.compile(r"(?<!cu)bot\b|(?<!cu)bot[/;_-]|crawl|spider|slurp|scrap|headless|phantomjs|lighthouse|pagespeed|gtmetrix|preview|"
                  r"facebookexternalhit|facebookcatalog|meta-external|whatsapp|embedly|google-|googleother|chatgpt|claude-|"
                  r"perplexity|monitor|uptime|pingdom|statuscake|site24x7|check|curl|wget|python|httpx|aiohttp|"
                  r"okhttp|go-http|java/|libwww|axios|node-fetch|ruby|php|postman", re.I)
DOMAIN = re.compile(r"(?=.{4,100}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,30}")
OWN_DOMAIN = "sattrackapp.com"


# ---- what a request is -------------------------------------------------------------------------------------------------
def client_address(forwarded_for, remote_addr):
    """The visitor's address. Heroku's router appends the address it saw to the right of X-Forwarded-For, and anything
    to its left was sent by the client, so only the last entry counts. Without the header (a local run), the peer."""
    last = (forwarded_for or "").rsplit(",", 1)[-1].strip()
    return last or remote_addr or ""


def is_page_load(method, path, headers, mimetype, status):
    """Whether a browser asked for this to show it as a page."""
    if method != "GET" or path.startswith(NOT_PAGES):
        return False
    if status != 304 and mimetype != "text/html":   # a 304 has no type; the Accept test below covers it
        return False
    if "prefetch" in (headers.get("Sec-Purpose") or headers.get("Purpose") or headers.get("X-Moz") or "").lower():
        return False
    fetched_as = headers.get("Sec-Fetch-Dest")
    if fetched_as is not None:
        return fetched_as == "document"
    return "text/html" in (headers.get("Accept") or "")   # browsers from before Sec-Fetch-Dest


def is_bot(user_agent, accept_language):
    """A declared crawler or tool, or a client no browser looks like: every browser says Mozilla/ and a language."""
    return not user_agent or not user_agent.startswith("Mozilla/") or not accept_language or bool(BOTS.search(user_agent))


def page_group(path):
    """The kind of page, from a closed list, so neither memory nor what is saved can grow with the addresses asked for."""
    from app.core.page_intro import parent
    path = path.rstrip("/") or "/"
    known, _ = parent(path)
    if known:
        return known
    for section in ("/satellite", "/fleets", "/data", "/radio"):
        if path == section and section != "/satellite":
            return section
        if path.startswith(section + "/"):
            return section + "/*"
    return "other"


def status_class(status):
    """"2xx" to "5xx". A 304 shows the page the browser already holds, so it counts as shown."""
    return "2xx" if status == 304 else f"{status // 100}xx"


def referring_domain(referrer):
    """The other site a visitor came from, its domain only; "none" without one, "this site" from SatTrack's own pages,
    "other" for anything that isn't a plain public domain (an address, a local name)."""
    if not referrer:
        return "none"
    try:
        host = (urlsplit(referrer).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return "other"
    if host == OWN_DOMAIN or host.endswith("." + OWN_DOMAIN):
        return "this site"
    return host if DOMAIN.fullmatch(host) else "other"


def browser_class(user_agent):
    """"Chrome, phone", "Safari, computer"...: five families, two shapes, no versions."""
    ua = user_agent
    family = ("Edge" if re.search(r"Edg(e|A|iOS)?/", ua) else "Firefox" if re.search(r"Firefox/|FxiOS/", ua)
              else "Other" if re.search(r"OPR/|SamsungBrowser/|Vivaldi|YaBrowser", ua)
              else "Chrome" if re.search(r"Chrome/|CriOS/", ua) else "Safari" if "Safari/" in ua else "Other")
    return f"{family}, {'phone' if re.search(r'Mobi|Android|iPhone|iPad', ua) else 'computer'}"


# ---- the count ---------------------------------------------------------------------------------------------------------
class Day:
    """One UTC day's totals and tally."""

    def __init__(self, date):
        self.date = date
        self.pages, self.referrers, self.browsers = {}, {}, {}
        self.tally = bytearray(TALLY_BITS // 8)

    def visitors(self):
        """The estimate from how many bits are still empty (linear counting)."""
        empty = TALLY_BITS - int.from_bytes(self.tally, "little").bit_count()
        return round(-TALLY_BITS * math.log(max(empty, 1) / TALLY_BITS))

    def totals(self):
        """What a store is given: numbers and closed names, nothing about anyone."""
        return {"date": self.date, "visitors": self.visitors(), "pages": {k: dict(v) for k, v in self.pages.items()},
                "referrers": dict(self.referrers), "browsers": dict(self.browsers)}


def _add(counts, key):
    counts[key] = counts.get(key, 0) + 1


class VisitCount:
    """The day's count in this process. store: anything with save(totals, part), where part names this process's share
    of the day (a restart starts a new part), so a store only ever overwrites its own part."""

    def __init__(self, store, now=None, save_seconds=SAVE_SECONDS):
        self.store, self.save_seconds = store, save_seconds
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.part = secrets.token_hex(4)
        self.lock, self.saving = threading.Lock(), threading.Lock()
        self.day, self.waiting, self.saved_at, self.key = None, [], time.monotonic(), b""

    def _today(self):
        """Today's count, starting a new day with a new key when the date has moved on. Called with the lock held."""
        date = self.now().date().isoformat()
        if self.day is None or self.day.date != date:
            if self.day is not None:
                self.waiting = (self.waiting + [self.day.totals()])[-KEEP_DAYS:]   # its tally and key are gone now
                self.saved_at = -math.inf   # save the finished day at once
            self.day, self.key = Day(date), secrets.token_bytes(32)
        return self.day

    def record(self, path, status, address, user_agent, referrer):
        group, answered = page_group(path), status_class(status)
        domain, browser = referring_domain(referrer), browser_class(user_agent)
        with self.lock:
            day = self._today()
            _add(day.pages.setdefault(group, {}), answered)
            if answered != "2xx":
                return   # a redirect's next request is the visit; a page that isn't there is no visit
            _add(day.referrers, domain if domain in day.referrers or len(day.referrers) < MAX_REFERRERS else "other")
            _add(day.browsers, browser)
            digest = hashlib.blake2b(f"{address}\n{user_agent}".encode("utf-8", "replace"), key=self.key, digest_size=8).digest()
            bit = int.from_bytes(digest, "little") % TALLY_BITS
            day.tally[bit >> 3] |= 1 << (bit & 7)

    def save(self):
        """Hand the store every finished day and today so far. A day leaves memory only once it is saved."""
        with self.saving:
            with self.lock:
                self.saved_at = time.monotonic()
                finished, today = list(self.waiting), self.day.totals() if self.day else None
            for totals in finished:
                self.store.save(totals, self.part)
                with self.lock:
                    self.waiting = [w for w in self.waiting if w is not totals]
            if today:
                self.store.save(today, self.part)

    def save_if_due(self):
        """Start a save on its own thread when one is due and none is running. The request never waits for it."""
        with self.lock:
            due = time.monotonic() - self.saved_at >= self.save_seconds
            if due:
                self.saved_at = time.monotonic()
        if due and not self.saving.locked():
            threading.Thread(target=quietly, args=(self.save,), daemon=True, name="visit-count-save").start()


# ---- stores ------------------------------------------------------------------------------------------------------------
class MemoryStore:
    """Keeps the totals in this process and nowhere else: for tests and trying the count locally. A store that lasts
    waits for the owner's choice (D-137) and goes in STORES."""

    def __init__(self):
        self.days = {}

    def save(self, totals, part):
        self.days[(totals["date"], part)] = totals
        while len(self.days) > KEEP_DAYS:
            self.days.pop(next(iter(self.days)))


STORES = {"memory": MemoryStore}


# ---- wiring ------------------------------------------------------------------------------------------------------------
_said = set()


def quietly(work, *args):
    """Run it; an error never reaches the page. Its type is logged once, never its text (which could hold a request)."""
    try:
        return work(*args)
    except Exception as error:   # noqa: BLE001
        name = type(error).__name__
        if name not in _said:
            _said.add(name)
            print(f" - Visit count: {name}; pages are not affected", flush=True)
        return None


def chosen_store(environ=os.environ):
    """The store the setting names, or None: the count is off."""
    name = (environ.get(ENV) or "").strip().lower()
    if name and name not in STORES:
        print(f" - Visit count: off, {ENV} names no store", flush=True)
    return STORES[name]() if name in STORES else None


def is_on(server):
    return server.extensions.get("visit_count") is not None


def register_visit_count(server, environ=os.environ):
    """Count page loads on `server` when the setting names a store. Off, nothing is added to any request."""
    store = chosen_store(environ)
    if store is None:
        return None
    count = server.extensions["visit_count"] = VisitCount(store)

    def look(response):
        headers = request.headers
        if not is_page_load(request.method, request.path, headers, response.mimetype, response.status_code):
            return
        user_agent = headers.get("User-Agent", "")
        if is_bot(user_agent, headers.get("Accept-Language")):
            return
        count.record(request.path, response.status_code, client_address(headers.get("X-Forwarded-For"), request.remote_addr),
                     user_agent, headers.get("Referer"))
        count.save_if_due()

    @server.after_request
    def count_page_load(response):
        quietly(look, response)
        return response

    atexit.register(quietly, count.save)   # a restart loses nothing the store can take
    return count
