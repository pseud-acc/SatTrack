// The front page's stories (round 7, 27 Dec 2026): the globe stays put and turns to each story as the visitor scrolls, or
// at once when they choose one (app/layouts/layout_home.py draws the words; app/core/home_stories.py works them out).
// On a wide screen all the stories share one place beside the globe and the row under it lists them; on a phone they are
// stacked under the pinned globe, with the four sections as tabs. Without this script every story and link still reads.
import { StoryGlobe, place } from "./story_globe.js";

const HOT = { now: "#74c9a0", next: "#e2b765", you: "#b7a2e3", past: "#86aeea" };
const SKY = "#68c4f8", GREY = "#b6c1d1", RE = 6378.137;
const REFRESH_MS = 20_000;   // a satellite on a stretched orbit drifts from the steady turn used between refreshes: ~100 km a minute at worst, ~10 km in 20 s

function savedPlace() {   // kept by Passes only while "Remember on this device" is ticked (static/passes/passes.js); never sent
  try {
    const doc = JSON.parse(localStorage.getItem("sattrack.passes.v1") || "null"), p = doc && doc.v === 1 && doc.place;
    const lat = Number(p && p.lat), lon = Number(p && p.lon);
    return p && Number.isFinite(lat) && Number.isFinite(lon) ? { lat, lon } : null;
  } catch (e) { return null; }
}

// The time left to lift-off, in the words of left_words in app/core/launches.py; "" once it has passed
export function untilLiftOff(ms, seconds = true) {
  const s = Math.floor(ms / 1000), d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  return s <= 0 ? "" : d ? `${d} day${d > 1 ? "s" : ""} ${h} h` : h ? `${h} h ${m} min` : seconds ? `${m} min ${s % 60} s` : `${Math.max(m, 1)} min`;
}

// Every point `angle` radians from the direction of P, just above the ground
function circle(P, angle, r = 1.003) {
  const n = Math.hypot(...P), h = P.map((v) => v / n), e = Math.hypot(h[0], h[1]) > 1e-6 ? [-h[1], h[0], 0] : [1, 0, 0], k = Math.hypot(...e);
  const E = e.map((v) => v / k), N = [h[1] * E[2] - h[2] * E[1], h[2] * E[0] - h[0] * E[2], h[0] * E[1] - h[1] * E[0]];
  return Array.from({ length: 91 }, (_, i) => { const a = i * Math.PI / 45;
    return [0, 1, 2].map((v) => r * (h[v] * Math.cos(angle) + Math.sin(angle) * (E[v] * Math.cos(a) + N[v] * Math.sin(a)))); });
}

const follow = (id) => (g) => { const i = g.row && g.row.get(id); if (i === undefined) return {}; const u = g.under(i); return { lat: u.lat * 0.7, lon: u.lon - 12, zoom: 1.05 }; };

