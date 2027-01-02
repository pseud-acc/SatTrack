// Events > Close passes: the picture, the pairs, the filters, the replay and the list (the owner's pick of 28 Dec 2026,
// close-passes round 3 version A). app/core/close_passes.py writes the heading, the three notes above and the text below.
// - The picture has two views, a two-button switch above it. "By height" (first): every pass at its real height, pole to
//   pole, over the curved Earth. "On the globe": the same passes on the tracker's globe, across the page's full width;
//   the globe (Cesium) loads when first asked for. Nothing sits on the picture but the labels it draws.
// - Each pass is two short crossing lines, one along each object's direction of travel, coloured by type (--st-payload,
//   --st-rocket, --st-debris; owner, 16-17 Dec 2026). Past ones are faded.
// - "What is passing what?": the three pairs with one number each; pressing one picks it out in the picture and the list
//   and opens its kinds of pair (working x rocket and so on).
// - Filters: the window (Next 24 hours, Last day, 7 days, 30 days, dates), the find box, and "More filters" (when,
//   closest distance, uncertainty, fleet). Those in use show as chips under the picture. Every filter works on the
//   picture, the pairs' counts and the list alike.
// - The list: three sections, one per pair, each with its kinds of pair. Pressing a row, or a pass in the picture, shows
//   the replay and both objects' details beside the picture; from a row the page moves up to it, with a way back.
// - The replay is true to scale, from both objects' Earth-fixed positions and velocities with gravity (RK4): play and
//   pause, slow motion or full speed, reset, with the time and distance shown.
// - The +- is the typical (68%) error in the closest distance (D-099; for re-screens D-119). Each object's own measured
//   error (error_p50_km, error_p95_km) shows in "More about both".
// - Past passes (owner, 24 Dec 2026: cph3-range=A, cph1-badge=A): up to a week, every day file of the range is read
//   (/data/close_passes/history/<day>.json); over a week the app counts the range and sends the rows listed
//   (app/core/close_pass_query.py). Over 3 days the picture draws the listed passes as crossings and every other match as
//   a dot, so it always shows as many passes as the counts say. Each pass has its status, Predicted or Re-screened; a
//   distance in amber is now farther than 1 km.
// Every data string is written with textContent.

// The Earth's look (imagery dimming, day and night, sky, Sun, city lights, software drawing) is the tracker's, shared
import { EARTH_LOOK, NIGHT_SHADE, nightLevel, SKY_URL, LIGHTS_URL, narrowScreen, SOFTWARE_RESOLUTION_SCALE, softwareRenderer,
         webglRenderer, makeSkyBox, ICE_URL, addSeaIce, addCityLights, addMoon, addRim } from "./globe_look.js";
const RE = 6371, RAD = Math.PI / 180, TAU = Math.PI * 2;
const MU = 398600.4418, OMEGA = 7.292115e-5;
const SPAN = 120;                                  // seconds either side of the closest moment held for the replay
const ROWS0 = matchMedia("(max-width: 700px)").matches ? 5 : 8, ROWS_MORE = 10;                   // rows shown per table section, and how many more per press

const MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
const S0 = window.sattrackClosePasses = { ready: false, error: null, passes: 0, shown: 0, selected: null };

const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") e.className = v; else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) e.append(c.nodeType ? c : document.createTextNode(String(c)));
  return e;
};
const S = (tag, attrs = {}) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const [k, v] of Object.entries(attrs)) { if (k === "text") e.textContent = v; else e.setAttribute(k, v); } return e; };
const token = (name, fallback) => (getComputedStyle(document.documentElement).getPropertyValue(name) || "").trim() || fallback;
const n0 = (v) => Math.round(v).toLocaleString("en-GB");
const pad2 = (v) => String(v).padStart(2, "0");
const passingTxt = (p) => `Passing at ${p.vrel.toFixed(2)} km/s`;   // how fast the two pass each other at the closest moment
const kmTxt = (v) => v < 1 ? `${Math.round(v * 1000 / 10) * 10} m` : `${v < 10 ? v.toFixed(1) : n0(v)} km`;
// the full date and time (owner, 16 Dec 2026: "Table should show full datetime"), e.g. "15 Dec 2026, 14:32:07 UTC"
const fdt = (iso) => { const d = new Date(iso); return `${d.getUTCDate()} ${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}, ${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}:${pad2(d.getUTCSeconds())} UTC`; };
const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const vsub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], vadd = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], vmul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
const vdot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], vlen = (a) => Math.hypot(a[0], a[1], a[2]), vunit = (a) => vmul(a, 1 / (vlen(a) || 1));
const vcross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], lerp = (a, b, u) => a + (b - a) * u;
const ecef = (lat, lon, r) => { const la = lat * RAD, lo = lon * RAD; return [r * Math.cos(la) * Math.cos(lo), r * Math.cos(la) * Math.sin(lo), r * Math.sin(la)]; };

// Which WebGL the browser gives: 2, 1 or 0. The test contexts are given back at once (a page may hold only a few).
function webglLevel() {
  const tryCtx = (kind) => { try { const c = document.createElement("canvas"), g = c.getContext(kind); if (!g) return false; const x = g.getExtension("WEBGL_lose_context"); if (x) x.loseContext(); return true; } catch (e) { return false; } };
  return tryCtx("webgl2") ? 2 : tryCtx("webgl") ? 1 : 0;
}

// Natural Earth II (bundled with Cesium: level 2 is 8 x 4 tiles of 256 px, the southern row first) joined into one
// equirectangular picture, with the sea ice over it, for the close-up's Earth and its small globe. Loaded once per page.
let earthTexP = null;
function earthTexture(base) {
  if (!earthTexP) earthTexP = new Promise((ok, no) => {
    if (!base) { no(new Error("no Cesium address")); return; }
    const cv = document.createElement("canvas"); cv.width = 2048; cv.height = 1024;
    const g = cv.getContext("2d", { willReadFrequently: true }); let left = 33, failed = false;
    const ice = new Image(), part = () => { if (--left) return; if (ice.naturalWidth) g.drawImage(ice, 0, 0, 2048, 1024); ok({ w: 2048, h: 1024, d: g.getImageData(0, 0, 2048, 1024).data }); };
    ice.onload = ice.onerror = part; ice.src = ICE_URL;   // without it, open sea
    for (let x = 0; x < 8; x++) for (let y = 0; y < 4; y++) {
      const im = new Image();
      im.onload = () => { g.drawImage(im, x * 256, (3 - y) * 256); part(); };
      im.onerror = () => { if (!failed) { failed = true; no(new Error(`Earth picture tile ${x}/${y} did not load`)); } };
      im.src = `${base}Assets/Textures/NaturalEarthII/2/${x}/${y}.jpg`;
    }
  });
  return earthTexP;
}
// The picture's colour at a direction from the Earth's centre (Earth-fixed unit vector), bilinear, dimmed as the globe
// is (EARTH_LOOK), into out[o..o+2]
const EARTH_DIM = 0.62;
function earthColour(tex, x, y, z, out, o) {
  const lon = Math.atan2(y, x), lat = Math.asin(Math.max(-1, Math.min(1, z)));
  const fx = (lon + Math.PI) / TAU * tex.w - 0.5, fy = (Math.PI / 2 - lat) / Math.PI * tex.h - 0.5;
  const x0 = Math.floor(fx), y0 = Math.max(0, Math.min(tex.h - 2, Math.floor(fy))), ax = fx - x0, ay = Math.max(0, Math.min(1, fy - y0));
  const xa = ((x0 % tex.w) + tex.w) % tex.w, xb = (xa + 1) % tex.w, d = tex.d;
  for (let k = 0; k < 3; k++) {
    const v = (d[(y0 * tex.w + xa) * 4 + k] * (1 - ax) + d[(y0 * tex.w + xb) * 4 + k] * ax) * (1 - ay) + (d[((y0 + 1) * tex.w + xa) * 4 + k] * (1 - ax) + d[((y0 + 1) * tex.w + xb) * 4 + k] * ax) * ay;
    out[o + k] = 255 * Math.pow(v / 255, 1.1) * EARTH_DIM;
  }
}

// The replay's sky: the tracker's six NASA faces (globe_look.js, the 1k set) read into pixels once per page, at 512 px
// a side on narrow screens and 1024 px otherwise (about 6 MB and 25 MB of pixels)
let skyTexP = null;
function skyTexture() {
  if (!skyTexP) skyTexP = new Promise((ok, no) => {
    const n = narrowScreen() ? 512 : 1024, names = ["px", "mx", "py", "my", "pz", "mz"], faces = new Array(6);
    let left = 6, failed = false;
    names.forEach((f, i) => {
      const im = new Image();
      im.onload = () => { const c = document.createElement("canvas"); c.width = c.height = n; const g = c.getContext("2d", { willReadFrequently: true });
        g.drawImage(im, 0, 0, n, n); faces[i] = g.getImageData(0, 0, n, n).data; if (--left === 0) ok({ n, faces }); };
      im.onerror = () => { if (!failed) { failed = true; no(new Error(`sky face ${f} did not load`)); } };
      im.src = `${SKY_URL}nasa-1k/${f}.jpg`;
    });
  });
  return skyTexP;
}
// The sky's colour in a direction (unit vector in the equator-and-equinox frame the faces are drawn in), into
// out[o..o+2]. The faces' rule (vendor/sky_faces.py FACES): column s to the right and row t upwards, both -1 to 1.
function skyColour(sky, x, y, z, out, o) {
  const ax = Math.abs(x), ay = Math.abs(y), az = Math.abs(z); let f, s, t;
  if (ax >= ay && ax >= az) { if (x > 0) { f = 0; s = -z / ax; t = -y / ax; } else { f = 1; s = z / ax; t = -y / ax; } }
  else if (ay >= az) { if (y > 0) { f = 2; s = x / ay; t = z / ay; } else { f = 3; s = x / ay; t = -z / ay; } }
  else if (z > 0) { f = 4; s = x / az; t = -y / az; } else { f = 5; s = -x / az; t = -y / az; }
  const n = sky.n, i = Math.min(n - 1, Math.max(0, Math.floor((s + 1) / 2 * n))), j = Math.min(n - 1, Math.max(0, Math.floor((1 - t) / 2 * n)));
  const d = sky.faces[f], q = (j * n + i) * 4;
  out[o] = d[q]; out[o + 1] = d[q + 1]; out[o + 2] = d[q + 2];
}
// The replay's city lights: the tracker's Black Marble picture (globe_look.js, the phone-sized one) as 2048 x 1024
// pixels, lights only (clear elsewhere). Its 20 km a pixel is coarse at the replay's scale: cities show as soft glows.
let lightsTexP = null;
function lightsTexture() {
  if (!lightsTexP) lightsTexP = new Promise((ok, no) => {
    const im = new Image();
    im.onload = () => { const c = document.createElement("canvas"); c.width = 2048; c.height = 1024; const g = c.getContext("2d", { willReadFrequently: true });
      g.drawImage(im, 0, 0, 2048, 1024); ok({ w: 2048, h: 1024, d: g.getImageData(0, 0, 2048, 1024).data }); };
    im.onerror = () => no(new Error("city lights picture did not load"));
    im.src = `${LIGHTS_URL}phone.png`;
  });
  return lightsTexP;
}
// Where the Sun is (unit vector, Earth-centred, equator and equinox of date) and how far the Earth has turned
// (Greenwich mean sidereal angle, radians) at a time in ms: the Astronomical Almanac's low-precision formulas
// (about 0.01 degree), as close as a backdrop needs.
function sunAndTurn(ms) {
  const n = ms / 86400000 + 2440587.5 - 2451545.0;
  const L = (280.460 + 0.9856474 * n) * RAD, g = (357.528 + 0.9856003 * n) * RAD;
  const lam = L + (1.915 * Math.sin(g) + 0.020 * Math.sin(2 * g)) * RAD, eps = (23.439 - 0.0000004 * n) * RAD;
  const turn = (((280.46061837 + 360.98564736629 * n) % 360) + 360) % 360 * RAD;
  return { sun: [Math.cos(lam), Math.cos(eps) * Math.sin(lam), Math.sin(eps) * Math.sin(lam)], turn };
}
// Does the segment (x1, y1)-(x2, y2) cross the box {x, y, w, h}? (Liang-Barsky clipping)
function segHitsBox(x1, y1, x2, y2, b) {
  let t0 = 0, t1 = 1; const dx = x2 - x1, dy = y2 - y1;
  for (const [pp, q] of [[-dx, x1 - b.x], [dx, b.x + b.w - x1], [-dy, y1 - b.y], [dy, b.y + b.h - y1]]) {
    if (pp === 0) { if (q < 0) return false; continue; }
    const r = q / pp; if (pp < 0) { if (r > t1) return false; if (r > t0) t0 = r; } else { if (r < t0) return false; if (r < t1) t1 = r; }
  }
  return true;
}
const boxesMeet = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

/* ================================================================ one pass in plain words */
const niceName = (n) => (n || "Unnamed object").replace(/^STARLINK-/, "Starlink-").replace(/^ISS \(ZARYA\)$/, "ISS (Zarya)");
const TYPE = { "PAYLOAD": "P", "ROCKET BODY": "R", "DEBRIS": "D" };
const typeTxt = (o) => o.station ? "Payload (space station)" : o.type === "P" ? "Payload" : o.type === "R" ? "Rocket body" : o.type === "D" ? "Debris" : "Type not known";
// Orbital speed (km/s) at the closest moment: the speed in space, not over the turning ground, so the Earth's turning
// is added back to the Earth-fixed velocity (v + omega x r)
function orbitalSpeed(r, v) {
  if (!r || !v) return null;
  return Math.hypot(v[0] - OMEGA * r[1], v[1] + OMEGA * r[0], v[2]);
}
const num = (v) => typeof v === "number" && Number.isFinite(v) ? v : null;
function objOf(r) {
  const name = r.object_name || `NORAD ${r.satcat_id}`;
  return { id: r.satcat_id, name, nice: niceName(name), type: TYPE[(r.object_type || "").toUpperCase()] || "?", active: r.operational_status === "Active",
    status: r.operational_status, owner: r.owner_country, operator: r.operator_group_name, constellation: r.satellite_constellation_name,
    station: r.flag_space_station === 1, launch: r.launch_year, orbit: r.orbit_class || null, speed: orbitalSpeed(r.position_ecef_km, r.velocity_ecef_km_s), starlink: r.satellite_constellation_name === "Starlink" || /^STARLINK/.test(name),
    h: r.height_km, lat: r.latitude, lon: r.longitude, az: r.ground_heading_deg, age: r.set_age_h, pos: r.position_ecef_km, vel: r.velocity_ecef_km_s,
    e50: num(r.error_p50_km), e95: num(r.error_p95_km) };
}

// the five kinds of object: 0 a working satellite, 1 one not working, 2 a rocket body, 3 debris, 4 not known (the app's
// close_passes.object_kind); a kind of pair is its two numbers, the lower first ("03": a working satellite and debris)
const kindNo = (o) => o.type === "P" ? (o.active ? 0 : 1) : o.type === "R" ? 2 : o.type === "D" ? 3 : 4;
const KIND = ["Working satellite", "Dead satellite", "Rocket body", "Debris", "Type not known"], KIND1 = ["Working", "Dead", "Rocket", "Debris", "Not known"];
const subTxt = (k) => `${KIND1[k[0]]} × ${KIND1[k[1]].toLowerCase()}`, subLong = (k) => `${KIND[k[0]]} × ${KIND[k[1]].toLowerCase()}`;
const SUBS_OF = { "sat-sat": ["00", "01", "11"], "sat-deb": ["02", "03", "12", "13", "04", "14"], "deb-deb": ["22", "23", "33", "24", "34", "44"] };
const WRECKS = ["FENGYUN 1C DEB", "COSMOS 2251 DEB", "IRIDIUM 33 DEB"];   // the pieces of the 2007 and 2009 crashes
// what a kind of pair means for the two objects, under the picture when it is picked
const SAY = { "00": "Two working satellites. One or both may be able to move, so their owners need to agree who does.",
  "01": "Only the working satellite might move. The dead one flies on as it is.", "02": "A working satellite against an empty rocket stage, often tonnes of metal. Only the satellite might move.",
  "03": "Only the satellite might move, and only if someone warns it in time.", "11": "Two dead satellites. Neither can move.", "12": "Two of the largest kinds of junk. Neither can move.",
  "13": "Neither can move, and a hit would make more debris.", "22": "Two empty rocket stages, the heaviest junk there is. Neither can move.", "23": "Neither can move, and a hit would make more debris.",
  "33": "Pieces meeting pieces. Nobody can steer either one.", "sat-sat": "Usually at least one can be steered. That leaves the owners to sort it out between them.",
  "sat-deb": "If the satellite works, it may be able to move. Whatever it is passing can’t.", "deb-deb": "Nobody can steer either one. All anyone can do is watch." };
const kindOf = (o) => o.type === "P" ? "sat" : "deb";             // satellite, or debris / rocket body / not known
const colourOf = (o) => o.type === "P" ? "pay" : o.type === "R" ? "rck" : o.type === "D" ? "deb" : "unk";   // the object's type colour (COL)
const GROUPS = [["sat-sat", "Satellite × satellite", "Two satellites"],
  ["sat-deb", "Satellite × debris", "A satellite and a piece of debris or a rocket body"],
  ["deb-deb", "Debris × debris", "Two pieces of debris or rocket bodies"]];
const statusTxt = (o) => o.type !== "P" ? "Not working (no power or control)" : o.active ? "Working" : "Not working";
// a figure in metres or kilometres for a cut point: one significant figure, or two when one would merge the cuts
const cutTxt = (v) => v < 1 ? `${n0(v * 1000)} m` : `${Number(v.toFixed(1))} km`;   // a range's end: "300 m", "8 km", "1.5 km"

/* ---------------------------------------------------------------- icons (stroke icons, as the tracker's rail) */
const svgI = (vb, cls, inner) => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("viewBox", vb); s.setAttribute("class", cls); s.setAttribute("aria-hidden", "true"); s.innerHTML = inner; return s; };
const ICON = {
  sat: () => svgI("0 0 20 20", "x-cp-ki", '<rect x="7.5" y="7.5" width="5" height="5" rx="1"/><rect x="1" y="8.5" width="5" height="3"/><rect x="14" y="8.5" width="5" height="3"/>'),
  deb: () => svgI("0 0 20 20", "x-cp-ki", '<path d="M4 6 L9 4 L11 9 L6 11 Z"/><path d="M12 12 L16 11 L15 16 Z"/><path d="M5 14 L7 13 L8 16 Z"/>'),
  height: () => svgI("0 0 24 24", "x-cp-li", '<path d="M3 20c5-3 13-3 18 0M8 5v7M5 8.5h6M16 9v6M13 12h6"/>'),
  globe: () => svgI("0 0 24 24", "x-cp-li", '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c5 5 5 12 0 17M12 3.5c-5 5-5 12 0 17"/>'),
  filter: () => svgI("0 0 24 24", "x-cp-li", '<path d="M4 6h16M7 12h10M10 18h4"/>'),
  close: () => svgI("0 0 24 24", "x-cp-li", '<path d="M6 6l12 12M18 6L6 18"/>'),
  play: () => svgI("0 0 24 24", "x-cp-li x-cp-fill", '<path d="M8 5.5v13l10.5-6.5z"/>'),
  pause: () => svgI("0 0 24 24", "x-cp-li x-cp-fill", '<rect x="7" y="5.5" width="3.5" height="13" rx="0.8"/><rect x="13.5" y="5.5" width="3.5" height="13" rx="0.8"/>'),
  reset: () => svgI("0 0 24 24", "x-cp-li", '<path d="M5 12a7 7 0 1 0 2.1-5"/><path d="M5 4.5V8h3.5"/>'),
  chev: () => svgI("0 0 24 24", "x-cp-li x-cp-chev", '<path d="M6 9l6 6 6-6"/>'),
};
const pairIcon = (g, big) => { const [x, y] = g.split("-"); return h("span", { class: "x-cp-pi" + (big ? " x-cp-big" : ""), "aria-hidden": "true" }, h("span", { class: "x-cp-k-" + x }, ICON[x]()), h("span", { class: "x-cp-x", text: "×" }), h("span", { class: "x-cp-k-" + y }, ICON[y]())); };

