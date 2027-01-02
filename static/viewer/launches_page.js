// Two of the Launches pages (D-135; owner's yes to round 4, 29 Dec 2026; two pages since D-143): Coming up, the list of planned launches
// beside a globe, and Rockets and failures, every rocket still flying and every failed launch since 1957. The server writes the words
// and the list (app/layouts/layout_launches.py); this narrows the list, turns the globe and draws past launches from /data/launch_records.json.
// Each page has only its own parts, so every part here is started only when its element is there.
// The globe turns only when something is pressed. Nothing here moves it from scrolling (owner, 27 Dec 2026).
import { StoryGlobe, place } from "./story_globe.js";

const RAD = Math.PI / 180, RE = 6378.137, REFRESH_MS = 20_000, FIRST = 10, ROWS = 8, MORE = 30;
const REACH = 24, TOGETHER = 16, STILL = 6;   // px: how far from a launch site a press still finds it, sites too close to tell apart, and a press that didn't drag
const RING = 42164 / RE, ringAt = (lon) => [RING * Math.cos(lon * RAD), RING * Math.sin(lon * RAD), 0];   // geostationary: over the equator, one lap a day
const MONTHS = "January February March April May June July August September October November December".split(" ");
const num = (n) => n.toLocaleString("en-GB"), esc = (s) => String(s).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
const many = (n, one, more) => `${num(n)} ${n === 1 ? one : more}`;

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

// ---- rockets drawn from the side ----
// Heights are GCAT's and to scale. This is the only place for what GCAT doesn't give, by its rocket group's name (with the version's
// own name first where two share one), from general knowledge and called approximate on the page: b = strap-on boosters' height and
// width against the core, cone = tapered ones, f = nose cone's width against the core and length against the rocket, core and
// skirt = a narrower body or a wide base, tip = an escape tower, and legs, fins or wing. A rocket that isn't here, such as a new
// one, is drawn as a plain body with a nose cone, and with a pair of boosters when GCAT says it has them.
const SHAPES = {
  "Falcon 9": { f: [1.42, .19], legs: 1 }, "Falcon Heavy": { b: [.62, 1], f: [1.42, .19] }, "Atlas V": { b: [.32, .42], f: [1.42, .32] },
  "Soyuz-2-1V": { f: [1.05, .2] }, Soyuz: { b: [.42, .9], cone: 1, f: [1.25, .2] }, "Ariane 5/6": { b: [.38, .62], f: [1, .3] },
  "CZ-3": { b: [.28, .67], f: [1.2, .17] }, "CZ-6": { b: [.3, .6], f: [1.25, .2] }, "CZ-2F": { b: [.3, .67], f: [1.13, .2], tip: 1 },
  "CZ-7": { b: [.5, .67], f: [1.25, .2] }, "CZ-8": { b: [.5, .67], f: [1.25, .2] }, "PSLV/GSLV": { b: [.4, .72], f: [1.2, .17] },
  "H-II": { b: [.29, .62], f: [1, .24] }, Proton: { core: .56, skirt: .4, f: [.62, .24] }, Pegasus: { wing: 1, f: [1, .14] },
  H3: { b: [.24, .48], f: [1, .2] }, GSLV3: { b: [.6, .8], f: [1.25, .25] }, SLS: { b: [.54, .44], core: 1, f: [.62, .26], tip: 1 },
  Vulcan: { b: [.34, .3], f: [1, .33] }, Starship: { f: [1, .13], fins: 1 }, "New Glenn": { f: [1, .22], legs: 1 },
  "Yinli-1": { b: [.5, 1], f: [1.5, .3] }, Electron: { f: [1, .15] }, Alpha: { f: [1.2, .17] },
};
export function shapeOf(v) { return SHAPES[v.rocket] || SHAPES[v.gcat_name] || { f: [1.08, .2], ...(v.flag_boosters ? { b: [.4, .5] } : {}) }; }

export function drawing(v, scale, least = 4) {
  const z = shapeOf(v), tall = v.length_m || 40, w = Math.max(least, (v.diameter_m || 3) * scale * 1.45) * (z.core || 1), h = tall * scale;
  const f = z.core && z.skirt ? w / z.core * z.f[0] * .62 : w * z.f[0], nose = h * z.f[1], bw = z.b ? Math.max(2.2, w * z.b[1]) : 0, bh = z.b ? h * z.b[0] : 0, base = z.skirt ? w / z.core : 0;
  const W = Math.max(f, w + 2 * bw + (bw ? 2 : 0), base, z.wing ? w * 4.4 : 0, z.fins ? w * 1.9 : 0, z.legs ? w * 1.7 : 0) + 1, c = W / 2, p = (n) => n.toFixed(1), top = z.tip ? h * .06 : 0;
  const cone = (x, y, w, n, B) => `M${p(x - w / 2)} ${p(B)}V${p(y + n)}C${p(x - w / 2)} ${p(y + n * .5)} ${p(x - w * .22)} ${p(y + n * .12)} ${p(x)} ${p(y)}C${p(x + w * .22)} ${p(y + n * .12)} ${p(x + w / 2)} ${p(y + n * .5)} ${p(x + w / 2)} ${p(y + n)}V${p(B)}Z`;
  const neck = top + nose + Math.abs(f - w) * .9 + .2;
  let d = cone(c, top, f, Math.min(nose * .75, f * 1.7), top + nose) + `M${p(c - f / 2)} ${p(top + nose - .2)}H${p(c + f / 2)}L${p(c + w / 2)} ${p(neck)}V${p(h)}H${p(c - w / 2)}V${p(neck)}Z`, b = "", joins = "";
  if (z.tip) d += `M${p(c - .6)} ${p(top + 1)}V0H${p(c + .6)}V${p(top + 1)}Z`;
  if (base) d += `M${p(c - base / 2)} ${p(h)}V${p(h - h * z.skirt)}L${p(c - w / 2)} ${p(h - h * z.skirt - 3)}H${p(c + w / 2)}L${p(c + base / 2)} ${p(h - h * z.skirt)}V${p(h)}Z`;
  if (z.wing) d += `M${p(c)} ${p(h * .42)}L${p(c + w * 2.2)} ${p(h * .72)}H${p(c - w * 2.2)}ZM${p(c)} ${p(h * .84)}L${p(c + w * 1.2)} ${p(h)}H${p(c - w * 1.2)}Z`;
  if (z.fins) d += `M${p(c)} ${p(h * .12)}L${p(c + w * .85)} ${p(h * .2)}H${p(c - w * .85)}ZM${p(c)} ${p(h * .33)}L${p(c + w * .95)} ${p(h * .42)}H${p(c - w * .95)}Z`;
  if (z.legs) d += `M${p(c)} ${p(h * .88)}L${p(c + w * .85)} ${p(h)}H${p(c - w * .85)}Z`;
  if (bw) for (const q of [-1, 1]) b += z.cone ? `M${p(c + q * (w / 2 + .4))} ${p(h - bh)}L${p(c + q * (w / 2 + .8 + bw))} ${p(h)}H${p(c + q * (w / 2 + .4))}Z` : cone(c + q * (w / 2 + bw / 2 + .8), h - bh, bw, Math.min(bw * 1.6, bh * .4), h);
  for (let k = 1; k < v.stages; k++) { const y = h * (1 - .58 * Math.min(1, k === 1 ? 1 : 1 + .32 * (k - 1) / Math.max(1, v.stages - 2))); if (y > top + nose + 2) joins += `<path class="st-ln-join" d="M${p(c - w / 2)} ${p(y)}h${p(w)}" stroke-width="${Math.max(1, scale * .45).toFixed(1)}"/>`; }
  return `<svg width="${p(W)}" height="${p(h)}" fill="currentColor" aria-hidden="true"><path d="${d}"/>${b ? `<path d="${b}" opacity=".78"/>` : ""}${joins}</svg>`;
}

