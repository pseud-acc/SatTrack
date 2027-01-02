// SatTrack pass predictor: the Passes page (roadmap 7.1; decisions D-081, D-082). Loaded by assets/10_passes.js when
// the router shows #page-passes; builds the whole page inside that element.
//
// The owner's decisions (6 and 7 Dec 2026) this file carries out:
// - Location needs no typing: a rough guess from the device's time zone (IANA's zone table), "My location" (the
//   browser's geolocation, asked for only on a tap), "On the map" (tap a world map) or "Coordinates" (latitude and longitude dials).
// - The place is rounded to 0.01 degrees (about 1 km) before anything uses it. It stays in this page's memory, and in
//   localStorage only while "Remember on this device" is ticked. It is never put in the address, never sent in a
//   request (the worker gets it in a message) and never logged.
// - With a satellite chosen (a link's ?sat=<SATCAT number>, or the picker): its passes as cards that open into a
//   numbers table, a Cards | Table switch with a CSV download, a countdown to the next visible pass.
// - With none: the place first, then "Worth looking up", the passes of the space stations group in the app's data
//   (CelesTrak's, D-043), and a link to the tracker's browsable satellite list.
// - The side panel asks "Which satellites" (Worth looking up | One satellite) and "When" (Tonight | 3 | 5 | 10 days)
//   in every mode (owner, 7 Dec 2026); Visible | All passes and the angle sit under Filters.
// - The phone's Back button closes a screen opened on the page (Look now, Replay, the picker, the place) instead of
//   leaving it: such a screen adds one history entry at the same address (stepHistory, below).
// - Words: the angle filter never says "height" or "altitude"; directions are 16-point compass words.
//
// "Look now" (D-083) is static/passes/look.js: when the config names it, it is loaded after the page and adds its
// button to each pass (passActions) and its screen (screens.look).
//
// Every string from the data goes in through textContent. Colours come from the design tokens (passes.css).

const SVG_NS = "http://www.w3.org/2000/svg";
const STORE_KEY = "sattrack.passes.v1";
const SATCAT = /^[1-9][0-9]{0,8}$/;
const ANGLE_CHIPS = [[10, "10° clear horizon"], [20, "20° above rooftops"], [40, "40° high only"]];
const SPAN_CHIPS = [["tonight", "Tonight"], ["3", "3 days"], ["5", "5 days"], ["10", "10 days"]];
const STEP_NOTES = { 10: "10° ≈ 1,100 km: jump between countries", 1: "1° ≈ 111 km: fine for passes",
                     0.1: "0.1° ≈ 11 km: town level", 0.01: "0.01° ≈ 1 km: as precise as SatTrack keeps it" };
