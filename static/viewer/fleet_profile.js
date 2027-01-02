// A fleet's full page (D-134): the pictures and controls of app/core/fleet_profile_pages.py, which writes every word and
// figure. This draws from the fleet's record (/fleets/<slug>/profile.json), the land's outlines and the front page
// globe's worker, which places each satellite (home_worker.js).
//
// - A section is drawn when its tab is open: a hidden one has no width (static/pages/fleets.js says "fleet-pane").
// - Nothing moves by itself but the satellites. A globe turns only when something is pressed.
// - clamp is (low, value, high) everywhere.
import { StoryGlobe } from "./story_globe.js";

const RAD = Math.PI / 180, RE = 6378.137, DAY = 864e5, YEAR = 365.25 * DAY, TURN = 7.2921159e-5, REFRESH_MS = 20_000;
const CYAN = "#69c4f7";    // working satellites on the front page's globe (story_globe.js), the same here (owner, 28 Dec 2026)
const BLUE = "#7fa9ea", PALE = "#a9c6f5", GOLD = "#e2b765", RED = "#e0705c", TEXT = "#9aa8bd", BRIGHT = "#f4f7fb", SOFT = "#c3cddb", GRID = "#182133", DARK = "#05070d";
const NETWORKS = { Starlink: BLUE, OneWeb: "#62c7a5", Kuiper: "#e8bd62", Qianfan: "#ec8d78", "Hulianwang Digui": "#b8a0f2", "Byuro 1440": "#e6ebf3" };
const KINDS = { working_satellite: "#5cb8ea", dead_satellite: "#5585d6", rocket_stage: "#e29a2d", debris: "#a78bfa", unidentified: "#8b98ad" };
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
// the exporter's places (pipeline/scripts/export_fleet_profiles.py CITIES; tests/app/test_fleet_profiles.py compares them)
const PLACES = { London: [51.5, -0.12, "Europe/London"], "New York": [40.7, -74, "America/New_York"], "Los Angeles": [34.05, -118.2, "America/Los_Angeles"],
  "São Paulo": [-23.5, -46.6, "America/Sao_Paulo"], Lagos: [6.5, 3.4, "Africa/Lagos"], Nairobi: [-1.3, 36.8, "Africa/Nairobi"], Dubai: [25.2, 55.3, "Asia/Dubai"], Delhi: [28.6, 77.2, "Asia/Kolkata"],
  Singapore: [1.35, 103.8, "Asia/Singapore"], Tokyo: [35.7, 139.7, "Asia/Tokyo"], Sydney: [-33.9, 151.2, "Australia/Sydney"], "Tromsø": [69.6, 18.9, "Europe/Oslo"] };

