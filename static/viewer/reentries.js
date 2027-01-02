// The re-entry pages (round 6, D-138): Coming down soon, Re-entered objects, and the page for one object. app/core/reentry_pages.py
// writes the words, figures and small maps; this draws what a press changes: the map and its card, the lists, the charts, the
// biggest objects, and (with reentry_globe.js) the globe. Loaded by assets/09_explore.js for every div.x-re.
//
// The records come with the page as JSON (script#fx-data, #fx-one, #rx-ev-data); everything since 1957 and the big objects are
// two files fetched when they are first needed. Every value from data goes through esc() before it is written as HTML; notes (the ⓘ)
// are the server's or this file's own HTML. Nothing here moves on scroll.
import { createGlobe } from "./reentry_globe.js";

const PAGE = "/re-entries/";   // + a catalogue number: one object's re-entry
const RAD = Math.PI / 180, MIN = 6e4, HR = 36e5, DAY = 864e5, NB = "\u00a0";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const num = (n) => Number(n).toLocaleString("en-GB"), clamp = (v, a, b) => Math.max(a, Math.min(v, b)), cap = (s) => s ? s[0].toUpperCase() + s.slice(1) : "";
const one = (n, a, b) => `${num(n)} ${n === 1 ? a : b || a + "s"}`, phone = () => innerWidth <= 700, reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const ms = (s) => Date.parse(s.length === 10 ? s + "T00:00Z" : s.replace(/Z$/, "") + "Z"), f2 = (t, o) => new Date(t).toLocaleString("en-GB", { timeZone: "UTC", ...o });
const dm = (t) => f2(t, { day: "numeric", month: "short" }), hm = (t) => f2(t, { hour: "2-digit", minute: "2-digit" }), dmh = (t) => `${dm(t)}, ${hm(t)}`;
const dmy = (t) => f2(t, { day: "numeric", month: "long", year: "numeric" });
const win = (w) => w >= 120 ? `±${Math.round(w / 60)}${NB}h` : `±${w}${NB}min`;
const span = (d) => d < 2 ? "1 day or less" : d < 60 ? `${d} days` : d < 730 ? `${Math.round(d / 30.44)} months` : `${(d / 365.25).toFixed(d < 3650 ? 1 : 0).replace(".0", "")} years`;
const weight = (m) => !m ? "Not recorded" : m < 1 ? "Under 1 kg" : m < 1000 ? `${num(Math.round(m))} kg` : `${(m / 1000).toFixed(m < 9950 ? 1 : 0).replace(".0", "")} tonne${m >= 950 && m < 1050 ? "" : "s"}`;
const point = (la, lo, d = 1) => { const f = (v) => Math.abs(v).toFixed(d).replace(/\.0$/, ""); return `${f(la)}°${NB}${la < 0 ? "S" : "N"}, ${f(lo)}°${NB}${lo < 0 ? "W" : "E"}`; };
const an = (n) => (/^[AEIO]/i.test(n) ? "an " : "a ") + n, bare = (p) => cap((p || "").replace(/^the /, ""));
const DOT = { p: "Payload", r: "Rocket body", d: "Debris", u: "Type not given" };
const INFO = '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><circle cx="9" cy="9" r="7.6"/><path d="M9 8.2v4.4M9 5.2v.2" stroke-width="1.8" stroke-linecap="round"/></svg>';
const note = (html) => `<button type="button" class="x-re-in" data-note="${esc(html)}" aria-label="Source and detail" aria-expanded="false">${INFO}</button>`;
const GCAT = '<a href="https://planet4589.org/space/gcat/" target="_blank" rel="noopener">GCAT</a>';
const read = (root, id) => { const s = root.querySelector(`script#${id}`); return s ? JSON.parse(s.textContent) : null; };
const S0 = window.sattrackReentries = { ready: false, error: null };
const did = () => window.sattrackDid && window.sattrackDid("reentry_opened");   // the click count: someone opened one, never which

/* the parts of the screen the top bar and, on phones, the bottom tabs leave */
const topEdge = () => Math.round((document.querySelector(".st-topbar")?.getBoundingClientRect().bottom || 0) + 6);
const bottomEdge = () => innerHeight - (parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--st-tabs-h")) || 0) - 10;
/* Scroll, then make sure of it: `go(behavior)` starts the scroll and `there()` says whether the page is where it should be. A busy
   computer can hold a smooth scroll for a second, or end it early, so time alone proves nothing: once the page has stood still
   for 10 drawn frames and 150 ms it looks, and goes again if it fell short. The visitor's own wheel, touch, press or key ends it at once.
   S0.moving is true until then. */
let trip = 0;
["wheel", "touchstart", "pointerdown", "keydown"].forEach((k) => addEventListener(k, () => { trip++; S0.moving = false; }, { capture: true, passive: true }));
function travel(go, there) {
  const mine = ++trip, smooth = reduced() ? "auto" : "smooth"; let at = NaN, still = 0, since = 0, tries = 1;
  const look = () => {
    if (mine !== trip) return;
    if (scrollY === at) still++; else { still = 0; at = scrollY; since = performance.now(); }
    if (still >= 10 && performance.now() - since >= 150) { if (there() || tries > 3) { S0.moving = false; return; } still = 0; go(tries++ < 3 ? smooth : "instant"); }
    requestAnimationFrame(look);
  };
  S0.moving = true; go(smooth); requestAnimationFrame(look);
}
/* scroll just enough that `from` down to `to` is in sight; when both can't fit, `to` wins (a press must show its result) */
function bring(from, to) {
  const short = () => {
    if (!from.isConnected || !to.isConnected) return 0;   // drawn again since: nothing left to show
    const a = from.getBoundingClientRect(), b = to.getBoundingClientRect(), hi = topEdge(), lo = bottomEdge();
    return a.top >= hi && b.bottom <= lo ? 0 : b.bottom - a.top <= lo - hi ? a.top - hi : b.bottom - lo;
  };
  travel((behavior) => scrollBy({ top: short(), behavior }), () => Math.abs(short()) <= 1);
}
const toRow = (el) => {
  if (!el) return; el.focus({ preventScroll: true });
  travel((behavior) => el.scrollIntoView({ block: "center", behavior }), () => { const r = el.getBoundingClientRect(); return !el.isConnected || (r.top >= topEdge() && r.bottom <= bottomEdge()); });
};

// ---------------------------------------------------------------- shared by every page: the ⓘ notes and the context tabs
function common(root) {
  let pop = null, from = null;
  const shut = (back) => { if (!pop) return; pop.remove(); pop = null; from.setAttribute("aria-expanded", "false"); if (back) from.focus(); from = null; };
  const open = (b) => {
    pop = document.createElement("div"); pop.className = "x-re-pop"; pop.setAttribute("role", "note"); pop.innerHTML = b.dataset.note;
    from = b; b.setAttribute("aria-expanded", "true"); root.append(pop);
    const r = b.getBoundingClientRect(), o = root.getBoundingClientRect(), hi = topEdge(), lo = bottomEdge();
    pop.style.maxHeight = `${lo - hi}px`;
    pop.style.left = `${clamp(r.left - 40, 12, document.documentElement.clientWidth - pop.offsetWidth - 12) - o.left}px`;
    const h = pop.offsetHeight, below = r.bottom + h + 8 <= lo || r.top - h - 8 < hi;
    pop.style.top = `${clamp(below ? r.bottom + 8 : r.top - h - 8, hi, Math.max(hi, lo - h)) - o.top}px`;
  };
  const onClick = (e) => {
    if (!root.isConnected) { document.removeEventListener("click", onClick); return; }
    const b = e.target.closest?.(".x-re-in");
    if (b && root.contains(b)) { const same = from === b; shut(); if (!same) open(b); return; }
    if (pop && !pop.contains(e.target)) shut();
  };
  document.addEventListener("click", onClick);
  root.addEventListener("keydown", (e) => { if (e.key === "Escape" && pop) { e.stopPropagation(); shut(true); } });
  tabs(root.querySelector(".x-re-tabs"), (b) => root.querySelectorAll(".x-re-note").forEach((p) => p.classList.toggle("x-on", p.id === b.getAttribute("aria-controls"))));
}
/* a row of tabs: press, arrow keys, Home and End */
function tabs(row, show) {
  if (!row) return;
  const all = [...row.querySelectorAll("[role=tab]")];
  const pick = (b, focus) => { all.forEach((x) => { x.setAttribute("aria-selected", String(x === b)); x.tabIndex = x === b ? 0 : -1; }); show(b); if (focus) b.focus(); };
  all.forEach((b, i) => {
    b.addEventListener("click", () => pick(b));
    b.addEventListener("keydown", (e) => { const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: all.length - 1 }[e.key]; if (to === undefined) return; e.preventDefault(); pick(all[(to + all.length) % all.length], true); });
  });
}
/* redraw charts when the page's width changes, not its height (a phone's address bar) */
function onWidth(root, draw) {
  let w = root.clientWidth, t = 0;
  new ResizeObserver(() => { if (root.clientWidth === w || !root.clientWidth) return; w = root.clientWidth; cancelAnimationFrame(t); t = requestAnimationFrame(draw); }).observe(root);
}