// two paths crossing, with the two kinds of object on them: the drawing beside each of the three pairs
const DUO = { sat: '<path d="M7.5 7.5h5v5h-5zM1 8.5h5v3H1zM14 8.5h5v3h-5z"/>', deb: '<path d="M4 6l5-2 2 5-5 2zM12 12l4-1-1 5zM5 14l2-1 1 3z"/>' };
const duo = (g) => { const [a, b] = g.split("-"), at = (k, x) => `<g class="x-cp-k-${k}" transform="translate(${x - 17} 0) scale(1.7)" fill="currentColor">${DUO[k]}</g>`;
  return svgI("0 0 116 64", "x-cp-duo", `<path class="x-cp-k-${a}" d="M43 25L112 56" stroke="currentColor" stroke-width="1.5" opacity=".55"/><path class="x-cp-k-${b}" d="M73 25L4 56" stroke="currentColor" stroke-width="1.5" opacity=".55"/>${at(a, 24)}${at(b, 92)}`); };

/* ================================================================ past passes: the history files in plain words */
const DAYMS = 86400000;
const dayAdd = (d, n) => new Date(Date.parse(d + "T00:00:00Z") + n * DAYMS).toISOString().slice(0, 10);
const dayTxt = (d) => { const t = new Date(d + "T00:00:00Z"); return `${t.getUTCDate()} ${MON[t.getUTCMonth()]}`; };
const dayLong = (d) => { const t = new Date(d + "T00:00:00Z"); return `${t.getUTCDate()} ${MON[t.getUTCMonth()]} ${t.getUTCFullYear()}`; };
const hmTxt = (iso) => { const d = new Date(iso); return `${d.getUTCDate()} ${MON[d.getUTCMonth()]}, ${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())} UTC`; };
// What happened to one pass event (D-111 section 3): held, farther, gone (no close approach on re-screen), found (on
// re-screen only), nopred (re-screen only, on a day with no predictions kept), due (re-screen to come), notrs (not
// re-screened, with a reason)
function caseOf(ev, dayPredictedH) {
  const P = ev.predicted, R = ev.rescreened;
  if (!P) return dayPredictedH > 0 ? "found" : "nopred";
  if (ev.rescreen_state === "due") return "due";
  if (!R || ev.rescreen_state !== "rescreened" || R.outcome === "not_rescreened") return "notrs";
  if (R.outcome === "within_threshold") return "held";
  if (R.outcome === "farther") return "farther";
  return "gone";
}
// Why a pass was not re-screened, in plain words (D-111 "As built": the gap's reason or the object's)
const NOT_RS = {
  more_than_48_h_uncovered: "SatTrack's runs stopped for more than two days around this time, so these hours were never re-screened.",
  budget_failed_twice: "the re-screen of these hours ran out of time twice, so they were skipped to keep later days on time.",
  no_store_data: "no element sets were collected for these hours or the day after.",
  no_set_within_10_days: "one of the two objects had no element set from the previous 10 days, too old to screen.",
  catalogue_number_gone: "one of the two objects is no longer in the catalogue under this number.",
  not_in_low_orbit: "one of the two objects is no longer in low Earth orbit.",
  not_found: "the re-screen neither found this pair again nor could re-check it." };
const GONE = { beyond_50_km: "more than 50 km apart near the predicted moment", no_minimum_in_interval: "no closest approach within 10 minutes of the predicted moment" };