// Searches over many satellites (D-085). By audience (owner, 7 Dec 2026): Worth looking up and All satellites list
// the passes you can see (the fast path); Choose and Filter work out every pass, visible or not, for analysts and
// radio listeners, up to BIG_SELECTION satellites. Above BIG_SELECTION the span is tonight or 3 days at most ("Cap
// at tonight and 3 days" for all satellites) and only visible passes are listed. Long lists show PAGE passes at a
// time. The work is shared by a pool of workers, one per spare processor core (at most POOL_MAX). A link to the page
// carries the choice by mode, never a long list: up to MAX_LINK_IDS chosen satellites, a filter as the tracker's own
// link parameters, or just the mode.
const BIG_SELECTION = 5000, PAGE = 50, CHUNK = 48, POOL_MAX = 6, HELD = 3, MAX_LINK_IDS = 20;
const CAPPED_SPANS = ["tonight", "3"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

let core = null;
// What survives leaving the page and coming back within one visit (never written anywhere unless Remember is ticked)
const S = window.sattrackPasses = {
  el: null, cfg: null, worker: null, ready: false, meta: null, error: null,
  sat: null, place: null, remember: false, recent: [],
  filter: "visible", span: "5", minAngle: 10, view: "cards", sort: { key: "time", dir: 1 }, open: null,
  screen: "main", mode: null, pending: null, step: 1, zoom: 1, pan: [0, 0], geo: null,
  result: null, tonight: null, teaser: null, busy: false, req: 0, zones: null, places: null, tz: null, timer: null,
  names: {},       // SATCAT number -> the catalogue's name, from the worker
  plain: {},       // SATCAT number -> what the page calls it
  apart: new Map(),   // what tells objects of one name apart in the list shown (core.apart)
  which: "best",   // with no single satellite: "best" (Worth looking up), "all", "chosen" (several) or "filter"
  chosen: [], filterSpec: null, draft: null, draftCount: null, order: "soon", limit: PAGE, pickMode: "replace",
  cloud: { on: false, state: "off", key: null, at: 0, data: null, w: null },   // the cloud forecast (D-150), off until pressed
  pool: [], queue: [], tracks: {}, selCount: null, selFor: null, redraw: null, trackAsked: null,
  stats: { redraws: 0, redrawMs: 0 },   // how much of the page's time a long search's redraws took (for the tests)
  downloads: [],   // what the page last offered as a file (name and text), for the browser tests
};

// ---- small DOM helpers -------------------------------------------------------------------------------------------

function make(create, tag, attrs, kids) {
  const e = create(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") e.setAttribute("class", v);
    else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "checked" || k === "hidden" || k === "disabled") e[k] = true;
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(3)) {
    if (kid === null || kid === undefined || kid === false) continue;
    e.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return e;
}
const h = (tag, attrs, ...kids) => make((t) => document.createElement(t), tag, attrs, kids);
const s = (tag, attrs, ...kids) => make((t) => document.createElementNS(SVG_NS, t), tag, attrs, kids);
const button = (id, text, onclick, attrs = {}) => h("button", { type: "button", id, "data-k": id, onclick, ...attrs }, text);
const chip = (id, text, on, onclick) => button(id, text, onclick, { class: "p-chip" + (on ? " is-on" : ""), "aria-pressed": String(!!on) });

// ---- words and numbers -------------------------------------------------------------------------------------------

const pad = (n) => String(n).padStart(2, "0");
const hm = (ms) => { const d = new Date(ms); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const hms = (ms) => { const d = new Date(Math.round(ms / 1000) * 1000); return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`; };
const shortDate = (ms) => { const d = new Date(ms); return `${DAYS[d.getDay()].slice(0, 3)} ${d.getDate()} ${MONTHS[d.getMonth()]}`; };
const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);

function dayLabel(ms, nowMs) {
  const a = new Date(ms), b = new Date(nowMs);
  const days = Math.round((new Date(a.getFullYear(), a.getMonth(), a.getDate()) - new Date(b.getFullYear(), b.getMonth(), b.getDate())) / 86400000);
  if (days <= 0) return a.getHours() >= 16 ? "Tonight" : "Today";
  if (days === 1) return "Tomorrow";
  return days < 7 ? DAYS[a.getDay()] : shortDate(ms);
}
function lasts(seconds) {
  if (seconds < 90) return `${Math.max(1, Math.round(seconds))} s`;
  return `${Math.round(seconds / 60)} min`;
}
function until(ms) {
  const sec = Math.max(0, Math.round(ms / 1000));
  if (sec >= 86400) return `in ${Math.floor(sec / 86400)} d ${Math.floor(sec % 86400 / 3600)} h`;
  if (sec >= 3600) return `in ${Math.floor(sec / 3600)} h ${Math.floor(sec % 3600 / 60)} min`;
  if (sec >= 60) return `in ${Math.floor(sec / 60)} min ${pad(sec % 60)} s`;
  return `in ${sec} s`;
}
const howHigh = (angle) => (angle >= 60 ? "high in the sky" : angle >= 30 ? "halfway up the sky" : "low in the sky");
const zoneShort = () => {
  try {
    const part = new Intl.DateTimeFormat(undefined, { timeZoneName: "short" }).formatToParts(new Date()).find((p) => p.type === "timeZoneName");
    return part ? part.value : "";
  } catch (e) { return ""; }
};
const WHY_END = { shadow: "as it enters Earth's shadow", dawn: "as the sky gets light", set: "" };
const WHY_START = { shadow: "as it leaves Earth's shadow", dusk: "once the sky is dark enough", rise: "" };
const NOT_VISIBLE = { daylight: "Daylight pass", shadow: "In Earth's shadow", brief: "Too brief to see" };
const NOT_VISIBLE_WHY = { daylight: "The sky is too bright to see this pass", shadow: "The satellite is in Earth's shadow for this pass",
                          brief: "This pass is in view for under half a minute, too brief to find" };
const passKey = (p) => `${p.satcat_id}-${p.rise.t}`;

// ---- the visitor's place -------------------------------------------------------------------------------------------

function loadSaved() {
  try {
    const doc = JSON.parse(window.localStorage.getItem(STORE_KEY) || "null");
    if (!doc || doc.v !== 1) return;
    const tidy = (p) => { const c = p && core.cleanPlace(p.lat, p.lon); return c ? { ...c, name: typeof p.name === "string" ? p.name.slice(0, 80) : null } : null; };
    S.remember = true;
    S.place = tidy(doc.place);
    if (doc.cloud === true) S.cloud.on = true;   // pressed on an earlier visit, and never turned off
    S.recent = (Array.isArray(doc.recent) ? doc.recent : []).map(tidy).filter(Boolean).slice(0, 5);
  } catch (e) { /* no storage, or not ours: start without a place */ }
}
function save() {
  try {
    if (S.remember && S.place) window.localStorage.setItem(STORE_KEY, JSON.stringify({ v: 1, place: S.place, recent: S.recent, ...(S.cloud.on ? { cloud: true } : {}) }));
    else window.localStorage.removeItem(STORE_KEY);
  } catch (e) { /* storage is off: the place lasts for this visit */ }
}
function placeName(lat, lon, fallback) {
  const near = S.places ? core.nearestPlace(S.places, lat, lon) : null;
  return near ? `near ${near.name}` : (fallback || null);
}
function nameLate() {   // a place set before the names had arrived gets its name now
  if (!S.place || S.place.name) return;
  S.place.name = placeName(S.place.lat, S.place.lon);
  if (S.place.name) save();
}
const placeLabel = (p) => p.name || core.formatPlace(p.lat, p.lon);

function setPlace(lat, lon, name) {
  const c = core.cleanPlace(lat, lon);
  if (!c) return;
  S.place = { ...c, name: name || placeName(c.lat, c.lon) };
  S.recent = [S.place, ...S.recent.filter((r) => r.lat !== c.lat || r.lon !== c.lon)].slice(0, 5);
  save();
  S.screen = "main"; S.mode = null; S.pending = null; S.geo = null; S.open = null;
  compute();
  render();
}

function openPlace() {
  S.screen = "place"; S.mode = null; S.pending = null; S.geo = null;
  loadReference();
  render();
}

// The time-zone table (small) and the place names (larger): fetched only when the location screen opens
function loadReference() {
  const get = (url) => fetch(url, { credentials: "same-origin" }).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); });
  if (S.cfg.zones && S.zones === null) {
    S.zones = false;
    // the pipeline's zones dataset (D-082): one record per zone name -> {zone: record}
    get(S.cfg.zones).then((doc) => { S.zones = Object.fromEntries((Array.isArray(doc.records) ? doc.records : []).map((r) => [r.zone, r])); guessFromTimeZone(); render(); teaser(); })
      .catch(() => { S.zones = null; });
  }
  if (S.cfg.places && S.places === null) {
    S.places = false;
    get(S.cfg.places).then((doc) => { S.places = Array.isArray(doc.records) ? doc.records : []; nameLate(); render(); })
      .catch(() => { S.places = null; });
  }
}
function guessFromTimeZone() {
  let zone = null;
  try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone; } catch (e) { zone = null; }
  const hit = zone && S.zones ? S.zones[zone] : null;
  S.tz = hit ? { zone, place: hit.place, country: hit.country, lat: hit.latitude, lon: hit.longitude } : null;
  // the laptop's map opened before the time zone's place was known: start it there instead
  if (S.pendingAuto && S.tz) S.pending = { lat: S.tz.lat, lon: S.tz.lon };
  S.pendingAuto = false;
}

function useMyLocation() {
  if (!window.isSecureContext || !navigator.geolocation) {
    S.geo = "Your browser only shares a location with secure (https) pages. Use the map or the dials instead.";
    S.mode = wideScreen() ? "geo" : null; render(); return;
  }
  S.geo = "Asking your browser for your location…"; S.mode = wideScreen() ? "geo" : null; render();
  navigator.geolocation.getCurrentPosition(
    (pos) => { if (S.screen === "place") setPlace(pos.coords.latitude, pos.coords.longitude); },
    (err) => {
      S.geo = err && err.code === 1 ? "Location is switched off for this site. Use the map or the dials instead."
                                    : "Your browser couldn't find your location. Use the map or the dials instead.";
      render();
    },
    { enableHighAccuracy: false, maximumAge: 600000, timeout: 20000 });
}

// ---- the worker ----------------------------------------------------------------------------------------------------

function startWorker() {
  if (S.worker) return;
  S.ready = false; S.error = null;
  const w = S.worker = new Worker(S.cfg.worker, { type: "module" });
  w.onmessage = ({ data: msg }) => {
    for (const heard of workerListeners) heard(msg);
    if (msg.type === "ready") { S.ready = true; S.meta = msg; S.order = orderFor(S.which); askName(); compute(); teaser(); render(); }
    else if (msg.type === "sat") { S.names[msg.satcatId] = msg.sat ? msg.sat.catalogue : null; S.plain[msg.satcatId] = msg.sat ? msg.sat.name : null; render(); }
    else if (msg.type === "passes" && msg.id === S.req) { S.busy = false; S.result = { ...msg, nowMs: S.asked.fromMs, asked: S.asked }; render(); }
    else if (msg.type === "selected") selected(msg);
    else if (msg.type === "scanned") scanned(S.pool[0], msg);
    else if (msg.type === "pass") gotPass(msg);
    else if (msg.type === "tonight" && msg.id === "teaser") { S.teaser = msg.passes.filter((p) => p.visible).slice(0, 3); render(); }
    else if (msg.type === "error") {
      if (S.pool[0] && msg.id === S.req) S.pool[0].busy = Math.max(0, (S.pool[0].busy || 0) - 1);
      S.busy = false; if (msg.id !== "teaser" && msg.id !== "count") { S.error = "The passes couldn't be worked out. Reload the page to try again."; render(); }
    }
  };
  w.onerror = () => { S.error = "The pass predictor couldn't start. Reload the page to try again."; S.busy = false; render(); };
  w.postMessage({ type: "init", data: S.cfg.data, satellite: S.cfg.satellite, core: S.cfg.core, filterSpec: S.cfg.filterSpec, rules: S.cfg.specRules });
}

// Which satellites are asked about, as one string: a list is shown only for the selection it was worked out for
const selection = () => ({ which: S.which, ids: S.chosen, spec: S.which === "filter" ? specFor(S.filterSpec) : null,
                           stations: S.which === "filter" && !!S.filterSpec.stations });
const selKey = () => (S.sat ? `sat:${S.sat}` : `${S.which}:${S.which === "chosen" ? S.chosen.join(",") : S.which === "filter" ? JSON.stringify(S.filterSpec) : ""}`);
// How many satellites the selection holds, when known
function selSize() {
  if (S.sat) return 1;
  if (S.which === "all") return S.meta ? S.meta.count : null;
  if (S.which === "chosen") return S.chosen.length;
  return S.selFor === selKey() ? S.selCount : null;
}
const capped = () => (selSize() || 0) > BIG_SELECTION;
const shownLimit = () => (S.sat ? Infinity : S.limit);   // one satellite's list is never long

// Ask the workers for what the page shows now. The place goes in the messages and nowhere else.
function compute() {
  if (!S.ready || !S.place) return;
  if (window.sattrackDidOnce) window.sattrackDidOnce("passes_found");   // that it was done, never the place
  const fromMs = Date.now(), id = ++S.req;
  askCloud();
  S.busy = true; S.error = null; S.limit = PAGE; S.queue = []; S.tracks = {}; S.trackAsked = null;
  S.asked = { fromMs, sat: S.sat, key: selKey(), span: S.span, minAngle: S.minAngle, lat: S.place.lat, lon: S.place.lon };
  if (S.sat) {
    S.worker.postMessage({ type: "passes", id, satcatId: S.sat, lat: S.place.lat, lon: S.place.lon, fromMs,
                           days: S.span === "tonight" ? null : Number(S.span), minAngle: S.minAngle });
    return;
  }
  // many satellites: the first worker picks them, then the pool works through them in chunks (D-085)
  S.tonight = { passes: [], raw: [], window: null, asked: S.asked, nowMs: fromMs, done: 0, total: null, chosen: null,
                visibleOnly: false, toMs: null };
  S.worker.postMessage({ type: "select", id, sel: selection(), lat: S.place.lat, lon: S.place.lon, nowMs: fromMs, minAngle: S.minAngle });
}

function selected(msg) {
  if (msg.id === "count") { S.draftCount = msg.chosen; render(); return; }
  const g = S.tonight;
  if (!g || msg.id !== S.req) return;
  S.selCount = msg.chosen; S.selFor = g.asked.key;
  g.chosen = msg.chosen; g.window = msg.window; g.total = msg.items.length;
  g.visibleOnly = visibleByMode(S.which) || msg.chosen > BIG_SELECTION;
  const a = g.asked;
  if (msg.chosen > BIG_SELECTION && !CAPPED_SPANS.includes(a.span)) { S.span = "3"; a.span = "3"; }   // the owner's cap
  g.toMs = a.span === "tonight" ? msg.window.end : a.fromMs + Number(a.span) * 86400000;
  for (let i = 0; i < msg.items.length; i += CHUNK) S.queue.push(msg.items.slice(i, i + CHUNK));
  if (!S.queue.length) finish();
  else { pool(); dispatch(); }
  render();
}

// The pool: the first worker (it holds the dataset) and helpers started without it, one per spare core
function pool() {
  if (!S.pool.length) S.pool.push({ w: S.worker, ready: true, busy: 0 });
  const size = Math.max(1, Math.min(POOL_MAX, (navigator.hardwareConcurrency || 2) - 1));
  while (S.pool.length < size) {
    const slot = { w: new Worker(S.cfg.worker, { type: "module" }), ready: false, busy: 0, dead: false };
    slot.w.onmessage = ({ data: msg }) => {
      if (msg.type === "helper-ready") { slot.ready = true; dispatch(); }   // (busy: how many chunks it holds)
      else if (msg.type === "scanned") scanned(slot, msg);
      else if (msg.type === "error") lost(slot);
    };
    slot.w.onerror = () => lost(slot);
    slot.w.postMessage({ type: "init", data: null, satellite: S.cfg.satellite, core: S.cfg.core });
    S.pool.push(slot);
  }
}
// Each worker holds HELD chunks, so it never waits for the page while the page is drawing
// A helper that fails: its chunks go back in the queue and the others carry on
function lost(slot) {
  slot.dead = true; slot.busy = 0;
  for (const h of slot.held || []) if (h.id === S.req) S.queue.unshift(h.items);
  slot.held = [];
  if (S.pool.every((x) => x.dead)) { S.busy = false; S.error = "The passes couldn't be worked out. Reload the page to try again."; render(); return; }
  dispatch();
}
function dispatch() {
  const g = S.tonight, a = S.asked;
  if (!g || !a || a.sat) return;
  for (let round = 0; round < HELD; round++) for (const slot of S.pool) {
    if (!S.queue.length) break;
    if (!slot.ready || slot.dead || (slot.busy || 0) > round) continue;
    slot.busy = (slot.busy || 0) + 1;
    const items = S.queue.shift();
    (slot.held = slot.held || []).push({ id: S.req, items });
    slot.w.postMessage({ type: "scan", id: S.req, items, lat: a.lat, lon: a.lon, fromMs: a.fromMs,
                         toMs: g.toMs, minAngle: a.minAngle, visibleOnly: g.visibleOnly, best: S.which === "best" });
  }
}
function scanned(slot, msg) {
  if (slot) { slot.busy = Math.max(0, (slot.busy || 0) - 1); if (slot.held) slot.held.shift(); }
  const g = S.tonight, mine = !!g && msg.id === S.req;
  if (mine) { for (const p of msg.passes) g.raw.push(p); g.done += msg.count; }
  dispatch();
  if (!mine) return;
  if (g.done >= g.total) finish();
  // redrawn as passes come in, but the page spends at most a tenth of its time on it, so the workers are never
  // kept waiting for their next chunk
  else if (!S.redraw) {
    S.redraw = setTimeout(() => {
      S.redraw = null;
      if (S.tonight !== g) return;
      const t0 = performance.now();
      g.passes = core.mergeFlyingTogether(g.raw); render();
      const took = performance.now() - t0;
      S.stats.redraws += 1; S.stats.redrawMs += took;
      S.redrawGap = Math.max(500, 10 * took);
    }, S.redrawGap || 500);
  }
}
function finish() {
  const g = S.tonight;
  if (S.redraw) { clearTimeout(S.redraw); S.redraw = null; }
  g.passes = core.mergeFlyingTogether(g.raw);
  S.busy = false;
  render();
}
// A pass of a long list comes without its path: the sky chart asks for it once it is shown
function wantTrack(p) {
  const k = passKey(p);
  if (S.trackAsked === k) return;
  S.trackAsked = k;
  S.worker.postMessage({ type: "pass", id: k, satcatId: p.satcat_id, lat: S.place.lat, lon: S.place.lon, rise: p.rise.t, set: p.set.t });
}
function gotPass(msg) {
  const g = S.tonight;
  if (!g || !msg.pass) return;
  S.tracks[msg.id] = msg.pass.track;   // kept apart: the list is rebuilt as passes arrive
  render();
}
// The faded preview behind "Set a place to see these": tonight at the time zone's place, never shown as an answer
function teaser() {
  if (S.ready && S.tz && !S.place && !S.sat && !S.teaser) {
    S.worker.postMessage({ type: "tonight", id: "teaser", lat: S.tz.lat, lon: S.tz.lon, nowMs: Date.now(), minAngle: 10 });
  }
}

function askName() {
  if (!S.ready) return;
  for (const id of S.sat ? [S.sat] : S.which === "chosen" ? S.chosen : []) if (!(id in S.names)) S.worker.postMessage({ type: "sat", satcatId: id });
}

// A new choice of satellites starts on visible passes (owner, 7 Dec 2026: "should start on visible, but have an option
// for all passes as well"); Choose and Filter offer All passes one tap away
function setSat(id) {
  if (Number(id) !== S.sat) S.filter = "visible";
  S.sat = id ? Number(id) : null;
  if (S.sat) { S.which = "chosen"; S.chosen = [S.sat]; }
  askName();
  S.result = null; S.open = null; S.screen = S.place ? "main" : "place";
  address();
  if (S.screen === "place") loadReference();
  compute();
  render();
}
// The address carries the choice by mode (owner, 7 Dec 2026: no "ridiculously long links"), never the place (D-081):
// the chosen satellites (up to MAX_LINK_IDS), a filter as the tracker's link parameters, or the mode
function addressFor() {
  if (S.sat) return `/passes?sat=${S.sat}`;
  if (S.which === "chosen") return S.chosen.length <= MAX_LINK_IDS ? `/passes?sat=${S.chosen.join(",")}` : "/passes?which=chosen";
  if (S.which === "filter") return `/passes?which=filter${filterQuery(S.filterSpec)}`;
  return S.which === "all" ? "/passes?which=all" : "/passes";
}
function address() {
  const url = addressFor();
  if (inSub()) S.pendingUrl = url;   // picked on the picker: the address changes once its history entry is gone
  else { try { window.history.replaceState(null, "", url); } catch (e) { /* the address stays */ } }
}
const twin = (p) => S.apart.get(p.satcat_id) || null;   // what tells it from another of its name in the list shown
// Which satellites: "best", "all" or "filter" (the chosen ones go through setSat/setChosen)
function setWhich(which) {
  S.sat = null; S.which = which; S.open = null; S.screen = S.place ? "main" : "place"; S.filter = "visible";
  S.order = orderFor(which);
  if (which === "all" && S.meta && S.meta.count > BIG_SELECTION && !CAPPED_SPANS.includes(S.span)) S.span = "3";
  address();
  compute();
  render();
}
function setChosen(ids) {
  ids = [...new Set(ids.map(Number))];
  if (ids.length === 1) { setSat(ids[0]); return; }
  if (!ids.length) { setWhich("best"); return; }
  S.sat = null; S.which = "chosen"; S.chosen = ids; S.order = orderFor("chosen"); S.open = null; S.screen = S.place ? "main" : "place";
  S.filter = "visible";
  askName();
  address();
  compute();
  render();
}
// A pick on the satellite list: it replaces the choice, or ("+ Add a satellite") joins it
function picked(id) {
  if (S.pickMode === "add") setChosen([...(S.sat ? [S.sat] : S.which === "chosen" ? S.chosen : []), Number(id)]);
  else setSat(id);
}
function openPicker(mode) { S.pickMode = mode; S.screen = "picker"; render(); }

// ---- what is listed ------------------------------------------------------------------------------------------------

function listed() {
  const src = S.sat ? S.result : S.tonight;
  if (!src) return { all: [], shown: [], hidden: 0, clouded: [] };
  const all = src.passes;
  const shown = S.filter === "all" && !visibleOnly() ? all : all.filter((p) => p.visible);
  return { all, hidden: all.length - shown.length, ...ordered(shown) };
}
// A long search lists visible passes only (D-085)
const visibleByMode = (which) => which === "best" || which === "all";
const visibleOnly = () => !S.sat && (visibleByMode(S.which) || !!(S.tonight && S.tonight.visibleOnly) || (selSize() || 0) > BIG_SELECTION);
// The default order by mode (owner, 7 Dec 2026): the best first for Worth looking up and All satellites, the
// soonest first for hand-picked and filtered satellites
// ... but only once the data has brightness estimates (owner, 8 Dec 2026: "fall back to soonest until the brightness
// data is in, so the hours-long high-orbit passes don't top the list"); until then there is no Best to choose
const hasBrightness = () => !!(S.meta && S.meta.magnitudes);
const orderFor = (which) => (visibleByMode(which) && hasBrightness() ? "best" : "soon");
// "Best" order: the space stations first (their brightness estimate is far too faint, D-084), then the brightest
// when the data has brightness estimates, then the most stars, then the soonest
const when = (p) => core.moments(p).first.t;
// {shown, clouded: the passes cloud is likely to hide, when they have been put last, first: the pass that leads before cloud counts}
function ordered(list) {
  if (S.sat) return { shown: list, clouded: [] };
  if (S.order === "soon" || !hasBrightness()) return { shown: list.slice().sort((a, b) => when(a) - when(b) || a.satcat_id - b.satcat_id), clouded: [] };   // (a merge can shift a start by seconds)
  const mag = (p) => (p.mag === null || p.mag === undefined ? 99 : p.mag);
  const ranked = list.slice().sort((a, b) => core.rank(b) - core.rank(a) || (S.meta && S.meta.magnitudes ? mag(a) - mag(b) : 0)
                                     || b.stars - a.stars || when(a) - when(b));
  const [clear, clouded] = core.byCloud(ranked, cloudOf);   // without a forecast nothing is hidden, so nothing moves
  return { shown: [...clear, ...clouded], clouded, first: ranked[0] };
}
function nextVisible(now) {
  const src = S.sat ? S.result : S.tonight;
  return src ? src.passes.find((p) => p.visible && p.vis.end.t > now) || null : null;
}
const spanText = () => (S.span === "tonight" ? "tonight" : `in the next ${S.span} days`);
const GROUP_TITLE = { best: "Worth looking up", all: "All satellites", filter: "Filtered satellites", chosen: "Your satellites" };
const GROUP_CSV = { best: "the space stations and other bright satellites", all: "all satellites", filter: "the filtered satellites", chosen: "the chosen satellites" };
const nameOf = (id) =>   // as the search the visitor chose it from has it
  S.names[id] || `SATCAT ${id}`;
function satName() {
  if (S.result && S.result.sat && S.result.sat.satcat_id === S.sat) return S.result.sat.name;
  return S.sat ? (S.plain[S.sat] || `SATCAT ${S.sat}`) : null;
}

// ---- pieces of the page -------------------------------------------------------------------------------------------

function starsEl(n) {
  if (!n) return h("span", { class: "p-badge is-grey" }, "NOT VISIBLE");
  return h("span", { class: "p-stars", role: "img", "aria-label": `${n} of 5 stars` },
           h("span", { "aria-hidden": "true" }, "★".repeat(n)), h("span", { class: "p-stars-off", "aria-hidden": "true" }, "★".repeat(5 - n)));
}

function numbers(p) {
  const m = core.moments(p);
  const startLabel = m.first.why === "rise" ? "Rises" : "Appears";
  const endLabel = m.last.why === "set" ? "Sets" : "Fades";
  const note = { shadow: " (shadow)", dusk: " (dark enough)", dawn: " (sky brightens)" };
  const row = (label, pt, extra) => h("tr", null, h("th", { scope: "row" }, label), h("td", null, hms(pt.t)),
                                      h("td", null, `${Math.round(pt.el)}°`),
                                      h("td", null, `${core.dir16(pt.az)} ${Math.round(pt.az)}°${extra || ""}`));
  return h("table", { class: "p-num" },
           h("thead", null, h("tr", null, h("td", null), h("th", { scope: "col" }, "Time"), h("th", { scope: "col" }, "Angle"), h("th", { scope: "col" }, "Direction"))),
           h("tbody", null, row(startLabel, m.first, note[m.first.why]), row("Highest", m.high), row(endLabel, m.last, note[m.last.why])));
}

// The pass in plain words, with the compass directions written out
function sentence(p) {
  const m = core.moments(p);
  if (!p.visible) {
    return `${NOT_VISIBLE_WHY[p.reason]}. `
      + `It crosses from the ${core.word16(m.first.az)} to the ${core.word16(m.last.az)}, ${Math.round(m.high.el)}° above the horizon at its highest.`;
  }
  const start = WHY_START[m.first.why], end = WHY_END[m.last.why];
  return `Look ${core.word16(m.first.az)} at ${hm(m.first.t)}${start ? `, ${start}` : ""}. Highest in the ${core.word16(m.high.az)}, `
    + `${Math.round(m.high.el)}° above the horizon. ${m.last.why === "set" ? "Sets" : "Fades"} in the ${core.word16(m.last.az)}${end ? ` ${end}` : ""}.`;
}

function download(name, type, text) {
  S.downloads.push({ name, type, text });
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = h("a", { href: url, download: name, hidden: true });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}
function remind(p) {
  const sat = { satcat_id: p.satcat_id, name: p.name };
  download(`sattrack-pass-${p.satcat_id}-${core.utcStamp(core.moments(p).first.t)}.ics`, "text/calendar;charset=utf-8",
           core.icsFor(p, sat, S.place.name, Date.now()));
}
function downloadCsv() {
  const src = S.sat ? S.result : S.tonight, a = src.asked;
  const text = core.csvFor(sorted(listed().shown), {
    satName: S.sat ? (S.names[S.sat] || satName()) : null, satcatId: S.sat, lat: a.lat, lon: a.lon, placeName: S.place.name,
    group: S.sat ? null : S.which === "best" && !(S.meta && S.meta.magnitudes) ? "the space stations" : GROUP_CSV[S.which],
    onlyVisible: S.filter === "visible" || visibleOnly(), minAngle: a.minAngle, fromMs: a.fromMs,
    toMs: a.span !== "tonight" ? a.fromMs + Number(a.span) * 86400000 : src.window.end,
    epoch: S.sat && S.result.sat ? S.result.sat.epoch : null });
  download(S.sat ? `sattrack-passes-${S.sat}.csv` : `sattrack-passes-${S.which === "best" ? "" : `${S.which}-`}${a.span === "tonight" ? "tonight" : `${a.span}-days`}.csv`, "text/csv;charset=utf-8", text);
}

// extra buttons for a pass: static/passes/look.js adds "Look now" here once it has loaded
const passActions = [];
const workerListeners = [];   // (message) => {}: look.js hears the worker's answers through this
function actions(p, where) {
  const i = passKey(p);
  return h("div", { class: "p-actions" },
           passActions.map((add) => add(p, where)),
           button(`p-ics-${where}-${i}`, "Remind me", () => remind(p), { class: "p-btn", title: "Download a calendar file (.ics) for this pass" }),
           !S.sat && button(`p-all-${where}-${i}`, `All passes of ${p.name}`, () => setSat(p.satcat_id), { class: "p-btn is-ghost" }),
           h("a", { href: `/sat_visualisation#v=1&sat=${p.satcat_id}`, id: `p-globe-${where}-${i}`, class: "p-btn is-ghost" }, "Show on globe"));
}

function detail(p, where) {
  return [numbers(p), h("p", { class: "p-words" }, sentence(p)), p.visible ? expect(p) : null,
          p.rocket ? h("p", { class: "p-small p-catalogued" }, core.catalogued(p)) : null,
          p.together && p.together.length
            ? h("p", { class: "p-small" }, `Flying with it: ${p.together.join(", ")}.`) : null,
          actions(p, where)];
}

function card(p, now, picked) {
  const key = passKey(p), m = core.moments(p), open = S.open === key;
  const route = `${core.dir16(m.first.az)} → ${core.dir16(m.last.az)}`;
  const facts = `${lasts(p.seconds)} · up to ${Math.round(m.high.el)}°`;
  const spoken = `${dayLabel(m.first.t, now)} ${hm(m.first.t)}${S.sat ? "" : `, ${p.name}${twin(p) ? `, ${twin(p)}` : ""}`}, `
    + (p.visible ? `look ${core.word16(m.first.az)} to ${core.word16(m.last.az)}` : NOT_VISIBLE[p.reason].toLowerCase())
    + `, ${lasts(p.seconds).replace(" min", " minutes").replace(/ s$/, " seconds")}, up to ${Math.round(m.high.el)} degrees`
    + (p.visible ? `, ${p.stars} of 5 stars${hasBrightness() ? `, ${core.brightness(p).short}` : ""}${cloudOf(p) !== null ? `, ${core.cloudWord(cloudOf(p)).toLowerCase()}` : ""}` : ", not visible");
  const what = S.sat
    ? [h("span", { class: "p-what-1" }, p.visible ? `Look ${route}` : NOT_VISIBLE[p.reason]), h("span", { class: "p-what-2" }, facts)]
    : [h("span", { class: "p-what-1 is-name" }, p.name, p.together && p.together.length ? h("span", { class: "p-plus" }, ` +${p.together.length}`) : null),
       h("span", { class: "p-what-2" }, [route, facts, twin(p)].filter(Boolean).join(" · "))];
  return h("article", { class: "p-pass" + (p.visible ? " is-vis" : "") + (open ? " is-open" : "") + (picked === p ? " is-picked" : ""), "data-pass": key },
           h("button", { type: "button", class: "p-pass-head", "data-k": `p-pass-${key}`, "aria-expanded": String(open), "aria-label": spoken,
                         onclick: () => { S.open = open ? null : key; render(); } },
             h("span", { class: "p-when" }, h("span", { class: "p-time" }, hm(m.first.t)), h("span", { class: "p-day" }, dayLabel(m.first.t, now))),
             h("span", { class: "p-what" }, what, p.visible ? cloudLine(p) : null),
             h("span", { class: "p-rate" }, starsEl(p.visible ? p.stars : 0), p.visible ? brightEl(p) : null)),
           open ? h("div", { class: "p-pass-more" }, h("div", { class: "p-card-sky" }, skyOf(p, "card")), h("div", { class: "p-card-facts" }, detail(p, "card"))) : null);   // a laptop has both in the panel beside the list
}

// The whole sky seen from above the visitor: the horizon is the rim, straight up is the centre, north at the top
function dome(p, others, where) {
  const track = p.track.length ? p.track : S.tracks[passKey(p)];
  if (!track) { wantTrack(p); return h("p", { class: "p-small", id: `p-dome-wait-${where}` }, "Drawing the sky chart…"); }
  const g = sky(`Sky chart of the pass: ${sentence(p)}`), pt = skyPoint;
  for (const q of others) {
    const [x, y] = pt(q.vis.peak.az, q.vis.peak.el), to = () => openFrom(q, where);
    g.append(s("circle", { cx: x, cy: y, r: 2.6, class: "p-peak" }), s("circle", { cx: x, cy: y, r: 7, class: "p-hit", "data-dot": passKey(q), onclick: to }, s("title", null, `${hm(q.vis.start.t)} ${callIt(q)}${twin(q) ? `, ${twin(q)}` : ""}`)));
  }
  path(g, track);
  const m = core.moments(p), mark = (q, cls, label, dy) => {
    const [x, y] = pt(q.az, q.el), by = y + dy;
    if (dy > 0 ? y > 196 || (Math.abs(x - C) > 74 && Math.abs(by - C) < 14) : Math.abs(x - C) < 26 && Math.abs(by - 98) < 12) dy = dy > 0 ? -10 : 18;   // clear of the S, W and E, and of the 60° mark
    g.append(s("circle", { cx: x, cy: y, r: 4.5, class: cls }), s("text", { x: Math.min(214, Math.max(26, x)), y: y + dy, "text-anchor": "middle", class: "p-dome-label" }, label));
  };
  mark(m.first, "p-dome-dot", hm(m.first.t), 16);
  mark(m.high, "p-dome-dot is-high", `${Math.round(m.high.el)}°`, -8);
  mark(m.last, "p-dome-dot is-end", hm(m.last.t), 16);
  return g;
}
// A dot on the sky opens its pass: in the panel beside the list, or its own card on a smaller screen, brought into view
function openFrom(q, where) {
  S.open = passKey(q);
  if (where === "card") S.limit = Math.max(S.limit, listed().shown.indexOf(q) + 1);
  render();
  const head = where === "card" && S.el.querySelector(`[data-k="p-pass-${passKey(q)}"]`);
  if (head) { head.focus({ preventScroll: true }); head.scrollIntoView({ block: "start", behavior: "instant" }); }
}
// The sky for an open pass, with tonight's other good passes as dots
function skyOf(p, where) {
  const others = alsoTonight(p);
  return [dome(p, others, where), h("p", { class: "p-small" }, others.length ? "Your whole sky: the rim is the horizon. Each dot is another good pass tonight, at its highest point. Choose one to see its path."
    : "The whole sky: the rim is the horizon, the centre is straight up.")];
}
const C = 120, R = 100, skyPoint = (az, el) => { const r = R * (90 - Math.max(0, el)) / 90, a = az * Math.PI / 180; return [C + r * Math.sin(a), C - r * Math.cos(a)]; };
function path(g, track) {   // a pass across the sky, the part you can see in gold
  const line = (pts, cls) => pts.length > 1 && g.append(s("polyline", { points: pts.map((q) => skyPoint(q[1], q[2]).map((v) => v.toFixed(1)).join(",")).join(" "), class: cls }));
  line(track, "p-dome-path is-dim");
  line(track.filter((q) => q[4]), "p-dome-path");
}
function sky(label) {   // the empty chart
  const g = s("svg", { viewBox: "0 0 240 240", class: "p-dome", role: "img", "aria-label": label });
  g.append(s("circle", { cx: C, cy: C, r: R, class: "p-dome-sky" }));
  for (const e of [30, 60]) g.append(s("circle", { cx: C, cy: C, r: R * (90 - e) / 90, class: "p-dome-ring" }), s("text", { x: C + 3, y: C - R * (90 - e) / 90 + 11, class: "p-dome-tick" }, `${e}°`));
  g.append(s("line", { x1: C, y1: C - R, x2: C, y2: C + R, class: "p-dome-ring" }), s("line", { x1: C - R, y1: C, x2: C + R, y2: C, class: "p-dome-ring" }));
  for (const [l, a] of [["N", 0], ["E", 90], ["S", 180], ["W", 270]]) { const [x, y] = skyPoint(a, -11); g.append(s("text", { x, y: y + 4, "text-anchor": "middle", class: "p-dome-nesw" }, l)); }
  return g;
}

// ---- how bright, and whether you will see it (D-150) -----------------------------------------------------------------

const NASA_ISS = "https://www.nasa.gov/spot-the-station/";
const away = (href, text, id) => h("a", { href, id, class: "p-link", target: "_blank", rel: "noopener" }, text);
const brightEl = (p) => (hasBrightness() ? h("span", { class: "p-bright" }, core.brightness(p).short) : null);
// The parts of the answer to "will I see it", under an open pass
function expect(p) {
  const c = S.cloud.on && S.cloud.state === "shown" ? cloudOf(p) : null, [verdict, why] = core.chance(p, c);
  const row = (k, v) => h("tr", null, h("th", { scope: "row" }, k), h("td", null, v));
  const bright = p.satcat_id === core.ISS ? ["Very bright. ", away(NASA_ISS, "NASA", "p-nasa-link"), " calls it the third brightest object in the sky. SatTrack has no measured figure for it yet."] : core.brightness(p).full;
  return h("div", { class: "p-expect" }, h("p", { class: "p-chance" }, h("b", null, verdict), `: ${why}.`),
           h("table", { class: "p-why" }, h("tbody", null, hasBrightness() ? row("Bright", bright) : null, row("High", `${Math.round(p.vis.peak.el)}° up, ${howHigh(p.vis.peak.el)}`),
             row("In view", lasts(p.seconds)), row("Dark", p.sun <= -12 ? "Yes, fully dark" : "Not quite: twilight"),
             S.cloud.on && S.cloud.state === "shown" ? row("Cloud", c === null ? "No forecast yet. One comes 7 days before." : `${core.cloudWord(c)}, ${c}% covered`) : null)));
}

// ---- the cloud forecast (D-150) ----------------------------------------------------------------------------------------
// Nothing is asked for until the visitor presses the button that says what is sent. It is then asked for by this browser,
// for the place to 0.1 degrees, at most once an hour, and stays on until they turn it off.

const OPEN_METEO = "https://open-meteo.com/";
function askCloud(again) {
  const c = S.cloud;
  if (!c.on || !S.place || !S.cfg.cloud) return;
  const url = core.forecastUrl(S.cfg.weather, S.place);
  if (!again && c.key === url && Date.now() - c.at < (c.state === "down" ? 300000 : 3600000)) return;
  if (c.w) c.w.terminate();
  if (c.key !== url) c.data = null;
  c.key = url; c.at = Date.now(); if (!c.data) c.state = "asking";
  const w = c.w = new Worker(S.cfg.cloud, { type: "module" }), done = (doc) => {
    if (c.w !== w) return;
    w.terminate(); c.w = null;
    const got = core.readForecast(doc);   // an older forecast for this place stays when a newer one can't be had
    if (got) c.data = got;
    c.state = c.data ? "shown" : "down";
    if (S.screen === "main") render();
  };
  w.onmessage = ({ data }) => done(data);
  w.onerror = () => done(null);
  w.postMessage(url);
}
function setCloud(on) {
  const c = S.cloud;
  if (c.w) { c.w.terminate(); c.w = null; }
  c.on = on; c.state = "off"; c.key = null; c.data = null;
  save();
  if (on) { askCloud(); if (window.sattrackDid) window.sattrackDid("cloud_shown"); }
  render();
}
const cloudOf = (p) => (S.cloud.data && S.cloud.on ? core.cloudAt(S.cloud.data, core.moments(p).high.t) : null);
// how grey an hour is drawn: a nearly clear hour looks clear
const shade = (c) => `--c:${Math.round(100 * (c / 100) ** 1.7)}%`;
function cloudLine(p) {   // a pass's own cloud, in the list
  if (!S.cloud.on || S.cloud.state !== "shown") return null;
  const c = cloudOf(p);
  return h("span", { class: "p-what-2" }, c === null ? "No cloud forecast yet" : [h("span", { class: "p-sky", style: shade(c), "aria-hidden": "true" }), ` ${core.cloudWord(c)} · ${c}% cloud`]);
}
const overHere = () => (S.place.name ? core.overWords(S.place.name) : "over you");
const cloudCredit = () => ["For your place, asked for by your browser. ", away(OPEN_METEO, "Weather data by Open-Meteo.com", "p-cloud-credit"), ". ",
                           button("p-cloud-off", "Turn off", () => setCloud(false), { class: "p-textbtn" })];
const WHAT_IS_SENT = "Your browser asks Open-Meteo, a weather service, and sends it your place to about 10 km.";
const cloudOn = () => button("p-cloud-on", "Show the cloud forecast", () => setCloud(true), { class: "p-btn" });
const CLOUD_DOWN = "The cloud forecast can’t be reached right now. The pass times below are not affected.";
function nightCard(night, passes, now) {
  const c = S.cloud, card = (title, ...kids) => h("section", { class: "p-night", id: "p-night", "aria-labelledby": "p-night-h" }, h("h2", { class: "p-h2", id: "p-night-h" }, title), kids);
  if (!S.cfg.cloud) return null;
  if (!c.on) return card("Will it be clear tonight?", h("p", null, `See the cloud hour by hour, and for every pass below. ${WHAT_IS_SENT}`), cloudOn());
  if (c.state === "asking") return card(`Sky ${overHere()} tonight`, h("p", { role: "status" }, "Asking for the cloud forecast…"));
  const hours = c.data && night ? core.nightHours(c.data, night, now) : [];
  if (c.state === "down" || (night && hours.length < 2)) {
    return card(`Sky ${overHere()} tonight`, h("p", { role: "status" }, CLOUD_DOWN),
                h("div", { class: "p-night-down" }, button("p-cloud-again", "Try again", () => { askCloud(true); c.state = "asking"; render(); }, { class: "p-btn is-small" }), button("p-cloud-off", "Turn off", () => setCloud(false), { class: "p-textbtn" })));
  }
  if (!night) return card(`Sky ${overHere()} tonight`, h("p", { role: "status" }, "Working out when it gets dark…"));
  const from = hours[0].t, span = hours.length * 3600000;
  const good = passes.filter((p) => p.visible && p.stars >= 4 && (p.satcat_id === core.ISS || (core.brightness(p).mag ?? 99) <= 2.6) && p.vis.peak.t >= Math.max(now, from) && p.vis.peak.t < from + span);
  const label = (t) => { const d = new Date(t); return d.getMinutes() ? hm(t) : pad(d.getHours()); };
  return card(night.kind === "no-dark" ? `Cloud ${overHere()}, hour by hour` : core.nightWords(hours, overHere(), (t) => (hm(t) === "00:00" ? "midnight" : hm(t))),
              h("div", { class: "p-tl", role: "img", "aria-label": `Cloud hour by hour: ${hours.map((x) => `${hm(x.t)} ${x.cloud}%`).join(", ")}` },
                h("div", { class: "p-tl-dots" }, good.map((p) => h("i", { class: p.satcat_id === core.ISS ? "is-iss" : null, style: `left:${((p.vis.peak.t - from) / span * 100).toFixed(1)}%` }))),
                h("div", { class: "p-strip" }, hours.map((x) => h("span", { class: "p-cell", style: shade(x.cloud) }))),
                h("div", { class: "p-hrs" }, hours.map((x, i) => h("span", null, i % 3 === 0 ? label(x.t) : "")))),
              h("p", { class: "p-key", "aria-hidden": "true" }, good.length ? h("span", null, h("i", { class: "p-dot" }), "a bright pass") : null,
                h("span", null, h("i", { class: "p-cell", style: shade(5) }), "clear"), h("span", null, h("i", { class: "p-cell", style: shade(97) }), "cloudy")),
              h("p", { class: "p-small" }, cloudCredit()));
}

const callIt = (p) => (p.satcat_id === core.ISS ? "Space station" : p.name);
// Tonight's other passes worth a look, as dots at their highest points on the chosen one's sky (D-150): the most stars first
const DOTS = 25;
function alsoTonight(p) {
  if (S.sat || S.span !== "tonight" || !p.visible) return [];
  return listed().shown.filter((q) => q !== p && q.visible && q.stars >= 3).sort((a, b) => b.stars - a.stars).slice(0, DOTS - 1);
}
function chosen(p, now) {
  const m = core.moments(p);
  return h("aside", { class: "p-detail", id: "p-detail", "aria-label": "The chosen pass" },
           h("div", { class: "p-detail-head" },
             h("h2", { class: "p-h2" }, `${S.sat ? "" : `${p.name} · `}${dayLabel(m.first.t, now)} ${hm(m.first.t)} to ${hm(m.last.t)}`),
             p.visible ? h("span", { class: "p-badge" }, "VISIBLE") : h("span", { class: "p-badge is-grey" }, "NOT VISIBLE")),
           h("div", { class: "p-detail-body", id: "p-detail-body", "data-k": "p-detail-body", "data-of": passKey(p), tabindex: "0", role: "region", "aria-label": "Details of the chosen pass", onscroll: moreBelow },
           skyOf(p, "side"),
           detail(p, "side")),
           h("button", { type: "button", class: "p-detail-more", id: "p-detail-more", tabindex: "-1", "aria-hidden": "true", hidden: true,
                         onclick: () => { const b = document.getElementById("p-detail-body"); b.scrollBy({ top: b.clientHeight * 0.8, behavior: "smooth" }); } }, "More below ↓"));
}
// The panel scrolls by itself, and says so while there is more under its edge. The keyboard scrolls the panel itself
function moreBelow() {
  const b = document.getElementById("p-detail-body"), more = document.getElementById("p-detail-more");
  if (b && more) more.hidden = b.scrollHeight - b.clientHeight - b.scrollTop < 8;
}

function countdown(p, now) {
  const m = core.moments(p), under = m.first.t <= now;
  return h("section", { class: "p-count", id: "p-count", "aria-label": "Next visible pass" },
           h("div", { class: "p-count-lbl" }, S.sat ? "Next visible pass" : `Next: ${p.name}`),
           h("div", { class: "p-count-big", id: "p-count-big", "data-start": m.first.t, "data-end": m.last.t },
             under ? "Happening now" : until(m.first.t - now)),
           h("div", { class: "p-count-line" }, `${dayLabel(m.first.t, now)} ${hm(m.first.t)} · look ${core.dir16(m.first.az)} · ${lasts(p.seconds)} · ${howHigh(m.high.el)}`));
}

const SORTS = { time: (p) => core.moments(p).first.t, angle: (p) => core.moments(p).high.el, lasts: (p) => p.seconds, stars: (p) => p.stars };
function sorted(passes) {
  const f = SORTS[S.sort.key];
  return passes.slice().sort((a, b) => (f(a) - f(b)) * S.sort.dir || core.moments(a).first.t - core.moments(b).first.t);
}
function table(passes, now) {
  const head = (key, text) => {
    const on = S.sort.key === key;
    return h("th", { scope: "col", "aria-sort": on ? (S.sort.dir > 0 ? "ascending" : "descending") : "none" },
             button(`p-sort-${key}`, [text, h("span", { class: "p-sort-mark", "aria-hidden": "true" }, on ? (S.sort.dir > 0 ? " ▲" : " ▼") : "")],
                    () => { S.sort = { key, dir: on ? -S.sort.dir : (key === "time" ? 1 : -1) }; render(); }, { class: "p-sort" }));
  };
  const bright = hasBrightness(), clouds = S.cloud.on && S.cloud.state === "shown";
  // in a narrow list how bright and the cloud go under the name instead of in columns of their own
  const aside = (p) => (p.visible ? [bright ? core.brightness(p).short : null, clouds && cloudOf(p) !== null ? `${cloudOf(p)}% cloud` : null].filter(Boolean).join(", ") : "");
  const two = (a, b, c) => h("td", null, h("span", { class: "p-t1" }, a), h("span", { class: "p-t2" }, b), c ? h("span", { class: "p-t3" }, c) : null);
  const rows = sorted(passes).slice(0, shownLimit()).map((p) => {
    const m = core.moments(p);
    return h("tr", { class: p.visible ? "is-vis" : "is-not", "data-pass": passKey(p) },
             two(S.sat ? shortDate(m.first.t) : p.name, S.sat ? dayLabel(m.first.t, now) : [shortDate(m.first.t), twin(p)].filter(Boolean).join(" · "), aside(p)),
             two(hms(m.first.t), `${core.dir16(m.first.az)} ${Math.round(m.first.az)}°`),
             two(hms(m.high.t), `${Math.round(m.high.el)}° ${core.dir16(m.high.az)}`),
             two(hms(m.last.t), `${core.dir16(m.last.az)} ${Math.round(m.last.az)}°${m.last.why === "shadow" ? " shadow" : ""}`),
             h("td", null, lasts(p.seconds)),
             clouds ? h("td", { class: "p-t-wide" }, !p.visible ? "" : cloudOf(p) === null ? "–" : `${cloudOf(p)}%`) : null, bright ? h("td", { class: "p-t-wide" }, p.visible ? core.brightness(p).short : "") : null,
             h("td", null, p.visible ? h("span", { class: "p-stars", role: "img", "aria-label": `${p.stars} of 5 stars` }, `${p.stars}★`) : h("span", { class: "p-t2" }, { daylight: "day", shadow: "shadow", brief: "brief" }[p.reason])));
  });
  return h("div", { class: "p-table-wrap" },
           h("table", { class: "p-table", id: "p-table" },
             h("caption", { class: "p-sr" }, "Passes: when each starts, is highest and ends, with the angle above the horizon and the compass direction"),
             h("thead", null, h("tr", null, head("time", "When"), h("th", { scope: "col" }, "Starts"), head("angle", "Highest"),
                                 h("th", { scope: "col" }, "Ends"), head("lasts", "Lasts"), clouds ? h("th", { scope: "col", class: "p-t-wide" }, "Cloud") : null, bright ? h("th", { scope: "col", class: "p-t-wide" }, "How bright") : null, head("stars", "Stars"))),
             h("tbody", null, rows)),
           h("p", { class: "p-small" }, "Angle: degrees above the horizon. Direction: compass point and bearing. The CSV has every figure in UTC."));
}

function angleDrawing() {
  const a = S.minAngle * Math.PI / 180, len = Math.min(128, 50 / Math.sin(a)), x0 = 150, y0 = 58;
  const arc = 44, ax = x0 + arc * Math.cos(a), ay = y0 - arc * Math.sin(a);
  return s("svg", { viewBox: "0 0 300 74", class: "p-angle-svg", role: "img", "aria-label": `A line ${S.minAngle} degrees above the horizon` },
           s("path", { d: "M10 58 H290", class: "p-angle-ground" }),
           s("rect", { x: 22, y: 42, width: 16, height: 16, class: "p-angle-roof" }), s("rect", { x: 42, y: 34, width: 12, height: 24, class: "p-angle-roof" }),
           s("path", { d: "M64 58 l8 -22 l8 22z", class: "p-angle-roof" }),
           s("path", { d: `M${x0} ${y0} L${(x0 + len * Math.cos(a)).toFixed(1)} ${(y0 - len * Math.sin(a)).toFixed(1)}`, class: "p-angle-ray" }),
           s("path", { d: `M${x0 + arc} ${y0} A${arc} ${arc} 0 0 0 ${ax.toFixed(1)} ${ay.toFixed(1)}`, class: "p-angle-arc" }),
           s("text", { x: x0 + arc + 6, y: y0 - 6, class: "p-angle-text" }, `${S.minAngle}°`),
           s("text", { x: x0, y: 71, "text-anchor": "middle", class: "p-angle-you" }, "you"));
}

// The four choices of satellites (layout A below)
const WHICH = [["best", "★ Worth looking up", "p-which-best"], ["all", "All satellites", "p-which-all"],
               ["chosen", "Choose", "p-which-one"], ["filter", "Filter", "p-which-filter"]];
function whichLine(mode) {
  if (mode === "best") return "The space stations" + (S.meta && S.meta.magnitudes ? " and the brightest objects" : "") + ": easy to see with just your eyes.";
  if (mode === "all") return `Every object SatTrack tracks${S.meta ? ` (${S.meta.count.toLocaleString("en-GB")})` : ""}. Only passes you can see, the ${hasBrightness() ? "brightest" : "best"} first.`;
  if (mode === "chosen") return "One or more satellites, picked from the list.";
  return "Satellites matching your filters, e.g. payloads launched this year.";
}
function segs(id, label, items, on, pick) {
  return h("div", { class: "p-seg p-seg-fill", role: "group", "aria-label": label, id, style: `grid-template-columns: repeat(${items.length}, 1fr)` },
           items.map(([v, text, bid]) => button(bid, text, () => pick(v), { class: "p-seg-btn" + (v === on ? " is-on" : ""), "aria-pressed": String(v === on) })));
}
// The left panel, layout A (owner, 8 Dec 2026: "Preference is A for top panel" ... "Yup - looks good. Layout A";
// "Issue with B is that there's a lot of empty space"): one bordered panel with dividers; Satellites is a 2x2 block of
// square segments, each with a small second line, and a one-line explanation under it; When is a segmented bar;
// Watching from is the place with Change and Remember; Filters is a row that opens the visible and angle choices.
const WHICH_SUB = { best: "Bright & easy", all: "Every object", chosen: "One or more satellites", filter: "By type, owner…" };
function side(now) {
  const p = S.place, mode = S.sat ? "chosen" : S.which;
  const spans = capped() ? SPAN_CHIPS.filter(([v]) => CAPPED_SPANS.includes(v)) : SPAN_CHIPS;
  const shown = visibleOnly() || S.filter === "visible";
  const pickWhich = (w) => {
    if (w === "chosen") openPicker("replace");
    else if (w === "filter") openFilter();
    else if (w !== mode) setWhich(w);
  };
  return h("div", { class: "p-side" },
           h("div", { class: "p-panelA", id: "p-rows" },
             h("section", { class: "p-arow" },
               h("div", { class: "p-lbl", id: "p-which-lbl" }, "Satellites"),
               h("div", { class: "p-seg p-seg-fill p-seg-2x2", role: "group", "aria-labelledby": "p-which-lbl" },
                 WHICH.map(([w, text, id]) => button(id, [h("span", null, text), h("small", { class: "p-seg-sub" }, WHICH_SUB[w])],
                                                     () => pickWhich(w), { class: "p-seg-btn" + (w === mode ? " is-on" : ""), "aria-pressed": String(w === mode) }))),
               h("p", { class: "p-small p-anote", id: "p-which-line" }, whichLine(mode)),
               whichDetail(mode)),
             h("section", { class: "p-arow" },
               h("div", { class: "p-lbl", id: "p-when-lbl" }, "When"),
               segs("p-when", "When", spans.map(([v, text]) => [v, text, `p-span-${v}`]), S.span, (v) => { S.span = v; S.open = null; compute(); render(); }),
               spans.length < SPAN_CHIPS.length
                 ? h("p", { class: "p-small p-anote", id: "p-span-note" }, `With ${(selSize() || 0).toLocaleString("en-GB")} satellites, SatTrack looks ahead tonight or 3 days at most.`) : null),
             h("section", { class: "p-arow" },
               h("div", { class: "p-lbl" }, "Watching from"),
               h("div", { class: "p-locline" }, h("span", { class: "p-pin", "aria-hidden": "true" }),
                 h("span", { class: "p-loc-text" }, h("b", { id: "p-place-name" }, placeLabel(p)), p.name ? h("span", { class: "p-loc-co" }, ` · ${core.formatPlace(p.lat, p.lon)}`) : null),
                 button("p-place-change", "Change", openPlace, { class: "p-btn p-sq" })),
               rememberBox()),
             h("section", { class: "p-arow" },
               button("p-filters-sum", [h("b", null, "Filters"), h("span", { class: "p-afl-v" }, `${shown ? "Visible" : "All passes"} · higher than ${S.minAngle}° ${filtersOpen() ? "⌃" : "›"}`)],
                      () => { S.filtersOpen = !filtersOpen(); render(); },
                      { class: "p-afl", "aria-expanded": String(filtersOpen()), "aria-controls": "p-filters" }),
               filtersOpen()
                 ? h("div", { class: "p-filters", id: "p-filters" },
                     h("div", { class: "p-lbl", id: "p-show-lbl" }, "Show"),
                     visibleOnly()
                       ? h("p", { class: "p-small", id: "p-visible-note" }, S.which === "best" ? "Worth looking up lists the passes you can see."
                           : S.which === "all" ? "With all satellites, only the passes you can see are listed."
                             : "With this many satellites, only the passes you can see are listed.")
                       : segs("p-show", "Show", [["visible", "Visible", "p-chip-visible"], ["all", "All passes", "p-chip-all"]], S.filter,
                              (v) => { S.filter = v; S.open = null; render(); }),
                     h("div", { class: "p-lbl", id: "p-angle-lbl" }, "Only passes that rise higher than"),
                     angleDrawing(),
                     segs("p-angles", "Only passes that rise higher than", ANGLE_CHIPS.map(([v, text]) => [v, text, `p-angle-${v}`]), S.minAngle,
                          (v) => { S.minAngle = v; S.open = null; compute(); render(); }),
                     h("p", { class: "p-small" }, "The angle above the horizon: 0° is the horizon, 90° is straight up."))
                 : null)));
}
// The filters start open on a laptop, folded on a phone, until the visitor says otherwise
const filtersOpen = () => (S.filtersOpen === undefined || S.filtersOpen === null ? window.matchMedia("(min-width: 768px)").matches : !!S.filtersOpen);

// Under the choice: what it means, and what can be done with it
function whichDetail(mode) {
  const add = button("p-sat-add", "+ Add a satellite", () => openPicker("add"), { class: "p-linkbtn" });
  if (mode === "chosen" && S.sat) {
    return h("div", { class: "p-row-sub p-links" },
             button("p-sat-change", "Change", () => openPicker("replace"), { class: "p-linkbtn" }),
             h("a", { href: `/sat_visualisation#v=1&sat=${S.sat}`, id: "p-back-tracker", class: "p-link" }, "Show it on the globe →"), add);
  }
  if (mode === "chosen") {
    return h("div", { class: "p-row-sub" },
             h("div", { class: "p-chips", id: "p-chosen", role: "group", "aria-label": "Your satellites" },
               S.chosen.map((id) => button(`p-chosen-x-${id}`, [nameOf(id), h("span", { "aria-hidden": "true" }, " ✕")],
                                           () => setChosen(S.chosen.filter((x) => x !== id)),
                                           { class: "p-chip", "aria-label": `Remove ${nameOf(id)}` }))),
             h("div", { class: "p-links" }, add));
  }
  if (mode === "filter") {
    return h("div", { class: "p-row-sub" }, h("p", { class: "p-small", id: "p-which-note" }, filterSummary(S.filterSpec)),
             h("div", { class: "p-links" }, button("p-filter-change", "Change the filter", openFilter, { class: "p-linkbtn" })));
  }
  return null;
}

function rememberBox() {
  return h("label", { class: "p-remember" },
           h("input", { type: "checkbox", id: "p-remember", "data-k": "p-remember", checked: S.remember,
                        onchange: (e) => { S.remember = e.target.checked; save(); } }),
           " Remember on this device");
}

function summaryLine(L, src) {
  const n = L.shown.length, plural = (k, w) => `${k} ${w}${k === 1 || k === "1" ? "" : (w.endsWith("s") ? "es" : "s")}`;
  if (!S.sat) {
    const g = S.tonight, k = n.toLocaleString("en-GB");
    const text = n ? `${S.filter === "visible" || visibleOnly() ? plural(k, "visible pass") : plural(k, "pass")} ${spanText()}` : "";
    return g && S.busy && g.total ? `${text}${text ? " · " : ""}checked ${g.done.toLocaleString("en-GB")} of ${g.total.toLocaleString("en-GB")} satellites` : text;
  }
  const span = S.span === "tonight" ? "tonight" : `in the next ${S.span} days`;
  const what = S.filter === "visible" ? plural(n, "visible pass") : plural(n, "pass");
  const hidden = S.filter === "visible" && L.hidden ? ` (${L.hidden} not visible hidden)` : "";
  return src.always ? "" : `${what} ${span}${hidden}`;
}

function emptyText(src) {
  const name = satName() || "The satellite";
  if (S.sat && src.sat === null) return `SatTrack has no orbit data for SATCAT ${S.sat}. Pick another satellite.`;
  if (S.sat && src.failed) return `${name}'s orbit data can't be used to predict passes right now.`;
  if (S.sat && src.always) {
    return src.look ? `${name} doesn't rise or set here: it stays ${Math.round(src.look.el)}° above the horizon to the ${core.word16(src.look.az)} (${core.dir16(src.look.az)} ${Math.round(src.look.az)}°). Satellites in geostationary orbit keep pace with the Earth's turning.`
                    : `${name} stays above the horizon here.`;
  }
  if (src.window && src.window.kind === "no-dark" && (!S.sat || S.filter === "visible")) {
    return "The sky doesn't get dark enough here in the next day (the Sun stays less than 6° below the horizon), so no pass is visible to the eye.";
  }
  if (!S.sat && S.which === "best") return `No space station makes a ${S.filter === "visible" ? "visible " : ""}pass here ${spanText()}. Try a longer time, or pick a satellite.`;
  if (!S.sat) return `None of these satellites makes a ${S.filter === "visible" || visibleOnly() ? "visible " : ""}pass here ${spanText()}.`;
  const span = S.span === "tonight" ? "tonight" : `in the next ${S.span} days`;
  if (S.filter === "visible" && src.passes.length) return `${name} passes ${src.passes.length} time${src.passes.length === 1 ? "" : "s"} ${span}, but never while it is lit and your sky is dark. Choose "All passes" to see them.`;
  return `${name} doesn't rise higher than ${S.minAngle}° above your horizon ${span}.`;
}

function mainScreen(now) {
  const src = S.sat ? S.result : S.tonight, L = listed();
  S.apart = core.apart(L.shown);
  // a list is shown only for what is asked for now: a change of satellite, place, span or angle shows "Working out"
  const a = src && src.asked;
  const current = !!a && a.sat === S.sat && a.key === selKey() && a.lat === S.place.lat && a.lon === S.place.lon
    && a.minAngle === S.minAngle && a.span === S.span;
  const next = current ? nextVisible(now) : null;
  const picked = current ? (L.shown.find((p) => passKey(p) === S.open) || L.shown[0] || null) : null;
  // what cloud did to this order: the cards only, as the table has an order of its own
  const some = L.clouded.length && L.clouded.length < L.shown.length, cutAt = some ? L.clouded[0] : null, cards = S.view === "cards" && current;
  const led = cards && some && L.clouded.includes(L.first) ? L.first : null;
  let body;
  if (S.error) body = h("p", { class: "p-empty", role: "alert" }, S.error);
  else if (!current || (S.busy && !L.shown.length)) body = h("p", { class: "p-empty", role: "status" }, S.ready ? "Working out the passes…" : "Loading the orbit data…");
  else if (!L.shown.length) body = h("p", { class: "p-empty", id: "p-empty", role: "status" }, emptyText(src));
  else body = S.view === "table" ? table(L.shown, now) : h("div", { class: "p-cards", id: "p-cards" }, L.shown.slice(0, shownLimit()).map((p) => [p === cutAt ? h("h2", { class: "p-h2 p-cut", id: "p-cut" }, `Likely hidden by cloud (${L.clouded.length.toLocaleString("en-GB")})`) : null, card(p, now, picked)]));
  const left = current && !S.error ? L.shown.length - shownLimit() : 0;
  const epoch = S.sat && current && src.sat && src.sat.epoch ? Date.parse(src.sat.epoch + "Z") : null;
  const zone = zoneShort();
  return h("div", { class: "p-main" + (picked && S.view === "cards" ? " has-detail" : "") },
           side(now),
           h("div", { class: "p-mid" },
             h("h1", { class: "p-title", id: "p-title" }, S.sat ? `Passes of ${satName()}` : `${GROUP_TITLE[S.which]} ${spanText()}`),
             S.error ? null : nightCard(current ? src.window : null, current ? L.all : [], now),
             h("div", { class: "p-tools" },
               h("span", { class: "p-summary", id: "p-summary", role: "status" }, current ? summaryLine(L, src) : ""),
               h("span", { class: "p-seg", role: "group", "aria-label": "Show as" },
                 button("p-view-cards", "Cards", () => { S.view = "cards"; render(); }, { class: "p-seg-btn" + (S.view === "cards" ? " is-on" : ""), "aria-pressed": String(S.view === "cards") }),
                 button("p-view-table", "Table", () => { S.view = "table"; render(); }, { class: "p-seg-btn" + (S.view === "table" ? " is-on" : ""), "aria-pressed": String(S.view === "table") })),
               S.view === "table" && current && L.shown.length && !S.busy ? button("p-csv", "Download .csv", downloadCsv, { class: "p-btn is-small" }) : null),
             !S.sat && current && hasBrightness() ? orderChips() : null,
             !S.sat && current && S.busy && src.total ? progressBar(src) : null,
             next ? countdown(next, now) : null,
             hasBrightness() && current && L.shown.some((p) => p.visible) ? h("p", { class: "p-small p-rowkey", id: "p-starkey" }, "More stars: higher, longer and brighter. A faint satellite loses two or more. One of unknown brightness has three at most. Cloud isn’t counted.") : null,
             cards && L.clouded.length ? h("p", { class: "p-small p-rowkey", id: "p-cloud-last" }, some ? "Passes that cloud is likely to hide are listed last, whatever their stars." : "Cloud is likely to hide every one of these.") : null,
             led ? h("p", { class: "p-small p-rowkey", id: "p-moved" }, `${led.name}, ${dayLabel(when(led), now).replace(/^To/, "to")} at ${hm(when(led))}, would come first, but cloud is likely to hide it (${cloudOf(led)}%).`) : null,
             body,
             left > 0 ? button("p-more", `Show ${Math.min(PAGE, left)} more (${left.toLocaleString("en-GB")} not shown yet)`, () => { S.limit += PAGE; render(); }, { class: "p-btn is-wide p-more" }) : null,
             h("p", { class: "p-small", id: "p-age" },
               epoch ? `Orbit data from ${new Date(epoch).getDate()} ${MONTHS[new Date(epoch).getMonth()]}, ${hm(epoch)}. ` : "",
               "Passes more than 3 days ahead may shift by a few minutes.", zone ? ` Times are in your device's time zone (${zone}).` : ""),
             !S.sat && S.which === "best" ? button("p-pick-link", "Or pick a specific satellite →", () => openPicker("replace"), { class: "p-linkbtn is-big" }) : null,
             credits()),
           picked && S.view === "cards" ? chosen(picked, now) : null);
}

// The order of a list of many satellites' passes: the soonest first, or the best first (ordered())
function orderChips() {
  const seg = (id, text, on, order) => button(id, text, () => { S.order = order; S.open = null; S.limit = PAGE; render(); },
                                              { class: "p-seg-btn" + (on ? " is-on" : ""), "aria-pressed": String(on) });
  return h("div", { class: "p-tools p-order" },
           h("span", { class: "p-lbl", id: "p-order-lbl" }, "Order"),
           h("span", { class: "p-seg", role: "group", "aria-labelledby": "p-order-lbl" },
             seg("p-order-soon", "Soonest", S.order === "soon", "soon"),
             seg("p-order-best", S.meta && S.meta.magnitudes ? "Brightest" : "Best", S.order === "best", "best")));
}
// A long search's progress: the passes appear as they are found
function progressBar(g) {
  return h("div", { class: "p-progress", id: "p-progress" },
           h("progress", { max: String(g.total), value: String(g.done), "aria-label": "Satellites checked" }),
           h("span", { class: "p-small" }, `Checking ${g.total.toLocaleString("en-GB")} satellites: the list grows as passes are found.`));
}

function credits() {
  return h("p", { class: "p-credits", id: "p-credits" },
           "Orbit data: USSPACECOM via Space-Track.org. Space stations group: CelesTrak (Dr T.S. Kelso). ",
           S.meta && S.meta.magnitudes ? "Sizes for the brightness estimates: GCAT (J. McDowell, planet4589.org). " : "",
           "Public element sets must not be used for conjunction (collision) assessment. ",
           h("a", { href: "/faq", class: "p-link", id: "p-faq-link" }, "How passes are predicted"), " · ", h("a", { href: "/sources", class: "p-link", id: "p-sources-link" }, "Sources"));
}

// ---- the location screen -------------------------------------------------------------------------------------------

function tile(id, title, sub, icon, onclick, on, viewBox = "0 0 24 24") {
  return h("button", { type: "button", id, "data-k": id, class: "p-tile" + (on ? " is-on" : ""), "aria-pressed": String(!!on), onclick },
           s("svg", { viewBox, class: "p-tile-ico", "aria-hidden": "true" }, icon), h("b", null, title), h("span", null, sub));
}
const ICONS = {
  geo: () => [s("circle", { cx: 12, cy: 12, r: 3 }), s("circle", { cx: 12, cy: 12, r: 8 }), s("path", { d: "M12 1v4M12 19v4M1 12h4M19 12h4" })],
  map: () => [s("path", { d: "M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2z" }), s("path", { d: "M9 4v14M15 6v14" })],
  // a gridded globe: the equator, two parallels and one meridian (owner, 7 Dec 2026, option B); drawn on 32 units
  globe: () => [s("circle", { cx: 16, cy: 16, r: 12 }), s("path", { d: "M4 16h24M6.5 9.5h19M6.5 22.5h19" }),
                s("ellipse", { cx: 16, cy: 16, rx: 5.5, ry: 12 })],
};

function startPending() {
  const from = S.pending || S.place || (S.tz ? { lat: S.tz.lat, lon: S.tz.lon } : { lat: 0, lon: 0 });
  S.pending = { lat: from.lat, lon: from.lon };
}
function pendingLine(id) {
  const p = S.pending, name = placeName(p.lat, p.lon);
  return h("div", { class: "p-locline", id }, h("span", { class: "p-pin", "aria-hidden": "true" }),
           h("b", null, core.formatPlace(p.lat, p.lon, S.mode === "map" && S.zoom < 4 ? 1 : 2)), name ? h("span", null, ` · ${name}`) : null);
}

// "On the map": Cesium's Natural Earth II tiles (already self-hosted) as a flat picture; a tap drops the pin
function mapPanel() {
  const level = S.zoom >= 4 ? 2 : 1, cols = 2 ** (level + 1), rows = 2 ** level, tiles = [];
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    tiles.push(h("img", { src: `${S.cfg.earth}${level}/${c}/${rows - 1 - r}.jpg`, alt: "", draggable: "false", class: "p-map-tile" }));
  }
  const p = S.pending;
  const inner = h("div", { class: "p-map-inner", style: `grid-template-columns: repeat(${cols}, 1fr); transform: translate(${S.pan[0]}px, ${S.pan[1]}px) scale(${S.zoom});` },
                  tiles, S.cfg.ice ? h("img", { src: S.cfg.ice, alt: "", draggable: "false", class: "p-map-tile p-map-ice" }) : null, h("span", { class: "p-map-pin", style: `left: ${(p.lon + 180) / 3.6}%; top: ${(90 - p.lat) / 1.8}%; transform: translate(-50%, -100%) scale(${1 / S.zoom});` }));
  const box = h("div", { class: "p-map" + (S.zoom > 1 ? " is-zoomed" : ""), id: "p-map", "data-k": "p-map", tabindex: "0", role: "application",
                         "aria-label": "World map. Tap where you'll be watching from. With a keyboard, the arrow keys move the pin and plus and minus zoom." }, inner);
  const clampPan = () => {
    const w = box.clientWidth, hh = box.clientHeight;
    S.pan = [Math.min(0, Math.max(w - w * S.zoom, S.pan[0])), Math.min(0, Math.max(hh - hh * S.zoom, S.pan[1]))];
  };
  const place = (lat, lon) => { const c = core.cleanPlace(Math.max(-90, Math.min(90, lat)), lon); if (c) { S.pending = c; render(); } };
  let drag = null;
  box.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, pan: S.pan.slice(), moved: false }; });
  box.addEventListener("pointermove", (e) => {
    if (!drag || S.zoom === 1) return;
    if (Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) > 6) drag.moved = true;
    if (!drag.moved) return;
    try { box.setPointerCapture(e.pointerId); } catch (err) { /* a pointer that has already gone */ }
    S.pan = [drag.pan[0] + e.clientX - drag.x, drag.pan[1] + e.clientY - drag.y];
    clampPan();
    inner.style.transform = `translate(${S.pan[0]}px, ${S.pan[1]}px) scale(${S.zoom})`;
  });
  box.addEventListener("pointerup", (e) => {
    const d = drag; drag = null;
    if (!d || d.moved || Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) > 6) return;
    const r = box.getBoundingClientRect();
    place(90 - (e.clientY - r.top - S.pan[1]) / (r.height * S.zoom) * 180, (e.clientX - r.left - S.pan[0]) / (r.width * S.zoom) * 360 - 180);
  });
  box.addEventListener("pointercancel", () => { drag = null; });
  box.addEventListener("keydown", (e) => {
    const stepDeg = 8 / S.zoom, move = { ArrowUp: [stepDeg, 0], ArrowDown: [-stepDeg, 0], ArrowLeft: [0, -stepDeg], ArrowRight: [0, stepDeg] }[e.key];
    if (move) { e.preventDefault(); place(S.pending.lat + move[0], S.pending.lon + move[1]); }
    else if (e.key === "+" || e.key === "=") { e.preventDefault(); zoomTo(S.zoom * 2); }
    else if (e.key === "-") { e.preventDefault(); zoomTo(S.zoom / 2); }
  });
  // zoom keeps the pin in the middle of the picture
  function zoomTo(z) {
    const w = box.clientWidth, hh = box.clientHeight;
    S.zoom = Math.min(8, Math.max(1, z));
    S.pan = [w / 2 - (S.pending.lon + 180) / 360 * w * S.zoom, hh / 2 - (90 - S.pending.lat) / 180 * hh * S.zoom];
    clampPan();
    render();
  }
  return h("div", { class: "p-panel", id: "p-map-panel" },
           h("div", { class: "p-lbl" }, "Tap the map where you'll be"),
           box,
           pendingLine("p-map-readout"),
           h("div", { class: "p-row" },
             button("p-zoom-out", "− Zoom", () => zoomTo(S.zoom / 2), { class: "p-btn is-ghost", disabled: S.zoom <= 1, "aria-label": "Zoom out" }),
             button("p-zoom-in", "+ Zoom", () => zoomTo(S.zoom * 2), { class: "p-btn is-ghost", disabled: S.zoom >= 8, "aria-label": "Zoom in" }),
             button("p-map-use", "Show passes", () => setPlace(S.pending.lat, S.pending.lon), { class: "p-btn is-primary is-wide" })));
}