export const clamp = (low, value, high) => Math.max(low, Math.min(high, value));
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const num = (v) => Math.round(v).toLocaleString("en-GB"), pl = (n, one, many) => `${num(n)} ${n === 1 ? one : many || `${one}s`}`;
const signed = (v) => (v === 0 ? "no change" : v > 0 ? `+${num(v)}` : `−${num(-v)}`), trim = (v) => String(+v.toFixed(1));
const ms = (d) => Date.parse(d.length === 4 ? `${d}-07-01` : d.length === 7 ? `${d}-15` : d);
const day = (d) => (d.length < 7 ? d : `${d.length < 10 ? "" : `${+d.slice(8, 10)} `}${MONTHS[+d.slice(5, 7) - 1]} ${d.slice(0, 4)}`), monthOf = (d) => day(d.slice(0, 7));
const hours = (m) => (m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`);
const step = (span, most, of = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000]) => of.find((s) => span / s <= most) || of[of.length - 1];
const apart = (a, b) => Math.abs((a - b + 540) % 360 - 180);
const middle = (list) => [...list].sort((a, b) => a - b)[list.length >> 1];

export function mount(root, config) {
  const one = (s, e = root) => e.querySelector(s), all = (s, e = root) => Array.from(e.querySelectorAll(s));
  const phone = () => root.clientWidth < 620, font = getComputedStyle(root).fontFamily;
  const status = { ready: false, error: null, drawn: {}, pass: null, launch: null };   // read by the browser checks
  window.sattrackFleet = status;
  let R = null, land = null, sky = null, row = null, members = null, worker = null, hero = null, first = null, placed;
  const satellitesIn = new Promise((done) => { placed = done; });

  // ---- drawing tools ----
  function paper(canvas, ratio) {   // a canvas at the width it has, `ratio` as tall
    const W = canvas.clientWidth, H = Math.round(W * ratio), k = Math.min(2, devicePixelRatio || 1), x = canvas.getContext("2d");
    canvas.style.height = `${H}px`; canvas.width = W * k; canvas.height = H * k; x.scale(k, k); x.font = `14px ${font}`;
    return [x, W, H];
  }
  const svg = (W, H, label, inner) => `<svg class="fp-svg" viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="${esc(label)}">${inner}</svg>`;
  const across = (x1, x2, y, colour = GRID, more = "") => `<line x1="${x1}" x2="${x2}" y1="${y}" y2="${y}" stroke="${colour}" ${more}/>`;
  const up = (x, y1, y2, colour, more = "") => `<line x1="${x}" x2="${x}" y1="${y1}" y2="${y2}" stroke="${colour}" ${more}/>`;
  const words = (x, y, text, anchor = "start", style = "") => `<text x="${x}" y="${y}" text-anchor="${anchor}"${style ? ` style="${style}"` : ""}>${esc(text)}</text>`;
  const through = (points) => `M${points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join("L")}`;
  const fine = (text) => `<p class="fp-fine">${text}</p>`;
  const scale = (lo, hi, y, s, x1, x2, unit = "") => { let o = ""; for (let v = Math.ceil(lo / s) * s; v < hi; v += s) o += across(x1, x2, y(v)) + words(x1 - 8, y(v) + 5, num(v) + unit, "end"); return o; };
  function yearMarks(from, to, x, y, most) { let o = ""; const s = step(to - from + 1, most, [1, 2, 5, 10, 20]); for (let v = Math.ceil(from / s) * s; v <= to; v += s) o += words(x(Date.UTC(v, 0, 1)), y, v, "middle"); return o; }

  // ---- the Earth and the satellites ----
  const at = (r, seconds = 0) => {   // where satellite row r is, inertial, in Earth radii, `seconds` from the worker's time
    const s = sky.states, o = 8 * r, a = s[o + 6] * seconds, c = Math.cos(a), n = Math.sin(a);
    return [s[o] * c + s[o + 3] * n, s[o + 1] * c + s[o + 4] * n, s[o + 2] * c + s[o + 5] * n];
  };
  const rowsOf = (ids) => ids.map((id) => row.get(id)).filter((r) => r !== undefined && sky.states[8 * r] === sky.states[8 * r]);
  const onOrbit = (node, tilt, far, a) => { const c = Math.cos(a), s = Math.sin(a), k = Math.cos(tilt); return [far * (Math.cos(node) * c - Math.sin(node) * k * s), far * (Math.sin(node) * c + Math.cos(node) * k * s), far * Math.sin(tilt) * s]; };
  const fromLatLon = (lat, lon, far = 1) => [far * Math.cos(lat * RAD) * Math.cos(lon), far * Math.cos(lat * RAD) * Math.sin(lon), far * Math.sin(lat * RAD)];
  function under(r) { const p = at(r), far = Math.hypot(...p); return { lat: Math.asin(p[2] / far) / RAD, lon: (((Math.atan2(p[1], p[0]) - sky.gmst) / RAD + 540) % 360 + 360) % 360 - 180, far }; }

  // The Earth seen from over (lon0, lat0) (inertial, radians), R px in radius. behind(g) draws first, what is beyond it
  function earth(canvas, ratio, lon0, lat0, radius, behind, over, centre = (W) => W / 2) {
    const [x, W, H] = paper(canvas, ratio), rad = radius(W, H), cx = centre(W, H), cy = H / 2, sl = Math.sin(lon0), cl = Math.cos(lon0), sf = Math.sin(lat0), cf = Math.cos(lat0);
    const P = (v) => [cx + rad * (-v[0] * sl + v[1] * cl), cy - rad * (-v[0] * sf * cl - v[1] * sf * sl + v[2] * cf), v[0] * cf * cl + v[1] * cf * sl + v[2] * sf];
    const g = { x, W, H, R: rad, cx, cy, P, seen: (q) => q[2] > 0 || Math.hypot(q[0] - cx, q[1] - cy) > rad,
      limb: (v) => { const q = P(v); if (q[2] >= 0) return q; const h = Math.hypot(q[0] - cx, q[1] - cy) || 1; return [cx + (q[0] - cx) / h * rad, cy + (q[1] - cy) / h * rad, q[2]]; },
      track(node, tilt, far, front, colour, width, strength) {   // one lap of an orbit, the near or the far half
        x.strokeStyle = colour; x.lineWidth = width; x.globalAlpha = strength; x.beginPath();
        let on = false, last = null;
        for (let i = 0; i <= 120; i++) {
          const q = P(onOrbit(node, tilt, far, i / 60 * Math.PI));
          if ((q[2] > 0) === front) { if (!on) x.moveTo(...(last || q).slice(0, 2)); x.lineTo(q[0], q[1]); on = true; } else { if (on) x.lineTo(q[0], q[1]); on = false; }
          last = q;
        }
        x.stroke(); x.globalAlpha = 1;
      },
      circle(point, colour, dash, width) { x.strokeStyle = colour; x.lineWidth = width; x.setLineDash(dash); x.beginPath(); let on = false; for (let i = 0; i <= 120; i++) { const q = P(point(i / 60 * Math.PI)); if (q[2] > 0) { if (on) x.lineTo(q[0], q[1]); else x.moveTo(q[0], q[1]); on = true; } else on = false; } x.stroke(); x.setLineDash([]); },
      dot(q, size) { x.beginPath(); x.arc(q[0], q[1], size, 0, 7); x.fill(); } };
    if (behind) behind(g);
    const shade = x.createRadialGradient(cx - rad * 0.35, cy - rad * 0.4, rad * 0.1, cx, cy, rad); shade.addColorStop(0, "#1a3769"); shade.addColorStop(1, "#0b1834");
    x.fillStyle = shade; x.beginPath(); x.arc(cx, cy, rad, 0, 7); x.fill(); x.save(); x.clip(); x.fillStyle = "#34507d";
    for (const ring of land) { const q = ring.map(([lon, lat]) => g.limb(fromLatLon(lat, lon * RAD + sky.gmst))); if (!q.some((v) => v[2] > 0)) continue; x.beginPath(); q.forEach((v, i) => (i ? x.lineTo(v[0], v[1]) : x.moveTo(v[0], v[1]))); x.fill(); }
    if (over) over(g);
    x.restore();
    return g;
  }
  function flatLand(x, X, Y, colour) { x.fillStyle = colour; for (const ring of land) for (const s of [0, -360, 360]) { if (!ring.some((q) => q[0] + s > -180 && q[0] + s < 180)) continue; x.beginPath(); ring.forEach((q, i) => (i ? x.lineTo(X(q[0] + s), Y(q[1])) : x.moveTo(X(q[0] + s), Y(q[1])))); x.fill(); } }
  // The Earth's edge along the foot of a height picture; returns nothing, only paints
  function edge(x, W, H, top) { const r = W * 2.2, cy = top + r, glow = x.createRadialGradient(W / 2, cy, r - 2, W / 2, cy, r + 46); glow.addColorStop(0, "rgba(96,160,250,.75)"); glow.addColorStop(0.25, "rgba(80,140,240,.28)"); glow.addColorStop(1, "rgba(80,140,240,0)");
    x.fillStyle = glow; x.beginPath(); x.arc(W / 2, cy, r + 46, 0, 7); x.fill(); const body = x.createLinearGradient(0, top, 0, H); body.addColorStop(0, "#1b4580"); body.addColorStop(1, "#0a1a38"); x.fillStyle = body; x.beginPath(); x.arc(W / 2, cy, r, 0, 7); x.fill(); }
  function heightLines(x, W, lo, hi, left, Y, unit) { const s = step(hi - lo, 5, [10, 20, 50, 100, 200, 500, 1000, 2000]); x.textAlign = "right"; for (let v = Math.ceil(lo / s) * s; v < hi; v += s) { x.strokeStyle = "rgba(154,168,189,.16)"; x.beginPath(); x.moveTo(left, Y(v)); x.lineTo(W, Y(v)); x.stroke(); x.fillStyle = TEXT; x.fillText(num(v) + unit, left - 8, Y(v) + 5); } x.textAlign = "left"; }

  // Labels in shaded boxes, a little way off the line each one names and joined to it by a pointer. Each goes where it covers
  // the fewest of `busy` (points along every line drawn) and none of the boxes before it. A label: {text, colour, points: where
  // on its line it may point, best first}. `taken`: boxes [x, y, w, h] to keep clear of; the new ones are added to it.
  const ruler = document.createElement("canvas").getContext("2d");
  function boxed(labels, busy, taken, [x0, y0, x1, y1]) {
    let o = ""; ruler.font = `600 14px ${font}`;
    const meets = (a, c, m = 5) => a[0] < c[0] + c[2] + m && c[0] < a[0] + a[2] + m && a[1] < c[1] + c[3] + m && c[1] < a[1] + a[3] + m;
    for (const l of labels) {
      const w = Math.ceil(ruler.measureText(l.text).width) + 16, h = 25; let best = null;
      l.points.forEach(([px, py], rank) => {
        if (px < x0 || px > x1) return;
        for (const gap of [15, 22, 32, 46, 64]) for (const [bx, by, ex, ey, less] of [
          ...[0.5, 0.12, 0.88].flatMap((k, i) => [[px - w * k, py - gap - h, px, py - gap, i], [px - w * k, py + gap, px, py + gap, i + 1]]),
          [px + gap, py - h / 2, px + gap, py, 2], [px - gap - w, py - h / 2, px - gap, py, 3]]) {
          if (bx < x0 || bx + w > x1 || by < y0 || by + h > y1) continue;
          const at_ = [bx, by, w, h], way = [Math.min(px, ex) - 1, Math.min(py, ey) - 1, Math.abs(px - ex) + 2, Math.abs(py - ey) + 2];
          if (taken.some((c) => meets(at_, c) || meets(way, c, 1))) continue;
          let cost = gap + less * 3 + rank * 4; for (const [x, y] of busy) if (x > bx - 4 && x < bx + w + 4 && y > by - 4 && y < by + h + 4) cost += 30; else if (x > way[0] - 2 && x < way[0] + way[2] + 2 && y > way[1] - 2 && y < way[1] + way[3] + 2 && Math.hypot(x - px, y - py) > 9) cost += 12;
          if (!best || cost < best.cost) best = { cost, at_, line: [px, py, ex, ey] };
        }
      });
      if (!best) continue;
      const [bx, by] = best.at_, [px, py, ex, ey] = best.line; taken.push(best.at_);
      o += `<g class="fp-tag"><line x1="${px}" y1="${py}" x2="${ex}" y2="${ey}" stroke="${l.colour}"/><circle cx="${px}" cy="${py}" r="2.5" fill="${l.colour}"/><rect x="${bx.toFixed(1)}" y="${by.toFixed(1)}" width="${w}" height="${h}" rx="4" stroke="${l.colour}"/>${words((bx + w / 2).toFixed(1), (by + 17.5).toFixed(1), l.text, "middle", `fill:${l.colour}`)}</g>`;
      l.box = best.at_;
    }
    return o;
  }

  // ---- growth ----
  let span = "all", event = -1;
  function growth() {
    const box = one("#fp-growth"), W = box && box.clientWidth, daily = R.daily;
    if (!W || !daily.length) return;
    const near = span === "near", small = phone(), H = small ? 320 : 430, L = small ? 56 : 60, Rt = small ? 14 : 26, now = ms(R.as_of), have = R.working, T = config.targets;
    const pace = R.pace_per_year ? [R.pace_per_year.past_year, R.pace_per_year.past_three_months] : [0, 0], left = T.filter((t) => t.satellites > have), aim = T.find((t) => t.satellites === config.aim), guess = config.forecast;
    const reach = (n, p) => (p > 0 ? now + (n - have) / p * YEAR : Infinity), t0 = near ? now - 2 * YEAR : ms(daily[0].date);
    let t1 = now;
    if (guess) {
      const r = aim ? Math.min(...pace.map((p) => reach(aim.satellites, p))) : 0;
      t1 = Math.min(Math.max(aim && aim.deadline ? ms(aim.deadline) + 0.7 * YEAR : 0, r === Infinity ? 0 : r + 0.4 * YEAR, now + (near ? 2 : 3) * YEAR), now + (near ? 3 : 11) * YEAR);
      if (!near) { t1 = Math.min(t1, now + Math.max(4 * YEAR, (now - t0) * 1.3)); for (const t of left) if (t.deadline && ms(t.deadline) > now && ms(t.deadline) < now + 6 * YEAR) t1 = Math.max(t1, ms(t.deadline) + 0.5 * YEAR); }
    }
    const then = (p, t) => have + p * (t - now) / YEAR, inView = daily.filter((d) => ms(d.date) >= t0), launched = !near && inView.some((d) => d.launched_total > d.working);
    const top = Math.max(1, have, ...inView.map((d) => (launched ? d.launched_total : d.working)), ...(guess ? pace.map((p) => then(p, t1)) : []));
    const shown = T.filter((t) => t.satellites <= top * (small ? 1.5 : 1.9) || (t === aim && t.satellites < top * 3.2)), most = Math.max(top, ...shown.map((t) => t.satellites)) * 1.07;
    const X = (t) => L + (t - t0) / (t1 - t0 || 1) * (W - L - Rt), Y = (v) => H - 28 - Math.max(0, v) / most * (H - 54);
    let o = scale(0, most * 0.97, Y, step(most, 5), L, W - Rt) + yearMarks(new Date(t0).getUTCFullYear() + 1, new Date(t1 - 20 * DAY).getUTCFullYear(), X, H - 7, small ? 5 : 11);
    const path = (key) => { let s = "", before = 0; for (const d of daily) { const t = ms(d.date); if (t < t0) { before = d[key]; continue; } s += `${s ? "" : `M${X(t0).toFixed(1)},${Y(before).toFixed(1)}`}H${X(t).toFixed(1)}V${Y(d[key]).toFixed(1)}`; } return `${s || `M${X(t0)},${Y(before)}`}H${X(now).toFixed(1)}`; };
    if (t1 > now) o += `<rect x="${X(now)}" y="14" width="${W - Rt - X(now)}" height="${H - 42}" fill="#0b1220"/>${X(t1) - X(now) > 100 ? words(X(now) + 7, H - 36, "Our estimate") : ""}`;
    const line = path("working");
    o += `<path d="${line}V${Y(0)}H${X(t0)}Z" fill="${BLUE}" opacity=".24"/>${launched ? `<path d="${path("launched_total")}" fill="none" stroke="${SOFT}" stroke-width="1.4" opacity=".7"/>` : ""}<path d="${line}V${Y(have)}" fill="none" stroke="${BLUE}" stroke-width="2.6"/>`;
    const busy = [], tags = [], along = (xa, ya, xb, yb) => { const n = Math.ceil(Math.hypot(xb - xa, yb - ya) / 4); for (let k = 0; k <= n; k++) busy.push([xa + (xb - xa) * k / n, ya + (yb - ya) * k / n]); };
    for (const key of launched ? ["working", "launched_total"] : ["working"]) { let q = null; for (const d of daily) { const x = X(ms(d.date)); if (x < L || (q && x - q[0] < 3)) continue; const y = Y(d[key]); if (q) along(q[0], q[1], x, y); q = [x, y]; } }
    let last = 1e9, key = "";
    for (const t of [...shown].sort((a, b) => a.satellites - b.satellites)) {
      const y = Y(t.satellites), done = have >= t.satellites;
      if (last - y < 21) continue;
      last = y; along(L, y, W - Rt, y);
      o += across(L, W - Rt, y, done ? "#5f7fb0" : GOLD, 'stroke-dasharray="2 5"');
      tags.push({ text: small ? num(t.satellites) : `${num(t.satellites)}: ${t.label[0].toLowerCase()}${t.label.slice(1)}`, colour: done ? PALE : GOLD, points: [0.06, 0.12, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9].map((k) => [L + k * (W - Rt - L), y]) });
    }
    if (guess) pace.map((p, i) => ({ p, y: Y(then(p, t1)), colour: i ? PALE : BRIGHT, text: i ? "Pace of the past 3 months" : "Pace of the past year" })).filter((r) => r.p >= 0).forEach((r) => {
      const xa = X(now), ya = Y(have), xb = X(t1); along(xa, ya, xb, r.y);
      o += `<line x1="${xa}" y1="${ya}" x2="${xb}" y2="${r.y}" stroke="${r.colour}" stroke-width="2" stroke-dasharray="7 6"/>`;
      if (small) key += `<span><svg width="26" height="4" aria-hidden="true"><line x1="0" x2="26" y1="2" y2="2" stroke="${r.colour}" stroke-width="2" stroke-dasharray="6 4"/></svg>${r.text}</span>`;
      if (!small) tags.unshift({ text: r.text, colour: r.colour, points: [0.72, 0.62, 0.82, 0.52, 0.9, 0.42, 0.97, 0.32].map((k) => [xa + k * (xb - xa), ya + k * (r.y - ya)]) });
    });
    for (const t of T) {
      const when = t.deadline && ms(t.deadline);
      if (!when || when < t0 || when > t1) continue;
      const x = X(when), y = Y(t.satellites), on = t.satellites <= most, from = Math.max(16, y); along(x, from, x, H - 28);
      o += up(x, from, H - 28, "#d9806f", 'stroke-width="1.4"') + (on ? `<circle cx="${x}" cy="${y}" r="5" fill="${DARK}" stroke="#d9806f" stroke-width="2"/>` : "");
      tags.unshift({ text: small ? `Due ${t.deadline.slice(0, 4)}` : `${when < now ? "Was due" : "Due"} ${monthOf(t.deadline)}`, colour: "#e79c8d", points: [0.25, 0.4, 0.55, 0.7, 0.85, 0.12].map((k) => [x, from + k * (H - 28 - from)]) });
    }
    const had = (t) => { let v = 0; for (const d of daily) if (ms(d.date) <= t) v = d.working; return v; };
    let px = -99;
    config.events.forEach((e, i) => {
      const t = ms(e.date);
      if (t < t0) return;
      const x = Math.max(L + 9, X(t)), y = Math.max(26, Y(had(t)) - (x - px < 20 ? 36 : 16)), on = i === event;
      px = x; for (const d of [-9, 0, 9]) busy.push([x + d, y - 9], [x + d, y], [x + d, y + 9]);
      o += `${up(x, y, Y(had(t)), TEXT)}<circle cx="${x}" cy="${y}" r="9.5" fill="${on ? GOLD : "#1a2336"}" stroke="${TEXT}"/>${words(x, y + 4.5, i + 1, "middle", `font-size:12px;fill:${on ? DARK : BRIGHT}`)}`;
    });
    o += `<circle cx="${X(now)}" cy="${Y(have)}" r="4.5" fill="#fff"/>`;
    tags.unshift({ text: `${num(have)} now`, colour: "#ffffff", points: [[X(now), Y(have)]] });
    const estimate = t1 > now && X(t1) - X(now) > 100 ? [[X(now) + 4, H - 52, 96, 22]] : [];
    o += boxed(tags, busy, estimate, [L + 2, 3, W - 3, H - 30]);
    status.growth = { labels: tags.map((l) => ({ text: l.text, box: l.box || null, over: l.box ? busy.filter(([x, y]) => x > l.box[0] && x < l.box[0] + l.box[2] && y > l.box[1] && y < l.box[1] + l.box[3]).length : 0 })), W, H };
    box.innerHTML = svg(W, H, `${num(have)} working now. ${config.verdict}.`, o) + (key ? `<p class="fp-key">${key}</p>` : "") + fine(`Blue is satellites working${launched ? "; the pale line is all launched so far" : ""}.${shown.some((t) => t.deadline) ? " Red marks a deadline." : ""}`);
  }
  function sameAge() {
    const box = one("#fp-same-age"), W = box && box.clientWidth;
    if (!W || !members) return;
    const small = phone(), H = small ? 230 : 280, L = 60, Rt = small ? 104 : 128, of = members.filter((m) => m.launched_by_month.length > 3), mine = of.find((m) => m.slug === config.slug);
    if (!mine) return;
    const months = mine.name === "Starlink" ? 36 : Math.max(12, mine.launched_by_month.length + 2), end = (m) => Math.min(months, m.launched_by_month.length - 1), most = Math.max(...of.map((m) => m.launched_by_month[end(m)])) * 1.06;
    const X = (m) => L + m / months * (W - L - Rt), Y = (v) => H - 26 - v / most * (H - 38);
    let o = scale(0, most, Y, step(most, 5), L, W - Rt); for (let m = 0, s = months > 40 ? 12 : months > 20 ? 6 : 3; m <= months; m += s) o += words(X(m), H - 6, m, "middle");
    const rows = of.map((m) => ({ m, y: Y(m.launched_by_month[end(m)]) })).sort((a, b) => a.y - b.y);
    let low = -99; for (const r of rows) low = r.t = Math.max(r.y + 5, low + 17);
    for (let i = rows.length - 1, most_ = H - 30; i >= 0; i--) { rows[i].t = Math.min(rows[i].t, most_); most_ = rows[i].t - 17; }
    for (const { m, t } of rows) { const on = m === mine, c = NETWORKS[m.name] || TEXT, e = end(m); o += `<path d="${through(m.launched_by_month.slice(0, e + 1).map((v, i) => [X(i), Y(v)]))}" fill="none" stroke="${c}" stroke-width="${on ? 3.4 : 1.9}"/><circle cx="${X(e)}" cy="${Y(m.launched_by_month[e])}" r="${on ? 4.5 : 3}" fill="${c}"/>${words(W - Rt + 8, t, m.title.split(" (")[0], "start", `fill:${c}${on ? ";font-weight:600" : ""}`)}`; }
    box.innerHTML = svg(W, H, "Satellites launched, by months since each network's first full launch", o) + fine("Satellites launched, by months since the first launch that carried five or more.");
  }

  // ---- above you ----
  let place = { name: "London", lat: PLACES.London[0], lon: PLACES.London[1], zone: PLACES.London[2] }, ahead = 0;
  const mineRows = () => (status.mine = status.mine || rowsOf(R.satellites.satcat_id));
  // How many of `rows` are at least `least` degrees up from (lat, lon) at `t` seconds; their [azimuth, height] into `out`
  function overhead(rows, lat, lon, t, least, out) {
    const g = sky.gmst + TURN * t + lon * RAD, c = Math.cos(lat * RAD), ux = c * Math.cos(g), uy = c * Math.sin(g), uz = Math.sin(lat * RAD), bar = Math.sin(least * RAD); let k = 0;
    for (const r of rows) { const p = at(r, t), x = p[0] - ux, y = p[1] - uy, z = p[2] - uz, h = x * ux + y * uy + z * uz; if (h <= 0) continue; const e = h / Math.hypot(x, y, z); if (e < bar) continue; k++;
      if (out) out.push([(Math.atan2(-x * Math.sin(g) + y * Math.cos(g), -x * uz * Math.cos(g) - y * uz * Math.sin(g) + z * c) / RAD + 360) % 360, Math.asin(e) / RAD]); }
    return k;
  }
  const clock = (when, more = {}) => new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: place.zone, ...more }).format(when);
  function aboveYou() {
    const canvas = one("#fp-sky");
    if (!canvas.clientWidth || !sky) return;
    const when = Date.now() + ahead * 60000, seen = [], bar = R.elevation_deg, t = (when - sky.when) / 1000, you = place.name ? place.name : "you", links = config.in_view_words === "in reach";
    overhead(mineRows(), place.lat, place.lon, t, 0, seen);
    const high = seen.filter((a) => a[1] >= bar).length, whenWords = ahead ? "then" : "right now";
    one("#fp-sky-title").textContent = seen.length ? `${num(seen.length)} ${config.title} satellite${seen.length === 1 ? " is" : "s are"} above ${you} ${whenWords}` : `No ${config.title} satellites are above ${you} ${whenWords}`;
    one("#fp-sky-words").innerHTML = seen.length ? `<b>${num(high)}</b> ${high === 1 ? "is" : "are"} at least ${bar}° up, ${links ? "high enough for a dish or handset to connect" : config.service === "navigation" ? "high enough to help a phone find itself" : "clear of most buildings and trees"}. The rest are low, near the horizon.` : config.high ? "They stay over another part of the world, so they never rise here." : "They come and go. Move the slider to find the next one.";
    one("#fp-time").textContent = `${ahead ? `In ${hours(ahead)}` : "Now"}, ${clock(when)} local time`;
    const small = phone(), [x, W, H] = paper(canvas, small ? 0.72 : canvas.clientWidth > 800 ? 0.44 : 0.58), X = (a) => ((a + 180) % 360) / 360 * W, Y = (e) => H - 30 - e / 90 * (H - 44), night = x.createLinearGradient(0, 0, 0, H - 30);
    night.addColorStop(0, "#060a14"); night.addColorStop(1, "#14213a"); x.fillStyle = night; x.fillRect(0, 0, W, H - 30);
    x.fillStyle = "#0a0d13"; x.beginPath(); x.moveTo(0, H - 30); for (let i = 0; i <= W; i += 6) x.lineTo(i, H - 34 - 3 * Math.sin(i * 0.021) - 2 * Math.sin(i * 0.057 + 1)); x.lineTo(W, H - 26); x.lineTo(0, H - 26); x.fill();
    x.strokeStyle = "rgba(154,168,189,.4)"; x.setLineDash([4, 5]); x.beginPath(); x.moveTo(0, Y(bar)); x.lineTo(W, Y(bar)); x.stroke(); x.setLineDash([]);
    const size = seen.length > 200 ? 1.9 : seen.length > 40 ? 2.6 : 4;
    for (const a of seen) { const on = a[1] >= bar; x.globalAlpha = on ? 1 : 0.5; x.fillStyle = on ? "#cfe0fb" : BLUE; x.beginPath(); x.arc(X(a[0]), Y(a[1]), size, 0, 7); x.fill(); }
    x.globalAlpha = 1; const label = links ? `High enough to connect, ${bar}°` : `${bar}° up`; x.fillStyle = "rgba(8,13,25,.7)"; x.fillRect(4, Y(bar) - 22, x.measureText(label).width + 9, 19); x.fillStyle = TEXT; x.fillText(label, 8, Y(bar) - 7);
    x.fillStyle = SOFT; for (const [text, a] of small ? [["N", 0], ["E", 90], ["S", 180], ["W", 270]] : [["North", 359.9], ["East", 90], ["South", 180], ["West", 270]]) { const q = X(a); x.textAlign = q < 24 ? "left" : q > W - 24 ? "right" : "center"; x.fillText(text, q, H - 9); }
    status.drawn.sky = seen.length;
  }
  const networkDays = new Map();
  function networks() {   // the next 24 hours over the place for every internet network
    const box = one("#fp-networks");
    if (!box || !box.clientWidth || !members || !sky) return;
    const key = `${place.lat.toFixed(2)},${place.lon.toFixed(2)}`;
    if (!networkDays.has(key)) networkDays.set(key, { from: sky.when, rows: members.map((m) => { m.rows = m.rows || rowsOf(m.satcat_ids); return Array.from({ length: 96 }, (_, i) => overhead(m.rows, place.lat, place.lon, i * 900, 25)); }) });
    const got = networkDays.get(key), here = place.name || "your place";
    const list = members.map((m, i) => { const a = got.rows[i]; let gap = 0, run = 0; for (const v of [...a, ...a]) { run = v ? 0 : run + 1; gap = Math.max(gap, run); } return { m, a, part: a.filter(Boolean).length / 96, mean: a.reduce((p, q) => p + q, 0) / 96, gap: Math.min(96, gap) * 15 }; }).sort((p, q) => q.part - p.part || q.mean - p.mean);
    const full = list.filter((l) => l.part === 1);
    box.innerHTML = `<h3>${!full.length ? `No internet network covers ${esc(here)} all day` : full.length === 1 ? `Only ${esc(full[0].m.title)} covers ${esc(here)} all day` : `${full.length} of the ${members.length} internet networks cover ${esc(here)} all day`}</h3><p class="fp-p">The next 24 hours for each network. Brighter means more overhead, and dark means none high enough to connect to.</p><div class="fp-nets">${list.map(({ m, a, part, mean, gap }) => { const most = Math.max(...a, 1); return `<div${m.slug === config.slug ? ' class="is-me"' : ""}><b>${esc(m.title.split(" (")[0])}</b><div class="fp-day" aria-hidden="true">${a.map((v) => `<i style="opacity:${v ? (0.25 + 0.75 * Math.sqrt(v / most)).toFixed(2) : 0}"></i>`).join("")}</div><span class="fp-fine">${part === 1 ? `All day, about ${mean < 10 ? trim(mean) : num(mean)} up` : !part ? "Never" : `${part < 0.01 ? "Under 1" : Math.round(part * 100)}% of the day, longest gap ${hours(gap)}`}</span></div>`; }).join("")}<div class="fp-day-hours" aria-hidden="true"><span></span><div>${[0, 6, 12, 18, 24].map((h) => `<span>${clock(got.from + h * 36e5)}</span>`).join("")}</div><span></span></div></div>${fine(`Local time${place.name ? ` in ${esc(place.name)}` : ""}, checked every 15 minutes. Being overhead doesn’t mean the service is on sale there.`)}`;
  }
  function night() {
    const box = one("#fp-night");
    if (!box || !R.night_sky) return;
    const q = R.night_sky[place.name];
    if (!q) { box.innerHTML = `<h3>${esc(config.title)} in the night sky</h3><p class="fp-p">Choose a city from the list to see how many catch the sunlight after dark.</p>`; return; }
    const best = (a) => a.reduce((m, h) => ((h.sunlit || 0) > (m ? m.sunlit : 0) ? h : m), null), now = best(q.tonight), june = best(q.late_june), a = now ? now.sunlit : 0, b = june ? june.sunlit : 0, most = Math.max(a, b, 1), text = (h) => `${String(Math.floor(h)).padStart(2, "0")}:${h % 1 ? "30" : "00"}`;
    const season = b > a * 1.5 ? (place.lat < 0 ? "Winter" : "Summer") : a > b * 1.5 ? (place.lat < 0 ? "Summer" : "Winter") : null;
    const chart = (title, hs, top) => `<div><b>${title}</b><div class="fp-hours" aria-hidden="true">${[...hs.filter((h) => h.local_hour >= 12), ...hs.filter((h) => h.local_hour < 12)].map((h) => `<i${h.sunlit === null ? ' class="is-day"' : ` style="height:${h.sunlit ? 4 + 96 * h.sunlit / most : 0}%"`}></i>`).join("")}</div><div class="fp-hour-names" aria-hidden="true"><span>Noon</span><span>18:00</span><span>Midnight</span><span>06:00</span><span>Noon</span></div>${fine(top ? `Most at ${text(top.local_hour)}: ${num(top.sunlit)} lit up, ${top.bright ? `${num(top.bright)} bright enough to see` : "none bright enough to see by eye"}.` : "None lit while it’s dark.")}</div>`;
    box.innerHTML = `<h3>${!a && !b ? `No ${esc(config.title)} satellites catch the sunlight here after dark` : `${season ? `${season} nights are` : "Dusk and dawn are"} when most ${esc(config.title)} satellites catch the sunlight over ${esc(place.name)}`}</h3><p class="fp-p">These counts are for ${esc(config.title)} only. Satellites shine by reflected sunlight, so they show only while the ground is dark and they aren’t.</p><div class="fp-nights">${chart("Tonight", q.tonight, now)}${chart("Late June", q.late_june, june)}</div>${fine("Blue is daylight or twilight. Counts those at least 30° up. Our estimate, using today’s fleet for both.")}`;
  }
  const COMPASS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"], compass = (a) => COMPASS[Math.round(a / 45) % 8];
  const bright = (m) => (m <= 3 ? "Bright" : m <= 4.5 ? "Easy to see in a dark sky" : m <= 6 ? "Faint, needs a dark sky" : "Too faint without binoculars");
  function trains() {
    const items = all("#fp-trains [data-train]"), of = items.map((li) => R.trains.find((t) => t.launch_date === li.dataset.train)), most = Math.max(2000, ...of.map((t) => t.length_km)) * 1.03;
    items.forEach((li, i) => {
      const t = of[i], p = place.name && t.passes[place.name];
      one(".fp-train", li).innerHTML = t.offsets_km.map((v) => `<i style="left:${(100 * (v + most * 0.01) / most).toFixed(2)}%"></i>`).join("");
      one(".fp-train-passes", li).innerHTML = !place.name ? fine("Choose a city to see pass times.") : !p || !p.length ? fine(`No sunlit pass over ${esc(place.name)} in the next seven nights.`)
        : `<details><summary>${pl(p.length, "pass", "passes")} over ${esc(place.name)} this week</summary><ul>${p.map((q) => `<li><b>${day(q.start_local.slice(0, 10))}, ${q.start_local.slice(11, 16)}</b>, ${compass(q.from_azimuth_deg)} to ${compass(q.to_azimuth_deg)}, up to ${q.highest_deg}° high.${q.magnitude === null ? "" : ` ${bright(q.magnitude)}.`}</li>`).join("")}</ul></details>`;
    });
  }
  const everywhere = () => { aboveYou(); night(); trains(); requestAnimationFrame(networks); };

  // ---- orbits ----
  let layer = config.first_layer;
  const S = () => R.satellites, near = () => (config.medium ? 260 : 13), lean = () => (config.medium ? 6 : 1.3);
  const inLayer = (l) => S().satcat_id.map((_, i) => i).filter((i) => Math.abs(S().height_km[i] - l.height_km) <= near() && Math.abs(S().inclination_deg[i] - l.inclination_deg) <= lean() && (l.state !== "in_layer" || S().state[i] === "in_layer"));
  const tracks = (l, of) => { if (l.planes) return l.planes; const by = new Map(); for (const i of of) { const k = Math.round(S().node_deg[i] / 4) * 4 % 360; by.set(k, (by.get(k) || 0) + 1); } return [...by]; };
  function layerGlobe() {
    const canvas = one("#fp-layer"), l = config.layers[layer];
    if (!canvas || !canvas.clientWidth || !l || !sky) return;
    const small = canvas.clientWidth < 600, of = inLayer(l), T = tracks(l, of), best = T.reduce((a, v) => (v[1] > a[1] ? v : a), T[0] || [0, 0]), node = best[0] * RAD, tilt = l.inclination_deg * RAD, far = 1 + l.height_km / RE, reach = l.reach_deg;
    const lon0 = node + 30 * RAD, strength = clamp(0.16, 2 / Math.sqrt(T.length || 1), 0.6), poles = reach >= 80;
    const g = earth(canvas, small ? 0.98 : 0.6, lon0, 15 * RAD, (W, H) => Math.min(W * (small ? 0.42 : 0.36), H * 0.45) / far,
      (g) => { const glow = g.x.createRadialGradient(g.cx, g.cy, g.R * 0.96, g.cx, g.cy, g.R * 1.12); glow.addColorStop(0, "rgba(90,150,240,.5)"); glow.addColorStop(1, "rgba(90,150,240,0)"); g.x.fillStyle = glow; g.x.beginPath(); g.x.arc(g.cx, g.cy, g.R * 1.12, 0, 7); g.x.fill();
        for (const v of T) g.track(v[0] * RAD, tilt, far, false, BLUE, 1, strength * 0.45); g.track(node, tilt, far, false, GOLD, 2, 0.45); },
      (g) => { if (poles) return; g.x.fillStyle = "rgba(3,5,10,.62)"; for (const side of [1, -1]) { g.x.beginPath(); for (let i = 0; i <= 90; i++) { const q = g.limb(fromLatLon(side * reach, i / 45 * Math.PI)); if (i) g.x.lineTo(q[0], q[1]); else g.x.moveTo(q[0], q[1]); } g.x.fill(); } });
    const { x, W, H, P } = g;
    g.circle((o) => fromLatLon(0, o, 1.001), "rgba(244,247,251,.75)", [], 1.2); if (!poles) g.circle((o) => fromLatLon(reach, o, 1.001), "rgba(244,247,251,.55)", [4, 5], 1.1);
    for (const v of T) g.track(v[0] * RAD, tilt, far, true, PALE, 1, strength); g.track(node, tilt, far, true, GOLD, 2.6, 1);
    const mine = of.filter((i) => apart(S().node_deg[i], best[0]) <= (l.planes ? l.width_deg : 2)); x.fillStyle = "#fff";
    for (const r of rowsOf(mine.map((i) => S().satcat_id[i]))) { const q = P(at(r)); if (!g.seen(q)) continue; x.globalAlpha = q[2] > 0 ? 1 : 0.4; g.dot(q, mine.length > 40 ? 2.4 : 3.6); } x.globalAlpha = 1;
    const wedge = (a, k) => P([Math.cos(node) * Math.cos(k) - Math.sin(node) * Math.cos(a) * Math.sin(k), Math.sin(node) * Math.cos(k) + Math.cos(node) * Math.cos(a) * Math.sin(k), Math.sin(a) * Math.sin(k)].map((v) => v * 1.01));
    x.strokeStyle = "#fff"; x.lineWidth = 2; x.beginPath(); for (let i = 0; i <= 20; i++) { const q = wedge(tilt * i / 20, 0.3); if (i) x.lineTo(q[0], q[1]); else x.moveTo(q[0], q[1]); } x.stroke();
    const labels = []; const label = (px, py, a, b, right) => { const big = `600 ${small ? 14 : 15}px ${font}`, little = `14px ${font}`; x.font = big; let w = x.measureText(a).width; x.font = little; if (b) w = Math.max(w, x.measureText(b).width); const h = b ? 41 : 23, l_ = clamp(6, right ? px - w : px, W - w - 6), t = clamp(18, py, H - h + 14);
      x.fillStyle = "rgba(5,7,13,.72)"; x.fillRect(l_ - 5, t - 16, w + 10, h); x.font = big; x.fillStyle = BRIGHT; x.fillText(a, l_, t); if (b) { x.font = little; x.fillStyle = SOFT; x.fillText(b, l_, t + 19); } labels.push([a, l_ - 5, t - 16, w + 10, h]); };
    const mid = wedge(tilt * 0.5, 0.46), eq = P(fromLatLon(0, lon0 + 62 * RAD)), topY = small ? 26 : Math.max(30, g.cy - g.R * (far > 1.6 ? far : 1) * 0.93), topX = small ? W - 8 : g.cx + g.R * Math.max(1.06, far > 1.6 ? far * 0.8 : 0);
    label(mid[0] + 4, mid[1] + 5, `Tilt ${Math.round(l.inclination_deg)}°`); if (far > 1.6) { const w = P(fromLatLon(0, lon0 - 62 * RAD)); label(w[0] - 8, w[1] + 26, "Equator", "", true); } else label(eq[0] - 4, eq[1] + 20, "Equator");
    label(topX, topY, poles ? "Passes near both poles" : small ? `Up to ${reach}° north` : `No further north than ${reach}°`, poles ? "so it can see everywhere" : `about as far as ${l.reach_name}`, small);
    label(small ? 8 : g.cx - g.R * 1.1, small ? H - 32 : H - 40, `One ${l.planes ? "plane" : "track"}, in gold`, l.planes ? `${pl(mine.length || best[1], "satellite")} following each other` : "each satellite follows one like it", !small);
    status.labels = { labels, W, H }; one("#fp-layer-words").innerHTML = l.words; all("#fp-layers button").forEach((b, i) => b.setAttribute("aria-pressed", String(i === layer)));
    status.drawn.layer = T.length;
  }
  function heightsNow() {
    const canvas = one("#fp-heights");
    if (!canvas || !canvas.clientWidth) return;
    const small = phone(), [x, W, H] = paper(canvas, small ? 1 : 0.4), h = [...S().height_km].sort((a, b) => a - b), q = (v) => h[Math.floor(v * (h.length - 1))], L = config.layers, low = Math.min(q(0.004), ...L.map((l) => l.height_km)), top = Math.max(q(0.996), ...L.map((l) => l.height_km)), pad = Math.max((top - low) * 0.12, config.medium ? 600 : 25), lo = low - pad, hi = top + pad;
    const left = small ? (hi > 9999 ? 56 : 46) : hi > 9999 ? 88 : hi > 999 ? 78 : 64, right = small ? 6 : 214, X = (v) => left + v / 360 * (W - left - right), Y = (v) => H - 10 - (v - lo) / (hi - lo) * (H - 24), s = step(hi - lo, 6, [10, 20, 25, 50, 100, 200, 500, 1000, 2000, 5000, 10000]);
    const bands = []; for (const l of [...L].sort((a, b) => a.height_km - b.height_km)) { const b = bands[bands.length - 1]; if (b && Y(b.to) - Y(l.height_km) < 44 && b.state === l.state) { b.to = l.height_km; b.n += l.satellites; b.k++; } else bands.push({ from: l.height_km, to: l.height_km, n: l.satellites, k: 1, state: l.state }); }
    x.fillStyle = "#080c15"; x.fillRect(left, 0, W - left - right, H); const wide = W - left - right + (small ? 0 : 12);
    for (const b of bands) { b.y = (Y(b.from) + Y(b.to)) / 2; b.h = Math.max(22, Y(b.from) - Y(b.to) + 18); x.fillStyle = "rgba(127,169,234,.2)"; x.fillRect(left, b.y - b.h / 2, wide, b.h); x.fillStyle = "rgba(169,198,245,.65)"; x.fillRect(left, b.y - b.h / 2, wide, 1); x.fillRect(left, b.y + b.h / 2, wide, 1); }
    x.textAlign = "right"; x.fillStyle = TEXT; for (let v = Math.ceil(lo / s) * s; v < hi; v += s) if (Y(v) > 12 && Y(v) < H - 4) x.fillText(num(v) + (small ? "" : " km"), left - 8, Y(v) + 5); x.textAlign = "left";
    const n = h.length, size = n > 4000 ? 1.3 : n > 400 ? 2 : n > 60 ? 3 : 4.5, chosen = status.pressed ? new Set(inLayer(config.layers[layer])) : null;
    S().satcat_id.map((_, i) => i).sort((a, b) => (S().state[b] === "in_layer") - (S().state[a] === "in_layer")).forEach((i) => { const km = S().height_km[i], st = S().state[i], on = chosen && chosen.has(i); if (km < lo || km > hi) return; x.globalAlpha = on || st === "climbing" ? 0.95 : st !== "in_layer" ? 0.42 : chosen ? 0.3 : 0.7; x.fillStyle = on ? "#fff" : st === "climbing" ? GOLD : st !== "in_layer" ? "#8894a8" : PALE; x.beginPath(); x.arc(X(S().node_deg[i]), Y(km), size, 0, 7); x.fill(); });
    x.globalAlpha = 1; let last = 1e9;
    for (const b of bands) { const a = b.from === b.to ? `${num(b.from)} km` : `${num(b.from)} to ${num(b.to)} km`, t = `${num(b.n)} ${b.state === "lowered" ? "lowered" : b.state === "waiting" ? "waiting to climb" : b.k > 1 ? `in ${b.k} layers` : "satellites"}`;
      if (small) { const both = `${a}, ${t}`, w = x.measureText(both).width; let y = b.y - b.h / 2 - 6; if (y < 16) y = b.y + b.h / 2 + 17; if (last - y < 20) continue; last = y; x.fillStyle = "rgba(5,7,13,.8)"; x.fillRect(W - right - w - 10, y - 15, w + 8, 20); x.fillStyle = BRIGHT; x.fillText(both, W - right - w - 6, y); }
      else { const y = clamp(18, Math.min(b.y, last - 42), H - 20); last = y; x.font = `600 15px ${font}`; x.fillStyle = BRIGHT; x.fillText(a, W - right + 22, y - 3); x.font = `14px ${font}`; x.fillStyle = TEXT; x.fillText(t, W - right + 22, y + 16); } }
  }
  // Planned heights: one tilt at a time, seen from over the equator, so the picture's edge is a true cut through the heights.
  // Heights are stretched config.planned.stretch times. A satellite belongs to the nearest tilt, as planned_tilts() counts it
  const plan = config.planned; let tiltShown = plan ? plan.tilts.reduce((a, g, i, l) => (g.flying > l[a].flying ? i : a), 0) : 0;
  function plannedGlobe() {
    const canvas = one("#fp-planned-globe"), W0 = canvas && canvas.clientWidth;
    if (!plan || !W0 || !sky) return;
    const small = W0 < 620, tall = small ? 380 : 600, side = small ? 150 : 230, g0 = plan.tilts[tiltShown], K = plan.stretch, up = (km) => 1 + km * K / RE;
    const far = up(Math.max(...plan.tilts.flatMap((g) => [...g.heights_km, ...g.gathered.map((c) => c.height_km)])));
    const away = (g, v) => Math.min(...g.tilts.map((t) => Math.abs(t - v)));
    const mine = S().satcat_id.filter((_, i) => { const v = S().inclination_deg[i], d = away(g0, v); return d < plan.within_deg && plan.tilts.every((g, k) => (k < tiltShown ? away(g, v) > d : away(g, v) >= d)); });
    const spots = rowsOf(mine).map((r) => { const v = at(r), m = Math.hypot(...v), k = (1 + (m - 1) * K) / m; return v.map((c) => c * k); }), size = mine.length > 2000 ? 1 : mine.length > 400 ? 1.3 : mine.length > 60 ? 1.7 : 2.6;
    const radius = (W, H) => Math.min((H / 2 - 10) / far, (W - side) / (2 * far) * (small ? 1.5 : 1)), turn = Math.max(...g0.tilts) * RAD, limit = turn > Math.PI / 2 ? Math.PI - turn : turn;
    const ghosts = (g, front) => { if (!mine.length) for (let k = 0; k < 14; k++) g.track(k * Math.PI / 7, turn, up(g0.heights_km[0]), front, GOLD, 1.2, front ? 0.6 : 0.16); };
    const g = earth(canvas, tall / W0, sky.gmst + 10 * RAD, 0, radius, (g) => { ghosts(g, false); g.x.fillStyle = "#2f5470"; for (const v of spots) { const q = g.P(v); if (q[2] <= 0) g.dot(q, size); } }, null, (W, H) => (small ? W - side - radius(W, H) * far : (W - side) / 2));
    const { x, W, H, R: rad, cx, cy } = g; ghosts(g, true); x.fillStyle = CYAN; for (const v of spots) { const q = g.P(v); if (q[2] > 0) g.dot(q, size); }
    const arc = (km, colour, width, dash) => { x.strokeStyle = colour; x.lineWidth = width; x.setLineDash(dash); for (const m of [0, Math.PI]) { x.beginPath(); x.arc(cx, cy, rad * up(km), m - limit, m + limit); x.stroke(); } x.setLineDash([]); };
    for (const c of g0.gathered) arc(c.height_km, CYAN, 2.5, []); for (const h of g0.heights_km) arc(h, GOLD, 1.8, [6, 4]);
    const near = (a, b) => Math.abs(a - b) <= plan.near_km, word = plan.design ? "planned" : "approved";
    const lines = [...g0.gathered.map((c) => ({ km: c.height_km, colour: CYAN, a: `${num(c.satellites)} flying`, b: `${small ? "" : "at "}${num(c.height_km)} km${g0.heights_km.some((h) => near(h, c.height_km)) ? `, ${small ? "" : "as "}${word}` : ""}` })),
      ...g0.heights_km.filter((h) => !g0.gathered.some((c) => near(h, c.height_km))).map((h) => ({ km: h, colour: GOLD, a: `${num(h)} km`, b: plan.design || mine.length ? word : `${word}, none yet` }))].sort((a, b) => b.km - a.km);
    const gap = Math.min(small ? 46 : 54, (H - 30) / lines.length), left = W - side + (small ? 10 : 26), labels = []; x.textAlign = "left";
    lines.forEach((l, i) => { const r = rad * up(l.km), y = cy + (i - (lines.length - 1) / 2) * gap, reach = Math.sin(limit * 0.96) * r, ya = clamp(cy - reach, y, cy + reach), xa = cx + Math.sqrt(Math.max(0, r * r - (ya - cy) ** 2));
      x.strokeStyle = l.colour; x.globalAlpha = 0.75; x.lineWidth = 1; x.beginPath(); x.moveTo(xa, ya); x.lineTo(left - 14, y); x.lineTo(left - 6, y); x.stroke(); x.globalAlpha = 1; x.fillStyle = l.colour; g.dot([xa, ya], 3.5);
      x.fillStyle = BRIGHT; x.font = `600 ${small ? 15 : 17}px ${font}`; x.fillText(l.a, left, y - 1); let w = x.measureText(l.a).width; x.fillStyle = SOFT; x.font = `${small ? 14 : 15}px ${font}`; x.fillText(l.b, left, y + (small ? 16 : 18)); w = Math.max(w, x.measureText(l.b).width); labels.push([l.a, left, y - 16, w, gap < 38 ? gap : 38]); });
    canvas.setAttribute("aria-label", `Satellites at a tilt of ${g0.name}: ${lines.map((l) => `${l.a} ${l.b}`).join("; ")}`);
    status.planned = { labels, W, H, satellites: mine.length, expected: g0.flying };
  }
  function planes() {   // one tilt, turned round the Earth: three pictures of this fleet's own planes
    const canvases = [1, 2, 3].map((i) => one(`#fp-plane-${i}`)), l = config.layers[config.first_layer];
    if (!canvases[0] || !canvases[0].clientWidth || !l || !l.full || !sky) return;
    const k = [...l.full].sort((a, b) => a[0] - b[0]), gaps = k.map((v, i) => (k[(i + 1) % k.length][0] - v[0] + 360) % 360), usual = middle(gaps); let pick = 0;
    gaps.forEach((v, i) => { if (Math.abs(v - usual) - k[i][1] * 0.001 < Math.abs(gaps[pick] - usual) - k[pick][1] * 0.001) pick = i; });
    const a = k[pick], next = k[(pick + 1) % k.length], gap = gaps[pick], tilt = l.inclination_deg * RAD, far = 1 + l.height_km / RE, lon0 = a[0] * RAD + (Math.min(gap, 80) / 2 + 18) * RAD, of = inLayer(l), many = of.length > 400;
    const on = (v) => rowsOf(of.filter((i) => apart(S().node_deg[i], v[0]) <= l.width_deg).map((i) => S().satcat_id[i]));
    canvases.forEach((canvas, i) => {
      const n = i + 1, set = n === 1 ? [a] : n === 2 ? [a, next] : k, colour = (v) => (v === a ? GOLD : v === next && n === 2 ? PALE : BLUE), width = (v) => (v === a || n === 2 ? 2.6 : 1.5);
      const g = earth(canvas, 0.86, lon0, (config.medium ? 30 : 22) * RAD, (W, H) => Math.min(W, H) * 0.47 / (far * 1.03), (g) => { for (const v of set) g.track(v[0] * RAD, tilt, far, false, colour(v), width(v), 0.4); }), { x, P } = g;
      for (const v of set) g.track(v[0] * RAD, tilt, far, true, colour(v), width(v), n === 3 && v !== a ? 0.8 : 1); g.circle((o) => fromLatLon(0, o), "rgba(244,247,251,.6)", [], 1.1);
      x.fillStyle = "#fff"; for (const v of set) for (const r of on(v)) { const q = P(at(r)); if (!g.seen(q)) continue; x.globalAlpha = q[2] > 0 ? 1 : 0.4; g.dot(q, many ? (n === 3 ? 0.9 : 2) : 3.4); } x.globalAlpha = 1;
      if (n === 2) { const arc = (u) => P([far * Math.cos(u), far * Math.sin(u), 0]); x.strokeStyle = "#fff"; x.lineWidth = 3; x.beginPath(); for (let j = 0; j <= 20; j++) { const q = arc((a[0] + gap * j / 20) * RAD); if (j) x.lineTo(q[0], q[1]); else x.moveTo(q[0], q[1]); } x.stroke();
        const q = arc((a[0] + gap / 2) * RAD), text = `${Math.round(gap)}°`; x.font = `600 15px ${font}`; const w = x.measureText(text).width; x.fillStyle = "rgba(5,7,13,.8)"; x.fillRect(q[0] - w / 2 - 5, q[1] + 7, w + 10, 23); x.fillStyle = "#fff"; x.fillText(text, q[0] - w / 2, q[1] + 24); }
    });
    const words2 = one("#fp-planes > div:nth-child(2) p"); if (words2) words2.textContent = `The next plane has the same tilt and crosses the equator ${Math.round(gap)}° further round.`;
    status.drawn.planes = k.length;
  }
  function hanging() {
    const canvas = one("#fp-hang");
    if (!canvas || !canvas.clientWidth || !sky) return;
    const [x, W, H] = paper(canvas, phone() ? 0.62 : 0.5), X = (lon) => (lon + 180) / 360 * W, Y = (lat) => (75 - lat) / 150 * H; x.fillStyle = "#0a101c"; x.fillRect(0, 0, W, H); flatLand(x, X, Y, "#1f2b3e");
    for (const r of mineRows()) { const p = under(r); x.strokeStyle = "rgba(127,169,234,.35)"; x.beginPath(); x.moveTo(X(p.lon), Y(0)); x.lineTo(X(p.lon), Y(p.lat)); x.stroke(); x.fillStyle = PALE; x.beginPath(); x.arc(X(p.lon), Y(p.lat), 5, 0, 7); x.fill(); }
    x.strokeStyle = "rgba(154,168,189,.35)"; x.beginPath(); x.moveTo(0, Y(0)); x.lineTo(W, Y(0)); x.stroke(); x.fillStyle = TEXT; x.fillText("Equator", 8, Y(0) - 6);
  }
  function heightHistory() {
    const box = one("#fp-height-history"), W = box && box.clientWidth, h = R.height_history;
    if (!W) return;
    const small = phone(), H = small ? 210 : 250, L = 60, Rt = 12, lows = h.map((d) => d.lowest_tenth_km), highs = h.map((d) => d.highest_tenth_km), pad = Math.max((Math.max(...highs) - Math.min(...lows)) * 0.12, 8), lo = Math.min(...lows) - pad, hi = Math.max(...highs) + pad, t0 = ms(h[0].date), t1 = ms(h[h.length - 1].date), X = (t) => L + (t - t0) / (t1 - t0) * (W - L - Rt), Y = (v) => H - 26 - (v - lo) / (hi - lo) * (H - 38);
    let o = scale(lo, hi, Y, step(hi - lo, 5, [5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000]), L, W - Rt) + yearMarks(+h[0].date.slice(0, 4) + 1, new Date(t1 - 20 * DAY).getUTCFullYear(), X, H - 6, small ? 5 : 10);
    const at_ = (d, k) => [X(ms(d.date)), Y(d[k])], draw = (part, gap) => { o += `<path d="${through(part.map((d) => at_(d, "highest_tenth_km")))}L${through([...part].reverse().map((d) => at_(d, "lowest_tenth_km"))).slice(1)}Z" fill="${BLUE}" opacity="${gap ? 0.09 : 0.22}"/><path d="${through(part.map((d) => at_(d, "middle_km")))}" fill="none" stroke="${BLUE}" stroke-width="2.3"${gap ? ' stroke-dasharray="4 5"' : ""}/>`; };
    let run = [h[0]]; for (const d of h.slice(1)) { const before = run[run.length - 1]; if (ms(d.date) - ms(before.date) > 400 * DAY) { draw(run); draw([before, d], true); run = [d]; } else run.push(d); } draw(run);
    box.innerHTML = svg(W, H, "Height of the fleet by year", `${o}<circle cx="${X(t1)}" cy="${Y(h[h.length - 1].middle_km)}" r="4" fill="#fff"/>`) + fine("Kilometres up.");
  }
  let movedShown = 12, movedSort = "down", movedFind = "";
  function moved() {
    const body = one("#fp-moved tbody");
    if (!body) return;
    const q = movedFind.trim().toUpperCase(), order = { down: (a, b) => a.change_km - b.change_km, up: (a, b) => b.change_km - a.change_km, low: (a, b) => a.height_km - b.height_km, new: (a, b) => b.launch_year - a.launch_year || b.satcat_id - a.satcat_id }[movedSort];
    const rows = R.moved.filter((m) => !q || (m.object_name || "").toUpperCase().includes(q) || String(m.satcat_id).includes(q)).sort((a, b) => order(a, b) || a.satcat_id - b.satcat_id), km = (v) => (v === null ? "—" : `${num(v)} km`);
    body.innerHTML = rows.slice(0, movedShown).map((m) => `<tr><td><a href="/satellite/${m.satcat_id}">${esc(m.object_name || m.satcat_id)}</a>${m.working ? "" : " <small>not working</small>"}</td><td class="fp-r fp-wide">${km(m.height_km_1_january)}</td><td class="fp-r fp-wide">${km(m.height_km_month_ago)}</td><td class="fp-r">${km(m.height_km)}</td><td class="fp-r ${m.change_km < 0 ? "fp-warn" : "fp-up"}">${signed(m.change_km)} km</td><td class="fp-r fp-wide">${m.launch_year || ""}</td></tr>`).join("") || '<tr><td colspan="6">No match in this list.</td></tr>';
    const more = one("#fp-moved-more"); more.hidden = rows.length <= movedShown; more.textContent = `Show ${num(Math.min(50, rows.length - movedShown))} more of ${num(rows.length)}`;
  }

  // ---- coverage ----
  let mapOf = "count";
  function coverageMap() {
    const canvas = one("#fp-map");
    if (!canvas || !canvas.clientWidth || (config.high && !sky)) return;
    const small = phone(), [x, W, H] = paper(canvas, small ? 0.66 : 0.52), X = (lon) => (lon + 180) / 360 * W, Y = (lat) => (85 - lat) / 160 * H, fix = mapOf === "fix" && R.position_spread, by = R.mean_in_view_by_latitude, bar = R.elevation_deg; let value;
    if (fix) value = (lat, lon) => { const p = R.position_spread[clamp(0, Math.round((80 - lat) / 10), 16)][((Math.round((lon + 180) / 15) % 24) + 24) % 24]; return p === null || p > 20 ? 0 : 6 / Math.max(p, 1); };
    else if (config.high) { const up_ = mineRows().map((r) => { const p = under(r); return [...fromLatLon(p.lat, p.lon * RAD), p.far]; }), least = Math.sin(bar * RAD); value = (lat, lon) => { const g = fromLatLon(lat, lon * RAD); let k = 0; for (const s of up_) { const d = s[0] * g[0] + s[1] * g[1] + s[2] * g[2]; if ((s[3] * d - 1) / Math.sqrt(1 + s[3] * s[3] - 2 * s[3] * d) > least) k++; } return k; }; }
    else value = (lat) => { const i = clamp(0, (lat + 90) / 10, 17.999), a = Math.floor(i); return by[a] + (by[a + 1] - by[a]) * (i - a); };
    const cell = config.high || fix ? 4 : 2, seen = [], cities = Object.fromEntries(R.coverage_cities.map((c) => [c.city, c.mean_in_view])); for (let py = 0; py < H; py += cell) for (let px = 0; px < W; px += config.high || fix ? cell : W) seen.push([px, py, value(85 - (py + cell / 2) / H * 160, (px + cell / 2) / W * 360 - 180)]);
    const most = Math.max(...seen.map((s) => s[2]), 1e-6); x.fillStyle = "#070b14"; x.fillRect(0, 0, W, H);
    for (const [px, py, v] of seen) if (v > 0) { x.fillStyle = `rgba(96,150,235,${(0.08 + 0.82 * Math.pow(v / most, 0.8)).toFixed(3)})`; x.fillRect(px, py, config.high || fix ? cell : W, cell); }
    x.globalAlpha = 0.42; flatLand(x, X, Y, "#02040a"); x.globalAlpha = 1;
    const shown = Object.entries(PLACES).filter(([n]) => (small ? ["London", "Singapore", "Sydney"] : ["London", "New York", "Nairobi", "Singapore", "Sydney", "Tromsø"]).includes(n));
    for (const [name, [lat, lon]] of shown) { const v = config.high ? value(lat, lon) : cities[name], text = fix ? name : `${name} ${v < 10 ? trim(v) : num(v)}`, w = x.measureText(text).width, px = X(lon), left = px + 12 + w > W ? px - 12 - w : px + 8; x.fillStyle = "#fff"; x.beginPath(); x.arc(px, Y(lat), 3, 0, 7); x.fill(); x.fillStyle = "rgba(5,7,13,.72)"; x.fillRect(left - 4, Y(lat) - 11, w + 8, 21); x.fillStyle = BRIGHT; x.fillText(text, left, Y(lat) + 5); }
    one("#fp-map-words").textContent = fix ? "Brighter means the satellites are better spread across the sky, which gives a sharper position. Dark means four aren’t usually in view." : `${config.high ? "" : `Average number at least ${bar}° above the horizon, over 24 hours. `}Our own calculation from today’s orbits${config.in_view_words === "in reach" ? ". It shows where the satellites are, not where the service is sold." : "."}`;
    status.drawn.map = most;
  }
  function finished() {
    const box = one("#fp-finished"), W = box && box.clientWidth;
    if (!W) return;
    const small = phone(), H = small ? 230 : 270, L = 46, Rt = 12, now = R.coverage_history[R.coverage_history.length - 1].mean_in_view, full = R.finished_network.mean_in_view, most = Math.max(...now, ...full) * 1.08, X = (i) => L + i / 30 * (W - L - Rt), Y = (v) => H - 28 - v / most * (H - 40), line = (a) => through(a.map((v, i) => [X(i), Y(v)]));
    let o = scale(0, most, Y, step(most, 5), L, W - Rt); for (const [i, t] of [[0, small ? "S Pole" : "South Pole"], [10, "30° S"], [15, "Equator"], [20, "30° N"], [23.6, small ? "" : "London"], [30, small ? "N Pole" : "North Pole"]]) o += words(X(i), H - 7, t, i === 0 ? "start" : i === 30 ? "end" : "middle");
    box.innerHTML = svg(W, H, "Average number in view by latitude, today and when finished", `${o}<path d="${line(now)}V${Y(0)}H${X(0)}Z" fill="${BLUE}" opacity=".24"/><path d="${line(now)}" fill="none" stroke="${BLUE}" stroke-width="2.4"/><path d="${line(full)}" fill="none" stroke="${GOLD}" stroke-width="2" stroke-dasharray="6 5"/>`);
  }
  function filledIn() {
    const box = one("#fp-filled"), W = box && box.clientWidth, C = R.coverage_history;
    if (!W) return;
    const small = phone(), london = (a) => a[23] + (a[24] - a[23]) * 0.6;
    if (box.dataset.always === "1") {
      const H = small ? 230 : 270, L = 34, Rt = small ? 12 : 118, t0 = ms(C[0].date), t1 = ms(C[C.length - 1].date), most = Math.max(...C.flatMap((c) => c.mean_in_view)) * 1.12, X = (t) => L + (t - t0) / (t1 - t0) * (W - L - Rt), Y = (v) => H - 26 - v / most * (H - 36);
      const lines = [[28, "Arctic", "#62c7a5"], [23.6, "London", BLUE], [15, "Equator", GOLD]].map(([i, text, c]) => { const a = Math.floor(i), points = C.map((r) => r.mean_in_view[a] + (r.mean_in_view[Math.min(30, a + 1)] - r.mean_in_view[a]) * (i - a)); return { text, c, points, end: points[points.length - 1] }; }).sort((a, b) => b.end - a.end);
      let o = scale(0, most, Y, step(most, 5), L, W - Rt) + yearMarks(+C[0].date.slice(0, 4) + 1, new Date(t1 - 20 * DAY).getUTCFullYear(), X, H - 6, small ? 5 : 11), low = -99;
      for (const s of lines) { o += `<path d="${through(s.points.map((v, i) => [X(ms(C[i].date)), Y(v)]))}" fill="none" stroke="${s.c}" stroke-width="2.4"/>`; const y = Math.max(Y(s.end) + 5, low + 18); low = y; if (!small) o += words(W - Rt + 10, y, `${s.text}, ${num(s.end)}`, "start", `fill:${s.c}`); }
      box.innerHTML = svg(W, H, "Average number in view through the years", o) + (small ? `<ul class="fp-key">${lines.map((s) => `<li><i style="background:${s.c}"></i>${s.text}, ${num(s.end)}</li>`).join("")}</ul>` : "") + fine(`Average number in view at once, from ${monthOf(C[0].date)} to today.`);
      return;
    }
    const mean = C.map((c) => c.in_view_percent_of_day.reduce((a, v) => a + v, 0) / 31); let sum = 0; const run = mean.map((v, i) => (sum += i ? Math.abs(v - mean[i - 1]) : 0)), pick = new Set([0, C.length - 1]);   // the dates between which it changed most
    for (const part of [0.3, 0.6, 0.88]) { let j = run.findIndex((v) => v >= (sum || 1) * part); if (j < 0) continue; while (pick.has(j) && j < C.length - 1) j++; pick.add(j); }
    box.className = "fp-js fp-maps"; const order = [...pick].sort((a, b) => a - b);
    box.innerHTML = order.map((j) => { const v = london(C[j].in_view_percent_of_day), when = j === C.length - 1 ? "Today" : monthOf(C[j].date); return `<div><canvas data-j="${j}" role="img" aria-label="Coverage, ${when}"></canvas><b>${when}</b><span class="fp-fine">${pl(C[j].satellites, "satellite")}. London: ${v >= 99.5 ? "all day" : v < 0.5 ? "never" : v < 1 ? "under 1% of the day" : `${Math.round(v)}% of the day`}</span></div>`; }).join("");
    all("canvas", box).forEach((canvas) => { const [x, w, h] = paper(canvas, 0.5), a = C[+canvas.dataset.j].in_view_percent_of_day, X = (lon) => (lon + 180) / 360 * w, Y = (lat) => (90 - lat) / 180 * h; x.fillStyle = "#04060b"; x.fillRect(0, 0, w, h);
      for (let y = 0; y < h; y++) { const i = clamp(0, (90 - y / h * 180 + 90) / 6, 29.999), k = Math.floor(i), v = a[k] + (a[k + 1] - a[k]) * (i - k); if (v > 0.4) { x.fillStyle = `rgba(96,150,235,${(0.1 + 0.85 * Math.pow(v / 100, 0.8)).toFixed(3)})`; x.fillRect(0, y, w, 1); } }
      x.globalAlpha = 0.42; flatLand(x, X, Y, "#02040a"); x.globalAlpha = 1; x.fillStyle = "#fff"; x.beginPath(); x.arc(X(-0.1), Y(51.5), 3, 0, 7); x.fill(); });
  }

  // ---- launches: watch the fleet build ----
  let L = [], chosen = 0, playing = 0;
  const rocket = (q) => config.rockets[q.rocket] || q.rocket, site = (q) => config.sites[q.site] || q.site, yearOf = (q) => +q.launch_date.slice(0, 4), wrong = (q) => q.outcome !== "reached_orbit", cause = (q) => (q.failure_cause ? ` ${esc(q.failure_cause)}` : "");
  function stop() { clearInterval(playing); playing = 0; const b = one('#fp-build [data-go="play"]'); if (b) b.textContent = "Play from the start"; const c = one("#fp-build-card"); if (c) c.setAttribute("aria-live", "polite"); }
  function build() {
    const box = one("#fp-build");
    if (!box || !box.clientWidth) return;
    const q = L[chosen], before = L[chosen - 1], many = L.length > 100, year = yearOf(q), gap = before && q.launch_date.length > 7 && before.launch_date.length > 7 ? Math.round((ms(q.launch_date) - ms(before.launch_date)) / DAY) : null;
    if (many) { const years = one("#fp-build-years"); if (!years.firstChild) years.innerHTML = [...new Set(L.map(yearOf))].map((y) => `<button type="button" data-year="${y}"><b>${y}</b><span>${L.filter((l) => yearOf(l) === y).length}</span></button>`).join("");
      all("button", years).forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.year === year))); const on = one("[aria-pressed=true]", years); if (on) years.scrollLeft = on.offsetLeft - years.offsetLeft - years.clientWidth / 2 + 30; }
    one('[data-go="-1"]', box).disabled = chosen === 0; one('[data-go="1"]', box).disabled = chosen === L.length - 1;
    let sum = 0; for (let i = 0; i <= chosen; i++) if (L[i].outcome !== "failed") sum += L[i].carried;
    const after = gap === null ? "" : gap === 0 ? ", the same day as the one before" : `, ${gap === 1 ? "a day" : gap < 60 ? `${gap} days` : gap < 730 ? `${Math.round(gap / 30.4)} months` : `${(gap / 365.25).toFixed(1)} years`} after the one before`, failed = q.outcome === "failed";
    one("#fp-build-card").innerHTML = `<p class="fp-fine">Launch ${num(chosen + 1)} of ${num(L.length)}</p><h4>${day(q.launch_date)}</h4><p>${q.rocket ? `${esc(rocket(q))}${q.site ? ` from ${esc(site(q))}` : ""}` : "Rocket not recorded yet"}${after}.</p><dl><div><dt>Carried</dt><dd>${num(q.carried)}</dd></div><div><dt>Still working</dt><dd>${failed ? "none" : num(q.working)}</dd></div><div><dt>Launched by then</dt><dd>${num(sum)}</dd></div></dl><p class="fp-went">${wrong(q) ? `<b>${failed ? (q.carried === 1 ? "It was lost." : "All were lost.") : "It reached the wrong orbit."}</b>${cause(q)}` : q.in_orbit && !q.satcat_ids_in_orbit.length ? "Their orbits aren’t public yet, so they aren’t on the globe." : ""}</p>`;
    stems(many ? L.map((l, i) => [l, i]).filter(([l]) => yearOf(l) === year) : L.map((l, i) => [l, i]), many ? year : null); fill();
    const line = one("#fp-build-line"); line.setAttribute("aria-valuenow", chosen + 1); line.setAttribute("aria-valuetext", `${day(q.launch_date)}, ${pl(q.carried, "satellite")}${wrong(q) ? ", went wrong" : ""}`);
    status.launch = { i: chosen, date: q.launch_date, of: L.length };
  }
  function stems(shown, year) {   // the launches in date order, taller for more satellites; one year at a time for a long history
    const box = one("#fp-build-line"), W = box.clientWidth, small = phone(), H = small ? 130 : 150, t0 = Date.UTC(year || yearOf(L[0]), 0, 1), t1 = year ? Date.UTC(year + 1, 0, 1) : ms(R.as_of) + 20 * DAY, X = (l) => 14 + (ms(l.launch_date) - t0) / (t1 - t0) * (W - 28), most = Math.max(...L.map((l) => l.carried), 1), Y = (v) => H - 30 - Math.sqrt(v / most) * (H - 54), r = clamp(1.6, (W - 28) / shown.length * 0.42, 6);
    let o = across(0, W, H - 29.5, "#2a3548");
    if (year) for (let m = 0; m < 12; m++) { const x = 14 + (Date.UTC(year, m, 1) - t0) / (t1 - t0) * (W - 28); o += up(x, H - 29, H - 23, "#51607a") + (small && m % 2 ? "" : words(x + 3, H - 9, MONTHS[m])); }
    else { const s = step((t1 - t0) / YEAR, small ? 6 : 14, [1, 2, 5, 10]), last = +R.as_of.slice(0, 4); for (let y = Math.ceil(yearOf(L[0]) / s) * s; y <= last; y += s) { const x = 14 + (Date.UTC(y, 0, 1) - t0) / (t1 - t0) * (W - 28); if (x > 0 && x < W - 42) o += up(x, H - 29, H - 23, "#51607a") + words(x + 3, H - 9, y); } }
    for (const [l, i] of shown) { if (i === chosen) continue; const x = X(l), y = Y(l.carried), c = wrong(l) ? RED : BLUE; o += `${up(x, H - 30, y, c, `stroke-width="${r < 3 ? 1.2 : 1.8}" opacity=".55"`)}<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/>`; }
    const q = L[chosen]; o += `${up(X(q), H - 30, Y(q.carried), GOLD, 'stroke-width="3"')}<circle cx="${X(q)}" cy="${Y(q.carried)}" r="${Math.max(6, r + 2)}" fill="${GOLD}" stroke="${DARK}" stroke-width="2"/>`;
    box.innerHTML = svg(W, H, "Launches in date order; taller carried more satellites", o); box.nearest = (px) => shown.reduce((a, [l, i]) => { const d = Math.abs(X(l) - px); return d < a[0] ? [d, i] : a; }, [1e9, chosen])[1];
  }
  function fill() {
    const canvas = one("#fp-build-globe");
    if (!canvas.clientWidth || !sky) return;
    L.forEach((l) => { l.rows = l.rows || rowsOf(l.satcat_ids_in_orbit); });
    const fresh = L[chosen].rows, old = L.slice(0, chosen).flatMap((l) => l.rows), h = [...S().height_km].sort((a, b) => a - b), far = 1 + h[Math.floor((h.length - 1) * 0.98)] / RE + 0.04, n = h.length, size = n > 4000 ? 1.5 : n > 400 ? 2.2 : n > 60 ? 2.8 : 4; let lon0 = sky.gmst + 10 * RAD;
    if (fresh.length) { let sx = 0, sy = 0; for (const r of fresh) { const p = at(r), d = Math.hypot(...p); sx += p[0] / d; sy += p[1] / d; } if (Math.hypot(sx, sy) > 0.15 * fresh.length) lon0 = Math.atan2(sy, sx); }
    const dots = (g, rows, s, front, colour) => { g.x.fillStyle = colour; for (const r of rows) { const q = g.P(at(r)); if ((q[2] > 0) === front) g.x.fillRect(q[0] - s / 2, q[1] - s / 2, s, s); } };
    const g = earth(canvas, phone() ? 0.95 : 0.8, lon0, 20 * RAD, (W, H) => Math.min(W, H) * 0.47 / far, (g) => { dots(g, old, size, false, "#2f5872"); dots(g, fresh, size + 2, false, "#8d7746"); });
    dots(g, old, size, true, CYAN); dots(g, fresh, size + 2.5, true, "#ffd98a"); status.drawn.build = [old.length, fresh.length];
  }
  function go(where) {
    if (where === "play") { if (playing) { stop(); build(); return; } chosen = 0; const by = Math.max(1, Math.ceil(L.length / 110)); one("#fp-build-card").setAttribute("aria-live", "off"); one('#fp-build [data-go="play"]').textContent = "Stop";
      playing = setInterval(() => { if (chosen >= L.length - 1 || !one("#fp-build").clientWidth) stop(); else { chosen = Math.min(L.length - 1, chosen + by); build(); } }, L.length < 25 ? 500 : 130); build(); return; }
    stop();
    if (where === "bad") { for (let j = 1; j <= L.length; j++) if (wrong(L[(chosen + j) % L.length])) { chosen = (chosen + j) % L.length; break; } } else chosen = clamp(0, where, L.length - 1);
    build();
  }
  let listOf = "all", listShown = 8;
  function launchList() {
    const body = one("#fp-launches tbody"), more = one("#fp-launches-more");
    if (!body) return;
    const rows = R.launches.filter((q) => (listOf === "all" ? true : listOf === "bad" ? wrong(q) : !wrong(q) && !q.in_orbit));
    body.innerHTML = rows.slice(0, listShown).map((q) => { const failed = q.outcome === "failed"; return `<tr><td class="fp-day-cell"><b>${day(q.launch_date)}</b></td><td>${q.rocket ? esc(rocket(q)) : "Not recorded yet"}${q.failure_cause ? `<small>${esc(q.failure_cause)}</small>` : ""}</td><td class="fp-wide">${q.site ? esc(site(q)) : "Not recorded yet"}</td><td class="fp-r">${num(q.carried)}</td><td class="fp-r fp-wide">${failed ? "" : num(q.in_orbit)}</td><td class="fp-r">${failed ? '<span class="fp-bad-text">failed</span>' : wrong(q) ? `<span class="fp-bad-text">wrong orbit</span>, ${num(q.working)}` : q.in_orbit ? num(q.working) : "none left"}</td></tr>`; }).join("");
    more.hidden = rows.length <= listShown; more.textContent = `Show ${num(Math.min(50, rows.length - listShown))} more of ${num(rows.length)}`;
  }

  // ---- risks: a cross and its row are the same pass, whichever is pressed ----
  let kind = null, passShown = 6, pass = null, over = null, crosses = [];
  const passes = () => (R.close_passes || []).map((p, i) => [p, i]).filter(([p]) => !kind || p.other_kind === kind);
  const metres = (km) => `${num(km * 1000)} m`, error = (e) => (e === null ? "not measured" : e < 1 ? `±${num(e * 1000)} m` : `±${e.toFixed(1)} km`), named = (p) => `${p.own_name || p.own_satcat_id} and ${p.other_name || "an unnamed object"}`;
  function closePasses() {
    const canvas = one("#fp-close");
    if (!canvas || !canvas.clientWidth) return;
    const P = R.close_passes, small = phone(), [x, W, H] = paper(canvas, small ? 0.95 : 0.4), v = P.map((p) => p.height_km), pad = Math.max(20, (Math.max(...v) - Math.min(...v)) * 0.08), lo = Math.min(...v) - pad, hi = Math.max(...v) + pad, left = small ? 46 : 66, X = (lat) => left + (lat + 90) / 180 * (W - left - 14), Y = (km) => H - (small ? 74 : 104) - (km - lo) / (hi - lo) * (H - (small ? 92 : 124));
    edge(x, W, H, H - (small ? 46 : 62)); heightLines(x, W, lo, hi, left, Y, small ? "" : " km");
    for (const [lat, text] of small ? [[-90, "S Pole"], [0, "Equator"], [90, "N Pole"]] : [[-90, "South Pole"], [-33.9, "Sydney"], [0, "Equator"], [51.5, "London"], [90, "North Pole"]]) { x.textAlign = lat === -90 ? "left" : lat === 90 ? "right" : "center"; x.fillStyle = "#e6edf7"; x.fillText(text, X(lat), H - 10); } x.textAlign = "left";
    const size = P.length > 200 ? 3.6 : P.length > 40 ? 5 : 7; crosses = []; const mark = (px, py, s, colour, width) => { x.strokeStyle = colour; x.lineWidth = width; x.beginPath(); x.moveTo(px - s, py - s); x.lineTo(px + s, py + s); x.moveTo(px - s, py + s); x.lineTo(px + s, py - s); x.stroke(); };
    P.forEach((p, i) => { const on = !kind || p.other_kind === kind, px = X(p.latitude_deg), py = Y(p.height_km); x.globalAlpha = on ? (pass === null ? 0.95 : 0.55) : 0.1; mark(px, py, size, KINDS[p.other_kind], size > 4 ? 2 : 1.5); if (on) crosses.push([px, py, i]); }); x.globalAlpha = 1;
    const lit = over === null ? pass : over;
    for (const i of new Set([pass, over])) if (i !== null) { const c = crosses.find((q) => q[2] === i); if (!c) continue; mark(c[0], c[1], size + 5, DARK, 7); mark(c[0], c[1], size + 5, i === pass ? "#fff" : KINDS[P[i].other_kind], 3); }
    const c = lit !== null && crosses.find((q) => q[2] === lit);
    if (c) { const p = P[lit], a = named(p), b = `${metres(p.miss_km)} apart, ${num(p.height_km)} km up`; x.font = `600 14px ${font}`; let text = a; while (x.measureText(text).width > W - 40 && text.length > 8) text = `${text.slice(0, -2).replace(/…$/, "")}…`; const w = Math.max(x.measureText(text).width, (x.font = `14px ${font}`, x.measureText(b).width)) + 16, l = clamp(4, c[0] - w / 2, W - w - 4), t = c[1] - size - 62 > 2 ? c[1] - size - 62 : c[1] + size + 14;
      x.fillStyle = "rgba(5,7,13,.92)"; x.fillRect(l, t, w, 46); x.font = `600 14px ${font}`; x.fillStyle = BRIGHT; x.fillText(text, l + 8, t + 18); x.font = `14px ${font}`; x.fillStyle = SOFT; x.fillText(b, l + 8, t + 37); }
    status.crosses = crosses;
  }
  function passRows() {
    const body = one("#fp-close-rows tbody"), more = one("#fp-close-more");
    if (!body) return;
    const list = passes();
    body.innerHTML = list.slice(0, passShown).map(([p, i]) => { const on = i === pass; return `<tr data-pass="${i}"${on ? ' class="is-on"' : ""}><td><button type="button" class="fp-row" aria-expanded="${on}">${esc(p.own_name || p.own_satcat_id)}</button></td><td><i class="fp-dot fp-k-${p.other_kind}"></i>${esc(p.other_name || "Unnamed")}</td><td class="fp-r">${metres(p.miss_km)}</td><td class="fp-r">${error(p.typical_error_km)}</td><td class="fp-r fp-wide">${p.relative_speed_km_s} km/s</td><td class="fp-r fp-wide">${day(p.closest_utc.slice(0, 10)).slice(0, -5)}, ${p.closest_utc.slice(11, 16)}</td></tr>${on ? passDetails(p) : ""}`; }).join("");
    more.hidden = list.length <= passShown; more.textContent = `Show ${num(Math.min(20, list.length - passShown))} more of ${num(list.length)}`;
  }
  function passDetails(p) {
    const e = p.typical_error_km, sure = e === null ? "We can’t say how sure this is: the error hasn’t been measured." : e >= p.miss_km ? `The orbits can be off by ${error(e).slice(1)}, more than the gap itself, so the real distance could be anywhere from almost nothing to about ${p.miss_km + e < 1 ? metres(p.miss_km + e) : `${(p.miss_km + e).toFixed(1)} km`}.` : `The orbits can be off by ${error(e).slice(1)}, so the real gap was probably ${metres(p.miss_km - e)} to ${p.miss_km + e < 1 ? metres(p.miss_km + e) : `${(p.miss_km + e).toFixed(1)} km`}.`;
    const lat = Math.abs(Math.round(p.latitude_deg)), where = lat ? `${lat}° ${p.latitude_deg > 0 ? "north" : "south"} of the equator` : "over the equator", when = Date.parse(`${p.closest_utc}Z`);
    return `<tr class="fp-details"><td colspan="6"><p>They ${when > Date.now() ? "are due to pass" : "passed"} <b>${metres(p.miss_km)}</b> apart at <b>${p.closest_utc.slice(11, 16)} UTC</b> on ${day(p.closest_utc.slice(0, 10))}, ${num(p.height_km)} km up and ${where}. They ${when > Date.now() ? "will be closing" : "were closing"} at <b>${p.relative_speed_km_s} km a second</b>. ${sure}</p><p class="fp-links"><a href="/satellite/${p.own_satcat_id}">See ${esc(p.own_name || p.own_satcat_id)}</a>${p.other_satcat_id ? ` <a href="/satellite/${p.other_satcat_id}">See ${esc(p.other_name || p.other_satcat_id)}</a>` : ""}</p></td></tr>`;
  }
  function choosePass(i, from) {   // from: "picture" (then the row comes into view) or "row"
    pass = i === pass && from === "row" ? null : i; over = null;
    if (pass !== null) { const where = passes().findIndex(([, j]) => j === pass); if (where >= passShown) passShown = where + 1; }
    passRows(); closePasses(); status.pass = pass;
    const tr = pass !== null && one(`#fp-close-rows tr[data-pass="${pass}"]`);
    if (tr && from === "picture") { tr.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); one("button", tr).focus({ preventScroll: true }); }
    else if (tr) one("button", tr).focus({ preventScroll: true }); else if (from === "row") { const b = one(`#fp-close-rows tr[data-pass="${i}"] button`); if (b) b.focus({ preventScroll: true }); }
  }
  const nearestCross = (e, within) => { const b = one("#fp-close").getBoundingClientRect(), px = e.clientX - b.left, py = e.clientY - b.top; let best = null, d = within; for (const [cx, cy, i] of crosses) { const k = Math.hypot(cx - px, cy - py); if (k < d) { d = k; best = i; } } return best; };
  function falling() {
    const canvas = one("#fp-falling");
    if (!canvas || !canvas.clientWidth) return;
    const small = phone(), due = new Set(R.falling_soon.map((f) => f.satcat_id)), Q = R.lowest.filter((l) => l.height_km < 350 || (l.height_km < 450 && (l.change_km_month || 0) < -10)).slice(0, small ? 14 : 30);
    if (!Q.length) return;
    const [x, W, H] = paper(canvas, small ? 0.95 : 0.36), was = (l) => Math.min(600, l.height_km - (l.change_km_month || 0)), hi = Math.max(...Q.map((l) => Math.max(was(l), l.height_km))) + 25, lo = Math.min(100, Q[0].height_km - 20), left = small ? 46 : 66, Y = (v) => H - (small ? 52 : 70) - (v - lo) / (hi - lo) * (H - (small ? 66 : 86));
    edge(x, W, H, H - (small ? 30 : 40)); heightLines(x, W, lo, hi, left, Y, small ? "" : " km");
    Q.forEach((l, i) => { const px = left + 18 + (i + 0.5) * (W - left - 30) / Q.length, a = Y(was(l)), b = Y(l.height_km), soon = due.has(l.satcat_id), c = soon ? "226,183,101" : "127,169,234", g = x.createLinearGradient(0, a, 0, b + 0.01); g.addColorStop(0, `rgba(${c},.05)`); g.addColorStop(1, `rgba(${c},.95)`); x.strokeStyle = g; x.lineWidth = soon ? 4 : 3; x.beginPath(); x.moveTo(px, a); x.lineTo(px, b); x.stroke(); x.fillStyle = soon ? GOLD : "#cfe0fb"; x.beginPath(); x.arc(px, b, soon ? 5.5 : 4, 0, 7); x.fill(); });
    if (Q.some((l) => due.has(l.satcat_id))) { x.fillStyle = "#fff"; x.fillText("Gold: forecast to fall soon", left + 8, H - 9); }
  }

  // ---- compare ----
  function compare() {
    const canvases = all("#fp-globes canvas");
    if (!canvases.length || !canvases[0].clientWidth || !members || !sky) return;
    const by = new Map(members.map((m) => [m.slug, m]));
    const list = canvases.map((c) => { const m = by.get(c.dataset.fleet); m.rows = m.rows || rowsOf(m.satcat_ids); const d = m.rows.map((r) => Math.hypot(...at(r))).sort((a, b) => a - b); return { c, m, far: d.length ? d[Math.floor((d.length - 1) * 0.97)] : 1 }; }), far = Math.max(...list.map((l) => l.far));
    for (const { c, m } of list) { const me = m.slug === config.slug, n = m.rows.length, size = n > 4000 ? 0.8 : n > 400 ? 1.2 : n > 60 ? 1.7 : 2.6; const g = earth(c, 1, sky.gmst + 10 * RAD, 24 * RAD, (W) => W * 0.47 / far, (g) => { g.x.fillStyle = me ? "#8d7746" : "#46597c"; for (const r of m.rows) { const q = g.P(at(r)); if (q[2] <= 0) g.dot(q, size); } }); g.x.fillStyle = me ? GOLD : "#cfe0fb"; for (const r of m.rows) { const q = g.P(at(r)); if (q[2] > 0) g.dot(q, size); } }
    status.drawn.compare = list.length;
  }

  // ---- the globe at the top ----
  // High satellites pass so near the camera that those in front fall outside the picture: face the side that shows most.
  function facing(far) {
    if (far < 3) return 10;
    const c = Math.cos(sky.gmst), s = Math.sin(sky.gmst), tilt = 22 * RAD, P = rowsOf(S().satcat_id).map((r) => { const [x, y, z] = at(r); return [x * c + y * s, y * c - x * s, z]; });
    let best = 10, most = -1;
    for (let k = 0; k < 36; k++) {
      const lon = 10 + (k % 2 ? 1 : -1) * Math.ceil(k / 2) * 10, a = lon * RAD;   // nearest to Europe and Africa first
      const seen = P.filter(([x, y, z]) => { const h = x * Math.cos(a) + y * Math.sin(a), d = h * Math.cos(tilt) + z * Math.sin(tilt), f = 9 / (9 - d), u = f * (y * Math.cos(a) - x * Math.sin(a)), v = f * (z * Math.cos(tilt) - h * Math.sin(tilt)), q = Math.hypot(u, v); return d < 8.8 && q < far && (d > 0 || q > 1.1); }).length;
      if (seen > most) { most = seen; best = lon; }
    }
    return best;
  }
  function topGlobe() {
    const box = one("#fp-globe");
    if (hero || !box || !config.globe || !box.clientWidth) return;
    const [canvas, layer2] = all("canvas", box), h = [...S().height_km].sort((a, b) => a - b), far = 1 + h[Math.floor((h.length - 1) * 0.97)] / RE, n = h.length;
    if (far >= 3 && !sky) return;   // which side it faces depends on where these satellites are now (facing); the rest show the Earth at once
    hero = new StoryGlobe(canvas, layer2, { earth: config.globe.earth, ice: config.globe.ice, lights: config.globe.lights, sky: config.globe.sky, starsAfter: satellitesIn, font, frame: (W, H) => ({ x: W / 2, y: H / 2, r: Math.min(W, H) * (far > 2 ? 0.44 : 0.45) / far, grow: 0.5, small: 0.8 }) });
    hero.show({ mode: 2, flag: "fleet", size: n > 4000 ? 1.7 : n > 400 ? 2.6 : n > 60 ? 3.6 : 5.5, hot: CYAN, view: { lat: 22, lon: facing(far), zoom: 1 }, spin: false });
    hero.cam = { ...hero.cam, ...hero.to }; hero.spin = false; hero.pictures.catch(off);
    window.sattrackFleet.globe = hero;
  }
  function flags(m) { const mine = new Set(S().satcat_id); return { ...m.flags, fleet: Uint8Array.from(m.ids, (id) => (mine.has(id) ? 1 : 0)) }; }
  function off(e) { status.error = String((e && e.message) || e); root.classList.add("is-off"); const p = one("#fp-message"); p.hidden = false; p.textContent = "The live pictures could not load, so some are missing. Every figure is still here."; }

  // ---- what each section draws ----
  const DRAW = { grow: [growth, sameAge], above: [everywhere], orbits: [layerGlobe, heightsNow, planes, hanging, plannedGlobe, heightHistory], coverage: [coverageMap, finished, filledIn], launches: [build], risks: [closePasses, falling], compare: [compare], story: [], sats: [], use: [] };
  const open = () => { const pane = all(".fp-pane").find((p) => !p.hidden); return pane ? pane.id.replace("pane-fleet-", "") : null; };
  function draw() { if (!R || !land) return; for (const f of DRAW[open()] || []) try { f(); } catch (e) { status.error = `${f.name}: ${e && e.stack}`; console.error(e); } }

  // ---- presses ----
  const on = (s, type, f) => { const e = one(s); if (e) e.addEventListener(type, f); };
  const pressIn = (s, pick, f) => on(s, "click", (e) => { const b = e.target.closest(pick); if (b && !b.disabled) f(b); });
  const press = (s, b) => all(`${s} button`).forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  function wire() {
    root.addEventListener("click", (e) => { const b = e.target.closest("[data-more]"); if (!b) return; const held = all(".fp-x", document.getElementById(b.dataset.more)), by = +b.dataset.by || held.length; held.slice(0, by).forEach((r) => r.classList.remove("fp-x")); if (held.length <= by) b.remove(); });
    pressIn("#fp-span", "button", (b) => { span = b.dataset.v; press("#fp-span", b); growth(); });
    pressIn("#fp-events", "[data-event]", (b) => { event = event === +b.dataset.event ? -1 : +b.dataset.event; all("#fp-events [data-event]").forEach((x) => x.setAttribute("aria-pressed", String(+x.dataset.event === event)));
      if (event >= 0 && span === "near" && ms(config.events[event].date) < ms(R.as_of) - 2 * YEAR) { span = "all"; press("#fp-span", one('#fp-span [data-v="all"]')); }   // before this view starts
      growth(); });
    // another fleet, in the section being read; coming back with the browser's Back button shows this fleet's name again
    { const s = one("#fp-fleet"), own = s && s.querySelector("option[selected]").value; if (s) { s.addEventListener("change", () => { location.href = s.value + location.hash; }); addEventListener("pageshow", () => { s.value = own; }); } }
    on("#fp-place", "change", (e) => { const name = e.target.selectedOptions[0].textContent, p = PLACES[name]; if (p) { place = { name, lat: p[0], lon: p[1], zone: p[2] }; everywhere(); } });
    on("#fp-here", "click", () => { const fail = () => { one("#fp-sky-words").textContent = "Your browser didn’t share a location. Choose a place from the list instead."; }; if (!navigator.geolocation) { fail(); return; } navigator.geolocation.getCurrentPosition((p) => { place = { name: "", lat: p.coords.latitude, lon: p.coords.longitude, zone: undefined }; everywhere(); }, fail); });
    on("#fp-ahead", "input", (e) => { ahead = +e.target.value; aboveYou(); });
    pressIn("#fp-layers", "[data-layer]", (b) => { layer = +b.dataset.layer; status.pressed = true; layerGlobe(); heightsNow(); });
    pressIn("#fp-tilts", "[data-tilt]", (b) => { tiltShown = +b.dataset.tilt; press("#fp-tilts", b); plannedGlobe(); });
    on("#fp-moved-sort", "change", (e) => { movedSort = e.target.value; movedShown = 12; moved(); }); on("#fp-moved-find", "input", (e) => { movedFind = e.target.value; movedShown = 12; moved(); }); on("#fp-moved-more", "click", () => { movedShown += 50; moved(); });
    pressIn("#fp-map-of", "button", (b) => { mapOf = b.dataset.v; press("#fp-map-of", b); coverageMap(); });
    pressIn("#fp-build", "[data-go]", (b) => go(b.dataset.go === "play" || b.dataset.go === "bad" ? b.dataset.go : chosen + +b.dataset.go)); pressIn("#fp-build-years", "[data-year]", (b) => go(L.findIndex((q) => yearOf(q) === +b.dataset.year)));
    on("#fp-build", "keydown", (e) => { const to = { ArrowLeft: chosen - 1, ArrowRight: chosen + 1, Home: 0, End: L.length - 1 }[e.key]; if (to === undefined) return; e.preventDefault(); go(to); });
    let drag = false; const line = one("#fp-build-line"); if (line) { const pick = (e) => { const i = line.nearest(e.clientX - line.getBoundingClientRect().left); if (i !== chosen) go(i); }; line.addEventListener("pointerdown", (e) => { drag = true; pick(e); }); line.addEventListener("pointermove", (e) => { if (drag && e.buttons) pick(e); }); for (const t of ["pointerup", "pointercancel", "pointerleave"]) line.addEventListener(t, () => { drag = false; }); }
    pressIn("#fp-launch-filter", "button", (b) => { listOf = b.dataset.v; listShown = 8; press("#fp-launch-filter", b); launchList(); }); on("#fp-launches-more", "click", () => { listShown += 50; launchList(); });
    pressIn("#fp-kinds", "[data-kind]", (b) => { kind = kind === b.dataset.kind ? null : b.dataset.kind; passShown = 6; pass = over = null; status.pass = null; all("#fp-kinds button").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.kind === kind))); passRows(); closePasses(); });
    on("#fp-close-more", "click", () => { passShown += 20; passRows(); }); on("#fp-close-rows", "click", (e) => { if (e.target.closest("a")) return; const tr = e.target.closest("tr[data-pass]"); if (tr) choosePass(+tr.dataset.pass, "row"); });
    const c = one("#fp-close"); if (c) {
      c.addEventListener("click", (e) => { const i = nearestCross(e, e.pointerType === "mouse" ? 32 : 48); if (i !== null) choosePass(i, "picture"); });
      c.addEventListener("pointermove", (e) => { if (e.pointerType !== "mouse") return; const i = nearestCross(e, 32); c.style.cursor = i === null ? "" : "pointer"; if (i !== over) { over = i; closePasses(); } }); c.addEventListener("pointerleave", () => { if (over !== null) { over = null; closePasses(); } });
      c.addEventListener("keydown", (e) => { const by = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[e.key]; if (by) { e.preventDefault(); const order = [...crosses].sort((a, b) => a[0] - b[0] || a[1] - b[1]).map((q) => q[2]), now = order.indexOf(over === null ? pass : over); over = order[now < 0 ? 0 : (now + by + order.length) % order.length]; closePasses(); const p = R.close_passes[over]; c.setAttribute("aria-label", `${named(p)}, ${metres(p.miss_km)} apart. Enter opens it.`); } else if (e.key === "Enter" && over !== null) { e.preventDefault(); choosePass(over, "picture"); } });
      c.addEventListener("blur", () => { if (over !== null) { over = null; closePasses(); } });
    }
    document.addEventListener("fleet-pane", () => { stop(); draw(); });
    let wide = root.clientWidth; new ResizeObserver(() => { if (root.clientWidth !== wide) { wide = root.clientWidth; draw(); } }).observe(root);
  }

  // ---- start ----
  const json = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(`${u}: HTTP ${r.status}`); return r.json(); });
  // The worker starts with the page and works while the fleet's record loads and the sections are drawn; whichever comes
  // second draws the satellites (29 Dec 2026: it used to start last, about a second later)
  function startWorker() {
    if (!config.globe) return;
    worker = new Worker(config.globe.worker, { type: "module" });
    worker.onmessage = ({ data: m }) => {
      if (m.type === "error") { off(m.error); return; }
      if (m.type !== "ready" && m.type !== "states") return;
      sky = { ...(sky || {}), when: m.when, states: m.states, gmst: m.gmst };
      if (m.type === "ready") { row = new Map(Array.from(m.ids, (id, i) => [id, i])); first = m; satellites(); } else if (hero) hero.set(m);
    };
    worker.onerror = (e) => off(e.message || "worker");
    const full = (u) => new URL(u, location.href).href; worker.postMessage({ type: "init", satellite: full(config.globe.satellite), data: full(config.globe.data), when: Date.now() });
    setInterval(() => { if (!document.hidden && status.ready) worker.postMessage({ type: "compute", when: Date.now() }); }, REFRESH_MS);
    setInterval(() => { if (document.hidden || !status.ready || open() !== "above") return; const b = one("#fp-sky").getBoundingClientRect(); if (b.bottom > 0 && b.top < innerHeight) aboveYou(); }, 1000);
  }
  const showHero = () => { try { topGlobe(); } catch (e) { off(e); } };
  function satellites() {
    if (!first || !R) return;
    showHero(); if (hero) hero.set({ ...first, flags: flags(first) });
    first = null; status.ready = true; placed(); draw();
  }
  startWorker();
  Promise.all([json(config.profile), json(config.land)]).then(([r, l]) => {
    R = r; land = l; L = [...R.launches].reverse(); chosen = L.length - 1; while (chosen > 0 && L[chosen].in_orbit && !L[chosen].satcat_ids_in_orbit.length) chosen--; chosen = Math.max(0, chosen); root.classList.add("is-live"); wire(); moved(); launchList(); passRows(); if (config.globe) showHero(); else off("no globe here"); satellites(); if (!status.ready) draw();
    if (config.members) json(config.members).then((m) => { members = m; draw(); }).catch(off);
    if (document.fonts) document.fonts.ready.then(draw);
  }).catch(off);
  return status;
}

const page = document.querySelector(".fp");
if (page && page.dataset.config) mount(page, JSON.parse(page.dataset.config));
else if (page) {   // an operator with no public orbits: nothing to draw, but its sections and the way to another fleet work
  page.classList.add("is-live"); window.sattrackFleet = { ready: true, error: null };
  const s = page.querySelector("#fp-fleet"), own = s && s.value;
  if (s) { s.addEventListener("change", () => { location.href = s.value + location.hash; }); addEventListener("pageshow", () => { s.value = own; }); }
}
