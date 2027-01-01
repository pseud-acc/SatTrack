// SatTrack pass predictor: the calculations (roadmap 7.1, D-081). No DOM and no clock in here: every function takes
// its time and place as arguments, so the worker (passes_worker.js), the page (passes.js) and the browser tests
// (tests/e2e/test_passes.py, which checks the results against Python's sgp4 and its own geometry) share one copy.
//
// The rules, as the owner set them (7 Dec 2026) and as the FAQ states them:
// - A pass is the time a satellite spends above the visitor's minimum angle above the horizon (10, 20 or 40 degrees).
// - It is VISIBLE while three things hold together: it is above that angle, the Sun is at least 6 degrees below the
//   visitor's horizon (DARK_SUN_ANGLE: the end of civil twilight), and the satellite is in sunlight, not in the
//   Earth's shadow (satellite.js shadowFraction: less than half of the Sun's disc hidden by the Earth). A stretch
//   shorter than MIN_VISIBLE_SECONDS doesn't count: nobody finds a satellite in a few seconds.
// - The star rating uses the highest angle and the visible time only (stars(), below). Brightness comes in a later
//   PR with its own data source.
//
// Positions: SGP4 through satellite.js (the same library and element sets as the tracker), the Sun from satellite.js
// sunPos (Vallado's low-precision almanac formula, 0.01 degrees). Angles are degrees, times are milliseconds since
// 1970 (UTC), distances km.

const DEG = 180 / Math.PI, RAD = Math.PI / 180, AU_KM = 149597870.7;
export const DARK_SUN_ANGLE = -6;
export const MIN_VISIBLE_SECONDS = 30;
export const MIN_ANGLES = [10, 20, 40];
export const DIRS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
export const WORDS = ["north", "north-north-east", "north-east", "east-north-east", "east", "east-south-east",
                      "south-east", "south-south-east", "south", "south-south-west", "south-west", "west-south-west",
                      "west", "west-north-west", "north-west", "north-north-west"];

export const norm360 = (a) => ((a % 360) + 360) % 360;
export const wrap180 = (a) => ((a % 360) + 540) % 360 - 180;
export const dir16 = (az) => DIRS[Math.round(norm360(az) / 22.5) % 16];
export const word16 = (az) => WORDS[Math.round(norm360(az) / 22.5) % 16];
export const round2 = (v) => Math.round(v * 100) / 100;

// A place as SatTrack keeps it: rounded to 0.01 degrees (about 1 km) before it is used or stored. null when the
// numbers aren't a place on the Earth.
export function cleanPlace(lat, lon) {
  lat = Number(lat); lon = Number(lon);
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90) return null;
  lon = wrap180(lon);
  return { lat: round2(lat), lon: round2(lon) };
}

export function formatPlace(lat, lon, digits = 2) {
  return `${Math.abs(lat).toFixed(digits)}° ${lat >= 0 ? "N" : "S"}, ${Math.abs(lon).toFixed(digits)}° ${lon >= 0 ? "E" : "W"}`;
}

// Great-circle distance in km (haversine, mean Earth radius): naming a place "near <town>" only.
export function distanceKm(lat1, lon1, lat2, lon2) {
  const a = Math.sin((lat2 - lat1) * RAD / 2) ** 2
    + Math.cos(lat1 * RAD) * Math.cos(lat2 * RAD) * Math.sin((lon2 - lon1) * RAD / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.min(1, Math.sqrt(a)));
}

// The nearest listed place within `withinKm`, or null. `places` are Natural Earth records ({name, latitude, longitude}).
export function nearestPlace(places, lat, lon, withinKm = 100) {
  let best = null, bestKm = withinKm;
  const span = withinKm / 111;   // degrees of latitude: a cheap first cut
  for (const p of places || []) {
    if (Math.abs(p.latitude - lat) > span) continue;
    const km = distanceKm(lat, lon, p.latitude, p.longitude);
    if (km <= bestKm) { best = p; bestKm = km; }
  }
  return best;
}

// Stars, 1 to 5 (the FAQ gives the same rule): one for any visible pass, one more for each of: highest angle at least
// 20, 40 and 60 degrees; visible for at least 3 minutes.
export function stars(highestAngle, visibleSeconds) {
  return 1 + (highestAngle >= 20) + (highestAngle >= 40) + (highestAngle >= 60) + (visibleSeconds >= 180);
}

// ---- what an orbit allows (the fast path, D-085; also the worker's first cut of a long list) --------------------

const R_POLAR = 6356.752, MU = 398600.4418, EARTH_RATE = 7.2921159e-5 * DEG / 1000;   // km, km^3/s^2, deg/ms
// Geocentric angle (degrees) from the observer out to which a point at radius r is seen above elevation el: the
// widest it can be (the smallest Earth radius under the observer)
export const reach = (r, el) => Math.acos(Math.min(1, R_POLAR * Math.cos(el * RAD) / r)) * DEG - el;

