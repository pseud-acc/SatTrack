// Events > Re-entered objects, as the owner chose it on the round 10 mock-up (13 Dec 2026): table C3,
// controls on the globe's frame (D1), and the phone panel P4.
//
// - Loaded on demand by assets/09_explore.js, only when the page has div.x-rx-ev2 (drawn by
//   app/core/explore_reentries.py _events_page). The records come with the page (script#rx-ev-data, GCAT's values).
// - One filter (Object type, How it came down, Starlink: multi-select, lit = shown) drives the globe, the table and
//   every count. Turning off the last lit button of a group turns the group back on, with a message.
// - The globe is the tracker's Earth (the self-hosted Cesium, same imagery, dimming, day and night, sky and soft rim).
//   It turns slowly until touched; wheel, drag and pinch work as on the tracker; north stays up, with no tilt limit
//   short of the poles, so a polar mark can be centred.
// - On the globe's frame: tools top right (turn/pause, +, -, reset), a caption top left, the key bottom left (which
//   doubles as the Colour by switch; under the globe on phones) and the filters as a band along the bottom edge.
// - A mark or a row selects an object: on laptops its card in the globe's top-left corner, on phones a panel that
//   appears 4 px under the globe as a peek bar and opens upwards over the globe.
// Every data string is written with textContent.
import { placeNow, grantedPlace } from "./home_place.js";

const EARTH_LOOK = { brightness: 0.55, contrast: 1.2, saturation: 0.8, gamma: 1.1 };
const NIGHT_SHADE = 0.9;
const SKY_URL = "/static/sky/";
const MARK_KM = 30;          // the marks float this far above the ground, so the Earth never cuts into them
const FOLD = 8;              // rows shown in a group before "Show all"
const RIM_SHADER = `
uniform sampler2D colorTexture;
uniform float metresPerPixel;
in vec2 v_textureCoordinates;
void main() {
  vec4 base = texture(colorTexture, v_textureCoordinates);
  out_FragColor = base;
  vec4 eye = czm_inverseProjection * vec4(v_textureCoordinates * 2.0 - 1.0, -1.0, 1.0);
  vec3 dir = normalize(eye.xyz / eye.w);
  vec3 centre = (czm_view * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
  float along = dot(dir, centre);
  if (along <= 0.0) { return; }
  vec3 nearest = dir * along - centre;
  float height = length(nearest) - 6371000.0;
  float outer = max(60000.0, 3.0 * metresPerPixel);
  float inner = max(15000.0, 1.25 * metresPerPixel);
  float glow = height >= 0.0 ? exp(-height / outer) : exp(height / inner);
  float lit = smoothstep(-0.25, 0.35, dot(normalize(nearest), czm_sunDirectionEC));
  float room = 1.0 - max(base.r, max(base.g, base.b));
  out_FragColor = vec4(base.rgb + vec3(0.30, 0.56, 1.0) * (glow * room * mix(0.10, 0.55, lit)), base.a);
}`;

const token = (name, fallback) => (getComputedStyle(document.documentElement).getPropertyValue(name) || "").trim() || fallback;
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
const ICONS = {
  up: '<path d="M6 15l6-6 6 6"/>', down: '<path d="M6 9l6 6 6-6"/>',
  pause: '<path d="M8 5v14M16 5v14"/>', play: '<path d="M7 5l12 7-12 7z"/>', plus: '<path d="M12 5v14M5 12h14"/>', minus: '<path d="M5 12h14"/>',
  home: '<path d="M3 11l9-7 9 7v9h-6v-6H9v6H3z"/>',
};
const icon = (k) => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("class", "x-rx-ico"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true");
  s.innerHTML = ICONS[k]; return s; };   // fixed strings above, never data
const fmt = (v) => Number(v).toLocaleString("en-GB");
const plural = (n, w) => `${fmt(n)} ${n === 1 ? w : w + "s"}`;
const MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const DAY = 864e5;
const TYPE = { P: ["Payload", "Payloads", "--st-payload", "#56B4E9"], R: ["Rocket body", "Rocket bodies", "--st-rocket", "#E69F00"],
               D: ["Debris", "Debris", "--st-debris", "#A78BFA"] };
const HOW = { R: ["Re-entered", "#b9c6d6"], D: ["Deorbited", "#E69F00"], L: ["Landed", "#F0E442"] };
const S0 = window.sattrackReentryGlobe = { ready: false, error: null, marks: 0, shown: 0, selected: null };

function hasWebGL() {
  try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch (e) { return false; }
}

