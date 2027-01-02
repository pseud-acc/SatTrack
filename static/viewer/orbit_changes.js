// Events > Orbit changes (design rounds 23 and 24; the owner's picks, 17-18 Dec 2026: M2 trail, S1 shells, G2 recency).
//
// Loaded on demand by assets/09_explore.js for div.x-oc-ev (app/core/orbit_changes.py). Two views, by data-oc-view:
//
// "recent" - Recent manoeuvres, in the round 22 house style of Events > Close passes:
// - The globe fills the picture, nothing selected. Each satellite with a likely manoeuvre in the chosen window is a
//   small dot where it is now (SGP4 from the tracker's element sets, /data/objects.json, with the tracker's
//   satellite.js) with a short trail behind it along its track (M2; owner, 17 Dec 2026: "gives the impression of space
//   thrusters"): longer = moved more, fainter = longer ago. Colour by operator (default), constellation or height band,
//   never by direction (owner, 16 Dec 2026). Satellites only (D-092): the file holds payloads only.
// - A Filter rail top left opens a drawer (Colour by, Show, When, How much); the filters in use show as chips in the
//   band under the picture and set the globe, the table and every count. A small key sits bottom right.
// - Tapping a trail or a row opens one card a third of the picture wide (a sheet on phones): the latest change, the
//   orbit among the busy shells (S1), its height chart with each manoeuvre as a labelled step, the band's measured
//   confidence, and links to its whole orbit history, the tracker and its own page.
// - The table below groups by how recent (default, owner 18 Dec 2026: G2) or by operator, in sections that fold (each
//   section's state kept per browser) with "Open or close all".
//
// "history" - Orbit history: pick a satellite (search, or browse lists) and see its whole life: the height chart with
// its five biggest changes labelled, where it flies (S1), its manoeuvres (grouped by how recent or how big, folding)
// and its close passes (each opens on Events > Close passes). The address is /in-orbit/orbit-history/<SATCAT number>.
//
// Times: "how long ago" counts from the data's own time (generated_at), which the pipeline refreshes every run.
// Every data string is written with textContent.

import { EARTH_LOOK, NIGHT_SHADE, narrowScreen, SOFTWARE_RESOLUTION_SCALE, softwareRenderer, webglRenderer, makeSkyBox,
         addSeaIce, addCityLights, addMoon, addRim } from "./globe_look.js";

const RE = 6378.135, MU = 398600.4418, DAY = 86400000;
const MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
const ROWS0 = 6, ROWS_MORE = 10;
const S0 = window.sattrackOrbitChanges = { ready: false, error: null, view: null, records: 0, shown: 0, selected: null };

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
const fdt = (iso) => { const d = new Date(iso); return `${d.getUTCDate()} ${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}, ${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())} UTC`; };
const fday = (iso) => { const d = new Date(iso); return `${d.getUTCDate()} ${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}`; };
const kmTxt = (v) => { const a = Math.abs(v); return a < 1 ? `${Math.round(a * 1000 / 10) * 10} m` : `${a < 10 ? a.toFixed(1) : n0(a)} km`; };
const chgTxt = (m) => `${m.height_change_km >= 0 ? "Raised" : "Lowered"} ${kmTxt(m.height_change_km)}`
  + (Math.abs(m.inclination_change_deg || 0) >= 0.01 ? `, tilt ${m.inclination_change_deg > 0 ? "+" : "−"}${Math.abs(m.inclination_change_deg).toFixed(2)}°` : "");
const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp01 = (v) => Math.max(0, Math.min(1, v));
const heightOf = (r) => r && r.mean_motion > 0 ? Math.cbrt(MU / (r.mean_motion * 2 * Math.PI / 86400) ** 2) - RE : null;   // (perigee + apogee) / 2
const store = { get: (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } } };

const ICON = {
  filter: () => { const s = S("svg", { viewBox: "0 0 24 24", width: "18", height: "18", "aria-hidden": "true" }); s.append(S("path", { d: "M3 5h18l-7 8v6l-4 2v-8z", fill: "none", stroke: "currentColor", "stroke-width": "2", "stroke-linejoin": "round" })); return s; },
  close: () => { const s = S("svg", { viewBox: "0 0 24 24", width: "16", height: "16", "aria-hidden": "true" }); s.append(S("path", { d: "M6 6l12 12M18 6L6 18", stroke: "currentColor", "stroke-width": "2", "stroke-linecap": "round" })); return s; },
  chev: () => { const s = S("svg", { viewBox: "0 0 24 24", width: "14", height: "14", "aria-hidden": "true", class: "x-oc-chev" }); s.append(S("path", { d: "M6 9l6 6 6-6", fill: "none", stroke: "currentColor", "stroke-width": "2", "stroke-linecap": "round" })); return s; },
  trail: (col) => { const s = S("svg", { viewBox: "0 0 28 12", width: "28", height: "12", "aria-hidden": "true" }); const id = `g${Math.random().toString(36).slice(2, 8)}`; const g = S("linearGradient", { id, x1: "0", x2: "1", y1: "0", y2: "0" }); g.append(S("stop", { offset: "0", "stop-color": col, "stop-opacity": "0" }), S("stop", { offset: "1", "stop-color": col, "stop-opacity": "1" })); const d = S("defs"); d.append(g); s.append(d, S("path", { d: "M2 6H22", stroke: `url(#${id})`, "stroke-width": "3", "stroke-linecap": "round" }), S("circle", { cx: "23", cy: "6", r: "3", fill: col })); return s; },
};

// the size of a change, in buckets (design round 23), and how a trail encodes it
const MAG = [["m1", "Under 1 km", (a) => a < 1], ["m2", "1 to 10 km", (a) => a >= 1 && a < 10], ["m3", "10 to 100 km", (a) => a >= 10 && a < 100], ["m4", "100 km or more", (a) => a >= 100]];
const lenOf = (mag) => clamp01((Math.log10(Math.max(0.05, mag)) + 1.3) / 3.6);   // 0..1: 50 m .. 200 km on a log scale
const alphaOf = (ageMs) => 1 - 0.68 * clamp01(ageMs / (30 * DAY));             // fainter = longer ago, over 30 days
const WHEN = [["d1", "Last 24 hours", 1], ["d7", "Last 7 days", 7], ["d30", "Last 30 days", 30]];
const RECENT = [["d1", "Last 24 hours", 1], ["d7", "Earlier this week", 7], ["d30", "Earlier this month", 30], ["old", "Older", Infinity]];

/* ================================================================ shared: data */
async function getJSON(url) {
  const res = await fetch(url, { credentials: "same-origin" });
  if (!res.ok) { const e = new Error(`${url}: ${res.status}`); e.status = res.status; throw e; }
  return res.json();
}
let OBJECTS = null;
function objects() { return OBJECTS || (OBJECTS = getJSON("/data/objects.json").then((d) => new Map(d.records.map((r) => [r.satcat_id, r])))); }

// The busy heights the shells view draws beside an orbit, worked out from the tracker's current element sets (no
// figures typed in): the ISS, the typical (median) height of working Starlink and GPS satellites and of the
// satellite's own constellation, and the geostationary height (from the Earth's turning). Each is a thin band
// (owner, 18 Dec 2026: narrow, so the satellite's own line stands out). Each carries what its tooltip says. The ISS is
// left out of its own drawing (its line is the satellite's).
const BAND_HALF_KM = 1.5;
function referenceShells(objs, own, selfId) {
  const out = [];
  // label: its name on the drawing, muted, fixed at the left end of its line; short: in a shared label; title: the tooltip's first line; what: in the sentence
  const add = (v, kind, label, short, title, what, detail) => out.push({ v, h0: v - BAND_HALF_KM, h1: v + BAND_HALF_KM, kind, label, short, title, what, detail });
  const iss = objs.get(25544);
  if (iss && heightOf(iss) && selfId !== 25544) { const v = heightOf(iss); add(v, "iss", "ISS", "ISS", "ISS", "the ISS", `${n0(v)} km, the space station's height today`); }
  const median = (test) => { const a = [...objs.values()].filter((r) => r.object_type === "PAYLOAD" && r.operational_status === "Active" && test(r)).map(heightOf).filter((v) => v !== null).sort((x, y) => x - y);
    return a.length >= 5 ? [a[Math.floor((a.length - 1) / 2)], a.length] : null; };
  const typical = (name, test) => { const m = median(test); if (m !== null) add(m[0], "typical", `Typical ${name}`, name, `Typical ${name} height`, `the typical ${name} height`,
    `${n0(m[0])} km (median of ${n0(m[1])} working ${name === "Starlink" ? "Starlinks" : `${name} satellites`})`); };
  typical("Starlink", (r) => r.satellite_constellation_name === "Starlink");
  if (own && own !== "Starlink") typical(own, (r) => r.satellite_constellation_name === own);
  typical("GPS", (r) => (r.satellite_system_names || "").includes("GPS"));
  const sidereal = 86164.0905, geo = Math.cbrt(MU * (sidereal / (2 * Math.PI)) ** 2) - RE;   // 35,786 km
  add(geo, "geo", "Geostationary", "Geostationary", "Geostationary height", "the geostationary height", `${n0(geo)} km, where one orbit takes a day`);
  return out;
}

// The height range the shells view draws: every height it may show (for the slider, every day's mean height in the
// chosen span and the height now), with room above and below, so the satellite's line never leaves the drawing as the
// slider moves (owner, 19 Dec 2026: no control may give an empty view). A space station's drawing also takes in the ISS.
// Busy heights are drawn only when they fall inside this range (the ISS, GPS and geostationary heights are noise for
// a satellite far from them; owner, 19 Dec 2026).
function shellsRange(heights, refs, isStation) {
  let lo0 = Infinity, hi0 = -Infinity;
  const take = (v) => { if (v !== null && v !== undefined && Number.isFinite(v)) { lo0 = Math.min(lo0, v); hi0 = Math.max(hi0, v); } };
  heights.forEach(take);
  if (isStation) { const iss = refs.find((s) => s.kind === "iss"); if (iss) take(iss.v); }
  if (lo0 === Infinity) return null;
  const spread = hi0 - lo0, pad = Math.max(30 - spread / 2, 0.15 * spread + 5);   // at least 60 km drawn
  return { lo: Math.max(0, lo0 - pad), hi: hi0 + pad };
}
Object.assign(S0, { shellsRange });   // for the browser tests: the shipped rule itself

