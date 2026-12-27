// Upcoming launches (D-130; owner's picks, 27 Dec 2026): the next 30 days' launches one at a time beside a globe, then the
// later ones by month beside a globe of their own (app/layouts/layout_events.py draws every word).
// The globes turn only when something is pressed. Nothing here moves them from scrolling (owner, 27 Dec 2026: "forces
// animation by scrolling and the user has minimal control over stopping it").
import { StoryGlobe, place } from "./story_globe.js";

const GOLD = "#e2b765", QUIET = "#9fb0c8", PALE = "#cfd9e8", RAD = Math.PI / 180, RE = 6378.137;
const REFRESH_MS = 20_000;
const RING = 42164 / RE, ringAt = (lon) => [RING * Math.cos(lon * RAD), RING * Math.sin(lon * RAD), 0];   // geostationary: over the equator, one lap a day

// One lap of an orbit through the pad, Earth-fixed, from its tilt and height; the climb takes the first 24 degrees
export function orbitFrom([lat, lon], [tilt, height], south, from = 0, to = 360) {
  const lean = Math.max(tilt > 90 ? 180 - tilt : tilt, Math.abs(lat) + 0.01), i = (tilt > 90 ? 180 - lean : lean) * RAD;
  let start = Math.asin(Math.max(-1, Math.min(1, Math.sin(lat * RAD) / Math.sin(i))));
  if (south) start = Math.PI - start;
  const node = lon * RAD - Math.atan2(Math.cos(i) * Math.sin(start), Math.cos(start)), out = [];
  for (let k = from; k <= to; k += 3) {
    const a = start + k * RAD, r = 1 + height / RE * (1 - (1 - Math.min(1, k / 24)) ** 2), x = Math.cos(a), y = Math.sin(a);
    out.push([r * (x * Math.cos(node) - y * Math.cos(i) * Math.sin(node)), r * (x * Math.sin(node) + y * Math.cos(i) * Math.cos(node)), r * y * Math.sin(i)]);
  }
  return out;
}

export function untilWords(ms) {
  const s = Math.max(0, Math.floor(ms / 1000)), d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  return s === 0 ? "Lift-off time has passed" : d ? `In ${d} day${d > 1 ? "s" : ""} ${h} h` : h ? `In ${h} h ${m} min` : `In ${m} min ${s % 60} s`;
}

