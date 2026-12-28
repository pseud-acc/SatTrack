"""GET /data/close_passes/history/query.json: long close-pass ranges counted and paged by the app (app/core/close_pass_query.py).

Owner, 24 Dec 2026: every count on the page must follow the Filter, and a phone must not hold a month of passes. Expected
figures are worked out here from the sample's day files in plain Python (the pass's kind, best figure, bands and order
written out again), never from the module.
"""
import gzip
import json
import math
from datetime import datetime

import pytest

from _support import APP_DATA_DIR

HISTORY = APP_DATA_DIR / "close_passes" / "history"
INDEX = json.loads(gzip.decompress((APP_DATA_DIR / "close_pass_history_index.json.gz").read_bytes()))["records"]
DAYS = [r["day"] for r in INDEX]
URL = "/data/close_passes/history/query.json"


def passes(days):
    """Every pass of `days`: its record, day, group, best distance, uncertainty, time, flags and search text."""
    out = []
    for d in days:
        doc = json.loads(gzip.decompress((HISTORY / f"{d}.json.gz").read_bytes()))
        ph = doc["coverage"]["predicted_h"]
        for ev in doc["records"]:
            p, r = ev["predicted"], ev["rescreened"]
            if p is None:
                k = "found" if ph > 0 else "nopred"
            elif ev["rescreen_state"] == "due":
                k = "due"
            elif r is None or ev["rescreen_state"] != "rescreened" or r["outcome"] == "not_rescreened":
                k = "notrs"
            else:
                k = {"within_threshold": "held", "farther": "farther"}.get(r["outcome"], "gone")
            geo = r if k in ("held", "farther", "found", "nopred") else p
            lo, hi = geo.get("distance_min_p68_km"), geo.get("distance_max_p68_km")
            pay = [((ev[x] or {}).get("object_type") or "") == "PAYLOAD" for x in ("a", "b")]
            text = " ".join(str(v) for x in ("a", "b") for v in (ev[x].get("object_name"), ev[x].get("satcat_id"),
                            ev[x].get("operator_group_name"), ev[x].get("owner_country"),
                            ev[x].get("satellite_constellation_name")) if v).upper()
            out.append({"ev": ev, "day": d, "g": "sat-sat" if all(pay) else "sat-deb" if any(pay) else "deb-deb",
                        "dm": math.inf if k == "gone" else geo["miss_km"],
                        "e": max(0.0, hi - geo["miss_km"]) if lo is not None and hi is not None else None,
                        "t": datetime.fromisoformat((geo.get("closest_utc") or ev["closest_utc"]).replace("Z", "+00:00")).timestamp(),
                        "pred": p is not None, "rs": r is not None and ev["rescreen_state"] == "rescreened" and r["outcome"] != "not_rescreened",
                        "tag": "Predicted" if k in ("due", "notrs") else "Re-screened", "geo": geo,
                        "text": text})
    return out


def band(dm):
    return "d1" if dm < 0.2 else "d2" if dm < 0.5 else "d3" if dm < 1.0 else "d4"


def get(client, **args):
    res = client.get(URL, query_string={"from": DAYS[0], "to": DAYS[-1], **args})
    assert res.status_code == 200, res.get_data(as_text=True)
    return res.get_json()


def test_the_whole_range_is_counted_and_each_section_sends_its_first_rows_newest_first(client):
    want = passes(DAYS)
    out = get(client)
    assert (out["total"], out["matched"]) == (len(want), len(want))
    # the split follows each row's status tag, so it adds up to the total (a pass with both a kept prediction and a
    # re-screen is one Re-screened row, not one of each)
    assert out["total_rescreened"] == sum(p["tag"] == "Re-screened" for p in want)
    assert out["total_predicted"] == sum(p["tag"] == "Predicted" for p in want)
    assert out["total_rescreened"] + out["total_predicted"] == out["total"]
    assert sum(p["pred"] and p["rs"] for p in want) > 0          # the sample has passes with both, where the old split overcounted
    for g in ("sat-sat", "sat-deb", "deb-deb"):
        mine = sorted((p for p in want if p["g"] == g), key=lambda p: (-p["t"], p["dm"]))
        assert out["groups"][g]["count"] == len(mine)
        rows = out["groups"][g]["rows"]
        assert len(rows) == min(8, len(mine))
        assert [r["event"] for r in rows] == [p["ev"] for p in mine[:8]]       # each the day file's own record
        assert [r["day"] for r in rows] == [p["day"] for p in mine[:8]]
    assert [d["day"] for d in out["days"]] == DAYS                         # each day's facts, for the rows' wording


