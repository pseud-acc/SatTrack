"""US satellite filings (dataset fcc_filings, D-140, D-146, D-151) as the pages read them: a small index of every filing,
newest first, and one filter over it that the page, its counts and the downloads share.

Memory (512 MB, 2 workers): the dataset is about 12 MB of JSON once the FCC's whole list is in. It is read once per
data update, a record at a time, into the few values the pages show; those are kept compressed, and a request unpacks
them, uses them and drops them. Nothing else holds the filings. With no dataset, index() is None and every page says so.

A filing's outcome comes only from the FCC's own lists of decisions and the grant stamp on its rulings
(fcc_latest_outcome_group). The filing system gives short codes for its latest action and publishes no meaning for them
(D-146), so without such a decision a filing is "with the FCC" when the FCC's system calls it pending, and otherwise "no
outcome given": never a guess.
"""
from __future__ import annotations

import json
import re
import zlib
from collections import Counter
from threading import Lock
from typing import NamedTuple

from app.core import data_api
from app.core.state import get_app_data

NAME = "fcc_filings"
TITLE = "US satellite filings"
SIZE_FIELD = "fcc_fleet_or_single_satellite"
SIZES = {"fleet": "Fleets", "single_satellite": "Single satellites"}
# The kind of filing in plain words, from the code in its file number (the groups of D-146's fcc_request_kind, which is
# there only for filings the FCC's system has given us)
KINDS = {"new": "New satellites or networks", "change": "Change to a licence", "temporary": "Short-term permission",
         "amendment": "Change to a request", "owner": "Change of owner", "other": "Other"}
CODES = {"MOD": "change", "MPL": "change", "STA": "temporary", "AMD": "amendment", "APL": "amendment", "ASG": "owner", "T/C": "owner"}
OUTCOMES = {"approved": "Approved", "partly": "Partly approved", "ended": "Refused, dropped or given up",
            "waiting": "Still with the FCC", "none": "No outcome given"}
OUTCOME_OF = {"granted": "approved", "granted_in_part": "partly"}
SAID = {"granted": "Approved", "granted_in_part": "Partly approved", "dismissed": "Dismissed", "denied": "Refused",
        "withdrawn": "Withdrawn", "surrendered": "Licence given up"}
# the page's filters, as they are in its address and in the downloads'; the first is the dataset's own field
FILTERS = (SIZE_FIELD, "company", "kind", "outcome", "year", "q")
LABELS = {SIZE_FIELD: "Fleet or single satellite", "company": "Company", "kind": "Kind of filing", "outcome": "Outcome",
          "year": "Year asked", "q": "Search"}
# a description that only points at another document: "See narrative.", "See Exhibit 1 - Narrative (attached)", "See attached."
_DOCUMENT = r"(?:narrative|exhibit|attachment|annex|appendix|letter|statement|document|application|description)s?"
_POINTER = re.compile(rf"(?:please\s+)?(?:see|refer\s+to)\s+(?:the\s+)?(?:(?:attached|enclosed)\b\s*)?(?:{_DOCUMENT}(?:\s+[\dA-Z]{{1,3}})?)?"
                      rf"(?:\s*[-–—:,]\s*{_DOCUMENT})?(?:\s*\(?attached\)?)?[\s.]*|attached[\s.]*", re.I)


class Filing(NamedTuple):
    file: str
    company: str
    kind: str
    size: str           # fleet, single_satellite, or "" when nothing says
    outcome: str        # a key of OUTCOMES
    said: str           # the FCC's outcome group, "" without one
    decided: str
    asked: str
    last: str           # the newest date on the filing, what the list is sorted by
    satellites: int
    at_most: int        # 1: the FCC writes "up to"
    text: str           # the request in the FCC's words, else the applicant's description, else the decision's words
    satellite: str      # the satellite or system name in the FCC's system
    state: str          # where the filing stands in the FCC's system, in its own words
    notice: str
    notice_url: str
    call_sign: str
    decision: str       # the notice that gave the outcome, the one in force, and its address
    decision_url: str
    reissued: str       # the day the FCC reissued that decision, or ""
    replaced: str       # the document it was first given in, which the FCC then withdrew, or ""
    ruling: str         # with no outcome: the newest ruling that names the filing, whose text alone says what was decided
    ruling_url: str
    ruled: str          # the day it was adopted
    granted: int        # 1: a request for a new system for which the FCC's system holds a grant date, on or after the day it was asked
    announced: int      # 1: an FCC notice puts the request itself to the public