export async function mount(root) {
  const wait = root.querySelector(".x-cp-wait");
  const indexP = fetch("/data/close_pass_history_index.json", { credentials: "same-origin" }).then((r) => r.ok ? r.json() : null).catch(() => null);
  let doc;
  try {
    const res = await fetch("/data/close_passes.json", { credentials: "same-origin" });
    if (!res.ok) throw new Error(String(res.status));
    doc = await res.json();
  } catch (e) { S0.error = String(e); if (wait) wait.textContent = "The close passes could not be loaded."; return; }
  const landHolder = root.querySelector("#cp-land");
  const LAND = landHolder ? JSON.parse(landHolder.textContent) : [];
  const orbitsHolder = root.querySelector("#cp-orbits");   // the orbit classes' full names, as the tracker shows them
  const ORBITS = orbitsHolder ? JSON.parse(orbitsHolder.textContent) : { names: {}, old: {} };
  const orbitTxt = (code) => { if (!code) return "Orbit not known"; const c = ORBITS.old[code] || code, n = ORBITS.names[c]; return n ? `${n} (${c})` : c; };
  let TEX = null;   // the Earth picture, once loaded (earthTexture)
  let SKY = null, LIGHTS = null;   // the replay's sky and city lights, once loaded (skyTexture, lightsTexture)
  if (wait) wait.remove();
  const NOW = Date.now();
  const THR = doc.threshold_km;
  // Colours (owner, 16-17 Dec 2026: option A, then debris in violet, option C): satellites and rocket bodies in the
  // tracker's object-type colours, debris in --st-debris (violet site-wide since D-100), a type not known in grey
  // (--st-cat-other), the gap in white
  const COL = { pay: token("--st-payload", "#56B4E9"), rck: token("--st-rocket", "#E69F00"), deb: token("--st-debris", "#A78BFA"),
    unk: token("--st-cat-other", "#5B6B85"), gap: token("--st-fg", "#f1f5f9") };

  // one pass from a record (the close_passes dataset's, or one part of a history event): `facts` are the catalogue facts,
  // `geo` the part with the closest moment's geometry (the same object for the forward screen)
  let seq = 0;
  function passOf(facts, geo, extra) {
    let a = objOf({ ...facts.a, ...geo.a }), b = objOf({ ...facts.b, ...geo.b });
    if (kindOf(a) === "deb" && kindOf(b) === "sat") [a, b] = [b, a];   // the satellite first
    const t = Date.parse(geo.closest_utc || facts.closest_utc);
    const p = { i: seq++, tca: geo.closest_utc || facts.closest_utc, t, miss: geo.miss_km, vrel: geo.relative_speed_km_s, a, b, ha: a.h, hb: b.h, A: a.nice, B: b.nice, past: t < NOW,
      lat: (a.lat + b.lat) / 2, lon: a.lon, az: [a.az, b.az], ka: kindOf(a), kb: kindOf(b), ...extra };
    p.g = `${p.ka}-${p.kb}`;
    p.ca = colourOf(a); p.cb = colourOf(b);
    { const x = kindNo(a), y = kindNo(b); p.sub = x <= y ? `${x}${y}` : `${y}${x}`; }
    p.h = ((a.h || 0) + (b.h || 0)) / 2; p.fleets = [a.constellation, b.constellation]; p.wreck = WRECKS.includes(a.name) || WRECKS.includes(b.name);
    if (Math.abs(a.lon - b.lon) < 180) p.lon = (a.lon + b.lon) / 2;
    const hi = num(geo.distance_max_p68_km);                          // the 68% level's farthest (D-099), km
    p.lo = num(geo.distance_min_p68_km); p.hi = hi;
    p.E = hi !== null && num(geo.distance_min_p68_km) !== null ? Math.max(0, hi - p.miss) : null;   // "±X": the uncertainty
    if (p.dm === undefined) p.dm = p.miss;                            // the distance the list shows, sorts and filters by
    p.q = [a.name, b.name, a.nice, b.nice, a.id, b.id, a.operator, b.operator, a.owner, b.owner, a.constellation, b.constellation].filter(Boolean).join(" ").toUpperCase();
    return p;
  }
  const fromNext = (records) => records.map((r) => passOf(r, r, {}));
  // a history event as one pass: the best figure (the re-screen when there is one), the geometry of the part it comes
  // from (the prediction's when the re-screen found no close approach), and what happened to it (caseOf)
  function fromHistory(ev, day) {
    const k = caseOf(ev, day.predicted_h), P = ev.predicted, R = ev.rescreened;
    const geo = (k === "held" || k === "farther" || k === "found" || k === "nopred") ? R : P;
    const extra = { hist: true, k, ev, day: day.day, tag: (k === "due" || k === "notrs") ? "Predicted" : "Re-screened",
      dm: k === "gone" ? Infinity : geo.miss_km, far: k === "farther" || k === "gone" };
    const p = passOf(ev, geo, extra);
    p.past = false;   // every pass here is past: none is faded, and the tag says which kind of figure it is
    return p;
  }
  let PASSES = fromNext(doc.records);
  let MODE = { past: false };   // a past range: { past: true, days, rows (index records), loaded, pageGlobe }
  S0.passes = PASSES.length;

  // The filters. "What is passing what?" picks one of the three pairs or one kind of pair (st.pair); the find box, the
  // fleet, the pieces of the known wrecks, and the three groups behind "More filters" narrow it further. Every one of
  // them works on the picture, the pairs' counts and the list alike, so all the numbers cover the same passes. The page
  // opens on every pass of the window (owner's pick, 28 Dec 2026: the headline's count is what the picture shows); the
  // list's first order puts the passes known well enough at the top instead of hiding the rest.
  const UNC = [["u1", "Up to ±1 km", (p) => p.E !== null && p.E <= 1], ["u5", "Up to ±5 km", (p) => p.E !== null && p.E <= 5],
    ["u25", "Up to ±25 km", (p) => p.E !== null && p.E <= 25], ["uany", "Any, or not measured", () => true]];
  const DIST = [["d1", `Under ${cutTxt(THR / 5)}`, (p) => p.dm < THR / 5], ["d2", `${cutTxt(THR / 5)} to ${cutTxt(THR / 2)}`, (p) => p.dm >= THR / 5 && p.dm < THR / 2],
    ["d3", `${cutTxt(THR / 2)} to ${cutTxt(THR)}`, (p) => p.dm >= THR / 2 && p.dm < THR], ["d4", `Now farther than ${cutTxt(THR)}`, (p) => p.dm >= THR]];
  const WHEN = [["up", "Still to come", (p) => !p.past], ["past", "Already past (faded)", (p) => p.past]];
  const FG = { when: WHEN, dist: DIST, unc: UNC };
  const FG_TITLE = { when: "When", dist: "Closest distance", unc: "Uncertainty" };
  let GROUP_COUNT = {};
  const allOf = (k) => new Set(FG[k].map((x) => x[0]));
  let DEF = {};
  const st = { f: {}, pair: "", fleet: "", wreck: false, sel: null, where: null, more: false, n: {}, q: "", qRaw: "", view: "h" };
  const countGroups = () => { GROUP_COUNT = Object.fromEntries(GROUPS.map(([g]) => [g, PASSES.filter((p) => p.g === g).length])); S0.groups = GROUP_COUNT; S0.passes = PASSES.length; };
  // the defaults follow the passes in hand: called for the forward screen at load and whenever a range is chosen
  function defaults() {
    countGroups();
    DEF = { when: allOf("when"), dist: allOf("dist"), unc: new Set(["uany"]) };
    resetFilters();
  }
  function resetFilters() {
    st.f = Object.fromEntries(Object.keys(FG).map((k) => [k, new Set(DEF[k])]));
    st.pair = st.fleet = ""; st.wreck = false; st.n = {}; st.q = st.qRaw = "";
  }
  defaults();
  const inGroup = (p, k) => FG[k].some(([key, , fn]) => st.f[k].has(key) && fn(p));
  const inPair = (p) => !st.pair || p.g === st.pair || p.sub === st.pair;
  const match = (p, skip) => (!st.q || p.q.includes(st.q)) && (!st.fleet || p.fleets.includes(st.fleet)) && (!st.wreck || p.wreck)
    && (skip === "pair" || inPair(p)) && Object.keys(FG).every((k) => k === skip || inGroup(p, k));
  const rows = (skip) => MODE.server ? PASSES : PASSES.filter((p) => match(p, skip));
  // the counts: a long range's come from the app (every pass of the range counted there, MODE.res); otherwise from the
  // passes in hand. Either way they cover the same passes as the list and the picture.
  const resIn = () => MODE.server && MODE.res;
  const totalN = () => resIn() ? MODE.res.total : PASSES.length;
  const matchN = () => resIn() ? MODE.res.matched : MODE.server ? 0 : rows().length;
  const optN = (k, key, fn) => resIn() ? ((MODE.res.options[k] || {})[key] || 0) : MODE.server ? 0 : rows(k).filter(fn).length;
  // each pair's and each kind of pair's passes, the pair picked left out so the other counts stay to choose from
  function pairCounts() {
    if (resIn()) return { grp: MODE.res.options.grp, sub: MODE.res.options.sub };
    const grp = {}, sub = {};
    if (!MODE.server) for (const p of rows("pair")) { grp[p.g] = (grp[p.g] || 0) + 1; sub[p.sub] = (sub[p.sub] || 0) + 1; }
    return { grp, sub };
  }
  const changed = (k) => st.f[k].size !== DEF[k].size || [...DEF[k]].some((x) => !st.f[k].has(x));
  const anyFilter = () => !!(st.pair || st.fleet || st.wreck || st.q || Object.keys(FG).some(changed));
  const pairTxt = (k) => k.length > 2 ? GROUPS.find((g) => g[0] === k)[1] : subLong(k);

  const uncTxt = (p) => p.E === null ? "not measured" : `±${kmTxt(p.E)}`;
  // a re-screen runs element sets dated after the pass back to it: its ± is from the bench's backward measurement (D-119)
  const rsFig = (p) => p.hist && p.tag === "Re-screened";
  const uncLine = (p) => p.E === null ? "Uncertainty not measured: one of these objects is of a kind or height SatTrack has not measured."
    : `Uncertainty ±${kmTxt(p.E)} (typical, 68%${rsFig(p) ? ", measured for re-screens" : ""}).`;
  const distTxt = (p) => p.k === "gone" ? (p.ev.rescreened.reason === "beyond_50_km" ? "over 50 km" : "no close approach") : kmTxt(p.dm);
  const errLine = (o) => o.e50 !== null ? `${o.nice}: ${kmTxt(o.e50)} typical error (1 in 20 more than ${kmTxt(o.e95)}), element set ${(o.age / 24).toFixed(1)} days old.` : `${o.nice}: not measured for this kind of object, height or element-set age.`;
  const relTxt = (t) => { const m = Math.round(Math.abs(t - NOW) / 60000), s = m < 60 ? `${m} min` : m < 48 * 60 ? `${Math.floor(m / 60)} h ${pad2(m % 60)} min` : `${Math.round(m / 1440)} days`; return t >= NOW ? `in ${s}` : `${s} ago`; };

  /* ---------------------------------------------------------------- the picture: globe, rail, drawer, key, card */
  const live = h("div", { class: "x-cp-sr", "aria-live": "polite" });
  const stage = h("div", { class: "x-cp-stage" });
  const gl = h("div", { class: "x-cp-gl", role: "img", tabindex: "0", hidden: true, "aria-label": "Globe: two short crossing lines where each close pass happens, one along each object's direction of travel, coloured by type: blue for a satellite, orange for a rocket body, violet for debris. Tap one to pick it. Drag to turn the globe, scroll or pinch to zoom. The list below has the same passes." });
  const gwait = h("div", { class: "x-cp-gwait", hidden: true, text: "Loading the globe…" });
  const hcv = h("canvas", { class: "x-cp-hp", role: "img", "aria-label": "Every close pass by its height above the ground, from the South Pole on the left to the North Pole on the right, over the curved Earth. The list below has the same passes." });
  const tip = h("div", { class: "x-cp-tip", hidden: true });
  const viewB = (v, icon, t) => h("button", { type: "button", "data-view": v, "aria-pressed": String(v === "h"), onclick: () => setView(v) }, icon, t);
  const viewSw = h("div", { class: "x-cp-view", role: "group", "aria-label": "Picture" }, viewB("h", ICON.height(), "By height"), viewB("g", ICON.globe(), "On the globe"));

  // "More filters": a panel that opens under its button, above the picture and never over it
  const badge = h("span", { class: "x-cp-badge", hidden: true });
  const railBtn = h("button", { type: "button", class: "x-cp-pre x-cp-morebtn", "aria-expanded": "false", "aria-controls": "cp-drawer" }, ICON.filter(), "More filters", badge);
  const drawer = h("div", { class: "x-cp-fpanel", id: "cp-drawer", hidden: true, role: "group", "aria-label": "More filters" });
  railBtn.addEventListener("click", () => setDrawer(drawer.hidden));
  function setDrawer(open) { drawer.hidden = !open; railBtn.setAttribute("aria-expanded", String(open)); if (open) { paintDrawer(); const f = drawer.querySelector("input"); if (f) f.focus({ preventScroll: true }); } }
  function fleetCounts() {
    if (resIn()) return MODE.res.fleets || [];
    const c = {}; for (const p of PASSES) for (const f of new Set(p.fleets)) if (f) c[f] = (c[f] || 0) + 1;
    return Object.entries(c).sort((x, y) => y[1] - x[1] || (x[0] < y[0] ? -1 : 1));
  }
  function paintDrawer() {
    const fieldset = (k) => h("fieldset", { class: "x-cp-fg", "data-g": k }, h("legend", { text: FG_TITLE[k] }),
      ...FG[k].filter(([key]) => key !== "d4" || MODE.past).map(([key, label, fn]) => {
        const radio = k === "unc";       // one choice at a time: the most the ± may be
        const inp = h("input", radio ? { type: "radio", name: "cp-unc", "data-k": key } : { type: "checkbox", "data-k": key }); inp.checked = st.f[k].has(key);
        inp.addEventListener("change", () => { if (radio) st.f[k] = new Set([key]); else if (inp.checked) st.f[k].add(key); else st.f[k].delete(key); st.n = {}; update(); });
        return h("label", { class: "x-cp-frow" }, inp, h("span", { class: "x-cp-fname", text: label }), h("span", { class: "x-cp-fct", text: n0(optN(k, key, fn)) }));
      }));
    const list = fleetCounts(), fl = h("select", { class: "x-cp-sel", "data-k": "fleet", onchange: () => { st.fleet = fl.value; st.n = {}; update(); } }, h("option", { value: "", text: "Any fleet" }),
      ...(st.fleet && !list.some((x) => x[0] === st.fleet) ? [[st.fleet, 0], ...list] : list).map(([f, c]) => h("option", { value: f, text: `${f} (${n0(c)})` })));
    fl.value = st.fleet;
    drawer.replaceChildren(
      ...Object.keys(FG).filter((k) => k !== "when" || PASSES.some((p) => p.past) && PASSES.some((p) => !p.past)).map(fieldset),
      h("div", { class: "x-cp-fg" }, h("label", { class: "x-cp-flab" }, "Fleet", fl), h("p", { class: "x-cp-dnote", text: "Passes with at least one satellite of the fleet. Two satellites of the same fleet passing each other aren’t counted." })));
  }
  const key = h("div", { class: "x-cp-key", role: "group", "aria-label": "Key" });
  const paintKey = () => key.replaceChildren(
    h("span", {}, h("i", { style: `background:${COL.pay}` }), "Satellite"), h("span", {}, h("i", { style: `background:${COL.rck}` }), "Rocket body"),
    h("span", {}, h("i", { style: `background:${COL.deb}` }), "Debris"),
    ...(PASSES.some((p) => p.ca === "unk" || p.cb === "unk") || (MODE.dots && MODE.dots.unk) ? [h("span", {}, h("i", { style: `background:${COL.unk}` }), "Type not known")] : []));
  paintKey();

  const card = h("aside", { class: "x-cp-card", hidden: true, "aria-label": "The chosen close pass", tabindex: "-1" });
  const RP = replay();
  const playB = h("button", { type: "button", class: "x-cp-play", "aria-label": "Play" }, ICON.play());
  const slowB = h("button", { type: "button", "aria-pressed": "true", text: "Slow motion" }), fullB = h("button", { type: "button", "aria-pressed": "false", text: "Full speed" });
  const resetB = h("button", { type: "button", class: "x-cp-icon", "aria-label": "Reset the replay", title: "Reset the replay" }, ICON.reset());
  const ctl = h("div", { class: "x-cp-ctl" }, playB, h("div", { class: "x-cp-seg", role: "group", "aria-label": "Speed" }, slowB, fullB), resetB);
  playB.addEventListener("click", () => RP.play()); resetB.addEventListener("click", () => RP.reset());
  const setSlow = (v) => { RP.setSlow(v); slowB.setAttribute("aria-pressed", String(v)); fullB.setAttribute("aria-pressed", String(!v)); };
  slowB.addEventListener("click", () => setSlow(true)); fullB.addEventListener("click", () => setSlow(false));
  RP.el.addEventListener("cptick", () => { const pl = RP.playing; if ((playB.dataset.on === "1") !== pl) { playB.replaceChildren(pl ? ICON.pause() : ICON.play()); playB.dataset.on = pl ? "1" : "0"; playB.setAttribute("aria-label", pl ? "Pause" : "Play"); } });
  const top = h("div", { class: "x-cp-ctop" }), objs = h("div", { class: "x-cp-objs" }), sure = h("p", { class: "x-cp-unc" }), more = h("div", { class: "x-cp-why", hidden: true });
  const moreB = h("button", { type: "button", class: "x-cp-more", "aria-expanded": "false" }, h("span", { text: "More about both" }), ICON.chev());
  moreB.addEventListener("click", () => { st.more = !st.more; paintCard(); });
  const hist = h("div", { class: "x-cp-hist", hidden: true });   // a past pass: its prediction and re-screen, in words
  const rangeEl = h("div", { class: "x-cp-rl" });               // the predicted distance and its ± on one line
  card.append(h("div", { class: "x-cp-rpwrap" }, RP.el, ctl), h("div", { class: "x-cp-side" }, top, objs, moreB, rangeEl, sure, more, hist));
  // The distance with its ± as a stretch of a scale from 0: where the two objects may really have been
  function paintRange(p) {
    if (p.E === null || p.lo === null || p.k === "gone") { rangeEl.replaceChildren(); return; }
    const end = [0.5, 1, 2, 5, 10, 25, 50, 100, 200, 500].find((v) => v >= p.hi * 1.1) || p.hi * 1.2, X = (v) => 6 + v / end * 388;
    const g = S("svg", { viewBox: "0 0 400 46", "aria-hidden": "true" });
    g.append(S("line", { x1: 6, x2: 394, y1: 14, y2: 14, class: "x-cp-rax" }), S("rect", { x: X(p.lo), y: 9, width: Math.max(3, X(p.hi) - X(p.lo)), height: 10, rx: 3, class: "x-cp-rband" }), S("circle", { cx: X(p.miss), cy: 14, r: 5, class: "x-cp-rdot" }));
    for (const f of [0, 0.5, 1]) g.append(S("line", { x1: X(f * end), x2: X(f * end), y1: 22, y2: 27, class: "x-cp-rax" }), S("text", { x: X(f * end), y: 41, "text-anchor": f ? (f === 1 ? "end" : "middle") : "start", text: f ? cutTxt(f * end) : "0" }));
    rangeEl.replaceChildren(g);
  }
  // The card's account of a past pass (D-111 sections 3 and 4): the prediction, then what the re-screen found, or why
  // there is none yet or none at all, then the caveat. Plain words only.
  function histLines(p) {
    const ev = p.ev, P = ev.predicted, R = ev.rescreened, dd = MODE.dayInfo[p.day] || {}, out = [];
    if (P) out.push(`Predicted ${kmTxt(P.miss_km)} at ${fdt(P.closest_utc)}: worked out ahead of time from the element sets SatTrack collected from Space-Track at ${P.element_pull_utc ? hmTxt(P.element_pull_utc) : "the run before"}. It stays a prediction after the moment has passed.`);
    const same = R && R.a && R.b && R.a.flag_newer_than_prediction === 0 && R.b.flag_newer_than_prediction === 0;
    if (p.k === "held") out.push(`Re-screened ${kmTxt(R.miss_km)} at ${fdt(R.closest_utc)}, worked out again about a day later with newer element sets.${same ? " Neither object had a newer element set, so it used the same ones as the prediction." : ""}`);
    else if (p.k === "farther") out.push(`Re-screened ${kmTxt(R.miss_km)} at ${fdt(R.closest_utc)}: no longer within ${cutTxt(THR)}.${same ? " Neither object had a newer element set, so it used the same ones as the prediction." : ""}`);
    else if (p.k === "gone") out.push(`Re-screened: ${GONE[R.reason] || "no close approach"}, so no longer a close pass.`);
    else if (p.k === "found") out.push(`Found on re-screen; not in the predictions (they put this pair more than ${cutTxt(THR)} apart, or an element set was too old to screen).${dd.predicted_h < 24 ? ` Predictions were kept for ${Number(dd.predicted_h.toFixed(1))} of this day's 24 hours.` : ""}`);
    else if (p.k === "nopred") out.push(`Re-screened ${kmTxt(R.miss_km)}. No predictions were kept before 18 Dec 2026, so this pass has a re-screen only.`);
    else if (p.k === "due") out.push(`Re-screen due after ${ev.rescreen_due_after_utc ? hmTxt(ev.rescreen_due_after_utc) : "about 18 hours after the pass"}: SatTrack screens each moment again about 18 hours later, once newer element sets are in.${dd.latest_rescreen && /skip|fail/.test(dd.latest_rescreen.status) ? " The latest re-screen did not run; a later run catches up." : ""}`);
    else if (p.k === "notrs") out.push(`Not re-screened: ${NOT_RS[ev.rescreen_note || (R && R.reason)] || NOT_RS.not_found}`);
    if (p.tag === "Re-screened") out.push("SatTrack collects element sets every 6 hours, so a more precise set made in the meantime, or the operator's own orbit data, could show a different distance. A re-screen is still worked out from public element sets: a better estimate, not a measurement of what happened.");
    return out;
  }
  function paintCard() {
    const p = st.sel; if (!p) return;
    const big = p.hist ? h("p", { class: "x-cp-big" }, h("b", { class: p.far ? "x-cp-far" : null, text: distTxt(p) }), p.k === "gone" ? " on re-screen" : " apart at their closest", h("span", { class: "x-cp-tag", text: p.tag }))
      : h("p", { class: "x-cp-big" }, h("b", { text: kmTxt(p.miss) }), p.past ? " apart at their closest (our last prediction)" : " apart at their closest");
    hist.hidden = !p.hist; hist.replaceChildren(...(p.hist ? histLines(p).map((t) => h("p", { text: t })) : []));
    top.replaceChildren(h("div", {}, big,
      h("p", { class: "x-cp-when", text: `${fdt(p.tca)} · ${relTxt(p.t)}` })),
      h("button", { type: "button", class: "x-cp-icon", "aria-label": "Close", onclick: () => { const i = p.i, row = st.where === "row"; select(null); const b = row && table.querySelector(`.x-cp-row[data-i="${i}"] .x-cp-rowbtn`); if (b) b.focus({ preventScroll: true }); } }, ICON.close()));
    const one = (o, k) => h("div", { class: "x-cp-obj" },
      h("p", { class: "x-cp-oname" }, h("i", { class: "x-cp-dot", style: `background:${COL[k]}` }), h("a", { href: `/satellite/${o.id}`, text: o.nice })),
      h("p", { class: "x-cp-obasic", text: `${o.type === "P" && !o.active ? "Satellite, not working" : typeTxt(o)} · ${n0(o.h)} km up${o.launch ? ` · launched ${o.launch}` : ""}` }),
      h("p", { class: "x-cp-oorbit", text: `${orbitTxt(o.orbit)}${o.speed ? ` · ${o.speed.toFixed(2)} km/s` : ""}` }),
      // Events > Orbit changes > Orbit history, when that page exists (run_app.py sets data-oh); satellites only
      root.dataset.oh === "1" && o.type === "P" ? h("a", { class: "x-cp-ohist", href: `/in-orbit/orbit-history/${o.id}`, text: "Orbit history →" }) : null,
      ...(st.more ? [h("dl", { class: "x-cp-odl" },
        h("dt", { text: "Owner or operator" }), h("dd", { text: o.operator || o.owner || "Not known" }),
        h("dt", { text: "Status" }), h("dd", { text: statusTxt(o) }),
        h("dt", { text: "Group" }), h("dd", { text: o.constellation || "None" }),
        h("dt", { text: "Catalogue number" }), h("dd", { text: String(o.id) }))] : []));
    objs.replaceChildren(one(p.a, p.ca), one(p.b, p.cb));
    moreB.setAttribute("aria-expanded", String(st.more)); moreB.firstChild.textContent = st.more ? "Less about both" : "More about both";
    sure.textContent = uncLine(p); paintRange(p);
    more.hidden = !st.more;
    more.textContent = `How far out each prediction typically is, from SatTrack's own measurement of 2025's public element sets for this kind of object, height and element-set age: ${errLine(p.a)} ${errLine(p.b)} The ± combines the two where they change the distance; it is a typical error (68% level), not a limit and not a chance of a collision.`;
  }
  stage.append(hcv, gl, gwait, tip);

  /* ---------------------------------------------------------------- the band under the picture */
  const band = h("div", { class: "x-cp-band", "aria-live": "polite" });
  // What the picture shows, in a sentence, from the passes it holds: only what is true of them is said
  function insight() {
    const L = [], d = MODE.pageGlobe ? MODE.dots : null;
    if (d) for (let j = 0; j < d.n; j++) L.push([d.h[j], d.lat[j], (d.ck[j] >> 2 === 0) + ((d.ck[j] & 3) === 0)]);
    else if (!MODE.pageGlobe) for (const p of rows()) L.push([p.h, p.lat, (p.ka === "sat") + (p.kb === "sat")]);
    if (L.length < 40) return "";
    const part = (lo, hi, n) => { const x = L.filter((q) => q[0] >= lo && q[0] < hi); return x.length >= 20 && x.filter((q) => q[2] === n).length > x.length / 2; };
    const low = part(0, 600, 2), mid = part(700, 900, 0), polar = L.filter((q) => Math.abs(q[1]) >= 65).length / L.length;
    return [low && "Low down, it’s mostly satellites meeting each other.", mid && "Around 800 km it’s mostly debris meeting debris.",
      polar > 0.25 && `${Math.round(polar * 100)}% of passes are near the poles, where many orbits cross.`].filter(Boolean).join(" ");
  }
  function medianHeight() {
    const d = MODE.pageGlobe ? MODE.dots : null, x = (d ? Array.from(d.h) : MODE.pageGlobe ? [] : rows().map((p) => p.h)).sort((a, b) => a - b);
    return x.length > 3 ? x[x.length >> 1] : null;
  }
  function clearFilter() { resetFilters(); qIn.value = ""; update(); }
  function paintBand() {
    const chips = [];
    const chip = (g, label, off) => chips.push(h("span", { class: "x-cp-chip", "data-g": g }, label, h("button", { type: "button", class: "x-cp-chipx", "aria-label": `Remove filter: ${label}`, onclick: () => { off(); st.n = {}; update(); } }, ICON.close())));
    if (st.pair) chip("pair", pairTxt(st.pair), () => { st.pair = ""; });
    if (st.wreck) chip("wreck", "Pieces of the 2007 and 2009 crashes", () => { st.wreck = false; });
    if (st.fleet) chip("fleet", `Fleet: ${st.fleet}`, () => { st.fleet = ""; });
    if (st.q) chip("q", `Find: ${st.qRaw}`, () => { st.q = st.qRaw = ""; qIn.value = ""; });
    for (const k of Object.keys(FG)) if (changed(k)) chip(k, `${FG_TITLE[k]}: ${FG[k].filter((x) => st.f[k].has(x[0])).map((x) => x[1].replace(" (faded)", "")).join(", ") || "none"}`, () => { st.f[k] = new Set(DEF[k]); });
    const d = MODE.pageGlobe ? MODE.dots : null, listed = st.onPage ? st.onPage.size : 0;
    // over 3 days: every matching pass is a dot, and the ones listed below are the crossings you can press
    const gline = st.sel || !MODE.pageGlobe ? null : !d ? "Counting the passes for the picture…"
      : d.n > listed ? `In the picture: all ${n0(d.n)}, the ${n0(listed)} listed below as crossings (tap one) and the rest as dots.` : null;
    S0.globeLine = gline;
    const med = st.pair || st.wreck || st.fleet ? medianHeight() : null;
    const say = st.pair ? [SAY[st.pair] || "At least one object here hasn’t been identified, so we can’t measure how far out the prediction is."] : st.wreck ? ["The 2007 and 2009 debris still circles where it was made, most of it near 800 km."] : [];
    if (med) say.push(`Half are below ${n0(med)} km.`);
    const p = st.sel, hint = p ? "" : say.length ? say.join(" ") : anyFilter() ? "" : insight();
    band.replaceChildren(...[
      p ? h("div", { class: "x-cp-picked" }, h("p", {}, h("b", { text: `${p.A} and ${p.B}` }), h("span", { text: `${subLong(p.sub)}, ${distTxt(p)}${p.E === null ? ", error not measured" : ` ±${kmTxt(p.E)}`}, ${n0(p.h)} km up` })),
          st.where !== "row" ? null : h("button", { type: "button", class: "x-cp-tl x-cp-tolist", onclick: toRow }, "Back to the list"),
          h("button", { type: "button", class: "x-cp-tl x-cp-others", onclick: () => select(null) }, "Show the others"))
        : h("p", { class: "x-cp-bn" }, anyFilter() ? null : "All ", h("b", { class: "x-cp-total", text: n0(matchN()) }), anyFilter() ? ` of ${n0(totalN())} close passes` : " close passes",
          MODE.past && !MODE.server && MODE.loaded.size < MODE.days.length ? ` (${MODE.loaded.size} of ${MODE.days.length} days loaded)` : "", hint ? ". " : ".", hint ? h("span", { class: "x-cp-bhint", text: hint }) : null),
      gline ? h("p", { class: "x-cp-bglobe", text: gline }) : null,
      chips.length ? h("div", { class: "x-cp-bchips" }, h("span", { class: "x-cp-blab", text: "Filtered by" }), ...chips,
        h("button", { type: "button", class: "x-cp-clear", onclick: clearFilter }, "Clear all")) : null, key].filter(Boolean));
    const nOn = Object.keys(FG).filter((k) => changed(k)).length + (st.fleet ? 1 : 0);   // the badge counts what "More filters" holds
    badge.hidden = !nOn; badge.textContent = String(nOn);
  }

  /* ---------------------------------------------------------------- what is passing what: the three pairs */
  const pairs = h("section", { class: "x-cp-pairs", "aria-labelledby": "cp-pairs-h" }), pairList = h("div", { class: "x-cp-plist" });
  pairs.append(h("h2", { id: "cp-pairs-h", text: "What is passing what?" }), h("p", { text: "Press one to pick it out in the picture and the list." }), pairList, h("p", { class: "x-cp-fine", text: "Debris here includes spent rockets." }));
  const pick = (k) => { const g = k.length > 2 ? k : GROUPS.find((x) => SUBS_OF[x[0]].includes(k))[0];
    st.pair = st.pair === k ? (k.length > 2 ? "" : g) : k; st.n = {}; if (st.sel) select(null); update(); };
  const inSec = (g) => !st.pair || st.pair === g || SUBS_OF[g].includes(st.pair);
  function paintPairs() {
    const c = pairCounts(), focus = document.activeElement && pairList.contains(document.activeElement) ? document.activeElement.dataset.p : null;
    pairList.replaceChildren(...GROUPS.map(([g, title]) => {
      const n = c.grp[g] || 0, w = SUBS_OF[g].filter((k) => k[0] === "0").reduce((t, k) => t + (c.sub[k] || 0), 0), open = !!st.pair && inSec(g);
      return h("div", { class: "x-cp-pair", "data-g": g },
        h("button", { type: "button", "data-p": g, "aria-pressed": String(st.pair === g), "aria-expanded": String(open), onclick: () => pick(g) }, duo(g),
          h("span", { class: "x-cp-pt" }, h("b", { text: title }), h("span", { text: g === "deb-deb" ? "Nobody can steer" : !n ? "None with these filters" : w === n ? "All have a working satellite" : `${n0(w)} ${w === 1 ? "has" : "have"} a working satellite` })), h("span", { class: "x-cp-pn", text: n0(n) })),
        open ? h("div", { class: "x-cp-psubs" }, ...SUBS_OF[g].filter((k) => !k.includes("4") || c.sub[k]).map((k) => h("button", { type: "button", "data-p": k, "aria-pressed": String(st.pair === k), onclick: () => pick(k) }, h("span", { text: subTxt(k) }), h("b", { text: n0(c.sub[k] || 0) })))) : null);
    }));
    if (focus) { const b = pairList.querySelector(`[data-p="${focus}"]`); if (b) b.focus({ preventScroll: true }); }
  }

  /* ---------------------------------------------------------------- the table: three clearly split sections */
  // Each section is the re-entries table (x-rx-table: its header style, padding and dividers). Closest distance,
  // Uncertainty and Time sort by number or time (press again to reverse); one order for every section.
  const COLS = [["obj", "Objects", null], ["miss", "Closest distance", (p) => p.dm], ["unc", "Uncertainty", (p) => p.E],
    ["t", "Time of closest approach (UTC)", (p) => p.t]];
  // the page's first order (owner's pick, 28 Dec 2026): closest even with the ± added, so a pass known well comes before
  // a closer one that may be far off; passes with no ± last
  const SURE = (p) => p.E === null ? null : p.dm + p.E;
  const NEXT_SORT = { k: "sure", dir: 1 };
  st.sort = { ...NEXT_SORT };
  const ordered = (list) => { const f = st.sort.k === "sure" ? SURE : COLS.find((c) => c[0] === st.sort.k)[2], d = st.sort.dir;
    return list.slice().sort((x, y) => { const a = f(x), b = f(y); if (a === null && b === null) return x.dm - y.dm; if (a === null) return 1; if (b === null) return -1; return ((a - b) * d) || (x.dm - y.dm) || (x.t - y.t); }); };
  const table = h("div", { class: "x-cp-table" });
  function head() {
    return h("thead", {}, h("tr", {}, ...COLS.map(([k, label, f]) => {
      const num = k === "miss" || k === "unc";
      if (!f) return h("th", { scope: "col", text: label });
      const on = st.sort.k === k;
      return h("th", { scope: "col", class: num ? "x-rx-num" : null, "aria-sort": on ? (st.sort.dir > 0 ? "ascending" : "descending") : "none" },
        h("button", { type: "button", class: "x-cp-sort", "data-k": k, onclick: () => { st.sort = on ? { k, dir: -st.sort.dir } : { k, dir: 1 }; paintSort(); resort(); } }, label));
    }), h("th", { scope: "col", class: "x-cp-c-st", text: "Status" }), h("th", { scope: "col", class: "x-cp-c-go" }, h("span", { class: "x-cp-sr", text: "Replay" }))));
  }
  // Whether a pass's figures are its prediction or its re-screen applies to the whole row, so it has a Status column
  // of its own, on every list (owner, 24 Dec 2026: a tag under the time read as if only the time were predicted; then
  // "keep the status column for all instances"). A word, not a colour: at 360 px each row is a stack of labelled lines,
  // so it reads without a legend. Status sits right after the time; the Objects column takes the spare width.
  const statusOf = (p) => MODE.past ? p.tag : "Predicted";
  function paintTable() {
    const R = rows(), out = [];
    st.onPage = new Set();
    // each section's rows in order (a long range: as the app sent them)
    const lists = Object.fromEntries(GROUPS.map(([g]) => [g, MODE.server ? (MODE.grp[g] || []) : ordered(R.filter((p) => p.g === g))]));
    const c = pairCounts();
    for (const [g, title, sub] of GROUPS) {
      // a long range: the app sends each section's first rows in order, with the section's count
      const gr = lists[g], on = inSec(g), lim = st.n[g] || ROWS0;
      const cnt = resIn() ? MODE.res.groups[g].count : gr.length;
      const sec = h("section", { class: "x-cp-tsec" + (on ? "" : " x-cp-off"), "data-g": g, "aria-label": title },
        h("header", { class: "x-cp-tsh" }, pairIcon(g, true), h("div", {}, h("h3", { text: title }), h("p", { text: sub })),
          on ? h("span", { class: "x-cp-tct", text: n0(cnt) }) : h("button", { type: "button", class: "x-cp-tl", "data-show": g, onclick: () => pick(g) }, `Show these ${n0(c.grp[g] || 0)}`)));
      if (!on) { out.push(sec); continue; }
      const subs = SUBS_OF[g].filter((k) => c.sub[k]);
      if (subs.length > 1) sec.append(h("div", { class: "x-cp-subs", role: "group", "aria-label": `Kinds of pair: ${title}` }, ...subs.map((k) => h("button", { type: "button", "data-p": k, "aria-pressed": String(st.pair === k), onclick: () => pick(k) }, subTxt(k), h("b", { text: n0(c.sub[k]) })))));
      if (!cnt) { sec.append(h("p", { class: "x-cp-none", text: st.q ? `None involving “${st.qRaw}”.` : MODE.server ? (anyFilter() ? "None with these filters." : MODE.res ? "None in these days." : "Counting…") : GROUP_COUNT[g] ? "None with these filters." : MODE.past && MODE.loaded.size < MODE.days.length ? "None in the days loaded so far." : MODE.past ? "None in these days." : "None in this window." })); out.push(sec); continue; }
      const body = h("tbody");
      for (const p of gr.slice(0, lim)) {
        const open = () => { select(p, "row"); toPicture(); };
        body.append(h("tr", { class: "x-cp-row" + (p.past ? " x-cp-past" : ""), "data-i": p.i, "aria-current": String(p === st.sel), onclick: open },
          h("td", { class: "x-cp-c-pair", "data-l": "Objects" }, h("button", { type: "button", class: "x-cp-rowbtn", "aria-label": `${p.A} and ${p.B}: show in the picture, with replay and details`, onclick: (e) => { e.stopPropagation(); open(); } },
            h("i", { class: "x-cp-dot", style: `background:${COL[p.ca]}` }), h("b", { text: p.A }), h("span", { class: "x-cp-c-and", text: " and " }), h("i", { class: "x-cp-dot", style: `background:${COL[p.cb]}` }), h("b", { text: p.B })), h("span", { class: "x-cp-c-kind", text: subTxt(p.sub) })),
          h("td", { class: "x-rx-num x-cp-c-miss" + (p.far ? " x-cp-far" : ""), "data-l": "Closest distance", text: p.hist ? distTxt(p) : kmTxt(p.miss) }),
          h("td", { class: "x-rx-num x-cp-c-unc", "data-l": "Uncertainty", text: p.k === "gone" ? "–" : uncTxt(p) }),
          h("td", { class: "x-cp-c-when", "data-l": "Time (UTC)" }, fdt(p.tca), p.past ? h("em", { text: "past" }) : null),
          h("td", { class: "x-cp-c-st", "data-l": "Status" }, h("span", { class: "x-cp-tag", text: statusOf(p) })),
          h("td", { class: "x-cp-c-go", "aria-hidden": "true", text: "Show" })));
        if (MODE.pageGlobe) st.onPage.add(p.i);
      }
      sec.append(h("div", { class: "tscroll" }, h("table", { class: "x-rx-table x-cp-tbl" }, h("caption", { class: "x-cp-sr", text: `${title}: close passes` }), head(), body)));
      if (cnt > lim) sec.append(h("button", { type: "button", class: "x-cp-btn x-cp-tmore", disabled: !!MODE.busy, onclick: () => { st.n[g] = lim + ROWS_MORE; resort(); } }, `Show ${Math.min(ROWS_MORE, cnt - lim)} more of ${n0(cnt - lim)}`));
      out.push(sec);
    }
    const act = document.activeElement, sf = act && table.contains(act) && act.closest(".x-cp-subs, .x-cp-row") ? (act.dataset.p ? `.x-cp-subs [data-p="${act.dataset.p}"]` : `.x-cp-row[data-i="${act.closest(".x-cp-row").dataset.i}"] .x-cp-rowbtn`) : null;
    const f = document.activeElement && document.activeElement.classList.contains("x-cp-sort") ? document.activeElement.dataset.k : null;
    const fs = f ? [...table.querySelectorAll(".x-cp-sort")].indexOf(document.activeElement) : -1;
    table.replaceChildren(...out);
    if (MODE.past) paintMore();
    else more2.replaceChildren();
    if (MODE.pageGlobe) { G.setShown(st.onPage); G.setDots(MODE.dots); }
    board.classList.toggle("x-cp-open", !!st.sel);
    if (sf) { const b = table.querySelector(sf); if (b) b.focus({ preventScroll: true }); }
    if (fs >= 0) { const n = table.querySelectorAll(".x-cp-sort")[fs]; if (n) n.focus(); }   // keep focus on the header pressed
  }

  /* ---------------------------------------------------------------- selection and the update */
  // The card always opens beside the picture, or straight under it on a narrow page. `where`: "pic" when a pass was
  // pressed in the picture; "row" from the list, which takes the page up to the picture and offers the way back
  // (owner, 28 Dec 2026: a press must show its result, and a row must lead to the globe)
  const picSlot = h("div", { class: "x-cp-picslot" });
  function select(p, where = "pic") {
    st.sel = p; st.where = p ? where : null; S0.selected = p ? p.i : null;
    G.select(p); tip.hidden = true;
    if (!p) { card.hidden = true; RP.stop(); paintTable(); paintBand(); HP.paint(); live.textContent = "Closed"; return; }
    card.hidden = false; if (window.sattrackDid) window.sattrackDid("close_pass_opened");
    paintCard(); paintTable(); paintBand(); HP.paint(); requestAnimationFrame(() => { RP.show(p); if (st.where === "pic") showCard(); });
    live.textContent = `${p.A} and ${p.B}: ${distTxt(p)} apart, ${fdt(p.tca)}`;
  }
  // On a narrow page the card starts under the picture: move the page only as far as it takes to show its first part
  function showCard() {
    const c = card.getBoundingClientRect(), s = stage.getBoundingClientRect(); if (c.top < s.bottom - 1) return;
    const by = c.top - (innerHeight - Math.min(c.height, 300)); if (by > 0) scrollBy({ top: by, behavior: reduced() ? "auto" : "smooth" });
  }
  const glide = () => (reduced() ? "auto" : "smooth");
  // From a row up to the picture: its top under the top bar, or a little lower on a narrow page so the card shows too
  function toPicture() {
    const c = card.getBoundingClientRect(), s = stage.getBoundingClientRect();
    const by = Math.max(s.top - 64, c.top < s.bottom - 1 ? -Infinity : c.top - (innerHeight - Math.min(c.height, 300)));
    card.focus({ preventScroll: true }); scrollBy({ top: by, behavior: glide() });
  }
  function toRow() {
    const b = st.sel && table.querySelector(`.x-cp-row[data-i="${st.sel.i}"] .x-cp-rowbtn`); if (!b) { listHead.scrollIntoView({ block: "start", behavior: glide() }); return; }
    b.focus({ preventScroll: true }); b.closest(".x-cp-row").scrollIntoView({ block: "center", behavior: glide() });
  }
  function update() { if (MODE.server) requery(); else render(); }
  function resort() { if (MODE.server) requery(); else { paintTable(); paintBand(); HP.paint(); } }
  function render() {
    const R = rows();
    if (!MODE.pageGlobe) G.setShown(new Set(R.map((p) => p.i)));
    else if (!MODE.server) MODE.dots = dotsOf(R);   // a week or less: the dots from the passes in hand
    if (st.sel && !R.includes(st.sel)) select(null);
    if (!drawer.hidden) { const q = "input, select", ins = [...drawer.querySelectorAll(q)], fi = ins.indexOf(document.activeElement); paintDrawer(); if (fi >= 0) { const n = drawer.querySelectorAll(q)[fi]; if (n) n.focus({ preventScroll: true }); } }   // keep focus on the same row
    S0.shown = R.length;
    paintTable(); paintPairs(); paintBand(); paintLabel(); paintHead(); HP.paint();   // the table first: the band counts the rows it lists
  }

  /* ---------------------------------------------------------------- past passes: the range row and calendar */
  // (owner, 24 Dec 2026: cph3-range=A) One row of buttons; "Choose dates" opens a month calendar under the row. The range's
  // totals come from the index at once (the calendar shows each day's count; no chart, owner 24 Dec 2026: "clunky");
  // the passes from the day files, newest day first.
  // the sources in "How this is worked out" fold behind their ⓘ (shown only now, so it never shows without the script)
  document.querySelectorAll("#cp-about .x-cp-info").forEach((b) => { const pop = document.getElementById(b.getAttribute("aria-controls")); if (!pop) return;
    b.hidden = false; pop.hidden = true;
    b.addEventListener("click", () => { const on = pop.hidden; pop.hidden = !on; pop.classList.toggle("x-cp-pop-on", on); b.setAttribute("aria-expanded", String(on)); }); });
  const NEXT = PASSES;
  const INDEX = await indexP;
  const IDX = (INDEX && Array.isArray(INDEX.records) ? INDEX.records : []).filter((r) => r && /^\d{4}-\d{2}-\d{2}$/.test(r.day)).sort((x, y) => (x.day < y.day ? -1 : 1));
  const IDXD = Object.fromEntries(IDX.map((r) => [r.day, r]));
  const FIRST = IDX.length ? IDX[0].day : null, LAST = IDX.length ? IDX[IDX.length - 1].day : null;
  const LAST_RS = (IDX.filter((r) => r.rescreened > 0).pop() || IDX[IDX.length - 1] || {}).day || null;   // "Last day": the newest day with re-screens
  // the page's own headline and sentence (written by the app for the next 24 hours); a past range has its own
  const pageEl = root.closest(".x-cp-page") || document, ledeEl = pageEl.querySelector(".x-cp-lede"), LEDE0 = ledeEl ? [...ledeEl.childNodes].map((n) => n.cloneNode(true)) : [];
  const h1El = pageEl.querySelector(".x-ptitle"), H10 = h1El ? h1El.textContent : "";
  const wreckB = pageEl.querySelector("#cp-wreck"), WRECK0 = wreckB ? wreckB.textContent : "";
  const rng = { sel: "next", from: null, to: null, calM: null, pick: null };
  const PRESETS = [["next", "Next 24 hours"], ["1", LAST_RS ? `Last day (${dayTxt(LAST_RS)})` : "Last day"], ["7", "Last 7 days"], ["30", "Last 30 days"]];
  const presetBtns = PRESETS.map(([k, t]) => h("button", { type: "button", class: "x-cp-pre", "data-preset": k, "aria-pressed": String(k === "next"), onclick: () => choose(k) }, t));
  const calBtn = h("button", { type: "button", class: "x-cp-pre x-cp-calbtn", "aria-expanded": "false", "aria-controls": "cp-cal", onclick: () => setCal(cal.hidden) }, "Choose dates", ICON.chev());
  const cal = h("div", { class: "x-cp-cal", id: "cp-cal", hidden: true, role: "group", "aria-label": "Choose the first and last day" });
  const rlab = h("div", { class: "x-cp-rlab", hidden: true, "aria-live": "polite" });
  const bar = h("div", { class: "x-cp-range" }, h("div", { class: "x-cp-pres", hidden: !IDX.length, role: "group", "aria-label": "Which close passes" }, ...presetBtns, calBtn), cal, rlab);
  // the list's tools in a past range: find by name, number or operator; newest first or closest first
  const qIn = h("input", { type: "search", class: "x-cp-q", placeholder: "Find a satellite, number or operator", "aria-label": "Find a satellite, catalogue number or operator", autocomplete: "off" });
  let qT = 0;
  qIn.addEventListener("input", () => { clearTimeout(qT); qT = setTimeout(() => { st.qRaw = qIn.value.trim(); st.q = st.qRaw.toUpperCase(); st.n = {}; update(); }, 200); });
  const ORDERS = [["sure", 1, "Closest, even with the ±"], ["miss", 1, "Closest"], ["miss", -1, "Farthest"], ["unc", 1, "Smallest ±"], ["unc", -1, "Largest ±"], ["t", 1, "Earliest first"], ["t", -1, "Latest first"]];
  const orderIn = h("select", { class: "x-cp-sel x-cp-order", onchange: () => { const [k, d] = orderIn.value.split("|"); st.sort = { k, dir: Number(d) }; st.n = {}; resort(); } }, ...ORDERS.map(([k, d, t]) => h("option", { value: `${k}|${d}`, text: t })));
  const paintSort = () => { orderIn.value = `${st.sort.k}|${st.sort.dir}`; };
  const findL = h("label", { class: "x-cp-flab x-cp-find" }, "Find", qIn);
  // the list as a file: every pass that matches, in the order shown (a range over 7 days is not all in the browser)
  const csvB = h("button", { type: "button", class: "x-cp-tl x-cp-csv", onclick: () => {
    const cell = (v) => { const t = v === null || v === undefined ? "" : String(v); return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t; };
    const one = (o) => [o.name, o.id, KIND[kindNo(o)], o.operator || o.owner, o.constellation, o.launch];
    const cols = ["closest_utc", "closest_km", "uncertainty_km", "status", "relative_speed_km_s", "height_km", "latitude", "longitude", ...["a", "b"].flatMap((x) => ["name", "catalogue_number", "kind", "owner_or_operator", "fleet", "launch_year"].map((c) => `${x}_${c}`))];
    const lines = ordered(rows()).map((p) => [p.tca, p.k === "gone" ? "" : p.dm, p.E === null ? "" : p.E.toFixed(3), statusOf(p), p.vrel, p.h.toFixed(1), p.lat.toFixed(2), p.lon.toFixed(2), ...one(p.a), ...one(p.b)].map(cell).join(","));
    const url = URL.createObjectURL(new Blob([cols.join(",") + "\n" + lines.join("\n") + "\n"], { type: "text/csv" })), a = h("a", { href: url, download: `sattrack-close-passes${MODE.past ? `-${rng.from}-to-${rng.to}` : ""}.csv` });
    a.click(); setTimeout(() => URL.revokeObjectURL(url), 10000); if (window.sattrackDid) window.sattrackDid("data_taken"); } }, "Download this list (CSV)");
  const listHead = h("div", { class: "x-cp-lhead", id: "cp-list" }, h("h2", { text: "Every close pass, by what is involved" }), findL, h("label", { class: "x-cp-flab" }, "Order", orderIn), csvB);
  const more2 = h("div", { class: "x-cp-more2", "aria-live": "polite" });

  const LOCAL_DAYS = 7;   // ranges up to a week load every pass; longer ones ask the app (app/core/close_pass_query.py)
  const MAX_DAYS = 31;    // the longest range the app counts
  const inRange = (d) => rng.from && d >= rng.from && d <= rng.to;
  const sum = (rs, k) => rs.reduce((s2, r) => s2 + (r[k] || 0), 0);
  function choose(k) {
    if (k === "next") { setCal(false); showNext(); return; }
    if (k === "1") { setCal(false); showRange(LAST_RS, LAST_RS, k); return; }   // the newest day with re-screens
    let from = dayAdd(LAST, -(Number(k) - 1)); if (from < FIRST) from = FIRST;
    setCal(false); showRange(from, LAST, k);
  }
  function paintPresets() {
    presetBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.preset === rng.sel)));
    calBtn.classList.toggle("x-cp-on", rng.sel === "dates");
  }
  function setUrl() {
    const u = new URL(location.href);
    if (st.view === "g") u.searchParams.set("view", "globe"); else u.searchParams.delete("view");
    if (rng.sel === "next") u.searchParams.delete("days"); else u.searchParams.set("days", `${rng.from}..${rng.to}`);
    history.replaceState(history.state, "", u.pathname + u.search + u.hash);
  }
  function showNext() {
    loadToken++;
    rng.sel = "next"; rng.from = rng.to = null;
    MODE = { past: false }; PASSES = NEXT; st.sort = { ...NEXT_SORT }; defaults(); qIn.value = "";
    if (st.sel) select(null);
    G.reset(); paintKey(); paintPresets(); paintSort(); setUrl();
    rlab.hidden = true; more2.replaceChildren();
    if (ledeEl) ledeEl.replaceChildren(...LEDE0.map((n) => n.cloneNode(true)));
    update();
  }
  function showRange(from, to, sel) {
    const tok = ++loadToken;
    rng.sel = sel; rng.from = from; rng.to = to;
    const days = IDX.filter((r) => inRange(r.day)).map((r) => r.day).reverse();   // newest first
    // over a week (by the calendar): counted and paged by the app, so a phone never holds a month of passes
    const server = (Date.parse(to) - Date.parse(from)) / 864e5 + 1 > LOCAL_DAYS;
    MODE = { past: true, server, token: tok, days, rows: days.map((d) => IDXD[d]), loaded: new Set(), dayInfo: {}, cases: {}, busy: false, error: null,
      pageGlobe: days.length > 3 || server, res: null, grp: {}, cache: new Map(), dots: null, ptsKey: null };
    PASSES = []; st.sort = { k: "t", dir: -1 }; defaults(); qIn.value = ""; st.qRaw = "";
    if (st.sel) select(null);
    G.reset(); paintKey(); paintPresets(); paintSort(); setUrl();
    const lab = from === to ? dayLong(from) : `${dayTxt(from)}${from.slice(0, 4) !== to.slice(0, 4) ? " " + from.slice(0, 4) : ""} – ${dayLong(to)}`;
    if (ledeEl) ledeEl.textContent = `Each is labelled Predicted, or Re-screened once it has been worked out again with newer orbits, about a day later. From public orbits: not a record of what operators measured.`;
    MODE.lab = lab;
    MODE.head = `${n0(sum(MODE.rows, "events"))} close passes ${from === to ? "on" : ","} ${lab}`.replace(" ,", ",");
    if (server) { render(); requery(); return; }
    render();
    loadMore(Infinity);   // a week or less: every pass, so the counts, the list and the globe cover the same passes
  }
  function paintHead() {
    if (h1El) h1El.textContent = MODE.past ? MODE.head : H10;
    if (wreckB) wreckB.textContent = MODE.past ? "Show the passes with those pieces" : WRECK0;
    csvB.hidden = !!MODE.server;
  }
  // The range's summary. Every count on the page covers the same passes: the whole range once its days are in (while
  // they load, the line says how many days are in so far), narrowed by the filter and the search when either is on.
  // the split follows each row's status tag, so the two parts add up to the count (a pass with both a kept prediction
  // and a re-screen is one Re-screened row)
  const isRsTag = (p) => p.tag === "Re-screened";
  const split = (rs, pred) => `${n0(rs)} re-screened, ${n0(pred)} predicted`;
  function paintLabel() {
    if (!MODE.past) return;
    const rs = MODE.rows, open = rs.filter((r) => r.status === "open").map((r) => r.day).sort(), nopred = rs.some((r) => !r.predicted);
    const notes = [];
    if (open.length) notes.push(`${open.length === 1 ? dayTxt(open[0]) : `${dayTxt(open[0])}–${dayTxt(open[open.length - 1])}`}: still being re-screened, so the latest passes show their prediction.`);
    if (nopred) notes.push("No predictions were kept before 18 Dec, so earlier days show re-screened passes only.");
    const filtered = anyFilter(), r = MODE.res;
    const all = MODE.server ? !!r : MODE.loaded.size === MODE.days.length, R = MODE.server ? [] : rows();
    const cnt = (list) => { const k = list.filter(isRsTag).length; return split(k, list.length - k); };
    let line;
    if (MODE.server) line = !r ? (MODE.error ? " · The passes could not be counted just now." : " · Counting the passes…")
      : filtered ? ` · ${n0(r.matched)} of ${n0(r.total)} close passes match your filter (${split(r.matched_rescreened, r.matched_predicted)}).`
      : ` · ${n0(r.total)} close passes: ${split(r.total_rescreened, r.total_predicted)}.`;
    else if (!all) line = ` · Loading the passes: ${MODE.loaded.size} of ${MODE.days.length} days in, ${n0(sum(rs, "events"))} close passes in all…`;
    else if (filtered) line = ` · ${n0(R.length)} of ${n0(PASSES.length)} close passes match your filter (${cnt(R)}).`;
    else line = ` · ${n0(PASSES.length)} close passes: ${cnt(PASSES)}.`;
    rlab.hidden = false;
    rlab.replaceChildren(...[
      h("p", {}, h("b", { text: MODE.lab }), line, all && filtered ? h("button", { type: "button", class: "x-cp-clear x-cp-rclear", onclick: clearFilter }, "Clear filter") : null),
      notes.length ? h("p", { class: "x-cp-rnote", text: notes.join(" ") }) : null].filter(Boolean));
  }
  // The picture's dots: every matching pass as { n, lat, lon (degrees), h (km), ck (first object's colour x 4 + the second's:
  // 0 satellite, 1 rocket body, 2 debris, 3 not known) }. From the passes in hand, or unpacked from the app's answer
  // (close_pass_query.points: all latitudes, all longitudes, in hundredths of a degree, all heights in km, each int16
  // little-endian, then the colour bytes, base64)
  const CK = { pay: 0, rck: 1, deb: 2, unk: 3 };
  function dotsOf(list) {
    const n = list.length, d = { n, lat: new Float32Array(n), lon: new Float32Array(n), h: new Float32Array(n), ck: new Uint8Array(n), unk: false };
    list.forEach((p, j) => { d.h[j] = p.h; d.lat[j] = p.lat; d.lon[j] = p.lon; d.ck[j] = CK[p.ca] * 4 + CK[p.cb]; });
    d.unk = list.some((p) => p.cb === "unk");   // a dot takes the second object's colour
    return d;
  }
  function unpackDots(b64, n) {
    const bin = atob(b64), raw = new Uint8Array(bin.length);
    for (let j = 0; j < bin.length; j++) raw[j] = bin.charCodeAt(j);
    if (raw.length !== n * 7) throw new Error("the globe's dots did not match the count");
    const v = new DataView(raw.buffer), d = { n, lat: new Float32Array(n), lon: new Float32Array(n), h: new Float32Array(n), ck: raw.slice(6 * n), unk: false };
    for (let j = 0; j < n; j++) { d.lat[j] = v.getInt16(2 * j, true) / 100; d.lon[j] = v.getInt16(2 * (n + j), true) / 100; d.h[j] = v.getInt16(2 * (2 * n + j), true); }
    d.unk = d.ck.some((k) => (k & 3) === 3);
    return d;
  }
  let loadToken = 0;
  async function loadDay(day, tok) {
    const res = await fetch(`/data/close_passes/history/${day}.json`, { credentials: "same-origin" });
    if (!res.ok) throw new Error(String(res.status));
    const d = await res.json();
    if (tok !== MODE.token) return;
    const info = { day, predicted_h: (d.coverage && d.coverage.predicted_h) || 0, latest_rescreen: d.coverage ? d.coverage.latest_rescreen : null, status: d.status };
    const list = (d.records || []).map((ev) => fromHistory(ev, info)), c = {};
    for (const p of list) c[p.k] = (c[p.k] || 0) + 1;
    MODE.dayInfo[day] = info; MODE.cases[day] = c;
    PASSES.push(...list); MODE.loaded.add(day);
    countGroups();
  }
  // Load the next n days not yet loaded (newest first), one at a time, repainting after each
  async function loadMore(n) {
    if (!MODE.past || MODE.busy) return;
    const tok = MODE.token; MODE.busy = true; MODE.error = null; paintMore(); S0.loading = true;
    try {
      for (const day of MODE.days) {
        if (MODE.loaded.has(day)) continue;
        if (n-- <= 0) break;
        await loadDay(day, tok);
        if (tok !== MODE.token) return;
        paintKey(); update();
      }
    } catch (e) {
      if (tok === MODE.token) MODE.error = "A day's passes could not be loaded just now. Try again in a minute.";
    } finally {
      if (tok === MODE.token) { MODE.busy = false; S0.loading = false; S0.loadedDays = MODE.loaded.size; paintMore(); paintBand(); paintLabel(); }
    }
  }
  function paintMore() {   // only when passes failed to load: say so, with a way to try again
    more2.replaceChildren(...(MODE.error ? [h("p", { class: "x-cp-merr", text: MODE.error }),
      h("button", { type: "button", class: "x-cp-btn", "data-act": "retry", disabled: MODE.busy, onclick: () => (MODE.server ? requery() : loadMore(Infinity)) }, "Try again")] : []));
  }
  // A long range: ask the app for the counts and each section's first rows under the filter, search and order in force.
  // Rows keep their pass object (by day and event) from one answer to the next, so the globe and the card stay put.
  let qTok = 0;
  async function requery() {
    const tok = ++qTok, mt = MODE.token;
    const u = new URLSearchParams({ from: rng.from, to: rng.to, grp: st.pair.length > 2 ? st.pair : GROUPS.map((g) => g[0]).join(","), sub: st.pair.length === 2 ? st.pair : "", fleet: st.fleet, wreck: st.wreck ? "1" : "0", dist: [...st.f.dist].join(","), unc: [...st.f.unc][0] || "uany",
      q: st.q || "", sort: st.sort.k, dir: String(st.sort.dir < 0 ? -1 : 1), n: GROUPS.map(([g]) => st.n[g] || ROWS0).join(","), thr: String(THR) });
    // the globe's dots change only with the range, the filter or the search: asked for again only then
    const pkey = ["from", "to", "grp", "sub", "fleet", "wreck", "dist", "unc", "q"].map((k) => u.get(k)).join("|");
    if (MODE.ptsKey !== pkey) u.set("pts", "1");
    MODE.busy = true; S0.loading = true;
    try {
      const res = await fetch(`/data/close_passes/history/query.json?${u}`, { credentials: "same-origin" });
      if (!res.ok) throw new Error(String(res.status));
      const r = await res.json();
      if (tok !== qTok || mt !== MODE.token) return;
      const info = Object.fromEntries(r.days.map((d) => [d.day, d])), list = [];
      MODE.grp = {};
      for (const [g] of GROUPS) MODE.grp[g] = r.groups[g].rows.map(({ day, event }) => {
        const key = `${day}|${event.event_id}`;
        let p = MODE.cache.get(key);
        if (!p) { p = fromHistory(event, info[day]); MODE.cache.set(key, p); }
        list.push(p); return p;
      });
      if (typeof r.points === "string") { MODE.dots = unpackDots(r.points, r.matched); MODE.ptsKey = pkey; }
      MODE.res = r; MODE.error = null; PASSES = list; S0.passes = r.total;
      paintKey();
    } catch (e) {
      if (tok === qTok && mt === MODE.token) MODE.error = "The passes could not be loaded just now. Try again in a minute.";
    } finally {
      if (tok === qTok && mt === MODE.token) { MODE.busy = false; S0.loading = false; render(); paintMore(); }
    }
  }

  // the calendar: one month, Monday first; each day its number of passes; a day still being re-screened dashed
  function setCal(open) {
    cal.hidden = !open; calBtn.setAttribute("aria-expanded", String(open));
    if (open) { rng.pick = null; rng.calM = (rng.to || LAST).slice(0, 7); paintCal(); const b = cal.querySelector("button[data-day]:not(:disabled)"); if (b) b.focus({ preventScroll: true }); }
  }
  function paintCal() {
    const [y, m] = rng.calM.split("-").map(Number), n = new Date(Date.UTC(y, m, 0)).getUTCDate(), lead = (new Date(Date.UTC(y, m - 1, 1)).getUTCDay() + 6) % 7;
    const cells = [];
    for (let k = 0; k < lead; k++) cells.push(h("span", { "aria-hidden": "true" }));
    for (let d = 1; d <= n; d++) {
      const id = `${rng.calM}-${pad2(d)}`, r = IDXD[id];
      const lo = rng.pick || rng.from, hi = rng.pick || rng.to, ends = id === lo || id === hi, mid = lo && id > lo && id < hi;
      const far = rng.pick && Math.abs(Date.parse(id) - Date.parse(rng.pick)) / 864e5 + 1 > MAX_DAYS;   // a range is at most 31 days
      cells.push(r && far ? h("button", { type: "button", disabled: true, "aria-label": `${dayLong(id)}: more than ${MAX_DAYS} days from the first day` }, String(d), h("small", { text: n0(r.events) }))
        : r ? h("button", { type: "button", "data-day": id, class: (r.status === "open" ? "x-cp-open" : "") + (mid ? " x-cp-inr" : ""), "aria-pressed": String(!!ends),
        "aria-label": `${dayLong(id)}: ${n0(r.events)} passes${r.status === "open" ? ", still being re-screened" : ""}`, onclick: () => pickDay(id) }, String(d), h("small", { text: n0(r.events) }))
        : h("button", { type: "button", disabled: true, "aria-label": `${dayLong(id)}: no data` }, String(d), h("small", { text: " " })));
    }
    const mon = (dir) => { const t = new Date(Date.UTC(y, m - 1 + dir, 1)); rng.calM = t.toISOString().slice(0, 7); paintCal(); };
    cal.replaceChildren(
      h("div", { class: "x-cp-ch" }, h("button", { type: "button", class: "x-cp-cm", "aria-label": "Month before", disabled: rng.calM <= FIRST.slice(0, 7), onclick: () => mon(-1) }, "‹"),
        h("b", { text: `${["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"][m - 1]} ${y}` }),
        h("button", { type: "button", class: "x-cp-cm", "aria-label": "Month after", disabled: rng.calM >= LAST.slice(0, 7), onclick: () => mon(1) }, "›")),
      h("div", { class: "x-cp-cg" }, ...["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((w) => h("span", { class: "x-cp-cw", text: w })), ...cells),
      h("p", { class: "x-cp-cn", text: rng.pick ? `Now tap the last day, at most ${MAX_DAYS} days in all (the same day again for one day).` : "Tap the first day, then the last. Each day shows its number of passes; dashed: still being re-screened." }));
  }
  function pickDay(id) {
    if (!rng.pick) { rng.pick = id; paintCal(); const b = cal.querySelector(`button[data-day="${id}"]`); if (b) b.focus({ preventScroll: true }); return; }
    const a = rng.pick < id ? rng.pick : id, b = rng.pick < id ? id : rng.pick;
    rng.pick = null; setCal(false); showRange(a, b, "dates"); calBtn.focus({ preventScroll: true });
  }


  /* ---------------------------------------------------------------- the page */
  const board = h("div", { class: "x-cp-board", "data-view": "h" }, h("div", { class: "x-cp-viz" }, stage, band), picSlot, pairs);
  // Esc closes "More filters" first, then the pass picked, from anywhere in the picture, its filters or the replay
  const onEsc = (e) => { if (e.key !== "Escape") return; if (!root.isConnected) { document.removeEventListener("keydown", onEsc); return; }
    const a = document.activeElement, inside = board.contains(a) || bar.contains(a) || card.contains(a) || a === document.body;   // a repainted band leaves focus on the body
    if (!inside) return; if (!drawer.hidden) { setDrawer(false); railBtn.focus({ preventScroll: true }); } else if (st.sel) select(null); };
  document.addEventListener("keydown", onEsc);
  picSlot.append(card);
  bar.prepend(viewSw); bar.insertBefore(railBtn, cal); bar.insertBefore(drawer, cal);
  root.append(bar, board, listHead, table, more2, live);
  // the picture's two views; the globe (Cesium, a few MB) loads the first time it is asked for
  function setView(v) {
    st.view = v; board.dataset.view = v; S0.view = v; tip.hidden = true;
    viewSw.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === v)));
    hcv.hidden = v !== "h"; gl.hidden = v !== "g"; gwait.hidden = v !== "g" || S0.globeReady === true;
    if (v === "g") G.show(); else HP.paint();
    setUrl();
  }
  // the card above the picture: one note at a time, by press or by arrow key
  { const tabs = [...pageEl.querySelectorAll("#cp-fr [role=tab]")];
    const show = (b, focus) => { tabs.forEach((x) => { const on = x === b; x.setAttribute("aria-selected", String(on)); x.tabIndex = on ? 0 : -1; pageEl.querySelector("#" + x.getAttribute("aria-controls")).classList.toggle("x-on", on); shut(x, on); }); if (focus) b.focus(); };
    const longOf = (x) => pageEl.querySelector("#" + x.getAttribute("aria-controls") + " .x-cp-long"), moreOf = (x) => pageEl.querySelector("#" + x.getAttribute("aria-controls") + " [data-more]");
    const setLong = (x, open) => { const l = longOf(x), m = moreOf(x); if (!l) return; l.hidden = !open; m.setAttribute("aria-expanded", String(open)); m.textContent = open ? "Show less" : m.dataset.more; };
    const shut = (x, on) => { if (!on) setLong(x, false); };   // a longer read left open would hold the card tall
    tabs.forEach((b, i) => { setLong(b, false); b.addEventListener("click", () => show(b));
      b.addEventListener("keydown", (e) => { const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key]; if (to === undefined) return; e.preventDefault(); show(tabs[(to + tabs.length) % tabs.length], true); });
      const m = moreOf(b); if (m) { m.hidden = false; m.addEventListener("click", () => setLong(b, longOf(b).hidden)); } });
    const go = (el) => el.scrollIntoView({ block: "start", behavior: reduced() ? "auto" : "smooth" }), on = (id, fn) => { const b = pageEl.querySelector(id); if (b) { b.hidden = false; b.addEventListener("click", () => fn(b)); } };
    on("#cp-wreck", () => { resetFilters(); qIn.value = ""; st.wreck = true; if (st.sel) select(null); update(); go(board); });
    on("#cp-closest", () => { st.sort = { ...NEXT_SORT }; st.n = {}; paintSort(); resort(); go(listHead); });
    on("#cp-how", () => { const d = pageEl.querySelector("#cp-about"); if (d) d.open = true; });
    on("#cp-method", () => { const d = pageEl.querySelector("#cp-about"); if (d) d.open = true; });
    on("#cp-copy", async (b) => { const w = MODE.past ? `${MODE.head}, within ${cutTxt(THR)} of each other` : `${n0(doc.records.length)} pairs of objects predicted to pass within ${cutTxt(THR)} of each other in the ${doc.window_hours} hour${doc.window_hours === 1 ? "" : "s"} from ${fdt(doc.window_start)}`;
      try { await navigator.clipboard.writeText(`${w} (SatTrack screening of public orbits, not collision predictions). ${location.href}`); b.textContent = "Copied"; if (window.sattrackDid) window.sattrackDid("data_taken"); } catch (e) { b.textContent = "Couldn’t copy. Select the headline instead"; }
      setTimeout(() => { b.textContent = "Copy the headline with its source"; }, 2500); }); }
  const HP = makeHeight();
  const G = makeGlobe();
  earthTexture(root.dataset.cesium).then((tx) => { TEX = tx; RP.refresh(); HP.refresh(); }).catch((e) => console.warn("SatTrack close passes: the Earth picture for the replay did not load; drawing outlines instead", e));
  skyTexture().then((tx) => { SKY = tx; RP.refresh(); }).catch((e) => console.warn("SatTrack close passes: the sky for the replay did not load; a plain dark sky instead", e));
  lightsTexture().then((tx) => { LIGHTS = tx; RP.refresh(); }).catch((e) => console.warn("SatTrack close passes: the city lights for the replay did not load", e));
  paintSort(); update();
  if (new URL(location.href).searchParams.get("view") === "globe") setView("g");
  // a link from Events > Orbit changes > Orbit history (#sat-<SATCAT number>) opens that object's soonest pass
  { const m = location.hash.match(/^#sat-(\d+)$/); if (m) { const id = Number(m[1]), p = PASSES.filter((x) => x.a.id === id || x.b.id === id).sort((x, y) => x.t - y.t)[0];
    if (p) select(p); } }
  // a shared link to a past range (?days=YYYY-MM-DD..YYYY-MM-DD) opens on it
  { const m = (new URL(location.href).searchParams.get("days") || "").match(/^(\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2})$/);
    if (m && IDX.length && m[1] <= m[2]) { const b = m[2] > LAST ? LAST : m[2]; let a = m[1] < FIRST ? FIRST : m[1];
      if (a < dayAdd(b, -(MAX_DAYS - 1))) a = dayAdd(b, -(MAX_DAYS - 1)); if (a <= b) showRange(a, b, "dates"); } }
  S0.ready = true;
  const byI = (i) => PASSES.find((p) => p.i === i) || null;
  Object.assign(S0, { selectIndex: (i) => select(byI(i)), passInfo: (i) => { const p = byI(i); return p ? { tca: p.tca, vrel: p.vrel } : null; }, rows: () => S0.shown, replay: RP,
    history: () => ({ past: !!MODE.past, server: !!MODE.server, days: MODE.past ? MODE.days.slice() : [], loaded: MODE.past ? [...MODE.loaded] : [], pageGlobe: !!MODE.pageGlobe, onGlobe: G.shown.size, dots: G.dotsShown || 0, globeLine: S0.globeLine || null,
      filters: { pair: st.pair, fleet: st.fleet, wreck: st.wreck }, listed: PASSES.filter((p) => st.onPage && st.onPage.has(p.i)).map((p) => ({ i: p.i, k: p.k, tag: p.tag, dm: p.dm, day: p.day })) }),
    setFilter: (g, k, on) => { const inp = drawer.hidden ? null : drawer.querySelector(`fieldset[data-g="${g}"] input[data-k="${k}"]`); if (on === undefined) on = !st.f[g].has(k); if (on) st.f[g].add(k); else st.f[g].delete(k); update(); return !!inp; }, setPair: (k) => { st.pair = k; st.n = {}; update(); }, setView });

  /* ================================================================ the picture by height, over the Earth */
  // Across: latitude, the South Pole to the North Pole. Up: height above the ground, to scale from 0 to TOP km. The
  // ground is the Earth seen from the side with north to the right (the same Natural Earth picture as the replay's), so
  // every line of equal height bends with it. Its air is drawn 100 km deep on the same scale. The Earth's own size is not
  // to that scale (it would be 12,742 km across).
  function makeHeight() {
    const api = { paint() { if (!raf) raf = requestAnimationFrame(() => { raf = 0; draw(); }); }, refresh() { baseKey = ""; api.paint(); } };
    let raf = 0, base = null, baseKey = "", spots = [], geo = null;
    const font = (px, w = 400) => `${w} ${px}px ${token("--st-font", "sans-serif")}`;
    const MARKS = [[1200, "1,200 km", "OneWeb’s height"], [800, "800 km", "Where the wrecks are"], [480, "480 km", "Starlink’s height"]];
    function layout() {
      const W = hcv.clientWidth, H = hcv.clientHeight; if (!W || !H) return null;
      const ph = W < 620, L = ph ? 12 : 26, R = ph ? 12 : 158, mid = L + (W - L - R) / 2, half = (W - L - R) / 2;
      const deep = Math.round(H * (ph ? 0.2 : 0.21)), sag = Math.round(deep * 0.52);
      let hi = 1800; for (const p of PASSES) if (p.h > hi) hi = Math.ceil(p.h / 100) * 100;
      if (MODE.dots) for (const v of MODE.dots.h) if (v > hi) hi = Math.ceil(v / 100) * 100;
      const ground = (x) => { const u = (x - mid) / half; return H - deep + sag * u * u; }, up = (H - deep - 14) / hi;
      return { W, H, ph, L, R, mid, half, deep, hi, ground, X: (la) => mid + la / 90 * half, Y: (la, km) => ground(mid + la / 90 * half) - km * up, up };
    }
    function drawBase(q, d) {
      base = base || document.createElement("canvas"); base.width = Math.round(q.W * d); base.height = Math.round(q.H * d);
      const g = base.getContext("2d", { willReadFrequently: true }), bw = base.width, bh = base.height; g.fillStyle = token("--st-globe", "#020305"); g.fillRect(0, 0, bw, bh);
      // the ground: each pixel's place on the Earth. Down the picture is east, from 12° W at the skyline
      const y0 = Math.max(0, Math.floor((q.H - q.deep) * d) - 1), im = g.getImageData(0, y0, bw, bh - y0), px = im.data, R = 2.6 * q.deep, out = [0, 0, 0];
      for (let i = 0; i < bw; i++) {
        const x = (i + 0.5) / d, la0 = (x - q.mid) / q.half * 90, over = Math.abs(la0) > 90, la = over ? Math.sign(la0) * 180 - la0 : la0, gy = q.ground(x), sl = Math.sin(la * RAD), cl = Math.cos(la * RAD);
        const side = 1 - 0.45 * Math.min(1, Math.abs(la0) / 100) ** 2;
        for (let j = 0; j < bh - y0; j++) {
          const dep = (j + y0 + 0.5) / d - gy; if (dep < 0) continue;
          const lo = (-12 + Math.acos(Math.max(-1, 1 - dep / R)) / RAD + (over ? 180 : 0)) * RAD, k = (j * bw + i) * 4;
          if (TEX) earthColour(TEX, cl * Math.cos(lo), cl * Math.sin(lo), sl, out, 0); else { out[0] = 10; out[1] = 26; out[2] = 46; }
          const lit = (1.62 - 0.95 * Math.min(1, dep / (q.deep * 0.95))) * side, air = Math.exp(-dep / 7) * 0.55, a = Math.min(1, dep * d);
          px[k] = px[k] * (1 - a) + Math.min(255, out[0] * lit * (1 - air) + 120 * air) * a; px[k + 1] = px[k + 1] * (1 - a) + Math.min(255, out[1] * lit * (1 - air) + 175 * air) * a; px[k + 2] = px[k + 2] * (1 - a) + Math.min(255, out[2] * lit * (1 - air) + 250 * air) * a;
        }
      }
      g.putImageData(im, 0, y0); g.setTransform(d, 0, 0, d, 0, 0);
      const along = (km) => { g.beginPath(); for (let x = 0; x <= q.W; x += 6) { const y = q.ground(x) - km * q.up; if (x) g.lineTo(x, y); else g.moveTo(x, y); } };
      // the air: 100 km deep, brightest at the ground
      for (let km = 0; km < 100; km += 2) { along(km); g.lineWidth = 2 * q.up + 0.8; g.strokeStyle = `rgba(96,160,255,${(0.42 * (1 - km / 100) ** 2.2).toFixed(3)})`; g.stroke(); }
      for (const [km, t, note] of MARKS) {
        g.setLineDash([2, 5]); g.lineWidth = 1; g.strokeStyle = "rgba(170,185,208,.36)"; g.beginPath();
        const end = q.ph ? q.W - 6 : q.W - q.R + 14; for (let x = 6; x <= end; x += 6) { const y = q.ground(x) - km * q.up; if (x > 6) g.lineTo(x, y); else g.moveTo(x, y); } g.stroke(); g.setLineDash([]);
        if (q.ph) continue;
        const x = q.W - q.R + 22, y = q.ground(q.W - q.R + 14) - km * q.up; g.textAlign = "left"; g.textBaseline = "alphabetic";
        g.font = font(15, 600); g.fillStyle = token("--st-fg", "#fff"); g.fillText(t, x, y + 1); g.font = font(13); g.fillStyle = token("--st-muted", "#aaa"); g.fillText(note, x, y + 18);
      }
      g.textBaseline = "middle"; g.font = font(13, 600);
      for (const [la, t, al] of q.ph ? [[-90, "South Pole", "left"], [0, "Equator", "center"], [90, "North Pole", "right"]] : [[-90, "South Pole", "left"], [-33.9, "Cape Town", "center"], [0, "Equator", "center"], [51.5, "London", "center"], [90, "North Pole", "center"]]) {
        const x = la === -90 ? Math.max(6, q.X(la) - 14) : q.X(la), y = Math.min(q.H - 10, q.ground(q.X(la)) + 24), w = g.measureText(t).width;
        g.fillStyle = "rgba(5,8,14,.62)"; g.beginPath(); g.roundRect(al === "left" ? x - 5 : al === "right" ? x - w - 5 : x - w / 2 - 5, y - 10, w + 10, 20, 4); g.fill();
        g.fillStyle = token("--st-fg", "#fff"); g.textAlign = al; g.fillText(t, x, y + 0.5);
      }
    }
    function draw() {
      if (hcv.hidden || !hcv.isConnected) return; const q = geo = layout(); if (!q) return;
      const d = Math.min(2, devicePixelRatio || 1), k = [q.W, q.H, d, q.hi, !!TEX].join("|");
      if (hcv.width !== Math.round(q.W * d) || hcv.height !== Math.round(q.H * d)) { hcv.width = Math.round(q.W * d); hcv.height = Math.round(q.H * d); }
      if (k !== baseKey) { drawBase(q, d); baseKey = k; }
      const g = hcv.getContext("2d"); g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(base, 0, 0); g.setTransform(d, 0, 0, d, 0, 0);
      const dots = MODE.pageGlobe ? MODE.dots : null, C4 = [COL.pay, COL.rck, COL.deb, COL.unk]; spots = [];
      if (dots) { const r = dots.n > 8000 ? 1.2 : 1.7; g.globalAlpha = st.sel ? 0.12 : dots.n > 8000 ? 0.42 : 0.6;
        for (let c = 0; c < 4; c++) { g.fillStyle = C4[c]; for (let j = 0; j < dots.n; j++) if ((dots.ck[j] & 3) === c) g.fillRect(q.X(dots.lat[j]) - r / 2, q.Y(dots.lat[j], dots.h[j]) - r / 2, r, r); } }
      const list = MODE.pageGlobe ? PASSES.filter((p) => st.onPage && st.onPage.has(p.i)) : PASSES, arm = q.ph ? 4.2 : 5.4;
      const cross = (p, a, s, w) => { const x = q.X(p.lat), y = q.Y(p.lat, p.h); g.globalAlpha = a; g.lineWidth = w; [[p.az[0], p.ca], [p.az[1], p.cb]].forEach(([az, c]) => { const dx = Math.sin(az * RAD) * s, dy = Math.cos(az * RAD) * s; g.strokeStyle = COL[c]; g.beginPath(); g.moveTo(x - dy, y - dx); g.lineTo(x + dy, y + dx); g.stroke(); }); return [x, y]; };
      g.lineCap = "round"; const on = [];
      for (const p of list) if (MODE.server || match(p)) on.push(p); else cross(p, 0.09, arm, 1);
      for (const p of on) if (p !== st.sel) { const [x, y] = cross(p, st.sel ? 0.16 : p.past ? 0.5 : 0.95, arm, dots ? 1.8 : 1.5); spots.push({ p, x, y }); }
      if (st.sel) { const [x, y] = cross(st.sel, 1, 11, 2.6); spots.push({ p: st.sel, x, y });
        const t = `${n0(st.sel.h)} km up`; g.globalAlpha = 1; g.font = font(13, 600); const w = g.measureText(t).width, lx = Math.min(q.W - w - 10, x + 16); g.fillStyle = "rgba(5,8,14,.8)"; g.fillRect(lx - 5, y - 11, w + 10, 22); g.fillStyle = COL.gap; g.textAlign = "left"; g.textBaseline = "middle"; g.fillText(t, lx, y + 0.5); }
      g.globalAlpha = 1;
      if (q.ph) { g.textAlign = "right"; g.textBaseline = "middle"; g.font = font(12, 600); for (const [km, t, note] of MARKS) { const s2 = `${t}, ${km === 800 ? "wrecks" : note.replace("’s height", "")}`, w = g.measureText(s2).width, y = q.ground(q.W - 8) - km * q.up - 12; g.fillStyle = "rgba(5,8,14,.78)"; g.fillRect(q.W - w - 16, y - 9, w + 10, 18); g.fillStyle = COL.gap; g.fillText(s2, q.W - 11, y + 0.5); } }
      S0.height = { top: q.hi, crossings: on.length, dots: dots ? dots.n : 0, earth: !!TEX };
    }
    const near = (e) => { const r = hcv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; let best = null, bd = e.pointerType === "touch" ? 20 : 12; for (const q of spots) { const m = Math.hypot(q.x - x, q.y - y); if (m < bd) { bd = m; best = q; } } return best; };
    hcv.addEventListener("pointermove", (e) => { if (e.pointerType === "touch") return; const n = near(e); hcv.style.cursor = n ? "pointer" : ""; tip.hidden = !n; if (!n) return;
      tip.replaceChildren(h("b", { text: `${n.p.A} and ${n.p.B}` }), `${distTxt(n.p)}${n.p.E === null ? ", error not measured" : ` ±${kmTxt(n.p.E)}`}, ${n0(n.p.h)} km up`);
      tip.style.left = `${Math.max(6, Math.min(stage.clientWidth - tip.offsetWidth - 6, n.x + 14))}px`; tip.style.top = `${n.y > tip.offsetHeight + 18 ? n.y - tip.offsetHeight - 12 : n.y + 16}px`; });
    hcv.addEventListener("pointerleave", () => { tip.hidden = true; });
    hcv.addEventListener("click", (e) => { const n = near(e); if (n) select(n.p); else if (st.sel) select(null); });
    new ResizeObserver(() => api.paint()).observe(hcv);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => api.refresh());
    S0.spotOf = (i) => { const q = spots.find((x) => x.p.i === i), r = hcv.getBoundingClientRect(); return q ? { x: r.x + q.x, y: r.y + q.y } : null; };
    return api;
  }

  /* ================================================================ the Cesium globe with the crossing lines */
  function makeGlobe() {
    const api = { shown: new Set(), sel: null, dots: null, dotsShown: 0,
      select(p) { api.sel = p; api.apply && api.apply(); if (p && api.fly) api.fly(p); },
      setShown(set) { api.shown = set; api.apply && api.apply(); },
      setDots(d) { if (d === api.dots) return; api.dots = d || null; if (api.paintDots) api.paintDots(); },
      reset() { api.sel = null; api.shown = new Set(); api.dots = null; if (api.clear) api.clear(); if (api.paintDots) api.paintDots(); } };
    let begun = false;
    api.show = () => { if (!begun) { begun = true; begin(); } else if (api.apply) api.apply(); };
    function begin() {
    const level = webglLevel();
    if (!level) { gwait.textContent = "This browser can't draw the globe (it needs WebGL). The list below has the same passes."; S0.globeError = "no WebGL"; console.error("SatTrack close passes: no WebGL in this browser"); return; }
    const start = () => startCesium(api, level).catch((e) => {
      S0.globeError = String(e && e.message || e);
      console.error("SatTrack close passes: the globe could not start", e);
      gl.replaceChildren();
      gwait.replaceChildren(h("p", { text: "The globe could not load. The list below has the same passes." }),
        h("p", { class: "x-cp-gwhy", text: `What went wrong: ${S0.globeError}` }),
        h("button", { type: "button", class: "x-cp-btn", onclick: () => { gwait.replaceChildren(h("p", { text: "Loading the globe…" })); S0.globeError = null; start(); } }, "Try again"));
      gwait.hidden = st.view !== "g";
    });
    start();
    }
    return api;
  }
  function tickImage(col) {
    const c = document.createElement("canvas"), sz = 40, g = c.getContext("2d"); c.width = c.height = sz;
    g.lineCap = "round";
    const draw = (w, s) => { g.beginPath(); g.moveTo(sz / 2, 4); g.lineTo(sz / 2, sz - 4); g.lineWidth = w; g.strokeStyle = s; g.stroke(); };
    draw(4.8 + 3, "rgba(2,3,5,0.85)"); draw(4.8, col);
    return c;
  }
  async function startCesium(api, level) {
    const base = root.dataset.cesium;
    if (!base) throw new Error("no Cesium address");
    window.CESIUM_BASE_URL = base;
    if (!document.getElementById("sattrack-cesium-css")) document.head.append(Object.assign(document.createElement("link"), { id: "sattrack-cesium-css", rel: "stylesheet", href: `${base}Widgets/CesiumWidget/CesiumWidget.css` }));
    const n = api.tries || 0; api.tries = n + 1;
    const C = await import(`${base}index.js${n ? `?retry=${n}` : ""}`);   // a failed module fetch stays failed for its address
    if (!root.isConnected) return;
    const widget = new C.CesiumWidget(gl, {
      baseLayer: C.ImageryLayer.fromProviderAsync(C.TileMapServiceImageryProvider.fromUrl(C.buildModuleUrl("Assets/Textures/NaturalEarthII"))),
      skyBox: false, creditContainer: document.createElement("div"), shouldAnimate: false, showRenderLoopErrors: false, msaaSamples: 1,
      contextOptions: { requestWebgl1: level < 2 } });
    widget.scene.renderError.addEventListener((sc, err) => console.error("SatTrack close passes: the globe stopped drawing", err));
    const scene = widget.scene, camera = scene.camera;
    scene.requestRenderMode = true; scene.maximumRenderTimeChange = Infinity;
    scene.globe.baseColor = C.Color.fromCssColorString(token("--st-globe-base", "#0c1016"));
    scene.globe.showGroundAtmosphere = false;
    if (scene.skyAtmosphere) scene.skyAtmosphere.show = false;
    const darken = (layer) => Object.assign(layer, EARTH_LOOK);
    for (let i = 0; i < scene.imageryLayers.length; i++) darken(scene.imageryLayers.get(i));
    scene.imageryLayers.layerAdded.addEventListener(darken);
    widget.clock.currentTime = C.JulianDate.fromDate(new Date());
    scene.globe.enableLighting = true;
    scene.globe.lightingFadeOutDistance = -NIGHT_SHADE * 1e13; scene.globe.lightingFadeInDistance = (1 - NIGHT_SHADE) * 1e13;
    // The tracker's sky, Sun and city lights (globe_look.js); drawn in software, fewer pixels and no Sun bloom, as there
    S0.webgl = webglRenderer(scene); S0.softwareDrawing = softwareRenderer(S0.webgl);
    if (S0.softwareDrawing) { widget.resolutionScale = SOFTWARE_RESOLUTION_SCALE; scene.sunBloom = false; }
    try { scene.sun = new C.Sun(); scene.sun.show = true; S0.sunShown = true; } catch (e) { S0.sunShown = false; /* the globe works without it */ }
    try { scene.skyBox = makeSkyBox(C, narrowScreen() ? "nasa-1k" : "nasa-2k"); scene.skyBox.show = true; S0.skyShown = true; }
    catch (e) { scene.skyBox = undefined; S0.skyShown = false; S0.skyError = String(e); }
    try { addSeaIce(C, scene, () => { S0.iceReady = true; }, (e) => { S0.iceError = String(e); }); } catch (e) { S0.iceError = String(e); }
    try { S0.lightsFile = addCityLights(C, scene, () => { S0.lightsReady = true; }, (e) => { S0.lightsError = String(e); }).file; }
    catch (e) { S0.lightsError = String(e); }
    // the tracker's Moon (three times its true size) and its soft blue rim of air (owner, 17 Dec 2026)
    try { addMoon(C, scene, (e) => { S0.moonError = String(e); }); S0.moonShown = true; } catch (e) { S0.moonShown = false; S0.moonError = String(e); }
    try { S0.rimStage = addRim(C, scene); S0.rimShown = true; } catch (e) { S0.rimShown = false; S0.rimError = String(e); }
    // the sky's pictures arrive after this: draw again a few times so they appear without a nudge
    [300, 1000, 2500, 5000].forEach((ms) => setTimeout(() => { if (!widget.isDestroyed()) scene.requestRender(); }, ms));
    const ctl2 = scene.screenSpaceCameraController;
    ctl2.enableTilt = false; ctl2.enableLook = false; ctl2.enableTranslate = false;
    ctl2.minimumZoomDistance = 3e5; ctl2.maximumZoomDistance = 6e7;

    // every matching pass of a long range as a small, half-clear dot at its real height, as the crossings are,
    // so a busy region reads denser; coloured by the second object of the pair (the satellite is first, so this is the
    // debris or rocket body when there is one); not pickable (the listed passes are the crossings)
    const dotsC = scene.primitives.add(new C.PointPrimitiveCollection());
    const DOTC = [COL.pay, COL.rck, COL.deb, COL.unk].map((c) => C.Color.fromCssColorString(c));
    let dotsDim = null;
    const dimDots = () => { const dim = !!api.sel; if (dim === dotsDim) return; dotsDim = dim;
      const a = dim ? 0.15 : 0.5;
      for (let j = 0; j < dotsC.length; j++) { const pt = dotsC.get(j); pt.color = DOTC[pt._ck & 3].withAlpha(a); } };
    api.paintDots = () => {
      dotsC.removeAll(); dotsDim = null;
      const d = api.dots, sc = new C.Cartesian3();
      if (d) for (let j = 0; j < d.n; j++) {
        const k = d.ck[j];
        const pt = dotsC.add({ position: C.Cartesian3.fromDegrees(d.lon[j], d.lat[j], d.h[j] * 1000, undefined, sc), pixelSize: 2, color: DOTC[k & 3] });
        pt._ck = k;
      }
      api.dotsShown = d ? d.n : 0; S0.dotsLayer = dotsC; dimDots(); scene.requestRender();
    };
    // two billboards per pass, each one object's line, turned to its direction over the ground (aligned to local north)
    const bbs = scene.primitives.add(new C.BillboardCollection());
    const ring = scene.primitives.add(new C.BillboardCollection());
    const IMG = { pay: tickImage(COL.pay), rck: tickImage(COL.rck), deb: tickImage(COL.deb), unk: tickImage(COL.unk) };
    const rc = document.createElement("canvas"); rc.width = rc.height = 44; { const g = rc.getContext("2d"); g.setLineDash([4, 3]); g.lineWidth = 1.6; g.strokeStyle = "#ffffff"; g.beginPath(); g.arc(22, 22, 18, 0, TAU); g.stroke(); }
    const selRing = ring.add({ image: rc, show: false, disableDepthTestDistance: 0 });
    // Two billboards per pass, made when the pass is first shown: a long past range draws crossings only for the passes
    // listed (the rest are the dots above), and choosing another range clears them
    const M = new Map();
    const ensure = (p) => {
      if (M.has(p.i)) return;
      const pos = C.Cartesian3.fromDegrees(p.lon, p.lat, p.h * 1000);
      const up = C.Cartesian3.normalize(pos, new C.Cartesian3());
      const north = C.Cartesian3.normalize(C.Cartesian3.cross(C.Cartesian3.cross(up, C.Cartesian3.UNIT_Z, new C.Cartesian3()), up, new C.Cartesian3()), new C.Cartesian3());
      const mk = (az, k) => bbs.add({ position: pos, image: IMG[k], id: p.i, alignedAxis: north, rotation: -az * RAD, scale: 0.5, show: false });
      M.set(p.i, { p, pos, ta: mk(p.az[0], p.ca), tb: mk(p.az[1], p.cb) });
    };
    api.clear = () => { bbs.removeAll(); M.clear(); selRing.show = false; scene.requestRender(); };
    api.apply = () => {
      for (const p of PASSES.filter((x) => api.shown.has(x.i) && !M.has(x.i)).sort((x, y) => (y.past - x.past) || (y.miss - x.miss))) ensure(p);   // past first, so upcoming passes sit on top
      if (api.sel) ensure(api.sel);
      const dense = api.shown.size > 300;
      for (const m of M.values()) {
        const on = api.shown.has(m.p.i), sel = api.sel === m.p, dim = api.sel && !sel, a = sel ? 1 : (m.p.past ? 0.42 : 1) * (dim ? 0.45 : 1), sc = (dense ? 0.42 : 0.52) * (sel ? 1.35 : 1);
        for (const t of [m.ta, m.tb]) { t.show = on || sel; t.color = C.Color.WHITE.withAlpha(a); t.scale = sc; }
      }
      const s = api.sel && M.get(api.sel.i);
      selRing.show = !!s; if (s) selRing.position = s.pos;
      dimDots();
      scene.requestRender();
    };
    api.paintDots(); api.apply();
    const farNow = () => { const w = scene.canvas.clientWidth || 1, hh = scene.canvas.clientHeight || 1, half = Math.atan(Math.tan(Math.PI / 6) * Math.min(w, hh) / Math.max(w, hh)); return 6378137 / Math.sin(Math.atan(0.8 * Math.tan(half))); };
    const viewOver = (lon, lat, distance) => ({ destination: C.Cartesian3.multiplyByScalar(C.Cartesian3.normalize(C.Cartesian3.fromDegrees(lon, lat), new C.Cartesian3()), distance, new C.Cartesian3()), orientation: { heading: 0, pitch: -Math.PI / 2, roll: 0 } });
    const lookAt = (lon, lat, s, distance) => { camera.cancelFlight(); const v = viewOver(lon, lat, distance || farNow()); if (!s || reduced()) { camera.setView(v); scene.requestRender(); } else camera.flyTo({ ...v, duration: s }); };
    // opens on the sunlit side, a little before local noon, so the day and the night edge both show
    { const s0 = sunAndTurn(Date.now()), sl = (Math.atan2(s0.sun[1], s0.sun[0]) - s0.turn) / RAD; lookAt(((sl - 30 + 540) % 360 + 360) % 360 - 180, 15, 0); }
    // a light zoom: the pair centred, still showing where on Earth it is
    api.fly = (p) => lookAt(p.lon, p.lat, 0.7, Math.min(C.Cartesian3.magnitude(camera.positionWC), farNow() * 0.75));
    const handler = new C.ScreenSpaceEventHandler(scene.canvas);
    // the dots are left out of picking (hidden for the pick only), so a crowd of them never hides a crossing
    const pickAt = (pos) => { const was = dotsC.show; dotsC.show = false; let picks; try { picks = scene.drillPick(pos, 4, 10, 10); } finally { dotsC.show = was; }
      const hit = picks.find((o) => o && o.collection === bbs && M.has(o.id) && (M.get(o.id).ta.show)); return hit ? M.get(hit.id).p : null; };
    handler.setInputAction((c) => { const p = pickAt(c.position); if (p) select(p); }, C.ScreenSpaceEventType.LEFT_CLICK);
    let hoverT = 0;
    handler.setInputAction((mv) => { if (hoverT) return; hoverT = setTimeout(() => { hoverT = 0; if (!widget.isDestroyed()) scene.canvas.style.cursor = pickAt(mv.endPosition) ? "pointer" : ""; }, 80); }, C.ScreenSpaceEventType.MOUSE_MOVE);
    S0.globeReady = true; gwait.hidden = true; if (api.sel) api.fly(api.sel);
    const gone = setInterval(() => { if (root.isConnected) return; clearInterval(gone); if (!handler.isDestroyed()) handler.destroy(); if (!widget.isDestroyed()) widget.destroy(); S0.ready = false; }, 1000);
    Object.assign(S0, { globeReady: true, scene,
      screenOf: (i) => { const m = M.get(i); if (!m) return null; const w = C.SceneTransforms.worldToWindowCoordinates(scene, m.pos), b = scene.canvas.getBoundingClientRect(); return w ? { x: b.x + w.x, y: b.y + w.y } : null; } });
  }

  /* ================================================================ the replay, to scale */
  // Geometry: a local frame (east, north, up, km) centred between the two objects at their closest moment. Each object
  // is moved from its Earth-fixed position and velocity under gravity, the Earth's turning (Coriolis and centrifugal)
  // with RK4 at 0.5 s steps, then read off by cubic interpolation.
  function track(r0, v0) {
    const acc = (r, v) => { const R = vlen(r), g = vmul(r, -MU / (R * R * R)), w = [0, 0, OMEGA], cor = vmul(vcross(w, v), -2), cen = vmul(vcross(w, vcross(w, r)), -1); return vadd(g, vadd(cor, cen)); };
    const dt = 0.5, n = Math.round(SPAN / dt);
    const run = (sgn) => { const out = [[r0, v0]]; let r = r0, v = v0; const d = dt * sgn;
      for (let i = 0; i < n; i++) {
        const k1v = acc(r, v), k1r = v, k2v = acc(vadd(r, vmul(k1r, d / 2)), vadd(v, vmul(k1v, d / 2))), k2r = vadd(v, vmul(k1v, d / 2));
        const k3v = acc(vadd(r, vmul(k2r, d / 2)), vadd(v, vmul(k2v, d / 2))), k3r = vadd(v, vmul(k2v, d / 2));
        const k4v = acc(vadd(r, vmul(k3r, d)), vadd(v, vmul(k3v, d))), k4r = vadd(v, vmul(k3v, d));
        r = vadd(r, vmul(vadd(vadd(k1r, vmul(k2r, 2)), vadd(vmul(k3r, 2), k4r)), d / 6)); v = vadd(v, vmul(vadd(vadd(k1v, vmul(k2v, 2)), vadd(vmul(k3v, 2), k4v)), d / 6));
        out.push([r, v]);
      } return out; };
    const fw = run(1), bw = run(-1);
    return (t) => {   // cubic Hermite between samples; exact at t = 0
      t = Math.max(-SPAN, Math.min(SPAN, t));
      const L = t >= 0 ? fw : bw, u = Math.abs(t) / dt, i = Math.min(L.length - 2, Math.floor(u)), s = u - i, sg = t >= 0 ? 1 : -1;
      const [p0, m0] = L[i], [p1, m1] = L[i + 1], h00 = 2 * s ** 3 - 3 * s * s + 1, h10 = s ** 3 - 2 * s * s + s, h01 = -2 * s ** 3 + 3 * s * s, h11 = s ** 3 - s * s;
      return vadd(vadd(vmul(p0, h00), vmul(m0, h10 * dt * sg)), vadd(vmul(p1, h01), vmul(m1, h11 * dt * sg)));
    };
  }
  function encounter(p) {
    if (p._enc) return p._enc;
    const ta = track(p.a.pos, p.a.vel), tb = track(p.b.pos, p.b.vel);
    const M0 = vmul(vadd(p.a.pos, p.b.pos), 0.5), R0 = vlen(M0), lat0 = Math.asin(M0[2] / R0) / RAD, lon0 = Math.atan2(M0[1], M0[0]) / RAD;
    const la = lat0 * RAD, lo = lon0 * RAD;
    const B = { e: [-Math.sin(lo), Math.cos(lo), 0], n: [-Math.sin(la) * Math.cos(lo), -Math.sin(la) * Math.sin(lo), Math.cos(la)], u: [Math.cos(la) * Math.cos(lo), Math.cos(la) * Math.sin(lo), Math.sin(la)] };
    const toLocal = (X) => { const d = vsub(X, M0); return [vdot(d, B.e), vdot(d, B.n), vdot(d, B.u)]; };
    const fromLocal = (q) => { const X = vadd(M0, vadd(vmul(B.e, q[0]), vadd(vmul(B.n, q[1]), vmul(B.u, q[2])))); return [Math.atan2(X[1], X[0]) / RAD, Math.asin(X[2] / vlen(X)) / RAD]; };
    const cache = (f) => { const m = new Map(); return (t) => { const k = Math.round(t * 1e5); let v = m.get(k); if (!v) { v = toLocal(f(t)); if (m.size > 4000) m.clear(); m.set(k, v); } return v; }; };
    const pa = cache(ta), pb = cache(tb);
    const d = (t) => vlen(vsub(pb(t), pa(t)));
    // the Sun at the closest moment, Earth-fixed (for day and night) and the Earth's turn (for the sky)
    const st0 = sunAndTurn(p.t), ct = Math.cos(st0.turn), sn = Math.sin(st0.turn), sI = st0.sun;
    const sunE = [ct * sI[0] + sn * sI[1], -sn * sI[0] + ct * sI[1], sI[2]];
    const cg = { pa, pb, d, toLocal, fromLocal, B, C: toLocal([0, 0, 0]), h0: R0 - RE, lat0, lon0, sunE, sunI: sI, turn: st0.turn };
    cg.tracks = () => cg._tr || (cg._tr = [pa, pb].map((f) => { const ln = []; for (let t = -SPAN; t <= SPAN; t += 6) ln.push(fromLocal(f(t))); return ln; }));
    cg.land = () => cg._land || (cg._land = LAND.map((rings) => rings.map((r) => r.map((q) => toLocal(ecef(q[1], q[0], RE))))));
    cg.grat = () => { if (cg._grat) return cg._grat; const L = [];
      for (let lon = -180; lon < 180; lon += 10) { const ln = []; for (let lat = -80; lat <= 80; lat += 2) ln.push(toLocal(ecef(lat, lon, RE))); L.push(ln); }
      for (let lat = -80; lat <= 80; lat += 10) { const ln = []; for (let lon = -180; lon <= 180; lon += 2) ln.push(toLocal(ecef(lat, lon, RE))); L.push(ln); }
      return (cg._grat = L); };
    return (p._enc = cg);
  }
  function replay() {
    const cv = h("canvas", { role: "img", tabindex: 0 }), el = h("div", { class: "x-cp-replay" }, cv);
    let names = {}, namesKey = "", lab = null, labKey = "", p = null, cg = null, t = 0, yaw = 0, pitch = 14 * RAD, yaw0 = 0, pitch0 = 14 * RAD, Dnear = 5, W = 0, H = 0, bg = null, tiny = null, bgKey = "", playing = false, raf = 0, last = 0, r0 = 0.01, Tp = 3, slow = true, viewPending = false, drag = null;
    const dprOf = () => Math.min(2, devicePixelRatio || 1);
    const cl = (k) => k === "a" ? COL[p.ca] : k === "b" ? COL[p.cb] : COL.gap;
    // How much of each path is drawn (owner, 18 Dec 2026: "why is there a right angle in the orbit paths?"). The paths
    // used to run the whole ±SPAN (±120 s: about 900 km each way, curving about 60 km down around the Earth) while the
    // camera sits within a kilometre or so of the closest point (Dnear). Seen nearly end-on, a path's far end lies by
    // its vanishing point: there its screen length shrinks like Dnear / range while the arc's sideways bend grows like
    // range / (2 x Earth radius), so beyond a range of about sqrt(2 x Dnear x Earth radius) the far end folds back into
    // a sharp hook (and a short "tick" past a dot). True perspective, but it reads as a kink. Each path is drawn out to
    // a fifth of that squared range (sqrt(0.4 x Dnear x Earth radius), as a time at 7.8 km/s), never less than the
    // replay's own ±3 s plus a second and never more than 15 s; every segment stays on the computed path.
    let pathTs = [], PATH_SPAN = 0;
    const setPathSpan = () => { PATH_SPAN = Math.max(Tp + 1, Math.min(15, Math.sqrt(0.4 * Dnear * RE) / 7.8)); pathTs = [];
      for (let s = -PATH_SPAN; s <= PATH_SPAN + 1e-9; s += PATH_SPAN / 60) pathTs.push(s); S0.replayPathSpan = PATH_SPAN; };
    function camera(yawV = yaw, pitchV = pitch) {
      const dir = [Math.cos(pitchV) * Math.cos(yawV), Math.cos(pitchV) * Math.sin(yawV), Math.sin(pitchV)], pos = vmul(dir, Dnear), f = vmul(dir, -1), r = vunit(vcross(f, [0, 0, 1])), u = vcross(r, f);
      return { pos, f, r, u, D: Dnear, F: (H / 2) / Math.tan(25 * RAD), cx: W / 2, cy: H * 0.4 };
    }
    const prj = (c, q2) => { const v = vsub(q2, c.pos), z = vdot(v, c.f); return [c.cx + c.F * vdot(v, c.r) / z, c.cy - c.F * vdot(v, c.u) / z, z]; };
    function earthBg(g, c) {
      const Cc = cg.C, o = vsub(c.pos, Cc), dc = vlen(o), nrm = vmul(o, 1 / dc), hp = RE * RE / dc, K = dc * dc - RE * RE, orr = vdot(o, c.r), near = 1;
      g.fillStyle = "#020305"; g.fillRect(0, 0, W, H);
      if (TEX) {   // the Earth picture: each pixel's line of sight met with the Earth (coarser while the view is dragged)
        const stp = drag ? 2 : 1, tw = Math.ceil(W / stp), th = Math.ceil(H / stp), Bq = cg.B;
        // day and night as on the globe (NIGHT_SHADE: the night side at nightLevel of the day side), the tracker's city
        // lights on the night side, and the sky (stars, the Milky Way, the Sun) behind, turned with the Earth
        const sE = cg.sunE, sI = cg.sunI, cT = Math.cos(cg.turn), sT = Math.sin(cg.turn), night = nightLevel(NIGHT_SHADE), SUNR = Math.cos(0.267 * RAD);
        const sky = (i3, j3, k3, k) => {   // a line of sight (Earth-fixed) that meets nothing
          const ln = Math.hypot(i3, j3, k3), xI = (cT * i3 - sT * j3) / ln, yI = (sT * i3 + cT * j3) / ln, zI = k3 / ln;
          if (SKY) skyColour(SKY, xI, yI, zI, px, k); else { px[k] = 2; px[k + 1] = 3; px[k + 2] = 5; }
          const cs = xI * sI[0] + yI * sI[1] + zI * sI[2];
          if (cs > 0.995) { const a = cs >= SUNR ? 1 : Math.exp(-Math.acos(Math.min(1, cs)) / 0.012) * 0.85;   // the Sun's disc and a soft glow
            px[k] += (255 - px[k]) * a; px[k + 1] += (250 - px[k + 1]) * a; px[k + 2] += (235 - px[k + 2]) * a; }
        };
        let litPx = 0;
        if (!tiny) tiny = document.createElement("canvas"); if (tiny.width !== tw || tiny.height !== th) { tiny.width = tw; tiny.height = th; }
        const tg = tiny.getContext("2d"), img = tg.createImageData(tw, th), px = img.data;
        for (let j = 0; j < th; j++) for (let i = 0; i < tw; i++) {
          const x = (i + 0.5) * stp - c.cx, y = c.cy - (j + 0.5) * stp, k = (j * tw + i) * 4;
          const d0 = c.f[0] * c.F + c.r[0] * x + c.u[0] * y, d1 = c.f[1] * c.F + c.r[1] * x + c.u[1] * y, d2 = c.f[2] * c.F + c.r[2] * x + c.u[2] * y;
          const a = d0 * d0 + d1 * d1 + d2 * d2, b = 2 * (o[0] * d0 + o[1] * d1 + o[2] * d2), disc = b * b - 4 * a * K;
          px[k + 3] = 255;
          const tt = disc < 0 ? -1 : (-b - Math.sqrt(disc)) / (2 * a);
          if (tt <= 0) { sky(Bq.e[0] * d0 + Bq.n[0] * d1 + Bq.u[0] * d2, Bq.e[1] * d0 + Bq.n[1] * d1 + Bq.u[1] * d2, Bq.e[2] * d0 + Bq.n[2] * d1 + Bq.u[2] * d2, k); continue; }
          const q0 = o[0] + d0 * tt, q1 = o[1] + d1 * tt, q2 = o[2] + d2 * tt;
          const ex = (Bq.e[0] * q0 + Bq.n[0] * q1 + Bq.u[0] * q2) / RE, ey = (Bq.e[1] * q0 + Bq.n[1] * q1 + Bq.u[1] * q2) / RE, ez = (Bq.e[2] * q0 + Bq.n[2] * q1 + Bq.u[2] * q2) / RE;
          earthColour(TEX, ex, ey, ez, px, k);
          const sd = ex * sE[0] + ey * sE[1] + ez * sE[2], day = Math.min(1, Math.max(0, (sd + 0.05) / 0.2)), dark = 1 - day;   // a soft line between day and night
          const shade = night + (1 - night) * day;
          px[k] *= shade; px[k + 1] *= shade; px[k + 2] *= shade;
          if (LIGHTS && dark > 0) {   // city lights, on the night side only (alpha: where there are lights)
            const lon = Math.atan2(ey, ex), lat = Math.asin(Math.max(-1, Math.min(1, ez)));
            // bilinear between the picture's pixels (20 km each), so up close a city is a soft glow, not blocks
            const LW = LIGHTS.w, LH = LIGHTS.h, LD = LIGHTS.d, fx = (lon + Math.PI) / TAU * LW - 0.5, fy = Math.max(0, Math.min(LH - 1.001, (Math.PI / 2 - lat) / Math.PI * LH - 0.5));
            const x0 = Math.floor(fx), y0 = Math.floor(fy), ax = fx - x0, ay = fy - y0, xa = ((x0 % LW) + LW) % LW, xb = (xa + 1) % LW;
            const q00 = (y0 * LW + xa) * 4, q01 = (y0 * LW + xb) * 4, q10 = ((y0 + 1) * LW + xa) * 4, q11 = ((y0 + 1) * LW + xb) * 4;
            const w00 = (1 - ax) * (1 - ay) * LD[q00 + 3], w01 = ax * (1 - ay) * LD[q01 + 3], w10 = (1 - ax) * ay * LD[q10 + 3], w11 = ax * ay * LD[q11 + 3];
            const al = (w00 + w01 + w10 + w11) / 255 * dark;   // premultiplied by each pixel's alpha (where there are lights)
            if (al > 0.02) { litPx++; const sc = dark / 255;
              for (let ch = 0; ch < 3; ch++) px[k + ch] = Math.min(255, px[k + ch] + (LD[q00 + ch] * w00 + LD[q01 + ch] * w01 + LD[q10 + ch] * w10 + LD[q11 + ch] * w11) * sc); }
          }
        }
        S0.replayLook = { sky: !!SKY, lights: !!LIGHTS, litPixels: litPx, sunHeight: vdot(vunit(vsub([0, 0, 0], cg.C)), [vdot(sE, Bq.e), vdot(sE, Bq.n), vdot(sE, Bq.u)]) };   // sunHeight: the Sun's sine-height over the pass (below 0: night)
        tg.putImageData(img, 0, 0); g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high"; g.drawImage(tiny, 0, 0, W, H);
      }
      g.fillStyle = "#0b1a2e";   // without the picture, the ocean: for each row, the stretch where the line of sight meets the Earth
      if (!TEX) for (let y = 0; y < H; y++) { const A = vadd(vmul(c.f, c.F), vmul(c.u, c.cy - y - 0.5)), oA = vdot(o, A), AA = vdot(A, A), a = orr * orr - K, b = 2 * oA * orr, cc = oA * oA - AA * K, xs = [-c.cx, W - c.cx];
        if (Math.abs(a) > 1e-9) { const disc = b * b - 4 * a * cc; if (disc > 0) { const s = Math.sqrt(disc); xs.push((-b - s) / (2 * a), (-b + s) / (2 * a)); } } else if (Math.abs(b) > 1e-12) xs.push(-cc / b);
        const pts = xs.filter((x) => x >= -c.cx && x <= W - c.cx).sort((x, y2) => x - y2);
        for (let i = 0; i + 1 < pts.length; i++) { const xm = (pts[i] + pts[i + 1]) / 2; if (a * xm * xm + b * xm + cc >= 0 && oA + xm * orr < 0) g.fillRect(c.cx + pts[i], y, pts[i + 1] - pts[i], 1.05); } }
      const Hc = vadd(Cc, vmul(nrm, hp)), Rh = Math.sqrt(Math.max(0, RE * RE - hp * hp)), seen = (q2) => vdot(vsub(q2, Cc), nrm) >= hp;
      const arc = (p1, p2, out) => { const a = vunit(vsub(p1, Hc)), b = vunit(vsub(p2, Hc)), ang = Math.acos(Math.max(-1, Math.min(1, vdot(a, b)))); if (ang < 0.03) return; const n = Math.ceil(ang / 0.06), sn = Math.sin(ang);
        for (let i = 1; i < n; i++) { const w = i / n; out.push(vadd(Hc, vmul(vadd(vmul(a, Math.sin((1 - w) * ang) / sn), vmul(b, Math.sin(w * ang) / sn)), Rh))); } };
      const cap = (ringPts) => { const n = ringPts.length, vis = ringPts.map(seen), i0 = vis.indexOf(true); if (i0 < 0) return null; if (!vis.includes(false)) return ringPts; const out = []; let pend = null;
        for (let k = 0; k < n; k++) { const a = ringPts[(i0 + k) % n], b = ringPts[(i0 + k + 1) % n], va = vis[(i0 + k) % n], vb = vis[(i0 + k + 1) % n]; if (va) out.push(a);
          if (va !== vb) { const da = vdot(vsub(a, Cc), nrm), db = vdot(vsub(b, Cc), nrm), s = (hp - da) / (db - da), I = vadd(Cc, vmul(vunit(vsub(vadd(a, vmul(vsub(b, a), s)), Cc)), RE)); if (va) { out.push(I); pend = I; } else { if (pend) arc(pend, I, out); out.push(I); pend = null; } } }
        return out; };
      const nearClip = (poly) => { const out = [], zf = (q2) => vdot(vsub(q2, c.pos), c.f) - near; for (let i = 0; i < poly.length; i++) { const a = poly[i], b = poly[(i + 1) % poly.length], za = zf(a), zb = zf(b); if (za >= 0) out.push(a); if ((za >= 0) !== (zb >= 0)) out.push(vadd(a, vmul(vsub(b, a), za / (za - zb)))); } return out; };
      g.fillStyle = "#2c3a4c"; g.strokeStyle = "rgba(160,180,205,.45)"; g.lineWidth = 0.7;
      if (!TEX) for (const rings of cg.land()) { g.beginPath(); let any = false;
        for (const rr of rings) { let poly = cap(rr); if (!poly || poly.length < 3) continue; poly = nearClip(poly); if (poly.length < 3) continue; any = true; poly.forEach((q2, i) => { const s = prj(c, q2); if (i) g.lineTo(s[0], s[1]); else g.moveTo(s[0], s[1]); }); g.closePath(); }
        if (any) { g.fill("evenodd"); g.stroke(); } }
      const lines = (set, style, lw) => { g.strokeStyle = style; g.lineWidth = lw; g.beginPath(); for (const ln of set) { let on = false; for (const q2 of ln) { const ok = seen(q2) && vdot(vsub(q2, c.pos), c.f) > near; if (ok) { const s = prj(c, q2); if (on) g.lineTo(s[0], s[1]); else g.moveTo(s[0], s[1]); } on = ok; } } g.stroke(); };
      if (!TEX) lines(cg.grat(), "rgba(160,180,205,.13)", 0.6);
      const b1 = vunit(vcross(nrm, Math.abs(nrm[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0])), b2 = vcross(nrm, b1), limb = []; for (let i = 0; i <= 180; i++) { const a = i / 180 * TAU; limb.push(vadd(Hc, vadd(vmul(b1, Rh * Math.cos(a)), vmul(b2, Rh * Math.sin(a))))); }
      g.strokeStyle = "rgba(120,170,255,.7)"; g.lineWidth = 1.6; g.beginPath(); let on = false; for (const q2 of limb) { const ok = vdot(vsub(q2, c.pos), c.f) > near; if (ok) { const s = prj(c, q2); if (on) g.lineTo(s[0], s[1]); else g.moveTo(s[0], s[1]); } on = ok; } g.stroke();
      [cg.pa, cg.pb].forEach((f, i) => lines([pathTs.map((s) => vadd(Cc, vmul(vunit(vsub(f(s), Cc)), RE)))], (i ? cl("b") : cl("a")) + "59", 1.2));
    }
    // The opening view, worked out from the two objects' positions and motion alone (no randomness): the gap between
    // them close to upright on screen but leaning (about 15 degrees off vertical), seen nearly side-on, the two paths
    // clearly apart on screen, and the Earth in the lower part of the picture.
    function bestView() {
      const keepW = W, keepH = H; W = 400; H = 280;   // judged on a fixed frame, so the answer depends on the pass alone
      try {
        const a0 = cg.pa(0), b0 = cg.pb(0), g3 = vsub(b0, a0), gl3 = vlen(g3) || 1e-9;
        const da = vunit(vsub(cg.pa(0.05), cg.pa(-0.05))), db = vunit(vsub(cg.pb(0.05), cg.pb(-0.05))), arm = Math.max(gl3, 0.05);
        const sang = (c, q2, dir) => { const A = prj(c, q2), B2 = prj(c, vadd(q2, vmul(dir, arm))); return Math.atan2(B2[1] - A[1], B2[0] - A[0]); };
        const apart = (x, y) => { const d = Math.abs(x - y) % Math.PI; return Math.min(d, Math.PI - d) / RAD; };
        let best = null;
        for (let pd = 8; pd <= 72; pd += 4) for (let yd = 0; yd < 360; yd += 4) {
          const c = camera(yd * RAD, pd * RAD), A = prj(c, a0), Bp = prj(c, b0);
          if (A[2] <= 0 || Bp[2] <= 0) continue;
          const gx = Bp[0] - A[0], gy = Bp[1] - A[1], tilt = Math.atan2(Math.abs(gx), Math.abs(gy)) / RAD;
          const side = Math.hypot(gx, gy) / (c.F * gl3 / ((A[2] + Bp[2]) / 2));
          const ga = Math.atan2(gy, gx), pa = sang(c, a0, da), pb = sang(c, b0, db);
          const hz = c.cy + c.F * Math.tan(Math.acos(Math.min(1, RE / vlen(vsub(c.pos, cg.C)))) - Math.asin(Math.max(-1, Math.min(1, -c.f[2]))));
          let score = Math.abs(tilt - 15) + Math.max(0, 0.75 - side) * 120 + Math.max(0, 25 - apart(pa, pb)) * 1.5 + Math.max(0, 30 - Math.min(apart(pa, ga), apart(pb, ga))) * 1.5;
          if (hz < 0.12 * H || hz > 0.62 * H) score += 40;
          score += Math.abs(pd - 24) * 0.05;
          if (!best || score < best.score - 1e-9) best = { score, yaw: yd * RAD, pitch: pd * RAD };
        }
        return best;
      } finally { W = keepW; H = keepH; }
    }
    // Replay text (owner, 18 Dec 2026: the black outline made the labels "hard to read"): no stroke. Each line sits on a
    // soft translucent dark pill (LABEL_PILL) with a blurred, low-opacity shadow, and the text itself is slightly
    // transparent (LABEL_ALPHA), so it stays light over space and still reads over the brightest dimmed day-side Earth:
    // at least 4.5:1 for every label colour over sky, ocean, forest and desert (worked out in the PR; 4.3:1 for violet
    // over polar ice, the one exception).
    const LABEL_PILL = "rgba(5,8,14,.72)", LABEL_ALPHA = 0.92;
    const txt = (g, s, x, y, o = {}) => {
      const size = o.size || 11;
      g.font = `${o.w || 400} ${size}px ${o.mono ? 'ui-monospace, "SFMono-Regular", Consolas, monospace' : token("--st-font", "sans-serif")}`; g.textAlign = o.align || "left"; g.textBaseline = "middle";
      const w = g.measureText(s).width, x0 = o.align === "right" ? x - w : o.align === "center" ? x - w / 2 : x, ph = size + 5;
      g.fillStyle = LABEL_PILL; g.beginPath(); if (g.roundRect) g.roundRect(x0 - 3, y - ph / 2, w + 6, ph, 4); else g.rect(x0 - 3, y - ph / 2, w + 6, ph); g.fill();
      g.save(); g.shadowColor = "rgba(0,0,0,.45)"; g.shadowBlur = 4; g.globalAlpha = LABEL_ALPHA; g.fillStyle = o.color || "#cbd5e1"; g.fillText(s, x, y); g.restore();
    };
    S0.replayLabelStyle = { pill: LABEL_PILL, alpha: LABEL_ALPHA, stroke: false };
    // Where the distance's label goes: candidates just above the upper path near its closest point (along the path's
    // direction on screen, then a little higher), the nearest that is inside the picture, clear of the camcorder corner,
    // the two dots, both paths and the dashed gap (with 2 px to spare), and above the upper path where it runs under it.
    // Returned with the segments it was checked against, so a test can check the same thing.
    // One offset per object name for the whole replay (see draw): 14 px off the dot at right angles to its path on
    // screen, away from the other object; flipped to the other side only if that keeps it on the picture over the
    // replay's ±Tp and clear of the distance label where the first side would not
    function nameAnchors(c, g) {
      const out = {}, size = (nm) => g.measureText(nm).width;
      g.font = `400 11px ${token("--st-font", "sans-serif")}`;
      [["a", cg.pa, cg.pb, p.A], ["b", cg.pb, cg.pa, p.B]].forEach(([kk, f, other, nm]) => {
        const s0 = prj(c, f(0)), s1 = prj(c, f(0.5)), o0 = prj(c, other(0));
        let tx = s1[0] - s0[0], ty = s1[1] - s0[1]; const tl = Math.hypot(tx, ty);
        if (!(tl > 1e-6)) { tx = 1; ty = 0; } else { tx /= tl; ty /= tl; }
        let nx = -ty, ny = tx; if (nx * (o0[0] - s0[0]) + ny * (o0[1] - s0[1]) > 0) { nx = -nx; ny = -ny; }   // away from the other object
        const w = size(nm), track = [-Tp, -Tp / 2, 0, Tp / 2, Tp].map((tt) => prj(c, f(tt))).filter((q) => q[2] > 0);
        const anchor = (sx, sy) => { const dx = sx * 14, dy = sy * 14, align = Math.abs(sx) < 0.35 ? "center" : sx > 0 ? "left" : "right"; return { dx, dy, align }; };
        const box = (a, q) => { const x0 = a.align === "left" ? q[0] + a.dx : a.align === "right" ? q[0] + a.dx - w : q[0] + a.dx - w / 2; return { x: x0 - 3, y: q[1] + a.dy - 8, w: w + 6, h: 16 }; };
        const fits = (a) => track.every((q) => { const b = box(a, q); return b.x >= 2 && b.x + b.w <= W - 2 && b.y >= 2 && b.y + b.h <= H - 2; });
        const clear = (a) => !lab || !boxesMeet(box(a, s0), lab.box);
        const first = anchor(nx, ny), second = anchor(-nx, -ny);
        const score = (a) => (fits(a) ? 0 : 2) + (clear(a) ? 0 : 1);
        out[kk] = score(second) < score(first) ? second : first;
      });
      return out;
    }
    function placeLabel(g, text, A, B, segA, segB, segG, c) {
      g.font = `400 12px ${token("--st-font", "sans-serif")}`;
      const tw = Math.ceil(g.measureText(text).width) + 6, th = 16, upA = A[1] <= B[1], U = upA ? A : B, segU = upA ? segA : segB, fU = upA ? cg.pa : cg.pb;
      const T1 = prj(c, fU(0.15)), T0 = prj(c, fU(-0.15)); let tx = T1[0] - T0[0], ty = T1[1] - T0[1]; const tl = Math.hypot(tx, ty) || 1; tx /= tl; ty /= tl; if (tx < 0) { tx = -tx; ty = -ty; }
      const segs = [...segA, ...segB, ...segG], dots = [A, B].map((s) => ({ x: s[0] - 7, y: s[1] - 7, w: 14, h: 14 })), corner = { x: 0, y: 0, w: 150, h: 56 }, corner2 = { x: W - 190, y: 0, w: 190, h: 28 };
      const yOn = (x) => { let best = null; for (const [x1, y1, x2, y2] of segU) if (x1 !== x2 && (x1 - x) * (x2 - x) <= 0) { const y = y1 + (y2 - y1) * (x - x1) / (x2 - x1); if (best === null || y < best) best = y; } return best; };
      const ok = (bx) => { if (bx.x < 4 || bx.x + bx.w > W - 4 || bx.y < 4 || bx.y + bx.h > H - 4 || boxesMeet(bx, corner) || boxesMeet(bx, corner2) || dots.some((d) => boxesMeet(bx, d))) return false;
        const pad = { x: bx.x - 2, y: bx.y - 2, w: bx.w + 4, h: bx.h + 4 }; if (segs.some((s) => segHitsBox(s[0], s[1], s[2], s[3], pad))) return false;
        const yp = yOn(bx.x + bx.w / 2); return yp === null || bx.y + bx.h <= yp; };
      const cand = []; for (const along of [0, 24, -24, 48, -48, 80, -80, 120, -120, 170, -170]) for (const lift of [10, 16, 24, 34, 46, 60, 80]) cand.push([Math.abs(along) + lift * 1.2, along, lift]);
      cand.sort((x, y) => x[0] - y[0]);
      for (const [, along, lift] of cand) { const bx = { x: U[0] + tx * along - tw / 2, y: U[1] + ty * along - lift - th, w: tw, h: th }; if (ok(bx)) return { box: bx, clear: true, upper: upA ? "a" : "b", segs: { a: segA, b: segB, gap: segG } }; }
      for (let y = 60; y + th < H - 4; y += 8) for (let x = W - tw - 8; x > 4; x -= 12) { const bx = { x, y, w: tw, h: th }; if (ok(bx)) return { box: bx, clear: true, upper: upA ? "a" : "b", segs: { a: segA, b: segB, gap: segG } }; }
      return { box: { x: W - tw - 8, y: 8, w: tw, h: th }, clear: false, upper: upA ? "a" : "b", segs: { a: segA, b: segB, gap: segG } };   // nowhere clear: top right
    }
    function size() {
      const w = Math.round(el.clientWidth), hh = Math.round(el.clientHeight); if (!w || !hh) return false; W = w; H = hh;
      const d = dprOf(); if (cv.width !== Math.round(W * d) || cv.height !== Math.round(H * d)) { cv.width = Math.round(W * d); cv.height = Math.round(H * d); bgKey = ""; }
      return true;
    }
    function draw() {
      if (!p || !el.isConnected || !size()) return;
      if (viewPending) { viewPending = false; const b = bestView(); if (b) { yaw0 = yaw = b.yaw; pitch0 = pitch = b.pitch; } }
      const c = camera(), d = dprOf(), k = [W, H, yaw.toFixed(4), pitch.toFixed(4), p.i, !!TEX, !!drag].join("|");
      if (k !== bgKey || !bg) { if (!bg) bg = document.createElement("canvas"); if (bg.width !== cv.width || bg.height !== cv.height) { bg.width = cv.width; bg.height = cv.height; }   // resize only when the size changes
        const b = bg.getContext("2d"); b.setTransform(d, 0, 0, d, 0, 0); earthBg(b, c); bgKey = k; }
      const g = cv.getContext("2d"); g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(bg, 0, 0); g.setTransform(d, 0, 0, d, 0, 0);
      const zn = c.D * 0.03, o = vsub(c.pos, cg.C), K = vdot(o, o) - RE * RE;
      const hid = (q2) => { const dd = vsub(q2, c.pos), L = vlen(dd), b = vdot(o, dd) / L, disc = b * b - K; return b < 0 && disc > 0 && -b - Math.sqrt(disc) < L; };   // behind the Earth
      const line3 = (pts, style, lw, out) => { g.strokeStyle = style; g.lineWidth = lw; g.lineCap = "round"; g.beginPath();
        for (let i = 0; i + 1 < pts.length; i++) { let a = pts[i], b = pts[i + 1]; if (hid(a) || hid(b)) continue; const za = vdot(vsub(a, c.pos), c.f), zb = vdot(vsub(b, c.pos), c.f); if (za < zn && zb < zn) continue;
          if (za < zn) a = vadd(a, vmul(vsub(b, a), (zn - za) / (zb - za))); else if (zb < zn) b = vadd(b, vmul(vsub(a, b), (zn - zb) / (za - zb))); const s1 = prj(c, a), s2 = prj(c, b); g.moveTo(s1[0], s1[1]); g.lineTo(s2[0], s2[1]); if (out) out.push([s1[0], s1[1], s2[0], s2[1]]); }
        g.stroke(); g.lineCap = "butt"; };
      const segA = [], segB = [], segG = [];
      line3(pathTs.map(cg.pa), "rgba(2,3,5,.6)", 4, segA); line3(pathTs.map(cg.pa), cl("a"), 2);
      line3(pathTs.map(cg.pb), "rgba(2,3,5,.6)", 4, segB); line3(pathTs.map(cg.pb), cl("b"), 2);
      S0.replaySegs = { a: segA, b: segB };   // the paths as drawn, in screen pixels (checked by the tests)
      const a0 = cg.pa(0), b0 = cg.pb(0), A = prj(c, a0), B = prj(c, b0);
      g.setLineDash([3, 3]); line3([a0, b0], cl("gap"), 1.4, segG); g.setLineDash([]);
      // The closest distance's label (owner, 16 Dec 2026: it "often obscures the dashed line"): just above the upper path
      // on screen, clear of both paths, the dashed gap and the two dots, placed afresh whenever the view changes (not
      // while playing, so it stays still), lighter than before and in the gap's colour, not the objects'
      const labTxt = `closest ${kmTxt(p.miss)}`;
      if (labKey !== k) { lab = placeLabel(g, labTxt, A, B, segA, segB, segG, c); labKey = k; }
      txt(g, labTxt, lab.box.x + lab.box.w / 2, lab.box.y + lab.box.h / 2, { size: 12, color: cl("gap"), align: "center" });
      const pos = [[cg.pa, "a", p.A], [cg.pb, "b", p.B]].map(([f, kk, nm]) => { const q2 = f(t); if (hid(q2)) return null; const s = prj(c, q2); return s[2] < zn ? null : { s, k: kk, nm }; }).filter(Boolean);
      for (const { s, k: kk } of pos) { g.beginPath(); g.arc(s[0], s[1], 5, 0, TAU); g.fillStyle = cl(kk); g.fill(); g.lineWidth = 1.5; g.strokeStyle = "#05070c"; g.stroke(); }
      // Object names (owner, 18 Dec 2026: they "keep on jumping and switching sides ... can they not be in a fixed
      // relative position to the indicator as it moves?"): each name keeps one offset from its dot for the whole replay.
      // The offset is chosen once per view (names[] is rebuilt only when the view changes, like the distance label): at
      // right angles to the object's path on screen, on the side away from the other object, flipped once at that time
      // if it would leave the picture anywhere in the replay or cover the distance label. Each name shows whenever its
      // own dot does.
      if (namesKey !== k) { names = nameAnchors(c, g); namesKey = k; }
      g.font = `400 11px ${token("--st-font", "sans-serif")}`;
      for (const qq of pos) { const nmA = names[qq.k]; if (nmA) txt(g, qq.nm, qq.s[0] + nmA.dx, qq.s[1] + nmA.dy, { size: 11, color: cl(qq.k), align: nmA.align }); }
      S0.replayNames = { anchors: names, shown: pos.map((qq) => ({ k: qq.k, x: qq.s[0], y: qq.s[1] })) };
      // the camcorder corner: state, time from the closest moment, distance
      const gap = Math.abs(t) < 1e-5 ? p.miss : Math.max(cg.d(t), p.miss), at = Math.abs(t);
      txt(g, playing ? (slow ? "▶ SLOW" : "▶ PLAY") : "❚❚ PAUSE", 10, 14, { mono: true, size: 11, color: "#eef2f6" });
      txt(g, `T${t < 0 ? "−" : "+"}${at.toFixed(3)} s`, 10, 30, { mono: true, size: 12, color: "#eef2f6" });
      txt(g, `D ${kmTxt(gap)}`, 10, 46, { mono: true, size: 12, color: cl("gap") });
      // how fast they pass each other (owner, 16-17 Dec 2026: "a prominent detail", in plain words, top right)
      if (p.vrel) txt(g, passingTxt(p), W - 10, 14, { size: 13, w: 600, color: "#eef2f6", align: "right" });
      el.dispatchEvent(new CustomEvent("cptick"));
    }
    let dq = 0; const redraw = () => { if (!dq) dq = requestAnimationFrame(() => { dq = 0; draw(); }); };
    const rate = (s) => slow ? Math.min(1, r0 * cg.d(s) / p.miss) : 1;
    const set = (s) => { t = Math.max(-Tp, Math.min(Tp, s)); redraw(); };
    const stop = () => { playing = false; cancelAnimationFrame(raf); redraw(); el.dispatchEvent(new CustomEvent("cptick")); };
    const tick = (now) => { if (!playing) return; if (!el.isConnected) { stop(); return; } const dt = Math.min(0.05, (now - last) / 1000); last = now; const nt = t + rate(t) * dt; set(Math.min(nt, Tp)); if (nt >= Tp) { stop(); return; } raf = requestAnimationFrame(tick); };
    const play = () => { if (!p) return; if (playing) { stop(); return; } if (reduced()) { set(0); live.textContent = "Reduced motion: jumped to the closest moment"; return; }
      if (t >= Tp - 1e-6 || Math.abs(t) < 1e-5) set(-Tp); playing = true; last = performance.now(); raf = requestAnimationFrame(tick); el.dispatchEvent(new CustomEvent("cptick")); };
    cv.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, yaw, pitch }; cv.setPointerCapture(e.pointerId); });
    cv.addEventListener("pointermove", (e) => { if (!drag) return; yaw = drag.yaw - (e.clientX - drag.x) * 0.01; pitch = Math.max(-4 * RAD, Math.min(86 * RAD, drag.pitch + (e.clientY - drag.y) * 0.008)); redraw(); });
    const endDrag = () => { if (!drag) return; drag = null; bgKey = ""; redraw(); };   // the full-detail Earth once the view settles
    cv.addEventListener("pointerup", endDrag); cv.addEventListener("pointercancel", endDrag);
    cv.addEventListener("keydown", (e) => { const mv = { ArrowLeft: [-0.12, 0], ArrowRight: [0.12, 0], ArrowUp: [0, 0.08], ArrowDown: [0, -0.08] }[e.key];
      if (mv) { e.preventDefault(); yaw += mv[0]; pitch = Math.max(-4 * RAD, Math.min(86 * RAD, pitch + mv[1])); redraw(); } else if (e.key === " ") { e.preventDefault(); play(); } });
    new ResizeObserver(() => redraw()).observe(el);
    const show = (p2) => { stop(); p = p2; cg = encounter(p); t = 0; bgKey = "";
      Dnear = Math.max(0.25, Math.min(70, p.miss * 5.5)); viewPending = true;
      Tp = 3; setPathSpan(); let acc = 0; const n = 300; for (let i = 0; i < n; i++) acc += p.miss / cg.d(-Tp + 2 * Tp * (i + 0.5) / n) * (2 * Tp / n); r0 = Math.min(1, acc / 9);   // slow motion: the whole pass takes about 9 s, slowest at the closest moment
      cv.setAttribute("aria-label", `Replay: ${p.A} and ${p.B} at their closest approach, ${kmTxt(p.miss)} apart, passing each other at ${p.vrel ? p.vrel.toFixed(2) : "?"} km/s, to scale with the Earth and its horizon behind. Drag or use the arrow keys to turn the view; Space plays or pauses.`);
      redraw(); };
    const refresh = () => { bgKey = ""; if (p) redraw(); };
    return { el, show, play, stop, refresh, setSlow: (v) => { slow = v; redraw(); },
      reset: () => { stop(); yaw = yaw0; pitch = pitch0; set(0); live.textContent = "Replay reset"; },
      get playing() { return playing; },
      state: () => ({ t, playing, slow, d0: p ? cg.d(0) : null, yaw, pitch, earth: !!TEX, shown: p ? p.i : null, vrel: p ? p.vrel : null, passing: p && p.vrel ? passingTxt(p) : null, label: lab, look: S0.replayLook || null }) };
  }
}