// "Coordinates" (owner, 7 Dec 2026: was "Exactly"): two dials. Scroll, drag or tap the arrows; the step chips set how far each move goes
function dialsPanel() {
  const digits = S.step >= 1 ? 0 : S.step >= 0.1 ? 1 : 2;
  const show = (k, v) => `${Math.abs(v).toFixed(digits)}° ${k === "lat" ? (v >= 0 ? "N" : "S") : (v >= 0 ? "E" : "W")}`;
  const limit = (k, v) => (k === "lon" ? core.wrap180(v) : Math.min(90, Math.max(-90, v)));
  // A turn of a dial changes the numbers in place: the page is not redrawn, so a drag keeps hold of its wheel
  const parts = {}, readout = h("div", { id: "p-dials-readout-box" }, pendingLine("p-dials-readout"));
  const refresh = () => {
    for (const k of Object.keys(parts)) {
      const v = S.pending[k], q = parts[k];
      q.up.textContent = show(k, limit(k, v + S.step)); q.down.textContent = show(k, limit(k, v - S.step));
      if (q.value.tagName === "BUTTON") { q.value.textContent = show(k, v); q.value.setAttribute("aria-label", `${q.label} ${show(k, v)}. Tap to type a value.`); }
    }
    readout.replaceChildren(pendingLine("p-dials-readout"));
  };
  const bump = (k, d) => { S.pending[k] = core.round2(limit(k, Math.round((S.pending[k] + d * S.step) / S.step) * S.step)); refresh(); };
  const wheel = (k, label, sub) => {
    const v = S.pending[k];
    const value = S.typing === k
      ? h("input", { class: "p-wheel-input", id: `p-type-${k}`, "data-k": `p-type-${k}`, type: "text", inputmode: "decimal", value: String(v),
                     "aria-label": `${label} in degrees, ${k === "lat" ? "north positive" : "east positive"}`,
                     onkeydown: (e) => { if (e.key === "Enter") e.target.blur(); if (e.key === "Escape") { S.typing = null; render(); } },
                     onblur: (e) => { const n = Number(String(e.target.value).replace(",", ".")); S.typing = null; if (Number.isFinite(n)) S.pending[k] = core.round2(limit(k, n)); render(); } })
      : button(`p-val-${k}`, show(k, v), () => { S.typing = k; render(); const i = document.getElementById(`p-type-${k}`); if (i) { i.focus(); i.select(); } },
               { class: "p-wheel-val", title: "Tap to type a value", "aria-label": `${label} ${show(k, v)}. Tap to type a value.` });
    const up = h("div", { class: "p-wheel-ghost", "aria-hidden": "true" }, show(k, limit(k, v + S.step)));
    const down = h("div", { class: "p-wheel-ghost", "aria-hidden": "true" }, show(k, limit(k, v - S.step)));
    parts[k] = { up, down, value, label };
    const w = h("div", { class: "p-wheel", id: `p-wheel-${k}` },
                up, value, down,
                h("div", { class: "p-wheel-arrows" },
                  button(`p-up-${k}`, "▲", () => bump(k, 1), { class: "p-wheel-arrow", "aria-label": `${label}: ${k === "lat" ? "north" : "east"} by ${S.step}°` }),
                  button(`p-down-${k}`, "▼", () => bump(k, -1), { class: "p-wheel-arrow", "aria-label": `${label}: ${k === "lat" ? "south" : "west"} by ${S.step}°` })));
    w.addEventListener("wheel", (e) => { e.preventDefault(); bump(k, e.deltaY < 0 ? 1 : -1); }, { passive: false });
    let y0 = null;
    w.addEventListener("pointerdown", (e) => { if (e.target.closest("button, input")) return; y0 = e.clientY; try { w.setPointerCapture(e.pointerId); } catch (err) { /* gone */ } });
    w.addEventListener("pointermove", (e) => { if (y0 === null) return; const dy = y0 - e.clientY; if (Math.abs(dy) >= 18) { y0 = e.clientY; bump(k, dy > 0 ? 1 : -1); } });
    w.addEventListener("pointerup", () => { y0 = null; });
    w.addEventListener("pointercancel", () => { y0 = null; });
    return h("div", null, h("div", { class: "p-lbl" }, label), h("div", { class: "p-small p-wheel-sub", id: `p-wheel-sub-${k}` }, sub), w);
  };
  return h("div", { class: "p-panel", id: "p-dials-panel" },
           h("p", { class: "p-small", id: "p-dials-what" }, "Map coordinates: how far north or south of the equator, and how far east or west of Greenwich."),
           h("div", { class: "p-lbl", id: "p-step-lbl" }, "Step size"),
           h("div", { class: "p-chips", role: "group", "aria-labelledby": "p-step-lbl" },
             [10, 1, 0.1, 0.01].map((v) => chip(`p-step-${String(v).replace(".", "_")}`, `${v}°`, S.step === v, () => { S.step = v; render(); }))),
           h("div", { class: "p-small", id: "p-step-note" }, STEP_NOTES[S.step]),
           h("div", { class: "p-dials" }, wheel("lat", "Latitude", "North – south"), wheel("lon", "Longitude", "East – west")),
           readout,
           button("p-dials-use", "Show passes", () => setPlace(S.pending.lat, S.pending.lon), { class: "p-btn is-primary is-wide" }),
           h("div", { class: "p-small" }, "Scroll, drag or tap the arrows. Tap a value to type it; typing is never required."));
}

