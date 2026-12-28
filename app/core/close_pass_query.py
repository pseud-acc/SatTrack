"""Long close-pass history ranges, counted and paged by the app (D-111 page, "As built"; owner, 24 Dec 2026).

A phone can't hold a month of passes (30 days: about 36,000 passes, 6.6 MB to download, about 240 MB of browser memory),
yet every count on the page must agree with the Filter. So for a range longer than 7 days the browser asks
GET /data/close_passes/history/query.json for the counts and one page of passes:

    ?from=YYYY-MM-DD&to=YYYY-MM-DD   the range (days not in the index are skipped)
    &grp=sat-sat,sat-deb,deb-deb     the pairs kept (the page's group keys)
    &sub=00,03                       only these kinds of pair: two object kinds (0 working satellite, 1 satellite not working,
                                     2 rocket body, 3 debris, 4 not known); none given keeps every kind
    &fleet=Starlink                  only passes with a member of this constellation (exact name)
    &wreck=1                         only passes with a piece of the 2007 and 2009 wrecks (close_passes.WRECKS)
    &dist=d1,d2,d3,d4                the distance bands kept: under 200 m, 200-500 m, 500 m-1 km, now farther than 1 km
    &unc=u1|u5|u25|uany              the most the 68% uncertainty may be: 1, 5 or 25 km, or any (also not measured)
    &q=text                          a satellite name, catalogue number, operator, owner or group (case ignored)
    &sort=t|miss|unc|sure&dir=1|-1   the list's order (time, best distance, uncertainty, or the distance with its
                                     uncertainty added), with the page's tie rules
    &n=8,8,8                         how many rows of each pair group to send
    &thr=1                           the screen's threshold, km (the bands are its fifth, half and whole)
    &pts=1                           also send every matching pass as a dot for the globe (points(); the page asks only
                                     when the filter or search changed, not for a new order or more rows)

It answers the range's totals and the matching totals (each split by the rows' status tag, so the parts add up), each
filter choice's count with the other filters applied (the drawer's counts), each group's matching count, and that many
rows per group (the pairs' own counts, "grp" and "sub", leave both pair filters out; "fleets" counts the whole range):
each the day file's own event, unchanged, with its day; with pts=1, also a dot for every match. The
rules mirror static/viewer/close_passes.js (caseOf, the best figure, the bands); tests check the two give the same
answers on the sample.

Memory: a compact copy of each day (a few numbers per pass, its search text and where its record starts, about
0.17 MB a day) is kept per worker,
keyed by the day file's SHA-256, up to SUMMARY_BYTES (LRU), so a frozen day is read once; the page rows are read from the
day files through close_pass_history's own 4 MB cache.
"""
from __future__ import annotations

import base64
import gzip
import json
import math
import threading
from collections import OrderedDict

import numpy as np

from app.core import close_pass_history as cph
from app.core.close_passes import WRECKS, object_kind

SUMMARY_BYTES = 6 * 1024 * 1024
GROUPS = ("sat-sat", "sat-deb", "deb-deb")
GROUP_OF = {"sat_sat": 0, "sat_deb": 1, "deb_deb": 2}
DISTS = ("d1", "d2", "d3", "d4")
SUBS = tuple(f"{a}{b}" for a in range(5) for b in range(a, 5))   # the kinds of pair, by object_kind, the lower first
UNCS = {"u1": 1.0, "u5": 5.0, "u25": 25.0, "uany": None}
MAX_ROWS = 500   # rows a group may ask for in one request
MAX_DAYS = 31    # the longest range counted here: about 4.5 MB of compact days per worker at today's 1,200 passes a day


def kind(ev, predicted_h):
    """What happened to a pass (D-111 section 3), as caseOf in the page script."""
    p, r = ev.get("predicted"), ev.get("rescreened")
    if not p:
        return "found" if (predicted_h or 0) > 0 else "nopred"
    if ev.get("rescreen_state") == "due":
        return "due"
    if not r or ev.get("rescreen_state") != "rescreened" or r.get("outcome") == "not_rescreened":
        return "notrs"
    if r.get("outcome") == "within_threshold":
        return "held"
    if r.get("outcome") == "farther":
        return "farther"
    return "gone"


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


