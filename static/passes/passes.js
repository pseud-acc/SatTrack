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
  names: {},       // SATCAT number -> name, from the worker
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
    S.recent = (Array.isArray(doc.recent) ? doc.recent : []).map(tidy).filter(Boolean).slice(0, 5);
  } catch (e) { /* no storage, or not ours: start without a place */ }
}
function save() {
  try {
    if (S.remember && S.place) window.localStorage.setItem(STORE_KEY, JSON.stringify({ v: 1, place: S.place, recent: S.recent }));
    else window.localStorage.removeItem(STORE_KEY);
  } catch (e) { /* storage is off: the place lasts for this visit */ }
}
function placeName(lat, lon, fallback) {
  const near = S.places ? core.nearestPlace(S.places, lat, lon) : null;
  return near ? `near ${near.name}` : (fallback || null);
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
    get(S.cfg.zones).then((doc) => { S.zones = doc.zones || {}; guessFromTimeZone(); render(); teaser(); })
      .catch(() => { S.zones = null; });
  }
  if (S.cfg.places && S.places === null) {
    S.places = false;
    get(S.cfg.places).then((doc) => { S.places = Array.isArray(doc.places) ? doc.places : []; render(); })
      .catch(() => { S.places = null; });
  }
}
function guessFromTimeZone() {
  let zone = null;
  try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone; } catch (e) { zone = null; }
  const hit = zone && S.zones ? S.zones[zone] : null;
  S.tz = hit ? { zone, place: hit.place, country: hit.country, lat: hit.latitude, lon: hit.longitude } : null;
}

function useMyLocation() {
  if (!window.isSecureContext || !navigator.geolocation) {
    S.geo = "Your browser only shares a location with secure (https) pages. Use the map or the dials instead.";
    S.mode = null; render(); return;
  }
  S.geo = "Asking your browser for your location…"; S.mode = null; render();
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
    if (msg.type === "ready") { S.ready = true; S.meta = msg; askName(); compute(); teaser(); render(); }
    else if (msg.type === "sat") { S.names[msg.satcatId] = msg.sat ? msg.sat.name : null; render(); }
    else if (msg.type === "passes" && msg.id === S.req) { S.busy = false; S.result = { ...msg, nowMs: S.asked.fromMs, asked: S.asked }; render(); }
    else if (msg.type === "tonight" && msg.id === S.req) { S.busy = false; S.tonight = { ...msg, nowMs: S.asked.fromMs, asked: S.asked }; render(); }
    else if (msg.type === "tonight" && msg.id === "teaser") { S.teaser = msg.passes.filter((p) => p.visible).slice(0, 3); render(); }
    else if (msg.type === "error") { S.busy = false; if (msg.id !== "teaser") { S.error = "The passes couldn't be worked out. Reload the page to try again."; render(); } }
  };
  w.onerror = () => { S.error = "The pass predictor couldn't start. Reload the page to try again."; S.busy = false; render(); };
  w.postMessage({ type: "init", data: S.cfg.data, satellite: S.cfg.satellite, core: S.cfg.core });
}

// Ask the worker for what the page shows now. The place goes in the message and nowhere else.
function compute() {
  if (!S.ready || !S.place) return;
  const fromMs = Date.now(), id = ++S.req;
  S.busy = true; S.error = null;
  S.asked = { fromMs, sat: S.sat, span: S.span, minAngle: S.minAngle, lat: S.place.lat, lon: S.place.lon };
  if (S.sat) {
    S.worker.postMessage({ type: "passes", id, satcatId: S.sat, lat: S.place.lat, lon: S.place.lon, fromMs,
                           days: S.span === "tonight" ? null : Number(S.span), minAngle: S.minAngle });
  } else {
    S.worker.postMessage({ type: "tonight", id, lat: S.place.lat, lon: S.place.lon, nowMs: fromMs, minAngle: S.minAngle,
                           days: S.span === "tonight" ? null : Number(S.span) });
  }
}
// The faded preview behind "Set a place to see these": tonight at the time zone's place, never shown as an answer
function teaser() {
  if (S.ready && S.tz && !S.place && !S.sat && !S.teaser) {
    S.worker.postMessage({ type: "tonight", id: "teaser", lat: S.tz.lat, lon: S.tz.lon, nowMs: Date.now(), minAngle: 10 });
  }
}