// From the mean elements (revolutions a day, eccentricity, inclination in degrees): the farthest the satellite gets
// from the Earth's centre (km, with 50 km to spare for SGP4's short-period terms), its fastest angular rate round the
// Earth plus the Earth's turning (deg/ms, at perigee, with 10% to spare) and the highest latitude under it. null when
// the elements make no orbit.
export function orbitFactsOf(revsPerDay, e, inclination) {
  if (!(revsPerDay > 0) || !(e >= 0 && e < 1) || !Number.isFinite(inclination)) return null;
  const n = revsPerDay * 2 * Math.PI / 86400000;              // rad/ms
  const a = Math.cbrt(MU / (n * 1000) ** 2);                  // km
  return { apogee: a * (1 + e) + 50, rate: n * DEG * (1 + e) ** 2 / (1 - e * e) ** 1.5 * 1.1 + EARTH_RATE,
           latitude: inclination > 90 ? 180 - inclination : inclination };
}

// false when the orbit never brings the satellite above minAngle from this latitude (a degree to spare)
export function canRise(facts, latDeg, minAngle) {
  return Math.abs(latDeg) <= facts.latitude + reach(facts.apogee, minAngle) + 1;
}

// The Sun's angle below which every point within reach of the observer's sky (above minAngle, at most `apogee` km
// from the Earth's centre) is in the Earth's shadow. The shadow is taken as a cylinder narrower than the Earth (the
// smallest radius, less 30 km and 0.5% of the distance for the penumbra), so this errs towards "maybe lit"; and a
// degree to spare for the observer's vertical and the Sun's position.
export function shadowLimit(apogee, minAngle) {
  const shadow = R_POLAR - 30 - 0.005 * apogee;
  return Math.asin(shadow / apogee) * DEG - reach(apogee, minAngle) - 90 - 1;
}