def only_points_to_a_document(text):
    return bool(_POINTER.fullmatch(text.strip()))


def _filing(r):
    said = r.get("fcc_latest_outcome_group") or ""
    state = r.get("icfs_state") or ""
    notices = r.get("notices") or []
    asked = (r.get("icfs_date_filed") or r.get("fcc_filed_date") or "")[:10]
    dates = [asked, r.get("fcc_accepted_date"), r.get("fcc_latest_decided_date"), r.get("icfs_last_action_date"),
             *(x.get("fcc_released_date") for x in notices)]
    of_request = bool(r.get("fcc_request_sentence"))
    told = next((x for x in reversed(notices) if x.get("fcc_sentence")), None)
    text = r.get("fcc_request_sentence") or r.get("icfs_application_description") or (told or {}).get("fcc_sentence") or ""
    notice, url = ((r.get("fcc_request_notice_id"), r.get("fcc_request_notice_url")) if of_request else
                   (r.get("fcc_latest_outcome_notice_id"), next((x["fcc_notice_url"] for x in notices
                                                                if x["fcc_notice_id"] == r.get("fcc_latest_outcome_notice_id")), None))
                   if r.get("fcc_latest_outcome_notice_id") else (told["fcc_notice_id"], told["fcc_notice_url"]) if told else (None, None))
    decision = r.get("fcc_latest_outcome_notice_id")
    replaced = next((x["fcc_notice_id"] for x in notices if decision and x.get("fcc_replaced_by_notice_id") == decision), "")
    ruling = next((x for x in reversed(notices) if x.get("fcc_adopted_date") and not x.get("fcc_replaced_by_notice_id")), {}) if not said else {}
    kind = "new" if r.get("flag_new_system_request") else CODES.get(r.get("fcc_filing_kind_code"), "other")
    return Filing(r["fcc_file_number"], r.get("icfs_applicant_name") or r.get("fcc_applicant_name") or r.get("fcc_grantee_name") or "", kind,
                  r.get(SIZE_FIELD) or "", OUTCOME_OF.get(said, "ended") if said else "waiting" if state.startswith("Pending") else "none",
                  said, r.get("fcc_latest_decided_date") or "", asked, max((d for d in dates if d), default=""),
                  r.get("fcc_satellite_count") or 0, r.get("flag_satellite_count_is_maximum") or 0, text,
                  r.get("icfs_sat_satellite_name") or "", state, notice or "", url or "",
                  r.get("icfs_call_sign") or r.get("fcc_call_sign") or "", decision or "",
                  next((x["fcc_notice_url"] for x in notices if x["fcc_notice_id"] == decision), ""),
                  r.get("fcc_latest_reissued_date") or "", replaced,
                  ruling.get("fcc_notice_id", ""), ruling.get("fcc_notice_url", ""), ruling.get("fcc_adopted_date", ""),
                  int(kind == "new" and bool(asked) and (r.get("icfs_grant_date") or "")[:10] >= asked), int(of_request))


