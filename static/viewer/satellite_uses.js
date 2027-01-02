// What satellites do (D-144): the globe on /what-satellites-do and on the page of each use (app/core/satellite_uses.py writes
// the words). It draws the front page's globe (story_globe.js) from the front page's own dataset and worker, and says in
// words what the sky holds at this moment: how many are above a place, how high each one is, how far its signal travels.
// - On the entry page the six uses become buttons; each turns the globe.
// - On a use's page the six are links. Pressing one swaps the words and keeps the globe; a failure just follows the link.
// Without this script, or without WebGL, every word and link still reads. The place is used here only and never sent.
import { StoryGlobe, place } from "./story_globe.js";

const GOLD = "#e2b765", SKY = "#8fd0fa", RAD = Math.PI / 180, RE = 6378.137, LIGHT = 299.792458;   // km a millisecond
const REFRESH_MS = 20_000, TALK_MS = 2_000, LOW = 1.32, FAR = 3;   // Earth radii: below 2,000 km; well above the low orbits
const one = (s, e = document) => e.querySelector(s), all = (s, e = document) => [...e.querySelectorAll(s)];
const num = (v) => Math.round(v).toLocaleString("en-GB"), clamp = (v, lo, hi) => Math.max(lo, Math.min(v, hi)), len = (p) => Math.hypot(...p);
const wide = matchMedia("(min-width: 768px)"), root = one("#page-uses, #page-use"), entry = root.id === "page-uses";
const config = JSON.parse(root.dataset.config);
const status = window.sattrackUses = { ready: false, drawn: false, error: null, use: null, pick: 0, globe: null, above: null };

let uses = {}, names = {}, use = null, pick = 0, globe = null, worker = null, where = null, here = "London", crowd = [], tracks = {}, talked = 0, sideOn = false;