// What the globe draws for each story, from the story's own data
const SCENES = {
  now: () => ({ mode: 0, spin: true }),
  fleets(d, chosen) {
    const f = d.fleets.find((x) => x.name === chosen) || d.fleets[0];
    return { mode: 2, flag: f.name.toLowerCase(), size: f.far ? 5 : f.paths.length ? 3.2 : 1.9, spin: true, hot: f.paths.length ? HOT.now : SKY,
      view: { lat: f.lanes ? 50 : 28, zoom: f.far ? 0.25 : f.lanes ? 0.9 : 1.02 },
      draw(pen) {
        const g = pen.globe;
        for (const id of f.paths) {
          const i = g.row.get(id);
          if (i === undefined) continue;
          if (f.lanes) { pen.ring(i, { width: 1, strength: 0.5, behind: 0 }); continue; }
          pen.ring(i, { width: 1, strength: 0.1, behind: 0.3 });
          for (let k = 0; k < 5; k++) pen.line([0, 1, 2, 3].map((n) => g.at(i, -(k + n / 3) * 0.13)), { width: 1.6, strength: 0.75 - k * 0.14, behind: 0.3 });
        }
      } };
  },
  launch: (d) => ({ mode: 1, view: d.site ? { lat: Math.max(-55, Math.min(55, d.site.lat * 0.8)), lon: d.site.lon - 5, zoom: 1.14 } : {}, spin: !d.site,
    draw(pen) { if (d.site) pen.mark(place(d.site.lat, d.site.lon), d.label, d.note); } }),
  near: (d) => ({ mode: 1, view: (() => { const p = d.pass[0].at, r = Math.hypot(...p); return { lat: Math.asin(p[2] / r) * 57.2958 * 0.72, lon: Math.atan2(p[1], p[0]) * 57.2958 - 5, zoom: 1.14 }; })(),
    draw(pen) {
      d.pass.forEach((o, j) => { const p = o.at.map((v) => v / RE), l = Math.hypot(...p), v = Math.hypot(...o.way);
        pen.line(Array.from({ length: 61 }, (_, k) => { const a = (k - 30) * 0.0227; return p.map((w, m) => w * Math.cos(a) + o.way[m] / v * l * Math.sin(a)); }), { colour: j ? SKY : GREY, width: 2 }); });
      pen.mark(d.pass[0].at.map((v) => v / RE), d.label, d.note);
    } }),
  down: (d) => ({ mode: 1, view: follow(d.satcat_id), draw(pen) { const g = pen.globe, i = g.row.get(d.satcat_id); if (i === undefined) return;
    pen.ring(i, { width: 1.8 }); const p = g.at(i); pen.mark(p, d.label, `${Math.round((Math.hypot(...p) - 1) * RE)} km up`); } }),
  you: (d) => ({ mode: 1, view: follow(d.satcat_id), draw(pen) { const g = pen.globe, i = g.row.get(d.satcat_id); if (i === undefined) return;
    const p = g.at(i), r = Math.hypot(...p), home = savedPlace();
    pen.ring(i, { colour: SKY }); pen.line(circle(p, Math.acos(1 / r)), { width: 2 }); pen.mark(p, d.label, null, { colour: SKY });
    if (home) pen.mark(place(home.lat, home.lon), "Your place", null, { side: -1 }); } }),
  radio: () => ({ mode: 2, flag: "amateur_radio", size: 4, spin: true, view: { lat: 25 } }),
  past: (d) => ({ mode: 3, years: [d.first_year, d.year], spin: true, view: { lat: 15 }, draw(pen) {
    const g = pen.globe, x = pen.x, year = Math.floor(g.year); let n = 0;
    for (const y of g.data.years) if (y && y <= year) n++;
    const [cx, cy] = g.ctr, small = pen.W < 768, at = cy + g.R * 0.62;
    x.textAlign = "center"; x.shadowColor = "#05070d"; x.shadowBlur = 14; x.fillStyle = "#f4f7fb"; x.font = `600 ${small ? 26 : 38}px ${g.font}`; x.fillText(String(year), cx, at); x.fillText(String(year), cx, at);
    x.font = `15px ${g.font}`; x.fillStyle = "#c3cddb"; x.fillText(`${n.toLocaleString("en-GB")} still in orbit`, cx, at + (small ? 19 : 26)); x.shadowBlur = 0; } }),
};