// ---------------------------------------------------------------- the flat map: explore_reentries.py's projection
function flatMap(M) {
  const SC = M.width / (2 * 2.7354);
  const raw = (lon, lat) => { const p = lat * RAD, a = p * p, b = a * a; return [lon * RAD * (0.8707 - 0.131979 * a + b * (-0.013791 + b * (0.003971 * a - 0.001529 * b))), p * (1.007226 + a * (0.015085 + b * (-0.044475 + 0.028874 * a - 0.005916 * b)))]; };
  const top = raw(0, M.north)[1];
  const at = (lon, lat) => { const [x, y] = raw(lon, clamp(lat, M.south, M.north)); return [M.width / 2 + x * SC, (top - y) * SC]; };
  const pts = (q) => q.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  const range = (a, b, s) => { const o = []; for (let v = a; s > 0 ? v <= b : v >= b; v += s) o.push(v); return o; };
  return {
    at, W: M.width, H: M.height,
    /* a mark's place, whole inside the map: one beyond the map's edge stands at the edge, and its card says so */
    dot: (lon, lat, r) => { const [x, y] = at(lon, lat); return [x, clamp(y, r, M.height - r)]; },
    beyond: (lat) => lat < M.south ? `The map stops at ${-M.south}° S; its point is further south, at ${Math.abs(lat).toFixed(0)}° S.` : lat > M.north ? `The map stops at ${M.north}° N; its point is further north, at ${lat.toFixed(0)}° N.` : "",
    svg: (inner, label, cls = "") => `<svg class="x-fx-map ${cls}" viewBox="0 0 ${M.width.toFixed(0)} ${M.height.toFixed(0)}" role="group" aria-label="${esc(label)}"><path class="x-rx-ocean" d="${M.outline}"/><use class="x-rx-land" href="#fx-land"/>${inner}</svg>`,
    band(n) {
      const N = Math.min(n, M.north), S = Math.max(-n, M.south), t = range(-180, 180, 4).map((o) => at(o, N)), b = range(180, -180, -4).map((o) => at(o, S));
      const r = range(1, 19, 1).map((k) => at(180, N - (N - S) * k / 20)), l = range(1, 19, 1).map((k) => at(-180, S + (N - S) * k / 20));
      return `<polygon class="x-fx-band" points="${pts([...t, ...r, ...b, ...l])}"/><polyline class="x-fx-edge" points="${pts(t)}"/><polyline class="x-fx-edge" points="${pts(b)}"/>`;
    },
    /* a path as short runs, brightest at its middle: the forecast time */
    path(q) {
      const mid = (q.length - 1) / 2, o = []; let run = [], sum = 0, px = null;
      const flush = () => { if (run.length > 1) o.push(`<polyline class="x-fx-path" opacity="${Math.max(0.12, 0.6 * (1 - Math.min(1, Math.abs(sum / run.length) / mid)) ** 1.5).toFixed(2)}" points="${pts(run)}"/>`); };
      q.forEach((p, i) => {
        if (!p) { flush(); run = []; sum = 0; px = null; return; }
        const xy = at(...p), t = i - mid, wrapped = px !== null && Math.abs(xy[0] - px) > M.width / 2;
        if (wrapped || run.length >= 9) { flush(); run = wrapped ? [] : [run[run.length - 1]]; sum = wrapped ? 0 : t - 1; }
        run.push(xy); sum += t; px = xy[0];
      });
      flush(); return q.length > 1 ? o.join("") : "";
    },
  };
}

// ---------------------------------------------------------------- charts
function dayMarks(a, b, most) {
  const o = []; for (let t = Math.ceil(a / DAY) * DAY; t <= b; t += DAY) o.push(t);
  const every = Math.max(1, Math.ceil(o.length / most)); return o.map((t, i) => [t, i % every === 0]);
}
/* how the forecasts moved, message by message. messages: [[sent, due, window in minutes]]; end: when it came down, else null */
function funnel(el, messages, type, now, end) {
  const v = messages.map((m) => [ms(m[0]), ms(m[1]), m[2]]), W = el.clientWidth, L = 112, R = 64, rh = 30, H = 34 + rh * v.length + 24;
  let a = Math.min(...v.map((m) => m[0])), b = Math.max(...v.map((m) => m[1] + Math.min(m[2], 1440) * MIN), end ? end + HR : now + 2 * HR);
  if (v.length > 4 && b - a > 12 * DAY) a = Math.min(...v.map((m) => m[1] - m[2] * MIN));
  a -= (b - a) * 0.03;
  const x = (t) => L + clamp((t - a) / (b - a), 0, 1) * (W - L - R), c = type === "r" ? "var(--st-rocket)" : type === "d" ? "var(--st-debris)" : "var(--st-payload)", ex = x(end || now), right = ex > W * 0.6;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="Each forecast and its window, oldest first">${ex - (right ? 150 : 0) > 100 ? '<text x="0" y="16">Message sent</text>' : ""}`
    + dayMarks(a, b, clamp(Math.floor((W - L - R) / 58), 1, 8)).map(([t, l]) => `<path d="M${x(t)} 28V${H - 24}" stroke="var(--st-line)"/>${l ? `<text x="${x(t)}" y="${H - 5}" text-anchor="middle">${dm(t)}</text>` : ""}`).join("")
    + `<path d="M${ex} 22V${H - 24}" stroke="${end ? "var(--st-ok)" : "var(--st-accent-hi)"}" stroke-width="1.5"/><text class="x-w" x="${right ? Math.min(Math.max(ex + 4, end ? 172 : 0), W) : ex - 4}" y="16" text-anchor="${right ? "end" : "start"}">${end ? "Came down " + dmh(end) : "Now"}</text>`
    + v.map((m, i) => {
      const y = 34 + i * rh + rh / 2, p = x(m[1] - m[2] * MIN), q = x(m[1] + m[2] * MIN);
      return `<text x="${L - 10}" y="${y + 5}" text-anchor="end">${dmh(m[0])}</text><rect x="${p}" y="${y - 5}" width="${Math.max(3, q - p)}" height="10" rx="5" fill="${c}" opacity=".45"/><circle cx="${x(m[1])}" cy="${y}" r="4.5" fill="#fff"/><text class="x-w" x="${ex > q + 2 && ex < q + 66 ? ex + 8 : q + 8}" y="${y + 5}">${win(m[2])}</text>`;
    }).join("") + "</svg>";
}
/* one forecast's window against the clock */
function clock(el, m, type, now) {
  const due = ms(m[1]), a = due - m[2] * MIN, b = due + m[2] * MIN, W = el.clientWidth, lo = Math.min(a, now), x = (t) => 6 + (t - lo) / (b - lo) * (W - 12), H = 92, f = x(due), n = x(now), s = x(a);
  const t = (X, y, words, anchor, k = "") => `<text class="${k}" x="${X}" y="${y}" text-anchor="${anchor}">${words}</text>`, edge = Math.max(64, W * 0.12), side = (X) => X < edge ? "start" : X > W - edge ? "end" : "middle";
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="Window from ${dmh(a)} to ${dmh(b)} UTC, forecast ${dmh(due)}"><path d="M6 46H${W - 6}" stroke="var(--st-line)" stroke-dasharray="3 5"/>`
    + `<rect x="${s}" y="39" width="${x(b) - s}" height="14" rx="7" fill="${type === "r" ? "var(--st-rocket)" : "var(--st-payload)"}" opacity=".45"/><path d="M${f} 32V60" stroke="#fff" stroke-width="3" stroke-linecap="round"/><path d="M${n} 32V60" stroke="var(--st-accent-hi)" stroke-width="1.5"/>`
    + t(f, 20, "Forecast " + hm(due), side(f), "x-w") + (Math.abs(n - s) > 90 ? (s + 48 > W - 150 ? t(Math.max(84, Math.min(s, W - 150)), 80, "Opens " + hm(a), "end") : t(s, 80, "Opens " + hm(a), side(s))) : "")
    + t(W - 6, 80, "Closes " + dmh(b), "end") + t(n, Math.abs(n - f) < 110 ? 80 : 20, "Now", side(n)) + "</svg>";
}
/* the height since launch, a day at a time, with numbered turning points; read by pointer, press or arrow keys */
function height(el, v, marks) {
  const W = el.clientWidth, H = 230, L = 46, a = v[0][0], b = v[v.length - 1][0], most = Math.max(...v.map((p) => p[1])), step = most > 2000 ? 1000 : 100, mx = Math.ceil(most / step) * step;
  const x = (t) => L + (t - a) / (b - a || 1) * (W - L - 14), y = (k) => 26 + (1 - k / mx) * (H - 54);
  // breaks where days are missing, so a gap is not drawn as a steady height
  let line = ""; v.forEach((p, i) => { line += `${i && p[0] - v[i - 1][0] < 40 * DAY ? "L" : "M"}${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`; });
  let k = v.length - 1;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="Average height by day">${[0, mx / 2, mx].map((q) => `<path d="M${L} ${y(q)}H${W}" stroke="var(--st-line)"/><text x="${L - 8}" y="${y(q) + 5}" text-anchor="end">${num(q)}</text>`).join("")}<text x="0" y="12">km</text>`
    + `<path d="${line}" fill="none" stroke="var(--st-payload)" stroke-width="2.5" stroke-linejoin="round"/>${marks.map((m, i) => `<circle cx="${x(m[0])}" cy="${y(m[1])}" r="9" fill="var(--st-panel)" stroke="var(--st-accent-hi)" stroke-width="1.5"/><text class="x-w" x="${x(m[0])}" y="${y(m[1]) + 5}" text-anchor="middle">${i + 1}</text>`).join("")}`
    + `<g></g><text x="${L}" y="${H - 6}">${f2(a, { month: "short", year: "numeric" })}</text><text x="${W}" y="${H - 6}" text-anchor="end">${f2(b, { day: "numeric", month: "short", year: "numeric" })}</text></svg>`;
  const g = el.querySelector("g"), show = () => { const p = v[k], X = x(p[0]); g.innerHTML = `<path d="M${X} 22V${H - 28}" stroke="var(--st-control)"/><circle cx="${X}" cy="${y(p[1])}" r="5" fill="#fff"/><text class="x-w" x="${clamp(X, L + 90, W - 100)}" y="14" text-anchor="middle">${dmy(p[0])}: ${num(Math.round(p[1]))} km</text>`; };
  show();
  const go = (e) => { const X = e.clientX - el.getBoundingClientRect().left; let d = 1e9; v.forEach((p, i) => { const q = Math.abs(x(p[0]) - X); if (q < d) { d = q; k = i; } }); show(); };
  el.onpointermove = (e) => e.pointerType === "mouse" && go(e); el.onclick = go;
  el.onkeydown = (e) => { const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (!d) return; e.preventDefault(); k = clamp(k + d * (e.shiftKey ? 30 : 1), 0, v.length - 1); show(); };
}
/* a drawing to scale from the recorded sizes, beside a person; "" without a length and a width. sized: the page gives the sizes in its own words
   (an object's page, under Size), so the caption doesn't repeat them */
function sketch([len, dia, sp, shape], name, sized) {
  if (!len || !dia) return "";
  const flat = len < dia * 0.5, pan = /pan|panel|dish|ant/i.test(shape || "") && sp > (flat ? dia : Math.max(dia, len)) * 1.05, L = flat ? dia : len, D = flat ? len : dia, V = pan && !flat ? sp : D, Z = pan && flat ? sp : L;
  const W = 460, H = pan && !flat && V > 12 ? 230 : flat ? 110 : 150, s = Math.min((W - 60) / (Z + 2.4), (H - 40) / Math.max(V, 1.8), 46), bx = (W - (Z + 2.4) * s) / 2, cy = (H - 26) / 2 + 4, ox = bx + 2.4 * s + (Z - L) / 2 * s, g = cy + Math.max(V, 1.8) * s / 2, ph = 1.7 * s, px = bx + 0.5 * s;
  const f = 'fill="var(--st-payload)" fill-opacity=".28" stroke="var(--st-payload)" stroke-width="1.5"';
  const p = !pan ? "" : flat ? `<rect x="${bx + 2.4 * s}" y="${cy - Math.max(2, D * s / 2)}" width="${Z * s}" height="${Math.max(4, D * s)}" ${f} stroke-dasharray="4 3"/>` : `<rect x="${ox + L * s * 0.4}" y="${cy - V * s / 2}" width="${Math.max(6, L * s * 0.2)}" height="${V * s}" ${f} stroke-dasharray="4 3"/>`;
  return `<figure class="x-re-sk"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(name)} drawn to scale beside a person">${p}<rect x="${ox}" y="${cy - Math.max(2, D * s / 2)}" width="${Math.max(3, L * s)}" height="${Math.max(4, D * s)}" rx="${Math.min(6, D * s * 0.2)}" ${f}/>`
    + `<g fill="var(--st-fg)"><circle cx="${px}" cy="${g - ph + ph * 0.075}" r="${Math.max(1, ph * 0.075)}"/><path d="M${px - ph * 0.12} ${g - ph * 0.8}h${ph * 0.24}v${ph * 0.36}h${-ph * 0.05}v${ph * 0.44}h${-ph * 0.14}v${-ph * 0.44}h${-ph * 0.05}z"/></g></svg>`
    + `<figcaption>${sized ? "Drawn to scale" : `${flat ? `${dia} m wide, ${len} m thick` : `${len} m long, ${dia} m wide`}${pan ? `, ${sp} m across its panels` : ""}`}, beside a person 1.7 m tall.${note(`<p>Drawn to scale from the sizes in ${GCAT}. The shape is simplified${pan ? ", and the panels’ depth isn’t recorded" : ""}.</p>`)}</figcaption></figure>`;
}

