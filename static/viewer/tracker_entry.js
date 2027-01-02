// What to watch, the Tracker's own page (D-154; app/core/tracker_entry.py writes it). It draws the front page's globe
// (story_globe.js) from the front page's own dataset and worker. Choosing a spacecraft turns the globe to it, draws one
// trip round the Earth, and says what it is over, how high, and when it next passes above the chosen place; choosing a
// group lights it. The whole Earth is always in view. It turns only for a press or a drag, never because the page scrolls.
// Without this script, or without WebGL, every choice is the link into the tracker that the server wrote.
import { StoryGlobe, place } from "./story_globe.js";

const GOLD = "#e2b765", RED = "#e8564a", GREY = "#a9b6ca", RAD = Math.PI / 180, RE = 6378.137, REFRESH_MS = 20_000, DAYS = 2, UP = 10;
const KINDS = [[232, 86, 74], [150, 163, 184], [230, 159, 0], [167, 139, 250]];   // the tracker's four: working, inactive, rocket stages, debris
const SIZE = { starlink: 2.2, navigation: 5, weather: 4, stations: 7, dead: 2.2 }, ZOOM = { navigation: 0.28 };
const one = (s, e = document) => e.querySelector(s), all = (s, e = document) => [...e.querySelectorAll(s)];
const root = one("#page-tracker"), config = JSON.parse(root.dataset.config), chosen = JSON.parse(root.dataset.chosen), select = one("#wd-place"), phone = matchMedia("(max-width: 767.98px)");
const status = window.sattrackEntry = { ready: false, drawn: false, error: null, globe: null, pick: null, over, next: null };
const num = (v) => Math.round(v).toLocaleString("en-GB"), len = (p) => Math.hypot(...p);
const under = (p) => ({ lat: Math.asin(p[2] / len(p)) / RAD, lon: Math.atan2(p[1], p[0]) / RAD });
let globe = null, worker = null, pick = null, here = "London", spot = place(51.5, -0.1), lands = null, dragged = false;
const tracks = new Map();   // what the worker answered: a craft's trip ("trip <id>") and its next two days ("pass <id>")

// ---- where the visitor is looking from: kept by Passes only while "Remember on this device" is ticked; never sent ----
function saved() {
  try {
    const doc = JSON.parse(localStorage.getItem("sattrack.passes.v1") || "null"), p = doc && doc.v === 1 && doc.place;
    return p && Number.isFinite(Number(p.lat)) && Number.isFinite(Number(p.lon)) ? `${Number(p.lat)},${Number(p.lon)}` : null;
  } catch (e) { return null; }
}
function placed() { const o = select.selectedOptions[0]; spot = place(...o.value.split(",").map(Number)); here = o.dataset.said || o.textContent; }

// ---- in words: the country or ocean below (the server's own rule, app/core/place_words.py) ----
function over(lat, lon) {
  for (const [name, ring, [w, s, e, n]] of lands || []) {
    if (lon < w || lon > e || lat < s || lat > n) continue;
    let inside = false;
    for (let i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2)
      if ((ring[i + 1] > lat) !== (ring[j + 1] > lat) && lon < (ring[j] - ring[i]) * (lat - ring[i + 1]) / (ring[j + 1] - ring[i + 1]) + ring[i]) inside = !inside;
    if (inside) return name;
  }
  return "the " + sea(lat, lon);
}
function sea(lat, lon) {
  if (lat < -60) return "Southern Ocean"; if (lat > 66) return "Arctic Ocean"; if (lat > 30 && lat < 46 && lon > -6 && lon < 36) return "Mediterranean";
  if (lat > 9 && lat < 31 && lon > -98 && lon < -60 && !(lat < 18 && lon < -84) && lat - 9 > (-84 - lon) * 0.9) return lat < 21 ? "Caribbean" : lon < -82 ? "Gulf of Mexico" : "North Atlantic";
  if (lat >= 0 && lat < 23 && lon >= 100 && lon < 121) return "South China Sea"; if (lat > -11 && lat < 6 && lon > 95 && lon < 141) return "seas around Indonesia";
  const half = lat < 0 ? "South" : "North";
  if (lon >= 20 && lon < (lat < -10 ? 147 : lat < 25 ? 100 : 0)) return lat < 30 ? "Indian Ocean" : `${half} Pacific`;
  const west = lat < 0 ? -68 : lat < 18 ? -84 - Math.max(0, lat - 9) * 0.9 : -100;
  return lon >= west && lon < (lat < 0 ? 20 : 40) ? `${half} Atlantic` : `${half} Pacific`;
}
const day = (t) => { const a = new Date(), b = new Date(t), d = Math.round((new Date(b.getFullYear(), b.getMonth(), b.getDate()) - new Date(a.getFullYear(), a.getMonth(), a.getDate())) / 864e5);
  return d === 0 ? "today" : d === 1 ? "tomorrow" : b.toLocaleDateString("en-GB", { weekday: "short" }); };
