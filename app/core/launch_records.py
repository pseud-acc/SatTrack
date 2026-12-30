"""Past launches worked out for Events > Upcoming launches (D-135): how often rockets fly and fail, the record of every rocket
still flying, and every failed launch since 1957, all from GCAT through the launches_past dataset.

Read once at start-up and on each data reload; the dataset's 7,000 launches are not kept. What stays is a small Records object
(the page's own sentences, the link from a planned launch to its rocket, and how many satellites recent flights carried) and
one derived file for the browser, /data/launch_records.json?v=<version> (contract: app/contracts/launch_records.schema.json).

Rules, all applied by code to whatever GCAT holds that day:
- a launch counts when it was meant to reach orbit; it failed when GCAT calls it a failure (it never got there, or left its
  satellites in an orbit they couldn't use). A partial success isn't a failure. A rocket that blew up on the pad is listed with
  the failures and isn't a flight; one that was shut down on the pad isn't listed;
- rockets are GCAT's own groups (its generic name and family; the rocket's own name where it gives none); still flying means
  flown in the FLYING_DAYS before the newest launch;
- order: the top of the 95% range for the failure rate (Wilson), so a long good record ranks above a short one. Under MANY
  flights a rocket is "too new to judge";
- causes are GCAT's own words with the stage number put in (as pipeline/scripts/fleet_profiles_stage.py cause()), never
  rewritten, so a new failure needs nobody (owner, 28 Dec 2026).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
from collections import Counter, OrderedDict, defaultdict
from datetime import datetime, timedelta

import brotli

from app.core.launch_orbits import SAME_KM, km

FLYING_DAYS, MANY, SINCE = 730, 20, 1990
BANDS = ((1, 1), (2, 5), (6, 20), (21, 100), (101, None))   # how rockets do on their first flights, and later
FEW_BATCHES, LAST_BATCHES, BATCH_DAYS = 3, 10, 730          # the estimate of how many satellites are aboard
GROUPS = ("Engines", "Steering", "Parts that didn’t separate", "On the pad", "Something else", "Not known")
# GCAT's failure types (app/contracts/launches_past.schema.json): the letter after the stage, or the whole type
BY_LETTER = {"P": 0, "I": 0, "R": 0, "U": 0, "B": 0, "G": 1, "S": 2, "E": 4}
BY_TYPE = {"FF": 2, "PA": 2, "PE": 3, "AL": 3, "FS": 4, "AD": 4, "WX": 4, "PG": 4, "PI": 4, "PP": 4}
# The one fact here GCAT doesn't give: NASA, "The Crew of the Space Shuttle Challenger STS-51L Mission",
# https://www.nasa.gov/challenger-sts-51l-accident/ (read 29 Dec 2026). A closed event, so it can't go out of date.
CREWED = {"1986-F01": {"lost": "Space Shuttle Challenger", "said": "All seven people aboard died."}}
MONTHS = "January February March April May June July August September October November December".split()


def plain(name):
    """GCAT's "Chang Zheng" by the name most people know (it is the translation)."""
    return (name or "").replace("Chang Zheng", "Long March")


def cause(meaning, stage, burn):
    """GCAT's words for a failure type with the stage and burn it names, or None when it knows no details."""
    if not meaning or "details unknown" in meaning.lower():
        return None
    text = re.sub(r",? e\.g\.? .*$| \(m=2 or more\)", "", meaning)
    for letter, number in (("n", stage), ("m", burn)):
        if number is not None:
            text = re.sub(rf"\b(stage|burn) {letter}(\+1)?(?![\w+])",
                          lambda m: f"{m[1]} {int(number) + (1 if m[2] else 0)}", text)  # noqa: B023
    text = re.sub(r"\b(stage|burn) [nm](\+1)?\b", lambda m: f"a {m[1]}", text)
    text = re.sub(r"\bstage 0\b", "a strap-on booster", text)   # GCAT numbers strap-on boosters as stage 0
    return text.strip().rstrip(".") + "."


def group(kind):
    """Which of GROUPS a failure type belongs to."""
    m = re.match(r"^Sn([A-Z])?", kind or "")
    return BY_LETTER.get(m[1], 5) if m else BY_TYPE.get(kind, 5)


