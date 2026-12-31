// Past launches (D-143; owner's yes to round 3, 30 Dec 2026): the Every launch page, where one search and one set of choices drive the
// globe and the list together, and the page of one launch. app/core/launch_pages.py writes the words, the facts and the table of what
// a launch carried; this draws the globe, the list, the year strip and the lines. Loaded by assets/09_explore.js for every div.st-lv.
//
// The globe is one size on both pages, still or playing (FRAME). It moves only when something is pressed, never from scrolling.
// Every value from data goes through esc() before it is written as HTML; the notes (the ⓘ) are the server's own HTML.
import { StoryGlobe, place } from "./story_globe.js";
import { drawing } from "./launches_page.js";

const RAD = Math.PI / 180, DAY = 864e5, PAGE = "/events/launches/", NOW = Date.now();
const MONTHS = "January February March April May June July August September October November December".split(" ");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`), num = (n) => Number(n).toLocaleString("en-GB");
const many = (n, one, more) => `${num(n)} ${n === 1 ? one : more || one + "s"}`, day = (d, short) => { const m = MONTHS[+d.slice(5, 7) - 1]; return `${+d.slice(8, 10)} ${short ? m.slice(0, 3) : m} ${d.slice(0, 4)}`; };
const slug = (tag) => tag.toLowerCase().replace(/ /g, "-"), phone = () => innerWidth <= 820, reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const token = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const REACHED = 0, PARTLY = 1, FAILED = 2, OUTCOME = ["Reached orbit", "Partial success", "Failed", "Lost before lift-off", "Stopped before lift-off"];
const LOW = 0, HIGH = 1, BEYOND = 2, FELL = 3, UNKNOWN = 4, SATELLITE = 0, UP = 0, DOWN = 1, LOST = 2;
const COLOUR = { blue: token("--st-payload"), amber: token("--st-rocket"), gold: token("--st-story-next"), red: token("--st-fleet-bad"), lilac: token("--st-launch-high"), grey: token("--st-launch-silent"), site: token("--st-launch-site"), path: token("--st-launch-path"), dot: token("--st-launch-dot"), white: token("--st-story-on") };
const GOING = [["Low orbit", "below 2,000 km", COLOUR.blue], ["Higher orbits", "2,000 km and up", COLOUR.lilac], ["Moon and planets", "away from Earth", COLOUR.gold], ["Failed", "never got there", COLOUR.red], ["Not recorded", "path unknown", COLOUR.grey]];
/* the globe is drawn at this one size on both pages, whatever is chosen and whether or not it is playing */
const FRAME = (W, H) => (phone() ? { x: W / 2, y: H * .53, r: Math.min(W * .27, H * .26), grow: 1 } : { x: Math.max(W * .69, (W - 1240) / 2 + 850), y: H * .52, r: Math.min(H * .285, W * .175), grow: 1 });

const topEdge = () => Math.round(document.querySelector(".st-topbar")?.getBoundingClientRect().bottom || 0) + 6;
const bottomEdge = () => innerHeight - (parseFloat(token("--st-tabs-h")) || 0) - 8;
/* on a phone, a press that starts the globe brings it into sight */
function showSky(sky) { if (!phone()) return; const r = sky.getBoundingClientRect(); if (r.top < topEdge() || r.bottom > bottomEdge()) scrollBy({ top: r.top - topEdge(), behavior: "instant" }); }
function onWidth(root, draw) { let w = root.clientWidth, t = 0; new ResizeObserver(() => { if (root.clientWidth === w || !root.clientWidth) return; w = root.clientWidth; cancelAnimationFrame(t); t = requestAnimationFrame(draw); }).observe(root); }
async function copy(button, text, said) {
  const was = button.dataset.was || (button.dataset.was = button.textContent);
  try { await navigator.clipboard.writeText(text); button.textContent = said; if (window.sattrackDid) window.sattrackDid("link_copied"); } catch (e) { button.textContent = "Your browser blocked copying"; }
  setTimeout(() => { button.textContent = was; }, 4000);
}

// ---------------------------------------------------------------- the ⓘ notes
function notes(root) {
  let pop = null, from = null;
  const shut = (back) => { if (!pop) return; pop.remove(); pop = null; from.setAttribute("aria-expanded", "false"); if (back) from.focus(); from = null; };
  const onClick = (e) => {
    if (!root.isConnected) { document.removeEventListener("click", onClick); return; }
    const b = e.target.closest?.(".st-lv-in");
    if (!b || !root.contains(b)) { if (pop && !pop.contains(e.target)) shut(); return; }
    const same = from === b; shut(); if (same) return;
    pop = document.createElement("div"); pop.className = "st-lv-pop"; pop.setAttribute("role", "note"); pop.innerHTML = b.dataset.note; from = b; b.setAttribute("aria-expanded", "true"); root.append(pop);
    const r = b.getBoundingClientRect(), o = root.getBoundingClientRect(), h = pop.offsetHeight, below = r.bottom + h + 8 <= bottomEdge() || r.top - h - 8 < topEdge();
    pop.style.left = `${Math.max(12, Math.min(document.documentElement.clientWidth - pop.offsetWidth - 12, r.left - 30)) - o.left}px`;
    pop.style.top = `${(below ? r.bottom + 6 : r.top - h - 6) - o.top}px`;
  };
  document.addEventListener("click", onClick);
  root.addEventListener("keydown", (e) => { if (e.key === "Escape" && pop) { e.stopPropagation(); shut(true); } });
}

// ---------------------------------------------------------------- the globe
/* The Earth as it is turned when the page opens, held there: nothing on these pages moves with the clock. So once a picture has settled it
   is drawn no more until something is pressed, turned or resized: a page left open costs no battery */
class StillGlobe extends StoryGlobe {
  get gmst() { return this.turn ??= (280.46062 + 360.98564737 * (NOW / DAY - 10957.5)) % 360 * RAD; }
  get seconds() { return 0; }
  tick(now) {
    super.tick(now);
    const c = this.cam, at = [c.lat, c.lon, c.zoom, this.canvas.width, this.canvas.height].map((v) => v.toFixed(3)).join();
    this.calm = at === this.settled && !this.busy?.() && (this.still || now - this.since > 1300) ? (this.calm || 0) + 1 : 0; this.settled = at;
    if (this.calm > 2 && this.raf) { cancelAnimationFrame(this.raf); this.raf = null; this.calm = 0; }
  }
}
function openGlobe(root, config, status) {
  const sky = root.querySelector(".st-lv-sky"), canvas = sky.querySelectorAll("canvas"), off = (e) => { status.error = String(e?.message || e); sky.classList.add("is-off"); sky.querySelector(".st-lv-off").hidden = false; root.querySelectorAll(".st-lv-hint, #lv-lift, .st-lv-nw").forEach((x) => { x.hidden = true; }); return null; };
  if (!config.globe) return off("no globe here");
  try {
    const g = new StillGlobe(canvas[0], canvas[1], { ...config.globe, sky: "", frame: FRAME, font: getComputedStyle(root).fontFamily });
    for (const e of ["pointerdown", "pointermove"]) canvas[0].addEventListener(e, () => g.wake());
    new ResizeObserver(() => g.wake()).observe(canvas[0]);
    g.pictures.then(() => { g.calm = 0; g.wake(); sky.classList.add("is-drawn"); status.drawn = true; }).catch(off);
    const left = new MutationObserver(() => { if (!root.isConnected) { left.disconnect(); g.destroy(); } }); left.observe(document.body, { childList: true, subtree: true });
    status.globe = g; status.frame = () => FRAME(canvas[0].clientWidth, canvas[0].clientHeight);
    return g;
  } catch (e) { return off(e); }
}
const dotsOf = (states, gmst) => { const n = Math.max(1, states.length / 8), one = new Uint8Array(n).fill(1); return { ids: new Int32Array(n), states: states.length ? states : new Float32Array(8), count: states.length / 8, flags: { working: one, hot: one }, years: new Uint16Array(n), when: NOW, gmst }; };
/* whether the rocket set off southward: worked out from the tilt and where the sea lies */
const southward = (lat, lon, tilt) => (tilt > 90 ? !(lat > 45 || (Math.abs(lat) < 10 && lon < -30)) : lon < -100 || (lat > 30 && lon > 120));
/* a climb from the pad at the orbit's real tilt; heights are squeezed, so that a low orbit can be told from a high one */
function climb(lat, lon, tilt, going, height, sweep) {
  const t = tilt === null ? Math.abs(lat) : tilt, lean = Math.max(t > 90 ? 180 - t : t, Math.abs(lat) + .01), i = (t > 90 ? 180 - lean : lean) * RAD, N = 26, out = [];
  let start = Math.asin(Math.max(-1, Math.min(1, Math.sin(lat * RAD) / Math.sin(i)))); if (southward(lat, lon, t)) start = Math.PI - start;
  const node = lon * RAD - Math.atan2(Math.cos(i) * Math.sin(start), Math.cos(start));
  for (let k = 0; k <= N; k++) {
    const q = k / N, a = start + q * sweep * RAD, r = 1 + height * (going === BEYOND ? q ** 1.25 : going === FELL ? Math.sin(q * Math.PI * .72) : 1 - (1 - q) ** 2), x = Math.cos(a), y = Math.sin(a);
    out.push([r * (x * Math.cos(node) - y * Math.cos(i) * Math.sin(node)), r * (x * Math.sin(node) + y * Math.cos(i) * Math.cos(node)), r * y * Math.sin(i)]);
  }
  return out;
}
const pathOf = (l) => l.path || (l.path = climb(l.lat, l.lon, l.tilt_deg, l.going, l.going === FELL ? .1 : l.going === BEYOND ? 1.35 : l.going === UNKNOWN ? .12 : .11 + .13 * Math.log2(1 + Math.min(l.highest_km, 45000) / 900), [72, 105, 58, 13, 30][l.going]));

// ---------------------------------------------------------------- every launch
const GROUPS = { year: ["years", (l) => l.year], rocket: ["rockets", (l) => l.rocket], site: ["launch sites", (l) => l.site], by: ["countries", (l) => l.by] };
const FRESH = () => ({ q: "", years: null, month: 0, by: "", site: "", rocket: "", for: "", outcome: "", many: false, beyond: false, group: "year" });
const FLEW = (l) => l.outcome <= FAILED, grounded = (L) => { const n = L.filter((l) => !FLEW(l)).length; return n && n < L.length ? n : 0; };   // how many never lifted off, among others that did
const RESULT = { reached: (l) => l.outcome <= PARTLY, failed: (l) => l.outcome === FAILED, pad: (l) => l.outcome > FAILED };
const CREWED = "Human spaceflight", MANY = 50, MOST = 900, FIRST = 12;   // over MOST launches, those on the same path share a line

function read(doc) {
  const at = Object.fromEntries(doc.fields.map((f, i) => [f, i])), L = doc.lists, pick = (list, k) => (k === null ? null : L[list][k]);
  const all = doc.records.map((r, i) => {
    const v = (f) => r[at[f]], rocket = pick("rocket", v("rocket")), site = pick("site", v("site")), date = v("date");
    return { i, tag: v("tag"), date, year: +date.slice(0, 4), name: v("name") || "Unnamed launch", other: v("other_name"), site: site[0], where: site[1], lat: site[2], lon: site[3], by: pick("launched_by", v("launched_by")),
      rocket: rocket[0], version: pick("version", v("version")), outcome: v("outcome"), satellites: v("satellites"), up: v("satellites_up"), objects: v("objects"), purpose: pick("purpose", v("purpose")), fleet: pick("fleet", v("fleet")),
      beyond: v("beyond_earth"), wrong: v("wrong_orbit"), payloads: v("payloads"), tilt_deg: v("tilt_deg"), highest_km: v("highest_km"), going: v("going"), via: null };
  });
  const flown = all.filter((l) => l.outcome <= FAILED);
  return { all, flown, first: flown[0].year, last: flown[flown.length - 1].year, paths: flown.some((l) => l.tilt_deg !== null) };
}
const tally = (list, key) => { const m = new Map(); for (const l of list) { const k = key(l); if (k !== null && k !== undefined && k !== "") m.set(k, (m.get(k) || 0) + 1); } return [...m].sort((a, b) => b[1] - a[1]); };
const placeOf = (l) => (l.where ? `${l.site}, ${l.where}` : l.site);
const outcomeOf = (l) => (l.wrong ? "Wrong orbit" : OUTCOME[l.outcome]), tone = (l) => (l.wrong ? "is-wrong" : l.outcome >= FAILED ? "is-bad" : "");
const carriedBy = (l) => {
  const craft = l.beyond || l.purpose === CREWED, word = (n) => (craft ? "spacecraft" : n === 1 ? "satellite" : "satellites");
  if (l.payloads && (l.payloads - l.satellites) / l.payloads >= .05) return `${num(l.payloads)} payloads, ${num(l.satellites)} catalogued`;
  if (!l.satellites) return "No satellite listed";
  const shared = /rideshare/i.test(`${l.name}${l.other}`) || /^(Transporter|Bandwagon)/.test(l.name), fleet = l.fleet && !shared && !(l.satellites === 1 && l.name.includes(l.fleet)) ? `${l.fleet} ` : "";
  return `${num(l.satellites)} ${fleet}${word(l.satellites)}`;
};
const stillUp = (l) => (l.outcome > FAILED || (l.outcome === FAILED && !l.wrong) ? "" : !l.objects ? "Not recorded" : l.satellites === 1 ? (l.up ? "Still up" : "Came down") : l.up ? `${num(l.up)} of ${num(l.satellites)} still up` : "All came down");

function everyPage(root, config, status) {
  const $ = (s) => root.querySelector(s), $$ = (s) => [...root.querySelectorAll(s)], sky = $("#lv-sky"), panel = $("#lv-panel");
  const globe = openGlobe(root, config, status);
  fetch(config.list).then((r) => { if (!r.ok) throw new Error(`list ${r.status}`); return r.json(); }).then((doc) => { if (root.isConnected) start(read(doc)); })
    .catch((e) => { status.error = String(e.message || e); panel.innerHTML = '<p class="st-lv-p">The list of launches could not load. Reload the page to try again.</p>'; });

  function start(D) {
    let Q = fromAddress(), list = [], flown = [], counted = [], sites = [], reach = [], names = null, wanted = 0, play = null, only = -1, open = null, more = {}, everyGroup = false, bundles = null, here = null, turned = false;
    if (globe) globe.busy = () => !!play;
    status.shown = () => ({ ...Q, listed: list.length, counted: counted.length, flown: flown.length, playing: !!play, names: !!names });

    // ---- the choices, kept in the address so a list can be shared ----
    function fromAddress() {
      const p = new URLSearchParams(location.search), q = FRESH(), known = { by: D.all.map((l) => l.by), site: D.all.map((l) => l.site), rocket: D.all.map((l) => l.rocket), for: D.all.map((l) => l.purpose) };
      for (const k of ["by", "site", "rocket", "for"]) if (p.get(k) && known[k].includes(p.get(k))) q[k] = p.get(k);
      q.q = (p.get("q") || "").slice(0, 80); if (RESULT[p.get("outcome")]) q.outcome = p.get("outcome"); if (GROUPS[p.get("group")]) q.group = p.get("group"); q.many = p.get("only") === "many"; q.beyond = p.get("only") === "beyond";
      const y = /^(\d{4})(?:-(\d{4}))?$/.exec(p.get("year") || "");
      if (y) { const a = clampYear(+y[1]), b = clampYear(+(y[2] || y[1])); q.years = [Math.min(a, b), Math.max(a, b)]; const m = +p.get("month"); if (a === b && m >= 1 && m <= 12) q.month = m; }
      else if (![...p.keys()].some((k) => ["q", "by", "site", "rocket", "for", "outcome", "only", "year"].includes(k))) q.years = [D.last, D.last];   // this year; in its first days, before a launch, the year just gone
      return q;
    }
    function clampYear(y) { return Math.max(D.first, Math.min(D.last, y)); }
    function toAddress() {
      const p = new URLSearchParams(), any = Q.q || Q.by || Q.site || Q.rocket || Q.for || Q.outcome || Q.many || Q.beyond;
      for (const k of ["q", "by", "site", "rocket", "for", "outcome"]) if (Q[k]) p.set(k, Q[k]);
      if (Q.many || Q.beyond) p.set("only", Q.many ? "many" : "beyond");
      if (Q.years) p.set("year", Q.years[0] === Q.years[1] ? Q.years[0] : Q.years.join("-")); else if (!any) p.set("year", "all");
      if (Q.month) p.set("month", Q.month); if (Q.group !== "year") p.set("group", Q.group);
      history.replaceState(history.state, "", `${location.pathname}?${p}`);
    }

    // ---- which launches ----
    const clean = (s) => s.toLowerCase().replace(/[/(,_)-]/g, " "), hay = (l) => l.hay || (l.hay = ` ${clean([l.name, l.other, l.rocket, l.version, placeOf(l), l.by, l.fleet, l.tag, l.purpose, day(l.date)].filter(Boolean).join(" "))}`);
    function match(skipSite) {
      const words = clean(Q.q).split(/\s+/).filter(Boolean), phrase = words.join(" ");
      return D.all.filter((l) => {
        l.via = null;
        if ((Q.years && (l.year < Q.years[0] || l.year > Q.years[1])) || (Q.month && +l.date.slice(5, 7) !== Q.month) || (Q.by && l.by !== Q.by) || (!skipSite && Q.site && l.site !== Q.site) || (Q.rocket && l.rocket !== Q.rocket)
          || (Q.for && l.purpose !== Q.for) || (Q.many && Math.max(l.satellites, l.payloads) < MANY) || (Q.beyond && !l.beyond) || (Q.outcome && !RESULT[Q.outcome](l))) return false;
        if (!words.length || words.every((w) => hay(l).includes(` ${w}`))) return true;
        const n = names && names[l.tag]; if (!n || !clean(n).includes(phrase)) return false;
        l.via = n.split("|").find((x) => clean(x).includes(phrase)); return !!l.via;
      });
    }
    const minute = (l) => Date.parse(l.date.length > 10 ? `${l.date}Z` : `${l.date}T12:00Z`);
    function period() {   // what a play runs through
      if (flown.length === 1) return [minute(flown[0]) - 1e5, minute(flown[0]) + 9e5];
      if (!Q.years) return [Date.UTC(D.first, 8, 1), NOW];
      return [Date.UTC(Q.years[0], Q.month ? Q.month - 1 : 0, 1), Math.min(NOW, Q.month ? Date.UTC(Q.years[0], Q.month, 1) : Date.UTC(Q.years[1] + 1, 0, 1))];
    }

    // ---- the globe: a line for each launch, or for each path when there are many ----
    function bundled() {
      if (!bundles) {
        const m = new Map();
        for (const l of D.flown) { if (l.going > BEYOND || l.tilt_deg === null || l.lat === null) continue; const t = Math.round(l.tilt_deg / 5) * 5, k = `${l.site}|${l.going}|${t}`; if (!m.has(k)) m.set(k, { going: l.going, launches: [], path: climb(l.lat, l.lon, t, l.going, [.2, .52, .9][l.going], [46, 52, 34][l.going]) }); m.get(k).launches.push(l); }
        bundles = [...m.values()];
      }
      return bundles;
    }
    const fits = (l) => only < 0 || only === l.going, colourOf = (l) => GOING[l.going][2];
    function draw(pen) {
      const x = pen.x, crowd = flown.length > MOST, so = play ? {} : null;
      if (D.paths && play) playing(pen, crowd, so);
      else if (D.paths && crowd) { for (const b of bundles) if (b.n && (only < 0 || only === b.going)) pen.line(b.path, { colour: GOING[b.going][2], width: Math.min(7, .8 + Math.sqrt(b.n) * .28), strength: .72, behind: .07 }); }
      else if (D.paths) { const few = flown.length < 40; for (const l of flown) if (fits(l) && l.lat !== null) pen.line(pathOf(l), { colour: colourOf(l), width: few ? 1.8 : 1.2, strength: few ? .85 : flown.length < 150 ? .62 : .45, behind: .05 }); }
      const near = [];
      for (const [s, n] of sites.slice(0, Q.site ? 1 : phone() ? 4 : 7)) {
        const P = place(s.lat, s.lon), o = pen.globe.project(P); if (!o[2] || near.some((a) => Math.hypot(a[0] - o[0], (a[1] - o[1]) * 1.5) < 62)) continue;
        near.push(o); pen.mark(P, s.site, num(so ? so[s.site] || 0 : n), { colour: COLOUR.site, side: o[0] < pen.globe.ctr[0] ? -1 : 1 });
      }
      x.globalAlpha = 1;
    }
    function playing(pen, crowd, so) {
      const x = pen.x, t = (performance.now() - play.from) / play.length, [a, b] = period(), rise = play.rise;
      if (t >= 1 + rise) { play = null; controls(); return; }
      const clock = a + Math.min(1, t) * (b - a), batches = [], heads = []; let left = 0;
      for (const l of flown) {
        const age = t - (minute(l) - a) / (b - a); if (age < 0) break;
        left++; so[l.site] = (so[l.site] || 0) + 1; if (!fits(l) || l.lat === null) continue;
        const P = pathOf(l), done = Math.min(1, age / rise), n = Math.max(2, Math.ceil(done * (P.length - 1)) + 1);
        if (crowd) {   // thousands of lines: drawn together, by colour, and each gone soon after its climb
          if (age > rise * 2) continue;
          const k = (done < 1 ? 0 : 5) + l.going, q = batches[k] || (batches[k] = []); let last = null;
          for (let i = 0; i < n; i += 2) { const w = globe.project(P[Math.min(i, n - 1)]); if (last && last[2] && w[2]) q.push(last[0], last[1], w[0], w[1]); last = w; if (done < 1 && i + 2 >= n && w[2]) heads.push(w[0], w[1]); }
          continue;
        }
        pen.line(P.slice(0, n), { colour: colourOf(l), width: done < 1 ? 2 : 1.1, strength: done < 1 ? 1 : .42, behind: done < 1 ? .12 : .04 });
        if (done < 1) { const H = globe.project(P[n - 1]); if (H[2] || P[n - 1].reduce((s, v) => s + v * v, 0) > 1.7) heads.push(H[0], H[1]); }
      }
      batches.forEach((q, k) => { x.strokeStyle = GOING[k % 5][2]; x.lineWidth = k < 5 ? 1.7 : 1; x.globalAlpha = k < 5 ? .95 : .3; x.beginPath(); for (let i = 0; i < q.length; i += 4) { x.moveTo(q[i], q[i + 1]); x.lineTo(q[i + 2], q[i + 3]); } x.stroke(); });
      x.globalAlpha = 1; x.fillStyle = COLOUR.white; x.beginPath(); const r = crowd ? 1.6 : 2.3; for (let i = 0; i < heads.length; i += 2) { x.moveTo(heads[i] + r, heads[i + 1]); x.arc(heads[i], heads[i + 1], r, 0, 7); } x.fill();
      const at = $("#lv-clock"); if (at) { const d = new Date(clock); at.textContent = `${Q.years ? `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ` : ""}${d.getUTCFullYear()}`; $("#lv-left").textContent = `${num(left)} of ${num(flown.length)} have left`; }
    }
    function view() {
      const s = Q.site && D.all.find((l) => l.site === Q.site); if (s && s.lat !== null) return { lat: Math.max(-50, Math.min(52, s.lat - 14)), lon: s.lon + 18, zoom: 1 };
      return { lat: 58, lon: -5, zoom: 1 };
    }
    function update(first) {
      play = null; only = -1; list = match(false); flown = list.filter(FLEW);
      counted = flown.length ? flown : list;   // one lost on the pad is listed, never counted or drawn with the launches that flew
      const count = (L) => tally(L, (l) => l.site).map(([k, n]) => [L.find((l) => l.site === k), n]).filter(([s]) => s.lat !== null);
      sites = count(flown); reach = count(match(true).filter(FLEW)); list = match(false);   // match() marks how each was found, so the list's own run is last
      if (!first) toAddress();
      if (globe) {
        const ids = new Set(flown); for (const b of bundled()) b.n = flown.length === D.flown.length ? b.launches.length : b.launches.filter((l) => ids.has(l)).length;
        const to = first || Q.site || turned ? view() : { lat: globe.to.lat ?? globe.cam.lat, lon: globe.to.lon ?? globe.cam.lon, zoom: 1 };
        globe.show({ mode: 0, flag: "hot", size: 1, hot: COLOUR.blue, view: to, spin: false, draw }); if (first) globe.cam = { ...globe.cam, ...to }; turned = !!Q.site;
      }
      side(); rows(); years(); status.ready = true;
    }

    // ---- beside the globe ----
    const title = () => (!Q.years ? "All years" : Q.month ? `${MONTHS[Q.month - 1]} ${Q.years[0]}` : Q.years[0] === Q.years[1] ? String(Q.years[0]) : Q.years.join(" to "));
    function side() {
      const one = Q.years && Q.years[0] === Q.years[1], today = new Date(), current = one && Q.years[0] === today.getUTCFullYear();
      if (!list.length) {
        panel.innerHTML = `<h2>Nothing matches${Q.years ? ` in ${title()}` : ""}</h2><p class="st-lv-p">${Q.years ? "It may have flown in another year." : "Try fewer words, or clear a choice below."}</p><div class="st-lv-act">${Q.years ? '<button type="button" class="st-lv-tl" id="lv-all-years">Look in all years</button>' : ""}<button type="button" class="st-lv-tl" id="lv-clear-here">Clear every choice</button></div>`;
        return;
      }
      const few = list.length <= 4, going = GOING.map((g, i) => [i, flown.filter((l) => l.going === i).length]).filter((g) => g[1]);
      const key = few ? `<ul class="st-lv-kc" aria-label="Matching launches">${list.map((l) => `<li><a href="${PAGE}${slug(l.tag)}"><i style="background:${GOING[l.going][2]}"></i><span>${esc(l.name)}<small>${day(l.date, 1)}</small></span></a></li>`).join("")}</ul>`
        : D.paths && globe && going.length ? `<ul class="st-lv-kc" aria-label="Where they were going">${going.map(([i, n]) => `<li><button type="button" id="lv-going-${i}" data-going="${i}" aria-pressed="false"><i style="background:${GOING[i][2]}"></i><span>${GOING[i][0]}<small>${GOING[i][1]}</small></span><b>${num(n)}</b></button></li>`).join("")}</ul>` : "";
      panel.innerHTML = `<h2>${title()}: ${many(counted.length, "launch", "launches")}${current && !Q.month ? " so far" : ""}</h2><div class="st-lv-pcr">${flown.length && D.paths && globe ? '<div class="st-lv-act" id="lv-play"></div>' : ""}${one ? `<label class="st-lv-sel st-lv-mo" for="lv-month">Month<select id="lv-month"><option value="0">Whole year</option>${MONTHS.map((m, i) => `<option value="${i + 1}"${current && i > today.getUTCMonth() ? " disabled" : ""}>${m}</option>`).join("")}</select></label>` : ""}</div>${key}<button type="button" class="st-lv-tl" id="lv-see">${few ? "See the details" : `See the list of ${num(counted.length)}`} <span aria-hidden="true">↓</span></button>`;
      if (one) $("#lv-month").value = Q.month; controls();
    }
    function controls() {   // the play button's place: its words change, its size and place don't
      const e = $("#lv-play"); if (!e) return; const had = e.contains(document.activeElement);
      e.innerHTML = play ? '<button type="button" class="st-lv-go" id="lv-stop">Stop</button><span class="st-lv-ck"><b id="lv-clock"></b><span id="lv-left"></span></span>'
        : `<button type="button" class="st-lv-go" id="lv-start">${flown.length === 1 ? "Watch it go up" : `Play ${Q.month ? MONTHS[Q.month - 1] : !Q.years ? `all ${D.last - D.first + 1} years` : title()}`}</button>`;
      if (had) e.querySelector("button").focus({ preventScroll: true });
    }
    function begin() { const ms = flown.length === 1 ? 5e3 : !Q.years || Q.years[0] !== Q.years[1] ? 42e3 : Q.month ? 11e3 : 26e3; play = { from: performance.now(), length: ms, rise: flown.length === 1 ? .6 : Math.min(.4, 2200 / ms) }; controls(); showSky(sky); globe.wake(); }
    const toList = () => $("#lv-list").scrollIntoView({ behavior: reduced() ? "instant" : "smooth" });

    // ---- the year strip ----
    const strip = $("#lv-years"), perYear = Object.fromEntries(tally(D.flown, (l) => l.year)), most = Math.max(...Object.values(perYear)), N = D.last - D.first;
    function years() {
      const s = Q.years, mine = Object.fromEntries(tally(counted, (l) => l.year)), all = !s && counted.length === D.flown.length, one = s && s[0] === s[1], W = strip.clientWidth || 600, H = 76, base = 56, x = (y) => 8 + (y - D.first) / N * (W - 16), h = (n) => base - n / most * 50, top = +Object.keys(perYear).find((y) => perYear[y] === most);
      const area = (m, fill) => `<path d="M${x(D.first)} ${base}${Array.from({ length: N + 1 }, (_, i) => `L${x(D.first + i).toFixed(1)} ${h(m[D.first + i] || 0).toFixed(1)}`).join("")}L${x(D.last)} ${base}Z" fill="${fill}"/>`, decades = []; for (let y = Math.ceil(D.first / 10) * 10; y <= D.last; y += 10) decades.push(y);
      const had = strip.contains(document.activeElement) && document.activeElement.id;
      strip.innerHTML = `<div class="st-lv-yh"><span>${s ? `<b>${one ? s[0] : s.join(" to ")}</b>` : "Launches each year. Press a year, or drag across several."}</span>${s ? `${one ? `<button type="button" class="st-lv-tl" id="lv-year-before" data-year="${s[0] - 1}" ${s[0] <= D.first ? "disabled" : ""}>‹ ${s[0] - 1}</button><button type="button" class="st-lv-tl" id="lv-year-after" data-year="${s[0] + 1}" ${s[0] >= D.last ? "disabled" : ""}>${s[0] + 1} ›</button>` : ""}<button type="button" class="st-lv-tl" id="lv-year-all" data-year="0">All years</button>` : ""}</div>
