"""An independent pass predictor for the browser tests of the Passes page (roadmap 7.1, D-081): the sgp4 library for
the orbit, and geometry written out here. Nothing is imported from the app or shared with static/passes/.

- Orbit: sgp4's Satrec from the record's OMM fields (as tests/e2e/test_viewer.py python_positions does).
- Earth rotation: Greenwich mean sidereal time, IAU 1982 (Vallado, Fundamentals of Astrodynamics, eq. 3-47).
- Observer: WGS84 ellipsoid (a = 6378.137 km, 1/f = 298.257223563), height 0; angle above the horizon and bearing
  from the east-north-up components of the line of sight.
- Sun: Meeus, Astronomical Algorithms ch. 25 (the lower-accuracy series, as NOAA's solar calculator uses): a
  different formula from the almanac one in satellite.js. Direction only (the Sun taken as infinitely far).
- Shadow: a cylinder of the Earth's equatorial radius behind the Earth (the brief's "cylindrical shadow is fine").
- A pass: the time above `min_angle`. Visible: lit, with the Sun more than 6 degrees below the horizon, for at least
  30 seconds without a break.
"""
import math
from datetime import datetime, timezone

import numpy as np
from sgp4 import omm
from sgp4.api import Satrec

A_KM, F = 6378.137, 1 / 298.257223563
OMM_FIELDS = ("object_name", "object_id", "epoch", "mean_motion", "eccentricity", "inclination", "ra_of_asc_node",
              "arg_of_pericenter", "mean_anomaly", "ephemeris_type", "classification_type", "element_set_no",
              "rev_at_epoch", "bstar", "mean_motion_dot", "mean_motion_ddot")


def satrec(record):
    fields = {k.upper(): str(record[k]) for k in OMM_FIELDS}
    fields["NORAD_CAT_ID"] = str(record["satcat_id"])
    sat = Satrec()
    omm.initialize(sat, fields)
    return sat


def julian(ms):
    return np.asarray(ms, dtype=float) / 86400000.0 + 2440587.5


def gmst(jd):
    t = (jd - 2451545.0) / 36525.0
    seconds = 67310.54841 + (876600 * 3600 + 8640184.812866) * t + 0.093104 * t ** 2 - 6.2e-6 * t ** 3
    return np.radians((seconds % 86400.0) / 240.0)


def sun_direction(jd):
    """Unit vector to the Sun in the equatorial frame of date."""
    t = (jd - 2451545.0) / 36525.0
    l0 = 280.46646 + 36000.76983 * t + 0.0003032 * t ** 2
    m = np.radians(357.52911 + 35999.05029 * t - 0.0001537 * t ** 2)
    c = ((1.914602 - 0.004817 * t - 0.000014 * t ** 2) * np.sin(m) + (0.019993 - 0.000101 * t) * np.sin(2 * m)
         + 0.000289 * np.sin(3 * m))
    omega = np.radians(125.04 - 1934.136 * t)
    lam = np.radians(l0 + c - 0.00569 - 0.00478 * np.sin(omega))
    eps0 = 23 + (26 + (21.448 - 46.815 * t - 0.00059 * t ** 2 + 0.001813 * t ** 3) / 60) / 60
    eps = np.radians(eps0 + 0.00256 * np.cos(omega))
    return np.stack([np.cos(lam), np.cos(eps) * np.sin(lam), np.sin(eps) * np.sin(lam)], axis=-1)


def to_earth_fixed(vec, jd):
    g = gmst(jd)
    c, s = np.cos(g), np.sin(g)
    return np.stack([vec[..., 0] * c + vec[..., 1] * s, -vec[..., 0] * s + vec[..., 1] * c, vec[..., 2]], axis=-1)


class Observer:
    def __init__(self, lat, lon):
        phi, lam = math.radians(lat), math.radians(lon)
        e2 = F * (2 - F)
        n = A_KM / math.sqrt(1 - e2 * math.sin(phi) ** 2)
        self.position = np.array([n * math.cos(phi) * math.cos(lam), n * math.cos(phi) * math.sin(lam),
                                  n * (1 - e2) * math.sin(phi)])
        self.east = np.array([-math.sin(lam), math.cos(lam), 0.0])
        self.north = np.array([-math.sin(phi) * math.cos(lam), -math.sin(phi) * math.sin(lam), math.cos(phi)])
        self.up = np.array([math.cos(phi) * math.cos(lam), math.cos(phi) * math.sin(lam), math.sin(phi)])

    def angles(self, earth_fixed, relative=True):
        """(angle above the horizon, bearing) in degrees of an Earth-fixed point (or direction, relative=False)."""
        d = earth_fixed - self.position if relative else earth_fixed
        e, n, u = d @ self.east, d @ self.north, d @ self.up
        return np.degrees(np.arctan2(u, np.hypot(e, n))), np.degrees(np.arctan2(e, n)) % 360.0