COLOURS = {"PAYLOAD": 0, "ROCKET BODY": 1, "DEBRIS": 2}   # the page's colour keys: pay, rck, deb; anything else unk (3)


def _colour(o):
    return COLOURS.get((o.get("object_type") or "").upper(), 3)


def _obj(facts, geo):
    o = {**(facts or {}), **(geo or {})}
    name = o.get("object_name") or f"NORAD {o.get('satcat_id')}"
    return o, name


def _nice(name):
    n = name or "Unnamed object"
    if n.startswith("STARLINK-"):
        n = "Starlink-" + n[len("STARLINK-"):]
    return "ISS (Zarya)" if n == "ISS (ZARYA)" else n


class Day:
    """One day's passes as a few numpy columns: time (s), best distance (km), uncertainty (km, NaN when not measured),
    pair group (0 sat-sat, 1 sat-deb, 2 deb-deb), the row's status tag, the globe's dot (where and its colours), and
    the search text (each pass's names, numbers, operators, owners and constellations, upper case, one line each), as
    the page script builds them."""
    __slots__ = ("day", "n", "t", "dm", "e", "g", "tag", "lat", "lon", "h", "ck", "sub", "wreck", "names", "fa", "fb", "text", "starts", "nbytes", "info",
                 "at")

    def __init__(self, doc, raw=""):
        cov = doc.get("coverage") or {}
        self.day = doc["day"]
        self.info = {"day": self.day, "status": doc.get("status"), "predicted_h": cov.get("predicted_h") or 0,
                     "latest_rescreen": cov.get("latest_rescreen")}
        t, dm, e, g, tag, lat, lon, ck, lines = [], [], [], [], [], [], [], [], []
        height, kinds, wreck, fleets, fa, fb = [], [], [], {"": 0}, [], []
        for ev in doc.get("records") or []:
            k = kind(ev, self.info["predicted_h"])
            geo = ev["rescreened"] if k in ("held", "farther", "found", "nopred") else ev["predicted"]
            miss = _num(geo.get("miss_km"))
            t.append(_parse_t(geo.get("closest_utc") or ev["closest_utc"]))
            dm.append(math.inf if k == "gone" else miss if miss is not None else math.nan)
            lo, hi = _num(geo.get("distance_min_p68_km")), _num(geo.get("distance_max_p68_km"))
            e.append(max(0.0, hi - miss) if lo is not None and hi is not None and miss is not None else math.nan)
            a, na = _obj(ev.get("a"), geo.get("a"))
            b, nb = _obj(ev.get("b"), geo.get("b"))
            sa, sb = (a.get("object_type") or "").upper() == "PAYLOAD", (b.get("object_type") or "").upper() == "PAYLOAD"
            g.append(0 if sa and sb else 1 if sa or sb else 2)
            # where the globe draws it and its two colours, as passOf in the page script: the satellite first, the
            # point halfway between the two (by latitude; by longitude unless they straddle the date line)
            if not sa and sb:
                a, b = b, a
            la, lb, oa, ob = (_num(a.get("latitude")) or 0.0, _num(b.get("latitude")) or 0.0,
                              _num(a.get("longitude")) or 0.0, _num(b.get("longitude")) or 0.0)
            lat.append((la + lb) / 2)
            lon.append((oa + ob) / 2 if abs(oa - ob) < 180 else oa)
            ck.append(_colour(a) * 4 + _colour(b))
            height.append(((_num(a.get("height_km")) or 0.0) + (_num(b.get("height_km")) or 0.0)) / 2)
            ka, kb = sorted((object_kind(a), object_kind(b)))
            kinds.append(SUBS.index(f"{ka}{kb}"))
            wreck.append(na in WRECKS or nb in WRECKS)
            fa.append(fleets.setdefault(a.get("satellite_constellation_name") or "", len(fleets)))
            fb.append(fleets.setdefault(b.get("satellite_constellation_name") or "", len(fleets)))
            tag.append(k not in ("due", "notrs"))
            words = [na, nb, _nice(na), _nice(nb), a.get("satcat_id"), b.get("satcat_id"), a.get("operator_group_name"),
                     b.get("operator_group_name"), a.get("owner_country"), b.get("owner_country"),
                     a.get("satellite_constellation_name"), b.get("satellite_constellation_name")]
            lines.append(" ".join(str(w) for w in words if w not in (None, "")).upper().replace("\n", " "))
        self.t, self.dm, self.e = np.array(t, float), np.array(dm, float), np.array(e, float)
        # tag: the row's status, Re-screened (True) or Predicted
        self.g, self.tag = np.array(g, np.int8), np.array(tag, bool)
        # the globe's dot: where (hundredths of a degree) and its two colours
        self.lat = np.round(np.array(lat, float) * 100).astype(np.int16)
        self.lon = np.round(np.array(lon, float) * 100).astype(np.int16)
        self.h = np.round(np.array(height, float)).astype(np.int16)   # km up, halfway between the two
        self.ck = np.array(ck, np.uint8)
        self.sub, self.wreck = np.array(kinds, np.int8), np.array(wreck, bool)
        self.names, self.fa, self.fb = list(fleets), np.array(fa, np.int16), np.array(fb, np.int16)
        self.n = len(t)
        lens = np.array([len(x) + 1 for x in lines], np.int64)
        self.starts = np.concatenate([[0], np.cumsum(lens)[:-1]]) if self.n else np.zeros(0, np.int64)
        self.text = "\n".join(lines)
        # where each record starts in the day file's JSON, so a row is read without parsing the whole file again (the
        # records are the file's only objects that start with "event_id"); none when the file is laid out otherwise
        at, i, mark = [], raw.find('{"event_id"'), '{"event_id"'
        while i >= 0:
            at.append(i)
            i = raw.find(mark, i + 1)
        self.at = np.array(at, np.int64) if len(at) == self.n else None
        self.nbytes = self.t.nbytes * 3 + self.n * 15 + self.starts.nbytes + len(self.text) + 600 + 70 * len(fleets)

    def fleet(self, name):
        """A mask of the passes with a member of the constellation `name`, or None for no fleet filter."""
        if not name:
            return None
        k = self.names.index(name) if name in self.names else -1
        return (self.fa == k) | (self.fb == k)

    def search(self, q):
        """A mask of the passes whose search text holds q (upper case), or None for no search."""
        if not q:
            return None
        mask, at, text, hits = np.zeros(self.n, bool), self.text.find(q), self.text, []
        while at >= 0:
            hits.append(at)
            nl = text.find("\n", at)            # one hit a line is enough: go on from the next line
            if nl < 0:
                break
            at = text.find(q, nl + 1)
        if hits:
            mask[np.searchsorted(self.starts, np.array(hits), side="right") - 1] = True
        return mask