function teaserList() {
  const rows = (S.teaser && S.teaser.length ? S.teaser : [null, null]).map((p) => h("div", { class: "p-tease" },
    h("div", { class: "p-tease-row" },
      h("span", { class: "p-when" }, h("span", { class: "p-time" }, p ? hm(core.moments(p).first.t) : "00:00")),
      h("span", { class: "p-what" }, h("span", { class: "p-what-1 is-name" }, p ? p.name : "Space station"),
        h("span", { class: "p-what-2" }, p ? `${core.dir16(core.moments(p).first.az)} → ${core.dir16(core.moments(p).last.az)}` : "W → E")))));
  return h("div", { class: "p-teaser", id: "p-teaser" }, h("div", { class: "p-teaser-rows", "aria-hidden": "true" }, rows),
           h("span", { class: "p-teaser-lbl" }, "Set a place to see these"));
}

// On a laptop the location screen has two columns (owner, 8 Dec 2026: "On laptop, the select location is very
// narrow" -> "A for location screen layout"): the guess, the three ways, Remember and the privacy line on the left;
// the chosen way's panel (the map by default, about twice as big) and the faded preview on the right. Phones keep one
// column.
const wideScreen = () => window.matchMedia("(min-width: 1024px)").matches;
function placeScreen() {
  const cities = S.places && S.tz ? S.places.filter((c) => c.country === S.tz.country).sort((a, b) => b.population - a.population).slice(0, 6) : [];
  const wide = wideScreen();
  const setMode = (mode) => { S.mode = S.mode === mode && !wide ? null : mode; S.geo = null; if (S.mode) startPending(); S.zoom = 1; S.pan = [0, 0]; S.typing = null; render(); };
  if (wide && !S.mode) { S.mode = "map"; S.pendingAuto = !S.pending && !S.place && !S.tz; startPending(); }   // the map by default
  const geoPanel = () => h("div", { class: "p-panel", id: "p-geo-panel" },
    h("div", { class: "p-lbl" }, "My location"),
    h("p", { class: "p-small" }, "Your browser asks once before it shares your location. SatTrack rounds it to about 1 km and keeps it in this browser."),
    S.geo ? h("p", { class: "p-geo", id: "p-geo", role: "status" }, S.geo) : null);
  const panel = S.mode === "map" ? mapPanel() : S.mode === "dials" ? dialsPanel() : S.mode === "geo" && wide ? geoPanel() : null;
  const head = [
           S.place ? button("p-place-back", "← Back to the passes", () => { S.screen = "main"; S.mode = null; render(); }, { class: "p-linkbtn" }) : null,
           S.sat ? h("div", { class: "p-satpick" }, h("span", { class: "p-sat-dot", "aria-hidden": "true" }), h("b", null, satName()),
                     button("p-sat-change", "Change", () => { S.screen = "picker"; render(); }, { class: "p-chip" })) : null,
           h("h1", { class: "p-title", id: "p-title" }, S.sat ? "Where will you be watching from?" : "What can you see tonight?"),
           !S.sat ? h("p", { class: "p-lede" }, "Set where you'll be watching from, and we'll list what's worth looking up for.") : null];
  const tz = S.tz ? h("section", { class: "p-tz", id: "p-tz" },
                    h("div", { class: "p-lbl" }, "Rough guess from your time zone"),
                    h("div", { class: "p-tz-row" }, h("b", { id: "p-tz-place" }, S.tz.place),
                      button("p-tz-use", "Use", () => setPlace(S.tz.lat, S.tz.lon, placeName(S.tz.lat, S.tz.lon, S.tz.place)), { class: "p-btn is-primary", "aria-label": `Use ${S.tz.place}` }))) : null;
  const ways = [h("div", { class: "p-lbl" }, S.tz ? "Or choose how to set it" : "Choose how to set it"),
           h("div", { class: "p-tiles" },
             tile("p-tile-geo", "My location", "One tap", ICONS.geo(), () => { if (wide) { S.mode = "geo"; } useMyLocation(); }, wide && S.mode === "geo"),
             tile("p-tile-map", "On the map", "Tap a spot", ICONS.map(), () => setMode("map"), S.mode === "map"),
             tile("p-tile-dials", "Coordinates", "Scroll to set", ICONS.globe(), () => setMode("dials"), S.mode === "dials", "0 0 32 32"))];
  const lists = [
           cities.length ? [h("div", { class: "p-lbl", id: "p-city-lbl" }, "Big cities"),
                            h("div", { class: "p-chips", id: "p-cities", role: "group", "aria-labelledby": "p-city-lbl" },
                              cities.map((c, i) => chip(`p-city-${i}`, c.name, false, () => setPlace(c.latitude, c.longitude, c.name))))] : null,
           S.recent.length ? [h("div", { class: "p-lbl", id: "p-recent-lbl" }, S.remember ? "Saved and recent" : "Recent"),
                              h("div", { class: "p-chips", id: "p-recent", role: "group", "aria-labelledby": "p-recent-lbl" },
                                S.recent.map((r, i) => chip(`p-recent-${i}`, placeLabel(r), false, () => setPlace(r.lat, r.lon, r.name))))] : null,
           rememberBox(),
           h("p", { class: "p-small", id: "p-privacy" }, "Your place stays in this browser, rounded to about 1 km. It is never sent to SatTrack, and it is saved on this device only if you tick Remember.",
             S.cloud.on ? " The cloud forecast is on, so your browser also sends it, to about 10 km, to Open-Meteo." : null)];
  const pick = !S.sat ? button("p-pick-link", "Or pick a specific satellite →", () => { S.screen = "picker"; render(); }, { class: "p-linkbtn is-big" }) : null;
  const teaser = !S.sat && !S.place ? teaserList() : null;
  if (wide) {
    return h("div", { class: "p-place p-place-two", id: "p-place" }, head,
             h("div", { class: "p-place-cols" },
               h("div", { class: "p-place-left" }, tz, ways, lists, pick),
               h("div", { class: "p-place-right" }, panel, teaser)));
  }
  return h("div", { class: "p-place", id: "p-place" }, head, tz, ways,
           S.geo ? h("p", { class: "p-geo", id: "p-geo", role: "status" }, S.geo) : null,
           panel, lists, teaser, pick);
}
// The tracker's browsable satellite list (assets/07_search.js, D-052): space stations first, then the newest launches;
// scroll it or type to narrow it. It tells this page which satellite was picked with a "sattrack-pick" event.
function pickerScreen() {
  return h("div", { class: "p-place p-picker", id: "p-picker" },
           button("p-picker-back", "← Back", () => { S.screen = S.place ? "main" : "place"; render(); }, { class: "p-linkbtn" }),
           h("h1", { class: "p-title", id: "p-title" }, S.pickMode === "add" ? "Add a satellite" : "Which satellite?"),
           S.pickMode === "add" && (S.sat || S.chosen.length)
             ? h("p", { class: "p-small", id: "p-picker-with" }, `With ${(S.sat ? [S.sat] : S.chosen).map(nameOf).join(", ")}.`) : null,
           h("p", { class: "p-lede" }, "Scroll to browse, or type a name or SATCAT number. Space stations come first, then the newest launches."),
           h("label", { class: "p-lbl", for: "sat-search-input" }, "Search satellite"),
           h("div", { id: "sat-search", class: "st-search", "data-src": S.cfg.search, "data-pick": "event", "data-open": "1" }));
}