def test_filter_counts_follow_every_other_filter_as_the_drawer_shows_them(client):
    want = passes(DAYS)
    out = get(client, grp="sat-deb,deb-deb", dist="d1,d2,d3", unc="u5")
    ok_u = lambda p: p["e"] is not None and p["e"] <= 5
    m = [p for p in want if p["g"] != "sat-sat" and band(p["dm"]) != "d4" and ok_u(p)]
    assert out["matched"] == len(m)
    assert out["matched_predicted"] == sum(p["tag"] == "Predicted" for p in m)
    assert out["matched_rescreened"] == sum(p["tag"] == "Re-screened" for p in m)
    assert out["matched_predicted"] + out["matched_rescreened"] == out["matched"]
    assert out["total"] == len(want)
    assert out["options"]["grp"] == {g: sum(1 for p in want if p["g"] == g and band(p["dm"]) != "d4" and ok_u(p))
                                     for g in ("sat-sat", "sat-deb", "deb-deb")}
    assert out["options"]["dist"] == {d: sum(1 for p in want if p["g"] != "sat-sat" and band(p["dm"]) == d and ok_u(p))
                                      for d in ("d1", "d2", "d3", "d4")}
    caps = {"u1": 1, "u5": 5, "u25": 25}
    base = [p for p in want if p["g"] != "sat-sat" and band(p["dm"]) != "d4"]
    assert out["options"]["unc"] == {**{k: sum(1 for p in base if p["e"] is not None and p["e"] <= c) for k, c in caps.items()},
                                     "uany": len(base)}


def test_closest_first_and_the_search_and_more_rows(client):
    want = passes(DAYS)
    name = next(p for p in want if p["ev"]["a"].get("operator_group_name"))["ev"]["a"]["operator_group_name"]
    out = get(client, q=name.lower(), sort="miss", dir="1", n="3,30,3")
    hit = [p for p in want if name.upper() in p["text"]]
    assert out["matched"] == len(hit) > 0
    mine = sorted((p for p in hit if p["g"] == "sat-deb"), key=lambda p: (p["dm"], p["t"]))
    assert [r["event"]["event_id"] for r in out["groups"]["sat-deb"]["rows"]] == [p["ev"]["event_id"] for p in mine[:30]]
    assert len(out["groups"]["sat-sat"]["rows"]) == min(3, sum(1 for p in hit if p["g"] == "sat-sat"))


def test_a_part_of_the_range_and_no_groups(client):
    out = get(client, **{"from": DAYS[1], "to": DAYS[2]})
    assert out["total"] == len(passes(DAYS[1:3]))
    none = get(client, grp="")
    assert none["matched"] == 0 and all(not g["rows"] for g in none["groups"].values())


@pytest.mark.parametrize("args", [{"from": "2026-12-23", "to": "2026-12-16"}, {"from": "nope"}, {"n": "a,b,c"},
                                  {"thr": "0"}])
def test_a_bad_request_is_refused(client, args):
    assert client.get(URL, query_string={"from": DAYS[0], "to": DAYS[-1], **args}).status_code == 400


def test_more_than_31_days_is_refused(client, monkeypatch):
    from app.core import close_pass_query as cq
    monkeypatch.setattr(cq, "MAX_DAYS", 2)
    assert client.get(URL, query_string={"from": DAYS[0], "to": DAYS[-1]}).status_code == 400
    assert client.get(URL, query_string={"from": DAYS[0], "to": DAYS[1]}).status_code == 200


def test_the_compact_days_are_kept_per_worker_within_their_cap():
    from app.core import close_pass_query as cq
    cq.reset()
    rows = {r["day"]: r for r in INDEX}
    days = [cq.summary(rows[d], d) for d in DAYS]
    assert cq._summaries.size == sum(d.nbytes for d in days) <= cq.SUMMARY_BYTES
    assert all(d.at is not None for d in days)        # rows are read straight from where each record starts
    small = cq._Summaries(cap=max(d.nbytes for d in days) + 1)
    for d in days:
        small.put(d.day, d)
    assert small.size <= small.cap and 1 <= len(small.items) < len(days)