export function mount(root, config) {
  const all = (s, e = root) => Array.from(e.querySelectorAll(s)), one = (s, e = root) => e.querySelector(s);
  const L = config.launches || {}, wide = matchMedia("(min-width: 768px)");
  const ones = all(".st-la-one"), marks = all(".st-la-mark"), axis = one(".st-la-axis"), months = all(".st-la-month");
  const globes = {}; let current = 0, states = null, worker = null, gone = false;
  const status = { ready: false, error: null, globes, get launch() { return ones[current] ? ones[current].dataset.launch : null; } };
  window.sattrackLaunches = status;
  root.classList.add("is-live");

  // ---- words ----
  const clock = () => all(".st-la-count").forEach((p) => { p.textContent = untilWords(Date.parse(p.dataset.net) - Date.now()); });
  function pick(i) {
    if (!ones[i]) return;
    current = i;
    ones.forEach((a, j) => a.classList.toggle("is-on", j === i));
    marks.forEach((b, j) => b.setAttribute("aria-pressed", String(j === i)));
    one("#launch-prev").disabled = i === 0; one("#launch-next").disabled = i === ones.length - 1;
    fit(); drawNext();
  }
  // Markers keep a finger's width between them. A label gives its rocket, or only its date, where there is room; the chosen one's goes first
  function fit() {
    if (!axis || !marks.length) return;
    axis.inert = !wide.matches;   // on a phone Previous and Next step through the launches; the line shows where you are
    const W = axis.clientWidth, gap = Math.min(wide.matches ? 26 : 10, W / marks.length);
    const x = marks.map((b) => parseFloat(b.dataset.left || (b.dataset.left = b.style.left)) / 100 * W);
    for (let i = 1; i < x.length; i++) x[i] = Math.max(x[i], x[i - 1] + gap);
    for (let i = x.length - 1, most = W; i >= 0; i--) { x[i] = Math.min(x[i], most); most = x[i] - gap; }
    marks.forEach((b, i) => { b.style.left = `${x[i]}px`; b.classList.remove("is-bare", "is-short"); b.style.setProperty("--nudge", "0px"); });
    if (!wide.matches) return;
    const boxes = [], edge = axis.getBoundingClientRect();
    const tryAt = (i) => {
      const r = one(".st-la-label", marks[i]).getBoundingClientRect();
      const nudge = Math.max(edge.left - r.left, 0) - Math.max(r.right - edge.right, 0), l = r.left + nudge, e = r.right + nudge;
      if (boxes.some(([b, c, j]) => j !== i && l < c + 10 && b < e + 10)) return false;
      const old = boxes.findIndex((b) => b[2] === i); if (old >= 0) boxes.splice(old, 1);
      boxes.push([l, e, i]); marks[i].style.setProperty("--nudge", `${nudge}px`);
      return true;
    };
    // every date first, then the rocket names that still fit
    const order = [current, ...marks.keys()].filter((v, k, a) => a.indexOf(v) === k);
    marks.forEach((b, i) => { if (i !== current) b.classList.add("is-short"); });
    for (const i of order) if (!tryAt(i)) marks[i].classList.add("is-bare");
    for (const i of order) if (!marks[i].classList.contains("is-bare") && i !== current) { marks[i].classList.remove("is-short"); if (!tryAt(i)) marks[i].classList.add("is-short"); }
  }
  if (one("#launch-next")) {
    one("#launch-prev").addEventListener("click", () => pick(current - 1));
    one("#launch-next").addEventListener("click", () => pick(current + 1));
  }
  marks.forEach((b, i) => b.addEventListener("click", () => pick(i)));

  // What was pressed stays where it is on screen while things open and close above it
  function steady(el, change) { const y = el.getBoundingClientRect().top; change(); scrollBy({ top: el.getBoundingClientRect().top - y, behavior: "instant" }); }
  const idsIn = (month) => all(".st-la-row", month).map((b) => b.dataset.launch);
  const close = (row) => { row.setAttribute("aria-expanded", "false"); document.getElementById(row.getAttribute("aria-controls")).hidden = true; };
  months.forEach((m) => {
    const head = one("summary", m), more = one(".st-la-all", m);
    head.addEventListener("click", (e) => {
      e.preventDefault(); const open = !m.open;
      steady(head, () => { months.forEach((x) => { x.open = false; }); all(".st-la-row[aria-expanded=true]").forEach(close); m.open = open; });
      drawLater();
    });
    if (more) more.addEventListener("click", () => { const next = one(".is-extra .st-la-row", m); m.classList.add("is-all"); more.hidden = true; if (next) next.focus({ preventScroll: true }); });
    all(".st-la-row", m).forEach((row) => row.addEventListener("click", () => {
      const open = row.getAttribute("aria-expanded") !== "true";
      steady(row, () => { all(".st-la-row[aria-expanded=true]").forEach(close);
        if (open) { row.setAttribute("aria-expanded", "true"); document.getElementById(row.getAttribute("aria-controls")).hidden = false; } });
      drawLater();
    }));
  });

  // ---- globes ----
  const view = (o) => ({ lat: Math.max(-50, Math.min(50, o.at[0] * 0.75)), lon: o.at[1] + (o.south ? -10 : 14), zoom: 1.05 });
  // Far enough out for the whole ring: from high over the pole where there is height for it; on a phone from lower, its near
  // side running off the picture. `low` moves the Earth up as the globe draws back, as the near side takes more room
  function ringView(g, o) {
    const W = g.canvas.clientWidth, H = g.canvas.clientHeight, f = g.room(W, H), side = Math.min(f.x, W - f.x);
    const R = wide.matches ? Math.min(side / 7.4, f.y * 2 / 14.5) : Math.min(side / 6.8, H / 8), zoom = R / f.r;
    g.low = { by: wide.matches ? R * 1.3 : 0, at: zoom };
    return { lat: wide.matches ? 70 : 48, lon: o.at[1] + 10, zoom };
  }
  function scene(id, others) {   // one launch: its site, its climb and the orbit it is likely to reach; the others' sites quiet
    const o = L[id];
    if (!o) return { mode: 1, hot: GOLD };
    const quiet = new Map(others.filter((x) => L[x] && L[x].site !== o.site).map((x) => [L[x].site, L[x].at]));
    const paths = o.orbits.map((q) => orbitFrom(o.at, q, o.south, o.one ? 24 : 0)), climb = o.one && orbitFrom(o.at, o.orbits[0], o.south, 0, 27);
    const ring = o.ring && Array.from({ length: 121 }, (_, i) => ringAt(i * 3)), end = o.at[1] + 150;
    return { mode: 1, hot: GOLD, view: ring ? (g) => ringView(g, o) : view(o), draw(pen) {
      if (ring) { pen.line(ring, { width: 1.8, behind: 0.3 }); pen.mark(ringAt(end), "35,786 km up", null, { colour: PALE }); }
      for (const p of paths) pen.line(p, o.one ? { width: 1.6, strength: 0.75 } : { width: 1.1, strength: 0.55, behind: 0.06 });
      if (climb) pen.line(climb, { width: 3.2, colour: "#ffffff" });
      for (const at of quiet.values()) pen.mark(place(...at), null, null, { colour: QUIET });
      pen.mark(place(...o.at), o.name, o.note);
    } };
  }
  function sites(ids, colour) {   // a month's launch sites, the busiest named
    const by = new Map();
    for (const id of ids) if (L[id]) { const o = L[id], s = by.get(o.site) || by.set(o.site, { at: o.at, names: new Map(), n: 0 }).get(o.site); s.n++; s.names.set(o.name, (s.names.get(o.name) || 0) + 1); }
    const rows = [...by.values()].sort((a, b) => b.n - a.n), named = wide.matches ? 4 : 2;
    if (!rows.length) return { mode: 1, hot: GOLD };
    const name = (s) => [...s.names].sort((a, b) => b[1] - a[1])[0][0];
    return { mode: 1, hot: GOLD, view: { lat: 22, lon: rows[0].at[1] + 18, zoom: 1 }, draw(pen) {
      rows.forEach((s, i) => pen.mark(place(...s.at), i < named ? name(s) : null, i < named ? `${s.n} launch${s.n > 1 ? "es" : ""}` : null, { colour })); } };
  }
  function drawNext() { if (globes.next) globes.next.show(ones.length ? scene(ones[current].dataset.launch, ones.map((a) => a.dataset.launch)) : { mode: 1, hot: GOLD }); }
  function drawLater() {
    if (!globes.later) return;
    const m = months.find((x) => x.open), row = m && one(".st-la-row[aria-expanded=true]", m);
    globes.later.show(row ? scene(row.dataset.launch, idsIn(m)) : m ? sites(idsIn(m), GOLD) : sites(months.flatMap(idsIn), PALE));
  }
  function off(error) { status.error = String((error && error.message) || error); root.classList.add("is-off"); all(".st-la-msg").forEach((p) => { p.hidden = false; }); }
  function globe(name, box, frame, draw) {
    if (!box || globes[name] || gone) return;
    try {
      const g = globes[name] = new StoryGlobe(one(".st-la-globe", box), one(".st-la-over", box), { earth: config.earth, lights: config.lights, sky: config.sky, font: getComputedStyle(root).fontFamily,
        frame: (W, H) => { const f = frame(W, H), g = globes[name], l = g && g.low; return l && g.cam.zoom < 1 ? { ...f, y: f.y - l.by * Math.min(1, (1 - g.cam.zoom) / (1 - l.at)) } : f; } });
      g.room = frame; g.spin = false; if (states) g.set(states); draw();
      g.cam = { ...g.cam, ...g.to };   // it opens where it belongs; only a press turns it
      g.pictures.then(() => box.classList.add("is-drawn")).catch(off);
    } catch (e) { off(e); }
  }
  const small = (W, H) => ({ x: W / 2, y: H / 2, r: Math.min(W * 0.36, H * 0.42), grow: 0.36, small: 0.9 });
  const strip = () => { const s = one(".st-la-strip"); return s ? s.offsetHeight : 0; };
  globe("next", one("#launches-globe-next"), (W, H) => (wide.matches ? { x: W * 0.71, y: (H - strip()) * 0.5, r: Math.min(W * 0.2, (H - strip()) * 0.42), grow: 0.7 } : small(W, H)), drawNext);
  // The second globe is made when its section is near, so a visitor who never scrolls doesn't pay for it
  const box = one("#launches-globe-later"), near = new IntersectionObserver((es) => { if (!es.some((e) => e.isIntersecting)) return; near.disconnect();
    globe("later", box, (W, H) => (wide.matches ? { x: W / 2, y: H / 2, r: Math.min(W * 0.36, H * 0.36), grow: 0.6 } : small(W, H)), drawLater); }, { rootMargin: "400px" });
  if (box) near.observe(box);

  const ask = () => { if (!document.hidden && status.ready) worker.postMessage({ type: "compute", when: Date.now() }); };
  worker = new Worker(config.worker, { type: "module" });
  worker.onmessage = ({ data: m }) => {
    if (gone) return;
    if (m.type === "error") { off(m.error); return; }
    if (m.type !== "ready" && m.type !== "states") return;
    states = { ...(states || {}), ...m }; Object.values(globes).forEach((g) => g.set(states)); status.ready = true;
  };
  worker.onerror = (e) => off(e.message || "worker");
  worker.postMessage({ type: "init", satellite: new URL(config.satellite, location.href).href, data: new URL(config.data, location.href).href, when: Date.now() });
  const timers = [setInterval(ask, REFRESH_MS), setInterval(clock, 1000)];
  const onSize = () => fit();
  addEventListener("resize", onSize); document.addEventListener("visibilitychange", ask);
  clock(); fit(); if (document.fonts) document.fonts.ready.then(() => { if (!gone) fit(); });

  const left = new MutationObserver(() => {
    if (root.isConnected || gone) return;
    gone = true; left.disconnect(); near.disconnect(); timers.forEach(clearInterval); worker.terminate(); Object.values(globes).forEach((g) => g.destroy());
    removeEventListener("resize", onSize); document.removeEventListener("visibilitychange", ask);
    if (window.sattrackLaunches === status) delete window.sattrackLaunches;
  });
  left.observe(document.body, { childList: true, subtree: true });
}
