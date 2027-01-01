"""The cookie-free visitor count (D-137, from D-094 decision 4). Off unless SATTRACK_VISIT_COUNT names a store.

What it does, once per page load, after the response is made:
- counts page loads only: a GET a browser made to show a page (never data files, scripts, Dash's own requests, fetched
  parts of pages, prefetches, crawlers, link previews, uptime checks). Moving on inside the site without a reload makes
  no page load, so it isn't seen;
- adds one to a few totals for the day (UTC): the kind of page and how it was answered, the site the visitor came from
  (its domain only), a coarse browser class;
- for a few actions inside a page (EVENTS), adds one to the day's total when the page says one was done (D-142): a name from
  that closed list and nothing else;
- marks one bit of a tally for the visitor. The bit is picked by a keyed hash of the address and User-Agent; the key is
  random, held only in this process's memory and replaced each day. The hash itself is not kept, and many visitors
  share a bit, so the tally gives an estimate of how many there were and nothing about who.

The address and the User-Agent are read, used and dropped inside record(): never stored, never logged.

Memory is fixed: TALLY_BITS bits, a closed list of page groups and browser classes, at most MAX_REFERRERS domains and
at most KEEP_DAYS days waiting to be saved. Saving runs on a thread of its own. Nothing here can fail a page: every
error is swallowed, named once in the log by its type alone.

The app restarts its worker whenever new data arrives (app/core/data_reload.py), so the day's key and tally live in memory
that gunicorn's own process holds (shared_tally, gunicorn.conf.py) and every worker it starts uses. Page loads are kept by
part (one per worker) and add up. Visitors don't: each part gives the running estimate for its `boot`, the life of that shared
memory. A deploy or Heroku's daily restart starts a new boot, so a day's visitors lie between the largest boot's and the sum.
"""
import atexit
import hashlib
import json
import math
import mmap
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

# The actions counted (assets/12_click_count.js sends the key; the words are what is saved). Closed: any other name is ignored
EVENTS = {
    "satellite_opened_globe": "Opened a satellite, on the globe", "satellite_opened_search": "Opened a satellite, from search",
    "satellite_opened_list": "Opened a satellite, from the list",
    "satellite_follow": "Followed a satellite", "satellite_orbit": "Showed a satellite's orbit",
    "passes_found": "Found passes for a place", "radio_passes_found": "Got radio pass times",
    **{f"filter_{kind}": f"Used a filter: {kind}" for kind in ("type", "status", "orbit", "owner", "launch", "purpose", "fleet")},
    "close_pass_opened": "Opened a close pass", "reentry_opened": "Opened a re-entry", "launch_opened": "Opened a launch",
    "alerts_calendar": "Made a calendar of passes", "alerts_address": "Took a news address",
    "link_copied": "Copied a link", "data_taken": "Downloaded or copied data", "search_empty": "Search found nothing"}