// `sat`: satellite.js's functions {sgp4, gstime, eciToEcf, geodeticToEcf, sunPos, shadowFraction}.
export function engine(sat) {
  const julian = (ms) => ms / 86400000 + 2440587.5;
  const observer = (lat, lon) => ({ latitude: lat * RAD, longitude: lon * RAD, height: 0 });
  // the Sun's position, remembered for the last instant asked: the shadow test and the sky's darkness ask for the same
  // instant one after the other
  let sunMs = NaN, sunAt = null;
  const sunAu = (ms) => { if (ms !== sunMs) { sunMs = ms; sunAt = sat.sunPos(julian(ms)).rsun; } return sunAt; };

  // The observer's place (ECF, km) and the sines and cosines that turn a vector into the local frame, worked out once
  // per observer
  function frame(obs) {
    if (!obs.frame) {
      const e = sat.geodeticToEcf(obs), la = obs.latitude, lo = obs.longitude;
      obs.frame = { x: e.x, y: e.y, z: e.z, sLa: Math.sin(la), cLa: Math.cos(la), sLo: Math.sin(lo), cLo: Math.cos(lo) };
    }
    return obs.frame;
  }
  // satellite.js's ecfToLookAngles (T.S. Kelso's topocentric method), the same sums with the observer's frame kept:
  // {az, el} in degrees, range in km
  function lookAngles(obs, ecf) {
    const f = frame(obs), rx = ecf.x - f.x, ry = ecf.y - f.y, rz = ecf.z - f.z;
    const topS = f.sLa * f.cLo * rx + f.sLa * f.sLo * ry - f.cLa * rz;
    const topE = -f.sLo * rx + f.cLo * ry;
    const topZ = f.cLa * f.cLo * rx + f.cLa * f.sLo * ry + f.sLa * rz;
    const range = Math.sqrt(topS * topS + topE * topE + topZ * topZ);
    return { az: norm360((Math.atan2(-topE, topS) + Math.PI) * DEG), el: Math.asin(topZ / range) * DEG, range };
  }

  // Where the satellite is in the observer's sky, or null when the element set can't be propagated to that time.
  // SGP4 is called with the minutes since the element set's epoch, as satellite.js propagate() does, from the Julian
  // date worked out once (propagate() would take it apart from a Date first).
  function look(rec, obs, ms) {
    const jd = julian(ms);
    let pv = null;
    try { pv = sat.sgp4(rec, (jd - rec.jdsatepoch) * 1440); } catch (e) { pv = null; }
    const p = pv && pv.position;
    if (!p || !Number.isFinite(p.x) || !Number.isFinite(p.y) || !Number.isFinite(p.z)) return null;
    const ecf = sat.eciToEcf(p, sat.gstime(jd)), a = lookAngles(obs, ecf);
    return { az: a.az, el: a.el, range: a.range, eci: p, ecf };
  }
  const angle = (rec, obs, ms) => { const l = look(rec, obs, ms); return l ? l.el : -90; };

  const sunEcf = (ms) => { const r = sunAu(ms); return sat.eciToEcf({ x: r.x * AU_KM, y: r.y * AU_KM, z: r.z * AU_KM }, sat.gstime(julian(ms))); };
  const sunAngle = (obs, ms) => lookAngles(obs, sunEcf(ms)).el;
  // Where the Sun is in the observer's sky (Look now's "near where the Sun set")
  function sunLook(obs, ms) {
    const a = lookAngles(obs, sunEcf(ms));
    return { az: a.az, el: a.el };
  }
  const sunlit = (eci, ms) => sat.shadowFraction(sunAu(ms), eci) < 0.5;
  const dark = (obs, ms) => sunAngle(obs, ms) < DARK_SUN_ANGLE;

  // The time in (a, b] at which `test` first holds, to within `tol` ms, given it fails at a and holds at b
  function edge(test, a, b, tol = 400) {
    while (b - a > tol) { const m = (a + b) / 2; if (test(m)) b = m; else a = m; }
    return b;
  }
  // The time of the highest angle between a and b (the angle rises then falls there): golden-section search
  function peakTime(rec, obs, a, b, tol = 400) {
    const g = (Math.sqrt(5) - 1) / 2;
    let c = b - g * (b - a), d = a + g * (b - a), fc = angle(rec, obs, c), fd = angle(rec, obs, d);
    while (b - a > tol) {
      if (fc > fd) { b = d; d = c; fd = fc; c = b - g * (b - a); fc = angle(rec, obs, c); }
      else { a = c; c = d; fc = fd; d = a + g * (b - a); fd = angle(rec, obs, d); }
    }
    return (a + b) / 2;
  }
  const point = (rec, obs, ms) => { const l = look(rec, obs, ms); return { t: Math.round(ms), az: l ? l.az : 0, el: l ? l.el : -90, range: l ? l.range : null }; };

  // One pass, from the times it climbs above and drops below the minimum angle: its highest point, the part that is
  // visible (if any) and why that part starts and ends, when it enters the Earth's shadow, its stars and a sampled
  // path for drawing.
  // `withTrack` false leaves the path out (the long lists keep thousands of passes; a pass's path is worked out again
  // when it is opened).
  function describe(rec, obs, rise, set, withTrack = true) {
    const visibleAt = (ms) => { const l = look(rec, obs, ms); return !!l && sunlit(l.eci, ms) && dark(obs, ms); };
    const litAt = (ms) => { const l = look(rec, obs, ms); return !!l && sunlit(l.eci, ms); };
    const tPeak = peakTime(rec, obs, rise, set);
    // samples every 10 s (at most 120): a visible stretch is at least 30 s; where it and the shadow begin and end is
    // then refined to under half a second
    const n = Math.max(8, Math.min(120, Math.ceil((set - rise) / 10000)));
    const at = (i) => rise + (set - rise) * i / n;
    const lit = [], drk = [];
    for (let i = 0; i <= n; i++) { lit.push(litAt(at(i))); drk.push(dark(obs, at(i))); }
    // the longest unbroken visible stretch
    let run = null, start = null;
    for (let i = 0; i <= n + 1; i++) {
      const v = i <= n && lit[i] && drk[i];
      if (v && start === null) start = i;
      if (!v && start !== null) { if (!run || i - 1 - start > run[1] - run[0]) run = [start, i - 1]; start = null; }
    }
    let shadowAt = null;
    for (let i = 1; i <= n && shadowAt === null; i++) {
      if (lit[i - 1] && !lit[i]) shadowAt = Math.round(edge((ms) => !litAt(ms), at(i - 1), at(i)));
    }
    const pass = { rise: point(rec, obs, rise), peak: point(rec, obs, tPeak), set: point(rec, obs, set),
                   visible: !!run, vis: null, reason: null, shadowAt, stars: 0,
                   seconds: Math.round((set - rise) / 1000), track: [] };
    let t0 = null, t1 = null;
    if (run) {
      t0 = run[0] === 0 ? rise : edge(visibleAt, at(run[0] - 1), at(run[0]));
      t1 = run[1] === n ? set : edge((ms) => !visibleAt(ms), at(run[1]), at(run[1] + 1));
    }
    if (run && t1 - t0 >= MIN_VISIBLE_SECONDS * 1000) {
      const [i0, i1] = run;
      const why0 = i0 === 0 ? "rise" : (!lit[i0 - 1] ? "shadow" : "dusk");
      const why1 = i1 === n ? "set" : (!lit[i1 + 1] ? "shadow" : "dawn");
      const tHigh = Math.min(Math.max(tPeak, t0), t1);   // the angle rises then falls, so the highest visible point
      pass.vis = { start: { ...point(rec, obs, t0), why: why0 }, peak: point(rec, obs, tHigh),
                   end: { ...point(rec, obs, t1), why: why1 } };
      pass.seconds = Math.round((t1 - t0) / 1000);
      pass.stars = stars(pass.vis.peak.el, pass.seconds);
    } else {
      pass.visible = false;
      pass.reason = run ? "brief" : (drk.some(Boolean) ? "shadow" : "daylight");
    }
    const m = withTrack ? Math.max(12, Math.min(120, Math.ceil((set - rise) / 10000))) : -1;
    for (let k = 0; k <= m; k++) {
      const ms = rise + (set - rise) * k / m, l = look(rec, obs, ms);
      if (!l) continue;
      const lit = sunlit(l.eci, ms);
      pass.track.push([Math.round(ms), Math.round(l.az * 10) / 10, Math.round(l.el * 10) / 10, lit ? 1 : 0, lit && dark(obs, ms) ? 1 : 0]);
    }
    return pass;
  }

  // Every pass above `minAngle` that ends after fromMs and starts before toMs, earliest first.
  // A coarse scan (20 s for a low orbit, longer for a slower one) finds each rise and set, and each near miss (a
  // peak within the scan step that tops the angle only briefly); each edge is then refined to under half a second.
  // {passes, always}: always is true when the satellite never drops below the angle in the whole span (a
  // geostationary satellite), and passes is then empty.
  function findPasses(rec, obs, fromMs, toMs, minAngle, periodMinutes) {
    const period = periodMinutes > 0 ? periodMinutes : 95;
    const step = Math.round(Math.min(120, Math.max(20, period * 60 / 270))) * 1000;
    const above = (ms) => angle(rec, obs, ms) > minAngle, below = (ms) => !above(ms);
    const begin = fromMs - Math.min(30, period / 4) * 60000;   // a pass already under way has its real start
    const passes = [];
    let start = null, e1 = angle(rec, obs, begin), e2 = null, everBelow = !(e1 > minAngle);
    if (e1 > minAngle) start = begin;
    // past the end of the span only to finish a pass that began inside it
    for (let t = begin + step; t <= toMs + step || (start !== null && everBelow && t <= toMs + period * 60000); t += step) {
      const e = angle(rec, obs, t);
      if (start === null) {
        if (e > minAngle) start = edge(above, t - step, t);
        else if (e2 !== null && e1 >= e2 && e1 >= e && e1 > minAngle - 8) {   // a peak between samples
          const tp = peakTime(rec, obs, t - 2 * step, t);
          if (above(tp)) passes.push([edge(above, t - 2 * step, tp), edge(below, tp, t)]);
        }
      } else if (!(e > minAngle)) {
        passes.push([start, edge(below, t - step, t)]);
        start = null;
      }
      if (!(e > minAngle)) everBelow = true;
      e2 = e1; e1 = e;
    }
    if (start !== null && !everBelow) return { passes: [], always: true };
    return { passes: passes.filter(([rise, set]) => set > fromMs && rise < toMs && set - rise > 1000)
                           .map(([rise, set]) => describe(rec, obs, rise, set)), always: false };
  }

  // "Tonight" for a place: from now until the Sun next comes back above -6 degrees after the coming (or current)
  // dark spell. kind: "night", or "no-dark" when the sky doesn't get dark within 36 hours (a high-latitude summer),
  // or "no-light" when it stays dark. Then the span is the next 24 hours.
  function tonight(obs, nowMs) {
    const step = 300000, isDark = (ms) => dark(obs, ms), isLight = (ms) => !dark(obs, ms);
    let dusk = isDark(nowMs) ? nowMs : null;
    for (let t = nowMs + step; dusk === null && t <= nowMs + 36 * 3600000; t += step) {
      if (isDark(t)) dusk = edge(isDark, t - step, t, 1000);
    }
    if (dusk === null) return { kind: "no-dark", start: nowMs, dusk: null, end: nowMs + 24 * 3600000 };
    for (let t = dusk + step; t <= dusk + 36 * 3600000; t += step) {
      if (isLight(t)) return { kind: "night", start: nowMs, dusk: Math.round(dusk), end: Math.round(edge(isLight, t - step, t, 1000)) };
    }
    return { kind: "no-light", start: nowMs, dusk: Math.round(dusk), end: nowMs + 24 * 3600000 };
  }

  // The path between two times at a fixed step, for Look now: bearing, angle and distance at each step, whether the
  // satellite is lit, and whether it can be seen (lit, with the sky dark)
  function track(rec, obs, fromMs, toMs, stepMs) {
    const n = Math.max(1, Math.min(20000, Math.ceil((toMs - fromMs) / stepMs)));
    const out = { from: fromMs, to: fromMs + n * stepMs, step: stepMs, az: [], el: [], range: [], lit: [], seen: [] };
    for (let i = 0; i <= n; i++) {
      const ms = fromMs + i * stepMs, l = look(rec, obs, ms), lit = !!l && sunlit(l.eci, ms);
      out.az.push(l ? Math.round(l.az * 100) / 100 : 0); out.el.push(l ? Math.round(l.el * 100) / 100 : -90);
      out.range.push(l ? Math.round(l.range * 10) / 10 : 0); out.lit.push(lit ? 1 : 0); out.seen.push(lit && dark(obs, ms) ? 1 : 0);
    }
    return out;
  }

  // ---- the fast path: only visible passes, for searches over many satellites (D-085) ----------------------------------
  //
  // Same answers as findPasses() followed by a filter on `visible`, for less work. Nothing is approximated away:
  // - Times when no pass can be visible are skipped. A pass is visible only while the Sun is at least 6 degrees below
  //   the observer's horizon, and only while the satellite is lit. Deep in the night every point a satellite of this
  //   orbit could reach above the minimum angle is inside the Earth's shadow; a geometric bound (shadowLimit()) says
  //   when, from the Sun's angle alone. sky() tabulates the Sun's angle each minute; windows() keeps the minutes
  //   where both could fail to rule a pass out, with margins.
  // - While the satellite is far from the observer's sky it can't come back faster than its fastest angular rate
  //   (at perigee) plus the Earth's turning: the scan jumps ahead by that much (whole scan steps, so it samples the
  //   same instants findPasses() samples, and every rise and set it refines comes out the same).
  // - A pass with no lit-and-dark moment on a 10-second grid can't hold the 30 visible seconds a visible pass needs:
  //   it isn't described.

  // The Sun's angle for the observer each minute from an hour before fromMs to two hours after toMs
  function sky(obs, fromMs, toMs) {
    const step = 60000, from = fromMs - 3600000, n = Math.ceil((toMs + 7200000 - from) / step);
    const el = new Float32Array(n + 1);
    for (let i = 0; i <= n; i++) el[i] = sunAngle(obs, from + i * step);
    return { from, step, el };
  }

  // The stretches [a, b] (ms) when a visible pass is possible: the sky dark and the Sun above the shadow limit, each
  // widened by a minute and the Sun's angle given half a degree either way (it moves at most a quarter of a degree
  // a minute)
  function windows(tab, limit) {
    const out = [], ok = (v) => v < DARK_SUN_ANGLE + 0.5 && v > limit - 0.5;
    let a = null;
    for (let i = 0; i < tab.el.length; i++) {
      if (ok(tab.el[i]) && a === null) a = i;
      if ((!ok(tab.el[i]) || i === tab.el.length - 1) && a !== null) {
        out.push([tab.from + (a - 1) * tab.step, tab.from + (i + 1) * tab.step]);
        a = null;
      }
    }
    return out;
  }

  // Lit and dark at some instant of [rise, set] on a 10-second grid (a visible stretch of 30 s holds at least two)
  function mayBeVisible(rec, obs, rise, set) {
    for (let t = rise; t <= set; t += 10000) {
      if (!dark(obs, t)) continue;
      const l = look(rec, obs, t);
      if (l && sunlit(l.eci, t)) return true;
    }
    return false;
  }

  // findPasses(...).passes.filter(p => p.visible), with the skips above. `tab`: sky() for the observer and span.
  function findVisiblePasses(rec, obs, fromMs, toMs, minAngle, periodMinutes, tab, withTrack = true) {
    const facts = orbitFactsOf(rec.no * 1440 / (2 * Math.PI), rec.ecco, rec.inclo * DEG);
    if (!facts) return [];
    if (!canRise(facts, obs.latitude * DEG, minAngle)) return [];
    const wins = windows(tab, shadowLimit(facts.apogee, minAngle));
    if (!wins.length) return [];
    const period = periodMinutes > 0 ? periodMinutes : 95;
    const step = Math.round(Math.min(120, Math.max(20, period * 60 / 270))) * 1000;
    const above = (ms) => angle(rec, obs, ms) > minAngle, below = (ms) => !above(ms);
    const begin = fromMs - Math.min(30, period / 4) * 60000;
    const end = toMs + step;                                      // findPasses' last regular sample
    const grid = (ms) => begin + Math.floor((ms - begin) / step) * step;
    const cap = reach(facts.apogee, minAngle - 10) + 0.5;         // nearer than this, scan every step
    const obsEcf = frame(obs);
    const gamma = (l) => {   // geocentric angle between the satellite and the observer, degrees
      const p = l.ecf;
      const dot = p.x * obsEcf.x + p.y * obsEcf.y + p.z * obsEcf.z;
      return Math.acos(Math.max(-1, Math.min(1, dot / Math.hypot(p.x, p.y, p.z) / Math.hypot(obsEcf.x, obsEcf.y, obsEcf.z)))) * DEG;
    };
    const raw = [];
    let start = null, e1, e2, t, w = 0, everBelow = false;
    // pick the scan up at grid time g as findPasses would have it there: the two samples before, and a pass already
    // under way traced back to its rise
    const resync = (g) => {
      t = g;
      e2 = g - 2 * step >= begin ? angle(rec, obs, g - 2 * step) : null;
      e1 = angle(rec, obs, g - step >= begin ? g - step : begin);
      start = null;
      if (e1 > minAngle) {
        let b = Math.max(begin, g - step);
        while (b > begin && angle(rec, obs, b - step) > minAngle) b -= step;
        start = b === begin && angle(rec, obs, begin) > minAngle ? begin : edge(above, b - step, b);
      }
      if (start !== begin) everBelow = true;   // a sample below the angle came before g
    };
    // the first window that ends after the scan's start
    while (w < wins.length && wins[w][1] < begin) w++;
    if (w === wins.length) return [];
    resync(Math.max(begin + step, grid(wins[w][0]) + step));
    for (; t <= end || (start !== null && everBelow && t <= toMs + period * 60000); t += step) {
      const l = look(rec, obs, t), e = l ? l.el : -90;
      if (start === null) {
        if (e > minAngle) start = edge(above, t - step, t);
        else if (e2 !== null && e1 >= e2 && e1 >= e && e1 > minAngle - 8) {
          const tp = peakTime(rec, obs, t - 2 * step, t);
          if (above(tp)) raw.push([edge(above, t - 2 * step, tp), edge(below, tp, t)]);
        }
      } else if (!(e > minAngle)) {
        raw.push([start, edge(below, t - step, t)]);
        start = null;
      }
      if (!(e > minAngle)) everBelow = true;
      e2 = e1; e1 = e;
      if (start !== null) continue;
      // past this window: on to the next one, or done
      while (w < wins.length && wins[w][1] < t) w++;
      if (w === wins.length) break;
      let to = t;
      if (wins[w][0] > t + 3 * step) to = grid(wins[w][0]);
      // far from the observer's sky: it can't be back within reach before (angle - cap) / rate
      if (l && e < minAngle - 10) {
        const g = gamma(l);
        if (g > cap) to = Math.max(to, grid(t + (g - cap) / facts.rate));
      }
      if (to - t >= 4 * step) { resync(to); t -= step; }   // the loop's t += step lands on `to`
    }
    if (start !== null && !everBelow) return [];
    return raw.filter(([rise, set]) => set > fromMs && rise < toMs && set - rise > 1000)
      .filter(([rise, set]) => mayBeVisible(rec, obs, rise, set))
      .map(([rise, set]) => describe(rec, obs, rise, set, withTrack)).filter((p) => p.visible);
  }

  // How bright the satellite looks at `ms` (D-084): its estimated standard magnitude (at 1,000 km, half lit) moved to
  // the real distance and the real phase, for a diffuse sphere (Hostetler & Cowardin 2019):
  //   m = m_std + 5 log10(range / 1000 km) - 2.5 log10(sin b + (pi - b) cos b)
  // where b is the phase angle, at the satellite, between the directions to the Sun and to the observer (at most
  // 175 degrees, where the sum stops meaning much). No atmospheric dimming. Meaningful only while it is lit and the
  // sky is dark, which is when a visible pass's moments are. null when it can't be worked out.
  function apparentMagnitude(rec, obs, ms, stdMag) {
    if (!Number.isFinite(stdMag)) return null;
    const l = look(rec, obs, ms);
    if (!l || !(l.range > 0)) return null;
    const f = frame(obs), sun = sunEcf(ms), s = l.ecf;
    const toSun = [sun.x - s.x, sun.y - s.y, sun.z - s.z], toObs = [f.x - s.x, f.y - s.y, f.z - s.z];
    const cosB = (toSun[0] * toObs[0] + toSun[1] * toObs[1] + toSun[2] * toObs[2]) / Math.hypot(...toSun) / Math.hypot(...toObs);
    const b = Math.min(Math.acos(Math.max(-1, Math.min(1, cosB))), 175 * RAD);
    return stdMag + 5 * Math.log10(l.range / 1000) - 2.5 * Math.log10(Math.sin(b) + (Math.PI - b) * Math.cos(b));
  }

  return { observer, look, angle, sunAngle, sunLook, sunlit, dark, findPasses, describe, tonight, track,
           sky, windows, findVisiblePasses, apparentMagnitude };
}