function askName() {
  if (S.ready && S.sat && !(S.sat in S.names)) S.worker.postMessage({ type: "sat", satcatId: S.sat });
}

function setSat(id) {
  S.sat = id ? Number(id) : null;
  askName();
  S.result = null; S.open = null; S.screen = S.place ? "main" : "place";
  const url = S.sat ? `/passes?sat=${S.sat}` : "/passes";
  if (inSub()) S.pendingUrl = url;   // picked on the picker: the address changes once its history entry is gone
  else { try { window.history.replaceState(null, "", url); } catch (e) { /* the address stays */ } }
  if (S.screen === "place") loadReference();
  compute();
  render();
}

// ---- what is listed ------------------------------------------------------------------------------------------------

function listed() {
  const src = S.sat ? S.result : S.tonight;
  if (!src) return { all: [], shown: [], hidden: 0 };
  const all = src.passes;
  const shown = S.filter === "all" ? all : all.filter((p) => p.visible);
  return { all, shown, hidden: all.length - shown.length };
}
function nextVisible(now) {
  const src = S.sat ? S.result : S.tonight;
  return src ? src.passes.find((p) => p.visible && p.vis.end.t > now) || null : null;
}
const spanText = () => (S.span === "tonight" ? "tonight" : `in the next ${S.span} days`);
function satName() {
  if (S.result && S.result.sat && S.result.sat.satcat_id === S.sat) return S.result.sat.name;
  return S.sat ? (S.names[S.sat] || `SATCAT ${S.sat}`) : null;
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
    satName: S.sat ? satName() : null, satcatId: S.sat, lat: a.lat, lon: a.lon, placeName: S.place.name,
    group: S.sat ? null : "the space stations",
    onlyVisible: S.filter === "visible", minAngle: a.minAngle, fromMs: a.fromMs,
    toMs: a.span !== "tonight" ? a.fromMs + Number(a.span) * 86400000 : src.window.end,
    epoch: S.sat && S.result.sat ? S.result.sat.epoch : null });
  download(S.sat ? `sattrack-passes-${S.sat}.csv` : `sattrack-passes-${a.span === "tonight" ? "tonight" : `${a.span}-days`}.csv`, "text/csv;charset=utf-8", text);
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
  return [numbers(p), h("p", { class: "p-words" }, sentence(p)),
          p.together && p.together.length
            ? h("p", { class: "p-small" }, `Flying with it: ${p.together.join(", ")}.`) : null,
          actions(p, where)];
}

function card(p, now, picked) {
  const key = passKey(p), m = core.moments(p), open = S.open === key;
  const route = `${core.dir16(m.first.az)} → ${core.dir16(m.last.az)}`;
  const facts = `${lasts(p.seconds)} · up to ${Math.round(m.high.el)}°`;
  const spoken = `${dayLabel(m.first.t, now)} ${hm(m.first.t)}${S.sat ? "" : `, ${p.name}`}, `
    + (p.visible ? `look ${core.word16(m.first.az)} to ${core.word16(m.last.az)}` : NOT_VISIBLE[p.reason].toLowerCase())
    + `, ${lasts(p.seconds).replace(" min", " minutes").replace(/ s$/, " seconds")}, up to ${Math.round(m.high.el)} degrees`
    + (p.visible ? `, ${p.stars} of 5 stars` : ", not visible");
  const what = S.sat
    ? [h("span", { class: "p-what-1" }, p.visible ? `Look ${route}` : NOT_VISIBLE[p.reason]), h("span", { class: "p-what-2" }, facts)]
    : [h("span", { class: "p-what-1 is-name" }, p.name, p.together && p.together.length ? h("span", { class: "p-plus" }, ` +${p.together.length}`) : null),
       h("span", { class: "p-what-2" }, `${route} · ${facts}`)];
  return h("article", { class: "p-pass" + (p.visible ? " is-vis" : "") + (open ? " is-open" : "") + (picked === p ? " is-picked" : ""), "data-pass": key },
           h("button", { type: "button", class: "p-pass-head", "data-k": `p-pass-${key}`, "aria-expanded": String(open), "aria-label": spoken,
                         onclick: () => { S.open = open ? null : key; render(); } },
             h("span", { class: "p-when" }, h("span", { class: "p-time" }, hm(m.first.t)), h("span", { class: "p-day" }, dayLabel(m.first.t, now))),
             h("span", { class: "p-what" }, what),
             h("span", { class: "p-rate" }, starsEl(p.visible ? p.stars : 0))),
           open ? h("div", { class: "p-pass-more" }, detail(p, "card")) : null);
}

