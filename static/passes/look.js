// SatTrack Look now (roadmap 7.1, D-083): the view for the moment of a pass, outdoors, on a phone. Loaded by
// static/passes/passes.js when the page's config names it; it adds a "Look now" button to each pass and a screen.
//
// The owner's "B+ compass" (7 Dec 2026): a circle whose top half is the sky ahead and bottom half the ground, the
// horizon across the middle; the window spans 90 degrees of bearing either side of straight ahead; an outer ring
// with ticks and N, E, S, W that turns with the heading; a fixed teal marker at the top for straight ahead; a gold
// mark on the ring always at the satellite's bearing. The path is gold, the part already travelled dimmed, the part
// after it enters the Earth's shadow grey and dashed. The satellite is a teardrop, round head first, its point trailing.
//
// Sensors (all need a secure context: https, or localhost when developing):
// - Where the browser has DeviceOrientationEvent.requestPermission() (iPhones, and newer Chrome), it is called from
//   the tap on "Look now" itself; if the call fails (no tap behind it), a "Turn on the compass" button asks again.
//   A plain "denied" is final and the view carries on without a compass.
//   An iPhone then gives webkitCompassHeading and its accuracy.
// - Android: the deviceorientationabsolute event; the heading is worked out from its angles for a phone held up or
//   held flat (headingFrom()).
// - Both give a magnetic heading; NOAA's World Magnetic Model (wmm.js) turns it into a true one.
// - How far up the phone points comes from the same event's tilt angles (gravity), which don't depend on the compass.
// - No compass: north is at the top and the visitor taps the way they face.
// The screen is kept awake while the view is open (Screen Wake Lock) and the phone buzzes at the start of the pass
// where the browser allows it. Nothing here sends anything: the heading stays in the page like the place.
//
// Replay (owner, 7 Dec 2026) is the same view on a clock of its own: "▶ Replay" on a pass plays it from rise to set
// (real time, x10 or x60, a slider to move through it). It follows the satellite as you would with the phone in Look
// now (owner, 8 Dec 2026: "In the look now you centre with the compass - but in the replay you're fixed"): the way
// you face eases towards the satellite's bearing, so it stays near the top and the ring turns. "Use my compass"
// (where a compass can work) turns the picture with the phone instead, exactly as Look now does. No buzz; the screen
// is kept awake only while the compass is on.
//
// The drawing is written as SVG text from numbers only (bearings, angles); no string from the data goes into it.

const RAD = Math.PI / 180;
const C = 150, R = 112, RO = 140;                 // the drawing: centre, window radius, ring radius
const TEARDROP = "M15 0 L2.6 -5.9 A6.4 6.4 0 1 0 2.6 5.9 Z";
const FACING = [["N", 0], ["E", 90], ["S", 180], ["W", 270]];
export const POOR_ACCURACY = 20;                  // degrees: worse than this asks for a figure of 8

let api = null, core = null, wmm = null;
const L = window.sattrackLook = {
  pass: null, track: null, next: null, sun: null,
  heading: null, accuracy: null, pitch: null, source: null,   // source: "ios", "android" or null
  facing: null, needsTap: false, denied: false, declination: 0, model: null,
  night: false, lock: null, timer: null, phase: null, buzzed: false, nodes: null, listening: false, lastEvent: 0,
  // Replay (D-083 amendments): the same view on a clock of its own. {t, speed, playing, H, last, compass}: t is the
  // replay's time (ms), speed how many seconds pass per real second, H the way it faces while following the satellite,
  // compass whether the phone's compass turns it instead.
  replay: null,
};
const SPEEDS = [[1, "Real time"], [10, "×10"], [60, "×60"]];
const hms = (ms) => { const d = new Date(ms), z = (v) => String(v).padStart(2, "0"); return `${z(d.getHours())}:${z(d.getMinutes())}:${z(d.getSeconds())}`; };

// ---- sensors -------------------------------------------------------------------------------------------------------

// From the three device angles (degrees, as the DeviceOrientation spec defines them: Z, then X', then Y''): the
// compass bearing the phone points along and how far above the horizon. Held up like a camera, "along" is out of its
// back; held flat like a compass (the back pointing more than 45 degrees down), it is out of its top edge and there
// is no "how far up".
export function headingFrom(alpha, beta, gamma) {
  const a = alpha * RAD, b = beta * RAD, g = gamma * RAD;
  const cA = Math.cos(a), sA = Math.sin(a), cB = Math.cos(b), sB = Math.sin(b), cG = Math.cos(g), sG = Math.sin(g);
  // east, north and up components of the phone's back (minus its z axis) and of its top edge (its y axis)
  const back = [-(cG * sA * sB + cA * sG), -(sA * sG - cA * cG * sB), -cB * cG];
  const top = [-cB * sA, cA * cB, sB];
  if (back[2] < -Math.SQRT1_2) return { heading: core.norm360(Math.atan2(top[0], top[1]) / RAD), pitch: null };
  return { heading: core.norm360(Math.atan2(back[0], back[1]) / RAD), pitch: Math.asin(Math.max(-1, Math.min(1, back[2]))) / RAD };
}