// ---- where the visitor is looking from ----
const select = one("#wd-place"), label = select && select.closest("label");
function saved() {   // kept by Passes only while "Remember on this device" is ticked; never sent
  try {
    const doc = JSON.parse(localStorage.getItem("sattrack.passes.v1") || "null"), p = doc && doc.v === 1 && doc.place;
    return p && Number.isFinite(Number(p.lat)) && Number.isFinite(Number(p.lon)) ? `${Number(p.lat)},${Number(p.lon)}` : null;
  } catch (e) { return null; }
}
function placed() {
  const o = select.selectedOptions[0], [lat, lon] = o.value.split(",").map(Number);
  where = { lat, lon, point: place(lat, lon) }; here = o.dataset.said || o.textContent;
  for (const e of all("[data-place]")) e.textContent = here;
}
function keepPlace(a) {   // a named city goes along to the next page; "your place" is found again there
  if (!a) return;
  const o = select.selectedOptions[0];
  a.hash = o.dataset.said || o.textContent === "London" ? "" : "from=" + encodeURIComponent(o.textContent);
}
if (select) {
  const mine = saved(), from = decodeURIComponent((location.hash.match(/^#from=(.+)$/) || [])[1] || "");
  if (mine) { const o = new Option("Your place", mine); o.dataset.said = "your place"; select.prepend(o); o.selected = true; }
  for (const o of select.options) if (from && o.textContent === from) o.selected = true;
  select.addEventListener("change", () => { placed(); links(); draw(); });
}

// ---- the sky, from the globe's own rows ----
const at = (i) => globe.at(i), row = (id) => (globe && globe.row ? globe.row.get(id) : undefined);
const under = (p) => ({ lat: Math.asin(p[2] / len(p)) / RAD, lon: Math.atan2(p[1], p[0]) / RAD });
const up = (P) => `${num((len(P) - 1) * RE)} km up`;
function skyFrom(P, p) { const v = p.map((x, k) => x - P[k]), d = len(v); return { up: Math.asin((v[0] * P[0] + v[1] * P[1] + v[2] * P[2]) / d) / RAD, km: d * RE }; }
function above(flag, least, low) {
  const f = globe.data.flags[flag], out = [];
  for (let i = 0; f && i < f.length; i++) {
    if (!f[i]) continue;
    const p = at(i), s = skyFrom(where.point, p);
    if (s.up >= least && (!low || len(p) < LOW)) out.push({ i, ...s });
  }
  return out.sort((a, b) => b.up - a.up);
}
// a whole trip, or the past day over the ground, from the worker (exact for stretched orbits); drawn once it arrives
function track(id, day) {
  const key = `${id}${day ? "d" : "o"}`, had = tracks[key], now = Date.now();
  if (worker && (!had || now - had.asked > REFRESH_MS * 3)) {
    const i = row(id), turn = globe.data.states[8 * i + 6], trip = tripOf(id) || 2 * Math.PI / turn * 1000;
    tracks[key] = { asked: now, points: had ? had.points : null };
    worker.postMessage(day ? { type: "track", id, key, from: now - 864e5, to: now, steps: 1440, turning: true } : { type: "track", id, key, from: now, to: now + trip, steps: 240, turning: false });
  }
  return tracks[key].points;
}
const tripOf = (id) => { const s = uses[use].sats.find((x) => x.id === id); return s && s.minutes ? s.minutes * 6e4 : null; };

// ---- what the globe draws for each use ----
const side = (p) => { sideOn = true; return { lat: 10, lon: under(p).lon + 80, zoom: 0.3 }; };   // from the side, so a high one and the Earth both fit
function scene() {
  const U = uses[use], sat = U.sats[pick], i = row(sat.id), small = !wide.matches, big = !entry;
  const base = { mode: 2, flag: U.flag, hot: SKY, spin: false, size: 3.4 };
  sideOn = false;
  if (i === undefined) return { ...base, spin: true, view: {} };
  const p0 = at(i), far = len(p0) > FAR, mark = (pen) => { const p = at(i); pen.mark(p, sat.name, up(p), { colour: GOLD }); };
  const home = (pen) => pen.mark(where.point, here[0].toUpperCase() + here.slice(1), null, { colour: "#ffffff", side: -1 });
  if (use === "navigation") {
    const off = clamp((under(p0).lon - where.lon + 540) % 360 - 180, -75, 75);
    return { ...base, size: 5, view: { lat: where.lat * 0.55, lon: where.lon + (big ? off * 0.7 : 14), zoom: 0.3 },
      draw(pen) { for (const s of crowd) pen.line([where.point, at(s.i)], { width: s.i === i ? 2.2 : 1, strength: s.i === i ? 1 : 0.42, behind: 0.1, colour: s.i === i ? GOLD : SKY }); home(pen); if (big) mark(pen); } };
  }
  if (use === "weather") {
    return { ...base, size: 4.2, view: far ? side(p0) : { lat: clamp(under(p0).lat * 0.6, -40, 40), lon: under(p0).lon + 10, zoom: 0.85 },
      draw(pen) { pen.cover(at(i), { colour: GOLD }); if (!far) pen.ring(i, { width: 1.2, colour: GOLD, behind: 0.2 }); mark(pen); } };
  }
  if (use === "calls") {
    return { ...base, size: 1.7, view: far ? side(p0) : { lat: where.lat * 0.7, lon: where.lon + 8, zoom: big ? 1.05 : 1 },
      draw(pen) { if (far) pen.cover(at(i), { colour: GOLD }); else for (const s of crowd) pen.line([where.point, at(s.i)], { width: 1, strength: 0.5, behind: 0 });
        home(pen); if (big && pick) { if (!far) pen.ring(i, { width: 1.4, colour: GOLD, behind: 0.15 }); mark(pen); } } };
  }
  if (use === "earth") {
    return { ...base, size: 2, view: { lat: 24, lon: under(p0).lon + 8, zoom: 1 },
      draw(pen) { const t = track(sat.id, true); if (t) pen.line(t, { width: 1.6, colour: GOLD, strength: 0.85, behind: 0.07 }); mark(pen); } };
  }
  if (use === "science") {
    if (sat.stretched)   // Chandra and XMM-Newton: seen straight on, to scale
      return { ...base, size: 4, view: { lat: 34, lon: under(p0).lon + 90, zoom: 0.11 }, draw: (pen) => straightOn(pen, sat, i) };
    return { ...base, size: 4, view: far ? side(p0) : { lat: clamp(under(p0).lat * 0.5 + 14, -30, 40), lon: under(p0).lon + 14, zoom: 1 },
      draw(pen) { pen.ring(i, { width: 2, colour: GOLD, behind: 0.2 }); mark(pen); } };
  }
  return { ...base, size: 8, view: { lat: clamp(under(p0).lat * 0.6, -34, 34), lon: under(p0).lon + 14, zoom: 1.02 },
    draw(pen) { U.sats.forEach((s, n) => { const j = row(s.id); if (j === undefined) return; const p = at(j), on = n === pick;
      pen.ring(j, { width: on ? 2 : 1.2, colour: on ? GOLD : SKY, strength: on ? 1 : 0.5, behind: 0.18 });
      if (on) pen.cover(p, { colour: GOLD, shade: 0.2 });
      pen.mark(p, small && s.name.length > 12 ? "Space station" : s.name, up(p), { colour: on ? GOLD : SKY }); }); } };
}
// An orbit that goes a third of the way to the Moon: the whole of it, face on, with the Earth to scale
function straightOn(pen, sat, i) {
  const path = track(sat.id, false), g = pen.globe, a = g.ax, x = pen.x, dot = (u, v) => u[0] * v[0] + u[1] * v[1] + u[2] * v[2];
  if (!path || path.length < 9) return;
  const flat = path.map((p) => [dot(p, a.r), dot(p, a.u)]), ends = (n) => [Math.min(...flat.map((v) => v[n])), Math.max(...flat.map((v) => v[n]))], X = ends(0), Y = ends(1);
  const k = Math.min(pen.W * 0.72 / (X[1] - X[0]), pen.H * 0.74 / (Y[1] - Y[0])), to = (v) => [pen.W / 2 + k * (v[0] - (X[0] + X[1]) / 2), pen.H / 2 - k * (v[1] - (Y[0] + Y[1]) / 2)];
  x.save(); x.globalAlpha = pen.fade; x.fillStyle = "#05070d"; x.fillRect(0, 0, pen.W, pen.H);
  x.strokeStyle = GOLD; x.lineWidth = 2; x.beginPath(); flat.map(to).forEach((v, n) => x[n ? "lineTo" : "moveTo"](v[0], v[1])); x.stroke();
  const p = at(i), e = to([0, 0]), s = to([dot(p, a.r), dot(p, a.u)]), R = Math.max(3, k);
  x.fillStyle = "#4f8fe0"; x.beginPath(); x.arc(e[0], e[1], R, 0, 7); x.fill(); x.fillStyle = GOLD; x.beginPath(); x.arc(s[0], s[1], 6, 0, 7); x.fill();
  const say = (t, left, top, bold) => { x.font = `${bold ? "600 15px" : "13px"} ${g.font}`; const w = x.measureText(t).width, l = clamp(left, 8, pen.W - w - 8), y = clamp(top, 18, pen.H - (bold ? 46 : 30));
    x.fillStyle = "rgba(5,7,13,.8)"; x.fillRect(l - 4, y - 14, w + 8, 19); x.fillStyle = bold ? "#f4f7fb" : "#c3cddb"; x.fillText(t, l, y); };
  const near = Math.hypot(e[0] - s[0], e[1] - s[1]) < 175 + R, left = s[0] + (near && s[0] < e[0] ? -135 : 13), top = s[1] + (near ? (s[1] < e[1] ? -32 : 30) : 0);
  say("Earth, to scale", e[0] - 45, e[1] + (e[1] >= s[1] ? R + 20 : -R - 9)); say(sat.name, left, top - 2, true); say(`${up(p)} now`, left, top + 16); x.restore();
}
const beside = (W, H, a, b) => ({ x: W * b, y: H / 2, r: W * (b - a) / 6.9 / 0.3, grow: 0.3, small: 1 });
function frame(W, H) {
  if (sideOn) return entry ? beside(W, H, wide.matches ? 0.1 : 0.08, wide.matches ? 0.72 : 0.82) : beside(W, H, 0.12, 0.84);
  if (!entry) return { x: W / 2, y: H / 2, r: Math.min(W * 0.4, H * 0.37), grow: 0.3, small: wide.matches ? 1 : 0.85 };
  return wide.matches ? { x: W * 0.4, y: H / 2, r: Math.min(W * 0.36, H * 0.4), grow: 0.6, small: 1 } : { x: W / 2, y: H / 2, r: Math.min(W * 0.4, H * 0.4), grow: 0.4, small: 0.8 };
}
function draw() { if (!status.ready) return; count(); globe.show(scene()); talk(); }

// ---- the words that depend on this moment ----
function count() {
  crowd = use === "navigation" ? above("navigation", 5) : use === "calls" ? above("communications", 25, true) : [];
  status.above = crowd.length;
}
function talk() {
  if (!status.ready) return;
  talked = performance.now(); count();
  for (const e of all("[data-above]")) e.textContent = num(crowd.length);
  for (const e of all("[data-sky]")) e.hidden = !crowd.length;
  all(".wd-list [data-i]").forEach((b) => { const i = row(uses[use].sats[b.dataset.i].id); if (i !== undefined) one("[data-up]", b).textContent = up(at(i)); });
  const signals = one("[data-signals]");
  if (signals && crowd.length > 3) {
    one("tbody", signals).replaceChildren(...crowd.slice(0, 4).map((s) => { const tr = document.createElement("tr"), id = globe.data.ids[s.i];
      for (const t of [names[id] || `Satellite ${id}`, `${num(s.km)} km`, `${(s.km / LIGHT).toFixed(1)} ms`]) tr.insertCell().textContent = t; return tr; }));
    signals.hidden = false;
  }
}
function links() {
  const U = uses[use], sat = U.sats[pick], follow = one("#uses-track");
  if (follow) { const own = !pick || use === "people"; follow.href = own ? U.go : `/sat_visualisation#v=1&sat=${sat.id}`; follow.textContent = own ? U.words : `Follow ${sat.name} in the tracker`; }
  for (const e of all(entry ? `[data-said="${use}"] [data-name]` : "[data-name]")) e.textContent = sat.name;
  if (select) { label.classList.toggle("is-unused", !label.dataset.for.split(" ").includes(use)); }
  if (entry) { const a = one("#uses-meet"); a.href = U.page; keepPlace(a); }
  Object.assign(status, { use, pick });
}
function choose(n) {
  pick = n;
  all(".wd-list [data-i]").forEach((b, k) => b.setAttribute("aria-pressed", String(k === n)));
  links(); draw();
}

// a link the server wrote becomes the button it is once the globe can answer it
function buttons(found, press) {
  for (const a of found) {
    const b = document.createElement("button"); b.type = "button"; b.className = a.className; b.append(...a.childNodes); Object.assign(b.dataset, a.dataset);
    a.replaceWith(b); b.addEventListener("click", () => press(b));
  }
}

// ---- the entry page ----
function startEntry() {
  uses = JSON.parse(root.dataset.uses); use = Object.keys(uses).includes("navigation") ? "navigation" : one(".wd-six [data-use]").dataset.use;
  const show = () => { for (const b of all(".wd-six button")) { const on = b.dataset.use === use; b.classList.toggle("is-on", on); b.setAttribute("aria-pressed", String(on)); }
    for (const p of all("[data-said]")) p.hidden = p.dataset.said !== use; links(); draw(); };
  buttons(all(".wd-six a"), (b) => { use = b.dataset.use; pick = 0; show(); });
  show();
}

// ---- a use's page ----
function arrive() {
  const page = JSON.parse(one("[data-page]").dataset.page); uses = page.uses; names = page.names || {}; use = page.key; pick = 0;
  if (config.data) { buttons(all(".wd-list a"), (b) => choose(Number(b.dataset.i))); one("[data-choose]").hidden = false; }
  if (select) placed();
  if (window.sattrackGuides) window.sattrackGuides.ready();
  choose(0);
}
let asked = 0;
async function go(url, push) {
  const mine = ++asked;
  try {
    const r = await fetch(url, { headers: { Accept: "text/html" } }); if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const next = new DOMParser().parseFromString(await r.text(), "text/html"); if (mine !== asked) return;
    const parts = ["head", "tabs", "left", "right", "back"].map((n) => [one(`[data-part="${n}"]`), one(`[data-part="${n}"]`, next)]);
    if (parts.some(([a, b]) => !a || !b)) throw new Error("not a use's page");
    if (push) history.pushState(null, "", url);
    const focused = document.activeElement && document.activeElement.closest(".wd-tabs"), left = one(".wd-tabs").scrollLeft;
    for (const [a, b] of parts) a.replaceWith(document.adoptNode(b));
    document.title = next.title; one(".wd-tabs").scrollLeft = left;
    const on = one(".wd-tabs [aria-current]"); on.scrollIntoView({ inline: "center", block: "nearest" }); if (focused) on.focus({ preventScroll: true });
    arrive();
  } catch (e) { if (mine === asked) location.href = url; }
}
function startPage() {
  document.addEventListener("click", (e) => {
    const a = e.target.closest(".wd-tabs a");
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.button) return;
    e.preventDefault(); if (!a.hasAttribute("aria-current")) go(a.href, true);
  });
  addEventListener("popstate", () => go(location.pathname, false));
  const on = one(".wd-tabs [aria-current]"), row = one(".wd-tabs"); if (on && row.scrollWidth > row.clientWidth) row.scrollLeft = on.offsetLeft - (row.clientWidth - on.offsetWidth) / 2;
  arrive();
}

// ---- the globe ----
function off(error) { status.error = String((error && error.message) || error); root.classList.add("is-off"); if (label) label.hidden = true; }
function begin() {
  const url = (u) => new URL(u, location.href).href;
  globe = new StoryGlobe(one(".wd-gl"), one(".wd-ov"), { earth: config.earth, ice: config.ice, lights: config.lights, sky: config.sky, font: getComputedStyle(root).fontFamily, frame });
  status.globe = globe; if (label) label.hidden = false;
  let first; const dots = new Promise((r) => { first = r; });
  Promise.all([globe.pictures, dots]).then(() => { root.classList.add("is-drawn"); status.drawn = true; }).catch(off);
  worker = new Worker(config.worker, { type: "module" });
  worker.onmessage = ({ data: m }) => {
    if (m.type === "error") { off(m.error); return; }
    if (m.type === "track") { const p = []; for (let i = 0; i < m.points.length; i += 3) if (m.points[i] === m.points[i]) p.push([m.points[i], m.points[i + 1], m.points[i + 2]]); if (tracks[m.key]) tracks[m.key].points = p; return; }
    if (m.type !== "ready" && m.type !== "states") return;
    if (m.type === "ready") m.flags.crewed = Uint8Array.from(m.ids, (id) => (id === 25544 || id === 48274 ? 1 : 0));
    globe.set(m); if (m.type === "ready") { status.ready = true; draw(); first(); }
  };
  worker.onerror = (e) => off(e.message || "worker");
  worker.postMessage({ type: "init", satellite: url(config.satellite), data: url(config.data), when: Date.now() });
  setInterval(() => { if (status.ready && !document.hidden) worker.postMessage({ type: "compute", when: Date.now() }); }, REFRESH_MS);
  setInterval(() => { if (!document.hidden && performance.now() - talked > TALK_MS / 2) talk(); }, TALK_MS);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && status.ready) worker.postMessage({ type: "compute", when: Date.now() }); });
  wide.addEventListener("change", draw);
}
if (select) placed();
if (config.data) { entry ? startEntry() : startPage(); try { begin(); } catch (e) { off(e); } } else if (!entry) startPage();