// The whole sky seen from above the visitor: the horizon is the rim, straight up is the centre, north at the top
function dome(p) {
  const C = 120, R = 100, pt = (az, el) => { const r = R * (90 - Math.max(0, el)) / 90, a = az * Math.PI / 180; return [C + r * Math.sin(a), C - r * Math.cos(a)]; };
  const g = s("svg", { viewBox: "0 0 240 240", class: "p-dome", role: "img",
                       "aria-label": `Sky chart of the pass: ${sentence(p)}` });
  g.append(s("circle", { cx: C, cy: C, r: R, class: "p-dome-sky" }));
  for (const e of [30, 60]) g.append(s("circle", { cx: C, cy: C, r: R * (90 - e) / 90, class: "p-dome-ring" }), s("text", { x: C + 3, y: C - R * (90 - e) / 90 + 11, class: "p-dome-tick" }, `${e}°`));
  g.append(s("line", { x1: C, y1: C - R, x2: C, y2: C + R, class: "p-dome-ring" }), s("line", { x1: C - R, y1: C, x2: C + R, y2: C, class: "p-dome-ring" }));
  for (const [l, a] of [["N", 0], ["E", 90], ["S", 180], ["W", 270]]) { const [x, y] = pt(a, -11); g.append(s("text", { x, y: y + 4, "text-anchor": "middle", class: "p-dome-nesw" }, l)); }
  const line = (pts, cls) => pts.length > 1 && g.append(s("polyline", { points: pts.map((q) => pt(q[1], q[2]).map((v) => v.toFixed(1)).join(",")).join(" "), class: cls }));
  line(p.track, "p-dome-path is-dim");
  const vis = p.track.filter((q) => q[4]);
  line(vis, "p-dome-path");
  const m = core.moments(p), mark = (q, cls, label, dy) => {
    const [x, y] = pt(q.az, q.el);
    g.append(s("circle", { cx: x, cy: y, r: 4.5, class: cls }), s("text", { x: Math.min(214, Math.max(26, x)), y: y + dy, "text-anchor": "middle", class: "p-dome-label" }, label));
  };
  mark(m.first, "p-dome-dot", hm(m.first.t), 16);
  mark(m.high, "p-dome-dot is-high", `${Math.round(m.high.el)}°`, -8);
  mark(m.last, "p-dome-dot is-end", hm(m.last.t), 16);
  return g;
}