def lost_words(tag, names, flight):
    """What a failed launch lost: one satellite's name, "40 Kuiper satellites", or "NOAA-19 and 2 others"."""
    if tag in CREWED:
        return CREWED[tag]["lost"]
    names = [plain(re.sub(r"\?$", "", n)) for n in names if n]
    if not names:
        flight = re.sub(r"\?+$", "", flight or "")
        return flight if flight and not re.match(r"^(-|Unknown)", flight) else "No satellite listed"
    if len(names) == 1:
        return names[0]
    same = names[0]
    for n in names:
        while not n.startswith(same):
            same = same[:-1]
    if same != names[0] and re.search(r"[A-Za-z]$", same) and any(re.match(r"[A-Za-z]", n[len(same):]) for n in names):
        same = re.sub(r"\S+$", "", same)   # the names part ways inside a word
    same = re.sub(r"\s*\([^)]*$", "", same)
    for _ in range(3):
        same = re.sub(r"[\s\-\d(#.]+$", "", same)
        same = re.sub(r"\s(No|LV|FM|Group)$", "", same)
    if len(same) > 3:
        return f"{len(names)} {same} satellites"
    return f"{names[0]} and {len(names) - 1} other{'s' if len(names) > 2 else ''}"


def _day(iso):
    return f"{int(iso[8:10])} {MONTHS[int(iso[5:7]) - 1]} {iso[:4]}"


def _after(payloads, days, failed_again):
    """What came of a failed launch: its satellites, and when that kind of rocket next flew."""
    out, n = [], len(payloads)
    up = sum(1 for p in payloads if p.get("flag_in_orbit"))
    down = sorted(p["descent_date"] for p in payloads if p.get("descent_date"))
    if n and up == n:
        out.append(f"All {n} are still in orbit." if n > 1 else "It’s still in orbit.")
    elif up:
        out.append(f"{up} of {n} still in orbit.")
    elif down:
        out.append(f"{'The last one' if n > 1 else 'It'} came down on {_day(down[-1])}.")
    if days is None:
        out.append("This kind of rocket hasn’t flown since.")
    else:
        when = ("the same day" if days < 1 else f"{round(days)} day{'' if round(days) == 1 else 's'} later" if days < 60
                else f"{round(days / 30.4)} months later" if days < 730 else f"{round(days / 365)} years later")
        out.append(f"This kind of rocket flew again {when}{', and failed again' if failed_again else ''}.")
    return " ".join(out)


def top_of_range(failed, flights):
    """The top of the 95% range for a failure rate (Wilson)."""
    p, z = failed / flights, 1.96
    return (p + z * z / 2 / flights + z * math.sqrt(p * (1 - p) / flights + z * z / 4 / flights ** 2)) / (1 + z * z / flights)


# --- the link from a planned launch's rocket (Launch Library 2's name) to GCAT's -------------------------------------------

_ROMAN = {"I": "1", "II": "2", "III": "3"}


def _forms(name):
    """The ways a rocket's name may be written in the other source: spelled out, and by its initials."""
    name = plain(re.sub(r"\([^)]*\)", " ", name or ""))
    name = re.sub(r"\s+Block\s+\w+\s*$", "", name.strip(), flags=re.I)
    name = re.sub(r"(?<=[A-Za-z][ -])(I{1,3})$", lambda m: _ROMAN[m[1]], name.strip())
    full = re.sub(r"[^a-z0-9]", "", name.lower())
    initials = "".join(re.findall(r"[A-Z]|(?<=-)\d+$", name)).lower()
    return full, initials if len(name.split()) > 2 else ""


def _starts(whole, part):
    """True when `part` is the start of `whole` and doesn't stop inside a number (Long March 1 isn't Long March 12)."""
    return bool(part) and whole.startswith(part) and not (part[-1].isdigit() and whole[len(part):len(part) + 1].isdigit())