const clock = (t) => new Date(t).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
const height = (p) => len(p) * RE - RE * (1 - Math.sin(under(p).lat * RAD) ** 2 / 298.257);   // above the Earth's own surface, which is flatter at the poles
const climb = (p) => { const v = p.map((x, i) => x - spot[i]), d = len(v); return Math.asin((v[0] * spot[0] + v[1] * spot[1] + v[2] * spot[2]) / d) / RAD; };

// ---- what the worker works out ----
function ask(kind, id) {
  const key = `${kind} ${id}`, had = tracks.get(key), now = Date.now(), life = kind === "trip" ? 60e3 : 6 * 36e5;
  if (worker && (!had || now - had.from > life)) {
    const i = globe.row.get(id), turn = globe.data.states[8 * i + 6], trip = kind === "trip" ? Math.min(864e5, 2 * Math.PI / turn * 1000) : DAYS * 864e5;
    tracks.set(key, { from: now, step: kind === "trip" ? trip / 240 : 30e3, points: had ? had.points : null, was: had && had.from });
    worker.postMessage({ type: "track", id, key, from: now, to: now + trip, steps: kind === "trip" ? 240 : DAYS * 2880, turning: kind !== "trip" });
  }
  const t = tracks.get(key); return t.points ? t : null;
}
function nextUp(id) {   // {now, at}: until when it is up, or when it next climbs past 10 degrees; at null: not in two days
  const t = ask("pass", id); if (!t) return undefined;
  const first = Math.max(0, Math.floor((Date.now() - t.from) / t.step)), up = (i) => t.points[i] && climb(t.points[i]) > UP, now = up(first);
  for (let i = first; i < t.points.length; i++) if (!!up(i) !== !!now) return { now, at: t.from + i * t.step };
  return { now, at: null };
}

// ---- the picture ----
function scene() {
  const at = (i) => globe.at(i);
  if (pick.craft) {
    const i = globe.row.get(pick.craft.id), base = { mode: 2, flag: "working", hot: RED, size: 1.7, spin: false };
    if (i === undefined) return { ...base, view: { lat: 20, zoom: 1 } };
    const u = under(at(i));
    return { ...base, view: { lat: Math.max(-58, Math.min(58, u.lat * 0.7)), lon: u.lon + 12, zoom: 1 }, draw(pen) {
      const t = ask("trip", pick.craft.id); if (t) pen.line(t.points.filter(Boolean), { colour: GOLD, width: 2, behind: 0.16 });
      pen.mark(spot, here[0].toUpperCase() + here.slice(1), null, { colour: "#ffffff", side: -1 }); pen.mark(at(i), pick.craft.name, null, { colour: GOLD }); } };
  }
  const key = pick.group.key, view = { lat: 22, lon: under(spot).lon + 12, zoom: ZOOM[key] || 1 };
  if (key === "everything") return { mode: 4, kinds: KINDS, spin: false, view };
  return { mode: 2, flag: key, hot: key === "dead" ? GREY : RED, size: SIZE[key], spin: false, view, draw: key !== "stations" ? null : (pen) => {
    for (const c of chosen.craft) if (pick.group.ids.includes(c.id) && globe.row.has(c.id)) pen.mark(at(globe.row.get(c.id)), c.name, null, { colour: RED }); } };
}
function draw() { dragged = false; if (status.ready) globe.show(scene()); }

// ---- the words ----
function facts(rows) {
  const box = one("#te-facts"); box.hidden = !rows.length;
  if (all("dt", box).length !== rows.length) box.replaceChildren(...rows.map(() => { const d = document.createElement("div"); d.append(document.createElement("dt"), document.createElement("dd")); return d; }));
  const say = (e, t) => { if (e.textContent !== t) e.textContent = t; };
  all("dt", box).forEach((e, i) => say(e, rows[i][0])); all("dd", box).forEach((e, i) => say(e, rows[i][1]));
}
const upper = (t) => t[0].toUpperCase() + t.slice(1);
function talk() {
  if (!status.ready) return;
  if (pick.craft) {
    const i = globe.row.get(pick.craft.id); if (i === undefined) { facts([]); return; }
    const p = globe.at(i), u = under(p), n = status.next = nextUp(pick.craft.id);
    facts([["Over", lands ? upper(over(u.lat, u.lon)) : "…"], ["Height", `${num(height(p))} km`],
      n === undefined ? [`Next above ${here}`, "…"] : n.now ? [`Above ${here}`, n.at ? `Now, until ${clock(n.at)}` : "Now"] : [`Next above ${here}`, n.at ? `${clock(n.at)} ${day(n.at)}` : "Not in two days"]]);
  } else {
    const f = globe.data.flags[pick.group.key]; let up = 0;
    for (let i = 0; i < globe.data.count; i++) if (!f || f[i]) { const p = globe.at(i); if (p[0] === p[0] && climb(p) > 0) up++; }
    facts([[pick.group.key === "stations" ? "Objects shown" : "In the tracker", num(pick.group.count)], [`Above ${here} now`, num(up)]]);
  }
  if (lands && !phone.matches) for (const b of all("[data-craft]")) { const i = globe.row.get(Number(b.dataset.craft)), e = one(".te-over", b); if (i === undefined) continue;
    const u = under(globe.at(i)), t = over(u.lat, u.lon).replace(/^the /, ""); if (e.textContent !== t) e.textContent = t; }
}
function choose(next) {
  pick = next; status.pick = pick.craft ? pick.craft.id : pick.group.key; status.next = null;
  for (const b of all("[data-craft], [data-group]")) { const on = pick.craft ? Number(b.dataset.craft) === pick.craft.id : b.dataset.group === pick.group.key;
    b.classList.toggle("is-on", on); if (b.matches("button")) b.setAttribute("aria-pressed", String(on)); }
  const x = pick.craft || pick.group, follow = one("#te-follow");
  one("#te-name").textContent = x.full || x.name; one("#te-say").textContent = x.say; follow.href = x.href;
  follow.textContent = pick.craft ? `Follow ${x.id === 25544 ? "the space station" : x.name} in the tracker` : "Open these in the tracker";
  draw(); talk();
}
function press(b) {
  choose(b.dataset.craft ? { craft: chosen.craft.find((c) => c.id === Number(b.dataset.craft)) } : { group: chosen.groups.find((g) => g.key === b.dataset.group) });
  const sky = one(".te-sky"), top = sky.getBoundingClientRect().top;   // on a phone the lists are under the globe: bring it back into view
  if (phone.matches && top < 48) scrollTo({ top: scrollY + top - 56, behavior: globe.still ? "auto" : "smooth" });
}