function chosen(p, now) {
  const m = core.moments(p);
  return h("aside", { class: "p-detail", id: "p-detail", "aria-label": "The chosen pass" },
           h("div", { class: "p-detail-head" },
             h("h2", { class: "p-h2" }, `${S.sat ? "" : `${p.name} · `}${dayLabel(m.first.t, now)} ${hm(m.first.t)} to ${hm(m.last.t)}`),
             p.visible ? h("span", { class: "p-badge" }, "VISIBLE") : h("span", { class: "p-badge is-grey" }, "NOT VISIBLE")),
           dome(p),
           h("p", { class: "p-small" }, "The whole sky: the rim is the horizon, the centre is straight up."),
           detail(p, "side"));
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
  const two = (a, b) => h("td", null, h("span", { class: "p-t1" }, a), h("span", { class: "p-t2" }, b));
  const rows = sorted(passes).map((p) => {
    const m = core.moments(p);
    return h("tr", { class: p.visible ? "is-vis" : "is-not", "data-pass": passKey(p) },
             two(S.sat ? shortDate(m.first.t) : p.name, S.sat ? dayLabel(m.first.t, now) : shortDate(m.first.t)),
             two(hms(m.first.t), `${core.dir16(m.first.az)} ${Math.round(m.first.az)}°`),
             two(hms(m.high.t), `${Math.round(m.high.el)}° ${core.dir16(m.high.az)}`),
             two(hms(m.last.t), `${core.dir16(m.last.az)} ${Math.round(m.last.az)}°${m.last.why === "shadow" ? " shadow" : ""}`),
             h("td", null, lasts(p.seconds)),
             h("td", null, p.visible ? h("span", { class: "p-stars", role: "img", "aria-label": `${p.stars} of 5 stars` }, `${p.stars}★`) : h("span", { class: "p-t2" }, { daylight: "day", shadow: "shadow", brief: "brief" }[p.reason])));
  });
  return h("div", { class: "p-table-wrap" },
           h("table", { class: "p-table", id: "p-table" },
             h("caption", { class: "p-sr" }, "Passes: when each starts, is highest and ends, with the angle above the horizon and the compass direction"),
             h("thead", null, h("tr", null, head("time", "When"), h("th", { scope: "col" }, "Starts"), head("angle", "Highest"),
                                 h("th", { scope: "col" }, "Ends"), head("lasts", "Lasts"), head("stars", "Stars"))),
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

function side(now) {
  const p = S.place, name = satName();
  return h("div", { class: "p-side" },
           // Which satellites, then when (owner, 7 Dec 2026: "Space stations, tonight" with "Pick one" read as a puzzle,
           // and the span choice must be there in every mode): two plain choices, each saying what it is
           h("section", { class: "p-block" },
             h("div", { class: "p-lbl", id: "p-which-lbl" }, "Which satellites"),
             h("div", { class: "p-chips", role: "group", "aria-labelledby": "p-which-lbl" },
               chip("p-which-best", "★ Worth looking up", !S.sat, () => { if (S.sat) setSat(null); }),
               chip("p-which-one", "One satellite", !!S.sat, () => { S.screen = "picker"; render(); })),
             S.sat
               ? [h("div", { class: "p-satpick" }, h("span", { class: "p-sat-dot", "aria-hidden": "true" }),
                    h("b", { id: "p-sat-name" }, name),
                    button("p-sat-change", "Change", () => { S.screen = "picker"; render(); }, { class: "p-chip" })),
                  h("div", { class: "p-links" },
                    h("a", { href: `/sat_visualisation#v=1&sat=${S.sat}`, id: "p-back-tracker", class: "p-link" }, "Show it on the globe →"))]
               : h("p", { class: "p-small", id: "p-which-note" },
                   "The space stations, led by the ISS and China's Tiangong station: big and bright, easy to see with just your eyes.")),
           h("section", { class: "p-block" },
             h("div", { class: "p-lbl", id: "p-when-lbl" }, "When"),
             h("div", { class: "p-chips", role: "group", "aria-labelledby": "p-when-lbl" },
               SPAN_CHIPS.map(([v, text]) => chip(`p-span-${v}`, text, S.span === v, () => { S.span = v; S.open = null; compute(); render(); })))),
           h("section", { class: "p-block" },
             h("div", { class: "p-lbl" }, "Watching from"),
             h("div", { class: "p-locline" }, h("span", { class: "p-pin", "aria-hidden": "true" }),
               h("span", { class: "p-loc-text" }, h("b", { id: "p-place-name" }, placeLabel(p)), p.name ? h("span", { class: "p-loc-co" }, ` · ${core.formatPlace(p.lat, p.lon)}`) : null),
               button("p-place-change", "Change", openPlace, { class: "p-chip" })),
             rememberBox()),
           h("details", { class: "p-filters", id: "p-filters", open: S.filtersOpen || window.matchMedia("(min-width: 768px)").matches,
                          ontoggle: (e) => { S.filtersOpen = e.target.open; } },
             h("summary", { class: "p-filters-sum", id: "p-filters-sum" }, `Filters: ${S.filter === "visible" ? "visible" : "all passes"} · higher than ${S.minAngle}°`),
             h("div", { class: "p-block" },
               h("div", { class: "p-lbl", id: "p-show-lbl" }, "Show"),
               h("div", { class: "p-chips", role: "group", "aria-labelledby": "p-show-lbl" },
                 chip("p-chip-visible", "Visible", S.filter === "visible", () => { S.filter = "visible"; S.open = null; render(); }),
                 chip("p-chip-all", "All passes", S.filter === "all", () => { S.filter = "all"; S.open = null; render(); }))),
             h("div", { class: "p-block" },
               h("div", { class: "p-lbl", id: "p-angle-lbl" }, "Only passes that rise higher than"),
               angleDrawing(),
               h("div", { class: "p-chips", role: "group", "aria-labelledby": "p-angle-lbl" },
                 ANGLE_CHIPS.map(([v, text]) => chip(`p-angle-${v}`, text, S.minAngle === v, () => { S.minAngle = v; S.open = null; compute(); render(); }))),
               h("p", { class: "p-small" }, "The angle above the horizon: 0° is the horizon, 90° is straight up."))));
}

function rememberBox() {
  return h("label", { class: "p-remember" },
           h("input", { type: "checkbox", id: "p-remember", "data-k": "p-remember", checked: S.remember,
                        onchange: (e) => { S.remember = e.target.checked; save(); } }),
           " Remember on this device");
}

function summaryLine(L, src) {
  const n = L.shown.length, plural = (k, w) => `${k} ${w}${k === 1 ? "" : (w.endsWith("s") ? "es" : "s")}`;
  if (!S.sat) return n ? `${S.filter === "visible" ? plural(n, "visible pass") : plural(n, "pass")} ${spanText()}` : "";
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
  if (!S.sat) return `No space station makes a ${S.filter === "visible" ? "visible " : ""}pass here ${spanText()}. Try a longer time, or pick a satellite.`;
  const span = S.span === "tonight" ? "tonight" : `in the next ${S.span} days`;
  if (S.filter === "visible" && src.passes.length) return `${name} passes ${src.passes.length} time${src.passes.length === 1 ? "" : "s"} ${span}, but never while it is lit and your sky is dark. Choose "All passes" to see them.`;
  return `${name} doesn't rise higher than ${S.minAngle}° above your horizon ${span}.`;
}

function mainScreen(now) {
  const src = S.sat ? S.result : S.tonight, L = listed();
  // a list is shown only for what is asked for now: a change of satellite, place, span or angle shows "Working out"
  const a = src && src.asked;
  const current = !!a && a.sat === S.sat && a.lat === S.place.lat && a.lon === S.place.lon && a.minAngle === S.minAngle
    && a.span === S.span;
  const next = current ? nextVisible(now) : null;
  const picked = current ? (L.shown.find((p) => passKey(p) === S.open) || L.shown[0] || null) : null;
  let body;
  if (S.error) body = h("p", { class: "p-empty", role: "alert" }, S.error);
  else if (!current || (S.busy && !L.all.length)) body = h("p", { class: "p-empty", role: "status" }, S.ready ? "Working out the passes…" : "Loading the orbit data…");
  else if (!L.shown.length) body = h("p", { class: "p-empty", id: "p-empty", role: "status" }, emptyText(src));
  else body = S.view === "table" ? table(L.shown, now) : h("div", { class: "p-cards", id: "p-cards" }, L.shown.map((p) => card(p, now, picked)));
  const epoch = S.sat && current && src.sat && src.sat.epoch ? Date.parse(src.sat.epoch + "Z") : null;
  const zone = zoneShort();
  return h("div", { class: "p-main" + (picked && S.view === "cards" ? " has-detail" : "") },
           side(now),
           h("div", { class: "p-mid" },
             h("h1", { class: "p-title", id: "p-title" }, S.sat ? `Passes of ${satName()}` : `Worth looking up ${spanText()}`),
             h("div", { class: "p-tools" },
               h("span", { class: "p-summary", id: "p-summary", role: "status" }, current ? summaryLine(L, src) : ""),
               h("span", { class: "p-seg", role: "group", "aria-label": "Show as" },
                 button("p-view-cards", "Cards", () => { S.view = "cards"; render(); }, { class: "p-seg-btn" + (S.view === "cards" ? " is-on" : ""), "aria-pressed": String(S.view === "cards") }),
                 button("p-view-table", "Table", () => { S.view = "table"; render(); }, { class: "p-seg-btn" + (S.view === "table" ? " is-on" : ""), "aria-pressed": String(S.view === "table") })),
               S.view === "table" && current && L.shown.length ? button("p-csv", "Download .csv", downloadCsv, { class: "p-btn is-small" }) : null),
             next ? countdown(next, now) : null,
             body,
             h("p", { class: "p-small", id: "p-age" },
               epoch ? `Orbit data from ${new Date(epoch).getDate()} ${MONTHS[new Date(epoch).getMonth()]}, ${hm(epoch)}. ` : "",
               "Passes more than 3 days ahead may shift by a few minutes.", zone ? ` Times are in your device's time zone (${zone}).` : ""),
             !S.sat ? button("p-pick-link", "Or pick a specific satellite →", () => { S.screen = "picker"; render(); }, { class: "p-linkbtn is-big" }) : null,
             credits()),
           picked && S.view === "cards" ? chosen(picked, now) : null);
}

function credits() {
  return h("p", { class: "p-credits", id: "p-credits" },
           "Orbit data: USSPACECOM via Space-Track.org. Space stations group: CelesTrak (Dr T.S. Kelso). ",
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
                  tiles, h("span", { class: "p-map-pin", style: `left: ${(p.lon + 180) / 3.6}%; top: ${(90 - p.lat) / 1.8}%; transform: translate(-50%, -100%) scale(${1 / S.zoom});` }));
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

function placeScreen() {
  const cities = S.places && S.tz ? S.places.filter((c) => c.country === S.tz.country).slice(0, 6) : [];
  const setMode = (mode) => { S.mode = S.mode === mode ? null : mode; S.geo = null; if (S.mode) startPending(); S.zoom = 1; S.pan = [0, 0]; S.typing = null; render(); };
  return h("div", { class: "p-place", id: "p-place" },
           S.place ? button("p-place-back", "← Back to the passes", () => { S.screen = "main"; S.mode = null; render(); }, { class: "p-linkbtn" }) : null,
           S.sat ? h("div", { class: "p-satpick" }, h("span", { class: "p-sat-dot", "aria-hidden": "true" }), h("b", null, satName()),
                     button("p-sat-change", "Change", () => { S.screen = "picker"; render(); }, { class: "p-chip" })) : null,
           h("h1", { class: "p-title", id: "p-title" }, S.sat ? "Where will you be watching from?" : "What can you see tonight?"),
           !S.sat ? h("p", { class: "p-lede" }, "Set where you'll be watching from, and we'll list what's worth looking up for.") : null,
           S.tz ? h("section", { class: "p-tz", id: "p-tz" },
                    h("div", { class: "p-lbl" }, "Rough guess from your time zone"),
                    h("div", { class: "p-tz-row" }, h("b", { id: "p-tz-place" }, S.tz.place),
                      button("p-tz-use", "Use", () => setPlace(S.tz.lat, S.tz.lon, placeName(S.tz.lat, S.tz.lon, S.tz.place)), { class: "p-btn is-primary", "aria-label": `Use ${S.tz.place}` }))) : null,
           h("div", { class: "p-lbl" }, S.tz ? "Or choose how to set it" : "Choose how to set it"),
           h("div", { class: "p-tiles" },
             tile("p-tile-geo", "My location", "One tap", ICONS.geo(), useMyLocation, false),
             tile("p-tile-map", "On the map", "Tap a spot", ICONS.map(), () => setMode("map"), S.mode === "map"),
             tile("p-tile-dials", "Coordinates", "Scroll to set", ICONS.globe(), () => setMode("dials"), S.mode === "dials", "0 0 32 32")),
           S.geo ? h("p", { class: "p-geo", id: "p-geo", role: "status" }, S.geo) : null,
           S.mode === "map" ? mapPanel() : null,
           S.mode === "dials" ? dialsPanel() : null,
           cities.length ? [h("div", { class: "p-lbl", id: "p-city-lbl" }, "Big cities"),
                            h("div", { class: "p-chips", id: "p-cities", role: "group", "aria-labelledby": "p-city-lbl" },
                              cities.map((c, i) => chip(`p-city-${i}`, c.name, false, () => setPlace(c.latitude, c.longitude, c.name))))] : null,
           S.recent.length ? [h("div", { class: "p-lbl", id: "p-recent-lbl" }, S.remember ? "Saved and recent" : "Recent"),
                              h("div", { class: "p-chips", id: "p-recent", role: "group", "aria-labelledby": "p-recent-lbl" },
                                S.recent.map((r, i) => chip(`p-recent-${i}`, placeLabel(r), false, () => setPlace(r.lat, r.lon, r.name))))] : null,
           rememberBox(),
           h("p", { class: "p-small", id: "p-privacy" }, "Your place stays in this browser, rounded to about 1 km. It is never sent to SatTrack, and it is saved on this device only if you tick Remember."),
           !S.sat && !S.place ? teaserList() : null,
           !S.sat ? button("p-pick-link", "Or pick a specific satellite →", () => { S.screen = "picker"; render(); }, { class: "p-linkbtn is-big" }) : null);
}

// The tracker's browsable satellite list (assets/07_search.js, D-052): space stations first, then the newest launches;
// scroll it or type to narrow it. It tells this page which satellite was picked with a "sattrack-pick" event.
function pickerScreen() {
  return h("div", { class: "p-place p-picker", id: "p-picker" },
           button("p-picker-back", "← Back", () => { S.screen = S.place ? "main" : "place"; render(); }, { class: "p-linkbtn" }),
           h("h1", { class: "p-title", id: "p-title" }, "Which satellite?"),
           h("p", { class: "p-lede" }, "Scroll to browse, or type a name or SATCAT number. Space stations come first, then the newest launches."),
           h("label", { class: "p-lbl", for: "sat-search-input" }, "Search satellite"),
           h("div", { id: "sat-search", class: "st-search", "data-src": S.cfg.search, "data-pick": "event", "data-open": "1" }));
}

// ---- render --------------------------------------------------------------------------------------------------------

function render() {
  const el = S.el;
  if (!el || !el.isConnected || !core) return;
  const focus = document.activeElement && el.contains(document.activeElement) ? document.activeElement.getAttribute("data-k") : null;
  const shown = S.screen === "picker" ? "picker" : (S.screen === "place" || !S.place) ? "place" : S.screen;
  const scroll = shown === S.shown ? window.scrollY : 0;   // a new screen starts at its top
  if (S.shown && shown !== S.shown) stepHistory(shown);
  S.shown = shown;
  const now = Date.now();
  let screen;
  if (S.screen === "picker") {
    if (el.querySelector("#p-picker")) return;   // the search list holds its own state: leave it alone while open
    screen = pickerScreen();
  } else if (S.place && screens[S.screen]) {
    if (el.querySelector(`[data-screen="${S.screen}"]`)) return;   // such a screen redraws itself (Look now, 10 times a second)
    screen = screens[S.screen](now);
  } else screen = (S.screen === "place" || !S.place) ? placeScreen() : mainScreen(now);
  el.replaceChildren(h("div", { class: "p-wrap" }, screen));
  if (focus) { const again = el.querySelector(`[data-k="${CSS.escape(focus)}"]`); if (again) again.focus({ preventScroll: true }); }
  window.scrollTo(0, scroll);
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
  if (S.place && S.screen === "main" && src && !S.busy && now - src.nowMs > 600000) compute();   // keep the list fresh
}
function stop() {
  if (S.timer) { clearInterval(S.timer); S.timer = null; }
  if (S.worker) { S.worker.terminate(); S.worker = null; S.ready = false; }
}

export async function mount(el, cfg) {
  stop();
  S.el = el; S.cfg = cfg; S.shown = null; S.pendingUrl = null;
  if (!S.popListening) { S.popListening = true; window.addEventListener("popstate", onPop); }
  core = core || await import(cfg.core);
  const asked = new URLSearchParams(window.location.search).get("sat");
  S.sat = asked && SATCAT.test(asked) ? Number(asked) : null;
  S.span = S.sat ? "5" : "tonight";   // a satellite from the tracker: its next 5 days; the suggestions: tonight
  S.result = null; S.tonight = null; S.open = null; S.screen = "main"; S.mode = null; S.error = null;
  if (!S.place) loadSaved();
  el.addEventListener("sattrack-pick", (e) => { if (e.detail && SATCAT.test(String(e.detail.satcat_id))) setSat(e.detail.satcat_id); });
  startWorker();
  if (!S.place) { S.screen = "place"; loadReference(); }
  S.timer = setInterval(tick, 1000);
  render();
  if (cfg.look && !S.look) {   // Look now (D-083): its button appears on the passes only once it can work
    S.look = import(cfg.look).then((mod) => mod.install(internals, cfg)).catch(() => { S.look = null; });
  }
}

export const internals = { S, render, compute, setPlace, setSat, screens, closers, passActions, h, s, button, hm, hms, until, lasts, dayLabel,
                           onWorker: (heard) => workerListeners.push(heard), get core() { return core; } };
