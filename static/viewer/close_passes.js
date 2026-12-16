// Events > Close passes, as the owner chose it on design round 19 (16 Dec 2026): K3 crossing ticks on the globe, a
// card about the two objects, and V1, the closest approach to true scale with a fly-down from the globe.
//
// - Loaded on demand by assets/09_explore.js, only when the page has div.x-cp-ev (app/core/close_passes.py). The passes
//   come from /data/close_passes.json (pipeline/scripts/screen_close_passes.py, PROVISIONAL: not in the scheduled run
//   until the owner's close-approach decisions are made); the land outline for the close-up from script#cp-land.
// - The globe is the tracker's Earth (self-hosted Cesium, the same imagery and dimming as Events > Re-entered objects).
//   Each pass is two short ticks crossing where it happens, each along one object's direction over the ground at the
//   closest moment: a wide cross is a near head-on meeting, a narrow one is one object overtaking the other. Thick:
//   the gap is bigger than the likely error; thin: the error is bigger. Past passes are faded.
// - One filter strip under the globe (never on it) drives the globe, the table and every count.
// - A mark or a row selects a pass: its card beside the globe on laptops, under it on phones, with the close-up.
// - The close-up is drawn to scale in kilometres from the two objects' Earth-fixed positions and velocities at the
//   closest moment, moved forward and back under gravity and the Earth's turning (RK4), so the gap at the closest
//   moment is exactly the screen's figure.
// Every data string is written with textContent.

