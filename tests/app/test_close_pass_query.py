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
    assert out["total_predicted"] == sum(p["pred"] for p in want)
    assert out["total_rescreened"] == sum(p["rs"] for p in want)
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
    assert out["matched_predicted"] == sum(p["pred"] for p in m)
    assert out["matched_rescreened"] == sum(p["rs"] for p in m)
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
