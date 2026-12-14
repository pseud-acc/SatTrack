"""Writes expected_sgp4.csv: for each SupGP row in this folder whose object is in gp_elements_2026-12-13.csv, the
distance in km between the SupGP set at its own epoch and Space-Track's GP set propagated to that epoch, both with the
sgp4 library (Vallado's SGP4, as the app uses). The tests compare the precedence model's SQL against these numbers;
they come from independent code, never from the model (CLAUDE.md, Tests).

Run with any Python that has sgp4 (e.g. the app's environment), from anywhere:
    python make_expected_sgp4.py
"""
import csv
import math
from datetime import datetime, timezone
from pathlib import Path

from sgp4 import omm
from sgp4.api import Satrec, jday

HERE = Path(__file__).resolve().parent
FILES = ["starlink", "oneweb", "kuiper", "planet", "iridium", "gps"]
GP_TO_OMM = {"OBJECT_NAME": "object_name", "EPOCH": "epoch", "MEAN_MOTION": "mean_motion",
             "ECCENTRICITY": "eccentricity", "INCLINATION": "inclination", "RA_OF_ASC_NODE": "ra_of_asc_node",
             "ARG_OF_PERICENTER": "arg_of_pericenter", "MEAN_ANOMALY": "mean_anomaly",
             "EPHEMERIS_TYPE": "ephemeris_type", "CLASSIFICATION_TYPE": "classification_type",
             "NORAD_CAT_ID": "satcat_id", "ELEMENT_SET_NO": "element_set_no", "REV_AT_EPOCH": "rev_at_epoch",
             "BSTAR": "bstar", "MEAN_MOTION_DOT": "mean_motion_dot", "MEAN_MOTION_DDOT": "mean_motion_ddot"}


def satrec(fields: dict) -> Satrec:
    s = Satrec()
    omm.initialize(s, fields)
    return s


def position(sat: Satrec, t: datetime):
    jd, fr = jday(t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond / 1e6)
    err, r, _ = sat.sgp4(jd, fr)
    assert err == 0, err
    return r


def when(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def main():
    gp = {r["satcat_id"]: r for r in csv.DictReader(open(HERE / "gp_elements_2026-12-13.csv", encoding="utf-8"))}
    out = []
    for file in FILES:
        for s in csv.DictReader(open(HERE / f"{file}.csv", encoding="utf-8")):
            g = gp.get(s["NORAD_CAT_ID"])
            if g is None:
                continue
            t = when(s["EPOCH"])
            d = math.dist(position(satrec(s), t), position(satrec({"OBJECT_ID": "", **{k: g[v] for k, v in GP_TO_OMM.items()}}), t))
            out.append({"file": file, "satcat_id": s["NORAD_CAT_ID"], "supgp_epoch": s["EPOCH"],
                        "gp_epoch": g["epoch"], "position_difference_km": f"{d:.3f}"})
    with open(HERE / "expected_sgp4.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, list(out[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print(f"{len(out)} rows")


if __name__ == "__main__":
    main()