/* ================================================================ shared: the shells view (S1) */
// A zoomed band around the heights, drawn to scale inside as curved shells, with the busy heights that fall in it,
// above a curved strip of the Earth's surface; a break mark says the space between the ground and the band isn't
// drawn. Owner, 17 Dec 2026: "I did like the orbital shells"; round 26 (18 Dec 2026) picked A, the Earth's edge.
// Every line is named, in three places that never meet (owner, 19 Dec 2026): the busy heights' short names ("ISS",
// "Starlink"; the tooltip says "Typical Starlink height") beyond the left ends of their lines, the satellite's height next to its dot (it moves with the slider), and the scale beyond the
// right ends. The scale takes one even step, every line labelled: the step is the smallest that leaves room for every
// label, never a label skipped. Busy heights closer than a label's height share one label ("ISS · Starlink"); if that
// is too long for the room, only the one nearer the middle of the range is drawn, so no line is ever left unnamed. The
// busy heights' names depend only on the range, so they never move with the slider; the satellite's label dodges. A scale or
// busy-height line breaks under the satellite's label rather than run through it, and no label overlaps another label
// or a line (owner, 18 Dec 2026). Each named line can be hovered, tapped or focused for what it is, its height and its
// date, in the gradual bands' tooltip.
const SHELL_FONT = { "x-oc-gridt": 9, "x-oc-reft": 9, "x-oc-satt": 10, "x-oc-eartht": 9 };
const SHELL_STEPS = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000];
const SHELL_LABEL_PX = 14;   // the least space between two labels' baselines, in the drawing's units
const SHELL_NAME_MAX = 100;  // the widest busy-height name, in the drawing's units (a wider shared name loses a height)
function shellsSvg(now, lo, hi, refs, label, satWords) {
  const W = 340, H = 172, cy = 740, RE = 600, EANG = 1.0;   // the Earth's top at y = 140
  let cx = W / 2, ANG = 0.16;   // set below: the shells fill the width the labels leave (owner, 19 Dec 2026: about 2/3)
  const R0 = RE + 34, R1 = RE + 130;   // radii of the band's bottom and top edges
  const r = (v) => R0 + (v - lo) / (hi - lo) * (R1 - R0);
  const pt = (rad, ang) => [cx + Math.sin(ang) * rad, cy - Math.cos(ang) * rad];
  const along = (rad, ang = ANG, n = 120) => { const p = []; for (let k = 0; k <= n; k++) p.push(pt(rad, -ang + 2 * ang * k / n)); return p; };
  const arcD = (rad, ang = ANG) => { const [x0, y0] = pt(rad, -ang), [x1, y1] = pt(rad, ang); return `M ${x0} ${y0} A ${rad} ${rad} 0 0 1 ${x1} ${y1}`; };
  const svg = S("svg", { viewBox: `0 0 ${W} ${H}`, class: "x-oc-shells", role: "group", "data-lo": lo.toFixed(2), "data-hi": hi.toFixed(2),
    "aria-label": `${label}: ${n0(now)} km up, drawn from ${n0(lo)} to ${n0(hi)} km above the Earth, with the busy heights nearby` });
  const missing = { sat: [], ref: [], other: [] };   // names with no clear spot, for the key (kept as a safety net)
  const wOf = (text, cls) => text.length * (SHELL_FONT[cls] || 9) * 0.6 + 2;
  const boxOf = (x, y, text, cls, anchor) => { const f = SHELL_FONT[cls] || 9, w = wOf(text, cls), x0 = anchor === "middle" ? x - w / 2 : anchor === "end" ? x - w : x;
    return [x0 - 1.5, y - f - 0.5, x0 + w + 1.5, y + 3]; };   // a little room round the glyphs
  const off = (pts, bx, d) => pts.every(([x, y]) => x < bx[0] - d || x > bx[2] + d || y < bx[1] - d || y > bx[3] + d);
  const boxes = [], texts = [];
  const put = (x, y, anchor, cls, text, extra = {}) => { boxes.push(boxOf(x, y, text, cls, anchor)); texts.push(S("text", { x, y, "text-anchor": anchor, class: cls, text, ...extra })); };
  const inView = (bx) => bx[0] >= 0 && bx[2] <= W && bx[1] >= 0 && bx[3] <= H;
  const free = (bx) => boxes.every((o) => o[2] < bx[0] || o[0] > bx[2] || o[3] < bx[1] || o[1] > bx[3]);

  // the scale: one step for the whole drawing, the smallest with room for every label
  const k = (R1 - R0) / (hi - lo);
  const step = SHELL_STEPS.find((s) => s * k >= SHELL_LABEL_PX) || SHELL_STEPS[SHELL_STEPS.length - 1];
  const grid = []; for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) grid.push(v);
  // the busy heights wholly inside the range, grouped where their labels would meet
  let shown = refs.filter((s) => s.h0 >= lo && s.h1 <= hi).sort((a, b) => a.v - b.v)
    .map((s) => ({ ...s, rm: r(s.v), w: Math.max(2, r(s.h1) - r(s.h0)) }));
  const group = (list) => { const gs = []; for (const s of list) { const g = gs[gs.length - 1]; if (g && s.rm - g[g.length - 1].rm < SHELL_LABEL_PX) g.push(s); else gs.push([s]); } return gs; };
  const nameOf = (g) => g.map((s) => s.short).join(" · ");   // short names ("ISS", "Starlink"); the tooltip says it in full
  const midOf = (g) => g.reduce((a, s) => a + s.rm, 0) / g.length;
  const fits = (g) => wOf(nameOf(g), "x-oc-reft") <= SHELL_NAME_MAX;   // a name under a line stays within its left half
  // a group that can't be named loses the height farthest from the middle of the range. This depends only on the range,
  // never on the slider, so the busy heights and their names stay put while the satellite moves (owner, 19 Dec 2026)
  const middle = (lo + hi) / 2;
  for (let pass = 0; pass < 8; pass++) {
    const gs = group(shown), bad = gs.find((g) => g.length > 1 && !fits(g));
    if (!bad) break;
    const far = bad.slice().sort((a, b) => Math.abs(b.v - middle) - Math.abs(a.v - middle))[0];
    shown = shown.filter((s) => s !== far);
  }
  const groups = group(shown).filter((g) => fits(g) || (shown = shown.filter((s) => !g.includes(s)), false));
  // the shells' width: from just right of the widest name to just left of the widest scale label, measured on the top
  // shell (owner, 19 Dec 2026: about 2/3, no empty space). It depends only on the range, never on the slider.
  const leftW = Math.max(0, ...groups.map((g) => wOf(nameOf(g), "x-oc-reft") + 7)) || 10;
  const rightW = Math.max(...grid.map((v) => wOf(`${n0(v)} km`, "x-oc-gridt"))) + 8;
  // the centre stays where the Earth's surface still fills the drawing's width at its foot
  const hc = Math.sqrt(RE * RE - (cy - H) ** 2);
  cx = Math.max(W - hc, Math.min(hc, leftW + (W - leftW - rightW) / 2));
  const half = Math.min(cx - leftW, W - rightW - cx);
  ANG = Math.min(0.5, Math.asin(Math.min(1, half / R1)));

  // the satellite's line and dot, and the Earth's edge, as points for the label test
  const sr = r(now), sy = cy - sr, satPts = along(sr), airPts = along(RE + 4, EANG);
  const gridPts = grid.map((v) => along(r(v))), refPts = shown.map((s) => along(s.rm));
  // the break: two short zigzags in the gap between the surface and the band, with its words beside them
  const gy = cy - (RE + (R0 - RE) / 2) + 2, zx = cx + 40, zigPts = [];
  for (const dy of [-3, 3]) for (let q = 0; q <= 3; q++) zigPts.push([zx + 5 * q, gy + dy]);

  // 1. the busy heights' names, muted, beyond the left ends of their lines, fixed by the range alone
  for (const g of groups) { const [x, y] = pt(midOf(g), -ANG); put(x - 5, y + 3, "end", "x-oc-reft", nameOf(g), { "data-names": g.map((s) => s.short).join("|") }); }
  // 2. the scale's labels, beyond the right ends of its lines
  grid.forEach((v, i) => { const [x, y] = gridPts[i][gridPts[i].length - 1]; put(x + 5, y + 3, "start", "x-oc-gridt", `${n0(v)} km`, { "data-km": String(v) }); });
  // 3. the satellite's height, next to its dot: above it, or just right of it; below when there is no room above. It
  // dodges the names. Best where it crosses nothing; else where it misses only its own line (lines under it break).
  const nowTxt = `${n0(now)} km`;
  const cands = [[cx, sy - 8, "middle"], [cx + 8, sy - 6, "start"], [cx, sy + 15, "middle"], [cx + 8, sy + 14, "start"]];
  const own = (bx) => inView(bx) && free(bx) && off(satPts, bx, 2) && off([[cx, sy]], bx, 5);
  const all = (bx) => own(bx) && gridPts.every((p) => off(p, bx, 1.5)) && refPts.every((p, i) => off(p, bx, shown[i].w / 2 + 1));
  const pick = cands.find(([x, y, a]) => all(boxOf(x, y, nowTxt, "x-oc-satt", a))) || cands.find(([x, y, a]) => own(boxOf(x, y, nowTxt, "x-oc-satt", a)));
  if (pick) put(pick[0], pick[1], pick[2], "x-oc-satt", nowTxt); else missing.sat.push(nowTxt);
  // 4. the break's words, and the Earth's name
  const brk = `0–${n0(lo)} km not drawn`;
  { const c = [[zx - 7, gy + 1, "end"], [cx, gy + 1, "middle"]].find(([x, y, a]) => { const bx = boxOf(x, y, brk, "x-oc-gridt", a); return inView(bx) && free(bx) && off(zigPts, bx, 4) && off(airPts, bx, 4); });
    if (c) put(c[0], c[1], c[2], "x-oc-gridt", brk); else missing.other.push(brk); }
  put(cx, H - 5, "middle", "x-oc-eartht", "Earth's surface");

  // drawing: the Earth, the scale and the busy heights (broken under labels), the satellite, the targets, the words
  const defs = S("defs"), g = S("linearGradient", { id: "x-oc-earth", x1: "0", x2: "0", y1: "0", y2: "1" });
  g.append(S("stop", { offset: "0", "stop-color": "#2a6aa0" }), S("stop", { offset: "1", "stop-color": "#0b1a2c" }));
  defs.append(g); svg.append(defs);
  { const [x0, y0] = pt(RE, -EANG), [x1, y1] = pt(RE, EANG);
    svg.append(S("path", { d: `M ${x0} ${y0} A ${RE} ${RE} 0 0 1 ${x1} ${y1} Z`, class: "x-oc-earth", fill: "url(#x-oc-earth)" })); }   // both ends below the view
  svg.append(S("path", { d: arcD(RE + 4, EANG), class: "x-oc-air", fill: "none" }));
  const broken = (pts, d) => { let s = "", run = 0; for (const q of pts) { if (boxes.every((b) => off([q], b, d))) { s += `${run ? "L" : "M"}${q[0].toFixed(1)},${q[1].toFixed(1)}`; run++; } else run = 0; } return s; };
  grid.forEach((v, i) => svg.append(S("path", { d: broken(gridPts[i], 1.5), class: "x-oc-grid", fill: "none", "data-km": String(v) })));
  shown.forEach((s, i) => svg.append(S("path", { d: broken(refPts[i], s.w / 2 + 1), class: "x-oc-ref", fill: "none", "stroke-width": s.w, "data-kind": s.kind, "data-name": s.short, "data-v": s.v.toFixed(2),
    "data-x0": refPts[i][0][0].toFixed(1), "data-y0": refPts[i][0][1].toFixed(1) })));
  svg.append(S("path", { d: broken(satPts, 2), class: "x-oc-now", fill: "none" }));   // breaks only under a busy height's name
  svg.append(S("circle", { cx, cy: sy, r: 4, class: "x-oc-satdot", "data-h": now.toFixed(3) }));
  for (const dy of [-3, 3]) svg.append(S("path", { d: `M ${zx} ${gy + dy} l 5 -4 l 5 8 l 5 -4`, class: "x-oc-break" }));
  // a named line's target: a wide, unseen stroke on top that takes hover, taps and focus
  const hit = (rad, t, w) => S("path", { d: arcD(rad), class: "x-oc-hit", fill: "none", tabindex: "0", role: "button", "aria-label": `${t} · ${w}`, "data-t": t, "data-w": w });
  for (const s of shown) svg.append(hit(s.rm, s.title, s.detail));
  svg.append(hit(sr, satWords[0], satWords[1]));
  svg.append(...texts);
  return { svg, missing, refsShown: shown.length };
}

// The tooltip the gradual bands use, for any set of targets inside a box: hover, focus, tap or Enter shows the target's
// data-t (bold) and data-w; Escape, leaving the box or tapping elsewhere closes it. `where`: "inside" puts it at the
// target's top edge (a band), "above" just above the target, else below it (a line). Targets can be replaced (bind).
function tipFor(box, where = "inside", extra = "") {
  const tip = h("div", { class: `x-oc-tip${extra ? ` ${extra}` : ""}`, hidden: true });
  box.append(tip);
  let targets = [];
  const hide = () => { tip.hidden = true; targets.forEach((b) => b.classList.remove("x-oc-on")); };
  const show = (r) => {
    targets.forEach((b) => b.classList.toggle("x-oc-on", b === r));
    tip.replaceChildren(h("b", { text: r.dataset.t }), h("br"), r.dataset.w); tip.hidden = false;
    const fb = box.getBoundingClientRect(), rb = r.getBoundingClientRect();
    const left = Math.max(4, Math.min(fb.width - tip.offsetWidth - 4, rb.left + rb.width / 2 - fb.left - tip.offsetWidth / 2));
    let top = rb.top - fb.top + 4;
    if (where === "above") { top = rb.top - fb.top - tip.offsetHeight - 4; if (top < 0) top = rb.bottom - fb.top + 4; }
    tip.style.left = `${left}px`; tip.style.top = `${top}px`;
  };
  const bind = (list) => {
    hide(); targets = list;
    for (const r of list) {
      r.addEventListener("mouseenter", () => show(r));
      r.addEventListener("focus", () => show(r));
      r.addEventListener("blur", (e) => { if (!targets.includes(e.relatedTarget)) hide(); });
      r.addEventListener("click", (e) => { e.stopPropagation(); show(r); });
      r.addEventListener("keydown", (e) => { if (e.key === "Escape") { hide(); } else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); show(r); } });
    }
  };
  box.addEventListener("mouseleave", () => { if (!targets.includes(document.activeElement)) hide(); });
  box.classList.add("x-oc-tipbox"); box._hide = hide;
  return { bind, hide, tip };
}
// tapping anywhere else closes an open tooltip
document.addEventListener("click", () => document.querySelectorAll(".x-oc-tipbox").forEach((f) => f._hide && f._hide()));

// The drawing with its key and tooltip. figure.show(height, [tooltip title, tooltip words]) redraws it at another height
// inside the same range (the slider). The key has one row per kind of line drawn; a name the drawing had no room for
// is written in its row.
function shellsFigure({ now, lo, hi, refs, label, satWords }) {
  const fig = h("figure", { class: "x-oc-shellfig" });
  const pic = h("div", { class: "x-oc-shellpic" }), key = h("ul", { class: "x-oc-skey" });
  fig.append(pic, key);
  const tips = tipFor(pic, "above", "x-oc-tip-line");
  const row = (cls, name, extra) => h("li", {}, h("i", { class: `x-oc-sw ${cls}`, "aria-hidden": "true" }),
    h("span", {}, name, extra.length ? h("span", { class: "x-oc-skeyx", text: `: ${extra.join(", ")}` }) : null));
  fig.show = (v, words) => {
    const { svg, missing, refsShown } = shellsSvg(v, lo, hi, refs, label, words);
    const old = pic.querySelector("svg"); if (old) old.replaceWith(svg); else pic.prepend(svg);
    tips.bind([...svg.querySelectorAll(".x-oc-hit")]);
    // always both rows, one line: "Busy heights" is kept, unseen, when none is drawn, so the height never changes
    const busy = row("x-oc-sw-ref", "Busy heights", missing.ref);
    if (!refsShown) { busy.classList.add("x-oc-off"); busy.setAttribute("aria-hidden", "true"); }
    key.replaceChildren(...[row("x-oc-sw-sat", "This satellite", missing.sat), busy,
      missing.other.length ? h("li", { class: "x-oc-skeyx", text: missing.other.join(", ") }) : null].filter(Boolean));
  };
  fig.show(now, satWords);
  return fig;
}