// ---- the Filter screen: every filter the tracker has (D-085) -------------------------------------------------------
//
// Owner, 7 Dec 2026: the Passes filter "must offer EVERY filter the tracker has, with the same labels, options and
// matching rules". The choices, labels, options and defaults come from the server (app/core/viewer.py
// passes_filters: the tracker panel's own definitions); specFor() builds the same filter spec as the tracker
// (helper__app_data.sidebar_filter_spec, checked against it by tests/e2e/test_passes_many.py), and the worker applies
// it with the browser's filter-spec implementation the tracker's worker uses (static/viewer/filter_spec.js).

const MORE = ["constellation", "system", "owner", "launchvehicle", "purpose"];
const trackerDefaults = () => ({ ...JSON.parse(JSON.stringify(S.cfg.filters.defaults)), junk: false, statusBefore: null, stations: false });
// The Filter screen's starting point (owner, 7 Dec 2026: "i liked the space station option; i assume defaults for
// someone looking for satellites are slightly different to the generic tracker"): the space stations group, with
// every tracker filter wide open
const withJunk = (c) => ({ ...c, junk: S.cfg.filters.junk.every((j) => c.types.includes(j)) });
const stationsPick = () => withJunk({ ...JSON.parse(JSON.stringify(S.cfg.filters.wide)), statusBefore: null, stations: true });
// The quick picks above the full filters, from the data only: the space stations group, and the largest
// constellations and satellite systems (the worker's quickPicks()), each as the tracker would open on it
function quickPicks() {
  const Q = S.meta && S.meta.quick, out = [];
  if (!Q) return out;
  if (Q.stations) out.push(["stations", "Space stations", stationsPick(), Q.stations]);
  for (const [n, k] of Q.constellations) out.push([`c-${slug(n)}`, n, { ...trackerDefaults(), constellation: [n] }, k]);
  for (const [n, k] of Q.systems) out.push([`s-${slug(n)}`, n, { ...trackerDefaults(), system: [n], systemprimary: true }, k]);
  return out;
}
// Fixed columns, never a stretched last button (owner, 7 Dec 2026: "galileo is stretched across the bottom"): three
// on a phone; on a wider screen a count that divides the number of buttons where one does, else three
function quickGrid(buttons) {
  const n = buttons.length, wide = [4, 3, 5].find((k) => n % k === 0) || 3;
  return h("div", { class: "p-quick", role: "group", "aria-label": "Quick picks", style: `--p-quick-cols: ${wide}` }, buttons);
}
const sameFilter = (a, b) => JSON.stringify({ ...a, junk: 0, statusBefore: 0 }) === JSON.stringify({ ...b, junk: 0, statusBefore: 0 });