function smooth(previous, next) {   // a quarter of the way to each new reading, the short way round
  return previous === null ? next : core.norm360(previous + core.wrap180(next - previous) * 0.25);
}

function onOrientation(e) {
  let magnetic = null, pitch = null;
  if (typeof e.webkitCompassHeading === "number" && !Number.isNaN(e.webkitCompassHeading)) {   // iPhone
    L.source = "ios";
    magnetic = e.webkitCompassHeading;
    L.accuracy = typeof e.webkitCompassAccuracy === "number" ? e.webkitCompassAccuracy : null;
    if (typeof e.beta === "number" && typeof e.gamma === "number") pitch = headingFrom(0, e.beta, e.gamma).pitch;
  } else if (e.absolute && typeof e.alpha === "number" && e.alpha !== null && typeof e.beta === "number") {   // Android
    L.source = "android";
    const h = headingFrom(e.alpha, e.beta, e.gamma || 0);
    magnetic = h.heading; pitch = h.pitch; L.accuracy = null;
  } else return;
  L.lastEvent = Date.now();
  L.heading = smooth(L.heading, core.norm360(magnetic + L.declination));
  L.pitch = pitch === null ? null : (L.pitch === null ? pitch : L.pitch + (pitch - L.pitch) * 0.25);
}

function listen() {
  if (L.listening) return;
  L.listening = true;
  window.addEventListener("deviceorientationabsolute", onOrientation);
  window.addEventListener("deviceorientation", onOrientation);
}
function unlisten() {
  window.removeEventListener("deviceorientationabsolute", onOrientation);
  window.removeEventListener("deviceorientation", onOrientation);
  L.listening = false; L.heading = null; L.pitch = null; L.accuracy = null; L.source = null;
}

function startSensors() {
  L.needsTap = false; L.denied = false;
  if (!window.isSecureContext || typeof window.DeviceOrientationEvent === "undefined") return;
  if (typeof window.DeviceOrientationEvent.requestPermission === "function") { askPermission(); return; }
  listen();
}
// Must run inside a tap (the tap on "Look now", or on "Turn on the compass"): browsers refuse it otherwise
function askPermission() {
  let asked;
  try { asked = window.DeviceOrientationEvent.requestPermission(); } catch (e) { asked = Promise.reject(e); }
  Promise.resolve(asked)
    .then((answer) => {
      // "denied" is the browser's settled answer: asking again changes nothing, so no button is offered for it
      L.needsTap = false; L.denied = answer !== "granted";
      if (answer === "granted") listen();
      draw(true);
    })
    .catch(() => { L.needsTap = true; draw(true); });
}

function wake() {
  if (!navigator.wakeLock || L.lock || document.visibilityState !== "visible") return;
  navigator.wakeLock.request("screen").then((lock) => {
    if (!L.pass) { lock.release(); return; }
    L.lock = lock;
    lock.addEventListener("release", () => { if (L.lock === lock) L.lock = null; });
  }).catch(() => { /* the browser said no (battery saver): the view works without it */ });
}
function onVisible() { if (L.pass) wake(); }

// ---- where the satellite is ----------------------------------------------------------------------------------------

// The pass's path each second (from the worker): bearing, angle, distance and whether it is lit and the sky dark
function at(ms) {
  const t = L.track;
  if (!t || ms < t.from || ms > t.to) return null;
  const x = (ms - t.from) / t.step, i = Math.min(t.az.length - 2, Math.floor(x)), f = x - i;
  const az = core.norm360(t.az[i] + core.wrap180(t.az[i + 1] - t.az[i]) * f);
  return { az, el: t.el[i] + (t.el[i + 1] - t.el[i]) * f, range: t.range[i] + (t.range[i + 1] - t.range[i]) * f,
           lit: !!t.lit[Math.round(x)], seen: !!t.seen[Math.round(x)] };
}