EVENT_ROUTE = "/_did"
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
    """The kind of page, from a closed list, so neither memory nor what is saved can grow with the addresses asked for.
    A page that moved with the menu by topic (D-147) is still saved under the address it had before, so its count carries
    on in one series and the report (infra/state/visits_page.py) names it as it always has."""
    from app.core.addresses import before
    from app.core.page_intro import parent
    path = path.rstrip("/") or "/"
    known, item = parent(path)
    if known:
        return before(known, item is not None)
    if path in ("/launches", "/re-entries"):   # the subject's way in, written by the server (app/core/launches_entry.py)
        return path
    for section in ("/satellite", "/fleets", "/data", "/radio", "/what-satellites-do", "/alerts", "/for"):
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
class Tally:
    """The day's date, key and tally in one block of memory: this process's own, or the one gunicorn's process shares with
    its workers. Never written to disk. Several workers at once would share it safely but for the moment a day changes,
    when a few marks could be lost: the site runs one."""
    SIZE = 8 + 10 + 32 + TALLY_BITS // 8   # boot, date, key, bits

    def __init__(self, block=None):
        self.block = bytearray(self.SIZE) if block is None else block
        if not any(self.block[:8]):
            self.block[:8] = secrets.token_hex(4).encode()

    @property
    def boot(self):
        return bytes(self.block[:8]).decode()

    def open(self, date):
        """Start `date` with a new key and an empty tally, unless this block is already on it."""
        if bytes(self.block[8:18]) != date.encode():
            self.block[18:50] = secrets.token_bytes(32)
            self.block[50:] = bytes(TALLY_BITS // 8)
            self.block[8:18] = date.encode()

    def mark(self, who):
        digest = hashlib.blake2b(who.encode("utf-8", "replace"), key=bytes(self.block[18:50]), digest_size=8).digest()
        bit = int.from_bytes(digest, "little") % TALLY_BITS
        self.block[50 + (bit >> 3)] |= 1 << (bit & 7)

    def bits(self):
        return bytes(self.block[50:])


def shared_tally():
    """The block gunicorn's process makes before it starts a worker; each worker inherits it, and it is gone when the
    process ends."""
    return mmap.mmap(-1, Tally.SIZE)


class Day:
    """One UTC day's totals in this process, and the tally it shares."""

    def __init__(self, date, shared=None):
        self.date, self.shared = date, shared or Tally()
        self.pages, self.referrers, self.browsers, self.events = {}, {}, {}, {}
        self.shared.open(date)

    @property
    def tally(self):
        return self.shared.bits()

    def visitors(self):
        """The estimate from how many bits are still empty (linear counting)."""
        empty = TALLY_BITS - int.from_bytes(self.tally, "little").bit_count()
        return round(-TALLY_BITS * math.log(max(empty, 1) / TALLY_BITS))

    def totals(self):
        """What a store is given: numbers and closed names, nothing about anyone."""
        return {"date": self.date, "boot": self.shared.boot, "visitors": self.visitors(), "pages": {k: dict(v) for k, v in self.pages.items()},
                "referrers": dict(self.referrers), "browsers": dict(self.browsers), "events": dict(self.events)}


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
        self.day, self.waiting, self.saved_at = None, [], time.monotonic()
        self.tally = Tally()

    def share(self, block):
        """Use the memory gunicorn's process holds, so a worker's restart doesn't count today's visitors again."""
        with self.lock:
            self.tally, self.day = Tally(block), None

    def _today(self):
        """Today's count, starting a new day with a new key when the date has moved on. Called with the lock held."""
        date = self.now().date().isoformat()
        if self.day is None or self.day.date != date:
            if self.day is not None:
                self.waiting = (self.waiting + [self.day.totals()])[-KEEP_DAYS:]   # its tally and key are gone now
                self.saved_at = -math.inf   # save the finished day at once
            self.day = Day(date, self.tally)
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
            day.shared.mark(f"{address}\n{user_agent}")

    def record_event(self, name):
        """One action. Whether `name` is on the list."""
        words = EVENTS.get(name)
        if words:
            with self.lock:
                _add(self._today().events, words)
        return bool(words)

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
    """Keeps the totals in this process and nowhere else: for tests and trying the count locally."""

    def __init__(self):
        self.days = {}

    def save(self, totals, part):
        self.days[(totals["date"], part)] = totals
        while len(self.days) > KEEP_DAYS:
            self.days.pop(next(iter(self.days)))


class S3Store:
    """One small file a day for each part, in the site's private bucket. The app's key can add files under PREFIX and can't
    read, list or delete there (infra/aws/sattrack-core.yaml), so a part only ever replaces its own file."""
    PREFIX = "site_stats/daily"

    def __init__(self, client=None, environ=os.environ):
        self.bucket, self.client = environ.get("SATTRACK_S3_BUCKET"), client
        self.region = environ.get("AWS_REGION") or environ.get("AWS_DEFAULT_REGION") or "eu-west-1"

    def save(self, totals, part):
        if self.client is None:
            import boto3
            from botocore.config import Config
            self.client = boto3.client("s3", region_name=self.region,
                                       config=Config(connect_timeout=3, read_timeout=5, retries={"max_attempts": 2}))
        self.client.put_object(Bucket=self.bucket, Key=f"{self.PREFIX}/{totals['date']}/{part}.json",
                               Body=json.dumps(totals, sort_keys=True).encode(), ContentType="application/json")


STORES = {"memory": MemoryStore, "s3": S3Store}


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
    @server.route(EVENT_ROUTE, methods=["POST"])
    def count_event():
        """An action from a page of this site. Always the same empty answer, counted or not, on or off."""
        quietly(look_at_event)
        return "", 204

    def look_at_event():
        count = server.extensions.get("visit_count")
        if count is None or (request.content_length or 0) > 40 or request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            return
        if not is_bot(request.headers.get("User-Agent", ""), request.headers.get("Accept-Language")):
            if count.record_event(request.get_data(as_text=True)):
                count.save_if_due()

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
