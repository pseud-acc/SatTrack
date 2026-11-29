"""Time-bar spike (roadmap 3.15 / 3.5): how far SGP4 positions drift with time away from the element epoch, and how
much straight-line interpolation between worker samples costs at long steps. Throwaway measurement tooling, not part
of the app. Reads two published objects.json(.gz) exports from different days; calls no service.

    python docs/time-bar-spike/accuracy.py drift OLDER/objects.json.gz NEWER/objects.json.gz
    python docs/time-bar-spike/accuracy.py interp ANY/objects.json.gz

drift: for every object whose element set changed between the two exports, the older set is propagated to the newer
set's epoch and compared with the newer set at its own epoch (where an element set is at its best), and the newer set
is propagated back to the older epoch the same way. The distance is the prediction error over that span, to within
the element sets' own fit error (about a kilometre in low orbit). Objects that manoeuvred in between show as large
errors; medians and 90th percentiles are reported so they don't dominate.

interp: the largest distance between the true Earth-fixed position and the straight line between two samples a step
apart (D-015's interpolation), per step length.
"""
import gzip
import json
import math
import statistics
import sys
from datetime import datetime, timedelta, timezone

from sgp4 import omm
from sgp4.api import Satrec, jday
from sgp4.propagation import gstime

OMM = ("object_name", "object_id", "epoch", "mean_motion", "eccentricity", "inclination", "ra_of_asc_node",
       "arg_of_pericenter", "mean_anomaly", "ephemeris_type", "classification_type", "element_set_no", "rev_at_epoch",
       "bstar", "mean_motion_dot", "mean_motion_ddot")
BINS = [(0, 0.5, "under 30 min"), (0.5, 2, "0.5-2 h"), (2, 4, "2-4 h"), (4, 9, "4-9 h"), (9, 18, "9-18 h"),
        (18, 30, "18-30 h (about 1 day)"), (30, 60, "30-60 h (about 2 days)"), (60, 120, "2.5-5 days"),
        (120, 240, "5-10 days"), (240, 1e9, "over 10 days")]


def load(path):
    raw = open(path, "rb").read()
    return json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)


def satrec(r):
    fields = {k.upper(): str(r[k]) for k in OMM}
    fields["NORAD_CAT_ID"] = str(r["satcat_id"])
    s = Satrec()
    omm.initialize(s, fields)
    return s


def when(iso):
    return datetime.fromisoformat(iso[:26]).replace(tzinfo=timezone.utc)


def teme(s, t):
    jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6)
    e, p, _ = s.sgp4(jd, fr)
    return None if e else p


def ecef(s, t):
    p = teme(s, t)
    if p is None:
        return None
    jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6)
    g = gstime(jd + fr)
    c, sn = math.cos(g), math.sin(g)
    return (p[0] * c + p[1] * sn, -p[0] * sn + p[1] * c, p[2])


def pct(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, int(q * len(values)))]


def table(rows, title):
    print(f"\n{title}\n| Span | Objects | Median km | 90th pct km | 99th pct km |\n|---|---|---|---|---|")
    for lo, hi, label in BINS:
        v = [d for h, d in rows if lo <= h < hi]
        if len(v) >= 20:
            print(f"| {label} | {len(v):,} | {statistics.median(v):.2f} | {pct(v, 0.9):.1f} | {pct(v, 0.99):.0f} |")


def drift(old_path, new_path):
    old, new = load(old_path), load(new_path)
    print(f"older export {old['generated_at']} ({old['count']:,}), newer {new['generated_at']} ({new['count']:,})")
    by_id = {r["satcat_id"]: r for r in old["records"]}
    ages = sorted((when(new["generated_at"]) - when(r["epoch"])).total_seconds() / 3600 for r in new["records"])
    print("element-set age at the newer export's generation time, hours: "
          f"median {statistics.median(ages):.1f}, 90th pct {pct(ages, 0.9):.1f}, 99th pct {pct(ages, 0.99):.0f}")
    for name, test in (("all objects", lambda r: True), ("LEO", lambda r: r["orbit_class"] == "LEO"),
                       ("LEO payloads, Active", lambda r: r["orbit_class"] == "LEO" and r["object_type"] == "PAYLOAD"
                        and r["operational_status"] == "Active"),
                       ("not LEO", lambda r: r["orbit_class"] != "LEO")):
        fwd, back = [], []
        for r in new["records"]:
            o = by_id.get(r["satcat_id"])
            if not o or o["epoch"] == r["epoch"] or not test(r):
                continue
            try:
                s_old, s_new = satrec(o), satrec(r)
            except Exception:   # noqa: BLE001
                continue
            t_old, t_new = when(o["epoch"]), when(r["epoch"])
            hours = (t_new - t_old).total_seconds() / 3600
            if hours <= 0:
                continue
            a, b = teme(s_old, t_new), teme(s_new, t_new)
            if a and b:
                fwd.append((hours, math.dist(a, b)))
            a, b = teme(s_new, t_old), teme(s_old, t_old)
            if a and b:
                back.append((hours, math.dist(a, b)))
        table(fwd, f"{name}: older set run FORWARD to the newer epoch ({len(fwd):,} pairs)")
        table(back, f"{name}: newer set run BACK to the older epoch ({len(back):,} pairs)")


def interp(path):
    doc = load(path)
    t0 = when(doc["generated_at"])
    print("\n| Step s | Objects | Median km | 99th pct km | Max km |\n|---|---|---|---|---|")
    recs = doc["records"][::7]
    sats = []
    for r in recs:
        try:
            sats.append(satrec(r))
        except Exception:   # noqa: BLE001
            pass
    for step in (1, 10, 30, 60, 120, 300):
        worst = []
        for s in sats:
            a, b = ecef(s, t0), ecef(s, t0 + timedelta(seconds=step))
            if not a or not b:
                continue
            m = 0.0
            for f in (0.25, 0.5, 0.75):
                p = ecef(s, t0 + timedelta(seconds=step * f))
                if p:
                    m = max(m, math.dist(p, tuple(a[k] + (b[k] - a[k]) * f for k in range(3))))
            worst.append(m)
        print(f"| {step} | {len(worst):,} | {statistics.median(worst):.3f} | {pct(worst, 0.99):.2f} | {max(worst):.1f} |")


if __name__ == "__main__":
    {"drift": drift, "interp": interp}[sys.argv[1]](*sys.argv[2:])