def _parse_t(iso):
    from datetime import datetime
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


class _Summaries:
    """Per-worker LRU of Day, keyed by the day file's gzip SHA-256, capped by SUMMARY_BYTES."""

    def __init__(self, cap=SUMMARY_BYTES):
        self.cap, self.size, self.items, self.lock = cap, 0, OrderedDict(), threading.Lock()

    def get(self, key):
        with self.lock:
            d = self.items.get(key)
            if d is not None:
                self.items.move_to_end(key)
            return d

    def put(self, key, d):
        with self.lock:
            if key in self.items or d.nbytes > self.cap:
                return
            self.items[key] = d
            self.size += d.nbytes
            while self.size > self.cap and self.items:
                _, old = self.items.popitem(last=False)
                self.size -= old.nbytes


_summaries = _Summaries()


def reset():
    global _summaries
    _summaries = _Summaries()


def _raw(row, day):
    body = cph.day_bytes(row, day, "gz")
    if body is None:
        raise cph.Unavailable("the day file is missing")
    return gzip.decompress(body)


def summary(row, day):
    d = _summaries.get(row["gz_sha256"])
    if d is None:
        raw = _raw(row, day).decode("utf-8")
        d = Day(json.loads(raw), raw)
        _summaries.put(row["gz_sha256"], d)
    return d


_decoder = json.JSONDecoder()