// "Where it flies" for one satellite's history: the drawing, and a date slider over the span chosen for the height
// chart (owner, 19 Dec 2026: B, "the slider is a good idea"). The slider runs from the span's first day with data to
// "Now" (the latest element set); moving it moves the satellite's line to that day's mean height, held from the last
// day seen when a day has none. The range drawn covers every height it can reach, so the line never leaves the view.
// Previous / Next manoeuvre jump to the day after each manoeuvre in the span; each is a tick on the track, and the
// gradual climbs and descents are faint amber stretches under it.
const SLIDE_PAGE_DAYS = 30;
function whereItFlies({ doc, span, NOW, hNow, refs, name, isStation }) {
  const D = doc.days, n = D.day.length;
  const t = [], v = [];
  for (let i = 0; i < n; i++) if (D.mean_height_km[i] !== null && D.mean_height_km[i] !== undefined) { t.push(Date.parse(D.day[i] + "T00:00:00Z")); v.push(D.mean_height_km[i]); }
  const nowDay = Math.floor(NOW / DAY) * DAY;
  if (!t.length) {   // no history: the drawing at its height now, no slider
    const rg = shellsRange([hNow], refs, isStation);
    return h("div", { class: "x-oc-where" }, h("p", { class: "x-oc-flies", text: shellsSentence(hNow, refs) }), shellsFigure({ now: hNow, ...rg, refs, label: name, satWords: ["This satellite", `${n0(hNow)} km on ${fday(NOW)}`] }));
  }
  // the span, as the height chart works it out (the later of now and the last day, back 365 or 5 x 365 days)
  const endDay = Math.max(nowDay, t[t.length - 1]);
  const end = Math.max(NOW, t[t.length - 1] + DAY / 2);
  const from = span === "year" ? end - 365 * DAY : span === "five" ? end - 5 * 365 * DAY : t[0];
  const startDay = Math.max(t[0], Math.ceil((from - DAY / 2) / DAY) * DAY);
  const N = Math.round((endDay - startDay) / DAY);
  const dayAt = (i) => startDay + i * DAY;
  // the last day with a height on or before a day (else the first after it)
  const seenAt = (d) => { let a = 0, b = t.length - 1, k = -1; while (a <= b) { const m = (a + b) >> 1; if (t[m] <= d) { k = m; a = m + 1; } else b = m - 1; } return k < 0 ? 0 : k; };
  const hNowShown = hNow ?? v[v.length - 1];
  const inSpan = []; for (let i = 0; i < t.length; i++) if (t[i] >= startDay && t[i] <= endDay) inSpan.push(v[i]);
  const rg = shellsRange([...inSpan, v[seenAt(startDay)], hNowShown], refs, isStation);
  // The stops the Previous / Next buttons step through, in date order: the day after each manoeuvre (on or before the
  // last day), and the middle of each stable stretch and each gradual climb or descent (the part inside the span; a
  // stable part shorter than STABLE_MIN_DAYS is left out; a long one gets evenly spaced stops, STABLE_STOP_SHARE). The middle, not the start, so a stop shows the stretch
  // itself rather than the day the manoeuvre before it ended. One stop a day; a manoeuvre's words come first.
  const stops = new Map(), add = (i, e) => { if (!stops.has(i)) stops.set(i, []); stops.get(i).push(e); };
  for (const m of doc.manoeuvres) {
    const d = Math.min(endDay, Math.floor(Date.parse(m.window_end) / DAY) * DAY + DAY);
    if (d >= startDay) add(Math.round((d - startDay) / DAY), { kind: "man", m });
  }
  const idxOf = (iso) => Math.round((Date.parse(iso + "T00:00:00Z") - startDay) / DAY);
  const part = (s) => { const a = Math.max(0, idxOf(s.from)), b = Math.min(N, idxOf(s.to)); return b >= a ? [a, b] : null; };
  const holds = [];
  for (const s of doc._stable || (doc._stable = stableStretches(D.day, D.mean_height_km))) {
    const ab = part(s); if (!ab || ab[1] - ab[0] < STABLE_MIN_DAYS) continue;
    holds.push(ab);
    const len = ab[1] - ab[0], k = Math.max(1, Math.ceil(len / (STABLE_STOP_SHARE * N)));   // evenly, so long spells don't leave long gaps
    for (let q = 0; q < k; q++) add(Math.round(ab[0] + len * (q + 0.5) / k), { kind: "hold", s });
  }
  for (const s of doc._gradual || (doc._gradual = gradualStretches(D.day, D.mean_height_km))) { const ab = part(s); if (ab) add(Math.round((ab[0] + ab[1]) / 2), { kind: "gradual", s }); }
  const stopIdx = [...stops.keys()].sort((a, b) => a - b);
  const stopWords = (i) => {
    const list = stops.get(i); if (!list) return null;
    const ms = list.filter((e) => e.kind === "man").map((e) => e.m);
    if (ms.length) { const m = ms.slice().sort((a, b) => Math.abs(b.height_change_km) - Math.abs(a.height_change_km))[0];
      return `${chgTxt(m)} · ${fday(m.window_end)}${ms.length > 1 ? ` (and ${ms.length - 1} more that day)` : ""}`; }
    const e = list.find((x) => x.kind === "gradual") || list[0];
    return `${e.kind === "gradual" ? gradualText(e.s) : stableText(e.s)} · ${gradualWhen(e.s)}`;
  };
  // what position i shows: [height, readout line 1 (date, bold), its height, readout line 2, tooltip words]
  const at = (i) => {
    const d = dayAt(i), k = seenAt(d);
    if (i === N) return { h: hNowShown, date: "Now", line2: stopWords(i) || `The latest element set, ${fday(NOW)}`, words: `${n0(hNowShown)} km on ${fday(NOW)}`, when: null };
    const held = t[k] !== d;
    return { h: v[k], date: fday(d), when: { date: fday(d), seen: held ? fday(t[k]) : null }, line2: stopWords(i) || (held ? `No reading that day; last seen ${fday(t[k])}` : "That day's mean height"),
      words: `${n0(v[k])} km on ${fday(d)}${held ? ` (last seen ${fday(t[k])})` : ""}` };
  };
  const p0 = at(N), flies = h("p", { class: "x-oc-flies" });
  const fig = shellsFigure({ now: p0.h, ...rg, refs, label: name, satWords: ["This satellite", p0.words] });
  // the slider
  const pos = (i) => `calc(var(--x-oc-th) / 2 + (100% - var(--x-oc-th)) * ${N ? i / N : 1})`;
  const fill = h("span", { class: "x-oc-slfill" });
  const marks = h("span", { class: "x-oc-slmarks", "aria-hidden": "true" });
  for (const s of doc._gradual || (doc._gradual = gradualStretches(D.day, D.mean_height_km))) {
    const a = Math.max(0, Math.round((Date.parse(s.from + "T00:00:00Z") - startDay) / DAY)), b = Math.min(N, Math.round((Date.parse(s.to + "T00:00:00Z") - startDay) / DAY));
    if (b < 0 || a > N || b < a) continue;
    const g = h("span", { class: "x-oc-slg" }); g.style.left = pos(a); g.style.width = `calc((100% - var(--x-oc-th)) * ${N ? (b - a) / N : 0} + 2px)`; marks.append(g);
  }
  for (const [a, b] of holds) { const g = h("span", { class: "x-oc-slh" }); g.style.left = pos(a); g.style.width = `calc((100% - var(--x-oc-th)) * ${N ? (b - a) / N : 0})`; marks.append(g); }
  for (const i of stopIdx) if (stops.get(i).some((e) => e.kind === "man")) { const k = h("span", { class: "x-oc-slm" }); k.style.left = pos(i); marks.append(k); }
  const inp = h("input", { type: "range", class: "x-oc-slin", min: "0", max: String(N), step: "1", value: String(N), "aria-label": "Date shown in the drawing" });
  const read1 = h("p", { class: "x-oc-slr1" }), read2 = h("p", { class: "x-oc-slr2" });
  const readout = h("div", { class: "x-oc-slread", "aria-hidden": "true" }, read1, read2);   // the slider's value text says the same
  const chev = (d) => { const s = S("svg", { viewBox: "0 0 24 24", width: "16", height: "16", "aria-hidden": "true" }); s.append(S("path", { d, fill: "none", stroke: "currentColor", "stroke-width": "2.2", "stroke-linecap": "round", "stroke-linejoin": "round" })); return s; };
  const prev = h("button", { type: "button", class: "x-oc-slbtn", "aria-label": "Previous stop", title: "Previous stop: a manoeuvre, a steady spell or a gradual change" }, chev("M15 6l-6 6 6 6"));
  const next = h("button", { type: "button", class: "x-oc-slbtn", "aria-label": "Next stop", title: "Next stop: a manoeuvre, a steady spell or a gradual change" }, chev("M9 6l6 6-6 6"));
  const count = h("span", { class: "x-oc-slct" });
  const set = (i) => {
    i = Math.max(0, Math.min(N, Math.round(i))); inp.value = String(i);
    const p = at(i);
    fig.show(p.h, ["This satellite", p.words]); flies.textContent = shellsSentence(p.h, refs, p.when);
    read1.replaceChildren(h("b", { text: p.date }), ` · ${n0(p.h)} km`); read2.textContent = p.line2;
    inp.setAttribute("aria-valuetext", `${p.date === "Now" ? `Now, ${fday(NOW)}` : p.date}: ${n0(p.h)} km. ${p.line2}`);
    fill.style.width = `calc((100% - var(--x-oc-th)) * ${N ? i / N : 1})`;
    prev.disabled = !stopIdx.some((s) => s < i); next.disabled = !stopIdx.some((s) => s > i);
    const k = stopIdx.indexOf(i); count.textContent = k >= 0 ? `Stop ${k + 1} of ${n0(stopIdx.length)}` : `${n0(stopIdx.length)} stop${stopIdx.length === 1 ? "" : "s"}`;
  };
  inp.addEventListener("input", () => set(Number(inp.value)));
  inp.addEventListener("keydown", (e) => {   // arrows a day and Home/End are the slider's own; Page Up/Down a month
    if (e.key === "PageUp" || e.key === "PageDown") { e.preventDefault(); set(Number(inp.value) + (e.key === "PageUp" ? SLIDE_PAGE_DAYS : -SLIDE_PAGE_DAYS)); }
  });
  prev.addEventListener("click", () => { const i = Number(inp.value), s = stopIdx.filter((x) => x < i); if (s.length) set(s[s.length - 1]); });
  next.addEventListener("click", () => { const i = Number(inp.value), s = stopIdx.find((x) => x > i); if (s !== undefined) set(s); });
  const steps = stopIdx.length ? h("div", { class: "x-oc-slbtns", role: "group", "aria-label": "Step through its manoeuvres, steady spells and gradual changes" }, prev, count, next)
    : h("span", { class: "x-oc-slnone", text: "Nothing to step through in this span" });
  const slider = h("div", { class: "x-oc-slider" }, readout,
    h("div", { class: "x-oc-sl" }, h("span", { class: "x-oc-sltrack" }), fill, marks, inp),
    h("div", { class: "x-oc-slends" }, h("span", { text: fday(startDay) }), steps, h("span", { class: "x-oc-slnow", text: "Now" })));
  set(N);
  const box = h("div", { class: "x-oc-where" }, flies, fig, slider);
  box.dataset.stops = String(stopIdx.length);
  return box;
}

// One plain sentence from the data: its height against the nearest busy height (owner, 18 Dec 2026). It describes what
// the drawing shows (owner, 19 Dec 2026): "Flies at 423 km, ..." at Now; "On 2 Jul 2026 it flew at 520 km, ..." when the
// slider is on another day (the readout says when a day had no reading, so the sentence stays two lines at most and
// the panel keeps its height). The busy heights are today's.
function shellsSentence(hv, refs, when = null) {
  if (hv === null || hv === undefined) return "";
  const lead = when ? `On ${when.date} it flew at ${n0(hv)} km` : `Flies at ${n0(hv)} km`;
  const near = refs.slice().sort((a, b) => Math.abs(a.v - hv) - Math.abs(b.v - hv))[0];
  if (!near) return `${lead}.`;
  const d = hv - near.v;
  if (Math.abs(d) < 3) return `${lead}, at about ${near.kind === "iss" ? "the same height as the ISS" : near.what}.`;
  const by = Math.abs(d) < 20 ? n0(Math.abs(d)) : n0(Math.round(Math.abs(d) / 5) * 5);
  return `${lead}, about ${by} km ${d < 0 ? "below" : "above"} ${near.what}.`;
}