// A filter in the address, with the tracker's own link parameters (app/layouts/layout_sat_visualisations.py
// preset_from: constellation, system, owner, launchvehicle, purpose, orbit, status, types=all), and the Passes extras
// the tracker ignores: stations=1, from/to (launch years), systemprimary=1 and single object types
function filterQuery(c) {
  const F = S.cfg.filters, q = [];
  const add = (k, v) => q.push(`&${k}=${encodeURIComponent(v)}`);
  if (c.stations) add("stations", "1");
  for (const k of MORE) for (const v of c[k]) add(k, v);
  if (c.orbit.length !== F.orbits.length) for (const v of c.orbit) add("orbit", v);
  add("status", c.status);
  if (c.types.length === F.types.length) add("types", "all"); else for (const v of c.types) add("types", v);
  if (Number(c.year[0]) !== F.years[0]) add("from", c.year[0]);
  if (Number(c.year[1]) !== F.years[1]) add("to", c.year[1]);
  if (c.systemprimary) add("systemprimary", "1");
  return q.join("");
}
// ... and read back, as the tracker reads its links: only known parameters, only values the panel offers
function filterFromQuery(q) {
  const F = S.cfg.filters, c = q.get("stations") === "1" ? stationsPick() : trackerDefaults();
  for (const k of MORE) { const v = q.getAll(k).filter((x) => (F.options[k] || []).includes(x)); if (v.length) c[k] = [...new Set(v)]; }
  const asked = q.getAll("orbit").map((v) => (v === "HEO" ? "VHEO" : v));   // links from before D-067 may say HEO
  const orbits = F.orbits.map((o) => o[0]).filter((o) => asked.includes(o));
  if (orbits.length) c.orbit = orbits;
  if (F.status.some((s) => s[0] === q.get("status"))) c.status = q.get("status");
  const types = q.getAll("types");
  if (types.includes("all")) c.types = F.types.map((t) => t[0]);
  else if (types.length) { const v = F.types.map((t) => t[0]).filter((t) => types.includes(t)); if (v.length) c.types = v; }
  const year = (k) => { const y = Number(q.get(k)); return Number.isInteger(y) && y >= F.years[0] && y <= F.years[1] ? y : null; };
  if (year("from") !== null) c.year[0] = year("from");
  if (year("to") !== null) c.year[1] = year("to");
  if (c.year[0] > c.year[1]) c.year.reverse();
  if (q.get("systemprimary") === "1") c.systemprimary = true;
  return withJunk(c);
}
// The choice a link carries: ?sat=<one or more SATCAT numbers>, ?which=all|filter|chosen; anything else is ignored
function fromAddress(q) {
  S.sat = null; S.which = "best"; S.chosen = []; S.pickOnStart = false;
  if (q.get("show") === "all") S.filter = "all";   // from a radio page: a pass is worth having in daylight too (D-128)
  if (!S.filterSpec) S.filterSpec = stationsPick();
  const sat = q.get("sat");
  const ids = sat ? sat.split(",") : [];
  if (ids.length && ids.length <= MAX_LINK_IDS && ids.every((v) => SATCAT.test(v))) {
    const uniq = [...new Set(ids.map(Number))];
    if (uniq.length === 1) { S.sat = uniq[0]; S.which = "chosen"; S.chosen = uniq; }
    else { S.which = "chosen"; S.chosen = uniq; }
    return;
  }
  const which = q.get("which");
  if (which === "all") S.which = "all";
  else if (which === "filter") { S.which = "filter"; S.filterSpec = filterFromQuery(q); }
  else if (which === "chosen") S.pickOnStart = true;   // more satellites than a link holds: choose them again
}

