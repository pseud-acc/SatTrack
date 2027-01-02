// /fleets (app/core/fleet_entry.py): the page's words, rows and links come from the server and work without this file. It
// adds one globe that lights the group shown, or the row under the pointer or the keyboard, at once; the filters; the
// search over all three kinds; the four answers at the top, one at a time; and the small globes beside the words.
//
// The globe starts with the page: the Earth first, then the satellites when the worker has placed them (home_worker.js).
import { StoryGlobe } from "./story_globe.js";

const RAD = Math.PI / 180, CYAN = "#69c4f7", REFRESH_MS = 20_000, GROW_MS = 170;
const ALL = { constellation: "fly in constellations", system: "are part of a system", operator: "are run by the largest operators" };
const JOB = { internet: "carry the internet", navigation: "tell phones, planes and ships where they are", augmentation: "correct navigation signals, so planes can land by them",
  weather: "watch the weather", rescue: "listen for distress calls", earth: "photograph or listen to the Earth", messages: "carry calls, texts and data where phone signal doesn’t reach",
  relay: "pass on signals from other spacecraft, such as the space station",
  B: "are run by companies", C: "are run by space agencies and government bodies", D: "are run by militaries and intelligence agencies" };
const num = (v) => v.toLocaleString("en-GB");

export function mount(root, config) {
  const one = (s, e = root) => e.querySelector(s), all = (s, e = root) => Array.from(e.querySelectorAll(s));
  const panes = all(".fe-kind[data-kind]"), found = one("#fleet-found"), finder = one("#fleet-find"), box = one("#fleet-globe"), caption = one("#fleet-caption");
  const rows = all(".fe-list a[data-fleet]"), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const status = window.sattrackFleets = { ready: false, error: null, lit: 0, ms: null };   // read by the browser checks
  let globe = null, members = null, sky = null, row = null, over = null, lit = null, land = null, from = .36, to = .36, since = 0, placed;
  const satellitesIn = new Promise((done) => { placed = done; });
  root.classList.add("is-live");

  // ---- what is shown ----
  const pane = () => panes.find((p) => !p.hidden) || panes[0], asked = () => finder.value.trim().toLowerCase();
  const use = (p) => { const b = one('.fe-uses [aria-pressed="true"]', p); return b ? b.dataset.use : ""; };
  const shown = () => all("a[data-fleet]", asked() ? one("#fleet-found-rows") : one(".fe-list", pane())).filter((a) => !a.parentNode.hidden);

  function narrow(p, u) {
    all(".fe-uses button", p).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.use === u)));
    all(".fe-list > li", p).forEach((li) => { li.hidden = !!u && li.firstElementChild.dataset.use !== u; });
  }
  function find() {
    const q = asked(), into = one("#fleet-found-rows");
    root.classList.toggle("is-finding", !!q); found.hidden = !q; over = null;
    if (q) {
      into.replaceChildren(); let n = 0;
      for (const p of panes) {
        const got = all(".fe-list a", p).filter((a) => `${a.textContent} ${a.dataset.find}`.toLowerCase().includes(q));
        if (!got.length) continue;
        const h = document.createElement("h3"), ul = document.createElement("ul"); h.textContent = one(`#tab-fleet-${p.dataset.kind}s`).firstChild.textContent.trim(); ul.className = "fe-list";
        for (const a of got) { const li = a.parentNode.cloneNode(true); li.hidden = false; li.firstElementChild.id = a.id.replace("fleet-row-", "fleet-found-"); ul.append(li); }
        into.append(h, ul); n += got.length;
      }
      one("#fleet-found-count").textContent = n ? `${n === 1 ? "1 match" : `${n} matches`} across constellations, systems and operators.` : "Nothing matches. Try a country, a company or a job such as “weather”.";
    }
    place();
  }
  function open(kind, u) {   // a kind, and a filter in it, from the answers at the top
    clear(); const p = panes.find((x) => x.dataset.kind === kind); narrow(p, u); one(`#tab-fleet-${kind}s`).click(); place(); one(".fe-pick").scrollIntoView({ block: "start" });
  }
  const clear = () => { if (finder.value) { finder.value = ""; find(); } };
  function place() { const slot = one(".fe-slot", asked() ? found : pane()); if (box.parentNode !== slot) slot.append(box); light(); }

  // ---- the globe ----
  const ids = (a) => members[a.dataset.fleet] || [];
  const radius = () => { const k = still ? 1 : Math.min(1, (performance.now() - since) / GROW_MS); return from + (to - from) * (1 - (1 - k) ** 3); };
  function light() {
    const began = performance.now(), list = over ? [over] : shown();
    all("a.is-on").forEach((a) => a.classList.toggle("is-on", a === over)); if (over) over.classList.add("is-on");
    if (!members || !sky || !globe) return;
    const set = new Set(list.flatMap(ids)), far = []; lit.fill(0);
    for (const id of set) { const r = row.get(id); if (r === undefined) continue; lit[r] = 1; const o = 8 * r, d = Math.hypot(sky.states[o], sky.states[o + 1], sky.states[o + 2]); if (d) far.push(d); }
    far.sort((a, b) => a - b); from = radius(); since = began;
    to = Math.min(.37, Math.max(.075, .47 / (far.length ? far[Math.floor(far.length * .9)] : 1.1)));   // nine in ten of them inside the frame
    globe.show({ mode: 2, flag: "fleet", size: set.size > 4000 ? 2 : set.size > 400 ? 3 : set.size > 60 ? 4.2 : 6, hot: CYAN, view: { lat: 22, lon: globe.cam.lon, zoom: 1 }, spin: false, instant: true });
    const p = pane(), u = use(p), b = document.createElement("b"); let words;
    if (over) { b.textContent = one("b", over).textContent; words = set.size ? `: ${one(".fe-n", over).textContent} working satellites, where they are now.` : ": nobody publishes where they fly, so there is nothing to light up."; }
    else { b.textContent = num(set.size); words = asked() ? " satellites match, where they are now." : ` satellites ${u ? JOB[u] : ALL[p.dataset.kind]}.`; }
    caption.replaceChildren(b, words); status.lit = set.size; status.ms = performance.now() - began;
  }
  function start() {
    if (!config.globe) throw new Error("no globe here");
    const full = (u) => new URL(u, location.href).href, [a, b] = all("canvas", box), worker = new Worker(config.globe.worker, { type: "module" });
    worker.onmessage = ({ data: m }) => {
      if (m.type === "error") { off(m.error); return; }
      if (m.type !== "ready" && m.type !== "states") return;
      sky = m.type === "ready" ? m : { ...sky, ...m };
      if (m.type === "ready") { row = new Map(Array.from(m.ids, (id, i) => [id, i])); lit = new Uint8Array(m.ids.length); }
      if (globe) globe.set(m.type === "ready" ? { ...m, flags: { ...m.flags, fleet: lit } } : m);
      if (m.type === "ready") arrived();
    };
    worker.onerror = (e) => off(e.message || "worker");
    worker.postMessage({ type: "init", satellite: full(config.globe.satellite), data: full(config.globe.data), when: Date.now() });
    setInterval(() => { if (!document.hidden && status.ready) worker.postMessage({ type: "compute", when: Date.now() }); }, REFRESH_MS);
    json(config.members).then((m) => { for (const k in m) { let n = 0; m[k] = m[k].map((d) => (n += d)); } members = m; arrived(); }).catch(off);
    box.hidden = false;
    globe = new StoryGlobe(a, b, { earth: config.globe.earth, ice: config.globe.ice, lights: config.globe.lights, sky: config.globe.sky, starsAfter: satellitesIn, font: getComputedStyle(root).fontFamily,
      frame: (W, H) => ({ x: W / 2, y: H / 2, r: Math.min(W, H) * radius(), grow: .5, small: .85 }) });
    globe.spin = false; globe.pictures.catch(off); status.globe = globe;
    globe.wake();
  }
  function arrived() { if (!members || !sky) return; light(); small(); status.ready = true; placed(); }
  function off(e) { status.error = String((e && e.message) || e); box.hidden = true; root.classList.add("is-off"); }   // the list keeps the whole width

  // ---- the small globes: land, then the fleet's satellites where they are, the far side dimmer ----
  function small() {
    const cards = all(".fe-words canvas").filter((c) => c.clientWidth);
    if (!cards.length || !members || !sky) return;
    if (!land) { land = json(config.land).then((l) => { land = l; small(); }, () => {}); return; }
    if (Array.isArray(land)) cards.forEach(mini);
  }
  function mini(c) {
    const s = sky.states, P0 = (members[c.dataset.fleet] || []).map((id) => row.get(id)).filter((r) => r !== undefined && s[8 * r] === s[8 * r]).map((r) => [s[8 * r], s[8 * r + 1], s[8 * r + 2]]);
    const W = c.clientWidth, H = c.clientHeight, k = Math.min(devicePixelRatio || 1, 2), x = c.getContext("2d"); c.width = W * k; c.height = H * k; x.scale(k, k);
    const hs = P0.map((p) => Math.hypot(...p)).sort((a, b) => a - b), far = hs.length ? Math.max(1.12, hs[Math.floor(hs.length * .8)]) : 1.12, R = Math.min(W, H) * .485 / far, cx = W / 2, cy = H / 2;
    let l0 = sky.gmst + 15 * RAD;   // Europe and Africa, or, for satellites held over one part of the Earth, that part
    if (far > 2) { const a = P0.reduce((v, p) => v + p[0], 0), b = P0.reduce((v, p) => v + p[1], 0); if (Math.hypot(a, b) > .2 * P0.length * far) l0 = Math.atan2(b, a) + .5; }
    const p0 = 22 * RAD, sl = Math.sin(l0), cl = Math.cos(l0), sf = Math.sin(p0), cf = Math.cos(p0);
    const see = (v) => [cx + R * (-v[0] * sl + v[1] * cl), cy - R * (-v[0] * sf * cl - v[1] * sf * sl + v[2] * cf), v[0] * cf * cl + v[1] * cf * sl + v[2] * sf];
    const Q = P0.map(see), z = (Q.length > 4000 ? 1 : Q.length > 400 ? 1.4 : Q.length > 60 ? 1.9 : 3) * Math.min(1, W / 220 + .12);
    const dots = (front, colour, size) => { x.fillStyle = colour; for (const v of Q) if ((v[2] > 0) === front) { x.beginPath(); x.arc(v[0], v[1], size, 0, 7); x.fill(); } };
    dots(false, "#35607c", z * .8);
    const e = x.createRadialGradient(cx - R * .35, cy - R * .4, R * .1, cx, cy, R); e.addColorStop(0, "#1a3769"); e.addColorStop(1, "#0a1730");
    x.fillStyle = e; x.beginPath(); x.arc(cx, cy, R, 0, 7); x.fill(); x.save(); x.clip(); x.fillStyle = "#34507d";
    for (const ring of land) {
      const pts = ring.map(([lo, la]) => { const a = la * RAD, b = lo * RAD + sky.gmst, v = see([Math.cos(a) * Math.cos(b), Math.cos(a) * Math.sin(b), Math.sin(a)]);
        if (v[2] < 0) { const d = Math.hypot(v[0] - cx, v[1] - cy) || 1; v[0] = cx + (v[0] - cx) * R / d; v[1] = cy + (v[1] - cy) * R / d; } return v; });
      if (!pts.some((v) => v[2] > 0)) continue;
      x.beginPath(); pts.forEach((v, i) => (i ? x.lineTo(v[0], v[1]) : x.moveTo(v[0], v[1]))); x.fill();
    }
    x.restore(); dots(true, CYAN, z);
  }

  // ---- presses ----
  const about = (k) => { all(".fe-about [data-about]").forEach((e) => { if (e.tagName === "BUTTON") e.setAttribute("aria-pressed", String(e.dataset.about === k)); else e.hidden = e.dataset.about !== k; }); small(); };
  about("why");
  root.addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.about) about(b.dataset.about);
    else if (b.dataset.kind) open(b.dataset.kind, b.dataset.use);
    else if (b.dataset.use !== undefined) { narrow(b.closest(".fe-kind"), b.dataset.use); over = null; light(); }
  });
  for (const t of all(".fe-switch a")) t.addEventListener("click", clear);
  finder.addEventListener("input", find);
  finder.addEventListener("keydown", (e) => { const a = e.key === "Enter" && asked() && shown()[0]; if (a) a.click(); });
  // the pointer or the keyboard on a row lights that fleet alone; between two rows the last one stays lit
  const at = (e) => { const a = e.target.closest(".fe-list a"); if (!a && e.target.closest(".fe-list")) return; if (a !== over) { over = a; light(); } };
  root.addEventListener("pointerover", (e) => { if (e.pointerType === "mouse") at(e); });
  root.addEventListener("pointerleave", () => { if (over) { over = null; light(); } });
  root.addEventListener("focusin", at);
  document.addEventListener("fleet-pane", () => { over = null; place(); });
  new ResizeObserver(small).observe(one(".fe-about"));

  const json = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(`${u}: HTTP ${r.status}`); return r.json(); });
  if (finder.value) find();   // the browser's Back button kept the words
  try { start(); } catch (e) { off(e); }
  place();
  return status;
}

const page = document.querySelector("#page-fleets");
if (page) mount(page, JSON.parse(page.dataset.config));