// ---------------------------------------------------------------- Coming down soon
function soonPage(root, A) {
  const $ = (s) => root.querySelector(s), NOW = ms(A.now), M = flatMap(A.map), list = $("#fx-list");
  for (const r of [...A.soon, ...A.late]) { r.E = ms(r.due); r.z = r.E + r.window * MIN; }
  const late = new Set(A.late), byId = new Map([...A.soon, ...A.late].map((r) => [r.id, r])), star = (r) => r.starlink ?? /^Starlink/.test(r.name);
  // each filter splits today's rows and answers something people ask
  const FL = { type: ["Object type", Object.fromEntries(["p", "r", "d", "u"].filter((k) => A.soon.some((r) => r.type === k)).map((k) => [k, [{ p: "Payloads", r: "Rocket bodies", d: "Debris", u: "Type not given" }[k], (r) => r.type === k]]))],
    fleet: ["Fleet", { s: ["Starlink", star], o: ["Everything else", (r) => !star(r)] }],
    weight: ["Weight", { h: ["500 kg or more", (r) => r.kg >= 500], l: ["Under 500 kg", (r) => r.kg > 0 && r.kg < 500] }],
    window: ["Window", { n: ["±10 hours or less", (r) => r.window <= 600], b: ["Wider than ±10 hours", (r) => r.window > 600] }] };
  if (A.soon.some((r) => r.high)) FL.high = ["High interest", { y: ["Marked", (r) => r.high], n: ["Not marked", (r) => !r.high] }];
  const on = Object.fromEntries(Object.keys(FL).map((k) => [k, ""]));
  let sel = A.soon.find((r) => r.E >= NOW) || A.soon[0] || A.late[0] || null, city = "", open = new Set(["a"]);
  const fits = (r, skip) => Object.entries(FL).every(([k, [, o]]) => k === skip || !on[k] || o[on[k]][1](r)), shown = () => A.soon.filter((r) => fits(r) && (!city || r.over[city])), filtered = () => Object.values(on).some(Boolean);
  const SEG = [["a", "Next 24 hours", () => shown().filter((r) => r.E - NOW <= DAY)], ["b", "In 1 to 3 days", () => shown().filter((r) => r.E - NOW > DAY && r.E - NOW <= 3 * DAY)],
    ["c", "After 3 days", () => shown().filter((r) => r.E - NOW > 3 * DAY)], ["o", "Past their forecast time", () => city ? [] : A.late.filter((r) => fits(r))],
    ["l", "Very low, with no forecast yet", () => city || on.weight || on.window || on.high ? [] : A.low.filter((r) => fits(r))]];
  const segOf = (r) => late.has(r) ? "o" : r.E - NOW <= DAY ? "a" : r.E - NOW <= 3 * DAY ? "b" : "c";
  const xy = (r) => r.lat === null || r.lon === null ? null : M.dot(r.lon, r.lat, 12);
  const mark = (r) => `<i class="x-sw x-fx-${r.type}" title="${DOT[r.type]}"></i>`, hi = (r) => r.high ? '<span class="x-fx-hi" title="High interest">●<span class="x-re-sr"> High interest</span></span>' : "";

  function drawMap() {
    if (!$("#fx-map")) return;
    const q = shown(), k = M.W / Math.max(300, $("#fx-map").clientWidth), z = k > 1.6 ? 1.5 : 1, p = sel && xy(sel);
    let s = sel ? (sel.band === null || late.has(sel) ? "" : M.band(sel.band)) + (sel.path?.length ? M.path(sel.path) : "") : "";
    for (const r of q) { const c = r !== sel && xy(r); if (c) s += `<circle class="x-fx-dot x-fx-pick x-fx-${r.type}" cx="${c[0].toFixed(1)}" cy="${c[1].toFixed(1)}" r="${k > 1.6 ? 11 : 7}" data-id="${r.id}" tabindex="0" role="button" aria-label="${esc(r.name)}, ${dmh(r.E)} UTC"><title>${esc(r.name)}, ${dmh(r.E)} UTC, ${win(r.window)}</title></circle>`; }
    if (p) s += `<circle class="x-fx-ring" cx="${p[0]}" cy="${p[1]}" r="${15 * z}"/><circle class="x-fx-dot x-fx-${sel.type}" cx="${p[0]}" cy="${p[1]}" r="${7 * z}"/>`;
    if (city) { const [la, lo] = A.cities[city], [a, b] = M.at(lo, la), e = a + (12 + city.length * 9) * k > M.W;
      s += `<path d="M${a - 7 * k} ${b}h${14 * k}M${a} ${b - 7 * k}v${14 * k}" stroke="#fff" stroke-width="${2 * k}"/><text x="${a + (e ? -11 : 11) * k}" y="${b - 8 * k}" text-anchor="${e ? "end" : "start"}" style="font-size:${15 * k}px;stroke-width:${4 * k}px">${city}</text>`; }
    $("#fx-map").innerHTML = M.svg(s, "Where each object could come down", "x-re-big");
    const all = A.soon.filter((r) => fits(r)), n = q.length, times = q.map((r) => r.over[city]).sort((a, b) => a - b), mid = times[times.length >> 1];
    $("#fx-over").innerHTML = !city ? "" : `<div class="x-re-ov"><p><b>Passing over isn’t a forecast of landing in ${city}.</b> ${A.sea ? `About ${A.sea}% of these paths is over sea, and ` : ""}ESA knows of no injuries from falling debris.${A.safe} <span>${n ? `${n} of ${all.length} ${n === 1 ? "crosses" : "cross"} within 300 km of ${city} before ${n === 1 ? "its window closes" : "their windows close"}${mid > 1 ? `, typically ${mid === 2 ? "twice" : mid + " times"}${n > 1 ? " each" : ""}` : ""}.`
      : `None of the ${all.length} crosses within 300 km of ${city} before its window closes.`}</span></p><button type="button" class="x-re-tl" data-clear-city>Show all ${all.length}</button></div>`;
  }
  function where(r) {
    if (late.has(r)) return `Its window has closed with no final message from Space-Track.${r.seen && ms(r.seen) > r.z ? ` It was still in orbit on ${dmh(ms(r.seen))} UTC, so it has outlasted its forecast.` : ""}`;
    const b = r.band, first = b === null ? "" : b >= 80 ? "Could come down almost anywhere: its orbit passes over nearly every latitude." : `Could come down anywhere between ${b.toFixed(1)}° S and ${b.toFixed(1)}° N (shaded), the latitudes its orbit passes over.`;
    if (!r.path.length) return first;
    const turns = r.window / (r.period || 90), t = Math.round(turns);
    return `${first} The window is about ${t < 1 ? "less than one trip" : one(t, "trip")} round the Earth each way${turns > 3 ? "; the line shows the 3 closest, brightest at the forecast time" : "; the line is that path, brightest at the forecast time"}.`.replace("about less", "less");
  }
  function drawCard() {
    if (!$("#fx-info")) return;
    if (!sel) { $("#fx-info").innerHTML = ""; return; }
    const r = sel, over = city && r.over?.[city];
    $("#fx-info").innerHTML = `<div class="x-re-card"><div class="x-re-cap"><h3>${mark(r)}${esc(r.name)}${hi(r)}<span>${late.has(r) ? "was forecast for " : ""}${dmh(r.E)} UTC, ${win(r.window)}</span></h3><div><button type="button" class="x-re-tl" data-to-list>To the list</button><a class="x-re-btn" id="fx-open" href="${PAGE}${r.id}">Open its page</a></div></div>`
      + `<p class="x-hint">${over ? `Passes within 300 km of ${city} ${over === 1 ? "once" : over === 2 ? "twice" : over + " times"} before its window closes. ` : ""}${where(r)}${r.lat === null ? "" : " " + M.beyond(r.lat)}${note("<p>Dots: Space-Track’s point for each object when it’s 10 km up, coloured by type. Press a dot, or a row in the list, to see that object’s band and path.</p><p>The path comes from the latest public orbit and the point from Space-Track’s own forecast, so they can sit some distance apart.</p>")}</p>`
      + `<p class="x-re-qf"><span>${esc(r.kind)}</span><span>${esc(r.weight)}</span>${r.up ? `<span>In orbit for ${span(Math.max(1, Math.round((NOW - ms(r.up)) / DAY)))}</span>` : ""}</p></div>`;
  }
  function drawList() {
    const Q = SEG.map(([k, t, f]) => [k, t, f()]), n = shown().length;
    let days = 1; const pos = (h) => clamp((h + days * 24 * 0.09) / (days * 24 * 1.09) * 100, 0, 100);
    const wrap = (r, c) => `<div class="x-re-rw"${r === sel ? " data-on" : ""}>${c}<a class="x-re-go" href="${PAGE}${r.id}" aria-label="Open the page for ${esc(r.name)}">Page <i aria-hidden="true">›</i></a></div>`, name = (r) => `<span class="x-re-n">${mark(r)}<b>${esc(r.name)}</b>${r.high ? hi(r) : ""}</span>`;
    const row = (r) => {
      const h = (r.E - NOW) / HR, w = r.window / 60, a = pos(h - w), b = pos(h + w), nx = r.next ? `${r.next} h` : "None given", spot = r.lat === null ? "Not given" : point(r.lat, r.lon), sent = dmh(ms(r.sent));
      return wrap(r, `<button type="button" class="x-re-fr" data-id="${r.id}" aria-pressed="${r === sel}">${name(r)}<span class="x-re-f">${dmh(r.E)}</span><span class="x-re-w">${win(r.window)}</span><span class="x-re-tk" aria-hidden="true"><i class="x-re-now" style="left:${pos(0)}%"></i><i class="x-re-wi x-fx-${r.type}" style="left:${a}%;width:${Math.max(0.8, b - a)}%"></i><i class="x-re-pt" style="left:${pos(h)}%"></i></span>`
        + `<span class="x-re-m1">${sent}</span><span class="x-re-m2">${nx}</span><span class="x-re-m3">${r.place ? `<span>${esc(bare(r.place))}</span><small>${spot}</small>` : spot}</span><span class="x-re-px"><span>Message ${sent}</span><span>Next report ${r.next ? "after " + nx : "not given"}</span><span>At 10 km: ${r.place ? esc(bare(r.place)) + ", " : ""}${spot}</span></span></button>`);
    };
    const axis = (v) => { days = clamp(Math.ceil((Math.max(...v.map((r) => r.z)) - NOW) / DAY), 1, 10);
      return `<div class="x-re-rw x-re-hd" aria-hidden="true"><div class="x-re-fr"><span>Object</span><span>Forecast (UTC)</span><span>Window</span><span class="x-re-ax">${Array.from({ length: days + 1 }, (_, d) => `<i style="left:${pos(d * 24)}%${d === days ? ";transform:translateX(-100%)" : ""}">${d ? (days < 3 || d % 2 === days % 2 && d > 1 ? `+${d} d` : "") : "now"}</i>`).join("")}</span><span>Message (UTC)</span><span>Next report</span><span>At 10 km over</span></div><span></span></div>`; };
    const past = (r) => wrap(r, `<button type="button" class="x-re-fr x-re-lt" data-id="${r.id}" aria-pressed="${r === sel}">${name(r)}<span>Was forecast for ${dmh(r.E)}, ${win(r.window)}</span><span class="x-re-mu">${r.seen && ms(r.seen) > r.z ? `Still in orbit on ${dmh(ms(r.seen))}` : "No word yet"}</span></button>`);
    const low = (r) => `<div class="x-re-rw"><div class="x-re-fr x-re-lt">${name(r)}<span>About ${r.km} km up on ${dmh(ms(r.seen))}</span><span class="x-re-mu">${r.launched ? `Launched ${r.launched}` : ""}</span></div><a class="x-re-go" href="/sat_visualisation#v=1&amp;sat=${r.id}" aria-label="See ${esc(r.name)} on the live globe">Globe <i aria-hidden="true">›</i></a></div>`;
    const WORDS = { o: "Their window has closed and Space-Track hasn’t confirmed a fall. They aren’t in the counts above.", l: "This isn’t a forecast. Space-Track has sent no message about these, and one with working engines can stay up. They’re under 240 km, where the air is thick enough to pull most things down within weeks." };
    const choice = (k, [t, o]) => { const b = A.soon.filter((r) => fits(r, k) && (!city || r.over[city])); return `<label>${t}<select data-filter="${k}"><option value="">Any (${b.length})</option>${Object.entries(o).map(([v, [l, f]]) => `<option value="${v}"${on[k] === v ? " selected" : ""}>${l} (${b.filter(f).length})</option>`).join("")}</select></label>`; };
    list.innerHTML = `<div class="x-phead"><h2>${filtered() || city ? `${n} of ${one(A.soon.length, "open forecast")}` : "Every open forecast"}</h2><span class="x-lt">Press a row to see it on the map</span></div>`
      + (A.soon.length ? `<div class="x-re-fb">${Object.entries(FL).map(([k, v]) => choice(k, v)).join("")}${filtered() ? '<button type="button" class="x-re-tl" data-clear>Clear filters</button>' : ""}</div>` : "")
      + (n || !A.soon.length ? "" : `<p class="x-hint">No open forecast matches ${city ? "that place" + (filtered() ? " and those filters" : "") : "those filters"}.</p>`)
      + `<div class="x-re-sgs">${Q.filter((q) => q[2].length).map(([k, t, v]) => { const o = open.has(k); return `<section class="x-re-sg"><button type="button" class="x-re-gh" data-seg="${k}" aria-expanded="${o}">${t}<span>${v.length}${o || k === "o" || k === "l" ? "" : `, from ${dmh(v[0].E)}`}</span></button>${o ? (WORDS[k] ? `<p class="x-hint">${WORDS[k]}</p>` : axis(v)) + v.map(k === "o" ? past : k === "l" ? low : row).join("") : ""}</section>`; }).join("")}</div>`;
  }
  function draw() {
    const q = shown(); if (q.length && !q.includes(sel) && (!late.has(sel) || filtered() || city)) sel = q[0];
    if (!SEG.some(([k, , f]) => open.has(k) && f().length)) { const s = SEG.find(([, , f]) => f().length); if (s) open.add(s[0]); }
    drawMap(); drawCard(); drawList();
  }
  function pick(id) {
    sel = byId.get(id); drawMap(); drawCard();
    list.querySelectorAll("[data-id]").forEach((b) => { const s = +b.dataset.id === id; b.setAttribute("aria-pressed", String(s)); b.parentNode.toggleAttribute("data-on", s); });
    if ($("#fx-map")) bring($("#fx-map"), $(".x-re-cap"));
    S0.selected = id; did();
  }
  root.addEventListener("click", (e) => {
    const b = (s) => e.target.closest(s); let q;
    if (b("[data-clear]")) { for (const k in on) on[k] = ""; draw(); list.querySelector("select")?.focus({ preventScroll: true }); }
    else if (b("[data-clear-city]")) { city = $("#fx-city").value = ""; draw(); $("#fx-city").focus({ preventScroll: true }); }
    else if (q = b("[data-seg]")) { const k = q.dataset.seg; if (!open.delete(k)) open.add(k); drawList(); list.querySelector(`[data-seg="${k}"]`).focus({ preventScroll: true }); }
    else if (b("[data-to-list]")) { const g = segOf(sel); if (!open.has(g)) { open.add(g); drawList(); } toRow(list.querySelector(`[data-id="${sel.id}"]`)); }
    else if (q = b("[data-id]")) pick(+q.dataset.id);
  });
  root.addEventListener("change", (e) => {
    if (e.target.id === "fx-city") { city = e.target.value; draw(); }
    else if (e.target.dataset.filter) { const k = e.target.dataset.filter; on[k] = e.target.value; open = new Set(["a"]); draw(); list.querySelector(`[data-filter="${k}"]`).focus({ preventScroll: true }); }
  });
  root.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.matches("circle[data-id]")) { e.preventDefault(); const id = +e.target.dataset.id; pick(id); $("#fx-open")?.focus({ preventScroll: true }); } });
  draw(); onWidth(root, drawMap);
}