/* ================================================================ shared: gradual climbs and descents */
// Manoeuvre detection (D-092) finds steps; a slow, continuous climb or descent (a new Starlink climbing on electric
// thrusters, an old one lowering itself) is mostly missed. The height charts shade such stretches faintly in amber, with
// the detail on tap, hover or focus (owner's pick, round 3 "E", 19 Dec 2026; D-107). Worked out here from the daily mean
// heights the history route already returns, separately from manoeuvre detection, by this rule:
const GRADUAL_WINDOW_DAYS = 3;        // rate: the height over a window of this many days (daily points) ahead ...
const GRADUAL_RATE_KM_DAY = 0.5;      // ... moves at least this fast
const GRADUAL_JOIN_GAP_DAYS = 3;      // join: such days with gaps up to this long make one stretch
const GRADUAL_MIN_DAYS = 5;           // keep: a stretch that lasts at least this long ...
const GRADUAL_MIN_KM = 10;            // ... and moves at least this far, net
const GRADUAL_MERGE_GAP_DAYS = 8;     // merge: kept stretches in the same direction less than this far apart are one
// Returns [{from, to, km, days, ongoing}] (from/to: "YYYY-MM-DD"; km: net change, + climbing; ongoing: it runs to the
// last day of data). Days with no height are skipped.
function gradualStretches(day, height) {
  const ds = [], t = [], v = [];
  for (let i = 0; i < day.length; i++) if (height[i] !== null && height[i] !== undefined) { ds.push(day[i]); t.push(Date.parse(day[i] + "T00:00:00Z")); v.push(height[i]); }
  const n = v.length, gap = (a, b) => Math.round((t[b] - t[a]) / DAY), W = GRADUAL_WINDOW_DAYS;
  const runs = []; let cur = null;
  for (let i = 0; i < n; i++) {
    const j = Math.min(i + W, n - 1), k = Math.max(j - W, 0), rate = (v[j] - v[k]) / (gap(k, j) || 1);
    if (Math.abs(rate) < GRADUAL_RATE_KM_DAY) continue;
    const sign = rate > 0 ? 1 : -1;
    if (cur && cur.sign === sign && gap(cur.b, i) <= GRADUAL_JOIN_GAP_DAYS) cur.b = i;
    else { if (cur) runs.push(cur); cur = { a: i, b: i, sign }; }
  }
  if (cur) runs.push(cur);
  const kept = [];
  for (const r of runs) { const b = Math.min(r.b + W, n - 1); if (gap(r.a, b) >= GRADUAL_MIN_DAYS && Math.abs(v[b] - v[r.a]) >= GRADUAL_MIN_KM) kept.push([r.a, b]); }
  const merged = [];
  for (const [a, b] of kept) {
    const p = merged[merged.length - 1];
    if (p && (v[b] - v[a] > 0) === (v[p[1]] - v[p[0]] > 0) && gap(p[1], a) < GRADUAL_MERGE_GAP_DAYS) p[1] = b; else merged.push([a, b]);
  }
  return merged.map(([a, b]) => ({ from: ds[a], to: ds[b], km: v[b] - v[a], days: gap(a, b), ongoing: b === n - 1 }));
}
// "Climbed 37 km in 2 weeks"; "Descending: 31 km in 2 weeks so far" when it runs to the last day; days under 2 weeks
function gradualText(s) {
  const wk = Math.round(s.days / 7), len = wk >= 2 ? `${wk} weeks` : `${s.days} days`, km = Math.round(Math.abs(s.km));
  return s.ongoing ? `${s.km < 0 ? "Descending" : "Climbing"}: ${km} km in ${len} so far` : `${s.km < 0 ? "Descended" : "Climbed"} ${km} km in ${len}`;
}
// "3 Sep to 17 Sep 2026" (the first date's year too when the years differ)
function gradualWhen(s) {
  const a = new Date(s.from + "T00:00:00Z"), b = new Date(s.to + "T00:00:00Z");
  return `${a.getUTCDate()} ${MON[a.getUTCMonth()]}${a.getUTCFullYear() !== b.getUTCFullYear() ? ` ${a.getUTCFullYear()}` : ""} to ${b.getUTCDate()} ${MON[b.getUTCMonth()]} ${b.getUTCFullYear()}`;
}
Object.assign(S0, { gradualStretches, gradualText, gradualWhen });   // for the browser tests: the shipped rule itself

// Stable stretches: where the height holds steady, so the slider's steps also reach the long quiet spells between
// manoeuvres (owner, 19 Dec 2026: "click through stable heights ... as well as manoeuvres"). The rule, from the same
// daily mean heights: from each day, the run of days (readings at most STABLE_GAP_DAYS apart) whose heights all stay
// within a band 2 x STABLE_HALF_KM wide; kept if it lasts at least STABLE_MIN_DAYS, and the next run starts after it.
const STABLE_HALF_KM = 2;         // the heights stay within +/- this of the band's middle ...
const STABLE_MIN_DAYS = 7;        // ... for at least this many days ...
const STABLE_GAP_DAYS = 5;        // ... with no gap in the readings longer than this
const STABLE_STOP_SHARE = 0.3;    // a steady spell longer than this share of the slider's span gets one stop per share
// Returns [{from, to, km, days, ongoing}] (km: the median height over the stretch).
function stableStretches(day, height) {
  const ds = [], t = [], v = [];
  for (let i = 0; i < day.length; i++) if (height[i] !== null && height[i] !== undefined) { ds.push(day[i]); t.push(Date.parse(day[i] + "T00:00:00Z")); v.push(height[i]); }
  const n = v.length, out = [];
  let i = 0;
  while (i < n) {
    let lo = v[i], hi = v[i], j = i;
    while (j + 1 < n && (t[j + 1] - t[j]) / DAY <= STABLE_GAP_DAYS) { const a = Math.min(lo, v[j + 1]), b = Math.max(hi, v[j + 1]); if (b - a > 2 * STABLE_HALF_KM) break; lo = a; hi = b; j++; }
    const days = Math.round((t[j] - t[i]) / DAY);
    if (days >= STABLE_MIN_DAYS) { const s = v.slice(i, j + 1).sort((x, y) => x - y); out.push({ from: ds[i], to: ds[j], km: s[(s.length - 1) >> 1], days, ongoing: j === n - 1 }); i = j + 1; }
    else i++;
  }
  return out;
}
// "Held 540 km for 4 years"; "Holding 540 km: 5 months so far" when it runs to the last day
const longWords = (d) => d < 14 ? `${d} days` : d < 61 ? `${Math.round(d / 7)} weeks` : d < 730 ? `${Math.round(d / 30.44)} months` : `${Math.round(d / 365.25)} years`;
function stableText(s) { return s.ongoing ? `Holding ${n0(s.km)} km: ${longWords(s.days)} so far` : `Held ${n0(s.km)} km for ${longWords(s.days)}`; }
Object.assign(S0, { stableStretches, stableText });