// ---- which satellites a long search covers (D-085) -----------------------------------------------------------------

// "Worth looking up": every pass of the space stations group (GCAT's size for a station is one module, so its estimate
// is far too faint: D-084) except its small satellites, too faint even on their best pass; and any pass whose estimated brightness at its highest visible point is this bright or
// brighter (smaller is brighter). Owner, 7 Dec 2026: 4.0. The estimate is used to choose and to rank, never shown.
export const WORTH_LOOKING_UP_MAGNITUDE = 4.0;
// The brightest an object with this standard magnitude can look from the ground: no nearer than its perigee height
// (at least 150 km) and the best possible phase. Objects that can't reach the threshold aren't searched.
export function couldBeWorthLookingUp(stdMag, perigeeKm) {
  if (!Number.isFinite(stdMag)) return false;
  return stdMag + 5 * Math.log10(Math.max(150, perigeeKm) / 1000) - 2.5 * Math.log10(Math.PI) <= WORTH_LOOKING_UP_MAGNITUDE;
}

// Objects flying together (a space station's modules and the craft docked to it carry the same orbit) pass at the same
// moment along the same path. Of each such set only the one catalogued first (the lowest SATCAT number) is kept,
// with the others' names in `together`. `passes` each carry {satcat_id, name}; result is in time order.
export function mergeFlyingTogether(passes) {
  const when = (p) => (p.vis ? p.vis.start.t : p.rise.t), high = (p) => (p.vis ? p.vis.peak : p.peak);
  const ends = (p) => (p.vis ? p.vis.end.t : p.set.t);   // and end together: thousands of passes start "now" in a long list
  const sorted = passes.slice().sort((a, b) => when(a) - when(b) || a.satcat_id - b.satcat_id);
  const out = [];
  let lo = 0;   // the passes kept that are long enough before this one to rule out (tens of thousands in a long list)
  for (const p of sorted) {
    while (lo < out.length && when(out[lo]) < when(p) - 90000) lo++;
    let same = null;
    for (let k = lo; k < out.length && !same; k++) {
      const q = out[k];
      if (Math.abs(when(q) - when(p)) < 45000 && Math.abs(ends(q) - ends(p)) < 45000 && Math.abs(high(q).el - high(p).el) < 1.5
          && Math.abs(wrap180(high(q).az - high(p).az)) < 6) same = q;
    }
    if (!same) { out.push({ ...p, together: [] }); continue; }
    if (p.satcat_id < same.satcat_id) {
      const together = [same.name, ...same.together];
      Object.assign(same, p, { together });
    } else same.together.push(p.name);
  }
  return out;
}