class Index:
    """Every filing, newest first, compressed, with the counts the pages quote."""

    def __init__(self, sha, head, records):
        self.sha, self.head = sha, head
        rows, self.caught_up, self.icfs_read, self.notices_read, icfs = [], False, "", "", 0
        self.by_notice, frns, self.fleets, self.papers, self.reissues = {}, {}, [], {}, {}      # what the Fleets pages match by (app/core/fleet_filings.py)
        for r in records:
            f = _filing(r)
            rows.append(f)
            if f.kind == "new" and f.size == "fleet":       # a request for a new fleet, with its number or without
                self.fleets.append(f)
                self.papers[f.file] = {x["fcc_notice_id"] for x in r.get("notices") or []}
            for x in r.get("notices") or []:                # the companies each order or notice of its own names
                if not x["fcc_notice_id"].startswith("DOC-"):
                    self.by_notice.setdefault(x["fcc_notice_id"], set()).add(f.company)
            if r.get("icfs_applicant_frn") and f.company:
                frns.setdefault(r["icfs_applicant_frn"], set()).add(f.company)
            icfs += r.get("flag_icfs_record") or 0
            self.caught_up = bool(r.get("flag_icfs_caught_up"))        # the same in every record
            self.icfs_read, self.notices_read = r.get("icfs_fetched_at") or "", r.get("fetched_at") or ""
            if f.replaced and f.reissued:                   # by either document's name: the one in force, its address, the day, the old one
                self.reissues[f.replaced] = self.reissues[f.decision] = (f.decision, f.decision_url, f.reissued, f.replaced)
        self.one_registration = [names for names in frns.values() if len(names) > 1]     # one FCC registration number, several names
        self.fleets.sort(key=lambda f: (f.last, f.file), reverse=True)
        rows.sort(key=lambda f: (f.last, f.file), reverse=True)
        self.count, self.from_system = len(rows), icfs
        self.sizes, self.kinds, self.outcomes = (Counter(getattr(f, a) for f in rows) for a in ("size", "kind", "outcome"))
        self.years = Counter(f.asked[:4] for f in rows if f.asked)
        companies = Counter(f.company for f in rows if f.company)
        self.companies, self.unnamed = len(companies), sum(1 for f in rows if not f.company)
        self.names = companies
        self.top = sorted(companies.items(), key=lambda kv: (-kv[1], kv[0].lower()))[:40]
        self._packed = zlib.compress(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 6)

    def filings(self):
        return [Filing(*r) for r in json.loads(zlib.decompress(self._packed))]


_held: dict = {}
_lock = Lock()


def index():
    """The Index of the filings the app holds now, or None. Built on the first request after a data update."""
    datasets = get_app_data()["data"].get("datasets", {})
    entry = datasets.get(NAME, {}).get("gzip")
    if not entry:
        return None
    with _lock:
        if entry["sha256"] not in _held:
            _held.clear()
            _held[entry["sha256"]] = Index(entry["sha256"], data_api.heads(datasets).get(NAME) or {}, data_api.iter_records(entry["body"]))
        return _held[entry["sha256"]]


def notice_name(ident):
    """'DOC-425160' as it is, 'DA-26-1273' as the FCC prints it: DA 26-1273."""
    head, _, rest = ident.partition("-")
    return f"{head} {rest}" if head in ("DA", "FCC") else ident


def document(url):
    """The FCC's own name for a document, from its address: .../DA-26-1078A1.txt is DA-26-1078."""
    m = re.search(r"/((?:DA|FCC|DOC)-\d[\d-]*?)A\d", url or "")
    return m[1] if m else None


def in_force(url):
    """(document in force, its address, day reissued, document it replaced) when the FCC document at this address is either
    of the two, else None."""
    ix = index()
    return ix.reissues.get(document(url)) if ix else None


def filters_from(args):
    """The filters in an address. A value no filing can have is dropped, so an address never shows an empty page for a
    mistyped filter; a company or a search is kept as it is (cut to 120 characters)."""
    out = {}
    for f in FILTERS:
        v = " ".join((args.get(f) or "").split())[:120]
        known = {SIZE_FIELD: SIZES, "kind": KINDS, "outcome": OUTCOMES}.get(f)
        if v and (v in known if known else v.isdigit() and len(v) == 4 if f == "year" else True):
            out[f] = v
    return out


def matches(filing, filters):
    for f, want in filters.items():
        if f == "q":
            text = " ".join((filing.company, filing.file, filing.satellite, filing.call_sign, filing.text)).lower()
            if not all(word in text for word in want.lower().split()):
                return False
        elif (filing.asked[:4] if f == "year" else filing.size if f == SIZE_FIELD else getattr(filing, f)) != want:
            return False
    return True


def keeper(filters):
    """A test for the dataset's own records, for the downloads: the rows of the file are the rows of the page."""
    return lambda record: matches(_filing(record), filters)


def words(field, value):
    return {SIZE_FIELD: SIZES, "kind": KINDS, "outcome": OUTCOMES}.get(field, {}).get(value, value)
