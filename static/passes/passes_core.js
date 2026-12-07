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

// The nearest listed place within `withinKm`, or null. `places` are GeoNames records ({name, latitude, longitude}).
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

// `sat`: satellite.js's functions {propagate, gstime, eciToEcf, ecfToLookAngles, sunPos, shadowFraction}.
export function engine(sat) {
  const julian = (ms) => ms / 86400000 + 2440587.5;
  const observer = (lat, lon) => ({ latitude: lat * RAD, longitude: lon * RAD, height: 0 });
  const sunAu = (ms) => sat.sunPos(julian(ms)).rsun;

  // Where the satellite is in the observer's sky, or null when the element set can't be propagated to that time
  function look(rec, obs, ms) {
    let pv = null;
    const date = new Date(ms);
    try { pv = sat.propagate(rec, date); } catch (e) { pv = null; }
    const p = pv && pv.position;
    if (!p || !Number.isFinite(p.x) || !Number.isFinite(p.y) || !Number.isFinite(p.z)) return null;
    const a = sat.ecfToLookAngles(obs, sat.eciToEcf(p, sat.gstime(date)));
    return { az: norm360(a.azimuth * DEG), el: a.elevation * DEG, range: a.rangeSat, eci: p };
  }
  const angle = (rec, obs, ms) => { const l = look(rec, obs, ms); return l ? l.el : -90; };

  function sunAngle(obs, ms) {
    const r = sunAu(ms);
    const ecf = sat.eciToEcf({ x: r.x * AU_KM, y: r.y * AU_KM, z: r.z * AU_KM }, sat.gstime(new Date(ms)));
    return sat.ecfToLookAngles(obs, ecf).elevation * DEG;
  }
  // Where the Sun is in the observer's sky (Look now's "near where the Sun set")
  function sunLook(obs, ms) {
    const r = sunAu(ms);
    const a = sat.ecfToLookAngles(obs, sat.eciToEcf({ x: r.x * AU_KM, y: r.y * AU_KM, z: r.z * AU_KM }, sat.gstime(new Date(ms))));
    return { az: norm360(a.azimuth * DEG), el: a.elevation * DEG };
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
  function describe(rec, obs, rise, set) {
    const visibleAt = (ms) => { const l = look(rec, obs, ms); return !!l && sunlit(l.eci, ms) && dark(obs, ms); };
    const litAt = (ms) => { const l = look(rec, obs, ms); return !!l && sunlit(l.eci, ms); };
    const tPeak = peakTime(rec, obs, rise, set);
    const n = Math.max(8, Math.min(900, Math.ceil((set - rise) / 1000)));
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
    const m = Math.max(12, Math.min(120, Math.ceil((set - rise) / 10000)));
    for (let k = 0; k <= m; k++) {
      const ms = rise + (set - rise) * k / m, l = look(rec, obs, ms);
      if (l) pass.track.push([Math.round(ms), Math.round(l.az * 10) / 10, Math.round(l.el * 10) / 10,
                              sunlit(l.eci, ms) ? 1 : 0, visibleAt(ms) ? 1 : 0]);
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

  return { observer, look, angle, sunAngle, sunLook, sunlit, dark, findPasses, describe, tonight, track };
}

// Objects flying together (a space station's modules and the craft docked to it carry the same orbit) pass at the same
// moment along the same path. Of each such set only the one catalogued first (the lowest SATCAT number) is kept,
// with the others' names in `together`. `passes` each carry {satcat_id, name}; result is in time order.
export function mergeFlyingTogether(passes) {
  const when = (p) => (p.vis ? p.vis.start.t : p.rise.t), high = (p) => (p.vis ? p.vis.peak : p.peak);
  const sorted = passes.slice().sort((a, b) => when(a) - when(b) || a.satcat_id - b.satcat_id);
  const out = [];
  for (const p of sorted) {
    const same = out.find((q) => Math.abs(when(q) - when(p)) < 45000 && Math.abs(high(q).el - high(p).el) < 1.5
                                  && Math.abs(wrap180(high(q).az - high(p).az)) < 6);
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

// One calendar event (RFC 5545) for a pass, with a reminder 10 minutes before. The text names the place only if the
// visitor's place has a name; coordinates are never written.
export function icsFor(pass, sat, placeName, nowMs) {
  const m = moments(pass);
  const esc = (s) => String(s).replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");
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
  const mins = Math.max(1, Math.round(pass.seconds / 60));
  const what = pass.visible
    ? `Look ${word16(m.first.az)} to ${word16(m.last.az)}. Highest ${Math.round(m.high.el)}° above the horizon in the `
      + `${word16(m.high.az)}. Visible for about ${mins} min${m.last.why === "shadow" ? ", then it fades into Earth's shadow" : ""}.`
    : `Passes from ${word16(m.first.az)} to ${word16(m.last.az)}, highest ${Math.round(m.high.el)}° above the horizon. `
      + `Not visible to the eye (${{ daylight: "the sky is too bright", shadow: "the satellite is in Earth's shadow", brief: "in view for under half a minute" }[pass.reason]}).`;
  const lines = [
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SatTrack//Pass predictor//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
    "BEGIN:VEVENT",
    `UID:sattrack-pass-${sat.satcat_id}-${utcStamp(m.first.t)}@sattrackapp.com`,
    `DTSTAMP:${utcStamp(nowMs)}`, `DTSTART:${utcStamp(m.first.t)}`, `DTEND:${utcStamp(Math.max(m.last.t, m.first.t + 60000))}`,
    `SUMMARY:${esc(`${sat.name} passes over${placeName ? ` ${placeName}` : ""}`)}`,
    `DESCRIPTION:${esc(`${what}\nTimes can shift by a few minutes as the orbit changes: check SatTrack on the day. `
                       + `${SOURCE_LINE}`)}`,
    "URL:https://www.sattrackapp.com/passes?sat=" + sat.satcat_id,
    "BEGIN:VALARM", "ACTION:DISPLAY", `DESCRIPTION:${esc(`${sat.name} passes over in 10 minutes`)}`, "TRIGGER:-PT10M",
    "END:VALARM", "END:VEVENT", "END:VCALENDAR"];
  return lines.map(fold).join("\r\n") + "\r\n";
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