// ---- text files the page offers: a calendar reminder and the table as CSV ---------------------------------------

const pad = (n, w = 2) => String(n).padStart(w, "0");
export function utcStamp(ms) {   // 20261207T184210Z
  const d = new Date(ms);
  return `${d.getUTCFullYear()}${pad(d.getUTCMonth() + 1)}${pad(d.getUTCDate())}T${pad(d.getUTCHours())}${pad(d.getUTCMinutes())}${pad(d.getUTCSeconds())}Z`;
}
const isoSeconds = (ms) => new Date(Math.round(ms / 1000) * 1000).toISOString().replace(".000Z", "Z");

export const SOURCE_LINE = "Orbit data: USSPACECOM via Space-Track.org.";
export const CAUTION_LINE = "Public element sets must not be used for conjunction (collision) assessment.";

// The three moments of a pass as the page shows them: the visible part of a visible pass, else the whole pass
export function moments(p) {
  if (p.visible) return { first: p.vis.start, high: p.vis.peak, last: p.vis.end };
  return { first: { ...p.rise, why: "rise" }, high: p.peak, last: { ...p.set, why: "set" } };
}

const esc = (s) => String(s).replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");
// An iCalendar file (RFC 5545) of the events given, each a list of lines
function calendar(events) {
  const fold = (line) => {   // lines of at most 75 octets; continuation lines start with a space
    const out = []; let cur = "", bytes = 0;
    for (const ch of line) {
      const b = new TextEncoder().encode(ch).length;
      if (bytes + b > (out.length ? 74 : 75)) { out.push(cur); cur = ""; bytes = 0; }
      cur += ch; bytes += b;
    }
    out.push(cur);
    return out.join("\r\n ");
  };
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SatTrack//Pass predictor//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
          ...events.flat(), "END:VCALENDAR"].map(fold).join("\r\n") + "\r\n";
}
export const overWords = (placeName) => (!placeName ? "over" : placeName.startsWith("near ") ? placeName : `over ${placeName}`);