def state(sat, obs, ms):
    """For times `ms` (array): angle, bearing, lit (bool), dark (bool). An object sgp4 can't propagate is at -90."""
    ms = np.atleast_1d(np.asarray(ms, dtype=float))
    jd = julian(ms)
    whole = np.floor(jd)
    err, pos, _ = sat.sgp4_array(whole, jd - whole)
    angle, bearing = obs.angles(to_earth_fixed(pos, jd))
    angle = np.where(err == 0, angle, -90.0)
    sun = sun_direction(jd)
    along = np.einsum("ij,ij->i", pos, sun)
    off_axis = np.linalg.norm(pos - along[:, None] * sun, axis=1)
    lit = ~((along < 0) & (off_axis < A_KM))
    sun_angle, _ = obs.angles(to_earth_fixed(sun, jd), relative=False)
    return angle, bearing, lit, sun_angle < -6.0


def at(record, lat, lon, ms):
    """Where the satellite is at one time: angle above the horizon, bearing, distance in km, lit, dark."""
    sat, obs = satrec(record), Observer(lat, lon)
    angle, bearing, lit, dark = state(sat, obs, ms)
    jd = julian(np.atleast_1d(float(ms)))
    whole = np.floor(jd)
    _, pos, _ = sat.sgp4_array(whole, jd - whole)
    distance = float(np.linalg.norm(to_earth_fixed(pos, jd)[0] - obs.position))
    return {"angle": float(angle[0]), "bearing": float(bearing[0]), "range": distance, "lit": bool(lit[0]),
            "dark": bool(dark[0])}


def magnitude(record, lat, lon, ms, standard):
    """Estimated brightness at one time from a standard magnitude (D-084: a diffuse sphere, Hostetler & Cowardin
    2019): standard + 5 log10(range / 1000 km) - 2.5 log10(sin b + (pi - b) cos b), b the phase angle at the
    satellite between the Sun (here infinitely far, Meeus's direction) and the observer, at most 175 degrees."""
    sat, obs = satrec(record), Observer(lat, lon)
    jd = julian(np.atleast_1d(float(ms)))
    whole = np.floor(jd)
    _, pos, _ = sat.sgp4_array(whole, jd - whole)
    where = to_earth_fixed(pos, jd)[0]
    to_obs = obs.position - where
    to_sun = to_earth_fixed(sun_direction(jd), jd)[0]
    b = min(math.acos(float(to_obs @ to_sun) / float(np.linalg.norm(to_obs)) / float(np.linalg.norm(to_sun))),
            math.radians(175))
    return standard + 5 * math.log10(float(np.linalg.norm(to_obs)) / 1000) - 2.5 * math.log10(math.sin(b) + (math.pi - b) * math.cos(b))


def moving_away(record, lat, lon, ms):
    """How fast the satellite is moving away from the place, km/s (negative: coming closer): the change in distance
    over a second centred on the time, both ends on the turning Earth. The Doppler shift the radio page allows for."""
    return at(record, lat, lon, ms + 500)["range"] - at(record, lat, lon, ms - 500)["range"]


def _edge(test, a, b, tol=50.0):
    """The time in (a, b] where `test` first holds (fails at a, holds at b), to tol ms."""
    while b - a > tol:
        m = (a + b) / 2
        if test(m):
            b = m
        else:
            a = m
    return b


def passes(record, lat, lon, from_ms, to_ms, min_angle, step_ms=5000):
    """Every pass above min_angle ending after from_ms and starting before to_ms:
    [{rise, peak, set: {t, angle, bearing}, visible, start, end (the visible stretch, ms), shadow_at}]."""
    sat, obs = satrec(record), Observer(lat, lon)
    grid = np.arange(from_ms - 3600000, to_ms + 3600000 + step_ms, step_ms, dtype=float)
    angle = state(sat, obs, grid)[0]
    up = angle > min_angle
    above = lambda ms: bool(state(sat, obs, ms)[0][0] > min_angle)
    point = lambda ms: dict(zip(("angle", "bearing"), (float(v[0]) for v in state(sat, obs, ms)[:2])), t=float(ms))
    out = []
    rises = np.flatnonzero(~up[:-1] & up[1:])
    for i in rises:
        later = np.flatnonzero(~up[i + 1:])
        if not len(later):
            continue
        j = i + 1 + later[0]
        rise = _edge(above, grid[i], grid[i + 1])
        down = _edge(lambda ms: not above(ms), grid[j - 1], grid[j])
        if not (down > from_ms and rise < to_ms):
            continue
        fine = np.arange(rise, down, 250.0)
        a, _, lit, dark = state(sat, obs, fine)
        k = int(np.argmax(a))
        seconds = np.arange(rise, down, 1000.0)
        _, _, lit1, dark1 = state(sat, obs, seconds)
        vis = lit1 & dark1
        best, start = None, None
        for n, v in enumerate(list(vis) + [False]):
            if v and start is None:
                start = n
            if not v and start is not None:
                if best is None or n - start > best[1] - best[0]:
                    best = (start, n)
                start = None
        visible = best is not None and (best[1] - best[0]) >= 30
        shadow = np.flatnonzero(lit1[:-1] & ~lit1[1:])
        out.append({"rise": point(rise), "peak": point(fine[k]), "set": point(down), "visible": visible,
                    "start": float(seconds[best[0]]) if visible else None,
                    "end": float(seconds[best[1] - 1]) + 1000.0 if visible else None,
                    "run_seconds": int(best[1] - best[0]) if best else 0,
                    "shadow_at": float(seconds[shadow[0] + 1]) if len(shadow) else None})
    return out


def ms_of(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp() * 1000.0