export function mount(root, config, body) {
  const all = (s) => Array.from(root.querySelectorAll(s)), one = (s) => root.querySelector(s);
  const stories = all(".st-gs-story"), buttons = all(".st-gs-pick"), tabs = all(".st-gs-tab"), stage = one(".st-gs-stage");
  const data = config.stories, keys = stories.map((s) => s.dataset.story), wide = matchMedia("(min-width: 768px)");
  let current = -1, chosen = null, globe = null, worker = null, timer = null, gone = false;
  const status = { ready: false, error: null, story: null, get frames() { return globe ? globe.frames : 0; }, get count() { return globe && globe.data ? globe.data.count : 0; } };
  window.sattrackHomeGlobe = status;
  root.classList.add("is-live");

  // The next launch's countdown: its heading and its line in the list. Text changes only when the words do, and nothing is announced.
  const due = one("#home-story-launch h2[data-net]"), dueLine = one("#home-pick-launch .st-gs-f[data-net]");
  const put = (e, words) => { if (e && e.textContent !== words) e.textContent = words; };
  function count() {
    const left = untilLiftOff(Date.parse(due.dataset.net) - Date.now(), due.dataset.about !== "1");
    put(due, left ? due.dataset.lead + left : "Lift-off time has passed"); put(dueLine, left ? `In ${left}` : "Time has passed");
    const before = one("#home-story-launch .st-gs-before"), after = one("#home-story-launch .st-gs-after");
    if (before && after) { before.hidden = !left; after.hidden = !!left; }
  }
  const clock = due ? setInterval(() => { if (!document.hidden) count(); }, 1000) : null;
  if (due) { count(); document.addEventListener("visibilitychange", () => { if (!document.hidden && !gone) count(); }); }

  const barHeight = () => { const b = document.querySelector(".st-topbar"); return b ? b.offsetHeight : 48; };
  const stepping = () => wide.matches && getComputedStyle(stage).position === "sticky";
  const step = () => (root.offsetHeight - stage.offsetHeight) / keys.length;

  function show(i) {
    if (i === current && globe && globe.scene.key === keys[i]) return;
    current = i; const key = keys[i], section = stories[i].dataset.section; status.story = key;
    stories.forEach((s, j) => { s.classList.toggle("is-on", j === i); });
    buttons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.story === key)));
    tabs.forEach((t) => { if (t.dataset.section === section) t.setAttribute("aria-current", "true"); else t.removeAttribute("aria-current"); });
    draw();
  }
  function draw() {
    if (!globe || current < 0) return;
    const key = keys[current], scene = SCENES[key](data[key] || {}, chosen);
    globe.show({ hot: HOT[stories[current].dataset.section], ...scene, key });
  }

  function onScroll() {
    if (gone) return;
    if (!root.isConnected) { stop(); return; }
    if (stepping()) { show(Math.max(0, Math.min(keys.length - 1, Math.floor((barHeight() - root.getBoundingClientRect().top) / step())))); return; }
    if (wide.matches) { if (current < 0) show(0); return; }   // a short window: the page scrolls as usual, the row chooses
    const line = one(".st-gs-pin").getBoundingClientRect().bottom + 84; let i = 0;
    stories.forEach((s, j) => { if (s.getBoundingClientRect().top <= line) i = j; });
    show(i);
  }
  const top = () => root.getBoundingClientRect().top + scrollY - barHeight();
  buttons.forEach((b) => b.addEventListener("click", () => { const i = keys.indexOf(b.dataset.story); if (stepping()) scrollTo({ top: top() + (i + 0.3) * step(), behavior: "instant" }); show(i); }));
  tabs.forEach((t) => t.addEventListener("click", () => { const s = stories.find((x) => x.dataset.section === t.dataset.section), pin = one(".st-gs-pin");
    scrollTo({ top: s.getBoundingClientRect().top + scrollY - barHeight() - pin.offsetHeight + 2, behavior: "instant" }); show(stories.indexOf(s)); }));
  all(".st-gs-choice").forEach((b) => b.addEventListener("click", () => { chosen = b.dataset.name;
    all(".st-gs-choice").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); all(".st-gs-said").forEach((p) => { p.hidden = p.dataset.name !== chosen; });
    show(keys.indexOf("fleets")); draw(); }));
  addEventListener("scroll", onScroll, { passive: true }); addEventListener("resize", onScroll);

  function stop() {
    gone = true; removeEventListener("scroll", onScroll); removeEventListener("resize", onScroll); clearInterval(timer); clearInterval(clock);
    if (worker) worker.terminate(); if (globe) globe.destroy();
    if (window.sattrackHomeGlobe === status) delete window.sattrackHomeGlobe;
  }
  const left = new MutationObserver(() => { if (!root.isConnected && !gone) { left.disconnect(); stop(); } });
  left.observe(document.body, { childList: true, subtree: true });

  function off(error) {
    status.error = String((error && error.message) || error); root.classList.add("is-off");
    const msg = one(".st-gs-msg"); if (msg) msg.hidden = false;
  }
  try {
    globe = new StoryGlobe(one(".st-gs-globe"), one(".st-gs-over"), { earth: config.earth, lights: config.lights, sky: config.sky, font: getComputedStyle(root).fontFamily,
      frame: (W, H) => (wide.matches ? { x: W * 0.71, y: (H - one(".st-gs-row").offsetHeight - 16) * 0.5, r: Math.min(W * 0.2, H * 0.345), grow: 1, clear: [W * 0.53, 10, W, H - one(".st-gs-row").offsetHeight - 16] }
        : { x: W / 2, y: H * 0.5, r: Math.min(W * 0.36, H * 0.41), grow: 0.36, small: 0.9 }) });
    status.globe = globe;
  } catch (e) { off(e); onScroll(); return; }
  onScroll();
  // shown all at once (owner, 20 Dec 2026): the Earth, the sky, the Sun and Moon and every dot; then the opening move
  let first = null; const dots = new Promise((r) => { first = r; });
  Promise.all([globe.pictures, dots]).then(() => {
    if (gone) return;
    if (keys[current] === "now" && !globe.held) globe.open();
    root.classList.add("is-drawn"); status.drawn = true;
  }).catch(off);

  worker = new Worker(config.worker, { type: "module" });
  worker.onmessage = ({ data: m }) => {
    if (gone) return;
    if (m.type === "error") { off(m.error); return; }
    if (m.type !== "ready" && m.type !== "states") return;
    globe.set(m); if (m.type === "ready") { draw(); status.ready = true; first(); }
  };
  worker.onerror = (e) => off(e.message || "worker");
  worker.postMessage({ type: "init", satellite: new URL(config.satellite, location.href).href, data: new URL(config.data, location.href).href, later: !!body, when: Date.now() });
  if (body) body.then((b) => { if (!gone) worker.postMessage({ type: "body", body: b }, b ? [b] : []); });
  timer = setInterval(() => { if (!document.hidden && status.ready) worker.postMessage({ type: "compute", when: Date.now() }); }, REFRESH_MS);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && !gone && status.ready) worker.postMessage({ type: "compute", when: Date.now() }); });
}