// One event for a pass, with a reminder 10 minutes before. The text names the place only if the visitor's place has a
// name; coordinates are never written. radio: {listen, credit}: a pass to listen to, visible or not
function passEvent(pass, sat, placeName, nowMs, radio = null) {
  const m = radio ? { first: pass.rise, high: pass.peak, last: pass.set } : moments(pass);
  const mins = Math.max(1, Math.round(pass.seconds / 60));
  const what = radio
    ? `Listen on ${radio.listen}. Passes from ${word16(m.first.az)} to ${word16(m.last.az)}, highest ${Math.round(m.high.el)}° above the horizon.`
    : pass.visible
    ? `Look ${word16(m.first.az)} to ${word16(m.last.az)}. Highest ${Math.round(m.high.el)}° above the horizon in the `
      + `${word16(m.high.az)}. Visible for about ${mins} min${m.last.why === "shadow" ? ", then it fades into Earth's shadow" : ""}.`
    : `Passes from ${word16(m.first.az)} to ${word16(m.last.az)}, highest ${Math.round(m.high.el)}° above the horizon. `
      + `Not visible to the eye (${{ daylight: "the sky is too bright", shadow: "the satellite is in Earth's shadow", brief: "in view for under half a minute" }[pass.reason]}).`;
  return [
    "BEGIN:VEVENT",
    `UID:sattrack-${radio ? "radio" : "pass"}-${sat.satcat_id}-${utcStamp(m.first.t)}@sattrackapp.com`,
    `DTSTAMP:${utcStamp(nowMs)}`, `DTSTART:${utcStamp(m.first.t)}`, `DTEND:${utcStamp(Math.max(m.last.t, m.first.t + 60000))}`,
    // "passes over Leeds" for a city's own place, "passes near Leeds" for a place named after the nearest town
    `SUMMARY:${esc(`${sat.name} passes ${overWords(placeName)}`)}`,
    `DESCRIPTION:${esc(`${what}\nTimes can shift by a few minutes as the orbit changes: check SatTrack on the day. `
                       + `${SOURCE_LINE}${radio ? ` ${radio.credit}` : ""}`)}`,
    "URL:https://www.sattrackapp.com/passes?sat=" + sat.satcat_id,
    "BEGIN:VALARM", "ACTION:DISPLAY", `DESCRIPTION:${esc(`${sat.name} passes over in 10 minutes`)}`, "TRIGGER:-PT10M",
    "END:VALARM", "END:VEVENT"];
}
export const icsFor = (pass, sat, placeName, nowMs) => calendar([passEvent(pass, sat, placeName, nowMs)]);