class Records:
    def __init__(self, doc, working=None):
        """`working`: {constellation: satellites working today}, from the app's objects."""
        self.working = dict(working or {})
        rows = [r for r in doc["records"] if r["launch_outcome"] != "Pad abort"]
        rows.sort(key=lambda r: (r["launch_datetime"], r["launch_tag"]))
        at = lambda r: datetime.fromisoformat(r["launch_datetime"])  # noqa: E731
        self.newest = at(rows[-1])
        self.years, series, version_flights = defaultdict(lambda: [0, 0]), defaultdict(list), Counter()
        makers, failed_rows = Counter(), []
        for r in rows:
            key = (r["launch_vehicle_generic_name"] or r["launch_vehicle_type"], r["launch_vehicle_family"])
            pad, bad = r["launch_outcome"] == "Pad explosion", r["launch_outcome"] == "Failure"
            if not pad:
                series[key].append((at(r), bad, r))
                version_flights[r["launch_vehicle_type"]] += 1
                year = self.years[at(r).year]
                year[0] += 1
                year[1] += bad
                if at(r).year == self.newest.year:
                    makers[r["launch_agency_name"]] += 1
            if pad or bad:
                failed_rows.append((r, key, len(series[key]), version_flights[r["launch_vehicle_type"]]))
        self.makers = makers
        self.failures = [self._failure(r, series[key], nth, own) for r, key, nth, own in failed_rows]
        self.rockets = self._rockets(series)
        self.bands = self._bands(series)
        self.batches = [
            {"day": at(r), "lat": r["launch_site_latitude"], "lon": r["launch_site_longitude"], "fleet": r["payload_constellation_name"],
             "n": r["payload_count"], "type": r["launch_vehicle_type"], "words": set(re.findall(r"[a-z]{4,}", " ".join(str(r[k] or "") for k in (
                 "payload_constellation_name", "payload_owner_name", "launch_flight_name", "launch_mission_name")).lower()))}
            for r in rows if r["payload_constellation_name"] and r["launch_outcome"] == "Success" and r["payload_count"]
            and r["launch_site_latitude"] is not None and self.newest - at(r) <= timedelta(days=BATCH_DAYS)]
        self.body, self.version = self._file(doc)
        for v in self.rockets:
            del v["launches"]   # only the browser reads them, from the file

    def _failure(self, r, flights, nth, own):
        payloads, tag = r["payloads"] or [], r["launch_tag"]
        pad = r["launch_outcome"] == "Pad explosion"
        when = datetime.fromisoformat(r["launch_datetime"])
        later = None if pad else next(((t, bad) for t, bad, x in flights if t > when), None)
        score = r["launch_success_fraction"] or 0
        owners = {re.split(r"/", p["owner_name"])[0] for p in payloads if p.get("owner_name")}
        owner = next(iter(owners)) if len(owners) == 1 else None
        said = cause(r["launch_failure_meaning"], r["launch_failure_stage"], r["launch_failure_burn"])
        code = r["launch_failure_type"] or ""
        return {
            "launch_tag": tag, "launch_date": r["launch_datetime"][:10], "rocket": plain(r["launch_vehicle_type"]),
            "ended": "pad" if pad else "wrong orbit" if score > 0 else "never reached orbit", "success_fraction": score,
            "group": GROUPS.index("On the pad") if pad else group(code), "failure_type": code or None,
            "failure_stage": r["launch_failure_stage"],
            "cause": ("Not certain: " if r["flag_failure_cause_uncertain"] and said else "") + (said or "GCAT gives no cause."),
            "note": r["launch_notes"], "highest_km": r["insertion_apogee_km"],
            "flag_highest_estimated": int("?" in (r["insertion_apogee_flag"] or "")),
            "site": r["launch_site_name"], "country": r["launch_site_country"],
            "lost": lost_words(tag, [p["payload_name"] for p in payloads], r["launch_flight_name"] or r["launch_mission_name"]),
            "payload_names": [plain(p["payload_name"]) for p in payloads if p.get("payload_name")], "payload_count": len(payloads),
            "owner": owner if owner and re.search(r"[a-z]", owner) and "Unknown" not in owner else None,
            "flight_number": nth, "version_flight_number": own,
            "afterwards": _after(payloads, (later[0] - when).total_seconds() / 86400 if later else None, later[1] if later else False)
            if not pad else self._pad_after(flights, when),
            "said": CREWED.get(tag, {}).get("said")}

    @staticmethod
    def _pad_after(flights, when):
        later = next(((t, bad) for t, bad, _ in flights if t > when), None)
        return _after([], (later[0] - when).total_seconds() / 86400 if later else None, later[1] if later else False)

    @staticmethod
    def _launch(r, nth):
        """One flight of a rocket still flying, for stepping through its record. What went wrong on a failure is in `failures`; a
        partial success, which isn't one, carries its own."""
        partial, names = r["launch_outcome"] == "Partial success", []
        for n in (r["launch_flight_name"], r["launch_mission_name"]):
            n = plain(re.sub(r"\?+$", "", n or "")).strip()
            if n and not re.match(r"^(-|Unknown)", n) and n not in names:
                names.append(n)
        n, fleet = r["payload_count"] or 0, r["payload_constellation_name"]
        fleet = fleet if fleet and re.search(r"[a-z]", fleet) else None     # GCAT's codes (7K-STMM) mean nothing to a visitor
        owner = re.split(r"/", r["payload_owner_name"] or "")[0] if n == 1 or fleet else ""   # a shared launch's one owner is only the first
        return {
            "flight_number": nth, "launch_tag": r["launch_tag"], "launch_date": r["launch_datetime"][:10],
            "launch_time": None if (r.get("launch_datetime_precision") or "day").startswith("day") else r["launch_datetime"][11:16],
            "rocket": plain(r["launch_vehicle_type"]), "outcome": r["launch_outcome"],
            "name": names[0] if names else None, "other_name": names[1] if len(names) > 1 else None,
            "payload_count": n, "fleet": fleet,
            "owner": owner if re.search(r"[a-z]", owner) and "Unknown" not in owner else None,
            "site": r["launch_site_name"], "country": r["launch_site_country"],
            "highest_km": r["insertion_apogee_km"], "flag_highest_estimated": int("?" in (r["insertion_apogee_flag"] or "")),
            "cause": cause(r["launch_failure_meaning"], r["launch_failure_stage"], r["launch_failure_burn"]) if partial else None,
            "success_fraction": r["launch_success_fraction"] if partial else None}

    def _rockets(self, series):
        out, tags = [], {f["launch_tag"] for f in self.failures}
        for (generic, family), flights in series.items():
            if self.newest - flights[-1][0] > timedelta(days=FLYING_DAYS):
                continue
            last, n = flights[-1][2], len(flights)
            failed = sum(bad for _, bad, _ in flights)
            types = {r["launch_vehicle_type"] for *_, r in flights}
            versions = OrderedDict()
            for t, bad, r in flights:
                v = versions.setdefault(plain(r["launch_vehicle_type"]), [0, 0, t.year, t.year])
                v[0] += 1
                v[1] += bad
                v[3] = t.year
            name = plain(last["launch_vehicle_type"]) if len(types) == 1 else re.sub(r"^CZ-", "Long March ", generic).replace("/", " and ")
            ten = [bad for t, bad, _ in flights if self.newest - t < timedelta(days=3652.5)]
            out.append({
                "rocket": name, "gcat_name": generic, "gcat_family": family, "types": sorted(types),
                "length_m": last["launch_vehicle_length_m"], "diameter_m": last["launch_vehicle_diameter_m"],
                "flag_boosters": int(last["launch_vehicle_min_stage"] == 0), "stages": last["launch_vehicle_max_stage"] or 2,
                "flights": n, "failures": failed, "flights_10_years": len(ten), "failures_10_years": sum(ten),
                "flights_past_year": sum(self.newest - t < timedelta(days=365.25) for t, *_ in flights),
                "first_flight": f"{flights[0][0]:%Y-%m-%d}", "last_flight": f"{flights[-1][0]:%Y-%m-%d}",
                "failed_flights": [{"flight_number": i, "launch_tag": r["launch_tag"]} for i, (_, bad, r) in enumerate(flights, 1)
                                   if bad and r["launch_tag"] in tags],
                "launches": [self._launch(r, i) for i, (*_, r) in enumerate(flights, 1)],
                "versions": [{"version": k, "flights": v[0], "failures": v[1], "first_year": v[2], "last_year": v[3]}
                             for k, v in sorted(versions.items(), key=lambda kv: (-kv[1][3], -kv[1][0], kv[0]))],
                "rank": top_of_range(failed, n)})
        # those with MANY flights by how good the record is, then the newer ones by how often they've flown
        out.sort(key=lambda v: (v["flights"] < MANY, v["rank"] if v["flights"] >= MANY else -v["flights"], v["failures"], v["rocket"]))
        for i, v in enumerate(out):
            v["rank"] = i + 1
        return out

    @staticmethod
    def _bands(series):
        new = [f for f in series.values() if f[0][0].year >= SINCE]
        out = []
        for a, b in BANDS:
            seen = [bad for f in new for _, bad, _ in f[a - 1:b]]
            out.append({"from_flight": a, "to_flight": b, "flights": len(seen), "failures": sum(seen)})
        return out

    def _file(self, doc):
        body = json.dumps({
            "dataset": "launch_records", "derived_from": "launches_past", **{k: doc.get(k) for k in ("generated_at", "run_id", "attribution")},
            "newest_launch": f"{self.newest:%Y-%m-%d}", "enough_flights": MANY, "first_flown_since": SINCE, "groups": list(GROUPS),
            "years": [{"year": y, "launches": n, "failures": f} for y, (n, f) in sorted(self.years.items())],
            "experience": self.bands, "rockets": self.rockets, "failures": self.failures,
        }, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return {"br": brotli.compress(body, quality=9), "gzip": gzip.compress(body, 6, mtime=0)}, hashlib.sha256(body).hexdigest()[:16]

    # --- for the page's own sentences ---------------------------------------------------------------------------------

    def hours_between(self):
        """Hours between launches so far this year, to the newest launch."""
        start = datetime(self.newest.year, 1, 1)
        return max(1, round(((self.newest - start).total_seconds() / 3600 + 24) / self.years[self.newest.year][0]))

    def record_year(self):
        """(year, launches) of the busiest year before this one."""
        return max(((y, n) for y, (n, _) in self.years.items() if y < self.newest.year), key=lambda x: x[1], default=None)

    def busiest(self):
        """(company, its launches this year, the share of all)."""
        name, n = self.makers.most_common(1)[0]
        return name, n, n / self.years[self.newest.year][0]

    def flying(self):
        """What all the rockets still flying have done, together."""
        flights = [v["flights"] for v in self.rockets]
        return {"rockets": len(flights), "flights": sum(flights), "failures": sum(v["failures"] for v in self.rockets),
                "average": round(sum(flights) / len(flights)), "half": sorted(flights)[len(flights) // 2]}

    def failure_counts(self):
        flown = [f for f in self.failures if f["ended"] != "pad"]
        return {"failed": len(flown), "launches": sum(n for n, _ in self.years.values()),
                "space": sum(1 for f in flown if f["ended"] == "never reached orbit" and (f["highest_km"] or 0) >= 100),
                "wrong": sum(1 for f in flown if f["ended"] == "wrong orbit"),
                "engines": sum(1 for f in self.failures if f["group"] == 0), "all": len(self.failures)}

    # --- for a planned launch -----------------------------------------------------------------------------------------

    def rocket_of(self, name):
        """The rocket still flying that Launch Library 2's name means, or None. The most exact match wins: the version's own
        name, a name that starts the version's (Vulcan; Ariane 6 for Ariane 62), then the group's name at the start of it
        (Atlas V N22)."""
        full, initials = _forms(name)
        best = None
        for v in self.rockets:
            for t in v["types"]:
                g = _forms(t)[0]
                score = (4 if g == full or (initials and g == initials) else 3 if _starts(full, g) else 2 if _starts(g, full)
                         else 1 if full and g.startswith(full) else 0)
                best = max(best or (0, 0, None), (score, v["flights"], v), key=lambda x: x[:2])
            g = _forms(v["gcat_name"])[0]
            score = 4 if g == full or (initials and g == initials) else 1 if _starts(full, g) else 0
            best = max(best, (score, v["flights"], v), key=lambda x: x[:2])
        return best[2] if best and best[0] else None

    def batch(self, r):
        """How many satellites a planned launch may carry, from the same fleet's last flights from the same place:
        {"fleet", "usual", "low", "high", "flights", "working"} or None. The mission's first word has to be in the name of the
        fleet, its owner or those flights ("SatNet LEO Group 5" and China SatNet), so no list ties the two sources together. Only flights on the
        same rocket count, only fleets that go up several at a time, and never a mission listed as secret."""
        word = re.match(r"[a-z]{4,}", (r["mission"] or "").lower())
        rocket = self.rocket_of(r["rocket"])
        if not word or not rocket or r["lat"] is None or r["lon"] is None or r["purpose"] == "Government/Top Secret":
            return None
        near = [b for b in self.batches if word[0] in b["words"] and b["type"] in rocket["types"] and km(r["lat"], r["lon"], b["lat"], b["lon"]) < SAME_KM][-LAST_BATCHES:]
        if len(near) < FEW_BATCHES or len({b["fleet"] for b in near}) != 1:
            return None
        sizes = [b["n"] for b in near]
        if min(sizes) < 2:
            return None
        most = Counter(sizes)
        return {"fleet": near[0]["fleet"], "usual": max(most, key=lambda n: (most[n], n)), "low": min(sizes), "high": max(sizes),
                "flights": len(near), "working": self.working.get(near[0]["fleet"])}


def load(doc, objects=()):
    """Records from the launches_past dataset, or None without it (it is optional: the page then has no past sections)."""
    if doc is None or not doc.get("records"):
        return None
    working = Counter(o.get("satellite_constellation_name") for o in objects if o.get("operational_status") == "Active")
    working.pop(None, None)
    return Records(doc, working)