// The filter spec for the panel's values, as the tracker builds it; null when they can select nothing
function specFor(c) {
  const F = S.cfg.filters, statuses = (F.status.find((x) => x[0] === c.status) || [])[1];
  if (!statuses || !c.orbit.length || !c.types.length) return null;
  const withNull = (values) => values.map((v) => (v === F.unknown ? null : v));
  const clauses = [
    { field: "object_type", op: "in", value: F.types.map((t) => t[0]).filter((t) => c.types.includes(t)) },
    { field: "operational_status", op: "in", value: [...statuses, ...(statuses.includes("Inactive") ? [null] : [])] },
    { field: "orbit_class", op: "in", value: [...c.orbit] },
    { field: "launch_year", op: "between", value: { min: Number(c.year[0]), max: Number(c.year[1]) } }];
  if (c.owner.length) clauses.push({ field: "owner_country", op: "in", value: withNull(c.owner) });
  if (c.launchvehicle.length) clauses.push({ field: "launch_vehicle_brand", op: "in", value: withNull(c.launchvehicle) });
  if (c.purpose.length) clauses.push({ field: "mission_category_labels", op: "contains_any", value: withNull(c.purpose) });
  if (c.constellation.length) clauses.push({ field: "satellite_constellation_name", op: "in", value: [...c.constellation] });
  if (c.system.length) {
    clauses.push(c.systemprimary ? { field: "primary_satellite_system_name", op: "in", value: [...c.system] }
                                 : { field: "satellite_system_names", op: "contains_any", value: [...c.system] });
  }
  return { version: 1, clauses };
}