def records(d, row, picks):
    """The day file's own records at positions `picks` (each exactly as published)."""
    raw = _raw(row, d.day)
    if d.at is None:   # character offsets into the decoded text
        recs = json.loads(raw)["records"]
        return {i: recs[i] for i in picks}
    text = raw.decode("utf-8")
    return {i: _decoder.raw_decode(text, int(d.at[i]))[0] for i in picks}


def points(lat, lon, height, ck):
    """Every matching pass as a dot for the globe and the height picture, packed: all latitudes, then all longitudes (in
    hundredths of a degree, as Day keeps them), then all heights (km), each int16 little-endian, then all colour keys (one
    byte: the first object's colour x 4 + the second's; colours 0 satellite, 1 rocket body, 2 debris, 3 not known), base64.
    Seven bytes a pass."""
    cols = b"".join(np.asarray(x).astype("<i2").tobytes() for x in (lat, lon, height))
    return base64.b64encode(cols + np.asarray(ck, np.uint8).tobytes()).decode("ascii")


def _fleet_counts(days):
    """[[constellation, passes with a member of it]] over the days, most first: the fleet filter's choices."""
    out = {}
    for d in days:
        for k, name in enumerate(d.names):
            if name:
                out[name] = out.get(name, 0) + int(((d.fa == k) | (d.fb == k)).sum())
    return sorted(([k, v] for k, v in out.items()), key=lambda x: (-x[1], x[0]))


def query(days, rows_by_day, grp, dist, unc, q, sort="t", direction=-1, n=(8, 8, 8), thr=1.0, want_points=False,
          sub=(), fleet="", wreck=False):
    """The counts and rows for one request, by the page script's rules (match, ordered). `days`: [Day];
    rows_by_day: {day: index record}, to read the rows sent; thr: the screen's threshold (km), whose fifth and half
    split the distance bands; want_points: also send every matching pass as a dot for the globe (points());
    sub: the kinds of pair kept (SUBS; empty: all), fleet: a constellation, wreck: only pieces of the known wrecks."""
    cat = lambda name: np.concatenate([getattr(d, name) for d in days]) if days else np.zeros(0)
    t, dm, e, g = cat("t"), cat("dm"), cat("e"), cat("g").astype(int)
    tag = cat("tag").astype(bool)
    which = np.concatenate([np.full(d.n, k) for k, d in enumerate(days)]) if days else np.zeros(0, int)
    pos = np.concatenate([np.arange(d.n) for d in days]) if days else np.zeros(0, int)
    hits = [d.search(q) for d in days]
    found = np.concatenate([h if h is not None else np.ones(d.n, bool) for h, d in zip(hits, days)]) if days else np.zeros(0, bool)
    in_fleet = [d.fleet(fleet) for d in days]
    if fleet and days:
        found = found & np.concatenate(in_fleet)
    if wreck and days:
        found = found & cat("wreck").astype(bool)
    kinds = cat("sub").astype(int)
    ok_s = np.isin(kinds, [SUBS.index(x) for x in sub]) if sub else np.ones(len(t), bool)
    with np.errstate(invalid="ignore"):
        band = np.where(dm < thr / 5, 0, np.where(dm < thr / 2, 1, np.where(dm < thr, 2, 3)))
        band = np.where(np.isnan(dm), 0, band)   # a distance not given counts as under the first cut, as in the page
        ok_g = np.isin(g, [GROUPS.index(x) for x in grp])
        ok_d = np.isin(band, [DISTS.index(x) for x in dist])
        unc_ok = {k: np.ones(len(e), bool) if cap is None else (~np.isnan(e)) & (e <= cap) for k, cap in UNCS.items()}
    ok_u = unc_ok[unc]
    m = found & ok_g & ok_s & ok_d & ok_u
    opt = {"grp": {x: int((found & ok_d & ok_u & (g == k)).sum()) for k, x in enumerate(GROUPS)},
           "dist": {x: int((found & ok_g & ok_s & ok_u & (band == k)).sum()) for k, x in enumerate(DISTS)},
           "unc": {k: int((found & ok_g & ok_s & ok_d & v).sum()) for k, v in unc_ok.items()},
           "sub": {x: int((found & ok_d & ok_u & (kinds == k)).sum()) for k, x in enumerate(SUBS)}}
    key = t if sort == "t" else dm if sort == "miss" else dm + e if sort == "sure" else e
    missing = np.isnan(key)
    with np.errstate(invalid="ignore"):
        primary = np.where(missing, 0.0, key * direction)
    groups, want = {}, {}
    for k, name in enumerate(GROUPS):
        idx = np.flatnonzero(m & (g == k))
        # the order: measured first, by the key (in the chosen direction), then the best distance, then the time
        o = idx[np.lexsort((t[idx], dm[idx], primary[idx], missing[idx]))] if len(idx) else idx
        top = o[:max(0, min(MAX_ROWS, n[k]))]
        groups[name] = {"count": int(len(idx)), "rows": [(days[which[i]], int(pos[i])) for i in top]}
        for d, i in groups[name]["rows"]:
            want.setdefault(d.day, set()).add(i)
    by_day = {d.day: d for d in days}
    docs = {day: records(by_day[day], rows_by_day[day], picks) for day, picks in want.items()}
    for name in GROUPS:
        groups[name]["rows"] = [{"day": d.day, "event": docs[d.day][i]} for d, i in groups[name]["rows"]]
    # the split by each row's status tag (Re-screened or Predicted), so its two parts add up to the count; a pass with
    # both a kept prediction and a re-screen counts once, as Re-screened
    out = {"total": int(len(t)), "total_rescreened": int(tag.sum()), "total_predicted": int((~tag).sum()),
           "matched": int(m.sum()), "matched_rescreened": int((m & tag).sum()), "matched_predicted": int((m & ~tag).sum()),
           "options": opt, "groups": groups, "days": [d.info for d in days], "fleets": _fleet_counts(days)}
    if want_points:
        out["points"] = points(cat("lat")[m], cat("lon")[m], cat("h")[m], cat("ck")[m])
    return out