<div class="st-lv-yp" id="lv-year-line" tabindex="0" role="slider" aria-label="Year" aria-valuemin="${D.first}" aria-valuemax="${D.last}" aria-valuenow="${s ? s[1] : D.last}" aria-valuetext="${s ? s.join(" to ") : "All years"}"><svg viewBox="0 0 ${W} ${H}" aria-hidden="true">${s ? `<rect class="is-chosen" x="${(x(s[0]) - 4).toFixed(1)}" y="0" width="${(x(s[1]) - x(s[0]) + 8).toFixed(1)}" height="${base}"/>` : ""}${area(perYear, all ? "var(--st-launch-years)" : "var(--st-launch-dim)")}${all ? "" : area(mine, COLOUR.gold)}<path d="M8 ${base}.5H${W - 8}" stroke="var(--st-launch-dim)"/>${decades.map((y) => `<text x="${x(y)}" y="73" text-anchor="middle">${y}</text>`).join("")}${s ? "" : `<text class="is-top" x="${x(top) - 8}" y="13" text-anchor="end">${num(most)} in ${top}</text>`}</svg></div>`;
      if (had) (document.getElementById(had) && !document.getElementById(had).disabled ? document.getElementById(had) : $("#lv-year-line")).focus({ preventScroll: true });
    }
    const pickYears = (y) => { Q.years = y; Q.month = 0; open = null; update(); };
    strip.addEventListener("pointerdown", (e) => {
      const line = e.target.closest("#lv-year-line"); if (!line || e.button) return;
      const at = (v) => { const r = line.getBoundingClientRect(); return clampYear(Math.round(D.first + (v.clientX - r.left - 8) / (r.width - 16) * N)); }, a = at(e), end = () => { removeEventListener("pointerup", up); removeEventListener("pointercancel", end); };
      const up = (v) => { end(); const b = at(v); pickYears(a < b ? [a, b] : [b, a]); };
      addEventListener("pointerup", up); addEventListener("pointercancel", end);
    });
    strip.addEventListener("keydown", (e) => { const by = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[e.key]; if (e.target.id !== "lv-year-line" || !by) return; e.preventDefault(); const y = clampYear((Q.years ? Q.years[1] : D.last) + (Q.years ? by : 0)); pickYears([y, y]); });

    // ---- the list ----
    const row = (l) => `<tr><td>${day(l.date, 1)}</td><td><a href="${PAGE}${slug(l.tag)}">${esc(l.name)}</a><small>${esc(l.via ? `Carried ${l.via}` : carriedBy(l))}</small></td><td>${esc(l.version)}</td><td>${esc(l.site)}<small>${esc(l.where)}</small></td><td><span class="${tone(l)}">${outcomeOf(l)}</span><small class="st-lv-nl">${stillUp(l)}</small></td></tr>`;
    const table = (L) => `<table class="st-lv-lt st-lv-rows"><thead><tr><th>Date</th><th>Launch</th><th>Rocket</th><th>From</th><th>What happened</th></tr></thead><tbody>${L.map(row).join("")}</tbody></table>`;
    function rows() {
      const [plural, key] = GROUPS[Q.group], groups = tally(list, key), sets = new Map(groups.map(([k]) => [String(k), []])); if (Q.group === "year") groups.sort((a, b) => b[0] - a[0]);
      if (!open) open = new Set(groups.length ? [String(groups[0][0])] : []);
      for (let i = list.length - 1; i >= 0; i--) { const k = key(list[i]); if (sets.has(String(k))) sets.get(String(k)).push(list[i]); }
      const bad = list.filter((l) => l.outcome === FAILED).length;
      $("#lv-found").innerHTML = list.length ? `<b>${num(counted.length)}</b> ${counted.length === 1 ? "launch" : "launches"}${Q.month ? ` in ${MONTHS[Q.month - 1]}` : ""}${!Q.outcome && bad ? `, of which <b>${num(bad)}</b> failed` : ""}${grounded(list) ? `, and <b>${num(grounded(list))}</b> that never lifted off` : ""}` : "Nothing matches.";
      const phrase = clean(Q.q).trim().replace(/\s+/g, " "), best = phrase ? list.filter((l) => ` ${clean(`${l.name} ${l.other || ""}`)} `.includes(` ${phrase} `) || (l.via && clean(l.via) === phrase)) : [];
      const show = best.length && best.length < 9 && list.length > best.length;
      $("#lv-rows").innerHTML = (show ? `<div class="st-lv-gr"><h3>Closest match</h3>${table(best)}</div>` : "") + groups.slice(0, everyGroup ? groups.length : FIRST).map(([k], i) => {
        const L = sets.get(String(k)), on = open.has(String(k)), n = more[k] || 10, f = L.filter((l) => l.outcome === FAILED).length, no = grounded(L), usual = tally(L, Q.group === "site" ? (l) => l.rocket : placeOf)[0], label = Q.group === "site" ? placeOf(L[0]) : k;
        return `<div class="st-lv-gr"><button type="button" id="lv-set-${i}" data-set="${esc(k)}" aria-expanded="${on}"><i aria-hidden="true">›</i><b>${esc(label)}</b><span><b>${num(L.length - no)}</b> ${L.length - no === 1 ? "launch" : "launches"}</span><span class="st-lv-gf">${f ? `${num(f)} failed` : L.some(FLEW) ? "None failed" : ""}${no ? `, ${num(no)} never lifted off` : ""}</span><span class="st-lv-gl">${L.length > 1 && usual ? `${usual[1] === L.length ? "All" : "Most"} ${Q.group === "site" ? "on" : "from"} ${esc(usual[0])}` : ""}</span></button>${on ? `<div class="st-lv-pad">${table(L.slice(0, n))}${L.length > n ? `<button type="button" class="st-lv-tl" id="lv-more-${i}" data-more="${esc(k)}">Show ${Math.min(50, L.length - n)} more of ${num(L.length)}</button>` : ""}</div>` : ""}</div>`;
      }).join("") + (groups.length > FIRST ? `<div class="st-lv-gr"><button type="button" class="st-lv-tl st-lv-ga" id="lv-every-group">${everyGroup ? "Show fewer" : `Show all ${groups.length} ${plural}`}</button></div>` : "");
      for (const k of ["by", "site", "rocket", "for", "outcome"]) $(`#lv-pick-${k}`).value = Q[k];
      $$("[data-group]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.group === Q.group)));
    }
    const redo = (id) => { const y = document.getElementById(id)?.getBoundingClientRect().top; rows(); const b = document.getElementById(id); if (b) { scrollBy({ top: b.getBoundingClientRect().top - y, behavior: "instant" }); b.focus({ preventScroll: true }); } };
    function clear() { Q = { ...FRESH(), group: Q.group }; turned = true; open = null; $("#lv-find").value = ""; update(); }
    function download() {
      const cell = (v) => (/[",\n]/.test(v ?? "") ? `"${String(v).replace(/"/g, '""')}"` : v ?? ""), head = "launch,date,name,rocket,site,launched_by,outcome,payloads_carried,satellites_catalogued,satellites_still_in_orbit,page";
      const text = [head, ...list.map((l) => [l.tag, l.date, l.name, l.version, placeOf(l), l.by, outcomeOf(l), l.payloads || l.satellites, l.satellites, l.outcome >= FAILED && !l.wrong ? "" : l.up, `https://www.sattrackapp.com${PAGE}${slug(l.tag)}`].map(cell).join(","))].join("\n");
      const a = document.createElement("a"), url = URL.createObjectURL(new Blob(["\ufeff", text], { type: "text/csv" })); a.href = url; a.download = "sattrack-launches.csv"; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1e4); if (window.sattrackDid) window.sattrackDid("data_taken");
    }

    // ---- the filters' choices, most launches first ----
    const label = { site: placeOf };
    for (const [k, key] of [["by", (l) => l.by], ["site", (l) => l.site], ["rocket", (l) => l.rocket], ["for", (l) => l.purpose]]) $(`#lv-pick-${k}`).insertAdjacentHTML("beforeend", tally(D.flown, key).map(([v, n]) => `<option value="${esc(v)}">${esc(label[k] ? label[k](D.flown.find((l) => key(l) === v)) : v)} (${num(n)})</option>`).join(""));
    $("#lv-pick-outcome").insertAdjacentHTML("beforeend", [["reached", "Reached orbit"], ["failed", "Failed"], ["pad", "Lost before lift-off"]].map(([k, t]) => [k, t, D.all.filter(RESULT[k]).length]).filter((o) => o[2]).map(([k, t, n]) => `<option value="${k}">${t} (${num(n)})</option>`).join(""));
    $("#lv-find").value = Q.q;
    const tries = { beyond: (l) => l.beyond, crew: (l) => l.purpose === CREWED, many: (l) => Math.max(l.satellites, l.payloads) >= MANY, failed: RESULT.failed };
    $$("[data-try]").forEach((b) => { b.hidden = !D.flown.some(tries[b.dataset.try]); });   // a pick that would find nothing isn't offered
    const purpose = $("#lv-pick-for"); purpose.closest("label").hidden = purpose.options.length < 2;

    root.addEventListener("change", (e) => {
      const k = /^lv-pick-(\w+)$/.exec(e.target.id); if (k) { Q[k[1]] = e.target.value; open = null; update(); }
      if (e.target.id === "lv-month") { Q.month = +e.target.value; open = null; update(); $("#lv-month")?.focus({ preventScroll: true }); }
    });
    const find = $("#lv-find");
    find.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); find.blur(); toList(); } });
    find.addEventListener("input", () => {   // a search looks across every year, until a year is chosen again
      if (!Q.q && find.value) { Q.years = null; Q.month = 0; }
      Q.q = find.value.slice(0, 80); open = null; clearTimeout(wanted); wanted = setTimeout(search, 180);
    });
    async function search() {
      if (!names && Q.q.trim().length > 2) try { const r = await fetch(config.names); if (r.ok) names = (await r.json()).names; } catch (e) { status.names = String(e); }
      if (root.isConnected) update();
    }
    root.addEventListener("click", (e) => {
      const b = e.target.closest("button"), d = b?.dataset;
      if (e.target.closest(".st-lv-rows a, .st-lv-kc a") && window.sattrackDid) window.sattrackDid("launch_opened");   // opened here, not from a link elsewhere (app/core/visit_count.py)
      if (!b) { const tr = e.target.closest(".st-lv-rows tbody tr"); if (tr && !e.target.closest("a") && !String(getSelection())) tr.querySelector("a").click(); return; }
      if (b.id === "lv-start") begin(); else if (b.id === "lv-stop") { play = null; controls(); }
      else if (d.going) { only = only === +d.going ? -1 : +d.going; $$("[data-going]").forEach((x) => x.setAttribute("aria-pressed", String(+x.dataset.going === only))); globe.wake(); }
      else if (b.id === "lv-see") toList(); else if (b.id === "lv-all-years") pickYears(null);
      else if (b.id === "lv-clear" || b.id === "lv-clear-here") clear();
      else if (b.id === "lv-download") download();
      else if (d.year) pickYears(+d.year ? [+d.year, +d.year] : null);
      else if (d.try) { Q = { ...FRESH(), group: Q.group, beyond: d.try === "beyond", many: d.try === "many", for: d.try === "crew" ? CREWED : "", outcome: d.try === "failed" ? "failed" : "" }; find.value = ""; open = null; update(); }
      else if (d.group) { Q.group = d.group; open = null; more = {}; everyGroup = false; toAddress(); rows(); }
      else if (d.set) { open.has(d.set) ? open.delete(d.set) : open.add(d.set); redo(b.id); }
      else if (d.more) { more[d.more] = (more[d.more] || 10) + 50; redo(b.id); }
      else if (b.id === "lv-every-group") { everyGroup = !everyGroup; redo(b.id); }
    });
    if (globe) {   // a launch site on the globe can be pressed; a drag that starts on one still turns the globe
      const canvas = sky.querySelector("canvas"); let from = null;
      const near = (e) => { const r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; let best = null, least = 22; for (const [s] of reach) { const o = globe.project(place(s.lat, s.lon)); if (!o[2]) continue; const d = Math.hypot(o[0] - x, o[1] - y); if (d < least) { least = d; best = s; } } return best; };
      canvas.addEventListener("pointerdown", (e) => { from = [e.clientX, e.clientY]; });
      canvas.addEventListener("pointermove", (e) => { if (e.pointerType !== "touch") sky.classList.toggle("is-over", !e.buttons && !!near(e)); });
      canvas.addEventListener("click", (e) => { if (!from || Math.hypot(e.clientX - from[0], e.clientY - from[1]) > 6) return; const s = near(e); if (s) { Q.site = s.site; open = null; update(); showSky(sky); } });
      status.siteAt = (name) => { const s = reach.find(([v]) => v.site === name); return s ? globe.project(place(s[0].lat, s[0].lon)) : null; };
      globe.set(dotsOf(new Float32Array(0), globe.gmst));
    }
    addEventListener("popstate", back);
    function back() { if (!root.isConnected) { removeEventListener("popstate", back); return; } Q = fromAddress(); find.value = Q.q; open = null; update(true); if (Q.q) search(); }
    update(true); if (Q.q) search();   // a search in the address looks through the names of what each carried too
    let small = phone(); onWidth(root, () => { years(); if (small !== phone()) { small = phone(); side(); } });
  }
}