// ---- start ----
function off(error) { status.error = String((error && error.message) || error); root.classList.add("is-off"); if (select) select.closest("label").hidden = true; }
function begin() {
  const url = (u) => new URL(u, location.href).href, mine = saved();
  if (mine) { const o = new Option("Your place", mine); o.dataset.said = "your place"; select.prepend(o); o.selected = true; }
  placed(); select.closest("label").hidden = false;
  select.addEventListener("change", () => { placed(); draw(); talk(); });
  globe = status.globe = new StoryGlobe(one(".wd-gl"), one(".wd-ov"), { earth: config.earth, ice: config.ice, lights: config.lights, sky: config.sky, font: getComputedStyle(root).fontFamily, touch: true,
    frame: (W, H) => ({ x: W / 2, y: H / 2, r: Math.min(W * 0.39, H * 0.415), grow: 1, small: phone.matches ? 0.85 : 1 }) });
  one(".wd-gl").addEventListener("pointermove", (e) => { if (globe.held) dragged = true; });
  fetch(chosen.lands).then((r) => (r.ok ? r.json() : [])).then((rows) => {
    lands = rows.map(([name, r]) => { const x = r.filter((_, i) => i % 2 === 0), y = r.filter((_, i) => i % 2); return [name, r, [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)]]; }); talk();
  }).catch(() => {});
  let first; const dots = new Promise((r) => { first = r; });
  Promise.all([globe.pictures, dots]).then(() => { root.classList.add("is-drawn"); status.drawn = true; }).catch(off);
  worker = new Worker(config.worker, { type: "module" });
  worker.onmessage = ({ data: m }) => {
    if (m.type === "error") { off(m.error); return; }
    if (m.type === "track") { const t = tracks.get(m.key), p = []; for (let i = 0; i < m.points.length; i += 3) p.push(m.points[i] === m.points[i] ? [m.points[i], m.points[i + 1], m.points[i + 2]] : null);
      if (t) t.points = p; talk(); return; }
    if (m.type !== "ready" && m.type !== "states") return;
    if (m.type === "ready") { const f = m.flags, ids = new Set((chosen.groups.find((g) => g.key === "stations") || {}).ids);
      f.dead = f.working.map((w, i) => (w || f.rocket_stage[i] || f.debris[i] ? 0 : 1)); f.stations = Uint8Array.from(m.ids, (id) => (ids.has(id) ? 1 : 0)); }
    globe.set(m); if (m.type === "states") return;
    status.ready = true;
    for (const a of all(".te-rows a")) { const b = document.createElement("button"); b.type = "button"; b.append(...a.childNodes); Object.assign(b.dataset, a.dataset); a.replaceWith(b); b.addEventListener("click", () => press(b)); }
    choose(chosen.craft.length ? { craft: chosen.craft[0] } : { group: chosen.groups[0] }); first();
  };
  worker.onerror = (e) => off(e.message || "worker");
  worker.postMessage({ type: "init", satellite: url(config.satellite), data: url(config.data), when: Date.now() });
  const compute = () => { if (status.ready && !document.hidden) worker.postMessage({ type: "compute", when: Date.now() }); };
  setInterval(compute, REFRESH_MS); document.addEventListener("visibilitychange", compute);
  setInterval(() => { if (document.hidden || !status.ready) return; talk();
    if (pick.craft && !dragged && globe.row.has(pick.craft.id)) { const v = scene().view; globe.to.lat = v.lat; globe.to.lon = v.lon; } }, 1000);   // it stays with the craft
}
if (one("#te-follow") && config.data) { try { begin(); } catch (e) { off(e); } } else root.classList.add("is-off");