def register_close_pass_query_route(server):
    """Add GET /data/close_passes/history/query.json (404 while no index is published)."""
    from flask import Response, abort, request

    from app.core.state import get_app_data

    @server.route("/data/close_passes/history/query.json")
    def serve_close_pass_query():
        days = cph.index_days(get_app_data()["data"].get("datasets", {}))
        if not days:
            abort(404)
        a, b = request.args.get("from", ""), request.args.get("to", "")
        if not (cph.DAY.match(a) and cph.DAY.match(b)) or a > b:
            abort(400)
        split = lambda name, allowed, default: (set(x for x in request.args.get(name, default).split(",") if x in allowed))
        grp = split("grp", GROUPS, ",".join(GROUPS))
        dist = split("dist", DISTS, ",".join(DISTS))
        unc = request.args.get("unc", "uany")
        unc = unc if unc in UNCS else "uany"
        q = request.args.get("q", "").strip().upper()[:80]
        sort = request.args.get("sort", "t")
        sort = sort if sort in ("t", "miss", "unc", "sure") else "t"
        direction = -1 if request.args.get("dir", "-1") == "-1" else 1
        try:
            n = tuple(int(x) for x in request.args.get("n", "8,8,8").split(","))[:3]
            n = n if len(n) == 3 else (8, 8, 8)
        except ValueError:
            abort(400)
        try:
            thr = float(request.args.get("thr", "1"))
        except ValueError:
            abort(400)
        if not (0 < thr < 100):
            abort(400)
        sub = tuple(x for x in request.args.get("sub", "").split(",") if x in SUBS)
        fleet, wreck = request.args.get("fleet", "").strip()[:80], request.args.get("wreck", "0") == "1"
        want_points = request.args.get("pts", "0") == "1"
        chosen = {k: v for k, v in days.items() if a <= k <= b}
        if len(chosen) > MAX_DAYS:
            abort(400)
        try:
            summaries = [summary(chosen[k], k) for k in sorted(chosen)]
            out = query(summaries, chosen, grp, dist, unc, q, sort, direction, n, thr, want_points, sub, fleet, wreck)
        except cph.Unavailable:
            return Response(b'{"error":"close-pass history is unavailable just now"}', status=503,
                            mimetype="application/json", headers={"Retry-After": "60"})
        return Response(json.dumps(out, separators=(",", ":")), status=200, mimetype="application/json",
                        headers={"Cache-Control": "no-cache"})