const mmss = (ms) => { const s = Math.max(0, Math.round(ms / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
const fists = (deg) => { const n = Math.max(1, Math.round(deg / 10)); return `${n} fist${n > 1 ? "s" : ""}`; };

// What to say and draw at `now`. One fist at arm's length covers about 10 degrees.
export function state(now) {
  const p = L.pass, m = core.moments(p), rp = L.replay;
  const compass = L.heading !== null && (!rp || rp.compass), follow = !!rp && !compass;
  const H = follow ? rp.H : compass ? L.heading : (L.facing === null ? 0 : L.facing), knows = follow || compass || L.facing !== null;
  const cur = at(now);
  let phase;
  if (now < m.first.t) phase = "before";
  else if (now > p.set.t || !cur) phase = now > m.last.t ? "after" : "before";
  else phase = cur.seen || (!p.visible && cur.lit) ? "during" : (cur.lit ? "bright" : "shadow");
  if (phase === "bright" && now > m.last.t) phase = "after";
  const target = phase === "before" ? { az: m.first.az, el: m.first.el } : cur;
  const nextText = L.next ? `Next visible pass: ${api.dayLabel(core.moments(L.next).first.t, now).toLowerCase()} ${api.hm(core.moments(L.next).first.t)}, look ${core.dir16(core.moments(L.next).first.az)}.` : "";
  let cue, cue2, hint;
  if (phase === "before") {
    const wait = m.first.t - now;
    cue = `${m.first.why === "rise" ? "Rises" : "Appears"} in ${wait >= 3600000 ? api.until(wait).slice(3) : mmss(wait)}`;
    cue2 = `Get ready: face ${core.word16(m.first.az)}, look ${m.first.el < 25 ? "low" : fists(m.first.el) + " up"}`;
    hint = sunHint(m.first.az);
  } else if (phase === "during") {
    const turn = core.wrap180(target.az - H);
    if (follow) cue = Math.abs(turn) > 20 ? `Turn ${turn < 0 ? "left" : "right"} ${Math.round(Math.abs(turn) / 5) * 5}°`
      : target.el < 5 ? "On the horizon" : `Look up ${fists(target.el)}`;
    else if (knows && Math.abs(turn) > 20) cue = `Turn ${turn < 0 ? "left" : "right"} ${Math.round(Math.abs(turn) / 5) * 5}°`;
    else if (knows && L.pitch !== null && compass) {
      const up = target.el - L.pitch;
      cue = Math.abs(up) <= 10 ? "You're pointing at it" : `Look ${up > 0 ? "up" : "down"} ${fists(Math.abs(up))}`;
    } else if (knows) cue = `Look up ${fists(target.el)}`;
    else cue = `Look ${core.dir16(target.az)}, ${fists(target.el)} up`;
    const left = m.last.t - now;
    cue2 = follow ? `Facing ${core.word16(H)} · it's ${fists(target.el)} up in the ${core.word16(target.az)}`
      : `Moving towards the ${core.word16(m.last.az)} · ${m.last.why === "set" ? "sets" : "fades"} in ${mmss(left)}`;
    hint = p.visible ? "A steady bright star, moving smoothly. Blinking lights are a plane."
                     : "Not visible to the eye on this pass: the numbers below still follow it.";
  } else if (phase === "shadow") {
    cue = p.visible ? "Gone into Earth's shadow" : "In Earth's shadow";
    cue2 = "It's still up there, just no longer lit by the Sun";
    hint = nextText;
  } else if (phase === "bright") {
    cue = "The sky is too bright"; cue2 = "It's up there, but can't be seen against the sky"; hint = nextText;
  } else { cue = "Pass over"; cue2 = nextText || "No other visible pass is listed"; hint = ""; }
  if (rp && phase === "after") { cue2 = "End of the replay: press Play to watch it again"; hint = nextText; }
  let status;
  if (follow) status = `Facing ${core.word16(rp.H)}, following the satellite`;
  else if (compass) {
    status = L.accuracy !== null && (L.accuracy < 0 || L.accuracy > POOR_ACCURACY) ? "Compass unsure: wave your phone in a figure of 8"
      : `Compass${L.accuracy !== null ? ` ±${Math.round(L.accuracy)}°` : " on"}`;
  } else status = L.facing === null ? "No compass: north at the top, tap the way you face" : `No compass: you said you face ${FACING.find((f) => f[1] === L.facing)[0]}`;
  const nums = (cur && phase !== "after" ? `Bearing ${Math.round(cur.az)}° · Angle ${Math.round(cur.el)}° · ${Math.round(cur.range).toLocaleString("en-GB")} km away`
    : `${m.first.why === "rise" ? "Rises" : "Appears"} at bearing ${Math.round(m.first.az)}° · highest ${Math.round(m.high.el)}° · ${api.lasts(p.seconds)}`) + ` · ${status}`;
  return { now, H, compass, knows, phase, cur, target, cue, cue2, hint, nums, status,
           poor: compass && L.accuracy !== null && (L.accuracy < 0 || L.accuracy > POOR_ACCURACY) };
}

// Before the pass: when it starts near where the Sun went down (or will come up), the glow is a landmark
function sunHint(az) {
  const sun = L.sun;
  if (!sun || sun.el > -1 || sun.el < -18 || Math.abs(core.wrap180(az - sun.az)) > 40) {
    return "Find a spot with a clear view that way. Give your eyes a minute to get used to the dark.";
  }
  const evening = new Date(L.track.from).getHours() >= 12;
  return `The ${core.word16(az)} is near where the Sun ${evening ? "set" : "will rise"}: the brighter part of the sky.`;
}

// ---- drawing -------------------------------------------------------------------------------------------------------

const n1 = (v) => v.toFixed(1);
// The window's projection (owner, 8 Dec 2026: "C is best - works well from a visual perspective", after "most of the
// path is cut out because the view is circular"): azimuthal equidistant about the point on the horizon straight
// ahead. For a direction in the sky, th is its angle from that point and psi the direction it lies in, measured
// from "to the right" towards "up"; it is drawn th / THETA_MAX * R from the centre. Out to THETA_MAX = 130 degrees:
// the half of the sky ahead, plus 40 degrees behind you in a faded band. The horizon is the straight line across the
// middle, straight up is a point THETA 90 above the centre, and a pass faced from its highest point fits whole.
export const THETA_MAX = 130;
export function fisheye(az, el, H) {
  const v = [Math.cos(el * RAD) * Math.sin(az * RAD), Math.cos(el * RAD) * Math.cos(az * RAD), Math.sin(el * RAD)];
  const f = [Math.sin(H * RAD), Math.cos(H * RAD), 0], rt = [Math.cos(H * RAD), -Math.sin(H * RAD), 0];
  const th = Math.acos(Math.max(-1, Math.min(1, v[0] * f[0] + v[1] * f[1]))) / RAD;
  if (th > THETA_MAX) return null;
  const psi = Math.atan2(v[2], v[0] * rt[0] + v[1] * rt[1]), r = th / THETA_MAX * R;
  return [C + r * Math.cos(psi), C - r * Math.sin(psi)];
}
function compassSvg(s) {
  const M = (q) => fisheye(q.az, q.el, s.H);
  const rTh = (th) => th / THETA_MAX * R;
  let g = `<defs><clipPath id="p-look-win"><circle cx="${C}" cy="${C}" r="${R}"/></clipPath></defs>`
    + `<circle cx="${C}" cy="${C}" r="${RO}" class="k-ring"/>`;
  for (let a = 0; a < 360; a += 10) {   // the ring's ticks turn with the heading
    const th = (a - s.H) * RAD, big = a % 90 === 0, r1 = RO - 2, r2 = RO - (big ? 12 : a % 30 === 0 ? 9 : 5);
    g += `<line x1="${n1(C + r1 * Math.sin(th))}" y1="${n1(C - r1 * Math.cos(th))}" x2="${n1(C + r2 * Math.sin(th))}" y2="${n1(C - r2 * Math.cos(th))}" class="${big ? "k-tick is-big" : "k-tick"}"/>`;
  }
  for (const [l, a] of FACING) {
    const th = (a - s.H) * RAD, r = RO - 20;
    g += `<text x="${n1(C + r * Math.sin(th))}" y="${n1(C - r * Math.cos(th) + 4)}" text-anchor="middle" class="${l === "N" ? "k-nesw is-north" : "k-nesw"}">${l}</text>`;
  }
  // the window: sky above, ground below
  g += `<g clip-path="url(#p-look-win)"><rect x="${C - R}" y="${C - R}" width="${2 * R}" height="${R}" class="k-sky"/><rect x="${C - R}" y="${C}" width="${2 * R}" height="${R}" class="k-ground"/>`;
  // behind you: the band beyond 90 degrees from straight ahead, faded, its edge dashed
  g += `<path d="M${C - R} ${C} a${R} ${R} 0 1 0 ${2 * R} 0 a${R} ${R} 0 1 0 ${-2 * R} 0 M${C - rTh(90)} ${C} a${rTh(90)} ${rTh(90)} 0 1 1 ${2 * rTh(90)} 0 a${rTh(90)} ${rTh(90)} 0 1 1 ${-2 * rTh(90)} 0" class="k-behind" fill-rule="evenodd"/>`;
  g += `<circle cx="${C}" cy="${C}" r="${n1(rTh(90))}" class="k-grid k-edge"/><text x="${C}" y="${n1(C + R - 8)}" text-anchor="middle" class="k-note">behind you</text>`;
  // the 30 and 60 degree guides, as the projection draws them (curves), with "fists" on them straight ahead
  for (const e of [30, 60]) {
    const pts = [];
    for (let d = -180; d <= 180; d += 3) { const q = fisheye(s.H + d, e, s.H); if (q) pts.push(`${n1(q[0])},${n1(q[1])}`); }
    g += `<polyline points="${pts.join(" ")}" class="k-grid"/>`;
    const q = fisheye(s.H, e, s.H);
    g += `<text x="${n1(q[0] + 4)}" y="${n1(q[1] - 3)}" class="k-note">${e / 10} fists</text>`;
  }
  const z = fisheye(s.H, 90, s.H);
  g += `<circle cx="${n1(z[0])}" cy="${n1(z[1])}" r="2.5" class="k-zenith"/><text x="${n1(z[0])}" y="${n1(z[1] - 6)}" text-anchor="middle" class="k-note">overhead</text>`;
  g += `<line x1="${C - R}" y1="${C}" x2="${C + R}" y2="${C}" class="k-horizon"/><text x="${C}" y="${C + 16}" text-anchor="middle" class="k-note">horizon</text>`;
  // the path: runs of points inside the window, gold while it can be seen, grey and dashed once in shadow
  const t = L.track, step = Math.max(1, Math.round(t.az.length / 90)), now = s.now;
  let run = [], runs = [];
  for (let i = 0; i < t.az.length; i += step) {
    const q = M({ az: t.az[i], el: t.el[i] }), prev = run.length ? run[run.length - 1].q : null;
    if (q && prev && Math.hypot(q[0] - prev[0], q[1] - prev[1]) > 60) { runs.push(run); run = []; }   // across the back
    if (q) run.push({ q, lit: !!t.lit[i], ms: t.from + i * t.step }); else if (run.length) { runs.push(run); run = []; }
  }
  if (run.length) runs.push(run);
  const line = (pts, cls) => (pts.length > 1 ? `<polyline points="${pts.map((x) => `${n1(x.q[0])},${n1(x.q[1])}`).join(" ")}" class="${cls}"/>` : "");
  for (const r of runs) {
    const dark = r.findIndex((x) => !x.lit && x.ms > t.from);
    g += line(dark < 0 ? r : r.slice(0, dark + 1), "k-path") + (dark >= 0 ? line(r.slice(Math.max(0, dark - 1)), "k-path is-shadow") : "");
    g += line(r.filter((x) => x.ms <= now), "k-path is-past");
  }
  if (s.phase === "before") {
    const q = M(s.target);
    if (q) g += `<circle cx="${n1(q[0])}" cy="${n1(q[1])}" r="5" class="k-start"/>`
      + `<text x="${n1(q[0] + 9)}" y="${n1(q[1] - 9)}" class="k-start-label" id="p-look-appears">appears here</text>`;
  }
  if (s.cur && s.phase !== "after") {
    const q = M(s.cur), ahead = at(Math.min(t.to, now + 4000)), q2 = ahead ? M(ahead) : null;
    if (q) {
      // one shape for the whole pass, grey while it can't be seen and gold once it can, glowing only then (owner,
      // 8 Dec 2026: a grey ball turning into a teardrop read as two different things)
      const lit = s.phase === "during", cls = lit ? "k-sat" : "k-sat is-dark";
      if (lit) g += `<circle cx="${n1(q[0])}" cy="${n1(q[1])}" r="14.8" class="k-glow"/>`;
      if (q2 && (q2[0] !== q[0] || q2[1] !== q[1])) {
        // the round head leads and the point trails behind, like a comet's tail (owner, 7 Dec 2026: point-first read
        // as going the wrong way)
        const ang = Math.atan2(q2[1] - q[1], q2[0] - q[0]) / RAD + 180;
        g += `<g transform="translate(${n1(q[0])} ${n1(q[1])}) rotate(${n1(ang)}) scale(1.35)"><path d="${TEARDROP}" class="${cls}" id="p-look-sat"/></g>`;
      } else g += `<circle cx="${n1(q[0])}" cy="${n1(q[1])}" r="7.4" class="${cls}" id="p-look-sat"/>`;
    }
  }
  if (s.compass && L.pitch !== null && L.pitch > -5) { const q = fisheye(s.H, Math.min(90, L.pitch), s.H); g += `<circle cx="${n1(q[0])}" cy="${n1(q[1])}" r="9" class="k-aim"/>`; }   // where the phone points
  g += `</g><circle cx="${C}" cy="${C}" r="${R}" class="k-rim"/>`;
  if (s.target && s.phase !== "after") {   // the gold mark on the ring: the satellite's bearing, even behind you
    const th = (s.target.az - s.H) * RAD, r = RO - 6;
    g += `<circle cx="${n1(C + r * Math.sin(th))}" cy="${n1(C - r * Math.cos(th))}" r="6" class="${s.phase === "during" || s.phase === "before" ? "k-mark" : "k-mark is-dark"}" id="p-look-mark"/>`;
  }
  g += `<path d="M${C} ${C - RO - 1} l-7 -10 h14z" class="${s.knows ? "k-ahead" : "k-ahead is-off"}"/>`;
  return g;
}

function draw(force) {
  const N = L.nodes;
  if (!N || !N.root.isConnected || !L.track) return;
  const rp = L.replay;
  const s = state(rp ? rp.t : Date.now());
  if (rp) replayControls();
  if (s.phase !== L.phase) {
    if (!rp && L.phase === "before" && (s.phase === "during" || s.phase === "shadow") && !L.buzzed && navigator.vibrate) { L.buzzed = true; try { navigator.vibrate([200, 100, 200]); } catch (e) { /* not allowed */ } }
    L.phase = s.phase; force = true;
    N.root.setAttribute("data-phase", s.phase);
  }
  N.cue.textContent = s.cue; N.cue2.textContent = s.cue2; N.hint.textContent = s.hint; N.nums.textContent = s.nums;
  N.svg.innerHTML = compassSvg(s);
  N.svg.setAttribute("aria-label", `${s.cue}. ${s.cue2}.`);
  const key = `${s.compass}|${L.facing}|${L.needsTap}|${L.denied}|${s.poor}|${rp ? rp.compass : ""}`;
  if (force || key !== N.key) { N.key = key; sensorRow(s); }
}

// ---- replay --------------------------------------------------------------------------------------------------------

// The replay runs from the rise to a second past the set, so its last moment shows "Pass over"
const replayEnd = () => L.track.to + 1000;
// Where a follower faces at time t: the satellite while it is up; before it, where it appears; after, where it went
function followBearing(t) {
  const m = core.moments(L.pass), cur = at(t);
  return cur && t >= m.first.t ? cur.az : t < m.first.t ? m.first.az : m.last.az;
}
// Following eases the way you face towards the satellite, about an eighth of the way each tenth of a second of real
// time (the owner's chosen mock-up: 0.12 a frame at ten frames a second), whatever the frame rate
export const FOLLOW_TIME = 0.1 / -Math.log(1 - 0.12);   // seconds: the easing's time constant
function ease(H, target, seconds) {
  return core.norm360(H + core.wrap180(target - H) * (1 - Math.exp(-seconds / FOLLOW_TIME)));
}
// A jump of the clock (the slider, Play again) faces the satellite at once rather than sweeping round
function snap() { const rp = L.replay; if (rp && L.track) rp.H = followBearing(rp.t); }
// The replay's own clock, moved on by the screen's 10-a-second timer
function advance() {
  const rp = L.replay, now = performance.now();
  if (rp && rp.playing && L.track && !rp.dragging) {
    rp.t = Math.min(replayEnd(), rp.t + (now - rp.last) * rp.speed);
    if (rp.t >= replayEnd()) rp.playing = false;
  }
  if (rp && L.track) rp.H = ease(rp.H, followBearing(rp.t), Math.max(0, (now - rp.last) / 1000));
  if (rp) rp.last = now;
}
function play() {
  const rp = L.replay;
  if (!rp || !L.track) return;
  if (!rp.playing && rp.t >= replayEnd()) { rp.t = L.track.from; snap(); }   // at the end: from the start again
  rp.playing = !rp.playing; rp.last = performance.now();
  draw(true);
}
function setSpeed(v) {
  L.replay.speed = v;
  for (const [k] of SPEEDS) {
    const b = document.getElementById(`p-replay-x${k}`);
    if (b) { b.classList.toggle("is-on", k === v); b.setAttribute("aria-pressed", String(k === v)); }
  }
}
function replayControls() {
  const N = L.nodes, rp = L.replay, t = L.track;
  if (!N.clock) return;
  N.clock.textContent = hms(rp.t);
  N.play.textContent = rp.playing ? "❚❚ Pause" : (rp.t >= replayEnd() ? "↺ Play again" : "▶ Play");
  N.play.setAttribute("aria-pressed", String(rp.playing));
  N.slider.min = String(t.from); N.slider.max = String(replayEnd());
  if (!rp.dragging) N.slider.value = String(Math.round(rp.t));
  N.slider.setAttribute("aria-valuetext", hms(rp.t));
}
function replayRow() {
  const { h, button } = api, N = L.nodes, rp = L.replay;
  N.clock = h("div", { class: "p-replay-clock", id: "p-replay-clock", "aria-live": "off" }, "--:--:--");
  N.play = button("p-replay-play", "▶ Play", play, { class: "p-btn is-primary p-replay-play" });
  N.slider = h("input", { type: "range", id: "p-replay-slider", class: "p-replay-slider", step: "1000", "aria-label": "Time in the pass",
                          oninput: (e) => { rp.t = Number(e.target.value); rp.dragging = true; snap(); draw(true); },
                          onchange: () => { rp.dragging = false; rp.last = performance.now(); } });
  // "Use my compass" only where a compass can work: a secure page and a browser with orientation events
  const canCompass = window.isSecureContext && typeof window.DeviceOrientationEvent !== "undefined";
  return h("div", { class: "p-replay", id: "p-replay" },
           h("div", { class: "p-replay-row" }, N.play, N.clock),
           canCompass ? button("p-replay-compass", "Use my compass", () => useCompass(!rp.compass),
                               { class: "p-chip p-replay-compass" + (rp.compass ? " is-on" : ""), "aria-pressed": String(!!rp.compass),
                                 title: "Turn the picture with your phone, as Look now does" }) : null,
           N.slider,
           h("div", { class: "p-chips p-replay-speeds", role: "group", "aria-label": "Replay speed" },
             SPEEDS.map(([v, text]) => button(`p-replay-x${v}`, text, () => setSpeed(v),
                                              { class: "p-chip" + (rp.speed === v ? " is-on" : ""), "aria-pressed": String(rp.speed === v) }))));
}

// Replay's "Use my compass": on, the phone's compass turns the picture exactly as in Look now (asking for it from
// this tap where the browser needs that) and the screen stays awake; off, the replay follows the satellite again
function useCompass(on) {
  const rp = L.replay;
  if (!rp) return;
  rp.compass = on;
  const b = document.getElementById("p-replay-compass");
  if (b) { b.classList.toggle("is-on", on); b.setAttribute("aria-pressed", String(on)); }
  if (on) { startSensors(); wake(); document.addEventListener("visibilitychange", onVisible); }
  else {
    unlisten(); L.needsTap = false; L.denied = false;
    document.removeEventListener("visibilitychange", onVisible);
    if (L.lock) { L.lock.release().catch(() => {}); L.lock = null; }
    snap();
  }
  draw(true);
}

// Under the drawing, never on it: the compass's state and what the visitor can do about it
function sensorRow(s) {
  const { h, button } = api, N = L.nodes;
  const kids = [];
  const rp = L.replay;
  if (rp) {   // a replay: only what the compass needs while it is on
    if (rp.compass) {
      if (s.poor) kids.push(h("p", { class: "p-look-warn", id: "p-look-warn", role: "status" }, "Wave your phone in a figure of 8 to steady the compass."));
      if (L.needsTap) kids.push(button("p-look-ask", "Turn on the compass", askPermission, { class: "p-btn is-primary" }));
      if (L.denied) kids.push(h("p", { class: "p-small", id: "p-look-nocompass" }, "The compass is switched off for this site, so the replay follows the satellite."));
    }
    N.sensor.replaceChildren(...kids);
    return;
  }
  if (s.poor) kids.push(h("p", { class: "p-look-warn", id: "p-look-warn", role: "status" }, "Wave your phone in a figure of 8 to steady the compass."));
  if (L.needsTap) kids.push(button("p-look-ask", "Turn on the compass", askPermission, { class: "p-btn is-primary" }));
  if (!s.compass) {
    const why = !window.isSecureContext ? "The compass needs a secure (https) page. "
      : L.denied ? "The compass is switched off for this site. " : L.needsTap ? "" : "No compass found on this device. ";
    kids.push(h("p", { class: "p-small", id: "p-look-nocompass" }, `${why}North is at the top. Tap the way you're facing:`),
              h("div", { class: "p-chips", role: "group", "aria-label": "The way you're facing" },
                FACING.map(([l, a]) => button(`p-look-face-${l}`, l, () => { L.facing = L.facing === a ? null : a; draw(true); },
                                              { class: "p-chip p-look-face" + (L.facing === a ? " is-on" : ""), "aria-pressed": String(L.facing === a),
                                                "aria-label": { N: "north", E: "east", S: "south", W: "west" }[l] }))));
  }
  N.sensor.replaceChildren(...kids);
}

// ---- the screen ----------------------------------------------------------------------------------------------------

function setNight(on) {
  L.night = on;
  document.body.classList.toggle("st-night", on);
  const b = document.getElementById("p-look-night");
  if (b) { b.setAttribute("aria-pressed", String(on)); b.classList.toggle("is-on", on); }
}

function close() {
  L.pass = null; L.track = null; L.nodes = null; L.phase = null; L.replay = null;
  if (L.timer) { clearInterval(L.timer); L.timer = null; }
  unlisten();
  document.removeEventListener("visibilitychange", onVisible);
  if (L.lock) { L.lock.release().catch(() => {}); L.lock = null; }
  setNight(false);
  api.S.screen = "main";
  api.render();
}

function open(p, mode) {
  const S = api.S, list = (S.sat ? S.result : S.tonight).passes;
  L.pass = p; L.track = null; L.phase = null; L.buzzed = false; L.facing = null; L.heading = null; L.pitch = null;
  // a replay starts facing where the pass begins (its first visible point), following from there
  L.replay = mode === "replay" ? { t: p.rise.t, speed: 10, playing: true, H: core.moments(p).first.az, last: performance.now(), dragging: false, compass: false } : null;
  L.next = list.find((q) => q.visible && q.vis.start.t > core.moments(p).last.t && q !== p) || null;
  L.declination = L.model ? wmm.declination(L.model, S.place.lat, S.place.lon, 0, wmm.decimalYear(Date.now())) : 0;
  S.screen = "look";
  S.worker.postMessage({ type: "track", id: "look", satcatId: p.satcat_id, lat: S.place.lat, lon: S.place.lon,
                         fromMs: p.rise.t, toMs: p.set.t, stepMs: 1000 });
  if (!L.replay) {   // a replay needs no compass and doesn't keep the screen on
    startSensors();
    wake();
    document.addEventListener("visibilitychange", onVisible);
  }
  api.render();
  L.timer = setInterval(() => { if (!L.nodes || !L.nodes.root.isConnected) { if (L.pass) close(); return; } advance(); draw(false); }, 100);
}

function screen() {
  const { h, s, button } = api, p = L.pass;
  const N = L.nodes = { key: null };
  N.cue = h("div", { class: "p-look-cue", id: "p-look-cue" }, "Working out the path…");
  N.cue2 = h("div", { class: "p-look-cue2", id: "p-look-cue2" });
  N.svg = s("svg", { viewBox: "0 -12 300 312", class: "p-look-compass", id: "p-look-compass", role: "img" });
  N.hint = h("div", { class: "p-look-hint", id: "p-look-hint" });
  N.nums = h("div", { class: "p-look-nums", id: "p-look-nums" });
  N.sensor = h("div", { class: "p-look-sensor", id: "p-look-sensor" });
  N.root = h("div", { class: "p-look", id: "p-look", "data-screen": "look" },
             h("div", { class: "p-look-top" },
               button("p-look-back", "← Passes", close, { class: "p-linkbtn" }),
               h("b", { class: "p-look-name", id: "p-look-name" }, p.name),
               button("p-look-night", "Night", () => setNight(!L.night), { class: "p-chip", "aria-pressed": "false", title: "Red light keeps your eyes used to the dark" })),
             N.cue, N.cue2, N.svg, L.replay ? replayRow() : null, N.hint, N.nums, N.sensor,
             h("p", { class: "p-small" }, L.replay
               ? "A replay of the pass, turning to keep the satellite ahead as you would with your phone. The ring shows the compass directions; the gold mark on it is the satellite's bearing. Drag the slider to move through the pass, or use your compass to turn it yourself."
               : "Hold the phone up in front of you and turn until the gold mark is at the top. Magnets, phone cases with magnets and cars upset a compass."),
             // without NOAA's model (not published yet, D-082) the compass's own north is used: say so
             !L.replay && !L.model ? h("p", { class: "p-small", id: "p-look-nomodel" }, "True north isn't available right now, so the compass uses magnetic north (a few degrees off in most places).") : null);

  return N.root;
}

export async function install(internals, config) {
  api = internals; core = internals.core;
  wmm = await import(config.wmmModule);
  if (config.wmm) {
    fetch(config.wmm, { credentials: "same-origin" }).then((r) => (r.ok ? r.json() : null)).then((doc) => { L.model = doc ? wmm.modelFrom(doc) : null; }).catch(() => { L.model = null; });
  }
  api.screens.look = screen;
  api.closers.look = close;   // the phone's Back button closes Look now / Replay like "← Passes"
  // visible passes only (owner, 7 Dec 2026): there is nothing to look at on the others
  api.passActions.push((p, where) => p.visible && api.button(`p-replay-${where}-${p.satcat_id}-${p.rise.t}`, "▶ Replay", () => open(p, "replay"), { class: "p-btn", title: "Watch the pass play out, sped up" }));
  api.passActions.push((p, where) => p.visible && api.button(`p-look-${where}-${p.satcat_id}-${p.rise.t}`, "Look now", () => open(p), { class: "p-btn is-primary" }));
  api.onWorker((msg) => {
    if (msg.type !== "track" || msg.id !== "look" || !L.pass) return;
    L.track = msg.track; L.sun = msg.sun;
    draw(true);
  });
  api.render();
}

export const internals = { L, state, headingFrom, open, close, draw, fisheye, useCompass };