function openFilter() {
  S.draft = JSON.parse(JSON.stringify(S.filterSpec)); S.draftCount = null; S.screen = "filter";
  countDraft();
  render();
}
function countDraft() {
  S.draftCount = null;
  const spec = specFor(S.draft);
  if (!spec) { S.draftCount = 0; return; }
  if (S.ready && S.place) S.worker.postMessage({ type: "select", id: "count", sel: { which: "filter", spec, stations: !!S.draft.stations }, lat: S.place.lat, minAngle: S.minAngle, countOnly: true });
}
const slug = (v) => String(v).replace(/[^A-Za-z0-9]+/g, "_");
// What a filter keeps, in words: "Payloads · Active · LEO"
function filterSummary(c) {
  const F = S.cfg.filters;
  if (!F) return "";
  const types = F.types.filter((t) => c.types.includes(t[0])).map((t) => t[1]).join(" and ") || "No object type";
  const parts = c.stations ? ["Space stations", ...(c.types.length === F.types.length ? [] : [types])] : [types];
  if (c.status !== "All") parts.push(c.status);
  if (c.orbit.length !== F.orbits.length) parts.push(c.orbit.join(" or ") || "no orbit");
  if (Number(c.year[0]) !== F.years[0] || Number(c.year[1]) !== F.years[1]) parts.push(`launched ${c.year[0]}–${c.year[1]}`);
  for (const k of MORE) if (c[k].length) parts.push(c[k].join(" or "));
  return parts.join(" · ");
}
function filterScreen() {
  const F = S.cfg.filters, c = S.draft;
  const changed = () => { countDraft(); render(); };
  const toggleType = (t) => {
    c.types = c.types.includes(t) ? c.types.filter((x) => x !== t) : F.types.map((x) => x[0]).filter((x) => x === t || c.types.includes(x));
    c.junk = F.junk.every((j) => c.types.includes(j));   // ticking both junk types by hand turns the switch on (the tracker's rule)
    if (!c.junk) c.statusBefore = null;
    changed();
  };
  const junk = (on) => {   // Space junk mode, as the tracker: on adds rocket bodies and debris and shows every status
    c.junk = on;
    if (on) { c.types = F.types.map((t) => t[0]).filter((t) => c.types.includes(t) || F.junk.includes(t)); c.statusBefore = c.status; c.status = "All"; }
    else { c.types = c.types.filter((t) => !F.junk.includes(t)); c.status = c.statusBefore !== null ? c.statusBefore : c.status; c.statusBefore = null; }
    changed();
  };
  const toggles = (id, label, items, on, flip) => h("div", { class: "p-seg p-seg-fill", role: "group", "aria-label": label, id, style: `grid-template-columns: repeat(${items.length}, 1fr)` },
    items.map(([v, text]) => button(`${id}-${slug(v)}`, text, () => flip(v), { class: "p-seg-btn" + (on(v) ? " is-on" : ""), "aria-pressed": String(on(v)) })));
  const years = Array.from({ length: F.years[1] - F.years[0] + 1 }, (_, i) => F.years[1] - i);
  const year = (k, title) => h("label", { class: "p-field", for: `p-f-${k}` }, h("span", { class: "p-lbl" }, title),
    h("select", { id: `p-f-${k}`, "data-k": `p-f-${k}`, class: "p-select",
                  onchange: (e) => { c.year[k === "yearFrom" ? 0 : 1] = Number(e.target.value); if (c.year[0] > c.year[1]) c.year.reverse(); changed(); } },
      years.map((y) => h("option", { value: String(y), selected: Number(c.year[k === "yearFrom" ? 0 : 1]) === y }, String(y)))));
  // a "More filters" row: what is picked, each with a ✕, and a drop-down to add another
  const more = (k) => {
    const left = (F.options[k] || []).filter((v) => !c[k].includes(v));
    return h("div", { class: "p-more-row" },
             h("label", { class: "p-lbl", for: `p-f-${k}` }, F.rows[k]),
             c[k].length ? h("div", { class: "p-chips" }, c[k].map((v) => button(`p-f-x-${k}-${slug(v)}`, [v, h("span", { "aria-hidden": "true" }, " ✕")],
               () => { c[k] = c[k].filter((x) => x !== v); changed(); }, { class: "p-chip", "aria-label": `Remove ${v}` }))) : null,
             left.length ? h("select", { id: `p-f-${k}`, "data-k": `p-f-${k}`, class: "p-select", onchange: (e) => { if (e.target.value) { c[k] = [...c[k], e.target.value]; changed(); } } },
               h("option", { value: "" }, c[k].length ? "Add another…" : "Any"), left.map((v) => h("option", { value: v }, v))) : null,
             k === "system" && (F.options.system || []).length
               ? h("label", { class: "p-remember" }, h("input", { type: "checkbox", id: "p-f-systemprimary", "data-k": "p-f-systemprimary", checked: !!c.systemprimary,
                                                                   onchange: (e) => { c.systemprimary = e.target.checked; changed(); } }), " Only satellites built for the system")
               : null);
  };
  const n = S.draftCount;
  return h("div", { class: "p-place p-filter", id: "p-filter" },
           button("p-filter-back", "← Back", () => { S.screen = "main"; render(); }, { class: "p-linkbtn" }),
           h("h1", { class: "p-title", id: "p-title" }, "Filter satellites"),
           h("p", { class: "p-lede" }, "Start from a group, or use the tracker's filters below."),
           quickGrid(quickPicks().map(([id, text, pick, objects]) => button(`p-f-quick-${id}`,
               [h("span", { class: "p-quick-name" }, text), h("span", { class: "p-quick-n" }, `${objects.toLocaleString("en-GB")} object${objects === 1 ? "" : "s"}`)],
               () => { S.draft = JSON.parse(JSON.stringify(pick)); changed(); },
               { class: "p-quick-btn" + (sameFilter(c, pick) ? " is-on" : ""), "aria-pressed": String(sameFilter(c, pick)) }))),
           c.stations ? h("label", { class: "p-remember" }, h("input", { type: "checkbox", id: "p-f-stations", "data-k": "p-f-stations", checked: true,
                                                                 onchange: (e) => { c.stations = e.target.checked; changed(); } }), " Only the space stations group") : null,
           h("div", { class: "p-lbl" }, "Object type"),
           toggles("p-f-types", "Object type", F.types, (t) => c.types.includes(t), toggleType),
           h("label", { class: "p-remember" }, h("input", { type: "checkbox", id: "p-f-junk", "data-k": "p-f-junk", checked: !!c.junk, onchange: (e) => junk(e.target.checked) }), " Space junk mode"),
           h("div", { class: "p-lbl" }, "Status"),
           toggles("p-f-status", "Status", F.status.map(([k]) => [k, k]), (v) => c.status === v, (v) => { c.status = v; c.statusBefore = null; changed(); }),
           h("div", { class: "p-lbl" }, "Orbit"),
           toggles("p-f-orbit", "Orbit", F.orbits.map(([k]) => [k, k]), (v) => c.orbit.includes(v),
                   (v) => { c.orbit = c.orbit.includes(v) ? c.orbit.filter((x) => x !== v) : F.orbits.map((o) => o[0]).filter((o) => o === v || c.orbit.includes(o)); changed(); }),
           h("p", { class: "p-small" }, F.orbits.map(([k, name]) => `${k}: ${name}`).join(" · ")),
           h("div", { class: "p-lbl p-more-head" }, "More filters"),
           MORE.map(more),
           h("div", { class: "p-fields" }, year("yearFrom", `${F.rows.year}: from`), year("yearTo", "to")),
           h("p", { class: "p-filter-count", id: "p-filter-count", role: "status" },
             n === null ? "Counting…" : `${n.toLocaleString("en-GB")} satellite${n === 1 ? "" : "s"} match`
               + (n > BIG_SELECTION ? ": only their visible passes, tonight or in the next 3 days, can be searched for this many." : ".")),
           h("div", { class: "p-row" },
             button("p-filter-clear", "Reset", () => { S.draft = stationsPick(); changed(); }, { class: "p-btn is-ghost", title: "Back to the space stations" }),
             button("p-filter-use", "Show passes", () => { S.filterSpec = S.draft; setWhich("filter"); },
                    { class: "p-btn is-primary is-wide", disabled: n === 0 })),
           h("p", { class: "p-small" }, "Constellation and satellite system groups: CelesTrak (Dr T.S. Kelso). Other fields: USSPACECOM via Space-Track.org and GCAT (J. McDowell, planet4589.org)."));
}

// ---- render --------------------------------------------------------------------------------------------------------

function render() {
  const el = S.el;
  if (!el || !el.isConnected || !core) return;
  const focus = document.activeElement && el.contains(document.activeElement) ? document.activeElement.getAttribute("data-k") : null;
  const shown = S.screen === "picker" ? "picker" : (S.screen === "place" || !S.place) ? "place" : S.screen;   // "filter" too
  const scroll = shown === S.shown ? window.scrollY : 0;   // a new screen starts at its top
  if (S.shown && shown !== S.shown) stepHistory(shown);
  S.shown = shown;
  const now = Date.now();
  let screen;
  if (S.screen === "picker") {
    if (el.querySelector("#p-picker")) return;   // the search list holds its own state: leave it alone while open
    screen = pickerScreen();
  } else if (S.screen === "filter" && S.place) {
    screen = filterScreen();
  } else if (S.place && screens[S.screen]) {
    if (el.querySelector(`[data-screen="${S.screen}"]`)) return;   // such a screen redraws itself (Look now, 10 times a second)
    screen = screens[S.screen](now);
  } else screen = (S.screen === "place" || !S.place) ? placeScreen() : mainScreen(now);
  const was = el.querySelector("#p-detail-body"), at = was ? [was.dataset.of, was.scrollTop] : null;
  el.replaceChildren(h("div", { class: "p-wrap" }, screen));
  const body = el.querySelector("#p-detail-body");
  if (body && at && body.dataset.of === at[0]) body.scrollTop = at[1];   // the same pass drawn again stays where it was; another starts at its top
  moreBelow();
  if (focus) { const again = el.querySelector(`[data-k="${CSS.escape(focus)}"]`); if (again) again.focus({ preventScroll: true }); }
  if (window.scrollY !== scroll) window.scrollTo({ top: scroll, behavior: "instant" });   // the same place, at once
}
const screens = {};   // further screens by name: static/passes/look.js adds "look"
const closers = {};   // how to leave such a screen (look.js: stop the sensors and the clock)

// The phone's Back button steps out of a screen opened on this page (Look now, Replay, the satellite picker, changing
// the place) back to the passes, instead of leaving the page. Each such screen adds one history entry at the same
// address, so nothing new goes into the URL (the place never does). Leaving it with the page's own button takes the
// entry away again, so the next Back leaves the page as usual.
const inSub = () => { try { return !!(window.history.state && window.history.state.passesScreen); } catch (e) { return false; } };
function stepHistory(shown) {
  const sub = shown !== "main" && !(shown === "place" && !S.place);
  try {
    if (sub) {
      if (inSub()) window.history.replaceState({ passesScreen: shown }, "");
      else window.history.pushState({ passesScreen: shown }, "");
    } else if (inSub() && !S.popping) window.history.back();
  } catch (e) { /* no history: the page's own buttons still work */ }
}
function onPop() {
  if (!S.el || !S.el.isConnected) return;
  if (S.pendingUrl) { try { window.history.replaceState(null, "", S.pendingUrl); } catch (e) { /* stays */ } S.pendingUrl = null; }
  if (inSub() || S.shown === "main" || (S.shown === "place" && !S.place)) return;
  S.popping = true;
  try {
    if (closers[S.screen]) closers[S.screen]();
    else { S.screen = S.place ? "main" : "place"; S.mode = null; render(); }
  } finally { S.popping = false; }
}

function tick() {
  if (!S.el || !S.el.isConnected) { stop(); return; }
  const big = document.getElementById("p-count-big"), now = Date.now();
  if (big) {
    const start = Number(big.dataset.start), end = Number(big.dataset.end);
    if (now > end) { compute(); return; }   // the pass is over: work out the next one
    big.textContent = now >= start ? "Happening now" : until(start - now);
  }
  const src = S.sat ? S.result : S.tonight;
  if (S.place && S.screen === "main" && src && !S.busy && !src.visibleOnly && now - src.nowMs > 600000) compute();   // keep the list fresh
}
function stop() {
  if (S.timer) { clearInterval(S.timer); S.timer = null; }
  if (S.worker) { S.worker.terminate(); S.worker = null; S.ready = false; }
  if (S.cloud.w) { S.cloud.w.terminate(); S.cloud.w = null; S.cloud.key = null; }
  for (const slot of S.pool) if (slot.w) slot.w.terminate();
  S.pool = []; S.queue = [];
}

export async function mount(el, cfg) {
  stop();
  S.el = el; S.cfg = cfg; S.shown = null; S.pendingUrl = null;
  if (!S.popListening) {
    S.popListening = true; window.addEventListener("popstate", onPop); window.addEventListener("resize", moreBelow);
    // the location screen changes between one and two columns as the window crosses a laptop's width
    try { window.matchMedia("(min-width: 1024px)").addEventListener("change", () => { if (S.screen === "place" || !S.place) { S.mode = null; render(); } }); } catch (e) { /* old browsers: on the next redraw */ }
  }
  core = core || await import(cfg.core);
  fromAddress(new URLSearchParams(window.location.search));
  S.span = S.sat ? "5" : "tonight";   // a satellite from the tracker: its next 5 days; the suggestions: tonight
  S.order = orderFor(S.which); S.limit = PAGE;
  try { window.history.replaceState(null, "", addressFor()); } catch (e) { /* the address stays */ }   // the link as read
  S.result = null; S.tonight = null; S.open = null; S.screen = "main"; S.mode = null; S.error = null;
  if (!S.place) loadSaved();
  if (S.pickOnStart && S.place) { S.screen = "picker"; S.pickMode = "replace"; }   // ?which=chosen: choose again
  el.addEventListener("sattrack-pick", (e) => { if (e.detail && SATCAT.test(String(e.detail.satcat_id))) picked(e.detail.satcat_id); });
  startWorker();
  if (!S.place) { S.screen = "place"; loadReference(); }
  S.timer = setInterval(tick, 1000);
  render();
  if (cfg.look && !S.look) {   // Look now (D-083): its button appears on the passes only once it can work
    S.look = import(cfg.look).then((mod) => mod.install(internals, cfg)).catch(() => { S.look = null; });
  }
}

export const internals = { S, render, compute, setPlace, setSat, setChosen, screens, closers, passActions, h, s, button, hm, hms, until, lasts, dayLabel, specFor,
                           onWorker: (heard) => workerListeners.push(heard), get core() { return core; } };