def dots_expected(ps):
    """Each pass's dot worked out with pandas from its record: halfway between the two objects (by longitude unless they
    straddle the date line, then the first object's), the satellite first, its colours by object type."""
    import pandas as pd
    colour = {"PAYLOAD": 0, "ROCKET BODY": 1, "DEBRIS": 2}
    rows = []
    for p in ps:
        ev, geo = p["ev"], p["geo"]
        a, b = {**ev["a"], **geo["a"]}, {**ev["b"], **geo["b"]}
        if a.get("object_type") != "PAYLOAD" and b.get("object_type") == "PAYLOAD":
            a, b = b, a
        rows.append({"lat_a": a["latitude"], "lat_b": b["latitude"], "lon_a": a["longitude"], "lon_b": b["longitude"], "h": (a["height_km"] + b["height_km"]) / 2,
                     "ca": colour.get(a.get("object_type"), 3), "cb": colour.get(b.get("object_type"), 3)})
    df = pd.DataFrame(rows)
    df["lat"] = ((df.lat_a + df.lat_b) / 2 * 100).round().astype(int)
    mid = ((df.lon_a + df.lon_b) / 2).where((df.lon_a - df.lon_b).abs() < 180, df.lon_a)
    df["lon"] = (mid * 100).round().astype(int)
    df["ck"] = df.ca * 4 + df.cb
    df["h"] = df.h.round().astype(int)
    return sorted(zip(df.lat, df.lon, df.h, df.ck))


def dots_sent(b64, n):
    """The packed dots read back with the standard library: n latitudes, n longitudes, n heights (int16 little-endian), n bytes."""
    import base64
    import struct
    raw = base64.b64decode(b64)
    assert len(raw) == 7 * n
    lat, lon = struct.unpack(f"<{n}h", raw[:2 * n]), struct.unpack(f"<{n}h", raw[2 * n:4 * n])
    h = struct.unpack(f"<{n}h", raw[4 * n:6 * n])
    return sorted(zip(lat, lon, h, raw[6 * n:]))


def test_the_globe_gets_a_dot_for_every_matching_pass_only_when_asked(client):
    """Every matching pass is drawn on the globe, not only the rows listed: the answer carries a packed dot per match."""
    want = passes(DAYS)
    assert "points" not in get(client)                                 # not asked: a new order or more rows
    out = get(client, pts="1")
    assert out["matched"] == len(want) > 3 * 8                         # more passes than rows listed
    assert dots_sent(out["points"], out["matched"]) == dots_expected(want)
    # filtered: the dots follow the filter, as every count does
    out = get(client, pts="1", grp="sat-deb,deb-deb", dist="d1,d2,d3")
    m = [p for p in want if p["g"] != "sat-sat" and band(p["dm"]) != "d4"]
    assert out["matched"] == len(m) and dots_sent(out["points"], out["matched"]) == dots_expected(m)
    none = get(client, pts="1", grp="")
    assert none["matched"] == 0 and none["points"] == ""


def kinds_of(p):
    """The kind of pair, written out again: 0 working satellite, 1 one not working, 2 rocket body, 3 debris, 4 not known."""
    no = lambda o: ({"PAYLOAD": 0 if o.get("operational_status") == "Active" else 1, "ROCKET BODY": 2, "DEBRIS": 3}
                    .get(o.get("object_type"), 4))
    return "".join(str(k) for k in sorted(no(p["ev"][x]) for x in ("a", "b")))


def test_a_kind_of_pair_a_fleet_and_the_known_wrecks_narrow_every_count(client):
    want = passes(DAYS)
    out = get(client)
    subs = {k: sum(kinds_of(p) == k for p in want) for k in out["options"]["sub"]}
    assert out["options"]["sub"] == subs and sum(subs.values()) == len(want)
    k = max(subs, key=subs.get)
    one = get(client, sub=k)
    assert one["matched"] == subs[k] and one["options"]["sub"] == subs            # the other kinds stay to choose from
    assert sum(one["options"]["dist"].values()) == subs[k]
    fleets = [{p["ev"][x].get("satellite_constellation_name") for x in ("a", "b")} - {None, ""} for p in want]
    assert {n: c for n, c in out["fleets"]} == {n: sum(n in f for f in fleets) for n in set().union(*fleets)}
    name, count = out["fleets"][0]
    assert get(client, fleet=name)["matched"] == count > 0
    assert get(client, fleet="No such fleet")["matched"] == 0
    names = ("FENGYUN 1C DEB", "COSMOS 2251 DEB", "IRIDIUM 33 DEB")
    assert get(client, wreck="1")["matched"] == sum(any(p["ev"][x]["object_name"] in names for x in ("a", "b")) for p in want)


def test_closest_even_with_the_uncertainty_added_puts_the_not_measured_last(client):
    want = passes(DAYS)
    out = get(client, sort="sure", dir="1", n="100,100,100")
    for g in ("sat-sat", "sat-deb", "deb-deb"):
        mine = sorted((p for p in want if p["g"] == g), key=lambda p: (p["e"] is None, 0 if p["e"] is None else p["dm"] + p["e"], p["dm"], p["t"]))
        assert [r["event"]["event_id"] for r in out["groups"][g]["rows"]] == [p["ev"]["event_id"] for p in mine[:100]]