// ---------------------------------------------------------------- one object's page
function objectPage(root, A) {
  const $ = (s) => root.querySelector(s), NOW = ms(A.now), end = A.end ? ms(A.end) : null, sk = $("#fx-sketch"), fu = $("#fx-funnel");
  if (sk) { const s = sketch(A.size, A.name, true); sk.hidden = !s; sk.innerHTML = s; sk.parentNode.classList.toggle("x-one", !s); }
  let heights = null, marks = [];
  const charts = () => {
    if (fu) { if (A.messages.length === 1 && A.open) clock(fu, A.messages[0], A.type, NOW); else funnel(fu, A.messages, A.type, NOW, A.exact ? end : null); }
    if (heights) height($("#fx-height"), heights, marks);
  };
  charts(); onWidth(root, charts);
  fetch(`/data/history/${A.id}.json`).then((r) => r.ok ? r.json() : null).then((doc) => {
    if (!doc || !root.isConnected) return;
    const v = doc.days.day.map((d, i) => [ms(d), doc.days.mean_height_km[i]]).filter((p) => p[1] !== null && (!end || p[0] <= end + DAY));
    if (v.length < 6) return;
    const last = v[v.length - 1];
    if (v.length >= 12) {   // its turning points: working height reached, coming down, under 300 km
      const top = Math.max(...v.map((p) => p[1])), near = top < 1200 ? 12 : top * 0.01, up = v.find((p) => p[1] >= top - near), down = v.findLast((p) => p[1] >= top - near), low = v.find((p) => p[0] > down[0] && p[1] < 300), km = num(Math.round(top));
      if (up[0] - v[0][0] > 10 * DAY) marks.push([up[0], up[1], `reached its greatest height, about ${km} km`]);
      if (down[0] - up[0] > 30 * DAY && last[0] - down[0] > 5 * DAY) marks.push([down[0], down[1], `began to come down after ${span(Math.round((down[0] - up[0]) / DAY))} near ${km} km`]);
      if (low && low[0] - down[0] > 5 * DAY) marks.push([low[0], low[1], `passed below 300 km, ${span(Math.max(2, Math.round(((end || NOW) - low[0]) / DAY)))} ${end ? "before the end" : "ago"}`]);
    }
    heights = v; $("#fx-life").hidden = false;
    $("#fx-life ol").innerHTML = (A.up ? `<li><i></i><b>${dmy(ms(A.up))}</b><span>launched</span></li>` : "") + marks.map((m, i) => `<li><i>${i + 1}</i><b>${dmy(m[0])}</b><span>${m[2]}</span></li>`).join("")
      + `<li><i></i><b>${end ? esc(A.ended.replace(/,.*/, "")) : dmy(last[0])}</b><span>${end ? `came down${A.place ? " over " + esc(A.place) : ""}` : `about ${num(Math.round(last[1]))} km up`}</span></li>`;
    height($("#fx-height"), v, marks); S0.heights = v.length;
  }).catch(() => {});
}