// ---------------------------------------------------------------- one launch
/* an orbit's shape and turn from its elements, drawn on today's Earth: J2 moves its plane from the day they were taken to now */
function orbit(o, part) {
  const [, motion, e, tilt, node, perigee, anomaly, epoch] = o, n = motion * 2 * Math.PI / 86400, a = Math.cbrt(398600.4418 / (n * n)), dt = (NOW - Date.parse(`${epoch}Z`)) / 1000, c = Math.cos(tilt * RAD), p = a * (1 - e * e), j = 1.5 * 1.08263e-3 * (6378.137 / p) ** 2 * n;
  const W = node * RAD - j * c * dt, w = perigee * RAD + j * (2 - 2.5 * Math.sin(tilt * RAD) ** 2) * dt; let E = part;
  if (part === undefined) { const M = anomaly * RAD + n * dt; E = M; for (let k = 0; k < 12; k++) E -= (E - e * Math.sin(E) - M) / (1 - e * Math.cos(E)); }
  const x = a * (Math.cos(E) - e) / 6378.137, y = a * Math.sqrt(1 - e * e) * Math.sin(E) / 6378.137, u = x * Math.cos(w) - y * Math.sin(w), v = x * Math.sin(w) + y * Math.cos(w);
  return [u * Math.cos(W) - v * c * Math.sin(W), u * Math.sin(W) + v * c * Math.cos(W), v * Math.sin(tilt * RAD)];
}
/* high orbits are drawn closer in, so every path fits the one globe size; the page says so */
const nearer = (P) => { const r = Math.hypot(...P), h = r - 1, k = (1 + (h < .3 ? h : .3 + .42 * (1 - Math.exp(-(h - .3) / 1.6)))) / r; return P.map((v) => v * k); };
const span = (d) => (d < 2 ? "1 day" : d < 60 ? `${Math.round(d)} days` : d < 700 ? `${Math.round(d / 30.44)} months` : d < 3653 ? `${(d / 365.25).toFixed(1).replace(".0", "")} years` : `${Math.floor(d / 365.25)} years`);