export async function mount(root) {
  const holder = root.querySelector("#rx-ev-data") || root.querySelector("script[type='application/json']");
  if (!holder) return;
  const M = JSON.parse(holder.textContent);
  const RECS = M.recs.map((a) => Object.fromEntries(M.cols.map((c, i) => [c, a[i]])));
  RECS.forEach((r, i) => { r.i = i; r.placed = r.lon !== null && r.lat !== null; });
  const wait = root.querySelector(".x-rx-gwait");
  if (wait) wait.remove();

  const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  // ---- dates: "today" is the visitor's real date (UTC)
  const now = new Date();
  const TODAY = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
  const ageDays = (r) => Math.max(0, Math.round((TODAY - Date.parse(r.date.slice(0, 10) + "T00:00:00Z")) / DAY));
  const ALPHA = (r) => 1 - 0.72 * Math.sqrt(Math.min(1, ageDays(r) / 365));   // newest solid, a year ago at 0.28
  const dShort = (iso) => { const d = new Date(iso + "T00:00:00Z"); return `${d.getUTCDate()} ${MON[d.getUTCMonth()]}`; };
  const shiftDay = (n) => new Date(TODAY - n * DAY).toISOString().slice(0, 10);
  const precOf = (r) => (r.prec || "day").replace("?", "");
  const dateText = (r) => { const p = precOf(r), d = new Date(r.date + ":00Z");
    const s = p === "year" ? `${d.getUTCFullYear()}` : p === "month" ? `${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}` : `${d.getUTCDate()} ${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
    return (p === "minute" || p === "second") ? `${s}, ${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")} UTC` : s; };
  const shortDate = (r) => { const p = precOf(r), d = new Date(r.date + ":00Z");
    if (p === "year") return `${d.getUTCFullYear()}`; if (p === "month") return `${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
    return `${d.getUTCDate()} ${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}`; };
  const spanText = (days) => days == null ? "Not known" : days < 60 ? `${Math.round(days)} day${Math.round(days) === 1 ? "" : "s"}` : days < 730 ? `${Math.round(days / 30.44)} months` : `${(days / 365.25).toFixed(1)} years`;
  const placeText = (r) => `${Math.abs(r.lat).toFixed(0)}°${r.lat >= 0 ? "N" : "S"} ${Math.abs(r.lon).toFixed(0)}°${r.lon >= 0 ? "E" : "W"}`;
  const typeName = (r) => TYPE[r.k] ? TYPE[r.k][0] : "Unknown";
  const howName = (r) => HOW[r.how] ? HOW[r.how][0] : (r.howName || "Other");

  // ---- the filters: three groups, every button lit = shown
  const tKey = (r) => TYPE[r.k] ? r.k : "?", hKey = (r) => HOW[r.how] ? r.how : "?";
  const typeCol = (k) => TYPE[k] ? token(TYPE[k][2], TYPE[k][3]) : "#cccccc";
  const howCol = (k) => HOW[k] ? HOW[k][1] : "#b9c6d6";
  const FG = [
    { g: "t", label: "Object type", key: tKey, mode: "type", items: [["P", "Payload"], ["R", "Rocket body"], ["D", "Debris"], ["?", "Unknown"]], col: typeCol,
      allMsg: "Every object type is back on: at least one has to stay on, or nothing would show." },
    { g: "h", label: "How it came down", key: hKey, mode: "how", items: [["R", "Re-entered"], ["D", "Deorbited"], ["L", "Landed"], ["?", "Other"]], col: howCol,
      allMsg: "Every way of coming down is back on: at least one has to stay on, or nothing would show." }];
  FG.forEach((G) => { G.items = G.items.filter(([k]) => RECS.some((r) => G.key(r) === k)); });
  const famCount = {}; RECS.forEach((r) => { if (r.placed && r.family) famCount[r.family] = (famCount[r.family] || 0) + 1; });
  const SL = Object.entries(famCount).sort((a, b) => b[1] - a[1])[0]?.[0] || "Starlink";
  const F = { t: new Set(FG[0].items.map((i) => i[0])), h: new Set(FG[1].items.map((i) => i[0])), sl: true, colour: "type" };
  const COLOUR = { type: (r) => typeCol(tKey(r)), how: (r) => howCol(hKey(r)) };
  const S = { group: "recency", sel: null, here: null, open: {}, limit: {}, pcOpen: false, panel: null, sheet: false };
  let stepping = false, rows = [];

  const live = h("div", { class: "x-rx-sr", "aria-live": "polite" });
  let toastTimer = 0;
  const toast = h("div", { class: "x-rx-toast", hidden: true });
  const say = (t) => { live.textContent = t; toast.textContent = t; toast.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { toast.hidden = true; }, 2200); };
  const lab2 = (lg, sh) => sh ? [h("span", { class: "x-rx-lg", text: lg }), h("span", { class: "x-rx-sh", text: sh })] : lg;

  const match = (r, skip) => (skip === "t" || F.t.has(tKey(r))) && (skip === "h" || F.h.has(hKey(r))) && (skip === "sl" || F.sl || r.family !== SL);
  const active = () => FG.some((G) => F[G.g].size < G.items.length) || !F.sl;
  const segs = {}, slSegs = [];
  function groupEl(G) {
    const seg = h("div", { class: "x-rx-seg x-rx-fseg", role: "group", "aria-label": `${G.label}: each one shows or hides` });
    const btns = {};
    for (const [k, lab] of G.items) {
      btns[k] = h("button", { type: "button", "data-k": k, "aria-pressed": "true", onclick: () => toggleF(G, k) },
        h("span", { class: "x-rx-fn" }, h("span", { class: "x-rx-lb", "data-t": lab, text: lab })),
        h("span", { class: "x-rx-ct" }, h("i", { class: "x-rx-fd", "aria-hidden": "true" }), h("span", { class: "x-rx-fcn" })));
      seg.append(btns[k]);
    }
    (segs[G.g] = segs[G.g] || []).push({ seg, btns });
    return h("div", { class: "x-rx-fgrp" }, seg);
  }
  // the largest programme is one on/off choice, not a group: its name and count, then Shown | Hidden as two segmented
  // buttons, and on phones a line saying why it is there (owner's pick B2, design rounds 14-15, 14 Dec 2026)
  function slEl() {
    const pair = h("div", { class: "x-rx-seg x-rx-fseg x-rx-slpair", role: "group", "aria-label": `${SL} satellites` });
    for (const [k, lab, on] of [["sl", "Shown", true], ["sl-off", "Hidden", false]]) {
      const b = h("button", { type: "button", "data-k": k, "aria-pressed": String(on), onclick: () => { if (F.sl !== on) { F.sl = on; update(); } } },
        h("span", { class: "x-rx-fn" }, h("span", { class: "x-rx-lb", "data-t": lab, text: lab })));
      pair.append(b);
    }
    slSegs.push(pair);
    return h("div", { class: "x-rx-fgrp x-rx-slrow" },
      h("span", { class: "x-rx-slname" }, h("span", { class: "x-rx-lb", text: SL }),
        h("span", { class: "x-rx-ct" }, h("i", { class: "x-rx-fd x-rx-fdsl", "aria-hidden": "true" }), h("span", { class: "x-rx-fcn" }))),
      pair, h("p", { class: "x-rx-slwhy", text: `Most recorded places are ${SL}. Hide them to see the rest.` }));
  }
  function toggleF(G, k) {
    const set = F[G.g];
    if (set.has(k)) { set.delete(k); if (!set.size) { G.items.forEach(([x]) => set.add(x)); update(); say(G.allMsg); return; } }
    else set.add(k);
    update();
  }
  function resetF() { FG.forEach((G) => G.items.forEach(([x]) => F[G.g].add(x))); F.sl = true; update(); }
  const fsum = h("p", { class: "x-rx-fsum", "aria-live": "polite" });
  const freset = h("button", { type: "button", class: "x-rx-linkbtn x-rx-freset", onclick: () => resetF() }, "Reset");
  const uid = "rxev";
  const fchip = h("button", { type: "button", class: "x-rx-fchip", "aria-expanded": "false", "aria-controls": uid + "-sheet", onclick: () => setSheet(!S.sheet) },
    h("span", { class: "x-rx-fcl", text: "Filters" }), h("span", { class: "x-rx-fcs" }), h("span", { class: "x-rx-chev", "aria-hidden": "true" }, icon("down")));
  const fgroups = h("div", { class: "x-rx-fgroups" }, ...FG.map(groupEl), slEl());
  const sheet = h("div", { class: "x-rx-fsheet", id: uid + "-sheet", hidden: true, role: "region", "aria-label": "Filters for the globe and the table" },
    h("div", { class: "x-rx-fsh-top" }, h("b", { text: "Show on the globe and in the table" }), h("button", { type: "button", class: "x-rx-btn", onclick: () => { setSheet(false); fchip.focus(); } }, "Done")));
  function setSheet(open) { S.sheet = open; sheet.hidden = !open; fchip.setAttribute("aria-expanded", String(open)); if (open) requestAnimationFrame(() => sheet.querySelector(".x-rx-fseg button")?.focus()); }
  const slot = h("div", { class: "x-rx-slot" });

  // ---- colour by: in the key
  const colourSeg = h("div", { class: "x-rx-seg x-rx-cseg", role: "group", "aria-label": "Colour the marks by" });
  for (const [v, lg, sh] of [["type", "Object type", "Type"], ["how", "How it came down", "How"]]) {
    colourSeg.append(h("button", { type: "button", "data-v": v, "aria-pressed": String(F.colour === v), onclick: () => setColour(v) }, lab2(lg, sh)));
  }
  function setColour(v) {
    F.colour = v; colourSeg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === v)));
    G.recolour(); syncF(); renderKey(); renderList(); if (S.sel) showCard(S.sel, S.here);
  }

  // ---- the stage: the globe and its frame, the phone panel, the filter sheet, the phone key
  const gbox = h("div", { class: "x-rx-gbox" });
  const gl = h("div", { class: "x-rx-gl", role: "img", tabindex: "0", "aria-label": "Globe of re-entry places. Drag to turn it, scroll or pinch to zoom. Select a row in the list below to show an object here." });
  const gwait = h("div", { class: "x-rx-gwait", text: "Loading the globe…" });
  // the selected mark's name: a small slate panel with the blue selection edge (as a selected row), in HTML so it
  // takes the design tokens; the other names stay quiet canvas labels (makeGlobe, placeLabels)
  const selLab = h("div", { class: "x-rx-sellab", "aria-hidden": "true", hidden: true });
  const gcard = h("div", { class: "x-rx-gcard", role: "dialog", "aria-label": "Selected re-entry", hidden: true, tabindex: "-1" });
  const pwrap = h("div", { class: "x-rx-pwrap", hidden: true });
  const ppan = h("div", { class: "x-rx-gcard x-rx-pc1 x-rx-ppan", id: uid + "-panel", role: "region", "aria-label": "Selected re-entry", tabindex: "-1" });
  pwrap.append(ppan);
  const spinBtn = h("button", { type: "button", "aria-pressed": "true", title: "Pause the turning globe", "aria-label": "Pause" }, icon("pause"));
  const tools = h("div", { class: "x-rx-gov x-rx-gtl", role: "group", "aria-label": "Globe tools" }, spinBtn,
    h("button", { type: "button", "aria-label": "Zoom in", title: "Zoom in", onclick: () => G.zoom(1) }, icon("plus")),
    h("button", { type: "button", "aria-label": "Zoom out", title: "Zoom out", onclick: () => G.zoom(-1) }, icon("minus")),
    h("button", { type: "button", "aria-label": "Reset view", title: "Reset view", onclick: () => { G.select(null); G.home(0.8); } }, icon("home")));
  const capN = h("span", { class: "x-rx-cn" });
  const cap = h("div", { class: "x-rx-gov x-rx-gcap" }, h("b", { text: "Where they came down" }), capN);
  const gkeyDyn = h("div", { class: "x-rx-kdyn" });
  const gkey = h("div", { class: "x-rx-gov x-rx-gkey", role: "group", "aria-label": "Key and colour" }, h("div", { class: "x-rx-krow" }, h("span", { class: "x-rx-kl", text: "Colour" }), colourSeg), gkeyDyn);
  const gband = h("div", { class: "x-rx-gov x-rx-gband", role: "region", "aria-label": "Show on the globe and in the table" },
    h("span", { class: "x-rx-bl" }, "Show", h("span", { class: "x-rx-sr", text: " on the globe and in the table" })), slot, h("span", { class: "x-rx-sp" }), fsum, freset);
  gbox.append(gl, selLab, gwait, gcard, cap, tools, gkey, gband);
  new ResizeObserver(() => gbox.style.setProperty("--bandh", gband.offsetHeight + "px")).observe(gband);
  const keyFlow = h("div", { class: "x-rx-legend", "aria-live": "polite" });
  const stage = h("div", { class: "x-rx-stage" }, gbox, pwrap, sheet, keyFlow, live, toast);

  // ---- the table (C3)
  const total = h("span", { class: "x-rx-badge" });
  const groupSeg = h("div", { class: "x-rx-seg", role: "group", "aria-label": "Group the list by" });
  for (const [v, lg, sh] of [["recency", "When"], ["type", "Object type", "Type"], ["how", "How it came down", "How"]]) {
    groupSeg.append(h("button", { type: "button", "data-v": v, "aria-pressed": String(S.group === v),
      onclick: () => { S.group = v; groupSeg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === v))); renderList(); } }, lab2(lg, sh)));
  }
  const bandScope = h("span", { class: "x-rx-bscope" });
  const bandHead = h("div", { class: "x-rx-band-head" }, h("h2", { text: "Re-entries" }), total, bandScope, h("span", { class: "x-rx-band-note", text: "newest first" }),
    h("span", { class: "x-rx-sp" }), h("div", { class: "x-rx-bctl" }, h("span", { class: "x-rx-fl", text: "Group by" }), groupSeg));
  const colhead = h("div", { class: "x-rx-colhead", "aria-hidden": "true" });
  const body = h("div");
  const band = h("section", { class: "x-rx-band", "aria-label": "Re-entries, newest first" }, bandHead, colhead, body,
    h("p", { class: "x-rx-bandfoot" }, h("span", { class: "x-rx-unsure", text: "?" }), " GCAT marks the date or place as uncertain. Objects that have come down are not in the tracker."));
  root.append(stage, band);

  // ---- the globe (Cesium); the page works without it
  const G = makeGlobe();
  const ro = new ResizeObserver(() => { cancelAnimationFrame(ro.raf); ro.raf = requestAnimationFrame(fit); });
  ro.observe(root);

  function fit() {
    slot.replaceChildren(fgroups); fgroups.classList.remove("x-rx-in-sheet");
    const phone = narrow();
    root.classList.toggle("x-rx-ph", phone);
    if (phone) { keyFlow.prepend(colourSeg); } else if (!gkey.contains(colourSeg)) { gkey.querySelector(".x-rx-krow").append(colourSeg); }
    // the band's layouts, roomiest first: one line; the summary on a second line; the Filters button and its sheet.
    // A label never shrinks, wraps or overlaps (the buttons are as wide as their labels), so "too wide" is measurable.
    gband.classList.remove("x-rx-b2");
    update();   // the summary text for this width first: the layout is measured with it
    let cmp = phone || overBand();
    if (cmp && !phone) { gband.classList.add("x-rx-b2"); cmp = overBand(); if (cmp) gband.classList.remove("x-rx-b2"); }
    if (cmp) { slot.replaceChildren(fchip); fgroups.classList.add("x-rx-in-sheet"); sheet.append(fgroups); } else setSheet(false);
    root.classList.toggle("x-rx-fcompact", cmp);
    fitSummary();
    syncF(); renderKey();
  }
  const overBand = () => gband.scrollWidth > gband.clientWidth + 1 || slot.scrollWidth > slot.clientWidth + 1;
  // the summary (and Reset) on a line of their own only when the first line is too short; the filters stay put, so
  // this runs again whenever the summary's text changes (update)
  function fitSummary() { gband.classList.remove("x-rx-b2"); if (overBand()) gband.classList.add("x-rx-b2"); }
  const narrow = () => root.clientWidth > 0 && root.clientWidth <= 560;
  const cardMode = () => narrow() ? "P" : "L";

  function syncF() {
    for (const Gr of FG) for (const { btns } of segs[Gr.g] || []) for (const [k] of Gr.items) {
      const b = btns[k], on = F[Gr.g].has(k), n = RECS.filter((r) => match(r, Gr.g) && Gr.key(r) === k).length;
      b.setAttribute("aria-pressed", String(on)); b.querySelector(".x-rx-fcn").textContent = fmt(n); b.classList.toggle("x-rx-zero", n === 0);
      b.style.setProperty("--dot", F.colour === Gr.mode ? Gr.col(k) : "var(--muted)");
      b.title = `${on ? "Shown" : "Hidden"}: ${fmt(n)} with the other filters. Tap to ${on ? "hide" : "show"}.`;
    }
    const nSL = RECS.filter((r) => match(r, "sl") && r.family === SL).length;
    for (const pair of slSegs) {
      for (const b of pair.querySelectorAll("button")) b.setAttribute("aria-pressed", String((b.dataset.k === "sl") === F.sl));
      pair.parentElement.querySelector(".x-rx-fcn").textContent = fmt(nSL);
      pair.title = `${SL} satellites ${F.sl ? "shown" : "hidden"}: ${fmt(nSL)} with the other filters.`;
    }
    const off = FG.reduce((a, Gr) => a + Gr.items.length - F[Gr.g].size, 0) + (F.sl ? 0 : 1);
    fchip.querySelector(".x-rx-fcs").textContent = off ? `${off} hidden` : "All shown"; fchip.classList.toggle("x-rx-on", !!off);
    const on = active(); freset.classList.toggle("x-rx-on", on); freset.tabIndex = on ? 0 : -1;
    if (on) freset.removeAttribute("aria-hidden"); else freset.setAttribute("aria-hidden", "true");
  }
  function update() {
    rows = RECS.filter((r) => match(r));   // newest first, as the page gives them
    const placed = rows.filter((r) => r.placed);
    G.setShown(new Set(placed.map((r) => r.i)));
    if (S.sel && !rows.includes(S.sel)) G.select(null);
    const on = active(), phone = narrow();
    capN.textContent = phone ? `${fmt(placed.length)} of ${fmt(rows.length)} placed` : `${fmt(placed.length)} of ${fmt(rows.length)} ${rows.length === 1 ? "has" : "have"} a recorded place`;
    total.textContent = fmt(rows.length);
    fsum.replaceChildren(...(rows.length === 0 ? [h("strong", { text: "No re-entries match" }), h("span", { class: "x-rx-sep", text: " · " }), h("button", { type: "button", class: "x-rx-linkbtn", onclick: resetF }, "reset")]
      : phone ? [h("strong", { text: on ? `${fmt(rows.length)} of ${fmt(RECS.length)}` : `All ${fmt(RECS.length)}` }), h("span", { text: ` · ${fmt(placed.length)} on the globe` })]
      : [h("strong", { text: on ? `${fmt(rows.length)} of ${fmt(RECS.length)} re-entries` : `All ${fmt(RECS.length)} re-entries` }), h("span", { class: "x-rx-sep", text: " · " }), h("span", { text: `${plural(placed.length, "place")} on the globe` })]));
    bandScope.replaceChildren(...(on ? [scopeChip()] : []));
    S0.shown = placed.length; S0.matching = rows.length;
    syncF(); renderKey(); renderList(); fitSummary();
  }
  const scopeText = () => [...FG.map((Gr) => F[Gr.g].size === Gr.items.length ? null : Gr.items.filter(([k]) => F[Gr.g].has(k)).map((i) => i[1]).join(", ")), F.sl ? null : `without ${SL}`].filter(Boolean).join(" · ");
  const scopeChip = () => { const t = scopeText(); return h("span", { class: "x-rx-scope", title: "These filters apply to the globe and the table" },
    h("span", { class: "x-rx-scope-t", text: t }), h("button", { type: "button", class: "x-rx-linkbtn", "aria-label": `Reset filters: ${t}`, onclick: resetF }, "Reset")); };
  function renderKey() {
    const placed = rows.filter((r) => r.placed);
    const items = F.colour === "type" ? FG[0].items.map(([k]) => [TYPE[k] ? TYPE[k][1] : "Unknown", FG[0].col(k), placed.filter((r) => tKey(r) === k).length])
      : FG[1].items.map(([k]) => [HOW[k] ? HOW[k][0] : "Other", FG[1].col(k), placed.filter((r) => hKey(r) === k).length]);
    const ramp = () => h("span", {}, h("span", { class: "x-rx-ramp", "aria-hidden": "true" }, ...[0, 30, 120, 365].map((d) => h("i", { style: `opacity:${ALPHA({ date: shiftDay(d) + "T00:00" })}` }))), "Fainter = longer ago");
    const ring = () => h("span", {}, h("i", { class: "x-rx-ring" }), "Uncertain place");
    gkeyDyn.replaceChildren(h("div", { class: "x-rx-sws" }, ...items.map(([t, c]) => h("span", {}, h("i", { class: "x-rx-sw", style: `background:${c}` }), t))),
      h("div", { class: "x-rx-sws" }, ramp(), ring()));
    if (narrow()) {
      keyFlow.replaceChildren(colourSeg, ...items.map(([t, c, n]) => h("span", {}, h("i", { class: "x-rx-sw", style: `background:${c}` }), `${t} ${fmt(n)}`)), ramp(), ring());
    } else keyFlow.replaceChildren();
  }

  // ---- the laptop card, in the globe's top-left corner
  const detailRows = (r) => h("dl", {},
    h("dt", { text: "Came down" }), h("dd", {}, dateText(r), (r.prec || "").endsWith("?") ? h("span", { class: "x-rx-unsure", title: "GCAT marks this date as uncertain", text: " ?" }) : null),
    h("dt", { text: "Type" }), h("dd", { text: typeName(r) }),
    h("dt", { text: "How" }), h("dd", { text: howName(r) }),
    h("dt", { text: "Time in orbit" }), h("dd", { text: spanText(r.days) }),
    h("dt", { text: "Place" }), h("dd", {}, r.placed ? placeText(r) : "Not recorded", r.unsure ? h("span", { class: "x-rx-unsure", title: "GCAT marks this place as uncertain", text: " ?" }) : null));
  const idsEl = (r, col) => h("div", { class: "x-rx-ids" }, h("i", { class: "x-rx-sw", style: `background:${col}` }),
    [r.cospar ? `COSPAR ${r.cospar}` : null, r.satcat ? `SATCAT ${r.satcat}` : null].filter(Boolean).join(" · "));
  function showCard(r, here) {
    const mode = cardMode();
    if (!r) { gcard.hidden = true; gcard.replaceChildren(); closePanel(mode !== "P"); return; }
    here = here && here.length ? here : [r]; const at = Math.max(0, here.indexOf(r));
    const col = COLOUR[F.colour](r);
    if (mode === "P") { gcard.hidden = true; gcard.replaceChildren(); panelCard(r, here, at, col); return; }
    closePanel(true);
    const parts = [h("div", { class: "x-rx-hd" }, h("h3", { text: r.name }), h("button", { type: "button", class: "x-rx-x", "aria-label": "Close the card", title: "Close (Esc)", onclick: () => { G.select(null); gl.focus(); } }, "×")),
      idsEl(r, col), detailRows(r)];
    if (here.length > 1) {
      const step = (d) => { const n = here[at + d]; if (n) { stepping = true; G.select(n, false, here); stepping = false; gcard.querySelector(d < 0 ? ".x-rx-prev" : ".x-rx-next")?.focus(); } };
      parts.push(h("div", { class: "x-rx-here" }, h("span", { text: `${at + 1} of ${here.length} recorded at this spot` }),
        h("button", { type: "button", class: "x-rx-prev", "aria-label": "Previous at this spot", disabled: at === 0 ? true : null, onclick: () => step(-1) }, "‹"),
        h("button", { type: "button", class: "x-rx-next", "aria-label": "Next at this spot", disabled: at === here.length - 1 ? true : null, onclick: () => step(1) }, "›")));
    }
    parts.push(h("div", { class: "x-rx-acts" }, h("button", { type: "button", class: "x-rx-linkbtn", text: "Show in the list", onclick: () => revealRow(r) }), h("span", { text: "Source: GCAT (J. McDowell)" })),
      h("div", { class: "x-rx-acts x-rx-fn2" }, h("span", { text: "The place is a point on the way down, to the nearest degree, not where pieces landed." })));
    gcard.replaceChildren(...parts); gcard.hidden = false;
  }

  // ---- the phone panel (P4): nothing until something is picked; then a peek bar 4 px under the globe that opens upwards
  const GAP = 4;
  const ghost = () => performance.now() - (G.lastTap || 0) < 450;   // the selecting tap's own follow-up click
  const setLift = (px) => { gbox.style.setProperty("--lift", px + "px"); stage.classList.toggle("x-rx-pp-open", px > 0); };
  function panelCard(r, here, at, col) {
    clearTimeout(closePanel.t);
    const close = () => { if (ghost()) return; G.select(null); gl.focus(); };
    const xBtn = () => h("button", { type: "button", class: "x-rx-x", "aria-label": "Close the card", title: "Close (Esc)", onclick: close }, "×");
    const step = (d) => { if (ghost()) return; const n = here[at + d]; if (n) { stepping = true; G.select(n, false, here); stepping = false; ppan.querySelector(d < 0 ? ".x-rx-prev" : ".x-rx-next")?.focus(); } };
    const stepper = () => here.length < 2 ? null : h("div", { class: "x-rx-here", role: "group", "aria-label": "Objects recorded at this spot" },
      h("span", { text: `${at + 1} of ${here.length} recorded at this spot` }),
      h("button", { type: "button", class: "x-rx-prev", "aria-label": "Previous at this spot", disabled: at === 0 ? true : null, onclick: () => step(-1) }, "‹"),
      h("button", { type: "button", class: "x-rx-next", "aria-label": "Next at this spot", disabled: at === here.length - 1 ? true : null, onclick: () => step(1) }, "›"));
    const acts = () => h("div", { class: "x-rx-acts" }, h("button", { type: "button", class: "x-rx-linkbtn", text: "Show in the list", onclick: () => { if (!ghost()) revealRow(r); } }), h("span", { text: "Source: GCAT" }));
    const toggle = (open) => { if (ghost()) return; S.pcOpen = open; panelCard(r, here, at, col); ppan.querySelector(open ? ".x-rx-mini" : ".x-rx-peekbtn")?.focus();
      live.textContent = open ? `Details of ${r.name} shown` : `Details of ${r.name} folded`; };
    const peek = () => [h("div", { class: "x-rx-peek" },
      h("button", { type: "button", class: "x-rx-peekbtn", "aria-expanded": "false", "aria-controls": ppan.id, "aria-label": `${r.name}, ${shortDate(r)}, ${typeName(r)}. Show its details`, onclick: () => toggle(true) },
        h("i", { class: "x-rx-sw", style: `background:${col}` }), h("span", { class: "x-rx-pt" }, h("b", { text: r.name }), h("span", { class: "x-rx-pd", text: `${shortDate(r)} · ${typeName(r)}` })),
        h("span", { class: "x-rx-chev", "aria-hidden": "true" }, icon("up"))), xBtn()), here.length > 1 ? h("div", { class: "x-rx-peek2" }, stepper()) : null].filter(Boolean);
    const full = () => [h("span", { class: "x-rx-grab", "aria-hidden": "true" }),
      h("div", { class: "x-rx-hd" }, h("h3", { text: r.name }), h("button", { type: "button", class: "x-rx-mini", "aria-expanded": "true", "aria-controls": ppan.id, "aria-label": "Fold the details", title: "Fold", onclick: () => toggle(false) }, icon("down")), xBtn()),
      idsEl(r, col), detailRows(r), stepper(), acts()].filter(Boolean);
    const shown = !pwrap.hidden && pwrap.classList.contains("x-rx-on");
    const fromH = shown ? ppan.offsetHeight : 0;
    pwrap.hidden = false;
    ppan.style.transition = "none"; ppan.style.height = "auto"; ppan.className = "x-rx-gcard x-rx-pc1 x-rx-ppan";
    ppan.replaceChildren(...peek());
    const hC = ppan.offsetHeight;
    let hT = hC;
    if (S.pcOpen) { ppan.classList.add("x-rx-open"); ppan.replaceChildren(...full()); hT = Math.min(ppan.offsetHeight, hC + GAP + Math.round(gbox.clientHeight * 0.58)); }
    S.panel = { hC, hT };
    ppan.style.height = (shown ? fromH : hC) + "px";
    if (!shown) { pwrap.style.height = "0px"; pwrap.classList.remove("x-rx-on"); }
    void ppan.offsetHeight;
    ppan.style.transition = ""; ppan.style.height = hT + "px";
    pwrap.classList.add("x-rx-on"); pwrap.style.height = hC + "px";
    setLift(S.pcOpen ? Math.max(0, hT - hC - GAP) : 0);
    clearTimeout(panelCard.t);
    if (S.pcOpen) pwrap.classList.add("x-rx-up");
    else if (pwrap.classList.contains("x-rx-up")) panelCard.t = setTimeout(() => { if (!S.pcOpen) pwrap.classList.remove("x-rx-up"); }, reduced() ? 0 : 240);
    setTimeout(() => G.keepVisible(r), reduced() ? 0 : 260);
  }
  function closePanel(instant) {
    if (pwrap.hidden) return;
    S.pcOpen = false; S.panel = null; clearTimeout(panelCard.t); setLift(0);
    pwrap.classList.remove("x-rx-on", "x-rx-up"); pwrap.style.height = "0px";
    clearTimeout(closePanel.t);
    const done = () => { if (!pwrap.classList.contains("x-rx-on")) { pwrap.hidden = true; ppan.replaceChildren(); ppan.removeAttribute("style"); } };
    if (instant || reduced()) done(); else closePanel.t = setTimeout(done, 260);
  }
  for (const e of [gcard, ppan]) e.addEventListener("keydown", (ev) => { if (ev.key === "Escape") { G.select(null); gl.focus(); } });
  gl.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && S.sel) G.select(null); });
  const onEsc = (ev) => { if (ev.key === "Escape" && S.sel && !root.contains(document.activeElement)) G.select(null); };
  document.addEventListener("keydown", onEsc);

  // ---- the table
  const COLS = ["date", "name", "type", "how", "orb", "place"];
  const COLNAME = { date: "Came down (UTC)", name: "Object", type: "Type", how: "How", orb: "Time in orbit", place: "Place" };
  const hideCol = () => S.group === "type" ? "type" : S.group === "how" ? "how" : null;
  function groupsBy(mode, list) {
    if (mode === "type") {
      return [["P", "Payloads", "satellites and other spacecraft"], ["R", "Rocket bodies", "spent upper stages"], ["D", "Debris", "fragments and parts"], ["?", "Unknown", "type not recorded"]]
        .map(([k, label, sub]) => ({ key: "t" + k, label, sub, recs: list.filter((r) => tKey(r) === k), open: true })).filter((g) => g.recs.length);
    }
    if (mode === "how") {
      return [["R", "Re-entered", "destroyed in the atmosphere after natural decay"], ["D", "Deorbited", "brought down on purpose"], ["L", "Landed", "came down intact, such as a capsule"], ["?", "Other", "class not recorded"]]
        .map(([k, label, sub]) => ({ key: "h" + k, label, sub, recs: list.filter((r) => hKey(r) === k), open: true })).filter((g) => g.recs.length);
    }
    const out = [
      { key: "d0", label: "Today", sub: dShort(shiftDay(0)), test: (a) => a === 0, open: true },
      { key: "d7", label: "Earlier this week", sub: `${dShort(shiftDay(6))} to ${dShort(shiftDay(1))}`, test: (a) => a >= 1 && a <= 6, open: true },
      { key: "d30", label: "Earlier this month", sub: `${dShort(shiftDay(29))} to ${dShort(shiftDay(7))}`, test: (a) => a >= 7 && a <= 29, open: true }];
    out.forEach((g) => { g.recs = list.filter((r) => g.test(ageDays(r))); });
    const months = new Map(), lastOld = shiftDay(30);
    for (const r of list.filter((x) => ageDays(x) >= 30)) { const k = r.date.slice(0, 7); if (!months.has(k)) months.set(k, []); months.get(k).push(r); }
    for (const [k, recs] of months) { const [y, mo] = k.split("-").map(Number);
      out.push({ key: "m" + k, label: `${MONTHS[mo - 1]} ${y}`, sub: lastOld.slice(0, 7) === k ? `to ${dShort(lastOld)}` : "", recs, open: false }); }
    // with nothing in the last 30 days (GCAT's records can lag), the newest month starts open
    const firstMonth = out.find((g) => g.recs.length && g.key[0] === "m");
    if (firstMonth && !out.some((g) => g.recs.length && g.key[0] === "d")) firstMonth.open = true;
    return out.filter((g) => g.recs.length);
  }
  function cell(c, r) {
    if (c === "name") return h("span", { class: "x-rx-c-name", title: r.name }, h("i", { class: "x-rx-sw", style: `background:${COLOUR[F.colour](r)}` }), h("em", { text: r.name }));
    if (c === "date") { const un = (r.prec || "").endsWith("?");
      return h("span", { class: "x-rx-c-date", title: un ? "GCAT marks this date as uncertain" : null }, shortDate(r), un ? h("span", { class: "x-rx-unsure", text: " ?" }) : null); }
    if (c === "type") return h("span", { class: "x-rx-c-type x-rx-mut", text: typeName(r) });
    if (c === "how") return h("span", { class: "x-rx-c-how x-rx-mut", text: howName(r) });
    if (c === "orb") return h("span", { class: "x-rx-c-orb", text: spanText(r.days) });
    return r.placed ? h("span", { class: "x-rx-c-place", text: placeText(r) + (r.unsure ? " ?" : "") }) : h("span", { class: "x-rx-c-place x-rx-none", text: "No place" });
  }
  function rowEl(r, g) {
    const meta = [g.key[0] === "t" ? null : typeName(r), g.key[0] === "h" ? null : howName(r), r.placed ? placeText(r) : "no place recorded"].filter(Boolean).join(" · ");
    const b = h("button", { type: "button", class: "x-rx-row", "aria-current": r === S.sel ? "true" : null, title: r.placed ? "Show it on the globe" : "No place recorded: the card opens without a mark",
      onclick: () => { if (r.placed) G.select(r, true); else { G.select(null); S.sel = r; showCard(r); markRow(r); }
        (cardMode() === "P" ? stage : gbox).scrollIntoView({ block: "nearest", behavior: reduced() ? "auto" : "smooth" }); } },
      ...COLS.filter((c) => c !== hideCol()).map((c) => cell(c, r)), h("span", { class: "x-rx-c-meta", text: meta }));
    b._rec = r; return h("li", {}, b);
  }
  function renderList() {
    const groups = groupsBy(S.group, rows);
    band.dataset.hide = hideCol() || "";
    colhead.replaceChildren(...COLS.filter((c) => c !== hideCol()).map((c) => h("span", { class: "x-rx-c-" + c, text: COLNAME[c] })));
    if (!groups.length) { body.replaceChildren(h("p", { class: "x-rx-empty" }, "No re-entries match these filters. Turn one back on, or ", h("button", { type: "button", class: "x-rx-linkbtn", onclick: resetF }, "reset them"), ".")); return; }
    body.replaceChildren(...groups.map((g) => {
      const open = S.open[g.key] !== undefined ? S.open[g.key] : g.open;
      const lim = S.limit[g.key] || FOLD;
      const list = h("ul", { class: "x-rx-rows-l", hidden: open ? null : true, id: `${uid}-${g.key}` });
      if (open) list.append(...g.recs.slice(0, lim).map((r) => rowEl(r, g)));
      const hd = h("button", { type: "button", class: "x-rx-ghd", "aria-expanded": String(open), "aria-controls": list.id, onclick: () => { S.open[g.key] = !open; renderList(); } },
        h("span", { class: "x-rx-chev2", "aria-hidden": "true", text: open ? "▾" : "▸" }), h("b", { text: g.label }), g.sub ? h("span", { class: "x-rx-gsub", text: g.sub }) : null, h("span", { class: "x-rx-badge", text: fmt(g.recs.length) }));
      const foot = h("div", { class: "x-rx-gfoot", hidden: (!open || g.recs.length <= FOLD) ? true : null },
        lim < g.recs.length ? h("button", { type: "button", class: "x-rx-btn", onclick: () => { S.limit[g.key] = g.recs.length; renderList(); } }, `Show all ${fmt(g.recs.length)}`)
          : h("button", { type: "button", class: "x-rx-btn", onclick: () => { S.limit[g.key] = FOLD; renderList(); } }, `Show the first ${FOLD}`));
      return h("div", { class: "x-rx-grp" }, hd, list, foot);
    }));
    markRow(S.sel);
  }
  function markRow(r) { body.querySelectorAll(".x-rx-row").forEach((b) => { if (b._rec === r) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); }); }
  function revealRow(r) {
    const g = groupsBy(S.group, rows).find((x) => x.recs.includes(r)); if (!g) return;
    S.open[g.key] = true; if (g.recs.indexOf(r) >= (S.limit[g.key] || FOLD)) S.limit[g.key] = g.recs.length;
    renderList(); const b = Array.from(body.querySelectorAll(".x-rx-row")).find((x) => x._rec === r);
    if (b) { b.scrollIntoView({ block: "center", behavior: reduced() ? "auto" : "smooth" }); b.focus({ preventScroll: true }); }
  }

  // ---- selection, shared by marks and rows
  function onSelect(r, here) {
    if (!stepping) S.pcOpen = false;
    S.sel = r; S.here = here; S0.selected = r ? r.name : null;
    showCard(r, here); markRow(r); if (r && window.sattrackDid) window.sattrackDid("reentry_opened");
    live.textContent = r ? `Selected ${r.name}, came down ${dateText(r)}${here && here.length > 1 ? `, ${here.indexOf(r) + 1} of ${here.length} recorded at this spot` : ""}.` : "";
  }

  // ---- the globe
  function makeGlobe() {
    const api = { ready: false, lastTap: 0, shown: new Set(RECS.filter((r) => r.placed).map((r) => r.i)), spin: !reduced(),
      select(r, fly, here) { onSelect(r, here || (r ? [r] : null)); api.mark && api.mark(r, fly); },
      setShown(set) { api.shown = set; api.apply && api.apply(); }, recolour() { api.apply && api.apply(); },
      zoom(d) { api.zoomBy && api.zoomBy(d); }, home(s) { api.goHome && api.goHome(s); }, keepVisible(r) { api.keep && api.keep(r); } };
    const setSpinUI = (on) => { spinBtn.setAttribute("aria-pressed", String(on)); spinBtn.replaceChildren(icon(on ? "pause" : "play"));
      spinBtn.title = on ? "Pause the turning globe" : "Turn the globe slowly"; spinBtn.setAttribute("aria-label", on ? "Pause" : "Turn"); };
    setSpinUI(api.spin);
    spinBtn.addEventListener("click", () => { api.spin = !api.spin; setSpinUI(api.spin); api.kick && api.kick(); });
    api.stopSpin = () => { if (api.spin) { api.spin = false; setSpinUI(false); } };
    if (!hasWebGL()) { gwait.textContent = "This browser can't draw the globe (it needs WebGL). The list below has the same objects."; S0.error = "no WebGL"; return api; }
    startCesium(api).catch((e) => { S0.error = String(e); gwait.textContent = "The globe could not load. The list below has the same objects."; gwait.hidden = false; });
    return api;
  }

  async function startCesium(api) {
    const base = root.dataset.cesium;
    if (!base) throw new Error("no Cesium address");
    window.CESIUM_BASE_URL = base;
    if (!document.getElementById("sattrack-cesium-css")) {
      document.head.append(Object.assign(document.createElement("link"), { id: "sattrack-cesium-css", rel: "stylesheet", href: `${base}Widgets/CesiumWidget/CesiumWidget.css` }));
    }
    const C = await import(`${base}index.js`);
    if (!root.isConnected) return;
    const widget = new C.CesiumWidget(gl, {
      baseLayer: C.ImageryLayer.fromProviderAsync(C.TileMapServiceImageryProvider.fromUrl(C.buildModuleUrl("Assets/Textures/NaturalEarthII"))),
      skyBox: false, creditContainer: document.createElement("div"), shouldAnimate: false, showRenderLoopErrors: false, msaaSamples: 1,
    });
    const scene = widget.scene, camera = scene.camera;
    scene.requestRenderMode = true;
    scene.maximumRenderTimeChange = Infinity;
    scene.globe.baseColor = C.Color.fromCssColorString(token("--st-globe-base", "#0c1016"));
    scene.globe.showGroundAtmosphere = false;
    if (scene.skyAtmosphere) scene.skyAtmosphere.show = false;
    const darken = (layer) => Object.assign(layer, EARTH_LOOK);
    for (let i = 0; i < scene.imageryLayers.length; i++) darken(scene.imageryLayers.get(i));
    scene.imageryLayers.layerAdded.addEventListener(darken);
    widget.clock.currentTime = C.JulianDate.fromDate(new Date());
    scene.globe.enableLighting = true;
    scene.globe.lightingFadeOutDistance = -NIGHT_SHADE * 1e13;
    scene.globe.lightingFadeInDistance = (1 - NIGHT_SHADE) * 1e13;
    try {
      const small = Math.min(window.innerWidth || Infinity, (window.screen && window.screen.width) || Infinity) < 768;
      const face = (f) => `${SKY_URL}${small ? "nasa-1k" : "nasa-2k"}/${f}.jpg`;
      scene.skyBox = new C.SkyBox({ sources: { positiveX: face("px"), negativeX: face("mx"), positiveY: face("py"), negativeY: face("my"), positiveZ: face("pz"), negativeZ: face("mz") } });
      scene.sun = new C.Sun();
      scene.postProcessStages.add(new C.PostProcessStage({ name: "sattrack_rim", fragmentShader: RIM_SHADER, uniforms: {
        metresPerPixel: () => 2 * C.Cartesian3.magnitude(camera.positionWC) * Math.tan((camera.frustum.fovy || 1) / 2) / (scene.canvas.clientHeight || 1) } }));
    } catch (e) { S0.lookError = String(e); }
    // as on the tracker: drag turns, the wheel and a pinch zoom; north stays up (no tilt, no look)
    const ctl = scene.screenSpaceCameraController;
    ctl.enableTilt = false; ctl.enableLook = false; ctl.enableTranslate = false;
    ctl.minimumZoomDistance = 4e5; ctl.maximumZoomDistance = 6e7;

    // ---- the marks: one small point per place, oldest drawn first so the newest sit on top
    const points = scene.primitives.add(new C.PointPrimitiveCollection());
    const labels = scene.primitives.add(new C.LabelCollection());
    const dark = C.Color.fromCssColorString("#05070c");
    const order = RECS.filter((r) => r.placed).slice().reverse();
    const P = new Map();
    for (const r of order) {
      const pos = C.Cartesian3.fromDegrees(r.lon, r.lat, MARK_KM * 1000);
      const pt = points.add({ position: pos, id: r.i, pixelSize: 7 });
      const lb = labels.add({ position: pos, text: r.name, show: false, font: "600 11px 'IBM Plex Sans', system-ui, sans-serif",
        fillColor: C.Color.fromCssColorString("#eef2f6"), showBackground: true, backgroundColor: C.Color.fromCssColorString("rgba(11,14,19,0.8)"),
        backgroundPadding: new C.Cartesian2(5, 3), horizontalOrigin: C.HorizontalOrigin.LEFT, verticalOrigin: C.VerticalOrigin.CENTER,
        disableDepthTestDistance: Number.POSITIVE_INFINITY });
      P.set(r.i, { r, pt, lb, pos, w: Math.ceil(r.name.length * 6.1) + 10 });
    }
    S0.marks = P.size;
    const styleMark = (m) => {
      const r = m.r, sel = S.sel === r, col = C.Color.fromCssColorString(COLOUR[F.colour](r)), a = ALPHA(r);
      m.pt.show = api.shown.has(r.i);
      if (sel) { m.pt.pixelSize = 13; m.pt.color = col; m.pt.outlineColor = C.Color.WHITE; m.pt.outlineWidth = 2.5; return; }
      m.pt.pixelSize = r.unsure ? 7 : 7;
      if (r.unsure) { m.pt.color = col.withAlpha(0.06); m.pt.outlineColor = col.withAlpha(a); m.pt.outlineWidth = 1.6; }
      else { m.pt.color = col.withAlpha(a); m.pt.outlineColor = dark.withAlpha(0.25 + 0.4 * a); m.pt.outlineWidth = 0.8; }
    };
    api.apply = () => { for (const m of P.values()) styleMark(m); api.labelsDirty = true; scene.requestRender(); };
    api.apply();

    // ---- names: the selected place, then the newest; more as you zoom in; never overlapping (screen-space check)
    const winPos = (pos) => C.SceneTransforms.worldToWindowCoordinates(scene, pos);
    const facing = (pos) => { const n = C.Cartesian3.normalize(pos, new C.Cartesian3()), c = C.Cartesian3.normalize(camera.positionWC, new C.Cartesian3());
      return C.Cartesian3.dot(n, c) > 6371000 / C.Cartesian3.magnitude(camera.positionWC) + 0.02; };
    const rectIn = (el) => { if (!el.offsetParent || getComputedStyle(el).visibility === "hidden") return null; const a = el.getBoundingClientRect(), b = gl.getBoundingClientRect();
      return { x0: a.left - b.left - 4, y0: a.top - b.top - 4, x1: a.right - b.left + 4, y1: a.bottom - b.top + 4 }; };
    function placeLabels() {
      api.labelsDirty = false; api.selM = null;
      const W = gl.clientWidth, H = gl.clientHeight, zk = farNow() / dist();   // 1 at the opening view
      const boxes = [cap, tools, gkey, gband, gcard].map(rectIn).filter(Boolean);
      const fits = (b) => b.x0 >= 2 && b.y0 >= 2 && b.x1 <= W - 2 && b.y1 <= H - 2 && !boxes.some((o) => b.x0 < o.x1 && b.x1 > o.x0 && b.y0 < o.y1 && b.y1 > o.y0);
      const maxLab = zk < 1.5 ? 4 : zk < 3 ? 10 : 24;
      const cand = [];
      for (const m of P.values()) { m.lb.show = false; if (!m.pt.show || !facing(m.pos)) continue; const p = winPos(m.pos); if (p && p.x > -10 && p.y > -10 && p.x < W + 10 && p.y < H + 10) cand.push({ m, p }); }
      api.drawn = cand;
      cand.sort((a, b) => (b.m.r === S.sel) - (a.m.r === S.sel) || (b.m.r.date > a.m.r.date ? 1 : b.m.r.date < a.m.r.date ? -1 : 0));
      let n = 0; const seen = new Set();
      for (const { m, p } of cand) {
        const sel = m.r === S.sel;
        if (n >= maxLab && !sel) break;
        const key = Math.round(p.x / 4) + "," + Math.round(p.y / 4); if (seen.has(key) && !sel) continue; seen.add(key);
        if (sel && selLab.textContent !== m.r.name) selLab.textContent = m.r.name;
        const w = sel ? (selLab.hidden = false, selLab.offsetWidth) : m.w, hh = sel ? Math.ceil(selLab.offsetHeight / 2) : 9, gap = sel ? 13 : 10;
        for (const [ox, oy] of [[gap, 0], [-gap - w, 0], [-w / 2, -16 - hh + 9], [-w / 2, 16 + hh - 9]]) {
          const b = { x0: p.x + ox, y0: p.y + oy - hh, x1: p.x + ox + w, y1: p.y + oy + hh };
          if (fits(b) || sel) {
            boxes.push(b); n += 1;
            if (sel) { api.selM = m; api.selOff = [ox, oy - hh]; }
            else { m.lb.show = true; m.lb.pixelOffset = new C.Cartesian2(ox + 5, oy); }
            break;
          }
        }
      }
      S0.labels = n; S0.visible = cand.length;
      placeSel();
    }
    // every frame: the selected name rides on its mark (the canvas names are re-placed only after the view settles)
    function placeSel() {
      const m = api.selM, p = m && S.sel === m.r && m.pt.show && facing(m.pos) ? winPos(m.pos) : null;
      if (!p) { if (!selLab.hidden) selLab.hidden = true; return; }
      selLab.hidden = false;
      selLab.style.transform = `translate(${Math.round(p.x + api.selOff[0])}px, ${Math.round(p.y + api.selOff[1])}px)`;
    }

    // ---- the view: north up, looking straight down; a known place for the opening view (home_place.js)
    const farNow = () => {
      const w = scene.canvas.clientWidth || 1, hh = scene.canvas.clientHeight || 1;
      const half = Math.atan(Math.tan(Math.PI / 6) * Math.min(w, hh) / Math.max(w, hh));
      return 6378137 / Math.sin(Math.atan(0.8 * Math.tan(half)));
    };
    const dist = () => C.Cartesian3.magnitude(camera.positionWC);
    const viewOver = (lon, lat, distance, heading) => ({ destination: C.Cartesian3.multiplyByScalar(C.Cartesian3.normalize(C.Cartesian3.fromDegrees(lon, lat), new C.Cartesian3()), distance, new C.Cartesian3()),
      orientation: { heading: heading || 0, pitch: -Math.PI / 2, roll: 0 } });
    const lookAt = (lon, lat, seconds, distance, heading) => { camera.cancelFlight(); const v = viewOver(lon, lat, distance || farNow(), heading);
      if (!seconds || reduced()) { camera.setView(v); scene.requestRender(); api.labelsDirty = true; } else camera.flyTo({ ...v, duration: seconds, complete: () => { api.labelsDirty = true; scene.requestRender(); } }); };
    let homeAt = placeNow(), touched = false;
    api.goHome = (s) => lookAt(homeAt ? homeAt.lon : 20, homeAt && Number.isFinite(homeAt.lat) ? homeAt.lat : 15, s);
    api.goHome(0);
    grantedPlace().then((p) => { if (!p || widget.isDestroyed()) return; if (!homeAt || homeAt.source !== "saved") { homeAt = p; if (!touched) api.goHome(0); } });
    api.zoomBy = (d) => { const hgt = Math.max(camera.positionCartographic.height, 1000); if (d > 0) camera.zoomIn(hgt * 0.4); else camera.zoomOut(hgt * 0.4 / 0.6); api.labelsDirty = true; scene.requestRender(); };

    // a place's position for a view straight down from distance D over a point theta away: put the mark at a screen
    // height inside the clear part of the globe (the phone panel may cover the lower part)
    const R = 6371000;
    const offsetFor = (theta, D) => { const phi = Math.atan2(R * Math.sin(theta), D - R * Math.cos(theta)); return Math.tan(phi) / Math.tan((camera.frustum.fovy || 1) / 2) * (gl.clientHeight / 2); };
    const destination = (lat, lon, bearing, theta) => { const p1 = lat * Math.PI / 180, l1 = lon * Math.PI / 180;
      const p2 = Math.asin(Math.sin(p1) * Math.cos(theta) + Math.cos(p1) * Math.sin(theta) * Math.cos(bearing));
      const l2 = l1 + Math.atan2(Math.sin(bearing) * Math.sin(theta) * Math.cos(p1), Math.cos(theta) - Math.sin(p1) * Math.sin(p2));
      return [p2 * 180 / Math.PI, ((l2 * 180 / Math.PI + 540) % 360) - 180]; };
    const bearingTo = (a, b) => { const p1 = a[0] * Math.PI / 180, p2 = b[0] * Math.PI / 180, dl = (b[1] - a[1]) * Math.PI / 180;
      return Math.atan2(Math.sin(dl) * Math.cos(p2), Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl)); };
    // fly so the mark sits dy pixels above the centre of the view (0: centred)
    const flyMark = (r, distance, dy) => {
      let theta = 0;
      if (dy > 0) { let lo = 0, hi = Math.acos(R / distance) * 0.98; for (let i = 0; i < 40; i++) { const mid = (lo + hi) / 2; if (offsetFor(mid, distance) < dy) lo = mid; else hi = mid; } theta = lo; }
      const c = theta ? destination(r.lat, r.lon, Math.PI, theta) : [r.lat, r.lon];
      const heading = theta ? bearingTo(c, [r.lat, r.lon]) : 0;
      lookAt(c[1], c[0], 0.8, distance, heading);
    };
    api.mark = (r, fly) => {
      api.apply();
      if (r && fly && r.placed) { api.stopSpin(); touched = true;
        const d = Math.min(dist(), farNow() * 0.75);
        if (cardMode() === "P") { api.pending = r; flyMark(r, d, 0); } else flyMark(r, d, 0);
      }
    };
    // phones: keep the picked mark in the clear part of the globe, above the open panel and below the top controls
    api.keep = (r) => {
      if (!r || !r.placed || cardMode() !== "P" || S.sel !== r) return;
      const H = gl.clientHeight, W = gl.clientWidth;
      const open = S.pcOpen && S.panel, cover = open ? Math.max(0, S.panel.hT - S.panel.hC - GAP) : 0;
      const top = Math.max(rectIn(cap)?.y1 || 0, rectIn(tools)?.y1 || 0), bottom = H - cover - (rectIn(gband) ? gband.offsetHeight : 0);
      const m = P.get(r.i), p = m && facing(m.pos) ? winPos(m.pos) : null;
      if (p && p.x > 40 && p.x < W - 40 && p.y > top + 18 && p.y < bottom - 18) return;
      api.stopSpin();
      const target = Math.max(top + 26, (top + bottom) / 2);
      flyMark(r, dist(), Math.max(0, H / 2 - target));
    };

    // ---- picking: a click or tap on a mark selects it (with every mark drawn at the same spot)
    const handler = new C.ScreenSpaceEventHandler(scene.canvas);
    const pickAt = (pos) => { const picked = scene.drillPick(pos, 6, 9, 9);
      const hit = picked.find((o) => o && o.collection === points && P.has(o.id) && P.get(o.id).pt.show);
      return hit ? P.get(hit.id) : null; };
    handler.setInputAction((c) => {
      const m = pickAt(c.position);
      if (!m) return;
      api.lastTap = performance.now();
      const p0 = winPos(m.pos);
      const here = (api.drawn || []).filter((d) => p0 && Math.hypot(d.p.x - p0.x, d.p.y - p0.y) <= 3).map((d) => d.m.r);
      if (!here.includes(m.r)) here.push(m.r);
      here.sort((a, b) => b.date > a.date ? 1 : b.date < a.date ? -1 : 0);
      api.stopSpin(); touched = true;
      api.select(here[0], false, here);
    }, C.ScreenSpaceEventType.LEFT_CLICK);
    let hoverT = 0;
    handler.setInputAction((mv) => { if (hoverT) return; hoverT = setTimeout(() => { hoverT = 0; if (widget.isDestroyed()) return;
      scene.canvas.style.cursor = pickAt(mv.endPosition) ? "pointer" : ""; }, 80); }, C.ScreenSpaceEventType.MOUSE_MOVE);
    const touch = () => { touched = true; api.stopSpin(); };
    scene.canvas.addEventListener("pointerdown", touch);
    scene.canvas.addEventListener("wheel", touch, { passive: true });

    // ---- the loop: the slow turn (4 degrees a second), and the names after the view moves
    let last = performance.now(), lastCam = null, lastLab = 0;
    const camKey = () => { const p = camera.positionWC, d = camera.directionWC; return `${p.x.toFixed(0)},${p.y.toFixed(0)},${p.z.toFixed(0)},${d.x.toFixed(4)},${d.y.toFixed(4)}`; };
    const loop = (t) => {
      if (widget.isDestroyed()) return;
      const dt = Math.min(100, t - last); last = t;
      if (api.spin && root.isConnected && !document.hidden) { camera.rotate(C.Cartesian3.UNIT_Z, -dt * 0.004 * Math.PI / 180); scene.requestRender(); }
      const k = camKey();
      if ((k !== lastCam && t - lastLab > 180) || api.labelsDirty) { lastCam = k; lastLab = t; placeLabels(); scene.requestRender(); }
      else if (api.selM || !selLab.hidden) placeSel();
      requestAnimationFrame(loop);
    };
    api.kick = () => scene.requestRender();
    requestAnimationFrame(loop);

    gwait.hidden = true;
    [300, 1000, 2500, 5000, 9000].forEach((ms) => setTimeout(() => { if (!widget.isDestroyed()) { api.labelsDirty = true; scene.requestRender(); } }, ms));
    const gone = setInterval(() => {
      if (root.isConnected) return;
      clearInterval(gone); document.removeEventListener("keydown", onEsc);
      if (!handler.isDestroyed()) handler.destroy();
      if (!widget.isDestroyed()) widget.destroy();
      S0.ready = false;
    }, 1000);
    api.ready = true;
    Object.assign(S0, { ready: true, scene,
      selectIndex: (i) => { const r = RECS[i]; if (r) api.select(r, true); },
      screenOf: (i) => { const m = P.get(i); if (!m || !facing(m.pos)) return null; const w = winPos(m.pos), b = scene.canvas.getBoundingClientRect(); return w ? { x: b.x + w.x, y: b.y + w.y } : null; },
      cameraLonLat: () => { const c = camera.positionCartographic; return { lon: C.Math.toDegrees(c.longitude), lat: C.Math.toDegrees(c.latitude), height: c.height }; },
      spinning: () => api.spin });
  }

  S0.filters = F; S0.toggle = (g, k) => { const Gr = FG.find((x) => x.g === g); if (Gr) toggleF(Gr, k); else if (g === "sl") { F.sl = !F.sl; update(); } };
  S0.rows = () => rows.length; S0.recs = RECS.length;
  fit(); update();
}