// ---- the Alerts page's calendar of passes (D-149) -------------------------------------------------------------------

// The night a moment belongs to, from noon to noon in the browser's own time zone: the date its evening falls on
export function nightOf(ms) {
  const d = new Date(ms);
  return new Date(d.getFullYear(), d.getMonth(), d.getDate() - (d.getHours() < 12 ? 1 : 0)).toDateString();
}
// One pass a night: the brightest that isn't a space station (its estimate is far too faint, D-084) and earns `least` stars
export function brightestEachNight(passes, least = 4) {
  const nights = new Map();
  for (const p of passes) {
    if (!p.visible || p.station || p.stars < least || p.mag === null || p.mag === undefined) continue;
    const k = nightOf(p.vis.start.t), had = nights.get(k);
    if (!had || p.mag < had.mag || (p.mag === had.mag && p.vis.start.t < had.vis.start.t)) nights.set(k, p);
  }
  return [...nights.values()].sort((a, b) => a.vis.start.t - b.vis.start.t);
}
// Every pass given, [{pass, radio}], soonest first, and on the day they run out a whole-day entry to come back for more
export function passesCalendar(items, placeName, nowMs, endMs) {
  const start = ({ pass, radio }) => (radio ? pass.rise.t : moments(pass).first.t);
  const date = (d) => `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}`, end = new Date(endMs);
  const events = items.slice().sort((a, b) => start(a) - start(b)).map(({ pass, radio }) => passEvent(pass, pass, placeName, nowMs, radio));
  return calendar([...events, [
    "BEGIN:VEVENT", `UID:sattrack-passes-end-${date(end)}@sattrackapp.com`, `DTSTAMP:${utcStamp(nowMs)}`, `DTSTART;VALUE=DATE:${date(end)}`,
    `DTEND;VALUE=DATE:${date(new Date(end.getFullYear(), end.getMonth(), end.getDate() + 1))}`, "TRANSP:TRANSPARENT",
    "SUMMARY:Get your next satellite passes", `DESCRIPTION:${esc("The passes in your calendar end today. Add the next ones at https://www.sattrackapp.com/alerts")}`,
    "URL:https://www.sattrackapp.com/alerts", "END:VEVENT"]]);
}