export function mount(root, config) {
  const all = (s, e = root) => Array.from(e.querySelectorAll(s)), one = (s, e = root) => e.querySelector(s);
  const css = getComputedStyle(root), token = (n) => css.getPropertyValue(n).trim(), font = css.fontFamily;
  const GOLD = token("--st-story-next"), PALE = token("--st-story-text"), WHITE = token("--st-story-on");
  const narrow = () => root.clientWidth <= 900, phone = () => root.clientWidth <= 700;
  const items = all(".st-ln-item"), heads = all(".st-ln-mo"), sites = (config.globe && config.globe.launches) || {};
  const picks = { purpose: "", group: "" };
  const asked = new URLSearchParams(location.search), coming = config.coming || [];   // what another page asked this one to open; the launches planned, for a rocket's card
  const pageOf = (tag) => `/launches/${tag.toLowerCase().replace(/ /g, "-")}`;
  let current = items.find((x) => x.dataset.launch === asked.get("launch")) || items[0] || null, limit = FIRST, here = new Set(), globe = null, states = null, worker = null, gone = false, records = null;
  const status = { ready: false, error: null, records: null, get globe() { return globe; }, get launch() { return current ? current.dataset.launch : null; }, get sites() { return marks.map((m) => ({ x: m.x, y: m.y, ids: [...m.ids] })); } };
  window.sattrackLaunches = status;
  root.classList.add("is-live");

  // ---- moving about: what was pressed stays where it is on screen, and what it opened comes into view ----
  const bar = () => parseFloat(token("--st-bar-h")) || 48;
  const nav = document.querySelector(".st-nav"), foot = () => innerHeight - (nav && getComputedStyle(nav).position === "fixed" ? nav.offsetHeight : 0);   // a phone's menu lies over the bottom
  const shift = (by) => scrollBy({ top: by, behavior: "instant" });
  function steady(find, change) { const y = find().getBoundingClientRect().top; change(); const el = find(); shift(el.getBoundingClientRect().top - y); el.focus({ preventScroll: true }); }
  function peek(el, most = 300) { const r = el.getBoundingClientRect(), over = Math.min(r.bottom, r.top + most) - foot() + 10; if (over > 0) shift(over); }
  const go = (el, gap = 0) => shift(el.getBoundingClientRect().top - bar() - gap);

  // ---- the introduction's tabs ----
  const tabs = all("[role=tab]");
  function openTab(tab, focus) {
    tabs.forEach((t) => { const on = t === tab; t.setAttribute("aria-selected", String(on)); t.tabIndex = on ? 0 : -1; document.getElementById(t.getAttribute("aria-controls")).classList.toggle("x-on", on); });
    const strip = tab.parentNode; strip.scrollLeft = tab.offsetLeft - strip.offsetLeft - (strip.clientWidth - tab.offsetWidth) / 2;   // one line that slides on a phone
    if (focus) tab.focus({ preventScroll: true });
  }
  tabs.forEach((t, i) => {
    t.addEventListener("click", () => openTab(t));
    t.addEventListener("keydown", (e) => { const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key]; if (to !== undefined) { e.preventDefault(); openTab(tabs[(to + tabs.length) % tabs.length], true); } });
  });

  // ---- the list ----
  const bold = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  const fits = (p, g) => items.filter((x) => (!p || x.dataset.purpose === p) && (!g || x.dataset.group === g));
  function options(select, key, count) {
    const base = select.options[0].text.replace(/ \(\d+\)$/, "");
    for (const o of select.options) { const n = count(o.value); o.text = `${o.value || base} (${n})`; o.disabled = !n; }
    select.value = picks[key];
  }
  function list() {
    const shown = fits(picks.purpose, picks.group), at = shown.indexOf(current); if (at >= limit) limit = shown.length;
    const seen = new Set(shown.slice(0, limit));
    items.forEach((x) => { x.hidden = !seen.has(x); const on = x === current; one(".st-ln-ro", x).setAttribute("aria-expanded", String(on)); one(".st-ln-dt", x).hidden = !on; });
    heads.forEach((h) => { let x = h.nextElementSibling, any = false; while (x && x.classList.contains("st-ln-item")) { any = any || !x.hidden; x = x.nextElementSibling; } h.hidden = !any; });
    const more = one("#launch-all"); if (more) { more.hidden = shown.length <= limit; more.textContent = `Show all ${shown.length}`; }
    const n = shown.length, d = shown.filter((x) => x.dataset.day === "1").length, some = picks.purpose || picks.group;
    one("#launch-count").innerHTML = (some ? `<strong>${many(n, "launch", "launches")}</strong> of ${items.length}. ` : `<strong>${many(n, "launch", "launches")}</strong> ${n > 1 ? "are planned, soonest first" : "is planned"}. `)
      + (d === n ? (n > 1 ? "All have a day set." : "It has a day set.") : d ? `Of these, ${d} ${d > 1 ? "have" : "has"} a day set.` : n > 1 ? "None has a day set yet." : "It has no day set yet.")
      + (picks.purpose === "Human spaceflight" ? " Our source lists these as human spaceflight or tourism. Some, such as test flights and space station parts, may go up without a crew." : "");
    const [first, ...rest] = current.dataset.path.split("|"); one("#launch-path").innerHTML = `<strong>${esc(first)}</strong> ${bold(rest.join("|"))}`;
    options(one("#launch-purpose"), "purpose", (v) => fits(v, picks.group).length); options(one("#launch-rocket"), "group", (v) => fits(picks.purpose, v).length);
    one("#launch-clear").hidden = !some;
    all("[id^=launch-quick-]").forEach((b) => b.setAttribute("aria-pressed", String(picks.purpose === (b.dataset.purpose || "") && picks.group === (b.dataset.rocket || ""))));
  }
  // `from`: the sites the launch was chosen from on the globe, when a marker stands for more than one; else its own
  function choose(item, from) { current = item; here = from || new Set(sites[item.dataset.launch] ? [sites[item.dataset.launch].site] : []); list(); steps(); clock(); if (globe) { globe.show(scene()); globe.since = Math.max(globe.since - 900, 0); } }   // a press answers at once: most of the globe's slow fade is skipped
  function narrowTo(purpose, group) { picks.purpose = purpose; picks.group = group; limit = FIRST; choose(fits(purpose, group)[0]); }
  const clock = () => all(".st-ln-cd[data-net]").forEach((p) => { p.textContent = untilWords(Date.parse(p.dataset.net) - Date.now()); });

  async function copy(button, text, said) {
    const was = button.dataset.was || (button.dataset.was = button.textContent);
    try { await navigator.clipboard.writeText(text); button.textContent = said; if (window.sattrackDid) window.sattrackDid("data_taken"); } catch (e) { button.textContent = "Your browser blocked copying"; }
    setTimeout(() => { button.textContent = was; }, 4000);
  }

  // ---- the launch sites on the globe: each can be pressed, by mouse, touch or keyboard ----
  const from = (ids) => fits(picks.purpose, picks.group).filter((x) => sites[x.dataset.launch] && ids.has(sites[x.dataset.launch].site));
  function named(launches) {   // the sites' names, the busiest first
    const n = new Map(); launches.forEach((x) => { const k = sites[x.dataset.launch].name; n.set(k, (n.get(k) || 0) + 1); });
    const s = [...n.keys()].sort((a, b) => n.get(b) - n.get(a));
    return s.length > 3 ? `${s[0]}, ${s[1]} and ${s.length - 2} other sites` : s.join(", ").replace(/, ([^,]+)$/, " and $1");
  }
  function steps() {   // "3 of 17 from Vandenberg SFB", with the way to the rest
    const L = from(here), i = L.indexOf(current), n = new Set(L.map((x) => sites[x.dataset.launch].name)).size, prev = one("#launch-here-prev"), next = one("#launch-here-next");
    one("#launch-here span").innerHTML = i < 0 ? "" : L.length === 1 ? `The only launch listed from <strong>${esc(named(L))}</strong>` : `<strong>${i + 1} of ${L.length}</strong> from ${n > 2 || (n > 1 && phone()) ? `these ${n} sites` : esc(named(L))}`;
    prev.hidden = next.hidden = i < 0 || L.length < 2; prev.disabled = i <= 0; next.disabled = i >= L.length - 1;
  }
  function sight(x) {   // brings the launch chosen into view, clear of the globe that stays above the list on a phone
    const row = x.getBoundingClientRect(), pane = one(".st-ln-lf"), top = narrow() ? Math.min(pane.getBoundingClientRect().bottom, bar() + pane.offsetHeight) : bar();
    if (row.top < top || Math.min(row.bottom, row.top + 240) > foot()) shift(row.top - (narrow() ? bar() + pane.offsetHeight + 2 : bar() + 70));
  }
  function step(by) {
    const L = from(here), x = L[L.indexOf(current) + by], b = document.activeElement; if (!x) return;
    choose(x, here); sight(x);
    if (b && b.disabled) one(by > 0 ? "#launch-here-prev" : "#launch-here-next").focus({ preventScroll: true });
  }
  const buttons = new Map(), tip = document.createElement("div");
  let marks = [], over = null;   // the markers in sight: {x, y, ids}; and the one under the pointer or focused
  function pressSite(ids) { const L = from(ids); if (L.length) { choose(L.includes(current) ? current : L[0], ids); sight(current); if (window.sattrackDid) window.sattrackDid("launch_opened"); } }
  const near = (e) => { const r = box.getBoundingClientRect(), d = (m) => Math.hypot(m.x - (e.clientX - r.left), m.y - (e.clientY - r.top)); const m = marks.reduce((a, b) => (!a || d(b) < d(a) ? b : a), null); return m && d(m) <= REACH ? m : null; };
  function setSites(g, spots) {   // every frame: where the sites are now. One behind the Earth has no marker, so nothing to press
    const focused = document.activeElement && document.activeElement.dataset.site, mine = current && sites[current.dataset.launch], rank = (s) => (String(s) === focused ? 0 : mine && s === mine.site ? 1 : 2);
    const last = marks; marks = [];
    for (const s of [...spots.keys()].sort((a, b) => rank(a) - rank(b) || a - b)) {
      const [x, y, front] = g.project(spots.get(s)); if (!front || x < 0 || y < 0 || x > g.canvas.clientWidth || y > g.canvas.clientHeight) continue;
      const m = marks.find((k) => Math.hypot(k.x - x, k.y - y) < TOGETHER); if (m) m.ids.add(s); else marks.push({ x, y, ids: new Set([s]), lead: s });
    }
    const led = new Map(marks.map((m) => [m.lead, m]));
    for (const [s, b] of buttons) {
      const m = led.get(s); b.hidden = !m; if (!m) continue;
      const at = `translate(${m.x.toFixed(1)}px,${m.y.toFixed(1)}px)`, key = `${picks.purpose}|${picks.group}|${[...m.ids]}`; if (b.style.transform !== at) b.style.transform = at;
      if (b.dataset.key !== key) { const L = from(m.ids); b.dataset.key = key; b.setAttribute("aria-label", `${named(L)}, ${many(L.length, "launch", "launches")}`); }
      b.setAttribute("aria-pressed", String(!!mine && m.ids.has(mine.site)));
    }
    if (over && !last.includes(over)) over = null;
    if (over) hover(marks.find((m) => m.lead === over.lead) || null);
  }
  function hover(m) {
    over = m; box.classList.toggle("is-over", !!m); tip.hidden = !m; if (!m) return;
    const L = from(m.ids), words = `<strong>${esc(named(L))}</strong> ${many(L.length, "launch", "launches")}`; if (tip.dataset.words !== words) { tip.dataset.words = words; tip.innerHTML = words; }
    const W = box.clientWidth, w = tip.offsetWidth, h = tip.offsetHeight, x = Math.max(4, Math.min(W - w - 4, m.x - w / 2)), taken = (globe.placed && globe.placed.boxes) || [];
    const clear = (y) => y >= 0 && taken.every(([l, t, bw, bh]) => x > l + bw || l > x + w || y > t + bh || t > y + h), y = [m.y - 16 - h, m.y + 16, m.y - 44 - h, m.y + 44].find(clear) ?? m.y + 16;
    tip.style.transform = `translate(${(box.offsetLeft + x).toFixed(1)}px,${(box.offsetTop + y).toFixed(1)}px)`;
  }
  function startSites() {
    tip.className = "st-ln-tip"; tip.hidden = true; tip.setAttribute("aria-hidden", "true"); box.after(tip);
    const holder = document.createElement("div"); holder.className = "st-ln-mks"; holder.setAttribute("role", "group"); holder.setAttribute("aria-label", "Launch sites on the globe"); box.append(holder);
    for (const s of [...new Set(Object.values(sites).map((o) => o.site))].sort((a, b) => a - b)) {
      const b = document.createElement("button"); b.type = "button"; b.className = "st-ln-mk"; b.id = `launch-site-${s}`; b.dataset.site = s; b.hidden = true; buttons.set(s, b); holder.append(b);
      b.addEventListener("focus", () => { if (b.matches(":focus-visible")) hover(marks.find((m) => m.lead === s) || null); }); b.addEventListener("blur", () => hover(null));
    }
    one("#launch-hint").hidden = buttons.size < 2;
    // The canvas takes the pointer, so a drag that starts on a marker still turns the globe, and the nearest marker gets the press
    const canvas = one(".st-la-globe", box); let down = null;
    canvas.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY, false]; });
    canvas.addEventListener("pointermove", (e) => { if (down && e.buttons && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > STILL) down[2] = true; if (e.pointerType !== "touch") hover(e.buttons ? null : near(e)); });
    canvas.addEventListener("pointerleave", () => hover(null));
    canvas.addEventListener("click", (e) => { const m = down && down[2] ? null : near(e); down = null; if (m) { hover(null); pressSite(m.ids); } });
  }

  // ---- the globe ----
  const box = one("#launches-globe");
  const room = (W, H) => (narrow() ? { x: W / 2, y: H / 2, r: Math.min(W * .42, H * .46), grow: .36, small: .9 } : { x: W / 2, y: H / 2, r: Math.min(W * .43, H * .43), grow: .5 });
  // Far enough out for the whole high ring, seen from over the pole where there is room for it; lower where there isn't
  function ringView(g, o) {
    const W = g.canvas.clientWidth, H = g.canvas.clientHeight, f = room(W, H), flat = H < W * .75, R = flat ? Math.min(W / 13.6, H / 8) : Math.min(W, H) / 14.8;
    return { lat: flat ? 48 : 70, lon: o.at[1] + 10, zoom: R / f.r };
  }
  function scene() {   // the open launch: its site, its climb and the path it is likely to take; the other listed launches' sites, each one to press
    const o = current && sites[current.dataset.launch], spots = new Map(fits(picks.purpose, picks.group).map((x) => sites[x.dataset.launch]).filter(Boolean).map((x) => [x.site, place(...x.at)]));
    const others = (pen) => { setSites(pen.globe, spots); for (const [s, P] of spots) if (!o || s !== o.site) pen.mark(P, null, null, { colour: over && over.ids.has(s) ? WHITE : PALE }); };
    if (!o) return { mode: 1, hot: GOLD, draw: others };
    const paths = o.orbits.map((q) => orbitFrom(o.at, q, o.south, o.one ? 24 : 0)), climb = o.one && orbitFrom(o.at, o.orbits[0], o.south, 0, 27);
    const ring = o.ring && Array.from({ length: 121 }, (_, i) => ringAt(i * 3));
    const view = { lat: Math.max(-50, Math.min(50, o.at[0] * .75)), lon: o.at[1] + (o.south ? -10 : 14), zoom: 1.05 };
    return { mode: 1, hot: GOLD, view: ring ? (g) => ringView(g, o) : view, draw(pen) {
      if (ring) { pen.line(ring, { width: 1.8, behind: .3 }); pen.mark(ringAt(o.at[1] + 150), "35,786 km up", null, { colour: PALE }); }
      for (const p of paths) pen.line(p, o.one ? { width: 1.6, strength: .75 } : { width: 1.1, strength: .55, behind: .06 });
      if (climb) pen.line(climb, { width: 3.2, colour: WHITE });
      others(pen);
      pen.mark(place(...o.at), o.name, o.note);
    } };
  }
  function off(error) { status.error = String((error && error.message) || error); root.classList.add("is-off"); all("#launch-hint, .st-ln-mks, .st-ln-tip").forEach((p) => { p.hidden = true; }); all(".st-la-msg").forEach((p) => { p.hidden = false; }); }
  function startGlobe() {
    const g = config.globe;
    if (!box) return;
    if (!g) { off("no globe here"); return; }
    try {
      globe = new StoryGlobe(one(".st-la-globe", box), one(".st-la-over", box), { earth: g.earth, ice: g.ice, lights: g.lights, sky: g.sky, font, frame: room });
      globe.spin = false; startSites(); globe.show(scene());
      globe.cam = { ...globe.cam, ...globe.to };   // it opens where it belongs; only a press turns it
      globe.pictures.then(() => box.classList.add("is-drawn")).catch(off);
    } catch (e) { off(e); return; }
    worker = new Worker(g.worker, { type: "module" });
    worker.onmessage = ({ data: m }) => {
      if (gone) return;
      if (m.type === "error") { off(m.error); return; }
      if (m.type !== "ready" && m.type !== "states") return;
      states = { ...(states || {}), ...m }; globe.set(states); status.ready = true;
    };
    worker.onerror = (e) => off(e.message || "worker");
    worker.postMessage({ type: "init", satellite: new URL(g.satellite, location.href).href, data: new URL(g.data, location.href).href, when: Date.now() });
  }
  const ask = () => { if (!document.hidden && status.ready) worker.postMessage({ type: "compute", when: Date.now() }); };

  // ---- past launches ----
  let past = null;   // the two sections' own functions, once the file is in
  const waiting = [];   // what was pressed before that
  const withPast = (f) => (past ? f(past) : waiting.push(f));
  if (config.records) fetch(config.records).then((r) => { if (!r.ok) throw new Error(`records ${r.status}`); return r.json(); }).then((doc) => {
    if (gone) return;
    records = status.records = doc; past = pastLaunches(doc);
    const rocket = doc.rockets.find((v) => v.rocket === asked.get("rocket")), failure = doc.failures.find((f) => f.launch_tag === asked.get("failure"));   // opened from another page
    if (rocket) past.seeRocket(rocket.rank); else if (failure) past.seeFailure(failure.launch_tag); else if (location.hash === "#launches-failures") go(one("#launches-failures"));
    waiting.splice(0).forEach((f) => f(past));
  }).catch((e) => { status.error = status.error || String(e.message || e); all("#launches-rockets p, #launches-failed p").forEach((p) => { p.textContent = "This part could not load. Reload the page to try again."; }); });

  function pastLaunches(X) {
    const V = X.rockets, F = X.failures, G = X.groups, byTag = new Map(F.map((f, i) => [f.launch_tag, i])), enough = V.filter((v) => v.flights >= X.enough_flights), fresh = V.filter((v) => v.flights < X.enough_flights);
    const day = (iso, long) => { const m = MONTHS[+iso.slice(5, 7) - 1]; return `${+iso.slice(8, 10)} ${long ? m : m.slice(0, 3)} ${iso.slice(0, 4)}`; };
    const share = (n, of) => { const p = 100 * n / of; return !n ? "0%" : p < 1 ? `${p.toFixed(1)}%` : `${Math.round(p)}%`; };
    const flights = (n) => many(n, "flight", "flights"), failed = (n) => (n ? many(n, "failure", "failures") : "no failures"), cap = (s) => s[0].toUpperCase() + s.slice(1);
    const allFlights = V.reduce((a, v) => a + v.flights, 0), allFailed = V.reduce((a, v) => a + v.failures, 0);

    // which rockets are most reliable
    let order = 0, chosen = V[0], flight = V[0].flights, onlyFailed = false, everyNew = false, more = false;
    one("#launches-rockets").innerHTML = `<div class="st-ln-rv"><div>${enough.length ? `<div class="st-ln-rh"><h3>Flown ${X.enough_flights} times or more</h3><div class="st-ln-rg"><button type="button" id="launch-order-0" data-order="0">Most reliable first</button><button type="button" id="launch-order-1" data-order="1">Most flown first</button></div></div>
<p class="st-ln-fine">The share of flights that failed. A long good record ranks above a short one. Choose a rocket to step through its flights.</p><div class="st-ln-gr" id="launch-rockets-many"></div>` : ""}${fresh.length ? `<h3 class="st-ln-new">Too new to judge</h3><p class="st-ln-fine">Fewer than ${X.enough_flights} flights, most flown first. One failure changes these a lot.</p><div class="st-ln-gr" id="launch-rockets-new"></div><button type="button" class="st-ln-tl" id="launch-rockets-all">Show all ${fresh.length}</button>` : ""}
<p class="st-ln-fine st-ln-dr">Drawings are simplified. Heights are to scale, from GCAT. Widths are drawn larger so the shapes show, and boosters and nose cones are approximate.</p></div></div>`;
    const wrap = one(".st-ln-rv"), panel = document.createElement("div"); panel.className = "st-ln-vd"; panel.id = "launch-rocket-card"; panel.setAttribute("aria-live", "polite");
    const cell = (v) => `<button type="button" class="st-ln-vh" id="launch-rocket-${v.rank}" data-pick="${v.rank}">${drawing(v, phone() ? 1 : 1.35)}<b><span>${esc(v.rocket).replace(/(^| )(\S{1,8}) (\S{1,3})$/, "$1$2&nbsp;$3")}</span></b><em>${v.flights >= X.enough_flights ? share(v.failures, v.flights) : `${v.failures} of ${v.flights}`}</em><small>${v.flights >= X.enough_flights ? flights(v.flights) : "failed"}</small></button>`;
    function rockets() {
      const most = phone() ? 8 : 14; if (fresh.indexOf(chosen) >= most) everyNew = true;
      wrap.append(panel);
      if (enough.length) one("#launch-rockets-many").innerHTML = (order ? [...enough].sort((a, b) => b.flights - a.flights) : enough).map(cell).join("");
      if (fresh.length) { one("#launch-rockets-new").innerHTML = (everyNew ? fresh : fresh.slice(0, most)).map(cell).join(""); one("#launch-rockets-all").hidden = everyNew || fresh.length <= most; }
      all("[data-order]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.order === order)));
      rocketCard();
    }
    function rocketCard() {
      const v = chosen, me = one(`#launch-rocket-${v.rank}`), n = v.flights, bad = v.failures;
      all(".st-ln-vh").forEach((b) => b.setAttribute("aria-pressed", String(b === me)));
      if (narrow()) {   // under the row of the rocket pressed
        const grid = me.parentNode, cells = [...grid.children].filter((x) => x !== panel), across = getComputedStyle(grid).gridTemplateColumns.split(" ").length;
        cells[Math.min(cells.length - 1, Math.floor(cells.indexOf(me) / across) * across + across - 1)].after(panel);
      } else wrap.append(panel);
      const lost = new Set(v.failed_flights.map((f) => f.flight_number)), x = (i) => ((i - .5) / n * 1000).toFixed(1); let fine = ""; for (let i = 1; i <= n; i++) if (!lost.has(i)) fine += `M${x(i)} 9V25`;
      const next = coming.filter((y) => y.rank === v.rank), k = X.experience.find((b) => n + 1 >= b.from_flight && (b.to_flight === null || n + 1 <= b.to_flight));
      const scale = Math.min((narrow() ? 96 : 92) / (v.length_m || 40), (narrow() ? 56 : 76) / ((v.diameter_m || 3) * 3.4)), years = [v.first_flight.slice(0, 4), v.last_flight.slice(0, 4)];
      const odds = k && k.flights ? `Its next will be flight ${num(n + 1)}. Among rockets that first flew since ${X.first_flown_since}, <strong>${num(k.failures)} of ${num(k.flights)}</strong> failed ${k.to_flight === 1 ? "on their first flight" : k.to_flight === null ? `after ${k.from_flight - 1} flights` : `on flights ${k.from_flight} to ${k.to_flight}`}.` : "";
      panel.innerHTML = `<div class="st-ln-vt"><div class="st-ln-dw">${drawing(v, scale, 5)}${v.length_m ? `${Math.round(v.length_m)} m` : ""}</div><div><h3>${esc(v.rocket)}</h3><p class="st-ln-n">${bad === n && n > 1 ? `Failed on all ${n} flights` : bad ? `${cap(failed(bad))} in ${flights(n)}` : `${flights(n)}, no failures`}</p>
<p class="st-ln-p">${n < X.enough_flights ? "Too few flights to say how reliable it is." : `<strong>${share(bad, n)}</strong> of its flights failed. For all ${V.length} rockets still flying, taken together, it’s ${(100 * allFailed / allFlights).toFixed(1)}%.`}</p></div></div>
<dl class="st-ln-fa"><div><dt>${n > 1 ? "First flight" : "Only flight"}</dt><dd id="launch-rocket-first">${day(v.first_flight)}</dd></div>${n > 1 ? `<div><dt>Latest flight</dt><dd id="launch-rocket-latest">${day(v.last_flight)}</dd></div>` : ""}${coming.length ? `<div><dt>Going up next</dt><dd>${next.length ? `<a class="st-ln-tl" id="launch-rocket-next" href="/launches/upcoming?launch=${encodeURIComponent(next[0].id)}">${esc(next[0].when)}</a>${next.length > 1 ? `<small>then ${next.length - 1} more</small>` : ""}` : "None<small>in our schedule</small>"}</dd></div>` : ""}</dl>${n > 1 ? `<p class="st-ln-fine">${v.flights_10_years < n ? `Past 10 years: ${flights(v.flights_10_years)}, ${failed(v.failures_10_years)}. ` : ""}Past year: ${v.flights_past_year ? flights(v.flights_past_year) : "none"}.</p>` : ""}
${odds || v.versions.length > 1 ? `<button type="button" class="st-ln-tl st-ln-mo" id="launch-rocket-more" aria-expanded="${more}" aria-controls="launch-rocket-extra">${more ? "Show less" : v.versions.length > 1 ? `Compare its ${v.versions.length} versions` : "How others did at this stage"}</button><div id="launch-rocket-extra"${more ? "" : " hidden"}>${odds ? `<p class="st-ln-p">${odds}</p>` : ""}${v.versions.length > 1 ? `<div class="st-ln-vb">${v.versions.map((a) => `<span>${esc(a.version)}, ${a.first_year === a.last_year ? a.first_year : `${a.first_year} to ${a.last_year}`}</span><span>${num(a.failures)} of ${num(a.flights)} failed</span>`).join("")}</div>` : ""}</div>` : ""}
<section class="st-ln-fz" aria-labelledby="launch-flights-title"><h4 id="launch-flights-title">${n > 1 ? "Its flights, one at a time" : "Its one flight"}</h4>${bad && bad < n ? `<div class="st-ln-rg" role="group" aria-label="Which flights to step through"><button type="button" id="launch-flights-all" data-only="0">All ${num(n)} flights</button><button type="button" id="launch-flights-failed" data-only="1">${bad === 1 ? "The 1 failure" : `Only the ${num(bad)} failures`}</button></div>` : ""}
<div class="st-ln-fw${onlyFailed ? " is-bad" : ""}"><svg class="st-ln-fs" viewBox="0 0 1000 34" preserveAspectRatio="none" role="img" aria-label="Its ${flights(n)} in order, with ${failed(bad)} marked"><path class="st-ln-ok" d="${fine}" stroke-width="${n > 200 ? 1 : 2.5}"/><path class="st-ln-bad" d="${v.failed_flights.map((f) => `M${x(f.flight_number)} 0V34`).join("")}" stroke-width="${n > 200 ? 2.5 : 4}"/></svg><i></i>${n > 1 ? `<input type="range" id="launch-flight-line" min="0" max="${n}" step="any" aria-label="Choose a flight">` : ""}</div><p class="st-ln-fine">${years[0] === years[1] ? `All in ${years[0]}` : `${years[0]} to ${years[1]}`}.${bad ? " Orange marks a failure." : ""}${n > 1 ? " Press or drag to choose." : ""}</p>
${n > 1 ? `<div class="st-ln-st" role="group" aria-label="Step through its flights"><button type="button" id="launch-flight-prev" data-fly="-1">‹ Earlier</button><span id="launch-flight-where"></span><button type="button" id="launch-flight-next" data-fly="1">Later ›</button></div>` : ""}<div class="st-ln-fl" id="launch-flight"></div></section>`;
      const line = one("#launch-flight-line");
      if (line) {
        line.addEventListener("input", () => showFlight(nearest(Math.max(1, Math.min(n, Math.ceil(+line.value))))));
        line.addEventListener("keydown", (e) => { const L = flown(), k = L.indexOf(flight), to = { ArrowRight: k + 1, ArrowUp: k + 1, ArrowLeft: k - 1, ArrowDown: k - 1, PageUp: k + 10, PageDown: k - 10, Home: 0, End: L.length - 1 }[e.key]; if (to !== undefined) { e.preventDefault(); showFlight(L[Math.max(0, Math.min(L.length - 1, to))]); } });
      }
      showFlight(flight);
    }
    // one flight of the chosen rocket: any of them, or only those that failed
    const flown = () => (onlyFailed ? chosen.failed_flights : chosen.launches).map((f) => f.flight_number);
    const nearest = (i) => flown().reduce((a, b) => (Math.abs(b - i) < Math.abs(a - i) ? b : a));
    function showFlight(i) {
      flight = i;
      const v = chosen, f = v.launches[i - 1], z = f.outcome === "Failure" ? F[byTag.get(f.launch_tag)] : null, part = f.outcome === "Partial success", L = flown(), k = L.indexOf(i), line = one("#launch-flight-line");
      one(".st-ln-fw i").className = z ? "is-bad" : ""; one(".st-ln-fw i").style.left = `${(i - .5) / v.flights * 100}%`;
      if (line) {
        line.value = i - .5; line.setAttribute("aria-valuetext", `Flight ${i} of ${v.flights}, ${day(f.launch_date, 1)}, ${z ? "failed" : part ? "partial success" : "reached orbit"}`);
        one("#launch-flight-where").textContent = onlyFailed ? `Failure ${num(k + 1)} of ${num(L.length)}` : `Flight ${num(i)} of ${num(v.flights)}`;
        one("#launch-flight-prev").disabled = k <= 0; one("#launch-flight-next").disabled = k >= L.length - 1;
      }
      all("[data-only]").forEach((b) => b.setAttribute("aria-pressed", String(!!+b.dataset.only === onlyFailed)));
      const row = (t, d) => (d ? `<dt>${t}</dt><dd>${d}</dd>` : ""), aboard = f.payload_count === 1 ? "1 spacecraft" : f.payload_count ? `${num(f.payload_count)}${f.fleet ? ` ${esc(f.fleet)}` : ""} satellites` : "Not recorded";
      one("#launch-flight").innerHTML = `<p class="st-ln-fine">${day(f.launch_date, 1)}${f.launch_time ? `, ${f.launch_time} UTC` : ""}</p><h4>${esc(z ? z.lost : f.name || "No name recorded")}</h4>
<p class="st-ln-fo${z ? " is-bad" : ""}">${z ? (z.part ? "Failed: left in the wrong orbit" : "Failed: never reached orbit") : part ? "Reached orbit, with a problem" : "Reached orbit"}</p>
${z ? `<p class="st-ln-p">${esc(z.cause)}${z.note ? ` GCAT’s note: “${esc(z.note)}”.` : ""}</p>` : part ? `<p class="st-ln-p">${esc(f.cause || "")} GCAT scores it ${Math.round(f.success_fraction * 100)}% successful, so it isn’t counted as a failure.</p>` : ""}
<dl class="st-ln-ob">${row("On board", aboard)}${row("Owner", f.owner && esc(f.owner))}${row("Also listed as", !z && f.other_name && esc(f.other_name))}${row("From", esc(f.site || "Not recorded") + (f.country && f.country !== "At sea" ? `, ${esc(f.country)}` : ""))}${v.versions.length > 1 ? row("Version", esc(f.rocket)) : ""}${row("Highest point", z ? height(z) : f.highest_km !== null && `${f.flag_highest_estimated ? "About " : ""}${num(Math.round(f.highest_km))} km`)}${row("Afterwards", z && esc(z.afterwards))}</dl>
${z || config.pages ? `<div class="st-ln-act">${config.pages ? `<a class="st-ln-tl" id="launch-flight-page" href="${pageOf(f.launch_tag)}">Open this launch’s page</a>` : ""}${z ? `<button type="button" class="st-ln-tl" id="launch-flight-failure" data-failure="${esc(f.launch_tag)}">See it among every failure since 1957</button>` : ""}</div>` : ""}`;
    }
    function pickRocket(rank) { chosen = V.find((v) => v.rank === rank) || chosen; flight = chosen.flights; onlyFailed = more = false; }
    function topOfCard() { panel.scrollTop = 0; const t = panel.getBoundingClientRect().top; if (t < bar() + 2) shift(t - bar() - 12); }   // beside the last rows the card ends with the section, so its name can sit under the bar
    function seeRocket(rank) { pickRocket(rank); rockets(); const me = one(`#launch-rocket-${rank}`); go(me, narrow() ? 16 : 90); if (!narrow()) topOfCard(); me.focus({ preventScroll: true }); }

    // every failure
    F.forEach((z, i) => { z.i = i; z.when = Date.parse(z.launch_date); z.pad = z.ended === "pad"; z.part = z.ended === "wrong orbit"; z.year = +z.launch_date.slice(0, 4);
      z.find = [z.launch_tag, z.launch_date, day(z.launch_date, 1), z.rocket, z.lost, z.payload_names.join(" "), z.owner, z.site, z.country, z.cause, z.note].join(" ").toLowerCase(); });
    let at = F.length - 1, what = -1, since = 0, query = "", rows = ROWS, spots = [];
    const lastIs = (t) => { const x = F.filter((z) => z.failure_type === t); return x.length ? x[x.length - 1].i : -1; };
    const WORTH = [["new", "The latest", F.length - 1], ["most", "Most satellites lost", F.reduce((a, b) => (b.payload_count >= a.payload_count ? b : a)).i], ["AD", "Destroyed by mistake", lastIs("AD")], ["WX", "Struck by lightning", lastIs("WX")]].filter((w) => w[2] >= 0);
    const height = (z) => (z.pad ? "Never left the pad" : z.part ? "Reached orbit" : z.highest_km === null ? "Not recorded" : z.highest_km < 1 ? "Under 1 km" : `${z.flag_highest_estimated ? "About " : ""}${num(Math.round(z.highest_km))} km`);
    one("#launches-failed").innerHTML = `<div class="st-ln-sg" role="group" aria-label="What went wrong">${[-1, ...G.keys()].map((g) => `<button type="button" id="launch-why-${g + 1}" data-why="${g}">${g < 0 ? "Every failure" : esc(G[g])}<small>${g < 0 ? F.length : F.filter((z) => z.group === g).length}</small></button>`).join("")}</div>
<div class="st-ln-wl"><h3>Worth a look</h3><div class="st-ln-wc">${WORTH.map(([k, n, i]) => `<button type="button" id="launch-worth-${k}" data-see="${i}"><b>${n}</b>${esc(F[i].rocket)}, ${F[i].year}</button>`).join("")}</div></div>
<div class="st-ln-key" role="group" aria-label="What the colours mean"><span><i class="is-never"></i>Never reached orbit</span><span><i class="is-wrong"></i>Reached the wrong orbit</span><span><i class="is-one"></i>The one described below</span><span><i class="is-size"></i>Bigger spark: more satellites lost</span></div>
<div class="st-ln-cb"><canvas role="img" aria-label="Every failed launch since 1957, each a line rising to the highest point it reached. The table below lists them all."></canvas><div class="st-ln-lv"></div><div class="st-ln-er"></div></div>
<div class="st-ln-hd"><p class="st-ln-fine">Each line is one failed launch, as high as it got. Press one to read what happened.</p><div class="st-ln-rg"><button type="button" id="launch-since-0" data-since="0">Since 1957</button><button type="button" id="launch-since-2000" data-since="2000">Since 2000</button></div></div>
<div class="st-ln-st" role="group" aria-label="Step through failures"><button type="button" id="launch-fail-prev" data-step="-1">‹ Earlier</button><span id="launch-fail-where"></span><button type="button" id="launch-fail-next" data-step="1">Later ›</button></div><div class="st-ln-fc" id="launch-failure" aria-live="polite"></div>
<div class="st-ln-fd"><h3>Find a failed launch</h3><input type="search" id="launch-find" aria-label="Search failed launches" placeholder="${phone() ? "Rocket, satellite or year" : "Rocket, satellite, country, launch site or year"}"><p class="st-ln-fine" id="launch-found" aria-live="polite"></p><div class="st-ln-tb"></div><div class="st-ln-act"><button type="button" class="st-ln-tl" id="launch-found-more">Show more</button><button type="button" class="st-ln-tl" id="launch-found-copy">Copy this list as a table</button></div></div>`;
    const canvas = one(".st-ln-cb canvas"), shown = () => F.filter((z) => (what < 0 || z.group === what) && (!since || z.year >= since));
    const NEVER = token("--st-fleet-bad"), WRONG = token("--st-story-past"), SKY = token("--st-story-sky"), LINE = token("--st-control"), BLUE = token("--st-accent");
    const faint = (c, a) => { const m = c.match(/^#(..)(..)(..)$/); return m ? `rgba(${m.slice(1).map((h) => parseInt(h, 16)).join(",")},${a})` : c; };
    function picture() {
      const W = canvas.clientWidth, H = canvas.clientHeight, q = Math.min(2, devicePixelRatio || 1), x = canvas.getContext("2d");
      if (!W || !H) return;
      const y0 = since || X.years[0].year, end = new Date(F[F.length - 1].when), t0 = Date.UTC(y0, since ? 0 : 6, 1), t1 = Date.UTC(end.getUTCFullYear(), end.getUTCMonth() + 5, 1), px = (t) => 4 + (t - t0) / (t1 - t0) * (W - 12), level = (k) => H - 2 - (H - 30) * k;
      const py = (z) => level(z.part ? 1 : z.pad ? 0 : z.highest_km === null ? .02 : z.highest_km <= 100 ? .44 * (z.highest_km / 100) ** .6 : .44 + .4 * Math.min(1, Math.log10(z.highest_km / 100) / 1.4));
      canvas.width = W * q; canvas.height = H * q; x.scale(q, q);
      const air = x.createLinearGradient(0, level(.44), 0, H); air.addColorStop(0, faint(BLUE, 0)); air.addColorStop(1, faint(BLUE, .24)); x.fillStyle = air; x.fillRect(0, level(.44), W, H - level(.44));
      x.strokeStyle = LINE; x.globalAlpha = .7; x.setLineDash([3, 5]); x.beginPath(); x.moveTo(0, level(.44)); x.lineTo(W, level(.44)); x.stroke(); x.setLineDash([]); x.strokeStyle = WRONG; x.globalAlpha = .4; x.beginPath(); x.moveTo(0, level(1)); x.lineTo(W, level(1)); x.stroke();
      const on = new Set(shown()); spots = [];
      for (const z of F) {
        if (z.year < y0) continue;
        const X0 = px(z.when), Y = py(z), c = z.part ? WRONG : NEVER; if (on.has(z)) spots.push({ z, x: X0, y: Y });
        x.globalAlpha = on.has(z) ? 1 : .13;
        if (!z.pad) { const l = x.createLinearGradient(0, H, 0, Y); l.addColorStop(0, faint(c, .05)); l.addColorStop(1, faint(c, .8)); x.strokeStyle = l; x.lineWidth = since ? 1.6 : 1.1; x.beginPath(); x.moveTo(X0, H); x.lineTo(X0, Y); x.stroke(); }
        const r = Math.min(9, 1.5 + Math.sqrt(z.payload_count || 1) * .95) * (phone() ? .8 : 1), glow = x.createRadialGradient(X0, Y, 0, X0, Y, r * 2.4); glow.addColorStop(0, faint(c, .75)); glow.addColorStop(1, faint(c, 0));
        x.fillStyle = glow; x.fillRect(X0 - r * 2.4, Y - r * 2.4, r * 4.8, r * 4.8); x.fillStyle = c; x.beginPath(); x.arc(X0, Y, Math.max(1.1, r * .5), 0, 7); x.fill();
      }
      x.globalAlpha = 1; const z = F[at];
      if (z.year >= y0) {
        const X0 = px(z.when), Y = py(z); x.strokeStyle = x.fillStyle = WHITE; x.lineWidth = 2; x.beginPath(); x.moveTo(X0, H); x.lineTo(X0, Y); x.stroke(); x.beginPath(); x.arc(X0, Y, 5, 0, 7); x.fill();
        const t = `${z.rocket}, ${z.year}`; x.font = `600 14px ${font}`; const w = x.measureText(t).width, L = Math.max(2, X0 + 12 + w > W ? X0 - 12 - w : X0 + 12), T = Math.max(level(.96), Math.min(H - 12, Y + 5)); x.lineWidth = 5; x.strokeStyle = SKY; x.lineJoin = "round"; x.strokeText(t, L, T); x.fillText(t, L, T);
      }
      one(".st-ln-lv").innerHTML = [[1, "Orbit, but the wrong one"], [.44, "100 km: space begins"]].map(([k, t]) => `<span style="top:${level(k) + 3}px">${t}</span>`).join("");
      const lastYear = X.years[X.years.length - 1].year, step = since ? 5 : 10, spans = []; for (let a = since || Math.floor(y0 / 10) * 10; a <= lastYear; a += step) spans.push([Math.max(a, y0), Math.min(a + step - 1, lastYear), a]);
      if (spans.length > 2 && spans[spans.length - 1][1] - spans[spans.length - 1][0] < 2) { spans[spans.length - 2][1] = lastYear; spans.pop(); }   // a year or two on its own says little
      one(".st-ln-er").innerHTML = spans.map(([a, b, name], i) => {
        const y = X.years.filter((r) => r.year >= a && r.year <= b), n = y.reduce((s, r) => s + r.launches, 0), f = y.reduce((s, r) => s + r.failures, 0);
        const left = i === 0 ? 0 : Math.max(px(Date.UTC(a, 0, 1)), i === 1 && !since ? (phone() ? 31 : 52) : 0);
        return `<span style="left:${left}px"><b>${share(f, n)}${!phone() && i === spans.length - 1 ? " failed" : ""}</b>${since ? (phone() ? `${a}–${String(b).slice(2)}` : `${a} to ${b}`) : phone() ? `${String(name).slice(2)}s` : `${name}s`}</span>`;
      }).join("");
    }
    function failureCard() {
      const z = F[at];
      one("#launch-failure").innerHTML = `<div><p class="st-ln-fine">${day(z.launch_date, 1)}</p><h3>${esc(z.lost)}</h3><p class="st-ln-p">${esc(z.cause)}${z.note ? ` GCAT’s note: “${esc(z.note)}”.` : ""}</p>${z.said ? `<p class="st-ln-p">${esc(z.said)}</p>` : ""}${z.part ? `<p class="st-ln-p">It reached orbit, but not a useful one. GCAT scores the launch ${Math.round(z.success_fraction * 100)}% successful.</p>` : ""}</div>
<dl class="st-ln-ob"><dt>Rocket</dt><dd>${esc(z.rocket)}${z.pad ? "" : `, ${z.flight_number === 1 ? "its first flight" : z.version_flight_number === 1 ? "first flight of this version" : `flight ${num(z.version_flight_number)}${z.version_flight_number === z.flight_number ? "" : " of this version"}`}`}</dd><dt>From</dt><dd>${esc(z.site || "Not recorded")}${z.country && z.country !== "At sea" ? `, ${esc(z.country)}` : ""}</dd><dt>Highest point</dt><dd>${height(z)}</dd>${z.owner ? `<dt>Owner</dt><dd>${esc(z.owner)}</dd>` : ""}<dt>Afterwards</dt><dd>${esc(z.afterwards)}</dd></dl>${config.pages ? `<a class="st-ln-tl" id="launch-failure-page" href="${pageOf(z.launch_tag)}">Open this launch’s page</a>` : ""}`;
    }
    const hits = () => { const w = query.toLowerCase().split(/\s+/).filter(Boolean); return shown().filter((z) => w.every((k) => z.find.includes(k))).reverse(); };
    function table() {
      const L = hits();
      one("#launch-found").textContent = `${many(L.length, "failed launch", "failed launches")}${what >= 0 ? `, ${G[what].toLowerCase()}` : ""}${since ? `, since ${since}` : ""}, newest first`;
      one(".st-ln-tb").innerHTML = (L.length ? '<div class="st-ln-tr st-ln-th"><span>Date</span><span>Rocket and place</span><span>What was lost</span><span>What went wrong</span><span>Highest point</span></div>' : '<p class="st-ln-p">Nothing matches. Try a rocket, a country or a year.</p>')
        + L.slice(0, rows).map((z) => `<button type="button" class="st-ln-tr" id="launch-found-${z.launch_tag}" data-see="${z.i}" aria-pressed="${z.i === at}"><span>${day(z.launch_date)}</span><span><b>${esc(z.rocket)}</b><small>${esc(z.site || "")}</small></span><span>${esc(z.lost)}</span><span>${esc(z.cause)}</span><span>${z.pad ? "On the pad" : z.part ? "Orbit" : height(z).replace("About ", "~").replace("Under 1 km", "<1 km").replace("Not recorded", "–")}</span></button>`).join("");
      one("#launch-found-more").hidden = L.length <= rows; one("#launch-found-copy").hidden = !L.length;
    }
    function failures() {
      all("[data-why]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.why === what))); all("[data-since]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.since === since)));
      picture(); failureCard(); table();
      const L = shown(), i = L.indexOf(F[at]); one("#launch-fail-where").textContent = `${num(i + 1)} of ${num(L.length)}`; one("#launch-fail-prev").disabled = i <= 0; one("#launch-fail-next").disabled = i >= L.length - 1;
      all(".st-ln-wc button").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.see === at)));
    }
    function see(i, move) {
      at = i; if (since && F[i].year < since) since = 0; if (what >= 0 && F[i].group !== what) what = -1;
      failures();
      if (move) { go(one(".st-ln-cb"), 22); const r = one("#launch-failure").getBoundingClientRect(), low = foot() - Math.min(260, innerHeight * .4); if (r.top > low) shift(r.top - low); }
    }
    canvas.addEventListener("click", (e) => { const r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; let best = null, least = 1e9; for (const o of spots) { const above = y < o.y ? o.y - y : 0, d = Math.hypot((x - o.x) * 1.6, Math.min(Math.abs(y - o.y), 40 + above) * .5); if (d < least) { least = d; best = o.z; } } if (best) { see(best.i); peek(one("#launch-failure"), 170); } });
    one("#launch-find").addEventListener("input", (e) => { query = e.target.value; rows = ROWS; table(); });
    rockets(); failures();
    return {
      seeRocket, seeFailure: (tag) => see(byTag.get(tag), true), redraw: (wide) => { if (wide) rockets(); picture(); },
      press(b) {
        const d = b.dataset;
        if (d.pick) { steady(() => one(`#launch-rocket-${d.pick}`), () => { pickRocket(+d.pick); rocketCard(); }); if (narrow()) peek(panel); else topOfCard(); }
        else if (d.order) { order = +d.order; rockets(); }
        else if (b.id === "launch-rockets-all") { const k = one("#launch-rockets-new").querySelectorAll(".st-ln-vh").length; everyNew = true; rockets(); const n = all("#launch-rockets-new .st-ln-vh")[k]; if (n) n.focus({ preventScroll: true }); }
        else if (b.id === "launch-rocket-more") { more = !more; rocketCard(); one("#launch-rocket-more").focus({ preventScroll: true }); }
        else if (d.only) { onlyFailed = d.only === "1"; one(".st-ln-fw").classList.toggle("is-bad", onlyFailed); showFlight(onlyFailed ? nearest(flight) : flight); peek(one("#launch-flight"), 170); }
        else if (d.fly) { const L = flown(), n = L[L.indexOf(flight) + +d.fly]; if (n) showFlight(n); peek(one("#launch-flight"), 170); }
        else if (d.why) { what = +d.why; rows = ROWS; const L = shown(); if (L.length && !L.includes(F[at])) at = L[L.length - 1].i; else if (!L.length) what = -1; failures(); }
        else if (d.since) { since = +d.since; rows = ROWS; const L = shown(); if (!L.includes(F[at])) { if (!L.length) what = -1; const M = shown(); at = M[M.length - 1].i; } failures(); }
        else if (d.step) { const L = shown(), n = L[L.indexOf(F[at]) + +d.step]; if (n) see(n.i); peek(one("#launch-failure"), 170); }
        else if (d.see) see(+d.see, true);
        else if (b.id === "launch-found-more") { rows += MORE; table(); }
        else if (b.id === "launch-found-copy") { const L = hits(); copy(b, [["Date", "Rocket", "Flight number", "Launch site", "Country", "Lost", "Satellites", "What went wrong", "GCAT failure type", "Stage", "GCAT note", "Highest point km"], ...L.map((z) => [z.launch_date, z.rocket, z.version_flight_number, z.site, z.country, z.lost, z.payload_count, z.cause, z.failure_type, z.failure_stage, z.note, z.highest_km])].map((r) => r.map((c) => c ?? "").join("\t")).join("\n") + "\nSource: SatTrack, from GCAT (J. McDowell, planet4589.org), CC BY 4.0", `Copied ${many(L.length, "row", "rows")}`); }
      },
    };
  }

  // ---- presses ----
  const onClick = (e) => {
    const b = e.target.closest("button"), d = b && b.dataset;
    if (!b || b.matches("[role=tab], .st-info")) return;
    if (d.to) go(document.getElementById(d.to));
    else if (d.failure) withPast((p) => p.seeFailure(d.failure));
    else if (b.id.startsWith("launch-quick-")) narrowTo(d.purpose || "", d.rocket || "");
    else if (b.id.startsWith("launch-copy-")) copy(b, d.brief, "Copied, with sources");
    else if (d.site) { const m = marks.find((k) => String(k.lead) === d.site); if (m) pressSite(m.ids); }
    else if (d.here) step(+d.here);
    else if (b.id === "launch-clear") { narrowTo("", ""); one("#launch-purpose").focus({ preventScroll: true }); }
    else if (b.id === "launch-all") { const from = limit, shown = fits(picks.purpose, picks.group); limit = 999; list(); one(".st-ln-ro", shown[from]).focus({ preventScroll: true }); }
    else if (b.classList.contains("st-ln-ro")) { const x = b.parentNode; steady(() => b, () => choose(x)); if (window.sattrackDid) window.sattrackDid("launch_opened"); peek(one(".st-ln-dt", x)); }
    else if (past) past.press(b);
  };
  root.addEventListener("click", onClick);
  if (items.length) {
    one("#launch-purpose").addEventListener("change", (e) => narrowTo(e.target.value, picks.group)); one("#launch-rocket").addEventListener("change", (e) => narrowTo(picks.purpose, e.target.value));
    choose(current); startGlobe();
    if (asked.get("launch") && current.dataset.launch === asked.get("launch")) sight(current);
  }

  const timers = [setInterval(ask, REFRESH_MS), setInterval(clock, 1000)];
  let width = root.clientWidth, soon = 0;
  const onSize = () => { clearTimeout(soon); soon = setTimeout(() => { if (gone || !past) return; past.redraw(root.clientWidth !== width); width = root.clientWidth; }, 150); };
  addEventListener("resize", onSize); document.addEventListener("visibilitychange", ask);
  if (document.fonts) document.fonts.ready.then(() => { if (!gone && past) past.redraw(false); });
  const left = new MutationObserver(() => {
    if (root.isConnected || gone) return;
    gone = true; left.disconnect(); timers.forEach(clearInterval); if (worker) worker.terminate(); if (globe) globe.destroy();
    removeEventListener("resize", onSize); document.removeEventListener("visibilitychange", ask);
    if (window.sattrackLaunches === status) delete window.sattrackLaunches;
  });
  left.observe(document.body, { childList: true, subtree: true });
}