// ---------------------------------------------------------------- Re-entered objects
/* a list file ({fields, lists, records}) as objects, with what the page asks of each worked out once */
function decode(doc) {
  const at = Object.keys(doc.lists).map((k) => [doc.fields.indexOf(k), doc.lists[k]]);
  return doc.records.map((a, i) => {
    for (const [j, list] of at) if (a[j] !== null) a[j] = list[a[j]];
    const r = {}; doc.fields.forEach((f, j) => { r[f] = a[j]; });
    r.key = r.satcat_id || `n${i}-${r.date}`; r.T = ms(r.date); r.placed = r.latitude !== null; r.lat = r.latitude; r.lon = r.longitude; r.unsure = !!r.place_uncertain;
    r.star = r.kind === 5; r.year = +r.date.slice(0, 4);
    return r;
  });
}
const precise = (r) => r.date_precision.replace("?", ""), rough = (r) => r.date_precision.endsWith("?");
const when = (r) => { const p = precise(r), q = rough(r); return p === "year" ? `about ${r.year}` : p === "month" ? `${q ? "about " : ""}${f2(r.T, { month: "long", year: "numeric" })}` : `${q ? "about " : ""}${dmy(r.T)}${p === "day" ? "" : `, ${hm(r.T)} UTC`}`; };
const shortWhen = (r) => { const p = precise(r), q = rough(r) ? " ?" : ""; return (p === "year" ? String(r.year) : f2(r.T, p === "month" ? { month: "short", year: "numeric" } : { day: "numeric", month: "short", year: "numeric" })) + q; };
const HOWS = ["Fell by itself", "Steered down", "Landed", "Lost in an accident", "Not recorded"];
const TYPES = { P: ["Payload", "Payloads", "--st-payload"], R: ["Rocket body", "Rocket bodies", "--st-rocket"], D: ["Debris", "Debris", "--st-debris"] };
const HOW_COLOUR = ["--st-how-re", "--st-how-de", "--st-how-la", "--st-how-fl", "--st-inactive"];
const operator = (r) => (r.operator || "Not recorded").replace("SpaceX/Seattle", "SpaceX");
const RUSSIA = new Set(["Russian Federation", "Russia", "USSR", "Soviet Union"]);