export const CSV_COLUMNS = ["norad_id", "name", "visible", "stars", "start_utc", "start_angle_deg", "start_bearing_deg",
  "start_direction", "start_is", "highest_utc", "highest_angle_deg", "highest_bearing_deg", "highest_direction",
  "end_utc", "end_angle_deg", "end_bearing_deg", "end_direction", "end_is", "seconds", "enters_shadow_utc",
  "not_visible_because"];

// The passes as a CSV file: notes (lines starting with #) with the place, the rules and the sources, then one row a
// pass. A value that a spreadsheet could read as a formula is prefixed with an apostrophe.
export function csvFor(passes, ctx) {
  const cell = (v) => {
    if (v === null || v === undefined) return "";
    let s = String(v);
    if (/^[=+\-@\t\r]/.test(s) && typeof v !== "number") s = "'" + s;
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const why = { rise: "rises", set: "sets", shadow: "earth_shadow", dusk: "sky_gets_dark", dawn: "sky_gets_light" };
  const notes = [
    `SatTrack pass predictions${ctx.satName ? ` for ${ctx.satName} (SATCAT ${ctx.satcatId})` : `: passes of ${ctx.group || "the space stations"}`}`,
    `Seen from ${formatPlace(ctx.lat, ctx.lon)} (rounded to 0.01 degrees, about 1 km)${ctx.placeName ? `, ${ctx.placeName}` : ""}`,
    `${ctx.onlyVisible ? "Visible passes" : "All passes"} that rise higher than ${ctx.minAngle} degrees above the horizon, `
      + `from ${isoSeconds(ctx.fromMs)} to ${isoSeconds(ctx.toMs)}. Times are UTC.`,
    "Visible: above that angle, the Sun at least 6 degrees below the horizon, and the satellite in sunlight.",
    `${SOURCE_LINE} Worked out in the browser with SGP4 (satellite.js)${ctx.epoch ? ` from the element set of ${ctx.epoch}Z` : ""}.`,
    CAUTION_LINE,
    "Lines beginning with # are notes. In pandas: read_csv(path, comment='#')"];
  const rows = passes.map((p) => {
    const m = moments(p), r1 = (x) => Math.round(x * 10) / 10;
    return [p.satcat_id, p.name, p.visible ? 1 : 0, p.visible ? p.stars : "",
            isoSeconds(m.first.t), r1(m.first.el), r1(m.first.az), dir16(m.first.az), why[m.first.why],
            isoSeconds(m.high.t), r1(m.high.el), r1(m.high.az), dir16(m.high.az),
            isoSeconds(m.last.t), r1(m.last.el), r1(m.last.az), dir16(m.last.az), why[m.last.why],
            p.seconds, p.shadowAt ? isoSeconds(p.shadowAt) : "", p.visible ? "" : p.reason].map(cell).join(",");
  });
  return "\ufeff" + notes.map((n) => "# " + n).concat([CSV_COLUMNS.join(",")], rows).join("\r\n") + "\r\n";
}