function onePage(root, config, status) {
  const $ = (s) => root.querySelector(s), D = JSON.parse($("#lv-data").textContent), [site, , lat, lon] = D.site, globe = openGlobe(root, config, status), sky = $("#lv-sky");
  const objects = D.objects.map((r, i) => ({ i, ...Object.fromEntries(D.fields.map((f, k) => [f, r[k]])) })), start = Date.parse(D.date.slice(0, 10)), today = Date.parse(D.today);
  const shade = (o) => (o.kind !== SATELLITE ? COLOUR.amber : o.end === UP && o.works ? COLOUR.blue : COLOUR.grey);
  let picked = -1, lift = 0, sketch = -1;
  const rocket = $("#lv-rocket"), [gcat, length, width, first, stages] = D.shape;
  const small = () => { const tall = phone() ? 120 : 170; if (sketch === tall) return; sketch = tall; rocket.innerHTML = drawing({ rocket: gcat, gcat_name: gcat, length_m: length, diameter_m: width, flag_boosters: first === 0, stages: stages || 2 }, tall / (length || 40), 5) + (length ? `<figcaption>${length} m</figcaption>` : ""); };
  small();

  if (globe) {
    const turn = (P) => { const g = globe.gmst; return [P[0] * Math.cos(g) + P[1] * Math.sin(g), -P[0] * Math.sin(g) + P[1] * Math.cos(g), P[2]]; };
    const live = D.orbits.map((o) => ({ o: objects[o[0]], at: nearer(orbit(o)), path: Array.from({ length: 145 }, (_, k) => turn(nearer(orbit(o, k / 72 * Math.PI)))) })), step = Math.max(1, Math.floor(live.length / 28));
    const states = new Float32Array(8 * live.length); live.forEach((s, i) => states.set(s.at, 8 * i)); globe.set(dotsOf(states, globe.gmst));
    const view = { lat: Math.max(-40, Math.min(46, (lat || 0) * .7)), lon: (lon || 0) + ((lon || 0) > 0 ? -14 : 14), zoom: 1 };
    if (live.length) {   // turned so that the first path is seen as a loop, not edge on
      const [a, b] = [turn(orbit(D.orbits[0], 0)), turn(orbit(D.orbits[0], 1.5))], N = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], m = Math.hypot(...N), edge = (v) => { const c = place(view.lat, v); return Math.abs((c[0] * N[0] + c[1] * N[1] + c[2] * N[2]) / m); };
      if (edge(view.lon) > .5) view.lon = [-45, -30, 30, 45].map((d) => (lon || 0) + d).sort((p, q) => edge(p) - edge(q))[0];
    }
    const pad = lat === null ? null : place(lat, lon), going = lat === null ? null : pathOf({ lat, lon, tilt_deg: D.tilt_deg, going: D.going, highest_km: D.highest_km });
    const scene = (v) => ({ mode: 2, flag: "hot", hot: COLOUR.dot, size: live.length > 60 ? 3 : 5, view: v, spin: false, draw(pen) {
      live.forEach((s, i) => { if (s.o.i === picked) pen.line(s.path, { colour: COLOUR.white, width: 2 }); else if (i % step === 0) pen.line(s.path, { colour: s.o.kind !== SATELLITE ? COLOUR.amber : s.o.works ? COLOUR.blue : COLOUR.path, width: 1.2, strength: live.length > 12 ? .45 : .8, behind: .22 }); });
      if (lift) {
        const t = (performance.now() - lift) / 5200;
        if (t > 1.5) lift = 0; else { const n = Math.max(2, Math.ceil(Math.min(1, t) * (going.length - 1)) + 1), P = going[n - 1], q = globe.project(P); pen.line(going.slice(0, n), { colour: COLOUR.white, width: 2.6 }); if (q[2]) { pen.x.fillStyle = COLOUR.white; pen.x.beginPath(); pen.x.arc(q[0], q[1], 3.4, 0, 7); pen.x.fill(); } }
      }
      if (pad) pen.mark(pad, site, "Left from here", { colour: COLOUR.gold });
      const s = live.find((v) => v.o.i === picked); if (s) pen.mark(turn(s.at), s.o.name, null, { colour: COLOUR.white });
    } });
    globe.busy = () => !!lift; globe.show(scene(view)); globe.cam = { ...globe.cam, ...view };
    status.pick = (i) => { picked = i; globe.show(scene({ lat: globe.cam.lat, lon: globe.cam.lon, zoom: 1 })); };
    status.lifting = () => !!lift; status.live = live.length;
    $("#lv-lift")?.addEventListener("click", () => { lift = performance.now(); showSky(sky); globe.wake(); });
  }

  // ---- how long each lasted ----
  const life = $("#lv-life"), rank = (o) => (o.end === UP ? "~" : o.ended || "!"), lines = [...objects].sort((a, b) => (rank(a) < rank(b) ? -1 : rank(a) > rank(b) ? 1 : 0)), few = lines.length <= 8;
  let on = null, geometry = null;
  function caption(o) {
    const up = o.end === UP, ended = o.ended && `${o.ended_vague ? `around ${o.ended.slice(0, 4)}` : `on ${day(o.ended)}`}, after ${span((Date.parse(o.ended) - start) / DAY)}`;
    $("#lv-cap").innerHTML = `<b>${esc(o.name || "Unnamed")}</b>, ${esc(o.owner)}. ${up ? `Still in orbit after ${span((today - start) / DAY)}${o.kind !== SATELLITE ? "" : o.works ? ", working" : ", no longer working"}.` : o.end === DOWN ? `Came down${ended ? ` ${ended}` : ""}.` : o.end === LOST ? "Lost from tracking." : "Left Earth orbit."}`;
  }
  function lifeLines() {
    if (!life) return;
    const W = life.clientWidth, rh = few ? (phone() ? 44 : 34) : Math.max(2.6, Math.min(9, 380 / lines.length)), top = few ? 8 : 4, H = top + rh * lines.length + 30, x1 = W - 4, x = (t) => 2 + (t - start) / Math.max(DAY, today - start) * (x1 - 2), y = (i) => top + rh * (i + .5) + (few ? 8 : 0), end = (o) => Math.max(5, o.end === UP ? x1 : o.ended ? x(Date.parse(o.ended)) : 2);
    const gap = Math.max(1, Math.ceil((today - start) / 315576e5 / (phone() ? 4 : 9))), every = [1, 2, 5, 10, 20].find((v) => v >= gap) || 20, last = new Date(today).getUTCFullYear(); let s = "";
    for (let v = Math.ceil((new Date(start).getUTCFullYear() + 1) / every) * every; v <= last; v += every) { const X = x(Date.UTC(v, 0, 1)); if (X > 24 && X < x1 - 10) s += `<path d="M${X.toFixed(1)} 0V${H - 24}" stroke="var(--st-line)"/><text x="${X.toFixed(1)}" y="${H - 6}" text-anchor="middle">${v}</text>`; }
    const cut = (t) => (t.length * 7.4 > W - 8 ? `${t.slice(0, Math.floor((W - 20) / 7.4))}…` : t), bar = few ? 3 : Math.max(1.4, rh * .5);
    lines.forEach((o, i) => {
      const X = end(o), Y = y(i).toFixed(1), up = o.end === UP; s += `<path d="M2 ${Y}H${X.toFixed(1)}" stroke="${shade(o)}" stroke-width="${bar}"${up ? "" : ' opacity=".72"'}/>${o.end === DOWN && rh > 3 ? `<circle cx="${X.toFixed(1)}" cy="${Y}" r="${few ? 4 : Math.min(2.6, bar)}" fill="${shade(o)}"/>` : ""}`;
      if (few) s += `<text class="is-name" x="2" y="${(y(i) - 8).toFixed(1)}">${esc(cut((o.name || "Unnamed") + (up ? (o.kind !== SATELLITE || o.works ? ", still up" : ", still up, silent") : o.ended ? `, came down ${o.ended_vague ? `around ${o.ended.slice(0, 4)}` : day(o.ended, 1)}` : "")))}</text>`;
    });
    const f = lines.findIndex((o) => o.end === UP); if (!few && f > 0) s += `<text class="is-count" x="${x1}" y="${Math.max(14, top + rh * f - 8).toFixed(1)}" text-anchor="end">${num(lines.length - f)} still up</text>`;
    life.innerHTML = `<svg height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true">${s}<path class="is-cursor" d=""/></svg>`; geometry = { rh, top, y, end }; if (on) mark(on);
  }
  function mark(o) { on = o; const i = lines.indexOf(o); life.querySelector(".is-cursor").setAttribute("d", `M2 ${geometry.y(i).toFixed(1)}H${geometry.end(o).toFixed(1)}`); caption(o); }
  if (life) {
    const at = (e) => lines[Math.max(0, Math.min(lines.length - 1, Math.floor((e.clientY - life.getBoundingClientRect().top - geometry.top) / geometry.rh)))], choose = (o) => { mark(o); status.pick?.(D.orbits.some((v) => v[0] === o.i) ? o.i : -1); };
    life.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse" && !e.buttons) mark(at(e)); }); life.addEventListener("click", (e) => choose(at(e)));
    life.addEventListener("keydown", (e) => { const by = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1, Home: -1e6, End: 1e6 }[e.key]; if (!by) return; e.preventDefault(); choose(lines[Math.max(0, Math.min(lines.length - 1, (on ? lines.indexOf(on) : -1) + by))]); });
    const kinds = [[(o) => o.kind === SATELLITE && o.end === UP && o.works, COLOUR.blue, "Satellite, working"], [(o) => o.kind === SATELLITE && !(o.end === UP && o.works), COLOUR.grey, "Satellite, no longer working"], [(o) => o.kind !== SATELLITE, COLOUR.amber, "Rocket stage or other part"]];
    $(".st-lv-ky").innerHTML = kinds.filter((k) => objects.some(k[0])).map((k) => `<span><i style="background:${k[1]}"></i>${k[2]}</span>`).join("");
    lifeLines(); caption(lines.filter((o) => o.kind === SATELLITE).sort((a, b) => (b.end === UP) - (a.end === UP) || b.works - a.works || String(b.ended).localeCompare(String(a.ended)))[0] || lines[0]);
  }

  // ---- how far a failed launch got ----
  const far = $("#lv-far");
  function height() {
    if (!far) return;
    const W = far.clientWidth, km = D.reached_km, most = Math.max(220, km * 1.15), H = 250, y = (v) => H - 26 - v / most * (H - 44), X = W * .62, level = (v, words) => `<path d="M0 ${y(v)}H${W}" stroke="var(--st-control)" stroke-dasharray="4 5"/><text x="0" y="${y(v) - 8}">${words}</text>`;
    const right = X + 12 + 90 < W;
    far.innerHTML = `<svg height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="Highest point ${num(km)} km"><path d="M0 ${y(0)}H${W}" stroke="var(--st-muted)"/>${most < 1500 ? level(100, "100 km: space begins") : ""}${most < 700 ? level(200, "200 km: about the lowest useful orbit") : ""}<path d="M${X} ${y(0)}V${y(km)}" stroke="var(--st-fleet-failed)" stroke-width="3"/><circle cx="${X}" cy="${y(km)}" r="5" fill="var(--st-fleet-bad)"/><text class="is-count" x="${right ? X + 12 : X - 12}" y="${Math.min(y(0) - 8, y(km) + 4)}" text-anchor="${right ? "start" : "end"}">${km < 1 ? "Under 1" : num(km)} km</text><text x="0" y="${H - 6}">The ground</text></svg>`;
  }
  height();

  root.addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.id === "lv-copy") copy(b, `https://www.sattrackapp.com${PAGE}${D.slug}`, "Copied the link");
    else if (b.id === "lv-objects-all") { root.querySelectorAll("#lv-objects tr[hidden]").forEach((r) => { r.hidden = false; }); b.hidden = true; }
    else if (b.id === "lv-show-lines" || b.id === "lv-show-list") { const l = b.id === "lv-show-lines"; $("#lv-show-lines").setAttribute("aria-pressed", String(l)); $("#lv-show-list").setAttribute("aria-pressed", String(!l)); $("#lv-lines").hidden = !l; $("#lv-objects").hidden = l; if (l) lifeLines(); }
  });
  onWidth(root, () => { small(); lifeLines(); height(); }); status.ready = true;
}

export function mount(root) {
  const config = JSON.parse(root.dataset.config || "{}"), status = window.sattrackLaunchHistory = { ready: false, error: null, page: root.dataset.page };
  notes(root);
  if (root.dataset.page === "every") everyPage(root, config, status); else if (root.dataset.page === "one") onePage(root, config, status); else status.ready = true;
}
