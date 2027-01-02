"""Watch the published pages behind the fleet_facts dataset (D-134) and say what may need a person's look.

    python pipeline/scripts/watch_fleet_sources.py --state watch.json --report watch.md [--since-da 1078] [--since-fcc 60]

Every week from .github/workflows/fleet-sources-watch.yml, which posts what is new to a GitHub issue. No language model
is used: rulings are found by number, names by pattern, filings by the regulator's own list, quotes by exact words.
Turning a find into a fact stays a separate, reviewed step.

The facts are read from the site, which publishes the version in use (D-136), so this needs no access to the private
bucket. If the site can't give them, nothing is checked and the run fails, so GitHub says so. The satellite stories' plans
(D-156: how a space station or a telescope will end) are checked with the quotes; without that file the report says so.

Three checks, none of which changes a fact:
- Rulings: US regulator (FCC) decisions are numbered in order (DA 26-1078, FCC 26-70), one text file each. Every number
  after the last one seen is read, and those naming an operator we follow are listed.
- Filings: new reports by the companies we follow, from the SEC's list. The SEC asks automated readers to name a contact:
  SEC_CONTACT, sent to sec.gov only and never printed. Without it this check is left out.
- Quotes: each fact rests on words from its page. A page that no longer holds them, or no longer answers, is listed.

Only plain reads of public pages, one at a time per site, under a generic client name. A site that refuses automated
reads is listed as not watched, never worked around.
"""
import argparse
import html
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

FACTS = "https://www.sattrackapp.com/data/fleet_facts.json"
STORIES = "https://www.sattrackapp.com/data/satellite_stories.json"
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; link-check)"}
RULING = "https://docs.fcc.gov/public/attachments/{series}-{year}-{number}A1.txt"
GAP = 25                    # numbers are published out of order: stop after this many in a row that don't exist yet
MOST = 400                  # rulings read in one run
# the names regulators use for the operators we follow
NAMES = {"Starlink": r"SpaceX|Space Exploration (Holdings|Technologies)|Starlink", "Kuiper": r"Kuiper|Amazon Leo",
         "OneWeb": r"OneWeb|WorldVu|Eutelsat", "Iridium NEXT": r"\bIridium\b", "Globalstar": r"Globalstar",
         "Orbcomm": r"ORBCOMM", "PlanetScope": r"Planet Labs", "Spire": r"Spire Global"}

# SEC company numbers, and the forms that carry news of a fleet
FILINGS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FORMS = {"8-K", "10-K", "10-Q", "S-1", "424B3", "424B4", "20-F", "6-K"}
COMPANIES = {"SpaceX": (1181412, FORMS), "Amazon": (1018724, {"10-K"}), "Iridium": (1418819, FORMS), "Globalstar": (1366868, FORMS),
             "Spire": (1819994, FORMS), "BlackSky": (1753539, FORMS), "HawkEye 360": (1750704, FORMS)}


def headers(url):
    """The client name; for sec.gov alone, with the contact it asks for."""
    contact, host = os.environ.get("SEC_CONTACT", "").strip(), urlsplit(url).hostname or ""
    return {"User-Agent": f"SatTrack source check {contact}"} if contact and (host == "sec.gov" or host.endswith(".sec.gov")) else AGENT


def read(url):
    """(text, None), or (None, why it could not be read as text)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers(url)), timeout=25) as r:
            body, kind = r.read(8_000_000), r.headers.get("content-type", "")
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}"
    except (urllib.error.URLError, OSError, ValueError) as e:
        return None, type(e).__name__
    if "pdf" in kind or body[:4] == b"%PDF":
        return None, "PDF"
    for marks, name in (((b"\xff\xfe", b"\xfe\xff"), "utf-16"), ((b"\xef\xbb\xbf",), "utf-8-sig")):
        if body.startswith(marks):
            return body.decode(name, "replace"), None
    if body[1:2] == b"\0":
        return body.decode("utf-16-le", "replace"), None
    try:
        return body.decode("utf-8"), None
    except UnicodeDecodeError:
        return body.decode("cp1252", "replace"), None


def read_facts(address):
    """The published facts, or a file's when `address` is a path."""
    text, why = read(address) if address.startswith("https://") else (Path(address).read_text(encoding="utf-8"), None)
    try:
        facts = json.loads(text or "")
        if facts["dataset"] != "fleet_facts" or not facts["records"]:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise SystemExit(f"the fleets' facts could not be read from {address} ({why or 'not the fleet_facts dataset'}): nothing was checked") from None
    return facts


