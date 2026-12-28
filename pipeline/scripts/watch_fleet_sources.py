"""Watch the published pages behind app/config/fleet_facts.json (D-134) and say what may need a person's look.

    python pipeline/scripts/watch_fleet_sources.py --state watch.json --report watch.md [--since-da 1078] [--since-fcc 60]

Two checks, neither of which changes the facts file:
- Rulings: US regulator (FCC) decisions are numbered in order (DA 26-1078, FCC 26-70), one text file each. Every number
  after the last one seen is read, and those naming an operator we follow are listed.
- Quotes: each fact rests on words from its page. A page that no longer holds them, or no longer answers, is listed.

Only plain reads of public pages, one at a time per site, under a generic client name. A site that refuses automated
reads is listed as not watched, never worked around.
"""
import argparse
import html
import json
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

FACTS = Path(__file__).resolve().parents[2] / "app" / "config" / "fleet_facts.json"
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; link-check)"}
RULING = "https://docs.fcc.gov/public/attachments/{series}-{year}-{number}A1.txt"
GAP = 25                    # numbers are published out of order: stop after this many in a row that don't exist yet
MOST = 400                  # rulings read in one run
# the names regulators use for the operators we follow
NAMES = {"Starlink": r"SpaceX|Space Exploration (Holdings|Technologies)|Starlink", "Kuiper": r"Kuiper|Amazon Leo",
         "OneWeb": r"OneWeb|WorldVu|Eutelsat", "Iridium NEXT": r"\bIridium\b", "Globalstar": r"Globalstar",
         "Orbcomm": r"ORBCOMM", "PlanetScope": r"Planet Labs", "Spire": r"Spire Global"}


def read(url):
    """(text, None), or (None, why it could not be read as text)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=25) as r:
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


def plain(text):
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
    return re.sub(r"[\W_]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).lower().strip()


def quotes(facts):
    """{address: {quoted words}} for every fact in the file."""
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--state", required=True, type=Path)
    ap.add_argument("--report", required=True, type=Path)
    ap.add_argument("--since-da", type=int)
    ap.add_argument("--since-fcc", type=int)
    ap.add_argument("--only", choices=("rulings", "quotes"))
    a = ap.parse_args(argv)
    year = date.today().year % 100
    state = json.loads(a.state.read_text(encoding="utf-8")) if a.state.exists() else {}
    facts = json.loads(FACTS.read_text(encoding="utf-8"))
    lines = []
    if a.only != "quotes":
        since = {"DA": a.since_da, "FCC": a.since_fcc}
        with ThreadPoolExecutor(2) as pool:
            jobs = {s: pool.submit(rulings, s, year, since[s] if since[s] is not None else state.get(f"{s}-{year}", 0)) for s in since}
        held = json.dumps(facts)
        lines.append("## New US rulings that name an operator we follow")
        for series, job in jobs.items():
            last, found = job.result()
            state[f"{series}-{year}"] = last
            new = [f for f in found if f"{series}-{year}-{f[0]}A1" not in held]
            lines.append(f"\n{series} {year}: read up to {last}. {len(found)} name one, {len(new)} of them not in the facts file.\n")
            for title, rows in (("On an operator's own request", [f for f in new if is_about(f[3])]),
                                ("Wider rulings that mention one", [f for f in new if not is_about(f[3])])):
                if rows:
                    lines.append(f"{title}:\n")
                    lines += [f"- [{series} {year}-{n}]({RULING.format(series=series, year=year, number=n)}), {when}, {', '.join(named)}: {about}"
                              for n, when, named, about in rows] + [""]
    if a.only != "rulings":
        found = check_quotes(quotes(facts))
        good = {u for u, why, _ in found if why is None}
        lines.append(f"\n## Quoted words\n\n{len(good)} pages still hold every word we quote.\n")
        lines += [f"- **{why}**: {url}" + (f' (“{q[:140]}”)' if q else "") for url, why, q in sorted(found, key=lambda f: str(f[1])) if why]
    a.state.write_text(json.dumps(state, indent=1) + "\n", encoding="utf-8")
    a.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