function historyPage(root, box) {
  const doc = read(root, "rx-ev-data"), held = read(root, "rx-messages"), KIND = doc.kinds, NOW = ms(held.now), css = (v) => getComputedStyle(root).getPropertyValue(v).trim() || "#8b98a8";
  const recent = decode(doc).sort((a, b) => b.T - a.T), colours = new Map();
  let all = null, asked = null, rows = [], sel = null, here = [], pane = "re", group = "when", open = new Set(), full = new Set(), figures = false, by = "type";
  const F = { t: "", w: "y1", k: "all", h: "all", c: "all", m: "all" };
  const ten = NOW - 3652.5 * DAY, WHEN = { y1: "Past 12 months", ...(box.dataset.list ? { y10: "Past 10 years", all: `Since ${box.dataset.since}` } : {}) };
  const WHAT = { all: ["Everything", () => true], ns: ["All but Starlink", (r) => !r.star], P: ["Payloads", (r) => r.type === "P"], sl: ["Starlink", (r) => r.star], R: ["Rocket bodies", (r) => r.type === "R"], D: ["Debris", (r) => r.type === "D"], crew: ["Crewed ships", (r) => r.kind === 3], stn: ["Space stations", (r) => r.kind === 4] };
  const HOW = { all: ["Any way", () => true], ...Object.fromEntries(HOWS.map((h, i) => [`h${i}`, [h, (r) => r.how === i]])) };
  const WHO = { all: ["Anyone", () => true], us: ["United States", (r) => r.owner === "United States"], cn: ["China", (r) => r.owner === "China"], ru: ["Russia and USSR", (r) => RUSSIA.has(r.owner)], ot: ["Everyone else", (r) => r.owner !== "United States" && r.owner !== "China" && !RUSSIA.has(r.owner)] };
  // keys start with a letter: an object lists number-like keys first, which would put "Any" last
  const HEAVY = { all: ["Any weight", () => true], t1: ["1 tonne or more", (r) => r.mass_kg >= 1000], kg100: ["100 kg to 1 tonne", (r) => r.mass_kg >= 100 && r.mass_kg < 1000], kg0: ["Under 100 kg", (r) => r.mass_kg > 0 && r.mass_kg < 100], n: ["Not recorded", (r) => !r.mass_kg] };
  const colour = (r) => { const k = by === "type" ? TYPES[r.type][2] : HOW_COLOUR[r.how]; if (!colours.has(k)) colours.set(k, css(k)); return colours.get(k); };
  const dot = (r) => `<i class="x-sw" style="background:${colour(r)}"></i>`, msg = (r) => held.held[r.satcat_id], pageOf = (r) => r.satcat_id ? `${PAGE}${r.satcat_id}` : null;

  const options = (o) => Object.entries(o).map(([v, l]) => `<option value="${v}">${Array.isArray(l) ? l[0] : l}</option>`).join("");
  box.innerHTML = `<section class="x-panel" id="rx-where"><div class="x-rx-gbox"></div><div class="x-phead"><h2>Where they came down</h2><div class="x-legend" id="rx-key" aria-live="polite"></div>
    <div class="x-re-by"><span id="rx-by">Colour by</span><div class="x-re-seg" role="group" aria-labelledby="rx-by"><button type="button" data-by="type" aria-pressed="true">Object type</button><button type="button" data-by="how" aria-pressed="false">How</button></div></div></div>
    <div class="x-re-fb"><label>Find<input id="rx-find" type="search" placeholder="Name or number" autocomplete="off"></label>${[["w", "When", WHEN], ["k", "What", WHAT], ["h", "How", HOW], ["c", "Whose", WHO], ["m", "Weight", HEAVY]].map(([k, t, o]) => `<label>${t}<select data-f="${k}">${options(o)}</select></label>`).join("")}</div>
    <div id="rx-card" aria-live="polite"></div></section><section class="x-panel" id="rx-list"></section>`;
  const $ = (s) => box.querySelector(s);
  const G = createGlobe($(".x-rx-gbox"), { base: box.dataset.cesium, colour, onSelect: (r, spot) => pick(r, { spot, from: "globe" }),
    alpha: (r) => F.w === "y1" ? 1 - 0.72 * Math.sqrt(clamp((NOW - r.T) / (365 * DAY), 0, 1)) : 0.75 });   // newest solid, a year ago at 0.28

  function needAll() {   // everything since 1957: fetched the first time a longer period or a search asks for it
    if (all || !box.dataset.list) return Promise.resolve();
    asked = asked || fetch(box.dataset.list).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((d) => { all = decode(d).sort((a, b) => b.T - a.T); }).catch(() => { asked = null; throw new Error("list"); });
    return asked;
  }
  const words = (r) => `${r.name} ${r.gcat_name || ""}`.toLowerCase();
  function find() {
    const t = F.t.trim().toLowerCase(), from = F.w === "y1" ? recent : all;
    const out = from.filter((r) => (F.w !== "y10" || r.T >= ten) && WHAT[F.k][1](r) && HOW[F.h][1](r) && WHO[F.c][1](r) && HEAVY[F.m][1](r) && (!t || words(r).includes(t) || String(r.satcat_id) === t));
    const exact = (r) => String(r.satcat_id) === t || r.name.toLowerCase() === t;
    return t ? out.sort((a, b) => exact(b) - exact(a) || (b.mass_kg || 0) - (a.mass_kg || 0)) : out;
  }
  /* opens on the past week's fall with the most messages, so the example is always a recent one */
  const example = () => F.t.trim() ? rows[0] || null : rows.filter((r) => r.T > NOW - 7 * DAY && msg(r)).sort((a, b) => msg(b).messages.length - msg(a).messages.length || b.T - a.T)[0] || rows.find((r) => r.placed) || rows[0] || null;
  async function update(typed = false) {
    const run = update.n = (update.n || 0) + 1;
    if (F.w !== "y1" && !all) { $("#rx-list").innerHTML = '<p class="x-hint">Loading everything since 1957…</p>'; try { await needAll(); } catch (e) { $("#rx-list").innerHTML = '<p class="x-hint">The full list could not be loaded. The past 12 months still work.</p>'; return; } if (run !== update.n) return; }
    rows = find();
    if (typed && F.t.trim() && !rows.length && F.w !== "all" && box.dataset.list) { F.w = "all"; $("[data-f=w]").value = "all"; return update(); }   // typing looks at every year before it says no; a period picked by hand is kept
    if (!sel || !rows.includes(sel)) { sel = rows.find((r) => sel && r.key === sel.key) || example(); here = []; }
    open = new Set(); full = new Set();
    drawKey(); G.show(rows.filter((r) => r.placed)); drawCard(); drawList(); G.select(sel, !!F.t.trim());
    S0.matching = rows.length;
  }
  function drawKey() {
    const p = rows.filter((r) => r.placed), items = by === "type" ? Object.keys(TYPES).filter((k) => p.some((r) => r.type === k)).map((k) => [TYPES[k][1], TYPES[k][2]]) : HOWS.map((h, i) => [h, HOW_COLOUR[i], i]).filter(([, , i]) => p.some((r) => r.how === i));
    $("#rx-key").innerHTML = items.map(([t, c]) => `<span><i class="x-sw" style="background:var(${c})"></i>${t}</span>`).join("") + (p.some((r) => r.unsure) ? '<span><i class="x-sw x-re-ring"></i>Place uncertain</span>' : "") + `<span>${num(p.length)} of ${num(rows.length)} placed${F.w === "y1" && p.length > 9 ? ", fainter is older" : ""}</span>`;
  }
  const HOW_WORDS = ["It fell by itself, slowed by thin air.", "It was steered down on purpose.", "It landed.", "It was lost in an accident."];
  /* what is known leads: where and after how long, when the record has no "how" */
  const known = (r) => `It came down${r.place ? ` over ${esc(r.place)}` : ""}${r.days_in_orbit === null ? "" : ` after ${span(r.days_in_orbit)} in orbit`}.`;
  function drawCard() {
    const r = sel, el = $("#rx-card");
    if (!r) { el.innerHTML = '<div class="x-re-card"><p>Nothing matches that. Try fewer words, or a longer period.</p></div>'; return; }
    const m = msg(r), T = [["re", "Re-entry"], ...(m ? [["ms", "Forecasts"]] : []), ["ob", "Object"]], page = pageOf(r), i = here.indexOf(r);
    if (!T.some((t) => t[0] === pane)) pane = "re";
    el.innerHTML = `<div class="x-re-card"><div class="x-re-cap"><h3>${dot(r)}${esc(r.name)}<span>${r.how === 1 ? "steered down" : r.how === 2 ? "landed" : "came down"} ${when(r)}</span></h3><div><button type="button" class="x-re-tl" data-to-list>To the list</button>${page ? `<a class="x-re-btn" id="rx-open" href="${page}">Open its page</a>` : ""}</div></div>`
      + (here.length > 1 ? `<div class="x-re-here"><span>${i + 1} of ${here.length} recorded at this spot</span><button type="button" data-step="-1" aria-label="Previous at this spot"${i ? "" : " disabled"}>‹</button><button type="button" data-step="1" aria-label="Next at this spot"${i < here.length - 1 ? "" : " disabled"}>›</button></div>` : "")
      + `<div class="x-re-tabs x-re-sub" role="tablist" aria-label="About ${esc(r.name)}">${T.map(([k, t]) => `<button type="button" role="tab" data-pane="${k}" aria-selected="${k === pane}" aria-controls="rx-pane"${k === pane ? "" : ' tabindex="-1"'}>${t}</button>`).join("")}</div><div class="x-re-pane" id="rx-pane" role="tabpanel"></div></div>`;
    tabs(el.querySelector(".x-re-tabs"), (b) => { pane = b.dataset.pane; figures = false; drawPane(); }); drawPane();
  }
  const fact = (a, b, c) => b ? `<div><dt>${a}</dt><dd>${b}${c ? `<small>${c}</small>` : ""}</dd></div>` : "";
  function drawPane() {
    const r = sel, m = msg(r), el = $("#rx-pane");
    if (pane === "ms") {
      el.innerHTML = `<p class="x-re-ld">${esc(m.said)}</p>${m.messages.length > 1 ? `<div class="x-re-ch"></div><button type="button" class="x-re-tl" data-figures aria-expanded="${figures}">${figures ? "Hide the figures" : `Show all ${m.messages.length} messages as figures`}</button>` : ""}`
        + (figures || m.messages.length === 1 ? `<div class="x-tscroll"><table class="x-rx-table x-fx-table"><thead><tr><th>Sent (UTC)</th><th>Forecast (UTC)</th><th>Window</th></tr></thead><tbody>${[...m.messages].reverse().map((q) => `<tr><td data-l="Sent (UTC)"><span>${dmh(ms(q[0]))}</span></td><td data-l="Forecast (UTC)"><span>${dmh(ms(q[1]))}</span></td><td data-l="Window"><span>${win(q[2])}</span></td></tr>`).join("")}</tbody></table></div>` : "");
      if (m.messages.length > 1) funnel(el.querySelector(".x-re-ch"), m.messages, r.type.toLowerCase(), NOW, ms(m.messages[m.messages.length - 1][1]));
    } else if (pane === "re") {
      const p = precise(r), q = rough(r);
      el.innerHTML = `<p class="x-re-ld">${r.how === 4 ? known(r) : HOW_WORDS[r.how]}</p><dl class="x-re-facts">`
        + fact("When", cap(when(r)), p === "month" || p === "year" ? "Known roughly" : `Known ${q ? (p === "day" ? "roughly" : "to about a minute") : p === "day" ? "to the day" : "to the minute"}`)
        + fact("Where", r.place ? esc(bare(r.place)) : "No place recorded", r.placed ? (r.awaiting_entry ? `${point(r.lat, r.lon)}, when 10 km up` : `${point(r.lat, r.lon, 0)}${r.unsure ? ", which GCAT marks uncertain" : ", to the nearest degree or so"}`) : "")
        + fact("How", HOWS[r.how] + (r.how === 4 && r.star && !r.awaiting_entry ? held.starlink : ""), r.awaiting_entry ? "The catalogue entry, which can say how, is still to come" : "")
        + fact("Forecasts", m ? one(m.messages.length, "message") : "None held", m || !held.since ? "" : `Ours start on ${held.since}`) + "</dl>";
    } else {
      el.innerHTML = `<p class="x-re-ld">${cap(an(KIND[r.kind].replace(/^(?!Starlink|Starship)./, (c) => c.toLowerCase())))}${r.days_in_orbit === null ? "" : `, in orbit for ${span(r.days_in_orbit)}`}.</p><dl class="x-re-facts">`
        + fact("Launched", r.launched ? dmy(ms(r.launched)) : "") + fact("Worked for", r.days_worked ? span(r.days_worked) : "") + fact("Weight", weight(r.mass_kg), r.mass_kg ? (r.mass_estimated ? "estimated, without fuel" : r.awaiting_entry ? "" : "without fuel") : "")
        + fact("Whose", esc(operator(r)), esc(r.owner || "")) + fact("Catalogue number", r.satcat_id) + "</dl>";
    }
  }
  const month = (t) => f2(t, { month: "long", year: "numeric" });
  const whenGroup = (r) => F.w === "y10" ? String(r.year) : F.w === "all" ? `${Math.floor(r.year / 10) * 10}s` : r.T > NOW - 7 * DAY ? "Past 7 days" : month(r.T) === month(NOW) ? `Earlier in ${f2(NOW, { month: "long" })}` : month(r.T);
  function drawList() {
    const t = F.t.trim(), groups = new Map(), of = (r) => t ? "Best match first" : group === "when" ? whenGroup(r) : group === "type" ? (r.star ? "Starlink satellites" : r.type === "P" ? "Other payloads" : TYPES[r.type][1]) : group === "who" ? (RUSSIA.has(r.owner) ? "Russia and USSR" : r.owner || "Not recorded") : HOWS[r.how];
    for (const r of rows) { const k = of(r); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(r); }
    let g = [...groups]; if (group !== "when" && !t) g.sort((a, b) => b[1].length - a[1].length);
    const many = g.length; if (many > 14 && !open.has("*")) g = g.slice(0, 14);
    if (!open.size && g.length) open.add(g[0][0]);
    const waiting = rows.filter((r) => r.awaiting_entry).length;
    const row = (r) => `<div class="x-re-rw2"${r === sel ? " data-on" : ""}><button type="button" class="x-re-rg" data-key="${esc(r.key)}" aria-pressed="${r === sel}"><span>${shortWhen(r)}</span><span class="x-re-c2"><b>${dot(r)}${esc(r.name)}</b>${r.awaiting_entry ? "<small>Awaiting catalogue entry</small>" : ""}</span><span class="x-re-c3">${KIND[r.kind]}</span><span class="x-re-c4">${HOWS[r.how]}</span><span class="x-re-c5">${r.days_in_orbit === null ? "Not known" : span(r.days_in_orbit)}</span><span class="x-re-c6">${r.place ? `<span>${esc(bare(r.place))}</span>${r.placed ? `<small>${point(r.lat, r.lon, 0)}${r.unsure ? " ?" : ""}</small>` : ""}` : "No place"}</span></button>`
      + (pageOf(r) ? `<a class="x-re-go" href="${pageOf(r)}" aria-label="Open the page for ${esc(r.name)}">Page <i aria-hidden="true">›</i></a>` : "<span></span>") + "</div>";
    $("#rx-list").innerHTML = `<div class="x-phead"><h2>${t ? `${one(rows.length, "match", "matches")} for “${esc(t)}”` : `${one(rows.length, "re-entry", "re-entries")}, newest first`}</h2>${t ? "" : `<div class="x-re-by"><span id="rx-gb">Group by</span><div class="x-re-seg" role="group" aria-labelledby="rx-gb">${[["when", "When"], ["type", "Object type"], ["who", "Country"], ["how", "How"]].map(([k, l]) => `<button type="button" data-group="${k}" aria-pressed="${group === k}">${l}</button>`).join("")}</div></div>`}</div>`
      + (t && F.w !== "all" && box.dataset.list ? `<button type="button" class="x-re-tl" data-every-year>Search every year since ${box.dataset.since}</button>` : "")
      + (waiting ? `<p class="x-hint">${waiting === 1 ? "1 recent fall is" : `${waiting} recent falls are`} from Space-Track’s final messages and ${waiting === 1 ? "is awaiting its" : "are awaiting their"} entry in GCAT, the catalogue behind this table.</p>` : "")
      + (rows.length ? '<div class="x-re-rg x-re-hd" aria-hidden="true"><span>Came down</span><span>Object</span><span>What</span><span>How</span><span>In orbit for</span><span>Place</span></div>' : '<p class="x-hint">Nothing matches those filters. <button type="button" class="x-re-tl" data-reset>Clear them</button></p>')
      + g.map(([k, v]) => { const o = open.has(k), n = full.has(k) ? Math.min(v.length, 200) : 8;
        return `<button type="button" class="x-re-gh" data-open="${esc(k)}" aria-expanded="${o}">${esc(k)}<span>${num(v.length)}</span></button>${o ? v.slice(0, n).map(row).join("") + (v.length > n ? (full.has(k) ? `<p class="x-hint">Showing the first ${num(n)} of ${num(v.length)}. Use the filters to narrow it.</p>` : `<button type="button" class="x-re-tl" data-full="${esc(k)}">Show ${v.length > 200 ? "200" : "all " + num(v.length)}</button>`) : "") : ""}`; }).join("")
      + (many > 14 && !open.has("*") ? `<button type="button" class="x-re-tl" data-more>Show ${many - 14} more groups</button>` : "");
  }
  function pick(r, { spot = null, from = "" } = {}) {
    sel = r; here = spot && spot.length > 1 ? spot : here.includes(r) && from === "step" ? here : []; figures = false;
    pane = from === "step" ? pane : msg(r) ? "ms" : "re";
    drawCard(); $("#rx-list").querySelectorAll("[data-key]").forEach((b) => { const s = b.dataset.key === String(r.key); b.setAttribute("aria-pressed", String(s)); b.parentNode.toggleAttribute("data-on", s); });
    G.select(r, from !== "globe"); bring($(".x-rx-gbox"), $(".x-re-cap")); S0.selected = r.name; if (from !== "link") did();
  }
  function toList() {
    const b = () => $(`#rx-list [data-key="${CSS.escape(String(sel.key))}"]`);
    if (!b()) { group = "when"; const k = F.t.trim() ? "Best match first" : whenGroup(sel); open.add("*"); open.add(k); full.add(k); drawList(); }
    toRow(b() || $("#rx-list .x-re-gh"));
  }
  const reset = () => { Object.assign(F, { t: "", w: "y1", k: "all", h: "all", c: "all", m: "all" }); $("#rx-find").value = ""; box.querySelectorAll("[data-f]").forEach((s) => { s.value = F[s.dataset.f]; }); update(); };
  box.addEventListener("click", (e) => {
    const b = (s) => e.target.closest(s), keep = (s) => $(s)?.focus({ preventScroll: true }); let q;
    if (b("[data-to-list]")) toList();
    else if (b("[data-reset]")) { reset(); keep("#rx-find"); }
    else if (q = b("[data-by]")) { by = q.dataset.by; box.querySelectorAll("[data-by]").forEach((x) => x.setAttribute("aria-pressed", String(x === q))); G.recolour(); drawKey(); drawCard(); drawList(); }
    else if (q = b("[data-step]")) { const d = +q.dataset.step; pick(here[here.indexOf(sel) + d], { from: "step" }); (($(`[data-step="${d}"]:not([disabled])`)) || $("[data-step]:not([disabled])"))?.focus({ preventScroll: true }); }
    else if (b("[data-figures]")) { figures = !figures; drawPane(); keep("[data-figures]"); }
    else if (q = b("[data-group]")) { group = q.dataset.group; open = new Set(); full = new Set(); drawList(); keep(`[data-group="${group}"]`); }
    else if (q = b("[data-open]")) { const k = q.dataset.open; if (!open.delete(k)) open.add(k); if (!open.size) open.add("-"); drawList(); keep(`[data-open="${CSS.escape(k)}"]`); }
    else if (q = b("[data-full]")) { const k = q.dataset.full; full.add(k); drawList(); keep(`[data-open="${CSS.escape(k)}"]`); }
    else if (b("[data-every-year]")) { sel = null; F.w = $("[data-f=w]").value = "all"; update().then(() => keep("#rx-find")); }
    else if (b("[data-more]")) { open.add("*"); drawList(); }
    else if (q = b("[data-key]")) pick(rows.find((r) => String(r.key) === q.dataset.key));
  });
  let typing = 0;
  $("#rx-find").addEventListener("input", (e) => { clearTimeout(typing); typing = setTimeout(() => { F.t = e.target.value; update(true); }, 200); });
  box.addEventListener("change", (e) => { if (e.target.dataset.f) { clearTimeout(typing); F.t = $("#rx-find").value; F[e.target.dataset.f] = e.target.value; update(); } });
  onWidth(root, () => { if (sel && pane === "ms") drawPane(); });
  // "See it among all re-entries" on an object's page opens this one at it
  const asks = location.hash.match(/^#object=(\d+)$/), want = asks && +asks[1];
  if (want && !recent.some((r) => r.satcat_id === want) && box.dataset.list) { F.w = "all"; $("[data-f=w]").value = "all"; }
  update().then(() => { const r = want && rows.find((x) => x.satcat_id === want); if (r) pick(r, { from: "link" }); S0.ready = true; });
}

// ---------------------------------------------------------------- the biggest objects: weight, and whether anyone steered them
function bigObjects(root, panel) {
  const W = read(root, "fx-big-words"), M = flatMap(W.map), HOW = ["var(--st-how-re)", "var(--st-how-de)"], STEPS = [10000, 5000, 2000, 1000];
  const NAMED = [6634, 6633, 16609, 13138, 10382, 21225, 32686, 37820, 41765];
  const KINDS = { "": ["Anything", () => true], r: ["Rocket stages", (r) => r.type === "R"], s: ["Spacecraft", (r) => r.type === "P" && r.kind !== 4], n: ["Space stations", (r) => r.kind === 4] };
  const YEARS = { "": ["Any year", () => true], n: ["Since 2010", (r) => r.year >= 2010], m: ["1990 to 2009", (r) => r.year >= 1990 && r.year < 2010], o: ["Before 1990", (r) => r.year < 1990] };
  const EITHER = { "": ["Either way", () => true], s: ["Steered down", (r) => r.how === 1], f: ["Fell by itself", (r) => r.how === 0] };
  let R = [], KIND = [], sel = null, floor = 5000, text = "", most = 8; const F = { k: "", y: "", h: "" };
  const $ = (s) => panel.querySelector(s), fits = (r) => KINDS[F.k][1](r) && YEARS[F.y][1](r) && EITHER[F.h][1](r), over = (k) => R.filter((r) => r.mass_kg >= k), shown = () => over(floor).filter(fits);
  const share = (q) => q.length ? q.filter((r) => r.how === 1).length / q.length : 0, pct = (v) => `${Math.round(v * 100)}%`, about = (v) => v > 0.46 && v < 0.54 ? "about half" : v > 0 && v < 0.12 ? `about 1 in ${Math.round(1 / v)}` : pct(v), tonnes = (k) => one(k / 1000, "tonne");
  const size = (m, k) => k * (phone() ? 0.68 : 1) * Math.max(floor <= 2000 ? 2 : 3.4, Math.sqrt(m / 1000) * (floor <= 2000 ? 1.7 : 2.5));
  const disc = (r) => `<i class="x-sw" style="background:${HOW[r.how]}"></i>`, clean = (s) => (s || "").replace(/\s*\([^)]*\)/g, "").trim();
  function map() {
    const q = shown(), pl = q.filter((r) => r.placed), el = $("#fx-big-map"), k = M.W / el.clientWidth, at = (r) => M.dot(r.lon, r.lat, size(r.mass_kg, k) + 6 * k);
    const discs = [0, 1].map((s) => `<path d="${pl.filter((r) => r.how === s && r !== sel).map((r) => { const [x, y] = at(r), a = size(r.mass_kg, k), d = a.toFixed(1), e = (2 * a).toFixed(1); return `M${(x - a).toFixed(1)} ${y.toFixed(1)}a${d} ${d} 0 1 0 ${e} 0a${d} ${d} 0 1 0 -${e} 0`; }).join("")}" fill="${HOW[s]}" fill-opacity="${floor <= 2000 ? 0.5 : 0.75}" stroke="var(--st-bg)" stroke-width="${floor <= 2000 ? 0 : 0.8 * k}"/>`).join("");
    let ring = ""; if (sel?.placed) { const [x, y] = at(sel), a = size(sel.mass_kg, k); ring = `<circle cx="${x}" cy="${y}" r="${a + 5 * k}" fill="none" stroke="#fff" stroke-width="${2.2 * k}"/><circle cx="${x}" cy="${y}" r="${a}" fill="${HOW[sel.how]}"/>`; }
    const taken = [], names = [sel, ...NAMED.map((i) => pl.find((r) => r.satcat_id === i))].filter((r, i, a) => r?.placed && a.indexOf(r) === i).map((r) => {   // a name that doesn't fit is left off, never overlapped
      const [x, y] = at(r), w = r.name.length * 7.6 * k, o = size(r.mass_kg, k) + (r === sel ? 9 : 5) * k;
      for (const [a, b] of [[x + o, y + 5 * k], [x - o - w, y + 5 * k], [clamp(x - w / 2, 2, M.W - w - 2), y - o - 4 * k], [clamp(x - w / 2, 2, M.W - w - 2), y + o + 14 * k]]) {
        const z = [a - 2, b - 13 * k, a + w + 2, b + 4 * k]; if (a < 0 || a + w > M.W || b < 12 * k || b > M.H || taken.some((c) => z[0] < c[2] && z[2] > c[0] && z[1] < c[3] && z[3] > c[1])) continue;
        taken.push(z); return `<text x="${a}" y="${b}" style="font-size:${14 * k}px;stroke-width:${4 * k}px">${esc(r.name)}</text>`;
      }
      return "";
    }).join("");
    el.innerHTML = M.svg(discs + ring + names, "Where the big objects came down", "x-re-bm");
    $("#fx-big-n").textContent = `On the map: the ${num(pl.length)} of ${num(q.length)} with a recorded place, ${num(pl.filter((r) => r.how === 1).length)} of them steered. The rest are in the list.`;
  }
  function card() {
    const r = sel, i = R.indexOf(r), p = W.pictures[r.satcat_id], fact = (a, b, c) => b ? `<div><dt>${a}</dt><dd>${b}${c ? `<small>${c}</small>` : ""}</dd></div>` : "", carried = clean(r.carried), n = r.same_model, s = r.same_model_steered, tilt = r.tilt_deg;
    const story = W.stories[r.satcat_id] || (r.type === "R" && carried ? `A used rocket stage. It carried ${esc(carried)} to orbit.` : "");
    $("#fx-big-card").innerHTML = `<div class="x-re-bc"><div><p class="x-re-mu">${i < 10 ? `Number ${i + 1} by weight` : `${num(i + 1)} of ${num(R.length)} by weight`}</p><h3>${esc(r.name)}</h3><p class="x-re-mu">${disc(r)} ${weight(r.mass_kg)}${r.mass_estimated ? ", estimated" : ""}, ${r.how === 1 ? "steered down" : "fell by itself"} ${when(r).replace(/,.*/, "")}</p>${story ? `<p>${story}</p>` : ""}`
      + (p ? `<figure><img src="${p.file}" width="${p.size[0]}" height="${p.size[1]}" alt="${esc(p.caption)}" loading="lazy"><figcaption>${esc(p.caption)}${note(`<p>Photo: ${esc(p.credit)}. Free to use with credit under <a href="https://www.nasa.gov/nasa-brand-center/images-and-media/" target="_blank" rel="noopener">NASA’s image rules</a>.</p>`)}</figcaption></figure>` : "") + sketch([r.length_m, r.width_m, r.span_m, r.shape], r.name)
      + `</div><div class="x-re-br"><section><h4>Getting up</h4><dl>${fact("Launched", r.launched ? dmy(ms(r.launched)) : "", [r.rocket ? esc(r.rocket) + " rocket" : "", r.site ? "from " + esc(r.site) : ""].filter(Boolean).join(", "))}${fact("Built by", esc(r.maker || operator(r)), esc(r.owner || ""))}${r.type === "R" ? fact("Carried", esc(carried)) : fact("Purpose", esc(r.purpose || ""))}</dl></section>`
      + `<section><h4>In orbit</h4><dl>${fact("Time up", r.days_in_orbit === null ? "" : span(r.days_in_orbit), r.days_worked ? "worked for " + span(r.days_worked) : "")}${fact("Height", r.orbit_high_km ? (Math.round(r.orbit_low_km) === Math.round(r.orbit_high_km) ? `${num(Math.round(r.orbit_high_km))} km` : `${num(Math.round(r.orbit_low_km))} to ${num(Math.round(r.orbit_high_km))} km`) : "", "the orbit GCAT lists for it")}${fact("Tilt", tilt ? `${tilt}°` : "", tilt ? `passed over everywhere up to ${Math.round(Math.min(tilt, 180 - tilt))}° north and south` : "")}</dl></section>`
      + `<section><h4>Coming down</h4><dl>${fact("When", cap(when(r)))}${fact("Over", r.place ? esc(bare(r.place)) : "No place recorded", r.placed ? point(r.lat, r.lon, 0) + (r.unsure ? ", uncertain" : "") + (M.beyond(r.lat) ? ", beyond the edge of the map" : "") : "")}${fact("How", r.how === 1 ? "Steered, with a last engine burn" : "By itself, slowed by thin air")}${n > 1 ? fact("Others like it", `${num(n - 1)} more ${esc(r.model)} came down`, s === 0 ? "none were steered" : s === n ? "all were steered" : `${num(s)} of all ${num(n)} were steered`) : ""}</dl></section>`
      + `<div class="x-re-st"><button type="button" class="x-re-btn x-re-quiet" data-big-step="-1"${i < 1 ? " disabled" : ""}>Next heavier</button><button type="button" class="x-re-btn x-re-quiet" data-big-step="1"${i >= R.length - 1 ? " disabled" : ""}>Next lighter</button>${r.satcat_id ? `<a class="x-re-btn" href="${PAGE}${r.satcat_id}">Open its page</a>` : ""}</div></div></div>`;
  }
  function list() {
    const t = text.trim().toLowerCase(), q = t ? R.filter((r) => fits(r) && `${r.name} ${r.gcat_name || ""} ${r.satcat_id}`.toLowerCase().includes(t)) : shown();
    $("#fx-big-list").innerHTML = !q.length ? `<p class="x-hint">${t ? "No object over a tonne matches that name and those filters." : "Nothing matches those filters."}</p>`
      : `<p class="x-hint">${t ? `${one(q.length, "match", "matches")}, any weight over a tonne` : `${num(q.length)} over ${tonnes(floor)}, ${pct(share(q))} steered`}</p><div class="x-re-rb x-re-hd" aria-hidden="true"><span>Weight</span><span>Object</span><span>What</span><span>Came down</span><span>How</span><span>Where</span></div>`
        + q.slice(0, most).map((r) => `<button type="button" class="x-re-rb" data-big="${esc(r.key)}" aria-pressed="${r === sel}"><span>${weight(r.mass_kg).replace(/ tonnes?/, " t")}</span><b>${esc(r.name)}</b><span class="x-re-mu">${KIND[r.kind]}</span><span>${r.year}</span><span>${disc(r)}${r.how === 1 ? "Steered" : "Fell"}</span><span>${r.place ? esc(bare(r.place)) : "Not recorded"}</span></button>`).join("")
        + (q.length > most ? `<button type="button" class="x-re-tl" data-big-more>Show ${Math.min(q.length - most, 40)} more</button>` : "");
  }
  const press = () => panel.querySelectorAll("[data-floor]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.floor === floor)));
  function pick(r, stay) {
    sel = r; if (r.mass_kg < floor) { floor = STEPS.find((k) => r.mass_kg >= k); press(); list(); }
    map(); card(); panel.querySelectorAll("[data-big]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.big === String(r.key))));
    if (!stay) bring($("#fx-big-card"), $("#fx-big-card h3").nextElementSibling);
    S0.big = r.name; did();
  }
  function start(doc) {
    KIND = doc.kinds; R = decode(doc); sel = R.find((r) => r.satcat_id === 6633) || R[0];
    const heavy = over(10000), est = R.filter((r) => r.mass_estimated).length, starts = Math.min(...R.map((r) => r.year));
    $("#fx-big-wait").remove();
    panel.insertAdjacentHTML("beforeend", `<p class="x-re-ld">Big objects are the ones most likely to reach the ground, so the safest way down is one last engine burn over empty sea. People did that for ${about(share(heavy))} of everything over 10 tonnes, but only ${about(share(R))} over 1 tonne.${note(`<p>From ${GCAT}, since ${starts}: ${num(R.length)} objects of a tonne or more that burned up or fell. Weights are without fuel, and ${num(est)} of them are estimates.</p><p>GCAT marks each one as “deorbited” or as “reentered… after natural decay”. It has no mark for “not known”, so some counted as falling may have been steered, and the true shares are probably higher. Many stages steered down within hours of launch aren’t listed.</p><p>Left out: anything built to land, crewed ships lost on the way home, and Starlink satellites, because how they came down isn’t recorded.</p>`)}</p>
      <div class="x-re-wt" role="group" aria-label="How heavy">${STEPS.map((k) => `<button type="button" data-floor="${k}" aria-pressed="${k === floor}"><b>Over ${tonnes(k)}</b>${pct(share(over(k)))} steered<span>${num(over(k).filter((r) => r.how === 1).length)} of ${num(over(k).length)}</span></button>`).join("")}</div>
      <div class="x-legend"><span><i class="x-sw" style="background:${HOW[1]}"></i>Steered down</span><span><i class="x-sw" style="background:${HOW[0]}"></i>Fell by itself</span><span>Bigger mark, heavier object</span></div><div id="fx-big-map"></div><p class="x-hint" id="fx-big-n"></p><div id="fx-big-card" aria-live="polite"></div>
      <h3 class="x-re-bh">Every big object, heaviest first</h3><div class="x-re-fb"><label>Find<input type="search" id="fx-big-find" placeholder="Name, such as Salyut" autocomplete="off"></label>${[["k", "What", KINDS], ["y", "When", YEARS], ["h", "How", EITHER]].map(([k, t, o]) => `<label>${t}<select data-big-f="${k}">${Object.entries(o).map(([v, [l]]) => `<option value="${v}">${l}</option>`).join("")}</select></label>`).join("")}</div><div id="fx-big-list"></div>`);
    map(); card(); list(); onWidth(root, map); S0.bigReady = R.length;
    $("#fx-big-find").addEventListener("input", (e) => { text = e.target.value; most = 8; list(); });
    panel.addEventListener("change", (e) => { const k = e.target.dataset.bigF; if (k) { F[k] = e.target.value; most = 8; map(); list(); } });
    panel.addEventListener("click", (e) => {
      const b = (s) => e.target.closest(s); let q;
      if (q = b("[data-floor]")) { floor = +q.dataset.floor; most = 8; press(); if (sel.mass_kg < floor) sel = over(floor)[0]; map(); card(); list(); }
      else if (q = b("[data-big-step]")) { const d = +q.dataset.bigStep; pick(R[R.indexOf(sel) + d], true); ($(`[data-big-step="${d}"]:not([disabled])`) || $("[data-big-step]:not([disabled])")).focus({ preventScroll: true }); }
      else if (b("[data-big-more]")) { most += 40; list(); }
      else if (q = b("button[data-big]")) pick(   // the section itself carries data-big, its list's address
        R.find((r) => String(r.key) === q.dataset.big));
      else if (b("#fx-big-map svg")) {   // the nearest mark within a finger's width
        const s = $("#fx-big-map svg").getBoundingClientRect(), k = M.W / s.width, x = (e.clientX - s.left) * k, y = (e.clientY - s.top) * k; let best = null, d = (20 * k) ** 2;
        for (const r of shown()) { if (!r.placed) continue; const [a, c] = M.dot(r.lon, r.lat, size(r.mass_kg, k) + 6 * k), v = (a - x) ** 2 + (c - y) ** 2; if (v < d) { d = v; best = r; } }
        if (best) pick(best);
      }
    });
  }
  // fetched when the section is nearly in sight, once
  const near = new IntersectionObserver((q) => {
    if (!q.some((x) => x.isIntersecting)) return; near.disconnect();
    fetch(panel.dataset.big).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(start).catch((e) => { S0.error = String(e); const w = $("#fx-big-wait"); if (w) w.textContent = "The biggest objects could not be loaded."; });
  }, { rootMargin: "800px" });
  near.observe(panel);
}

export function mount(root) {
  common(root);
  const soon = read(root, "fx-data"), object = read(root, "fx-one"), box = root.querySelector("#rx-ev2"), big = root.querySelector("#fx-big");
  if (soon) soonPage(root, soon);
  if (object) objectPage(root, object);
  if (box) historyPage(root, box);
  if (big && big.dataset.big) bigObjects(root, big);
  if (!box) S0.ready = true;
}