def plain(text):
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
    return re.sub(r"[\W_]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).lower().strip()


def quotes(facts):
    """{address: {quoted words}} for every fact."""
    out = defaultdict(set)

    def walk(o):
        if isinstance(o, dict):
            if o.get("url"):
                out[o["url"].split("#")[0]].update([o["quote"]] if o.get("quote") else [])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(facts)
    return out


def plans(address):
    """{address: {quoted words}} for the satellite stories' sources that carry a quote, or None when the file can't be read."""
    text, _why = read(address) if address.startswith("https://") else (Path(address).read_text(encoding="utf-8"), None)
    try:
        doc = json.loads(text or "")
        if doc["dataset"] != "satellite_stories":
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return None
    return {url: words for url, words in quotes(doc).items() if words}


def check_quotes(pages):
    """[(address, what is wrong, the words)] and the count of pages checked; one read at a time per site."""
    sites = defaultdict(list)
    for url in pages:
        sites[urlsplit(url).netloc].append(url)

    def site(urls):
        found = []
        for url in urls:
            text, why = read(url)
            if text is None:
                found.append((url, why, ""))
            else:
                held = plain(text)
                found += [(url, "words not found", q) for q in sorted(pages[url]) if plain(q) not in held] or [(url, None, "")]
            time.sleep(.3)
        return found
    with ThreadPoolExecutor(8) as pool:
        return [f for found in pool.map(site, sites.values()) for f in found]


def rulings(series, year, after):
    """(last number that exists, [(number, released, [fleets], the matter)]) for the rulings after `after`."""
    last, missing, out, n = after, 0, [], after
    while missing < GAP and n < after + MOST:
        n += 1
        text, _why = read(RULING.format(series=series, year=year, number=n))
        time.sleep(.15)
        if text is None or re.search(r"<title>\s*404", text, re.I):
            missing += 1
            continue
        last, missing = n, 0
        text = re.sub(r"\s+", " ", text)
        named = [f for f, words in NAMES.items() if len(re.findall(words, text)) >= 3]     # more than a passing mention
        if named and re.search(r"satellite|space station", text, re.I):
            when = re.search(r"Released: ?([A-Z][a-z]+ \d{1,2}, 20\d\d)", text) or re.search(r"([A-Z][a-z]+ \d{1,2}, 20\d\d)", text)
            about = re.search(r"In the Matter of(.{20,320})", text, re.I) or re.search(r"Released: ?[A-Z][a-z]+ \d{1,2}, 20\d\d(.{20,320})", text)
            matter = re.split(r"\b(?:Adopted|Released):", about.group(1) if about else text[:300])[0]     # its title, not the text
            matter = re.sub(r"\s*\)(\s*\))+", "", matter).strip(" )_*")
            out.append((n, when.group(1) if when else "", named, matter))
    return last, out


def is_about(matter):
    """Whether the ruling is on a request of an operator we follow, not a wider one that mentions it. The regulator's
    lists of satellite licences granted ("Report No. SAT-") count: they are the only notice of many small approvals."""
    return bool(re.search("|".join(NAMES.values()), matter) or "Report No. SAT-" in matter)


def filings(since):
    """([(filed, company, form, what it covers, address)] filed after `since`, [companies whose list could not be read])."""
    out, failed = [], []
    for name, (cik, forms) in COMPANIES.items():
        text, _why = read(FILINGS.format(cik=cik))
        time.sleep(.3)
        try:
            new = json.loads(text)["filings"]["recent"]
        except (TypeError, ValueError, KeyError):
            failed.append(name)
            continue
        for filed, form, number, document, about in zip(new["filingDate"], new["form"], new["accessionNumber"], new["primaryDocument"],
                                                        new["primaryDocDescription"], strict=True):
            if filed > since and form in forms:
                out.append((filed, name, form, about, f"https://www.sec.gov/Archives/edgar/data/{cik}/{number.replace('-', '')}/{document}"))
    return sorted(out), failed


def new_page_problems(found, before):
    """({address: runs in a row it has been wrong}, the ones to report now). Changed words are reported at once; a page that
    doesn't answer only the second time, since most are back a week later. `before` is None on the first run, whose pages that
    don't answer are the starting point, not news. PDFs can't be read, so they are never news."""
    now, report = {}, []
    for url, why, quote in found:
        if why in (None, "PDF"):
            continue
        first = url not in now
        if first:
            now[url] = (before or {}).get(url, 0) + (3 if before is None and why != "words not found" else 1)
        if now[url] == (1 if why == "words not found" else 2):
            report.append((url, why, quote))
    return now, report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--state", required=True, type=Path)
    ap.add_argument("--report", required=True, type=Path)
    ap.add_argument("--facts", default=FACTS, help="address or file of the fleet_facts dataset")
    ap.add_argument("--since-da", type=int)
    ap.add_argument("--since-fcc", type=int)
    ap.add_argument("--only", choices=("rulings", "filings", "quotes"))
    a = ap.parse_args(argv)
    today = date.today()
    state = json.loads(a.state.read_text(encoding="utf-8")) if a.state.exists() else {}
    facts = read_facts(a.facts)
    lines, news = [], 0
    if a.only in (None, "rulings"):
        given, held = {"DA": a.since_da, "FCC": a.since_fcc}, json.dumps(facts)
        now, last_year = today.year % 100, (today.year - 1) % 100
        # January reads last year's list too: its last numbers come out after New Year
        years = ([last_year] if today.month == 1 and f"DA-{last_year}" in state else []) + [now]
        lines.append("## New US rulings that name an operator we follow")
        jobs = [(s, y, given[s] if given[s] is not None else state.get(f"{s}-{y}", 0)) for y in years for s in given]
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda j: rulings(*j), jobs))
        for (series, year, _after), (last, found) in zip(jobs, results, strict=True):
            state[f"{series}-{year}"] = last
            new = [f for f in found if f"{series}-{year}-{f[0]}A1" not in held]
            news += len(new)
            lines.append(f"\n{series} {year}: read up to {last}. {len(new)} new.\n")
            for title, rows in (("On an operator's own request", [f for f in new if is_about(f[3])]),
                                ("Wider rulings that mention one", [f for f in new if not is_about(f[3])])):
                if rows:
                    lines.append(f"{title}:\n")
                    lines += [f"- [{series} {year}-{n}]({RULING.format(series=series, year=year, number=n)}), {when}, {', '.join(named)}: {about}"
                              for n, when, named, about in rows] + [""]
    if a.only in (None, "filings"):
        lines.append("\n## New company filings (SEC)\n")
        if os.environ.get("SEC_CONTACT", "").strip():
            since = state.get("filings_to", (today - timedelta(days=30)).isoformat())
            new, failed = filings(since)
            news += len(new)
            lines += [f"- {filed}, {name}: [{form}]({url}) {about}".rstrip() for filed, name, form, about, url in new] or ["None."]
            if failed:            # the date stays, so nothing filed meanwhile is missed
                lines.append(f"\nNot read this time: {', '.join(failed)}.")
            else:
                state["filings_to"] = max([f[0] for f in new] + [since])
        else:
            lines.append("Left out: SEC_CONTACT is not set.")
    if a.only in (None, "quotes"):
        pages, told = quotes(facts), plans(STORIES)
        for url, words in (told or {}).items():
            pages[url].update(words)
        found = check_quotes(pages)
        state["pages"], report = new_page_problems(found, state.get("pages"))
        news += len(report)
        lines.append(f"\n## Quoted words\n\n{sum(why is None for _, why, _ in found)} pages still hold every word we quote. "
                     f"{sum(why == 'PDF' for _, why, _ in found)} are PDFs, which this can't read. "
                     f"{len(state['pages'])} others have a problem. To look at now: {len(report)}.\n")
        lines += [f"- **{why}**: {url}" + (f' (“{q[:140]}”)' if q else "") for url, why, q in report]
        if told is None:
            lines.append("\nThe satellite stories could not be read, so their plans were not checked.")
    state["news"] = news
    a.state.write_text(json.dumps(state, indent=1) + "\n", encoding="utf-8")
    a.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