/* ================================================================ shared: the height chart */
// Daily mean height (perigee + apogee) / 2 over a span; each manoeuvre as a labelled step (the biggest `labels` of them
// get their size written), the last 30 days shaded on the short spans.
function heightChart(doc, { span = "life", labels = 5, now, compact = false, height = null } = {}) {
  const D = doc.days, n = D.day.length;
  const W = compact ? 320 : 720, H = height || (compact ? 112 : 210), L = 58, R = 12, T = 6, B = 22;   // height: taller to fill a panel
  const t = D.day.map((d) => Date.parse(d + "T12:00:00Z"));
  const end = Math.max(now || 0, n ? t[n - 1] : Date.now());   // the last day is always inside the plot
  const from = span === "year" ? end - 365 * DAY : span === "five" ? end - 5 * 365 * DAY : (n ? t[0] : end - DAY);
  const pts = []; for (let i = 0; i < n; i++) if (t[i] >= from && D.mean_height_km[i] !== null) pts.push([t[i], D.mean_height_km[i]]);
  const svg = S("svg", { viewBox: `0 0 ${W} ${H}`, class: "x-oc-chart", role: "img" });
  if (pts.length < 2) { svg.setAttribute("aria-label", "Not enough history in this span"); svg.append(S("text", { x: W / 2, y: H / 2, "text-anchor": "middle", class: "x-oc-gridt", text: "Not enough history in this span" })); return svg; }
  let lo = Infinity, hi = -Infinity; for (const [, v] of pts) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
  // the height range runs from a tick below the data to a tick above it, with a little room (owner, 19 Dec 2026)
  const pad = Math.max(1, (hi - lo) * 0.06);
  const ystep = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000].find((s) => (hi - lo + 2 * pad) / s <= 4) || 10000;
  const y0 = Math.floor((lo - pad) / ystep) * ystep, y1 = Math.ceil((hi + pad) / ystep) * ystep;
  const x = (v) => L + (v - from) / Math.max(1, end - from) * (W - L - R), y = (v) => T + (1 - (v - y0) / (y1 - y0)) * (H - T - B);
  svg.setAttribute("aria-label", `Height from ${fday(new Date(pts[0][0]))} to ${fday(new Date(pts[pts.length - 1][0]))}: between ${n0(lo)} and ${n0(hi)} km`);
  for (let v = y0; v <= y1 + 1e-9; v += ystep) { svg.append(S("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "x-oc-grid" })); svg.append(S("text", { x: L - 4, y: y(v) + 3, "text-anchor": "end", class: "x-oc-gridt", text: `${n0(v)} km` })); }
  const y0d = new Date(from).getUTCFullYear(), y1d = new Date(end).getUTCFullYear(), every = Math.max(1, Math.ceil((y1d - y0d + 1) / (compact ? 3 : 8)));
  if (span === "year") {   // the first of every 2nd (or, small, 4th) month in the span, with its whole year
    const f = new Date(from), every = compact ? 4 : 2;
    for (let mo = f.getUTCMonth() + 1, yr = f.getUTCFullYear(); ; mo += every) {
      const m0 = Date.UTC(yr + Math.floor(mo / 12), mo % 12, 1); if (m0 > end) break;
      if (x(m0) < L + 22 || x(m0) > W - R - 22) continue;   // a label would run off the plot
      const d = new Date(m0); svg.append(S("text", { x: x(m0), y: H - 6, "text-anchor": "middle", class: "x-oc-gridt", text: `${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}` }));
    } }
  else for (let yr = y0d + 1; yr <= y1d; yr += every) svg.append(S("text", { x: x(Date.UTC(yr, 0, 1)), y: H - 6, "text-anchor": "middle", class: "x-oc-gridt", text: String(yr) }));
  // gradual climbs and descents: a faint band each, the full plot height, behind the line and the steps
  const stretches = doc._gradual || (doc._gradual = gradualStretches(D.day, D.mean_height_km));
  let bands = 0;
  for (const s of stretches) {
    const ta = Date.parse(s.from + "T12:00:00Z"), tb = Date.parse(s.to + "T12:00:00Z");
    if (tb < from) continue;
    const xa = x(Math.max(ta, from)), xb = x(tb), text = gradualText(s), when = gradualWhen(s);
    svg.append(S("rect", { x: xa.toFixed(1), y: T, width: Math.max(xb - xa, 3).toFixed(1), height: H - T - B, class: "x-oc-band", tabindex: "0",
      role: "button", "aria-label": `${text}, ${when}`, "data-t": text, "data-w": when }));
    bands++;
  }
  if (bands) svg.setAttribute("role", "group");   // its bands can be focused, so the chart is a group with its label
  svg.dataset.bands = String(bands);
  let d = ""; let prev = null;
  for (const [tt, v] of pts) { const gap = prev !== null && tt - prev > 20 * DAY; d += `${d && !gap ? "L" : "M"}${x(tt).toFixed(1)},${y(v).toFixed(1)}`; prev = tt; }
  svg.append(S("path", { d, class: "x-oc-line" }));
  const evs = doc.manoeuvres.filter((m) => Date.parse(m.window_end) >= from);
  // Steps closer than 4 px merge into one (from the first one's old height to the last one's new height), so a burst
  // of changes reads as one step, not a block. Steps are faint; the biggest merged steps (by their whole change) get a
  // dot and their size, never two labels within 60 px, biggest first (the rule the owner approved for the ISS chart,
  // 18 Dec 2026, and the card's chart, 19 Dec 2026).
  const groups = [];
  for (const m of evs.slice().sort((a, b) => Date.parse(a.window_end) - Date.parse(b.window_end))) {
    const xa = x(Date.parse(m.window_end)), g = groups[groups.length - 1];
    if (g && xa - g.x0 < 4) { g.list.push(m); g.x = xa; } else groups.push({ x0: xa, x: xa, list: [m] });   // within 4 px of the group's first
  }
  for (const g of groups) g.km = g.list.reduce((a, m) => a + m.height_change_km, 0);   // the sizes the lists show, added up
  const taken = [];
  for (const g of groups.slice().sort((a, b) => Math.abs(b.km) - Math.abs(a.km))) {
    if (taken.length >= labels) break;
    if (taken.every((v) => Math.abs(v - g.x) > 60)) { g.big = true; taken.push(g.x); }
  }
  for (const g of groups) {
    const ya = y(g.list[0].height_before_km), yb = y(g.list[g.list.length - 1].height_after_km);
    svg.append(S("line", { x1: g.x, x2: g.x, y1: ya, y2: yb, class: g.big ? "x-oc-step" : "x-oc-step x-oc-step2", "data-km": g.km.toFixed(3) }));
    if (g.big) {
      svg.append(S("circle", { cx: g.x, cy: yb, r: compact ? 2.5 : 3, class: "x-oc-stepdot" }));
      const right = g.x > W - R - 50, up = Math.min(ya, yb) - 3;
      svg.append(S("text", { x: right ? g.x - 4 : g.x + 4, y: up < T + 9 ? Math.max(ya, yb) + 11 : up, "text-anchor": right ? "end" : "start", class: "x-oc-stept", text: `${g.km >= 0 ? "+" : "−"}${kmTxt(g.km)}` }));
    }
  }
  return svg;
}

// The chart with its bands' tooltip and, when it has any band, one muted hint line under it. The hint's line is kept
// (blank) when there are none, so the card and the panel don't change height from one satellite or span to the next.
function heightFigure(doc, opts) {
  const svg = heightChart(doc, opts), bands = [...svg.querySelectorAll(".x-oc-band")];
  const hint = h("p", { class: `x-oc-hint${bands.length ? "" : " x-oc-hint-off"}`, "aria-hidden": bands.length ? null : "true",
    text: "Shaded: a gradual climb or descent. Tap or hover one for details." });
  const fig = h("div", { class: "x-oc-chartwrap" }, svg);
  tipFor(fig, "inside").bind(bands);
  fig.append(hint);
  return fig;
}

/* ================================================================ shared: folding, grouped tables */
function foldSection(id, title, count, body, openDefault = true) {
  const key = `st-oc-open-${id}`, saved = store.get(key), open = saved === null ? openDefault : saved === "1";
  const btn = h("button", { type: "button", class: "x-oc-fold", "aria-expanded": String(open) }, ICON.chev(), h("h3", { text: title }), h("span", { class: "x-cp-tct", text: count }));
  const sec = h("section", { class: "x-cp-tsec x-oc-tsec" + (open ? "" : " x-oc-shut"), "data-k": id }, h("header", { class: "x-cp-tsh x-oc-tsh" }, btn), body);
  body.hidden = !open;
  btn.addEventListener("click", () => setOpen(!body.hidden ? false : true));
  function setOpen(v) { body.hidden = !v; btn.setAttribute("aria-expanded", String(v)); sec.classList.toggle("x-oc-shut", !v); store.set(key, v ? "1" : "0"); }
  sec.setOpen = setOpen;
  return sec;
}
function groupBar(choices, current, onPick, onAll) {
  const seg = h("div", { class: "x-oc-seg", role: "group", "aria-label": "Group by" },
    ...choices.map(([k, t]) => h("button", { type: "button", "aria-pressed": String(k === current), "data-g": k, onclick: () => onPick(k) }, t)));
  return h("div", { class: "x-oc-gbar" }, h("span", { class: "x-oc-glab", text: "Group by" }), seg,
    h("button", { type: "button", class: "x-cp-btn x-oc-all", onclick: onAll }, "Open or close all"));
}

/* ================================================================ mount */
export async function mount(root) {
  S0.view = root.dataset.ocView;
  try {
    if (root.dataset.ocView === "history") await mountHistory(root);
    else await mountRecent(root);
  } catch (e) {
    S0.error = String(e && e.message || e);
    console.error("SatTrack orbit changes:", e);
    const w = root.querySelector(".x-cp-wait") || root.appendChild(h("div", { class: "x-cp-wait" }));
    w.textContent = e && e.status === 503 ? "The orbit changes are unavailable just now. Please try again in a minute." : "The orbit changes could not be loaded.";
  }
}

function credits(root, doc) {
  const page = root.closest(".x-oc-page"), extra = page && page.querySelector(".x-oc-extra");
  const lines = (doc && doc.attribution || []).filter((l) => !/^Orbital data: USSPACECOM/.test(l));
  if (extra) { extra.textContent = lines.join(" "); extra.hidden = !lines.length; }
}

// About: the lowest band's measured figures from the recent-manoeuvres file (owner, 18 Dec 2026: keep k = 200 there and
// state its measured false-alarm rate); left hidden when the file doesn't carry them.
function lowBand(root, doc) {
  const page = root.closest(".x-oc-page"), el = page && page.querySelector(".x-oc-lowband");
  const b = doc && (doc.bands || []).find((x) => x.orbit_class === "LEO < 650 km");
  if (!el || !b) return;
  el.textContent = ` ${b.measured_year ? `Measured in ${b.measured_year}` : `Measured over 2004 to ${new Date(Date.parse(doc.generated_at)).getUTCFullYear()}`}: about ${b.false_per_object_year} false alarms per satellite per year, and ${Math.round(b.precision * 100)}% of flagged changes are real manoeuvres.`;
  el.hidden = false;
}

/* ================================================================ Recent manoeuvres */
async function mountRecent(root) {
  const wait = root.querySelector(".x-cp-wait");
  const [doc, objs] = await Promise.all([getJSON("/data/recent_manoeuvres.json"), objects()]);
  credits(root, doc); lowBand(root, doc);
  const NOW = Date.parse(doc.generated_at) || Date.now();
  const BAND = Object.fromEntries((doc.bands || []).map((b) => [b.orbit_class, b]));
  const REFS = new Map();   // per constellation: the busy heights beside a satellite's orbit
  const refsFor = (con) => { if (!REFS.has(con)) REFS.set(con, referenceShells(objs, con)); return REFS.get(con); };
  // one entry per manoeuvre; the satellite's latest manoeuvre is the one its trail shows
  const ALL = doc.records.map((r, i) => {
    const o = objs.get(r.satcat_id) || {};
    return { ...r, i, t: Date.parse(r.window_end), mag: Math.abs(r.height_change_km), o,
      name: r.object_name || o.object_name || `Object ${r.satcat_id}`, op: r.operator_group_name || o.operator_group_name || null,
      con: o.satellite_constellation_name || null, station: o.flag_space_station === 1, launch: o.launch_year || null };
  });
  S0.records = ALL.length;
  if (wait) wait.remove();

  // colour groups: space stations white, then the six commonest values, the rest "Other"
  const CAT = [1, 2, 3, 4, 5, 6].map((k) => token(`--st-cat-${k}`, "#56B4E9")), OTHER = token("--st-cat-other", "#5B6B85"), WHITE = token("--st-fg", "#f1f5f9");
  const BAND_WORDS = { "LEO < 650 km": ["Below 650 km", "flying below 650 km up"], "LEO 650-1000 km": ["650–1,000 km", "flying 650–1,000 km up"],
    "LEO 1000-2000 km": ["1,000–2,000 km", "flying 1,000–2,000 km up"], MEO: ["Medium orbit", "in medium orbit"], GEO: ["Geostationary", "in geostationary orbit"],
    HEO: ["Highly elliptical", "in highly elliptical orbits"] };
  const SCHEMES = { op: ["Operator", (m) => m.op || "Operator not known"], con: ["Constellation", (m) => m.con || "Not in a constellation"], band: ["Height band", (m) => (BAND_WORDS[m.orbit_class] || [m.orbit_class])[0]] };
  function groupsFor(scheme) {
    const f = SCHEMES[scheme][1], count = new Map();
    for (const m of ALL) if (!m.station) count.set(f(m), (count.get(f(m)) || 0) + 1);
    const top = [...count.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([k]) => k);
    const gs = []; if (ALL.some((m) => m.station)) gs.push({ k: "__st", label: "Space stations", col: WHITE, test: (m) => m.station });
    top.forEach((k, j) => gs.push({ k, label: k, col: CAT[j], test: (m) => !m.station && f(m) === k }));
    if (count.size > top.length) gs.push({ k: "__other", label: scheme === "op" ? "Other operators" : "Others", col: OTHER, test: (m) => !m.station && !top.includes(f(m)) });
    return gs;
  }
  const st = { scheme: "op", when: "d7", show: null, mag: new Set(MAG.map((x) => x[0])), sel: null, grp: store.get("st-oc-groupby") || "recent", n: {} };
  let GROUPS = groupsFor(st.scheme); st.show = new Set(GROUPS.map((g) => g.k));
  const groupOf = (m) => GROUPS.find((g) => g.test(m));
  const whenDays = () => WHEN.find((w) => w[0] === st.when)[2];
  const match = (m, skip) => (skip === "when" || NOW - m.t <= whenDays() * DAY) && (skip === "show" || st.show.has(groupOf(m).k)) && (skip === "mag" || MAG.some(([k, , f]) => st.mag.has(k) && f(m.mag)));
  const rows = (skip) => ALL.filter((m) => match(m, skip));
  const latestBySat = (list) => { const out = new Map(); for (const m of list) { const p = out.get(m.satcat_id); if (!p || m.t > p.t) out.set(m.satcat_id, m); } return out; };
  const defaults = () => st.when === "d7" && st.show.size === GROUPS.length && st.mag.size === MAG.length;
  const ago = (t) => { const hrs = (NOW - t) / 3600000; return hrs < 48 ? `${Math.max(1, Math.round(hrs))} h ago` : `${Math.round(hrs / 24)} days ago`; };

  /* ---------------- the picture */
  const live = h("div", { class: "x-cp-sr", "aria-live": "polite" });
  const stage = h("div", { class: "x-cp-stage x-oc-stage" });
  const gl = h("div", { class: "x-cp-gl", role: "img", tabindex: "0", "aria-label": "Globe: each satellite that changed its orbit is a dot where it is now with a short trail behind it; a longer trail means it moved more, a fainter one longer ago. Colours follow the key. The table below lists the same changes." });
  const gwait = h("div", { class: "x-cp-gwait", text: "Loading the globe…" });
  const badge = h("span", { class: "x-cp-badge", hidden: true });
  const railBtn = h("button", { type: "button", class: "x-cp-railbtn", "aria-expanded": "false", "aria-controls": "oc-drawer" }, ICON.filter(), h("span", { text: "Filter" }), badge);
  const rail = h("div", { class: "x-cp-rail" }, railBtn);
  const drawer = h("div", { class: "x-cp-drawer", id: "oc-drawer", hidden: true, role: "dialog", "aria-label": "Filter the orbit changes" });
  railBtn.addEventListener("click", () => setDrawer(drawer.hidden));
  function setDrawer(open) { drawer.hidden = !open; railBtn.setAttribute("aria-expanded", String(open)); if (open) { paintDrawer(); const f = drawer.querySelector("input"); if (f) f.focus(); } }
  function paintDrawer() {
    const radios = (title, name, items, cur, set) => h("fieldset", { class: "x-cp-fg", "data-g": name }, h("legend", { text: title }),
      ...items.map(([k, label, count]) => { const inp = h("input", { type: "radio", name: `oc-${name}`, "data-k": k }); inp.checked = k === cur; inp.addEventListener("change", () => set(k));
        return h("label", { class: "x-cp-frow" }, inp, h("span", { class: "x-cp-fname", text: label }), count === undefined ? null : h("span", { class: "x-cp-fct", text: n0(count) })); }));
    const boxes = (title, name, items, set) => h("fieldset", { class: "x-cp-fg", "data-g": name }, h("legend", { text: title }),
      ...items.map(([k, label, count, col]) => { const inp = h("input", { type: "checkbox", "data-k": k }); inp.checked = set.has(k); inp.addEventListener("change", () => { if (inp.checked) set.add(k); else set.delete(k); update(); });
        return h("label", { class: "x-cp-frow" }, inp, col ? h("i", { class: "x-cp-dot", style: `background:${col}` }) : null, h("span", { class: "x-cp-fname", text: label }), h("span", { class: "x-cp-fct", text: n0(count) })); }));
    const bShow = rows("show"), bWhen = rows("when"), bMag = rows("mag");
    drawer.replaceChildren(
      h("div", { class: "x-cp-dhead" }, h("b", { text: "Filter" }), h("span", { class: "x-cp-dcount", text: `${n0(rows().length)} of ${n0(ALL.length)}` }),
        h("button", { type: "button", class: "x-cp-icon", "aria-label": "Close the filter", onclick: () => { setDrawer(false); railBtn.focus(); } }, ICON.close())),
      radios("Colour by", "scheme", Object.entries(SCHEMES).map(([k, [t]]) => [k, t]), st.scheme, (k) => { st.scheme = k; GROUPS = groupsFor(k); st.show = new Set(GROUPS.map((g) => g.k)); paintKey(); G.recolour(); update(); }),
      boxes("Show", "show", GROUPS.map((g) => [g.k, g.label, bShow.filter((m) => g.test(m)).length, g.col]), st.show),
      radios("When", "when", WHEN.map(([k, t, d]) => [k, t, bWhen.filter((m) => NOW - m.t <= d * DAY).length]), st.when, (k) => { st.when = k; update(); }),
      boxes("How much the height changed", "mag", MAG.map(([k, t, f]) => [k, t, bMag.filter((m) => f(m.mag)).length]), st.mag),
      h("p", { class: "x-cp-dnote", text: `Satellites only. This view goes back ${doc.window_days || 30} days; older changes are in each satellite's orbit history.` }));
  }
  const key = h("div", { class: "x-cp-key x-oc-key", id: "oc-key", role: "group", "aria-label": "Key" });
  // phones: the key folds into a Key button (owner, 18 Dec 2026); on wider screens the button is hidden, the key shown
  const keyBtn = h("button", { type: "button", class: "x-oc-keybtn", "aria-expanded": "false", "aria-controls": "oc-key" }, "Key");
  keyBtn.addEventListener("click", () => { const open = !key.classList.contains("x-oc-keyopen"); key.classList.toggle("x-oc-keyopen", open); keyBtn.setAttribute("aria-expanded", String(open)); });
  function paintKey() {
    key.replaceChildren(...GROUPS.map((g) => h("span", {}, h("i", { style: `background:${g.col}` }), g.label)),
      h("span", { class: "x-oc-keynote" }, ICON.trail(WHITE), "longer = moved more · fainter = longer ago"));
  }
  paintKey();

  const card = h("aside", { class: "x-cp-card x-oc-card", hidden: true, "aria-label": "The chosen satellite", tabindex: "-1" });
  stage.append(gl, gwait, rail, drawer, key, keyBtn, card);
  let histTok = 0;
  function paintCard() {
    const m = st.sel; if (!m) return;
    const g = groupOf(m), b = BAND[m.orbit_class], tok = ++histTok;
    const hNow = heightOf(m.o) ?? m.height_after_km;
    const chartBox = h("div", { class: "x-oc-cchart" }, h("p", { class: "x-oc-wait2", text: "Loading its height history…" }));
    card.replaceChildren(
      h("div", { class: "x-cp-ctop" }, h("div", {},
        h("p", { class: "x-oc-cname" }, h("i", { class: "x-cp-dot", style: `background:${g.col}` }), h("a", { href: `/satellite/${m.satcat_id}`, text: m.name })),
        h("p", { class: "x-cp-when", text: g.label })),
        h("button", { type: "button", class: "x-cp-icon", "aria-label": "Close the card", onclick: () => select(null) }, ICON.close())),
      h("p", { class: "x-oc-latest" }, h("b", { text: chgTxt(m) }), ` between ${fdt(m.window_start)} and ${fdt(m.window_end)} (${ago(m.t)}).`),
      (() => { const refs = refsFor(m.con).filter((x) => !(m.satcat_id === 25544 && x.kind === "iss"));   // the card: its height now, no slider
        return shellsFigure({ now: hNow, ...shellsRange([hNow], refs, m.station), refs, label: m.name, satWords: ["This satellite", `${n0(hNow)} km on ${fday(NOW)}`] }); })(),
      h("dl", { class: "x-oc-facts" },
        h("dt", { text: "Height now" }), h("dd", { text: `${n0(hNow)} km` }),
        h("dt", { text: "Operator" }), h("dd", { text: m.op || "Not known" }),
        h("dt", { text: "Owner" }), h("dd", { text: m.owner_country || m.o.owner_country || "Not known" }),
        h("dt", { text: "Launched" }), h("dd", { text: m.launch ? String(m.launch) : "Not known" }),
        h("dt", { text: "Constellation" }), h("dd", { text: m.con || "None" })),
      chartBox,
      h("p", { class: "x-oc-conf", text: b ? `How sure: for satellites ${(BAND_WORDS[m.orbit_class] || [0, `in the ${m.orbit_class} band`])[1]}, about ${Math.round(b.precision * 100)}% of flagged changes are real manoeuvres; false alarms run at about ${b.false_per_object_year} per satellite per year (${b.measured_year ? `measured in ${b.measured_year}` : "measured 2004 onwards"}).` : "" }),
      h("p", { class: "x-oc-note", text: "Estimated from public element sets: we see the orbit before and after, not the engine firing." }),
      h("div", { class: "x-oc-links" },
        h("a", { class: "x-cp-btn", href: `/in-orbit/orbit-history/${m.satcat_id}`, text: "See its whole orbit history →" }),
        h("a", { class: "x-oc-link", href: `/sat_visualisation#v=1&sat=${m.satcat_id}`, text: "Show in the tracker" })));
    getJSON(`/data/history/${m.satcat_id}.json`).then((hd) => {
      if (tok !== histTok) return;
      chartBox.replaceChildren(h("p", { class: "x-oc-clab", text: "Height over the past year" }), heightFigure(hd, { span: "year", labels: 3, now: NOW, compact: true }));
    }).catch((e) => { if (tok === histTok) chartBox.replaceChildren(h("p", { class: "x-oc-wait2", text: e.status === 404 ? "No longer history for this satellite yet." : "Its height history could not be loaded." })); });
  }

  /* ---------------- the band */
  const band = h("div", { class: "x-cp-band", "aria-live": "polite" });
  function paintBand() {
    const R = rows(), sats = latestBySat(R).size, chips = [];
    const chip = (label, reset) => chips.push(h("span", { class: "x-cp-chip" }, label, h("button", { type: "button", class: "x-cp-chipx", "aria-label": `Remove filter: ${label}`, onclick: () => { reset(); update(); } }, ICON.close())));
    chips.push(h("span", { class: "x-cp-chip x-oc-chipwhen" }, WHEN.find((w) => w[0] === st.when)[1], st.when !== "d7" ? h("button", { type: "button", class: "x-cp-chipx", "aria-label": "Back to the last 7 days", onclick: () => { st.when = "d7"; update(); } }, ICON.close()) : null));
    if (st.show.size !== GROUPS.length) chip(`Show: ${GROUPS.filter((g) => st.show.has(g.k)).map((g) => g.label).join(", ") || "none"}`, () => { st.show = new Set(GROUPS.map((g) => g.k)); });
    if (st.mag.size !== MAG.length) chip(`Change: ${MAG.filter((x) => st.mag.has(x[0])).map((x) => x[1]).join(", ") || "none"}`, () => { st.mag = new Set(MAG.map((x) => x[0])); });
    band.replaceChildren(
      h("span", { class: "x-cp-bn" }, h("b", { class: "x-cp-total", text: n0(R.length) }), ` likely manoeuvres by ${n0(sats)} satellites`, h("span", { class: "x-oc-asof", text: ` · as of ${fday(doc.generated_at)}` })),
      h("span", { class: "x-cp-bchips" }, h("span", { class: "x-cp-blab", text: "Showing" }), ...chips,
        !defaults() ? h("button", { type: "button", class: "x-cp-clear", onclick: () => { st.when = "d7"; st.show = new Set(GROUPS.map((g) => g.k)); st.mag = new Set(MAG.map((x) => x[0])); update(); } }, "Clear all") : null),
      ...(st.sel ? [] : [h("span", { class: "x-cp-bhint", text: "Tap a trail on the globe, or a row below." })]));
    const nOn = (st.when !== "d7") + (st.show.size !== GROUPS.length) + (st.mag.size !== MAG.length);
    badge.hidden = !nOn; badge.textContent = String(nOn);
  }

  /* ---------------- the table */
  const table = h("div", { class: "x-cp-table x-oc-table" });
  function paintTable() {
    const R = rows().sort((a, b) => b.t - a.t);
    const secs = st.grp === "recent"
      ? RECENT.map(([k, t, d], j) => [k, t, R.filter((m) => { const age = NOW - m.t, prev = j ? RECENT[j - 1][2] : 0; return age <= d * DAY && age > prev * DAY; })])
      : GROUPS.map((g) => [g.k, g.label, R.filter((m) => g.test(m))]);
    const out = [];
    for (const [k, title, list] of secs) {
      if (!list.length && st.grp === "recent" && k === "old") continue;
      const lim = st.n[k] || ROWS0, body = h("div", { class: "x-oc-tbody" });
      if (!list.length) body.append(h("p", { class: "x-cp-none", text: "None with these filters." }));
      else {
        const tb = h("tbody");
        for (const m of list.slice(0, lim)) {
          const g = groupOf(m), open = () => { select(m); stage.scrollIntoView({ block: "nearest", behavior: reduced() ? "auto" : "smooth" }); };
          tb.append(h("tr", { class: "x-cp-row", "data-i": m.i, "aria-current": String(m === st.sel), onclick: open },
            h("td", { "data-l": "Satellite" }, h("button", { type: "button", class: "x-cp-rowbtn", "aria-label": `Open ${m.name}`, onclick: (e) => { e.stopPropagation(); open(); } }, h("i", { class: "x-cp-dot", style: `background:${g.col}` }), h("b", { text: m.name }))),
            h("td", { "data-l": "Change", text: chgTxt(m) }),
            h("td", { "data-l": "Operator", text: m.op || "Not known" }),
            h("td", { "data-l": "New orbit first seen (UTC)", text: fdt(m.window_end) })));
        }
        body.append(h("div", { class: "tscroll" }, h("table", { class: "x-rx-table x-oc-tbl" }, h("caption", { class: "x-cp-sr", text: `${title}: likely manoeuvres` }),
          h("thead", {}, h("tr", {}, h("th", { scope: "col", text: "Satellite" }), h("th", { scope: "col", text: "Change" }), h("th", { scope: "col", text: "Operator" }), h("th", { scope: "col", text: "New orbit first seen (UTC)" }))), tb)));
        if (list.length > lim) body.append(h("button", { type: "button", class: "x-cp-btn x-cp-tmore", onclick: () => { st.n[k] = lim + ROWS_MORE; paintTable(); } }, `Show ${Math.min(ROWS_MORE, list.length - lim)} more of ${n0(list.length - lim)}`));
      }
      out.push(foldSection(`recent-${st.grp}-${k}`, title, list.length ? n0(list.length) : "none", body));
    }
    const all = () => { const anyOpen = out.some((s) => !s.classList.contains("x-oc-shut")); out.forEach((s) => s.setOpen(!anyOpen)); };
    table.replaceChildren(groupBar([["recent", "How recent"], ["op", "Operator"]], st.grp === "recent" ? "recent" : "op",
      (k) => { st.grp = k === "recent" ? "recent" : "op"; store.set("st-oc-groupby", st.grp); paintTable(); }, all), ...out);
  }

  function select(m) {
    const was = st.sel; st.sel = m; S0.selected = m ? m.satcat_id : null;
    G.select(m);
    if (!m) { card.hidden = true; stage.classList.remove("x-cp-open"); paintBand(); paintTable(); live.textContent = "Card closed"; return; }
    if (!was) { card.hidden = false; if (!reduced()) { card.classList.remove("x-cp-in"); void card.offsetWidth; card.classList.add("x-cp-in"); } }
    stage.classList.add("x-cp-open");
    if (stage.clientWidth <= 600 && !drawer.hidden) setDrawer(false);
    paintCard(); paintBand(); paintTable();
    live.textContent = `${m.name}: ${chgTxt(m)}, ${fdt(m.window_end)}`;
  }
  function update() {
    const R = rows();
    G.setShown(latestBySat(R));
    if (st.sel && !R.includes(st.sel)) select(null);
    if (!drawer.hidden) { const ins = [...drawer.querySelectorAll("input")], fi = ins.indexOf(document.activeElement); paintDrawer(); if (fi >= 0) { const n = drawer.querySelectorAll("input")[fi]; if (n) n.focus(); } }
    S0.shown = R.length;
    paintBand(); paintTable();
  }

  const viz = h("div", { class: "x-cp-viz" }, stage, band);
  const onEsc = (e) => { if (e.key !== "Escape") return; if (!root.isConnected) { document.removeEventListener("keydown", onEsc); return; }
    const inside = viz.contains(document.activeElement) || document.activeElement === document.body; if (!inside) return;
    if (!drawer.hidden) { setDrawer(false); railBtn.focus(); } else if (st.sel) select(null); };
  document.addEventListener("keydown", onEsc);
  root.append(viz, table, live);
  const G = makeGlobe(root, gl, gwait, { colourOf: (m) => groupOf(m).col, onPick: (id) => { const m = latestBySat(rows()).get(id); if (m) select(m); }, now: Date.now(), dataNow: NOW });
  update();
  S0.ready = true;
  Object.assign(S0, { selectSat: (id) => { const m = latestBySat(rows()).get(id) || ALL.find((x) => x.satcat_id === id); select(m || null); return !!m; },
    rows: () => rows().length, sats: () => latestBySat(rows()).size, groups: () => GROUPS.map((g) => g.label),
    setWhen: (k) => { st.when = k; update(); }, groupBy: () => st.grp });
}

/* ================================================================ the Cesium globe with the trails */
function makeGlobe(root, gl, gwait, opt) {
  const api = { shown: new Map(), sel: null, select(m) { api.sel = m; api.apply && api.apply(); if (m && api.fly) api.fly(m); },
    setShown(map) { api.shown = map; api.apply && api.apply(); }, recolour() { api.rebuild && api.rebuild(); } };
  let webgl = 0; try { const c = document.createElement("canvas"); webgl = c.getContext("webgl2") ? 2 : c.getContext("webgl") ? 1 : 0; } catch (e) { webgl = 0; }
  if (!webgl) { gwait.textContent = "This browser can't draw the globe (it needs WebGL). The table below has the same changes."; S0.globeError = "no WebGL"; return api; }
  const start = () => startCesium(root, gl, gwait, api, webgl, opt).catch((e) => {
    S0.globeError = String(e && e.message || e); console.error("SatTrack orbit changes: the globe could not start", e);
    gl.replaceChildren();
    gwait.replaceChildren(h("p", { text: "The globe could not load. The table below has the same changes." }), h("p", { class: "x-cp-gwhy", text: `What went wrong: ${S0.globeError}` }),
      h("button", { type: "button", class: "x-cp-btn", onclick: () => { gwait.replaceChildren(h("p", { text: "Loading the globe…" })); S0.globeError = null; start(); } }, "Try again"));
    gwait.hidden = false;
  });
  start();
  return api;
}

async function startCesium(root, gl, gwait, api, level, opt) {
  const base = root.dataset.cesium, satjs = root.dataset.satjs;
  if (!base) throw new Error("no Cesium address");
  if (!satjs) throw new Error("no satellite.js address");
  window.CESIUM_BASE_URL = base;
  if (!document.getElementById("sattrack-cesium-css")) document.head.append(Object.assign(document.createElement("link"), { id: "sattrack-cesium-css", rel: "stylesheet", href: `${base}Widgets/CesiumWidget/CesiumWidget.css` }));
  const n = api.tries || 0; api.tries = n + 1;
  const [C, io, prop, tf, objs] = await Promise.all([import(`${base}index.js${n ? `?retry=${n}` : ""}`), import(`${satjs}dist/io.js`), import(`${satjs}dist/propagation.js`), import(`${satjs}dist/transforms.js`), objects()]);
  if (!root.isConnected) return;
  const widget = new C.CesiumWidget(gl, {
    baseLayer: C.ImageryLayer.fromProviderAsync(C.TileMapServiceImageryProvider.fromUrl(C.buildModuleUrl("Assets/Textures/NaturalEarthII"))),
    skyBox: false, creditContainer: document.createElement("div"), shouldAnimate: false, showRenderLoopErrors: false, msaaSamples: 1,
    contextOptions: { requestWebgl1: level < 2 } });
  widget.scene.renderError.addEventListener((sc, err) => console.error("SatTrack orbit changes: the globe stopped drawing", err));
  const scene = widget.scene, camera = scene.camera;
  scene.requestRenderMode = true; scene.maximumRenderTimeChange = Infinity;
  scene.globe.baseColor = C.Color.fromCssColorString(token("--st-globe-base", "#0c1016"));
  scene.globe.showGroundAtmosphere = false;
  if (scene.skyAtmosphere) scene.skyAtmosphere.show = false;
  const darken = (layer) => Object.assign(layer, EARTH_LOOK);
  for (let i = 0; i < scene.imageryLayers.length; i++) darken(scene.imageryLayers.get(i));
  scene.imageryLayers.layerAdded.addEventListener(darken);
  widget.clock.currentTime = C.JulianDate.fromDate(new Date(opt.now));
  scene.globe.enableLighting = true;
  scene.globe.lightingFadeOutDistance = -NIGHT_SHADE * 1e13; scene.globe.lightingFadeInDistance = (1 - NIGHT_SHADE) * 1e13;
  S0.webgl = webglRenderer(scene); S0.softwareDrawing = softwareRenderer(S0.webgl);
  if (S0.softwareDrawing) { widget.resolutionScale = SOFTWARE_RESOLUTION_SCALE; scene.sunBloom = false; }
  else widget.useBrowserRecommendedResolution = false;   // the screen's own pixels, so thin trails aren't jagged (owner, 18 Dec 2026)
  try { scene.sun = new C.Sun(); scene.sun.show = true; } catch (e) { /* works without it */ }
  try { scene.skyBox = makeSkyBox(C, narrowScreen() ? "nasa-1k" : "nasa-2k"); scene.skyBox.show = true; S0.skyShown = true; } catch (e) { scene.skyBox = undefined; S0.skyShown = false; }
  try { addSeaIce(C, scene, () => { S0.iceReady = true; }, (e) => { S0.iceError = String(e); }); } catch (e) { S0.iceError = String(e); }
  try { addCityLights(C, scene, () => { S0.lightsReady = true; }, (e) => { S0.lightsError = String(e); }); } catch (e) { S0.lightsError = String(e); }
  try { addMoon(C, scene, (e) => { S0.moonError = String(e); }); } catch (e) { S0.moonError = String(e); }
  try { addRim(C, scene); } catch (e) { /* works without it */ }
  [300, 1000, 2500, 5000].forEach((ms) => setTimeout(() => { if (!widget.isDestroyed()) scene.requestRender(); }, ms));
  const ctl = scene.screenSpaceCameraController; ctl.enableTilt = false; ctl.enableLook = false; ctl.enableTranslate = false;
  ctl.minimumZoomDistance = 3e5; ctl.maximumZoomDistance = 1.2e8;

  // Each satellite's track at page load: SGP4 from the tracker's element set, Earth-fixed, every 20 s back over the
  // trail's length (up to 12 minutes: a big change draws a long trail).
  const satrec = new Map(), track = new Map();
  const toOmm = (r) => ({ OBJECT_NAME: r.object_name, OBJECT_ID: r.object_id, NORAD_CAT_ID: r.satcat_id, EPOCH: r.epoch, MEAN_MOTION: r.mean_motion, ECCENTRICITY: r.eccentricity,
    INCLINATION: r.inclination, RA_OF_ASC_NODE: r.ra_of_asc_node, ARG_OF_PERICENTER: r.arg_of_pericenter, MEAN_ANOMALY: r.mean_anomaly, EPHEMERIS_TYPE: r.ephemeris_type,
    CLASSIFICATION_TYPE: r.classification_type, ELEMENT_SET_NO: r.element_set_no, REV_AT_EPOCH: r.rev_at_epoch, BSTAR: r.bstar, MEAN_MOTION_DOT: r.mean_motion_dot, MEAN_MOTION_DDOT: r.mean_motion_ddot });
  function trackOf(id, minutes) {
    const k = `${id}:${minutes}`; if (track.has(k)) return track.get(k);
    let s = satrec.get(id);
    if (s === undefined) { const r = objs.get(id); try { s = r ? io.json2satrec(toOmm(r)) : null; if (s && s.error) s = null; } catch (e) { s = null; } satrec.set(id, s); }
    let pts = null;
    if (s) {
      pts = [];
      for (let sec = -minutes * 60; sec <= 0; sec += 10) {
        const d = new Date(opt.now + sec * 1000), pv = prop.propagate(s, d);
        if (!pv || !pv.position || typeof pv.position === "boolean" || !isFinite(pv.position.x)) { pts = null; break; }
        const f = tf.eciToEcf(pv.position, prop.gstime(d));
        pts.push(new C.Cartesian3(f.x * 1000, f.y * 1000, f.z * 1000));
      }
      if (pts && pts.length < 2) pts = null;
    }
    track.set(k, pts); return pts;
  }
  // trails: 1 to 5 minutes of track (owner, 18 Dec 2026: shorter), fading out over 8 pieces
  const PIECES = 8, fade = (s) => 0.1 + 0.9 * ((s + 1) / PIECES) ** 1.5, trailMinutes = (L) => 1 + Math.round(4 * L);
  const lines = scene.primitives.add(new C.PolylineCollection()), dots = scene.primitives.add(new C.PointPrimitiveCollection());
  const BG = C.Color.fromCssColorString("#02030a");
  let M = new Map();
  api.rebuild = () => {
    lines.removeAll(); dots.removeAll(); M = new Map();
    for (const m of api.shown.values()) {
      const L = lenOf(m.mag), minutes = trailMinutes(L), pts = trackOf(m.satcat_id, minutes);
      if (!pts) continue;
      const col = C.Color.fromCssColorString(opt.colourOf(m)), a = alphaOf(opt.dataNow - m.t);
      // the trail in four pieces, fading out behind the satellite, over a dark underlay so it reads on the day side
      const q = Math.max(1, Math.floor((pts.length - 1) / PIECES)), segs = [];
      const under = lines.add({ positions: pts, width: 3.5, material: C.Material.fromType("Color", { color: BG.withAlpha(0.45 * a) }), id: m.satcat_id });
      for (let s = 0; s < PIECES; s++) { const p = pts.slice(s * q, s === PIECES - 1 ? pts.length : (s + 1) * q + 1); if (p.length < 2) continue;
        segs.push(lines.add({ positions: p, width: 2, material: C.Material.fromType("Color", { color: col.withAlpha(a * fade(s)) }), id: m.satcat_id })); }
      const dot = dots.add({ position: pts[pts.length - 1], pixelSize: 5, color: col.withAlpha(Math.max(0.55, a)), outlineColor: BG, outlineWidth: 1, id: m.satcat_id });
      M.set(m.satcat_id, { m, under, segs, dot, col, a });
    }
    S0.trails = M.size;
    api.apply();
  };
  api.apply = () => {
    if (!M.size && api.shown.size) return api.rebuild();
    const ids = new Set([...api.shown.keys()]);
    if ([...M.keys()].some((k) => !ids.has(k)) || [...ids].some((k) => !M.has(k) && trackOf(k, trailMinutes(lenOf(api.shown.get(k).mag))))) return api.rebuild();
    for (const [id, e] of M) {
      const sel = api.sel && api.sel.satcat_id === id, dim = api.sel && !sel, k = dim ? 0.35 : 1;
      e.under.show = !dim; e.dot.pixelSize = sel ? 9 : 5; e.dot.color = e.col.withAlpha(Math.max(0.55, e.a) * k);
      e.dot.outlineColor = sel ? C.Color.WHITE : BG; e.dot.outlineWidth = sel ? 2 : 1;
      e.segs.forEach((s, j) => { s.width = sel ? 3 : 2; s.material.uniforms.color = e.col.withAlpha(e.a * fade(j) * k); });
    }
    scene.requestRender();
  };
  api.rebuild();
  const far = () => { const w = scene.canvas.clientWidth || 1, hh = scene.canvas.clientHeight || 1, half = Math.atan(Math.tan(Math.PI / 6) * Math.min(w, hh) / Math.max(w, hh)); return 6378137 / Math.sin(Math.atan(0.8 * Math.tan(half))); };
  const over = (pos, distance) => ({ destination: C.Cartesian3.multiplyByScalar(C.Cartesian3.normalize(pos, new C.Cartesian3()), distance, new C.Cartesian3()), orientation: { heading: 0, pitch: -Math.PI / 2, roll: 0 } });
  camera.setView(over(C.Cartesian3.fromDegrees(10, 20), far()));
  api.fly = (m) => { const e = M.get(m.satcat_id); if (!e) return; camera.cancelFlight(); const v = over(e.dot.position, Math.min(C.Cartesian3.magnitude(camera.positionWC), far() * 0.8)); if (reduced()) { camera.setView(v); scene.requestRender(); } else camera.flyTo({ ...v, duration: 0.7 }); };
  const handler = new C.ScreenSpaceEventHandler(scene.canvas);
  const pickAt = (pos) => { const hit = scene.drillPick(pos, 4, 10, 10).find((o) => o && typeof o.id === "number" && M.has(o.id)); return hit ? hit.id : null; };
  handler.setInputAction((c) => { const id = pickAt(c.position); if (id !== null) opt.onPick(id); }, C.ScreenSpaceEventType.LEFT_CLICK);
  let hoverT = 0;
  handler.setInputAction((mv) => { if (hoverT) return; hoverT = setTimeout(() => { hoverT = 0; if (!widget.isDestroyed()) scene.canvas.style.cursor = pickAt(mv.endPosition) !== null ? "pointer" : ""; }, 80); }, C.ScreenSpaceEventType.MOUSE_MOVE);
  gwait.hidden = true;
  const gone = setInterval(() => { if (root.isConnected) return; clearInterval(gone); if (!handler.isDestroyed()) handler.destroy(); if (!widget.isDestroyed()) widget.destroy(); S0.ready = false; }, 1000);
  Object.assign(S0, { globeReady: true, scene,
    screenOf: (id) => { const e = M.get(id); if (!e) return null; const w = C.SceneTransforms.worldToWindowCoordinates(scene, e.dot.position), b = scene.canvas.getBoundingClientRect(); return w ? { x: b.x + w.x, y: b.y + w.y } : null; } });
}

/* ================================================================ Orbit history */
async function mountHistory(root) {
  const wait = root.querySelector(".x-cp-wait");
  const [search, objs, recent] = await Promise.all([getJSON("/data/search.json"), objects(), getJSON("/data/recent_manoeuvres.json").catch(() => null)]);
  const NOW = recent ? Date.parse(recent.generated_at) : Date.now();
  lowBand(root, recent);
  const SATS = search.records.filter((r) => r.object_type === "PAYLOAD");
  if (wait) wait.remove();
  const live = h("div", { class: "x-cp-sr", "aria-live": "polite" });

  // the picker: search, and three lists to browse (owner, 24 Nov 2026: browsable, not type-to-search only)
  const q = h("input", { type: "search", class: "x-oc-q", placeholder: "Search by name or NORAD number", "aria-label": "Search satellites by name or NORAD number", autocomplete: "off" });
  const hits = h("ul", { class: "x-oc-hits", role: "listbox", "aria-label": "Matching satellites" });
  const pick = (id) => () => open(id, true);
  const item = (r, extra) => h("li", {}, h("button", { type: "button", class: "x-oc-pick", "data-id": r.satcat_id, onclick: pick(r.satcat_id) }, h("b", { text: r.object_name }), h("span", { text: extra || ` #${r.satcat_id}` })));
  q.addEventListener("input", () => {
    const s = q.value.trim().toUpperCase();
    if (!s) { hits.replaceChildren(); return; }
    const out = SATS.filter((r) => String(r.satcat_id) === s || (r.object_name || "").toUpperCase().includes(s)).slice(0, 12);
    hits.replaceChildren(...(out.length ? out.map((r) => item(r)) : [h("li", { class: "x-cp-none", text: "No satellite matches." })]));
  });
  const recs = recent ? recent.records : [];
  const latest = new Map(); for (const r of recs) { const p = latest.get(r.satcat_id); if (!p || Math.abs(r.height_change_km) > Math.abs(p.height_change_km)) latest.set(r.satcat_id, r); }
  const byName = new Map(SATS.map((r) => [r.satcat_id, r]));
  const movers = [...latest.values()].filter((r) => byName.has(r.satcat_id)).sort((a, b) => Math.abs(b.height_change_km) - Math.abs(a.height_change_km));
  // suggestions (owner, 18 Dec 2026: one short row, not a block of lists): the ISS, Hubble and Tiangong when they are in
  // the data, then the two biggest recent movers
  const FAMOUS = [[25544, "ISS"], [20580, "Hubble"], [48274, "Tiangong"]];
  const sugg = FAMOUS.filter(([id]) => byName.has(id)).map(([id, t]) => [id, t]);
  for (const m of movers) { if (sugg.length >= FAMOUS.length + 2 || sugg.length >= 5) break; if (!sugg.some(([id]) => id === m.satcat_id)) sugg.push([m.satcat_id, byName.get(m.satcat_id).object_name]); }
  const chips = h("div", { class: "x-oc-sugg", role: "group", "aria-label": "Suggestions" }, h("span", { class: "x-oc-sugglab", text: "Try" }),
    ...sugg.map(([id, t]) => h("button", { type: "button", class: "x-oc-chip", "data-id": id, onclick: pick(id) }, t)));
  const browse = [
    ["Space stations", SATS.filter((r) => r.flag_space_station === 1).slice(0, 5).map((r) => item(r))],
    ["Moved most in the last 30 days", movers.slice(0, 5).map((r) => item(byName.get(r.satcat_id), ` ${chgTxt(r)}`))],
    ["Recently moved, not Starlink", movers.filter((r) => !/^STARLINK/.test(r.object_name || "")).sort((a, b) => Date.parse(b.window_end) - Date.parse(a.window_end)).slice(0, 5).map((r) => item(byName.get(r.satcat_id), ` ${fday(r.window_end)}`))],
  ].filter(([, list]) => list.length);
  const more = browse.length ? h("details", { class: "x-oc-more" }, h("summary", { text: "Browse more" }),
    h("div", { class: "x-oc-browse" }, ...browse.map(([title, list]) => h("div", { class: "x-oc-blist" }, h("h3", { text: title }), h("ul", {}, ...list))))) : null;
  const picker = h("div", { class: "x-oc-picker" }, h("label", { class: "x-oc-qlab" }, h("span", { text: "Find a satellite" }), q), hits, sugg.length ? chips : null, more);
  const main = h("div", { class: "x-oc-hist", "aria-live": "polite" });
  root.append(main, picker, live);   // the history comes first: once one is chosen it is what the page is about

  let closeDoc;   // Events > Close passes, when that page exists (fetched once, the first time a satellite opens)
  const closePasses = () => closeDoc || (closeDoc = getJSON("/data/close_passes.json").catch(() => null));
  let tok = 0;
  async function open(id, push) {
    const my = ++tok;
    // the address names the satellite, so it can be shared (replaced, not pushed: the app's router owns the history)
    if (push && location.pathname !== `/in-orbit/orbit-history/${id}`) history.replaceState(history.state, "", `/in-orbit/orbit-history/${id}`);
    S0.selected = id;
    main.replaceChildren(h("p", { class: "x-cp-wait", text: "Loading its orbit history…" }));
    let doc;
    try { doc = await getJSON(`/data/history/${id}.json`); }
    catch (e) {
      if (my !== tok) return;
      const r = objs.get(id);
      main.replaceChildren(h("p", { class: "x-oc-empty", text: e.status === 404 ? `No orbit history for ${r ? r.object_name : `object ${id}`}${r && r.object_type !== "PAYLOAD" ? " (orbit history covers satellites)" : ""}.` : "Orbit history is unavailable just now. Please try again in a minute." }));
      S0.historyError = e.status || String(e); return;
    }
    if (my !== tok) return;
    credits(root, doc);
    const r = objs.get(id) || {}, name = r.object_name || (byName.get(id) || {}).object_name || `Object ${id}`;
    const D = doc.days, last = D.day.length - 1, hNow = heightOf(r) ?? (last >= 0 ? D.mean_height_km[last] : null);
    const first = D.day.length ? D.day[0] : null, ev = doc.manoeuvres;
    const spanBtns = [["life", "Whole life"], ["five", "Past 5 years"], ["year", "Past year"]];
    let span = "life";
    const chartBox = h("div", { class: "x-oc-hchart" });
    // on a narrow screen the small layout, so its text stays readable (owner, 19 Dec 2026); redrawn when that changes
    let small = null;
    let chartH = null;   // side by side, the chart grows to fill its panel to the height of "Where it flies" (owner, 19 Dec 2026: no empty space)
    const paintChart = () => { small = chartBox.clientWidth < 560; chartBox.replaceChildren(heightFigure(doc, { span, labels: small ? 3 : 5, now: NOW, compact: small, height: small ? null : chartH })); seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.s === span))); };
    const seg = h("div", { class: "x-oc-seg", role: "group", "aria-label": "Time span" }, ...spanBtns.map(([k, t]) => h("button", { type: "button", "data-s": k, "aria-pressed": String(k === span), onclick: () => { span = k; paintChart(); paintShells(); fitChart(); } }, t)));
    // the height a panel's content needs (its stretched box may be taller)
    const need = (sec) => { const last = sec.lastElementChild, cs = getComputedStyle(sec); return last.getBoundingClientRect().bottom - sec.getBoundingClientRect().top + parseFloat(cs.paddingBottom) + parseFloat(cs.borderBottomWidth); };
    function fitChart() {
      const cSec = chartBox.closest(".x-oc-hsec"), sSec = shellsBox.closest(".x-oc-hsec"), svg = chartBox.querySelector("svg");
      const side = sSec && cSec.getBoundingClientRect().top === sSec.getBoundingClientRect().top;
      if (!side || small || !svg) { if (chartH !== null) { chartH = null; paintChart(); } return; }
      const vb = svg.viewBox.baseVal, px = svg.getBoundingClientRect().width;
      const want = Math.max(210, Math.min(520, vb.height + (need(sSec) - need(cSec)) * vb.width / px));
      if (Math.abs(want - vb.height) < 0.5) return;
      chartH = want; paintChart();
    }
    // Where it flies: its slider runs over the chart's span and goes back to "Now" when the span changes. No "before"
    // line (owner, 19 Dec 2026): before/after are single readings that can disagree with the step size (#202); the
    // slider shows any day's height instead.
    const refs = referenceShells(objs, r.satellite_constellation_name, id), shellsBox = h("div", { class: "x-oc-shbox" });
    const paintShells = () => { if (hNow !== null) shellsBox.replaceChildren(whereItFlies({ doc, span, NOW, hNow, refs, name, isStation: r.flag_space_station === 1 })); };
    // the manoeuvres, grouped by how recent (default) or how big, in folding sections
    let grp = "recent";
    const listBox = h("div", { class: "x-oc-mlist" });
    const paintList = () => {
      const sorted = ev.slice().reverse();
      const secs = grp === "recent"
        ? [["m1", "Last 30 days", (m) => NOW - Date.parse(m.window_end) <= 30 * DAY], ["y1", "Earlier in the past year", (m) => { const a = NOW - Date.parse(m.window_end); return a > 30 * DAY && a <= 365 * DAY; }], ["old", "A year or more ago", (m) => NOW - Date.parse(m.window_end) > 365 * DAY]]
        : MAG.slice().reverse().map(([k, t, f]) => [k, t, (m) => f(Math.abs(m.height_change_km))]);
      const out = secs.map(([k, t, f]) => {
        const list = sorted.filter(f), body = h("div", { class: "x-oc-tbody" });
        if (!list.length) body.append(h("p", { class: "x-cp-none", text: "None." }));
        else { const ul = h("ul", { class: "x-oc-evlist" }, ...list.slice(0, 50).map((m) => h("li", {}, h("b", { text: chgTxt(m) }), h("span", { text: ` · new orbit first seen ${fdt(m.window_end)} · after: ${n0(m.height_after_km)} km` })))); body.append(ul);
          if (list.length > 50) body.append(h("p", { class: "x-cp-none", text: `And ${n0(list.length - 50)} more.` })); }
        return foldSection(`hist-${grp}-${k}`, t, list.length ? n0(list.length) : "none", body, k !== "old");
      });
      listBox.replaceChildren(groupBar([["recent", "How recent"], ["size", "How much"]], grp, (k) => { grp = k; paintList(); }, () => { const anyOpen = out.some((s) => !s.classList.contains("x-oc-shut")); out.forEach((s) => s.setOpen(!anyOpen)); }), ...out);
    };
    const cpBox = h("div", { class: "x-oc-cplist" }, h("p", { class: "x-cp-none", text: "Looking for close passes…" }));
    main.replaceChildren(
      h("header", { class: "x-oc-hhead", tabindex: "-1" }, h("h2", {}, h("a", { href: `/satellite/${id}`, text: name })),
        h("p", { class: "x-oc-hsub", text: [r.object_type === "PAYLOAD" ? "Satellite" : (r.object_type || "").toLowerCase(), r.operator_group_name || r.owner_country, r.launch_year ? `launched ${r.launch_year}` : null, hNow !== null ? `${n0(hNow)} km up now` : null].filter(Boolean).join(" · ") }),
        h("p", { class: "x-oc-hsub", text: `${n0(ev.length)} likely manoeuvre${ev.length === 1 ? "" : "s"} found${first ? ` since ${fday(first)}` : ""}.` })),
      h("div", { class: "x-oc-hrow" },
        h("section", { class: "x-oc-hsec x-oc-hsec-chart" }, h("div", { class: "x-oc-hsh" }, h("h3", { text: "Height over its life" }), seg), chartBox,
          h("p", { class: "x-oc-note", text: "Each day's mean height ((perigee + apogee) / 2); each upright step is a likely manoeuvre, the five biggest labelled. Manoeuvres are found from 2004 onwards." })),
        hNow !== null ? h("section", { class: "x-oc-hsec x-oc-hsec-shells" }, h("h3", { text: "Where it flies" }), shellsBox) : null),
      h("section", { class: "x-oc-hsec" }, h("h3", { text: "Its manoeuvres" }), listBox),
      h("section", { class: "x-oc-hsec" }, h("h3", { text: "Close passes involving it" }), cpBox),
      h("div", { class: "x-oc-links" }, h("a", { class: "x-oc-link", href: `/sat_visualisation#v=1&sat=${id}`, text: "Show in the tracker" }), h("a", { class: "x-oc-link", href: `/satellite/${id}`, text: "Its own page" })));
    paintChart(); paintShells(); paintList(); fitChart();
    // refit for a real change of width only: not for a scrollbar coming and going as the chart's own height changes,
    // which would otherwise redraw it over and over
    let fitW = null;
    new ResizeObserver(() => { if ((chartBox.clientWidth < 560) !== small) paintChart(); if (fitW === null || Math.abs(chartBox.clientWidth - fitW) > 24) { fitW = chartBox.clientWidth; fitChart(); } }).observe(chartBox);
    const head = main.querySelector(".x-oc-hhead");   // land on the history, not the picker (owner, 18 Dec 2026)
    head.scrollIntoView({ block: "start", behavior: "instant" }); head.focus({ preventScroll: true });
    live.textContent = `${name}: orbit history`;
    document.title = `${name}: orbit history | SatTrack`;
    closePasses().then((cp) => {
      if (my !== tok) return;
      const list = cp && cp.records ? cp.records.filter((p) => p.a.satcat_id === id || p.b.satcat_id === id) : [];
      if (!cp) { cpBox.replaceChildren(h("p", { class: "x-cp-none", text: "Close passes are not available just now." })); return; }
      cpBox.replaceChildren(list.length ? h("ul", { class: "x-oc-evlist" }, ...list.slice(0, 20).map((p) => { const other = p.a.satcat_id === id ? p.b : p.a;
        return h("li", {}, h("a", { href: `/in-orbit/close-passes#sat-${id}`, text: `${kmTxt(p.miss_km)} from ${other.object_name || `object ${other.satcat_id}`}` }), h("span", { text: ` · ${fdt(p.closest_utc)}` })); }))
        : h("p", { class: "x-cp-none", text: "None in the current close-pass window." }));
    });
    S0.loaded = id; S0.manoeuvres = ev.length;
  }
  const fromPath = () => { const m = location.pathname.match(/\/in-orbit\/orbit-history\/(\d+)$/); return m ? Number(m[1]) : null; };
  const id0 = fromPath(); if (id0) open(id0, false);
  S0.ready = true;
  Object.assign(S0, { open: (id) => open(id, true) });
}