const COLA = "#3cc9b8", COLB = "#f2c46b";          // the two objects of a pass (round 19 mock)
const EARTH_LOOK = { brightness: 0.55, contrast: 1.2, saturation: 0.8, gamma: 1.1 };
const NIGHT_SHADE = 0.9;
const RE = 6371, RAD = Math.PI / 180, TAU = Math.PI * 2;
const MU = 398600.4418, OMEGA = 7.292115e-5;
const SPAN = 120;                                  // seconds either side of the closest moment held for the close-up
const ISS_M = 109, ISS_SRC = "NASA, International Space Station Facts and Figures";
const NEAR = 5;                                    // the closest passes on each side of now, kept in the clearest view
const PAGE = 20;
const MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
// How far out a predicted position typically is a day or two ahead: SatTrack's own measurement on 2025 public element
// sets (close-approach review, 15 Dec 2026: total 3D error, median / 95th percentile, km). Not measured: stations, and
// anything above the bands below.
const ERR = {
  lowA: { m: 40.8, p95: 574, txt: "working satellites below 450 km (almost all Starlinks climbing or coming down)" },
  lowI: { m: 1.45, p95: 14, txt: "dead satellites below 450 km" },
  slA: { m: 5.1, p95: 32, txt: "Starlinks on station at 450 to 650 km" },
  midA: { m: 7.77, p95: 87.3, txt: "working satellites at 450 to 650 km" },
  midI: { m: 0.70, p95: 5.39, txt: "dead satellites and rocket bodies at 450 to 650 km" },
  hiA: { m: 0.24, p95: 2.0, txt: "working satellites at 650 to 1,000 km" },
  hiI: { m: 0.16, p95: 1.0, txt: "dead satellites and rocket bodies at 650 to 2,000 km" },
  debMid: { m: 1.2, p95: 9.3, txt: "debris at 450 to 650 km" },
  debHi: { m: 0.54, p95: 4.9, txt: "debris at 650 to 1,000 km" },
};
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
const fmt = (v, d = 0) => Number(v).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
const plural = (n, w, ws) => `${n0(n)} ${n === 1 ? w : (ws || w + "s")}`;
const pad2 = (v) => String(v).padStart(2, "0");
const kmTxt = (v) => v < 1 ? `${Math.round(v * 1000 / 10) * 10} m` : `${v < 10 ? v.toFixed(1) : n0(v)} km`;
const fdt = (iso) => { const d = new Date(iso); return `${d.getUTCDate()} ${MON[d.getUTCMonth()]}, ${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}:${pad2(d.getUTCSeconds())} UTC`; };
const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const niceStep = (top, n) => { const raw = top / n, p = 10 ** Math.floor(Math.log10(raw)), f = raw / p; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p; };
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
// equirectangular picture, for the close-up's Earth and its small globe. Loaded once per page.
let earthTexP = null;
function earthTexture(base) {
  if (!earthTexP) earthTexP = new Promise((ok, no) => {
    if (!base) { no(new Error("no Cesium address")); return; }
    const cv = document.createElement("canvas"); cv.width = 2048; cv.height = 1024;
    const g = cv.getContext("2d", { willReadFrequently: true }); let left = 32, failed = false;
    for (let x = 0; x < 8; x++) for (let y = 0; y < 4; y++) {
      const im = new Image();
      im.onload = () => { g.drawImage(im, x * 256, (3 - y) * 256); if (--left === 0) ok({ w: 2048, h: 1024, d: g.getImageData(0, 0, 2048, 1024).data }); };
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

/* ================================================================ one pass in plain words */
const niceName = (n) => (n || "Unnamed object").replace(/^STARLINK-/, "Starlink-").replace(/^ISS \(ZARYA\)$/, "ISS (Zarya)");
const TYPE = { "PAYLOAD": "P", "ROCKET BODY": "R", "DEBRIS": "D" };
const typeTxt = (o) => o.station ? "Payload (space station)" : o.type === "P" ? "Payload" : o.type === "R" ? "Rocket body" : o.type === "D" ? "Debris" : "Type not known";
function errOf(o, hgt) {
  if (o.station) return null;
  if (o.type === "D") return hgt < 450 ? ERR.lowI : hgt < 650 ? ERR.debMid : hgt < 1000 ? ERR.debHi : null;
  if (o.type === "P" && o.active) return hgt < 450 ? ERR.lowA : hgt < 650 ? (o.starlink ? ERR.slA : ERR.midA) : hgt < 1000 ? ERR.hiA : null;
  if (o.type === "P" || o.type === "R") return hgt < 450 ? ERR.lowI : hgt < 650 ? ERR.midI : hgt < 2000 ? ERR.hiI : null;
  return null;
}
function objOf(r) {
  const name = r.object_name || `NORAD ${r.satcat_id}`;
  return { id: r.satcat_id, name, nice: niceName(name), type: TYPE[(r.object_type || "").toUpperCase()] || "?", active: r.operational_status === "Active",
    status: r.operational_status, owner: r.owner_country, operator: r.operator_group_name, constellation: r.satellite_constellation_name,
    station: r.flag_space_station === 1, launch: r.launch_year, starlink: r.satellite_constellation_name === "Starlink" || /^STARLINK/.test(name),
    h: r.height_km, lat: r.latitude, lon: r.longitude, az: r.ground_heading_deg, age: r.set_age_h, pos: r.position_ecef_km, vel: r.velocity_ecef_km_s };
}
const typeRank = (o) => o.type === "D" ? 3 : o.type === "R" ? 2 : o.type === "?" ? 1 : 0;

export async function mount(root) {
  const wait = root.querySelector(".x-cp-wait");
  let doc;
  try {
    const res = await fetch("/data/close_passes.json", { credentials: "same-origin" });
    if (!res.ok) throw new Error(String(res.status));
    doc = await res.json();
  } catch (e) { S0.error = String(e); if (wait) wait.textContent = "The close passes could not be loaded."; return; }
  const landHolder = root.querySelector("#cp-land");
  const LAND = landHolder ? JSON.parse(landHolder.textContent) : [];
  let TEX = null;   // the Earth picture, once loaded (earthTexture)
  if (wait) wait.remove();
  const NOW = Date.now();
  const THR = doc.threshold_km;
  const W0 = Date.parse(doc.window_start), W1 = W0 + doc.window_hours * 3600e3;

  const PASSES = doc.records.map((r, i) => {
    const a = objOf(r.a), b = objOf(r.b), t = Date.parse(r.closest_utc);
    const p = { i, tca: r.closest_utc, t, miss: r.miss_km, vrel: r.relative_speed_km_s, a, b, ha: a.h, hb: b.h, A: a.nice, B: b.nice, past: t < NOW,
      sl: a.starlink || b.starlink, lat: (a.lat + b.lat) / 2, lon: a.lon, az: [a.az, b.az], kind: typeRank(a) >= typeRank(b) ? a.type : b.type };
    if (Math.abs(a.lon - b.lon) < 180) p.lon = (a.lon + b.lon) / 2;
    p.ea = errOf(a, p.ha); p.eb = errOf(b, p.hb);
    p.E = p.ea && p.eb ? Math.hypot(p.ea.m, p.eb.m) : null;       // rough: the two typical errors combined at right angles
    p.ok = p.E !== null && p.E <= p.miss / 2;                      // PROVISIONAL "meaningful distance": likely error at most half the gap
    return p;
  });
  const byMiss = PASSES.slice().sort((x, y) => x.miss - y.miss);
  for (const side of [true, false]) byMiss.filter((p) => p.past === side).slice(0, NEAR).forEach((p) => { p.near = true; });
  PASSES.forEach((p) => { p.def = p.ok || !!p.near; });
  S0.passes = PASSES.length;

  const uncTxt = (p) => {
    if (p.E === null) return "We have not measured how far out predictions are for one of these objects, so we cannot say how good this figure is.";
    const E = p.E < 1 ? p.E.toFixed(1) : n0(p.E);
    if (p.ok) return `Likely error about ${E} km, smaller than the gap: the gap is roughly right, not exact.`;
    return `Likely error about ${E} km, bigger than the gap: read this as “they pass within roughly ${kmTxt(Math.max(p.miss + p.E, 1))} of each other”, sometimes much more.`;
  };
  const errLine = (o, e) => e ? `${o.nice}: for ${e.txt}, predictions a day or two ahead are typically ${e.m} km out (1 in 20 is more than ${e.p95} km out).` : `${o.nice}: not measured for this kind of object or height.`;
  const workTxt = (o) => o.type !== "P" ? "No (not a satellite)" : o.active ? "Yes (listed as active)" : "No (listed as inactive)";

  /* ---------------------------------------------------------------- shell: live region, toast */
  const live = h("div", { class: "x-cp-sr", "aria-live": "polite" });
  const toast = h("div", { class: "x-cp-toast", hidden: true });
  let toastT = 0;
  const say = (t) => { live.textContent = t; toast.textContent = t; toast.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => { toast.hidden = true; }, 2200); };

  /* ---------------------------------------------------------------- the filters: one strip under the globe */
  const st = { time: new Set(["up", "past"].filter((k) => PASSES.some((p) => (p.past ? "past" : "up") === k))), view: "def", miss: new Set(["a", "b", "c"]),
    kind: new Set(["P", "R", "D", "?"]), sl: true, sel: null, n: PAGE, sort: "time" };
  if (st.time.has("up")) st.time = new Set(["up"]);
  const TIME0 = [...st.time];
  const ALLT = ["up", "past"];
  const cut = [THR / 5, THR / 2];
  const bucket = (p) => p.miss < cut[0] ? "a" : p.miss < cut[1] ? "b" : "c";
  const match = (p, skip) => (skip === "time" || st.time.has(p.past ? "past" : "up")) && (skip === "view" || st.view === "all" || (st.view === "ok" ? p.ok : p.def))
    && (skip === "miss" || st.miss.has(bucket(p))) && (skip === "kind" || st.kind.has(p.kind)) && (skip === "sl" || st.sl || !p.sl);
  const rows = (skip) => PASSES.filter((p) => match(p, skip));
  const toggle = (set, k, all, msg) => { if (set.has(k)) set.delete(k); else set.add(k); if (!set.size) { all.forEach((x) => set.add(x)); say(msg); } };

  function segCtl(label, items, isOn, onTap, cls) {
    const s = h("div", { class: "x-cp-seg" + (cls ? " " + cls : ""), role: "group", "aria-label": label });
    const btns = items.map(([k, t]) => { const ct = h("span", { class: "x-cp-ct" }); const b = h("button", { type: "button", "data-k": k, onclick: () => onTap(k) }, h("span", { class: "x-cp-lb", text: t }), ct); b._ct = ct; return b; });
    s.append(...btns);
    s.paint = (counts) => btns.forEach((b) => { b.setAttribute("aria-pressed", String(!!isOn(b.dataset.k))); if (counts) { const v = counts[b.dataset.k]; b._ct.textContent = v === undefined ? "" : n0(v); b.classList.toggle("x-cp-zero", v === 0); } });
    s.paint(); return s;
  }
  const group = (lab, ctl, why) => h("div", { class: "x-cp-fg" }, h("p", { class: "x-cp-fl", text: lab }), ctl, why || null);
  const viewSeg = segCtl("Which passes", [["def", "Clearest view"], ["ok", "Meaningful distance"], ["all", "All"]], (k) => st.view === k, (k) => { st.view = k; st.n = PAGE; update(); });
  const timeSeg = segCtl("When", [["up", "Upcoming"], ["past", "Past (faded)"]], (k) => st.time.has(k), (k) => { toggle(st.time, k, ALLT, "Upcoming and past are both back on: one has to stay on."); st.n = PAGE; update(); });
  const missSeg = segCtl("Miss distance", [["a", `Under ${kmTxt(cut[0])}`], ["b", `${kmTxt(cut[0])}–${kmTxt(cut[1])}`], ["c", `${kmTxt(cut[1])}–${kmTxt(THR)}`]], (k) => st.miss.has(k), (k) => { toggle(st.miss, k, ["a", "b", "c"], "Every miss distance is back on."); st.n = PAGE; update(); });
  const kindSeg = segCtl("Involves", [["P", "Only satellites"], ["R", "A rocket body"], ["D", "Debris"]], (k) => st.kind.has(k), (k) => { toggle(st.kind, k, ["P", "R", "D", "?"], "Every kind of pass is back on."); if (k === "D") { if (st.kind.has("D")) st.kind.add("?"); else st.kind.delete("?"); } st.n = PAGE; update(); });
  const slCount = h("span", { class: "x-cp-fcn" });
  const slPair = segCtl("Starlink satellites", [["on", "Shown"], ["off", "Hidden"]], (k) => (k === "on") === st.sl, (k) => { st.sl = k === "on"; st.n = PAGE; update(); }, "x-cp-slpair");
  const slRow = h("div", { class: "x-cp-fg x-cp-slrow" }, h("span", { class: "x-cp-slname" }, h("span", { class: "x-cp-lb", text: "Starlink" }), h("span", { class: "x-cp-ct" }, h("i", { class: "x-cp-fd", "aria-hidden": "true" }), slCount)), slPair);
  const fsum = h("p", { class: "x-cp-fsum", "aria-live": "polite" });
  const freset = h("button", { type: "button", class: "x-cp-linkbtn", onclick: () => { st.view = "def"; st.miss = new Set(["a", "b", "c"]); st.kind = new Set(["P", "R", "D", "?"]); st.sl = true; st.time = new Set(TIME0); st.n = PAGE; update(); } }, "Reset filters");
  const whyView = h("p", { class: "x-cp-why", text: `Clearest view: passes where the gap is bigger than the likely error, plus the ${NEAR} closest on each side of now. “Meaningful distance” drops those ${NEAR}.` });
  const filters = h("section", { class: "x-cp-filters", "aria-label": "Show on the globe and in the table" },
    group("Which passes", viewSeg, whyView), group("When", timeSeg), group("Miss distance", missSeg), group("Involves", kindSeg), slRow,
    h("div", { class: "x-cp-ffoot" }, fsum, freset));

  /* ---------------------------------------------------------------- the globe box: caption, tools, key; nothing else on it */
  const gbox = h("div", { class: "x-cp-gbox" });
  const gl = h("div", { class: "x-cp-gl", role: "img", tabindex: "0", "aria-label": "Globe: two short crossing ticks where each close pass happens. Drag to turn it, scroll or pinch to zoom. The table below lists the same passes." });
  const gwait = h("div", { class: "x-cp-gwait", text: "Loading the globe…" });
  const capN = h("span", { class: "x-cp-cn" });
  const cap = h("div", { class: "x-cp-gov x-cp-gcap" }, h("b", { text: "Where they pass" }), capN);
  const ICON = { plus: '<path d="M12 5v14M5 12h14"/>', minus: '<path d="M5 12h14"/>', home: '<path d="M3 11l9-7 9 7v9h-6v-6H9v6H3z"/>' };
  const icon = (k) => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("class", "x-cp-ico"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); s.innerHTML = ICON[k]; return s; };
  const tools = h("div", { class: "x-cp-gov x-cp-gtl", role: "group", "aria-label": "Globe tools" },
    h("button", { type: "button", "aria-label": "Zoom in", title: "Zoom in", onclick: () => G.zoom(1) }, icon("plus")),
    h("button", { type: "button", "aria-label": "Zoom out", title: "Zoom out", onclick: () => G.zoom(-1) }, icon("minus")),
    h("button", { type: "button", "aria-label": "Reset view", title: "Reset view", onclick: () => G.home(0.8) }, icon("home")));
  const markSvg = (ok, faded, az) => {
    const s = S("svg", { class: "x-cp-mk", viewBox: "0 0 22 22", width: 22, height: 22, "aria-hidden": "true", opacity: faded ? 0.45 : 1 });
    const ln = (a, col, under) => { const t = a * RAD, dx = Math.sin(t) * 9, dy = -Math.cos(t) * 9; return S("line", { x1: 11 - dx, y1: 11 - dy, x2: 11 + dx, y2: 11 + dy, stroke: under ? "#05070c" : col, "stroke-width": (ok ? 2.8 : 1.3) + (under ? 2 : 0), "stroke-linecap": "round" }); };
    const z = az || [35, 140];
    if (ok) s.append(ln(z[0], COLA, true), ln(z[1], COLB, true));
    s.append(ln(z[0], COLA), ln(z[1], COLB)); return s;
  };
  const gkey = h("div", { class: "x-cp-gov x-cp-gkey", role: "group", "aria-label": "Key" },
    h("span", {}, markSvg(true), "gap bigger than the likely error"), h("span", {}, markSvg(false), "error bigger than the gap"),
    h("span", {}, markSvg(true, true), "faded: past"), h("span", {}, markSvg(true, false, [20, 160]), "wide: nearly head-on"), h("span", {}, markSvg(true, false, [20, 42]), "narrow: overtaking"));
  const keyBtn = h("button", { type: "button", class: "x-cp-gov x-cp-keybtn", "aria-expanded": "false", onclick: () => { const on = !gbox.classList.contains("x-cp-keyopen"); gbox.classList.toggle("x-cp-keyopen", on); keyBtn.setAttribute("aria-expanded", String(on)); } }, "Key");
  gbox.append(gl, gwait, cap, tools, gkey, keyBtn);

  /* ---------------------------------------------------------------- the card and the close-up */
  const cardHost = h("div", { class: "x-cp-cardhost", tabindex: "-1" });
  const close = closeView();
  earthTexture(root.dataset.cesium).then((tx) => { TEX = tx; close.refresh(); }).catch((e) => console.warn("SatTrack close passes: the Earth picture for the close-up did not load; drawing outlines instead", e));
  function objBox(o, hgt, col) {
    return h("div", { class: "x-cp-obj", style: `--oc:${col}` }, h("b", { text: o.nice }),
      h("p", { class: "x-cp-objt", text: `${typeTxt(o)} · ${o.owner || "owner not known"}` }),
      h("dl", {}, h("dt", { text: "Working" }), h("dd", { text: workTxt(o) }), h("dt", { text: "Height at the pass" }), h("dd", { text: `${fmt(hgt, 1)} km` }),
        o.constellation ? h("dt", { text: "Constellation" }) : null, o.constellation ? h("dd", { text: o.constellation }) : null),
      h("a", { href: `/satellite/${o.id}`, class: "x-cp-a" }, "About this object ›"));
  }
  function paintCard() {
    const p = st.sel;
    if (!p) { close.stop(); cardHost.replaceChildren(h("article", { class: "x-cp-card" }, h("p", { class: "x-cp-hint", text: "No close pass matches these filters. Reset the filters to see passes again." }))); return; }
    const more = h("div", { class: "x-cp-more", hidden: true },
      h("p", { text: `${errLine(p.a, p.ea)} ${errLine(p.b, p.eb)}${p.E !== null ? ` Combined at right angles: about ${p.E < 1 ? p.E.toFixed(2) : p.E.toFixed(1)} km.` : ""}` }),
      h("p", { text: `Error sizes are SatTrack's own measurement on 2025 public element sets; the figures for dead objects are likely optimistic. These element sets were ${(p.a.age / 24).toFixed(1)} and ${(p.b.age / 24).toFixed(1)} days old at the pass${Math.max(p.a.age, p.b.age) > 48 ? ", older than the day or two the figures are for, so the real error is likely larger" : ""}.` }),
      h("p", { text: "“Meaningful distance” (provisional rule): the combined likely error is at most half the gap." }));
    const moreB = h("button", { type: "button", class: "x-cp-morebtn", "aria-expanded": "false", text: "how we know" });
    moreB.addEventListener("click", () => { const on = more.hidden; more.hidden = !on; moreB.setAttribute("aria-expanded", String(on)); moreB.textContent = on ? "less" : "how we know"; });
    const details = h("details", { class: "x-cp-det" }, h("summary", { text: "Time, speed and the source" }),
      h("dl", { class: "x-cp-dl" },
        h("dt", { text: "Time" }), h("dd", {}, fdt(p.tca), h("small", { text: p.past ? "Our last prediction before it happened, not a measurement." : `Predicted from element sets up to ${(Math.max(p.a.age, p.b.age) / 24).toFixed(1)} days old.` })),
        h("dt", { text: "Relative speed" }), h("dd", {}, `${p.vrel.toFixed(1)} km/s`, h("small", { text: `How fast they pass each other: the last ${kmTxt(THR)} takes ${THR / p.vrel < 1.5 ? "under a second" : `about ${Math.round(THR / p.vrel)} seconds`}.` })),
        h("dt", { text: "Height" }), h("dd", {}, `${n0((p.ha + p.hb) / 2)} km`, h("small", { text: `${fmt(p.ha, 1)} and ${fmt(p.hb, 1)} km over the ground at that spot.` }))),
      h("p", { class: "x-cp-fine", text: "Not a collision prediction. Worked out by SatTrack from public element sets (USSPACECOM via Space-Track.org), which must not be used for conjunction assessment. Object sizes are not in this data." }));
    cardHost.replaceChildren(h("article", { class: "x-cp-card", "aria-label": `Close pass: ${p.A} and ${p.B}` },
      h("div", { class: "x-cp-kick" }, p.past ? "Past close pass" : "Upcoming close pass", h("span", { class: "x-cp-badge", text: "screening only" })),
      h("h2", { class: "x-cp-names" }, h("i", { style: `background:${COLA}` }), p.A, h("span", { text: " and " }), h("i", { style: `background:${COLB}` }), p.B),
      h("div", { class: "x-cp-gap" }, h("b", { text: kmTxt(p.miss) }), h("span", { text: p.past ? "apart: our last prediction before it happened" : "apart: predicted miss distance" })),
      h("p", { class: "x-cp-unc" + (p.ok ? " x-cp-ok" : "") }, uncTxt(p), " ", moreB), more,
      h("div", { class: "x-cp-objs" }, objBox(p.a, p.ha, COLA), objBox(p.b, p.hb, COLB)),
      h("h3", { class: "x-cp-cvh", text: "Their closest approach, to scale" }), close.el, details));
    close.show(p);
  }

  /* ---------------------------------------------------------------- the table */
  const total = h("span", { class: "x-cp-badge x-cp-total" }), body = h("div", { class: "x-cp-rows" });
  const moreRows = h("button", { type: "button", class: "x-cp-btn x-cp-morerows", onclick: () => { st.n += PAGE; paintTable(); } });
  const sortSeg = segCtl("Order", [["time", "By time"], ["miss", "Closest first"]], (k) => st.sort === k, (k) => { st.sort = k; st.n = PAGE; update(); });
  const colhead = h("div", { class: "x-cp-colhead", "aria-hidden": "true" }, ...[["c-when", "When (UTC)"], ["c-objs", "The two objects"], ["c-miss", "Miss distance"], ["c-spd", "Relative speed"], ["c-h", "Height"], ["c-ok", "Gap or error bigger?"]].map(([c, t]) => h("span", { class: "x-cp-" + c, text: t })));
  const band = h("section", { class: "x-cp-band", "aria-label": "Close passes" }, h("div", { class: "x-cp-bandhead" }, h("h2", { text: "Close passes" }), total, h("span", { class: "x-cp-sp" }), h("span", { class: "x-cp-fl", text: "Order" }), sortSeg), colhead, body, moreRows);
  let cur = [];
  const sorted = (L) => st.sort === "miss" ? L.slice().sort((x, y) => x.miss - y.miss) : L.filter((p) => !p.past).sort((x, y) => x.t - y.t).concat(L.filter((p) => p.past).sort((x, y) => y.t - x.t));
  function paintTable() {
    const shown = cur.slice(0, st.n);
    body.replaceChildren(...shown.map((p) => h("button", { type: "button", class: "x-cp-row" + (p.past ? " x-cp-past" : ""), "data-i": p.i, "aria-current": String(p === st.sel), onclick: () => { select(p, true); cardHost.scrollIntoView({ block: "nearest", behavior: reduced() ? "auto" : "smooth" }); } },
      h("span", { class: "x-cp-c-when" }, fdt(p.tca).replace(" UTC", ""), p.past ? h("em", { text: "past" }) : null),
      h("span", { class: "x-cp-c-objs" }, markSvg(p.ok, p.past, p.az), h("b", { text: `${p.A} and ${p.B}` })),
      h("span", { class: "x-cp-c-miss", text: kmTxt(p.miss) }), h("span", { class: "x-cp-c-spd", text: `${p.vrel.toFixed(1)} km/s` }), h("span", { class: "x-cp-c-h", text: `${n0((p.ha + p.hb) / 2)} km` }),
      h("span", { class: "x-cp-c-ok" + (p.ok ? " x-cp-yes" : ""), text: p.E === null ? "error not measured" : p.ok ? "gap is bigger" : "error is bigger" }))));
    if (!shown.length) body.append(h("p", { class: "x-cp-hint", text: "No close pass matches these filters." }));
    total.textContent = n0(cur.length); moreRows.hidden = cur.length <= st.n;
    moreRows.textContent = `Show ${Math.min(PAGE, cur.length - st.n)} more of ${n0(Math.max(0, cur.length - st.n))}`;
  }

  /* ---------------------------------------------------------------- selection and the update */
  function select(p, fly) {
    st.sel = p; S0.selected = p ? p.i : null;
    G.select(p, fly);
    paintCard();
    body.querySelectorAll(".x-cp-row").forEach((b) => b.setAttribute("aria-current", String(p && Number(b.dataset.i) === p.i)));
  }
  function update() {
    cur = sorted(rows());
    const tot = rows("view").length;
    G.setShown(new Set(cur.map((p) => p.i)));
    const changed = st.view !== "def" || st.miss.size < 3 || st.kind.size < 4 || !st.sl || st.time.size !== TIME0.length || !TIME0.every((k) => st.time.has(k));
    const w = st.time.size === 2 ? "upcoming and past" : st.time.has("up") ? "upcoming" : "past";
    capN.textContent = `${n0(cur.length)} ${w}`;
    fsum.replaceChildren(h("strong", { text: `${n0(cur.length)} of ${n0(tot)} ${w} close passes` }), st.view === "all" ? "" : ` · hidden: ${n0(tot - cur.length)} where the likely error is bigger than the gap`);
    freset.hidden = !changed;
    const cv = rows("view"), ct = rows("time"), cm = rows("miss"), ck = rows("kind"), cs = rows("sl");
    viewSeg.paint({ def: cv.filter((p) => p.def).length, ok: cv.filter((p) => p.ok).length, all: cv.length });
    timeSeg.paint({ up: ct.filter((p) => !p.past).length, past: ct.filter((p) => p.past).length });
    missSeg.paint({ a: cm.filter((p) => bucket(p) === "a").length, b: cm.filter((p) => bucket(p) === "b").length, c: cm.filter((p) => bucket(p) === "c").length });
    kindSeg.paint({ P: ck.filter((p) => p.kind === "P").length, R: ck.filter((p) => p.kind === "R").length, D: ck.filter((p) => p.kind === "D" || p.kind === "?").length });
    slPair.paint(); sortSeg.paint();
    slCount.textContent = n0(cs.filter((p) => p.sl).length);
    S0.shown = cur.length;
    if (!cur.includes(st.sel)) select(cur.slice().sort((x, y) => (y.ok - x.ok) || x.miss - y.miss)[0] || null, false);
    paintTable();
  }

  /* ---------------------------------------------------------------- the page */
  const stage = h("div", { class: "x-cp-stage" }, h("div", { class: "x-cp-gcol" }, gbox, filters), cardHost);
  root.append(stage, band, live, toast);
  const G = makeGlobe();
  update();
  S0.ready = true;
  Object.assign(S0, { selectIndex: (i) => { const p = PASSES[i]; if (p) select(p, true); }, rows: () => cur.length,
    setFilter: (g, k) => ({ view: () => viewSeg, time: () => timeSeg, miss: () => missSeg, kind: () => kindSeg, sl: () => slPair, sort: () => sortSeg })[g]()
      .querySelector(`button[data-k="${k}"]`).click(), close });

  /* ================================================================ the Cesium globe with the K3 ticks */
  function makeGlobe() {
    const api = { shown: new Set(), sel: null,
      select(p, fly) { api.sel = p; api.apply && api.apply(); if (p && fly && api.fly) api.fly(p); },
      setShown(set) { api.shown = set; api.apply && api.apply(); }, zoom(d) { api.zoomBy && api.zoomBy(d); }, home(s) { api.goHome && api.goHome(s); } };
    const level = webglLevel();
    if (!level) { gwait.textContent = "This browser can't draw the globe (it needs WebGL). The table below has the same passes."; S0.globeError = "no WebGL"; console.error("SatTrack close passes: no WebGL in this browser"); return api; }
    const start = () => startCesium(api, level).catch((e) => {
      S0.globeError = String(e && e.message || e);
      console.error("SatTrack close passes: the globe could not start", e);
      gl.replaceChildren();
      gwait.replaceChildren(h("p", { text: "The globe could not load. The table below has the same passes." }),
        h("p", { class: "x-cp-why", text: `What went wrong: ${S0.globeError}` }),
        h("button", { type: "button", class: "x-cp-btn", onclick: () => { gwait.replaceChildren(h("p", { text: "Loading the globe…" })); S0.globeError = null; start(); } }, "Try again"));
      gwait.hidden = false;
    });
    start();
    return api;
  }
  function tickImage(col, thick) {
    const c = document.createElement("canvas"), sz = 40, g = c.getContext("2d"); c.width = c.height = sz;
    g.lineCap = "round";
    const draw = (w, s) => { g.beginPath(); g.moveTo(sz / 2, 4); g.lineTo(sz / 2, sz - 4); g.lineWidth = w; g.strokeStyle = s; g.stroke(); };
    draw((thick ? 5.6 : 2.6) + 3, "rgba(5,7,12,0.9)"); draw(thick ? 5.6 : 2.6, col);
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
    const ctl = scene.screenSpaceCameraController;
    ctl.enableTilt = false; ctl.enableLook = false; ctl.enableTranslate = false;
    ctl.minimumZoomDistance = 3e5; ctl.maximumZoomDistance = 6e7;

    // two billboards per pass, each one object's tick, turned to its direction over the ground (aligned to local north)
    const bbs = scene.primitives.add(new C.BillboardCollection());
    const ring = scene.primitives.add(new C.BillboardCollection());
    const IMG = { a1: tickImage(COLA, true), a0: tickImage(COLA, false), b1: tickImage(COLB, true), b0: tickImage(COLB, false) };
    const rc = document.createElement("canvas"); rc.width = rc.height = 44; { const g = rc.getContext("2d"); g.setLineDash([4, 4]); g.lineWidth = 2.2; g.strokeStyle = "#ffffff"; g.beginPath(); g.arc(22, 22, 18, 0, TAU); g.stroke(); }
    const selRing = ring.add({ image: rc, show: false, disableDepthTestDistance: 0 });
    const M = new Map();
    // past first, so upcoming passes sit on top
    for (const p of PASSES.slice().sort((x, y) => (y.past - x.past) || (y.miss - x.miss))) {
      const pos = C.Cartesian3.fromDegrees(p.lon, p.lat, 20000);
      const up = C.Cartesian3.normalize(pos, new C.Cartesian3());
      const north = C.Cartesian3.normalize(C.Cartesian3.cross(C.Cartesian3.cross(up, C.Cartesian3.UNIT_Z, new C.Cartesian3()), up, new C.Cartesian3()), new C.Cartesian3());
      const mk = (az, key) => bbs.add({ position: pos, image: IMG[key + (p.ok ? "1" : "0")], id: p.i, alignedAxis: north, rotation: -az * RAD, scale: 0.5 });
      M.set(p.i, { p, pos, ta: mk(p.az[0], "a"), tb: mk(p.az[1], "b") });
    }
    const dense = () => api.shown.size > 300;
    api.apply = () => {
      for (const m of M.values()) {
        const on = api.shown.has(m.p.i), sel = api.sel === m.p, a = m.p.past && !sel ? 0.42 : 1, sc = (dense() ? 0.42 : 0.52) * (sel ? 1.35 : 1);
        for (const t of [m.ta, m.tb]) { t.show = on || sel; t.color = C.Color.WHITE.withAlpha(a); t.scale = sc; }
      }
      const s = api.sel && M.get(api.sel.i);
      selRing.show = !!s; if (s) selRing.position = s.pos;
      scene.requestRender();
    };
    api.apply();
    const farNow = () => { const w = scene.canvas.clientWidth || 1, hh = scene.canvas.clientHeight || 1, half = Math.atan(Math.tan(Math.PI / 6) * Math.min(w, hh) / Math.max(w, hh)); return 6378137 / Math.sin(Math.atan(0.8 * Math.tan(half))); };
    const viewOver = (lon, lat, distance) => ({ destination: C.Cartesian3.multiplyByScalar(C.Cartesian3.normalize(C.Cartesian3.fromDegrees(lon, lat), new C.Cartesian3()), distance, new C.Cartesian3()), orientation: { heading: 0, pitch: -Math.PI / 2, roll: 0 } });
    const lookAt = (lon, lat, s, distance) => { camera.cancelFlight(); const v = viewOver(lon, lat, distance || farNow()); if (!s || reduced()) { camera.setView(v); scene.requestRender(); } else camera.flyTo({ ...v, duration: s }); };
    api.goHome = (s) => { const p = api.sel; lookAt(p ? p.lon : 0, p ? Math.max(-60, Math.min(60, p.lat)) : 15, s); };
    api.goHome(0);
    api.zoomBy = (d) => { const hgt = Math.max(camera.positionCartographic.height, 1000); if (d > 0) camera.zoomIn(hgt * 0.4); else camera.zoomOut(hgt * 0.4 / 0.6); scene.requestRender(); };
    api.fly = (p) => lookAt(p.lon, p.lat, 0.8, Math.min(C.Cartesian3.magnitude(camera.positionWC), farNow() * 0.75));
    const handler = new C.ScreenSpaceEventHandler(scene.canvas);
    const pickAt = (pos) => { const hit = scene.drillPick(pos, 4, 10, 10).find((o) => o && o.collection === bbs && M.has(o.id) && (M.get(o.id).ta.show)); return hit ? M.get(hit.id).p : null; };
    handler.setInputAction((c) => { const p = pickAt(c.position); if (p) select(p, false); }, C.ScreenSpaceEventType.LEFT_CLICK);
    let hoverT = 0;
    handler.setInputAction((mv) => { if (hoverT) return; hoverT = setTimeout(() => { hoverT = 0; if (!widget.isDestroyed()) scene.canvas.style.cursor = pickAt(mv.endPosition) ? "pointer" : ""; }, 80); }, C.ScreenSpaceEventType.MOUSE_MOVE);
    gwait.hidden = true;
    const gone = setInterval(() => { if (root.isConnected) return; clearInterval(gone); if (!handler.isDestroyed()) handler.destroy(); if (!widget.isDestroyed()) widget.destroy(); S0.ready = false; }, 1000);
    Object.assign(S0, { globeReady: true, scene,
      screenOf: (i) => { const m = M.get(i); if (!m) return null; const w = C.SceneTransforms.worldToWindowCoordinates(scene, m.pos), b = scene.canvas.getBoundingClientRect(); return w ? { x: b.x + w.x, y: b.y + w.y } : null; } });
  }

  /* ================================================================ the closest approach, to scale (V1) */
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
    const cg = { pa, pb, d, toLocal, fromLocal, B, C: toLocal([0, 0, 0]), h0: R0 - RE, lat0, lon0 };
    cg.tracks = () => cg._tr || (cg._tr = [pa, pb].map((f) => { const ln = []; for (let t = -SPAN; t <= SPAN; t += 6) ln.push(fromLocal(f(t))); return ln; }));
    cg.land = () => cg._land || (cg._land = LAND.map((rings) => rings.map((r) => r.map((q) => toLocal(ecef(q[1], q[0], RE))))));
    cg.grat = () => { if (cg._grat) return cg._grat; const L = [];
      for (let lon = -180; lon < 180; lon += 10) { const ln = []; for (let lat = -80; lat <= 80; lat += 2) ln.push(toLocal(ecef(lat, lon, RE))); L.push(ln); }
      for (let lat = -80; lat <= 80; lat += 10) { const ln = []; for (let lon = -180; lon <= 180; lon += 2) ln.push(toLocal(ecef(lat, lon, RE))); L.push(ln); }
      return (cg._grat = L); };
    return (p._enc = cg);
  }
  function issLine(km) { const n = km * 1000 / ISS_M;
    const cmp = n >= 9.5 ? `about ${Number(n.toPrecision(2)).toLocaleString("en-GB")} times the length of` : n >= 1.5 ? `about ${Math.round(n)} times the length of` : n >= 0.75 ? "about the length of" : "shorter than";
    return `${kmTxt(km)} is ${cmp} the International Space Station (${ISS_M} m end to end; ${ISS_SRC}).`; }
  // the small globe in the corner: where on Earth, and the two ground tracks
  function miniGlobe(cv, size, cg) {
    const dpr = Math.min(2, devicePixelRatio || 1); if (cv.width !== Math.round(size * dpr)) { cv.width = cv.height = Math.round(size * dpr); cv.style.width = cv.style.height = `${size}px`; }
    const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, size, size);
    const l0 = cg.lon0 * RAD, p0 = cg.lat0 * 0.75 * RAD, R = size / 2 - 2, cx = size / 2, cy = size / 2;
    const proj = (lon, lat) => { const l = lon * RAD - l0, f = lat * RAD, cosc = Math.sin(p0) * Math.sin(f) + Math.cos(p0) * Math.cos(f) * Math.cos(l);
      return [cx + R * Math.cos(f) * Math.sin(l), cy - R * (Math.cos(p0) * Math.sin(f) - Math.sin(p0) * Math.cos(f) * Math.cos(l)), cosc >= 0]; };
    if (TEX) {   // the Earth picture, orthographic, centred on the pass
      const n = Math.round(size * dpr), img = g.createImageData(n, n), px = img.data, Rp = R * dpr, c0 = n / 2, sp = Math.sin(p0), cp = Math.cos(p0), col = [0, 0, 0];
      for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
        const xx = (i + 0.5 - c0) / Rp, yy = -(j + 0.5 - c0) / Rp, rr = xx * xx + yy * yy; if (rr > 1) continue;
        const zz = Math.sqrt(1 - rr), lat = Math.asin(zz * sp + yy * cp), lon = l0 + Math.atan2(xx, zz * cp - yy * sp);
        earthColour(TEX, Math.cos(lat) * Math.cos(lon), Math.cos(lat) * Math.sin(lon), Math.sin(lat), col, 0);
        const o = (j * n + i) * 4; px[o] = col[0]; px[o + 1] = col[1]; px[o + 2] = col[2]; px[o + 3] = 255;
      }
      g.setTransform(1, 0, 0, 1, 0, 0); g.putImageData(img, 0, 0); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    } else { g.beginPath(); g.arc(cx, cy, R, 0, TAU); g.fillStyle = "#0b1a2e"; g.fill(); }
    g.fillStyle = "#2c3a4c";
    if (!TEX) for (const rings of LAND) for (const ring of rings) { const pts = ring.map((q) => proj(q[0], q[1])); if (!pts.some((q) => q[2])) continue;
      g.beginPath(); pts.forEach((q, i) => { const s = q[2] ? q : [cx + (q[0] - cx) / (Math.hypot(q[0] - cx, q[1] - cy) || 1) * R, cy + (q[1] - cy) / (Math.hypot(q[0] - cx, q[1] - cy) || 1) * R]; if (i) g.lineTo(s[0], s[1]); else g.moveTo(s[0], s[1]); }); g.fill(); }
    g.beginPath(); g.arc(cx, cy, R, 0, TAU); g.strokeStyle = "rgba(120,170,255,.6)"; g.lineWidth = 1; g.stroke();
    cg.tracks().forEach((ln, i) => { g.beginPath(); let on = false; for (const q of ln) { const s = proj(q[0], q[1]); if (s[2]) { if (on) g.lineTo(s[0], s[1]); else g.moveTo(s[0], s[1]); } on = s[2]; } g.strokeStyle = i ? COLB : COLA; g.lineWidth = 1.8; g.stroke(); });
  }

  function closeView() {
    const cvMain = h("canvas", { tabindex: 0 }), cvGlobe = h("canvas", { "aria-hidden": "true" });
    const mainBox = h("div", { class: "x-cp-cvmain" }, cvMain), view = h("div", { class: "x-cp-cv" }, mainBox, h("div", { class: "x-cp-inset" }, cvGlobe));
    const chart = h("div", { class: "x-cp-sep" }), scale = h("p", { class: "x-cp-fine" }), sepNote = h("p", { class: "x-cp-fine" });
    const clock = h("b", { class: "x-cp-clock" }), gapNow = h("span", { class: "x-cp-gapnow" }), spdNow = h("span", { class: "x-cp-spd" });
    const hud = h("div", { class: "x-cp-hud", "aria-hidden": "true" }, clock, gapNow, spdNow), lv = h("p", { class: "x-cp-sr", "aria-live": "polite" });
    const slider = h("input", { type: "range", min: -1000, max: 1000, step: 1, value: 0, "aria-label": "Time around the closest moment: finer near the middle" }), sLo = h("span", { "aria-hidden": "true" }), sHi = h("span", { "aria-hidden": "true" });
    const playB = h("button", { type: "button", class: "x-cp-btn x-cp-play", text: "▶ Play" });
    const backB = h("button", { type: "button", class: "x-cp-btn", "aria-label": "Step back", title: "Step back", text: "◀" }), fwdB = h("button", { type: "button", class: "x-cp-btn", "aria-label": "Step forward", title: "Step forward", text: "▶" });
    const closeB = h("button", { type: "button", class: "x-cp-btn", text: "Closest moment" }), flyB = h("button", { type: "button", class: "x-cp-btn", text: "Back out to the globe" }), resetB = h("button", { type: "button", class: "x-cp-btn", text: "Reset view" });
    let speed = "auto";
    const spdSeg = segCtl("Playback speed", [["auto", "Auto"], ["1", "Real time"], ["0.1", "1/10"], ["0.01", "1/100"], ["0.001", "1/1000"]], (k) => k === speed, (k) => { speed = k; spdSeg.paint(); place(); }, "x-cp-spdseg");
    const legend = h("ul", { class: "x-cp-cvkey" });
    const more = h("details", { class: "x-cp-det" }, h("summary", { text: "What is to scale, and what is not" }), h("p", { class: "x-cp-fine" }));
    const strip = h("div", { class: "x-cp-cvstrip" }, hud,
      h("div", { class: "x-cp-ctl" }, playB, h("span", { class: "x-cp-stepg", role: "group", "aria-label": "Step" }, backB, fwdB), closeB, flyB, resetB),
      h("label", { class: "x-cp-tslider" }, h("span", { class: "x-cp-sr", text: "Time" }), sLo, slider, sHi),
      h("div", { class: "x-cp-spdrow" }, h("p", { class: "x-cp-fl", text: "Playback speed" }), spdSeg), legend);
    const el = h("div", { class: "x-cp-a3" }, view, strip, lv, scale, h("h3", { class: "x-cp-seph", text: "The distance between them" }), chart, sepNote, more);
    let p = null, cg = null, t = 0, yaw = 0, pitch = 0, yaw0 = 0, fly = 1, flyRaf = 0, playing = false, raf = 0, lastNow = 0, Tp = 3, Tc = 1, Ts = 3, r0 = 0.01, stepDt = 0.02, Dnear = 10, bg = null, tiny = null, bgKey = "", W = 0, H = 0, viewPending = false, pitch0 = 13 * RAD;
    const PITCH0 = 13 * RAD, dprOf = () => Math.min(2, devicePixelRatio || 1);
    const tOf = (u) => Tp * Math.sign(u) * Math.abs(u / 1000) ** 3, uOf = (s) => Math.sign(s) * Math.cbrt(Math.abs(s) / Tp) * 1000;
    const rate = (s) => speed === "auto" ? Math.min(1, r0 * cg.d(s) / p.miss) : Number(speed);
    const rateTxt = (r) => r >= 0.95 ? "real time" : `1/${n0(Number((1 / r).toPrecision(2)))} of real time`;
    const clockTxt = (s) => { const a = Math.abs(s); return a < 0.00005 ? "T 0 · closest" : a < 0.1 ? `T${s < 0 ? "−" : "+"}${(a * 1000).toFixed(a < 0.01 ? 2 : 1)} ms` : `T${s < 0 ? "−" : "+"}${a < 10 ? a.toFixed(2) : a.toFixed(1)} s`; };
    const font = () => getComputedStyle(el).fontFamily || "sans-serif";
    const halo = (g, s, x, y, o = {}) => { g.font = `${o.bold ? "700 " : ""}${o.size || 11}px ${font()}`; g.textAlign = o.align || "left"; g.textBaseline = "middle"; g.lineJoin = "round"; g.lineWidth = 4; g.strokeStyle = "rgba(2,3,5,.9)"; g.strokeText(s, x, y); g.fillStyle = o.color || "#cbd5e1"; g.fillText(s, x, y); };
    const pathTs = []; for (let s = -SPAN; s <= SPAN + 1e-9; s += (Math.abs(s) < 10 ? (Math.abs(s) < 2 ? 0.5 : 2) : 5)) pathTs.push(s);

    function camera(yawV = yaw, pitchV = pitch, flyV = fly) {
      const e = flyV * flyV * (3 - 2 * flyV), D = Math.exp(lerp(Math.log(3.3 * (RE + cg.h0)), Math.log(Dnear), e)), pt = lerp(78 * RAD, pitchV, e);
      const yf = -Math.PI / 2, yw = yf + ((yawV - yf + Math.PI * 3) % TAU - Math.PI) * e;   // from far away north is up, as on the globe; it turns to the chosen angle on the way down
      const dir = [Math.cos(pt) * Math.cos(yw), Math.cos(pt) * Math.sin(yw), Math.sin(pt)], pos = vmul(dir, D), f = vmul(dir, -1), r = vunit(vcross(f, [0, 0, 1])), u = vcross(r, f);
      return { pos, f, r, u, D, e, F: (H / 2) / Math.tan(25 * RAD), cx: W / 2, cy: H * lerp(0.5, 0.4, e) };
    }
    const prj = (c, q) => { const v = vsub(q, c.pos), z = vdot(v, c.f); return [c.cx + c.F * vdot(v, c.r) / z, c.cy - c.F * vdot(v, c.u) / z, z]; };
    function earthBg(g, c) {
      const Cc = cg.C, o = vsub(c.pos, Cc), dc = vlen(o), nrm = vmul(o, 1 / dc), hp = RE * RE / dc, K = dc * dc - RE * RE, orr = vdot(o, c.r), near = 1;
      g.fillStyle = "#020305"; g.fillRect(0, 0, W, H);
      if (TEX) {   // the Earth picture: each pixel's line of sight met with the Earth (coarser while the camera moves)
        const st = fly < 1 || drag ? 2 : 1, tw = Math.ceil(W / st), th = Math.ceil(H / st), Bq = cg.B;
        if (!tiny) tiny = document.createElement("canvas"); if (tiny.width !== tw || tiny.height !== th) { tiny.width = tw; tiny.height = th; }
        const tg = tiny.getContext("2d"), img = tg.createImageData(tw, th), px = img.data, col = [0, 0, 0];
        for (let j = 0; j < th; j++) for (let i = 0; i < tw; i++) {
          const x = (i + 0.5) * st - c.cx, y = c.cy - (j + 0.5) * st, k = (j * tw + i) * 4;
          const d0 = c.f[0] * c.F + c.r[0] * x + c.u[0] * y, d1 = c.f[1] * c.F + c.r[1] * x + c.u[1] * y, d2 = c.f[2] * c.F + c.r[2] * x + c.u[2] * y;
          const a = d0 * d0 + d1 * d1 + d2 * d2, b = 2 * (o[0] * d0 + o[1] * d1 + o[2] * d2), disc = b * b - 4 * a * K;
          px[k + 3] = 255;
          if (disc < 0) { px[k] = 2; px[k + 1] = 3; px[k + 2] = 5; continue; }
          const tt = (-b - Math.sqrt(disc)) / (2 * a); if (tt <= 0) { px[k] = 2; px[k + 1] = 3; px[k + 2] = 5; continue; }
          const q0 = o[0] + d0 * tt, q1 = o[1] + d1 * tt, q2 = o[2] + d2 * tt;
          earthColour(TEX, (Bq.e[0] * q0 + Bq.n[0] * q1 + Bq.u[0] * q2) / RE, (Bq.e[1] * q0 + Bq.n[1] * q1 + Bq.u[1] * q2) / RE, (Bq.e[2] * q0 + Bq.n[2] * q1 + Bq.u[2] * q2) / RE, px, k);
        }
        tg.putImageData(img, 0, 0); g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high"; g.drawImage(tiny, 0, 0, W, H);
      }
      g.fillStyle = "#0b1a2e";   // without the picture, the ocean: for each row of the picture, the stretch where the line of sight meets the Earth
      if (!TEX) for (let y = 0; y < H; y++) { const A = vadd(vmul(c.f, c.F), vmul(c.u, c.cy - y - 0.5)), oA = vdot(o, A), AA = vdot(A, A), a = orr * orr - K, b = 2 * oA * orr, cc = oA * oA - AA * K, xs = [-c.cx, W - c.cx];
        if (Math.abs(a) > 1e-9) { const disc = b * b - 4 * a * cc; if (disc > 0) { const s = Math.sqrt(disc); xs.push((-b - s) / (2 * a), (-b + s) / (2 * a)); } } else if (Math.abs(b) > 1e-12) xs.push(-cc / b);
        const pts = xs.filter((x) => x >= -c.cx && x <= W - c.cx).sort((x, y2) => x - y2);
        for (let i = 0; i + 1 < pts.length; i++) { const xm = (pts[i] + pts[i + 1]) / 2; if (a * xm * xm + b * xm + cc >= 0 && oA + xm * orr < 0) g.fillRect(c.cx + pts[i], y, pts[i + 1] - pts[i], 1.05); } }
      const Hc = vadd(Cc, vmul(nrm, hp)), Rh = Math.sqrt(Math.max(0, RE * RE - hp * hp)), seen = (q) => vdot(vsub(q, Cc), nrm) >= hp;
      const arc = (p1, p2, out) => { const a = vunit(vsub(p1, Hc)), b = vunit(vsub(p2, Hc)), ang = Math.acos(Math.max(-1, Math.min(1, vdot(a, b)))); if (ang < 0.03) return; const n = Math.ceil(ang / 0.06), sn = Math.sin(ang);
        for (let i = 1; i < n; i++) { const w = i / n; out.push(vadd(Hc, vmul(vadd(vmul(a, Math.sin((1 - w) * ang) / sn), vmul(b, Math.sin(w * ang) / sn)), Rh))); } };
      const cap = (ringPts) => { const n = ringPts.length, vis = ringPts.map(seen), i0 = vis.indexOf(true); if (i0 < 0) return null; if (!vis.includes(false)) return ringPts; const out = []; let pend = null;
        for (let k = 0; k < n; k++) { const a = ringPts[(i0 + k) % n], b = ringPts[(i0 + k + 1) % n], va = vis[(i0 + k) % n], vb = vis[(i0 + k + 1) % n]; if (va) out.push(a);
          if (va !== vb) { const da = vdot(vsub(a, Cc), nrm), db = vdot(vsub(b, Cc), nrm), s = (hp - da) / (db - da), I = vadd(Cc, vmul(vunit(vsub(vadd(a, vmul(vsub(b, a), s)), Cc)), RE)); if (va) { out.push(I); pend = I; } else { if (pend) arc(pend, I, out); out.push(I); pend = null; } } }
        return out; };
      const nearClip = (poly) => { const out = [], zf = (q) => vdot(vsub(q, c.pos), c.f) - near; for (let i = 0; i < poly.length; i++) { const a = poly[i], b = poly[(i + 1) % poly.length], za = zf(a), zb = zf(b); if (za >= 0) out.push(a); if ((za >= 0) !== (zb >= 0)) out.push(vadd(a, vmul(vsub(b, a), za / (za - zb)))); } return out; };
      g.fillStyle = "#2c3a4c"; g.strokeStyle = "rgba(160,180,205,.45)"; g.lineWidth = 0.7;
      if (!TEX) for (const rings of cg.land()) { g.beginPath(); let any = false;
        for (const rr of rings) { let poly = cap(rr); if (!poly || poly.length < 3) continue; poly = nearClip(poly); if (poly.length < 3) continue; any = true; poly.forEach((q, i) => { const s = prj(c, q); if (i) g.lineTo(s[0], s[1]); else g.moveTo(s[0], s[1]); }); g.closePath(); }
        if (any) { g.fill("evenodd"); g.stroke(); } }
      const lines = (set, style, lw) => { g.strokeStyle = style; g.lineWidth = lw; g.beginPath(); for (const ln of set) { let on = false; for (const q of ln) { const ok = seen(q) && vdot(vsub(q, c.pos), c.f) > near; if (ok) { const s = prj(c, q); if (on) g.lineTo(s[0], s[1]); else g.moveTo(s[0], s[1]); } on = ok; } } g.stroke(); };
      if (!TEX) lines(cg.grat(), "rgba(160,180,205,.13)", 0.6);
      const b1 = vunit(vcross(nrm, Math.abs(nrm[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0])), b2 = vcross(nrm, b1), limb = []; for (let i = 0; i <= 180; i++) { const a = i / 180 * TAU; limb.push(vadd(Hc, vadd(vmul(b1, Rh * Math.cos(a)), vmul(b2, Rh * Math.sin(a))))); }
      g.strokeStyle = "rgba(120,170,255,.7)"; g.lineWidth = 1.6; g.beginPath(); let on = false; for (const q of limb) { const ok = vdot(vsub(q, c.pos), c.f) > near; if (ok) { const s = prj(c, q); if (on) g.lineTo(s[0], s[1]); else g.moveTo(s[0], s[1]); } on = ok; } g.stroke();
      [cg.pa, cg.pb].forEach((f, i) => lines([pathTs.map((s) => vadd(Cc, vmul(vunit(vsub(f(s), Cc)), RE)))], i ? "rgba(242,196,107,.35)" : "rgba(60,201,184,.35)", 1.2));
    }
    const horizonY = (c) => { const o = vsub(c.pos, cg.C), dip = Math.acos(Math.min(1, RE / vlen(o))), look = Math.asin(Math.max(-1, Math.min(1, -c.f[2]))); return Math.max(12, Math.min(H - 30, c.cy + c.F * Math.tan(dip - look) - 9)); };
    // The opening view, worked out from the two objects' positions and motion alone (no randomness): the gap between
    // them close to upright on screen but leaning (about 15 degrees off vertical), seen nearly side-on, the two paths
    // clearly apart on screen, and the Earth in the lower part of the picture.
    function bestView() {
      const keepW = W, keepH = H; W = 400; H = 280;   // judged on a fixed frame, so the answer depends on the pass alone
      try { return bestViewIn(); } finally { W = keepW; H = keepH; }
    }
    function bestViewIn() {
      const a0 = cg.pa(0), b0 = cg.pb(0), g3 = vsub(b0, a0), gl3 = vlen(g3) || 1e-9;
      const da = vunit(vsub(cg.pa(0.05), cg.pa(-0.05))), db = vunit(vsub(cg.pb(0.05), cg.pb(-0.05))), arm = Math.max(gl3, 0.05);
      const sang = (c, q, dir) => { const A = prj(c, q), B2 = prj(c, vadd(q, vmul(dir, arm))); return Math.atan2(B2[1] - A[1], B2[0] - A[0]); };
      const apart = (x, y) => { let d = Math.abs(x - y) % Math.PI; return Math.min(d, Math.PI - d) / RAD; };   // angle between two screen lines, 0 to 90
      let best = null;
      for (let pd = 8; pd <= 72; pd += 4) for (let yd = 0; yd < 360; yd += 4) {
        const c = camera(yd * RAD, pd * RAD, 1), A = prj(c, a0), Bp = prj(c, b0);
        if (A[2] <= 0 || Bp[2] <= 0) continue;
        const gx = Bp[0] - A[0], gy = Bp[1] - A[1], tilt = Math.atan2(Math.abs(gx), Math.abs(gy)) / RAD;   // 0 = upright
        const side = Math.hypot(gx, gy) / (c.F * gl3 / ((A[2] + Bp[2]) / 2));                                   // 1 = side-on
        const ga = Math.atan2(gy, gx), pa = sang(c, a0, da), pb = sang(c, b0, db);
        const hz = c.cy + c.F * Math.tan(Math.acos(Math.min(1, RE / vlen(vsub(c.pos, cg.C)))) - Math.asin(Math.max(-1, Math.min(1, -c.f[2]))));
        let score = Math.abs(tilt - 15) + Math.max(0, 0.75 - side) * 120 + Math.max(0, 25 - apart(pa, pb)) * 1.5 + Math.max(0, 30 - Math.min(apart(pa, ga), apart(pb, ga))) * 1.5;
        if (hz < 0.12 * H || hz > 0.62 * H) score += 40;   // the horizon in the upper half, Earth below
        score += Math.abs(pd - 24) * 0.05;
        if (!best || score < best.score - 1e-9) best = { score, yaw: yd * RAD, pitch: pd * RAD };
      }
      return best;
    }
    function draw() {
      if (!p || !size()) return; view._w = W;
      if (viewPending) { viewPending = false; const b = bestView(); if (b) { yaw0 = yaw = b.yaw; pitch0 = pitch = b.pitch; } }
      const c = camera(), dpr = dprOf(), key = [W, H, c.D.toFixed(3), yaw.toFixed(4), pitch.toFixed(4), fly.toFixed(4), p.i].join("|");
      if (key !== bgKey || !bg) { if (!bg) bg = document.createElement("canvas"); if (bg.width !== cvMain.width || bg.height !== cvMain.height) { bg.width = cvMain.width; bg.height = cvMain.height; }   // resize only when the size changes: a new backing store every frame of a flight piles up GPU work
        const bgc = bg.getContext("2d"); bgc.setTransform(dpr, 0, 0, dpr, 0, 0); earthBg(bgc, c); bgKey = key; }
      const g = cvMain.getContext("2d"); g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(bg, 0, 0); g.setTransform(dpr, 0, 0, dpr, 0, 0);
      const zn = c.D * 0.03, o = vsub(c.pos, cg.C), K = vdot(o, o) - RE * RE;
      const hid = (q) => { const d = vsub(q, c.pos), L = vlen(d), b = vdot(o, d) / L, disc = b * b - K; return b < 0 && disc > 0 && -b - Math.sqrt(disc) < L; };   // behind the Earth
      const line3 = (pts, style, lw, alpha) => { g.strokeStyle = style; g.lineWidth = lw; g.globalAlpha = alpha; g.lineCap = "round"; g.beginPath();
        for (let i = 0; i + 1 < pts.length; i++) { let a = pts[i], b = pts[i + 1]; if (hid(a) || hid(b)) continue; const za = vdot(vsub(a, c.pos), c.f), zb = vdot(vsub(b, c.pos), c.f); if (za < zn && zb < zn) continue;
          if (za < zn) a = vadd(a, vmul(vsub(b, a), (zn - za) / (zb - za))); else if (zb < zn) b = vadd(b, vmul(vsub(a, b), (zn - zb) / (za - zb))); const s1 = prj(c, a), s2 = prj(c, b); g.moveTo(s1[0], s1[1]); g.lineTo(s2[0], s2[1]); }
        g.stroke(); g.globalAlpha = 1; g.lineCap = "butt"; };
      const objs = [[cg.pa, COLA, p.ea], [cg.pb, COLB, p.eb]], closeUp = c.e > 0.85;
      for (const [f, col, er] of objs) {
        if (closeUp && er) { const sp = vlen(vsub(f(0.5), f(-0.5))), hl = er.m / sp, n = 8, pts = []; for (let i = -n; i <= n; i++) pts.push(f(Math.max(-SPAN, Math.min(SPAN, hl * i / n)))); line3(pts, col, 14, 0.18); }
        line3(pathTs.map(f), "#05070c", closeUp ? 5 : 3.6, 0.6);
        line3(pathTs.map(f), col, closeUp ? 2.6 : 2, 1);
      }
      const a0 = cg.pa(0), b0 = cg.pb(0);
      if (closeUp) { line3([a0, b0], "#ffffff", 1.8, 1); const A = prj(c, a0), Bq = prj(c, b0);
        for (const [q, col] of [[A, COLA], [Bq, COLB]]) { g.beginPath(); g.arc(q[0], q[1], 4.5, 0, TAU); g.fillStyle = "#05070c"; g.fill(); g.lineWidth = 1.6; g.strokeStyle = col; g.stroke(); }
        const glen = Math.hypot(Bq[0] - A[0], Bq[1] - A[1]) || 1, nx = -(Bq[1] - A[1]) / glen, ny = (Bq[0] - A[0]) / glen, sg = ny > 0 ? -1 : 1;
        halo(g, kmTxt(p.miss), Math.max(34, Math.min(W - 34, (A[0] + Bq[0]) / 2 + nx * sg * 18)), Math.max(14, (A[1] + Bq[1]) / 2 + ny * sg * 18), { size: 14, bold: true, align: "center", color: "#fff" });
        halo(g, `Earth's surface, ${n0(cg.h0)} km below`, 10, H - 14); halo(g, "horizon", W - 10, horizonY(c), { align: "right", color: "#a9c8ff" });
      } else if (c.e < 0.5) { const s = prj(c, [0, 0, 0]); halo(g, "the close pass", s[0] + 12, s[1] - 12, { color: "#fff", size: 12 }); }
      for (const [f, col] of objs) { const q = f(t); if (hid(q)) continue; const s = prj(c, q); if (s[2] < zn || s[0] < -10 || s[0] > W + 10 || s[1] < -10 || s[1] > H + 10) continue; g.beginPath(); g.arc(s[0], s[1], closeUp ? 6 : 3.5, 0, TAU); g.fillStyle = col; g.fill(); g.lineWidth = 1.5; g.strokeStyle = "#05070c"; g.stroke(); }
    }
    function size() {
      const w = Math.round(mainBox.clientWidth); if (!w) return false; W = w; H = Math.round(Math.min(400, Math.max(260, W * 0.7)));
      const dpr = dprOf(); if (cvMain.width !== Math.round(W * dpr) || cvMain.height !== Math.round(H * dpr)) { cvMain.width = Math.round(W * dpr); cvMain.height = Math.round(H * dpr); cvMain.style.height = `${H}px`; bgKey = ""; }
      return true;
    }
    let drawQ = 0; const redraw = () => { if (!drawQ) drawQ = requestAnimationFrame(() => { drawQ = 0; draw(); }); };

    function drawSep() {
      const w = Math.round(chart.clientWidth); if (!w || !p) return; chart._w = w;
      const Hh = 190, m = { l: 44, r: 14, t: 26, b: 34 }, pw = w - m.l - m.r, ph = Hh - m.t - m.b, N = 80, E = p.E;
      const top = Math.max(cg.d(Tc), cg.d(-Tc)), step = niceStep(top, 4), ymax = Math.ceil(top / step) * step, sx = (s) => m.l + (s + Tc) / (2 * Tc) * pw, sy = (v) => m.t + (1 - Math.min(v, ymax) / ymax) * ph;
      const svg = S("svg", { viewBox: `0 0 ${w} ${Hh}`, height: Hh, role: "img", "aria-label": `Distance between ${p.A} and ${p.B} over ${fmt(2 * Tc, Tc < 5 ? 1 : 0)} seconds round their closest moment: it falls to ${kmTxt(p.miss)} and rises again; it does not reach zero.` });
      if (E !== null) svg.append(S("rect", { class: "x-cp-band-e", x: m.l, y: sy(E), width: pw, height: m.t + ph - sy(E) }), S("text", { class: "x-cp-bandt", x: m.l + pw - 4, "text-anchor": "end", y: Math.abs(sy(E) - sy(p.miss)) < 26 ? m.t + 11 : Math.max(m.t + 11, sy(E) - 5), text: E >= ymax ? `typical error, about ${kmTxt(E)}: taller than this chart` : Math.abs(sy(E) - sy(p.miss)) < 26 ? `shaded: typical error, about ${kmTxt(E)}` : `typical error, about ${kmTxt(E)}` }));
      for (let v = 0; v <= ymax + 1e-9; v += step) svg.append(S("line", { class: v === 0 ? "x-cp-zero" : "x-cp-grid", x1: m.l, x2: m.l + pw, y1: sy(v), y2: sy(v) }), S("text", { class: "x-cp-tick", x: m.l - 6, y: sy(v) + 4, "text-anchor": "end", text: fmt(v, step < 1 ? (step < 0.1 ? 2 : 1) : 0) }));
      svg.append(S("text", { class: "x-cp-tick", x: m.l - 6, y: m.t - 12, "text-anchor": "end", text: "km" }));
      const sl = (s) => `${fmt(Math.abs(s), Math.abs(s) < 5 ? 1 : 0)} s`;
      for (const [s, lab, an] of [[-Tc, `${sl(Tc)} before`, "start"], [0, "closest", "middle"], [Tc, `${sl(Tc)} after`, "end"]]) svg.append(S("text", { class: "x-cp-tick", x: sx(s), y: m.t + ph + 16, "text-anchor": an, text: lab }));
      let d = ""; for (let i = 0; i <= N; i++) { const s = -Tc + 2 * Tc * i / N; d += `${i ? "L" : "M"}${sx(s).toFixed(1)},${sy(cg.d(s)).toFixed(1)}`; }
      const curL = S("line", { class: "x-cp-cur", y1: m.t, y2: m.t + ph }), dot = S("circle", { r: 5, class: "x-cp-curd" });
      svg.append(S("path", { class: "x-cp-sepl", d }), S("line", { class: "x-cp-mind", x1: sx(0), x2: sx(0), y1: sy(p.miss), y2: sy(0) }), S("circle", { cx: sx(0), cy: sy(p.miss), r: 3.5, class: "x-cp-minp" }),
        S("text", { class: "x-cp-mint", x: sx(0), y: sy(p.miss) - 9, "text-anchor": "middle", text: `closest: ${kmTxt(p.miss)}` }), curL, dot);
      chart.replaceChildren(svg); chart._g = { sx, sy, cur: curL, dot };
      const scrub = (e) => { const r = svg.getBoundingClientRect(), x = (e.clientX - r.left) * (w / (r.width || 1)); stop(); set(Math.max(-Tc, Math.min(Tc, -Tc + (x - m.l) / pw * 2 * Tc))); };
      let down = false; svg.addEventListener("pointerdown", (e) => { down = true; svg.setPointerCapture(e.pointerId); scrub(e); }); svg.addEventListener("pointermove", (e) => { if (down) scrub(e); });
      svg.addEventListener("pointerup", () => { down = false; }); svg.addEventListener("pointercancel", () => { down = false; });
    }
    function place() {
      if (!p) return; const zero = Math.abs(t) < 0.00005, gap = zero ? p.miss : Math.max(cg.d(t), p.miss), r = rate(t);
      clock.textContent = clockTxt(t); gapNow.textContent = `${kmTxt(gap)} apart`;
      spdNow.textContent = speed === "auto" ? `${playing ? `Now ${rateTxt(r)}` : "Auto speed"}: slowed down near the closest approach` : speed === "1" ? "Real time: this is how fast it is" : `Slowed to ${rateTxt(r)}`;
      const Gc = chart._g; if (Gc) { const on = Math.abs(t) <= Tc * 1.0001, x = Gc.sx(Math.max(-Tc, Math.min(Tc, t))); Gc.cur.setAttribute("x1", x); Gc.cur.setAttribute("x2", x); Gc.dot.setAttribute("cx", x); Gc.dot.setAttribute("cy", Gc.sy(zero ? p.miss : cg.d(t))); Gc.cur.style.display = Gc.dot.style.display = on ? "" : "none"; }
    }
    const set = (s) => { t = Math.max(-Tp, Math.min(Tp, s)); slider.value = String(Math.round(uOf(t))); redraw(); place(); };
    const stop = () => { if (playing && p) lv.textContent = `Paused at ${clockTxt(t)}, ${kmTxt(Math.max(cg.d(t), p.miss))} apart`; playing = false; cancelAnimationFrame(raf); playB.textContent = "▶ Play"; if (p) place(); };
    const tick = (now) => { if (!playing) return; if (!el.isConnected) { stop(); return; } const dt = Math.min(0.05, (now - lastNow) / 1000); lastNow = now; const nt = t + rate(t) * dt; set(Math.min(nt, Ts)); if (nt >= Ts) { stop(); return; } raf = requestAnimationFrame(tick); };
    playB.addEventListener("click", () => { if (playing) { stop(); return; } if (!p) return;
      if (reduced()) { set(0); say("Reduced motion: jumped to the closest moment"); return; }
      Ts = speed === "auto" ? Tp : Math.min(Tp, Math.max(6 * Number(speed), stepDt * 4)); if (t >= Ts - 1e-6 || t < -Ts || Math.abs(t) < 0.00005) set(-Ts);
      if (fly < 1) flyTo(1);
      playing = true; lastNow = performance.now(); playB.textContent = "❚❚ Pause"; place(); raf = requestAnimationFrame(tick); });
    backB.addEventListener("click", () => { stop(); set(Math.round((t - stepDt) / stepDt) * stepDt); });
    fwdB.addEventListener("click", () => { stop(); set(Math.round((t + stepDt) / stepDt) * stepDt); });
    slider.addEventListener("input", () => { stop(); set(tOf(Number(slider.value))); });
    closeB.addEventListener("click", () => { stop(); set(0); });
    function flyTo(target) { cancelAnimationFrame(flyRaf); flyB.textContent = target ? "Back out to the globe" : "Fly in to the close pass";
      if (reduced()) { fly = target; redraw(); return; }
      const from = fly, T0 = performance.now(), dur = 2600 * Math.abs(target - from) + 1; const stepF = (now) => { if (!el.isConnected) return; const u = Math.min(1, (now - T0) / dur); fly = from + (target - from) * u; draw(); if (u < 1) flyRaf = requestAnimationFrame(stepF); }; flyRaf = requestAnimationFrame(stepF); }
    flyB.addEventListener("click", () => flyTo(fly > 0.5 ? 0 : 1));
    resetB.addEventListener("click", () => { yaw = yaw0; pitch = pitch0; if (fly < 1) flyTo(1); redraw(); say("View reset"); });
    let drag = null;
    cvMain.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, yaw, pitch }; cvMain.setPointerCapture(e.pointerId); });
    cvMain.addEventListener("pointermove", (e) => { if (!drag) return; yaw = drag.yaw - (e.clientX - drag.x) * 0.01; pitch = Math.max(-4 * RAD, Math.min(86 * RAD, drag.pitch + (e.clientY - drag.y) * 0.008)); redraw(); });
    const endDrag = () => { if (!drag) return; drag = null; bgKey = ""; redraw(); };   // the full-detail Earth once the view settles cvMain.addEventListener("pointerup", endDrag); cvMain.addEventListener("pointercancel", endDrag);
    cvMain.addEventListener("keydown", (e) => { const mv = { ArrowLeft: [-0.12, 0], ArrowRight: [0.12, 0], ArrowUp: [0, 0.08], ArrowDown: [0, -0.08] }[e.key]; if (!mv) return; e.preventDefault(); yaw += mv[0]; pitch = Math.max(-4 * RAD, Math.min(86 * RAD, pitch + mv[1])); redraw(); });
    new ResizeObserver(() => { if (Math.round(mainBox.clientWidth) !== view._w) { draw(); drawSep(); place(); } }).observe(view);
    const show = (p2) => { stop(); cancelAnimationFrame(flyRaf); p = p2; cg = encounter(p); t = 0; slider.value = "0"; bgKey = "";
      const r = vsub(cg.pb(0), cg.pa(0)), rh = Math.hypot(r[0], r[1]);
      yaw0 = yaw = (rh > 1e-6 ? Math.atan2(r[1], r[0]) + Math.PI / 2 : 0) + 22 * RAD; Dnear = Math.max(0.25, Math.min(70, p.miss * 5.5));
      pitch0 = pitch = PITCH0; viewPending = true;   // replaced by bestView() at the first draw with a size
      const far = Math.min(8 * p.miss, 60); Tc = Math.max(0.05, Math.min(SPAN, Math.sqrt(Math.max(far * far - p.miss * p.miss, 1e-4)) / Math.max(p.vrel, 0.05))); Tp = Math.max(Tc, Math.min(SPAN, 3)); Ts = Tp;
      let acc = 0; const n = 400; for (let i = 0; i < n; i++) acc += p.miss / cg.d(-Tp + 2 * Tp * (i + 0.5) / n) * (2 * Tp / n); r0 = Math.min(1, acc / 10);   // Auto: the whole pass takes about 10 seconds, slowest at the closest moment
      stepDt = Number(Math.max(0.0001, 0.05 * p.miss / Math.max(p.vrel, 0.05)).toPrecision(1));
      const tl = `${fmt(Tp, Tp < 10 ? 1 : 0)} s`; sLo.textContent = `−${tl}`; sHi.textContent = `+${tl}`;
      scale.textContent = issLine(p.miss);
      legend.replaceChildren(h("li", {}, h("i", { style: `border-color:${COLA}` }), p.A), h("li", {}, h("i", { style: `border-color:${COLB}` }), p.B), h("li", {}, h("i", { class: "x-cp-gapk" }), "gap at the closest moment"),
        ...(p.ea || p.eb ? [h("li", {}, h("i", { class: "x-cp-errk" }), "where it could be along its path (typical error)")] : []));
      const el1 = (o, e) => e ? `${o.nice} about ${kmTxt(e.m)}` : `${o.nice} not measured`;
      more.lastChild.textContent = `Everything in the picture is to scale: the Earth, its horizon, the two paths and the gap, seen from a point about ${kmTxt(Dnear)} from the two objects. The paths are the two objects' predicted positions and speeds at the closest moment, moved a few minutes forward and back under gravity and the Earth's turning. The dots are drawn far bigger than the objects so you can see them. Playback is slowed down: at ${p.vrel.toFixed(1)} km/s the two cover the last ${kmTxt(THR)} in ${fmt(THR / Math.max(p.vrel, 0.05), 2)} s. Each step is ${stepDt} s. Shaded lengths show where each object could be along its path: the typical error SatTrack measured on 2025 data (${el1(p.a, p.ea)}; ${el1(p.b, p.eb)}), a middle value, not a limit and not a chance of anything; the shading's width is not to scale.${p.E !== null && p.E > p.miss ? " The shaded lengths are longer than the gap: that is why this distance is marked uncertain." : ""}`;
      sepNote.textContent = `It does not reach zero: ${kmTxt(p.miss)} at the closest. The axis starts at 0 and shows ${fmt(2 * Tc, Tc < 5 ? 2 : 0)} s; two minutes either side they are about ${n0(cg.d(SPAN))} km apart.${p.E === null ? "" : " Inside the shaded band a gap is smaller than the typical error."} Tap or drag the chart to move the time.`;
      cvMain.setAttribute("aria-label", `${p.A} and ${p.B} at their closest approach, ${kmTxt(p.miss)} apart, drawn to scale with the Earth and its horizon behind them. Drag, or use the arrow keys, to turn the view.`);
      view._w = -1; chart._w = -1;
      requestAnimationFrame(() => miniGlobe(cvGlobe, 76, cg));
      fly = 1; flyB.textContent = "Back out to the globe";
      if (!reduced() && el.isConnected) { fly = 0; flyTo(1); }
      draw(); drawSep(); place(); };
    const refresh = () => { bgKey = ""; if (p) { redraw(); miniGlobe(cvGlobe, 76, cg); } };
    return { el, show, stop, refresh, state: () => ({ t, fly, playing, speed, d0: p ? cg.d(0) : null, yaw, pitch, earth: !!TEX }) };
  }
}
