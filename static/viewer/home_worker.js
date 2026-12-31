// The front page globe's worker (D-129; first D-103's). It propagates the objects of the page's own dataset
// (/data/home_globe.json, app/core/home_globe_data.py: every payload, rocket body and piece of debris,
// one array per field), with satellite.js's SGP4 as the tracker's worker does (static/viewer/worker.js, D-029), so each
// satellite is placed exactly where the tracker places it. The tracker's worker parses the whole objects dataset
// (32.9 MB of JSON); this one parses ~1.7 MB.
//
// in:  {type: "init", satellite, data, later?: true, when}
//        later: the page is fetching the dataset itself (assets/14_home.js starts it as the page loads) and sends its
//        bytes in a "body" message; meanwhile the worker loads satellite.js. Without it the worker fetches `data`.
//      {type: "body", body: ArrayBuffer}   (transferred)
//      {type: "compute", when}
//      {type: "track", id, key, from, to, steps, turning}           one satellite's way from one moment to another
// out: {type: "up"}                                                 the worker has started
//      {type: "ready", count, ids, failed, flags, years, when, states, gmst}
//      {type: "states", when, states: Float32Array, gmst}           eight numbers a satellite (states() below)
//      {type: "track", id, key, points: Float32Array}               three numbers a step, Earth-fixed (track() below)
//      {type: "error", error}

let sat = null, satrecs = null, rows = null, gotBody = null;
const bodyArrives = new Promise((resolve) => { gotBody = resolve; });

// The dataset's field names are the warehouse's (D-009, D-010); satellite.js takes the CCSDS OMM keywords, the same
// names upper-cased. SGP4 doesn't use the mean motion's derivatives (the dataset leaves them out).
function satrecFor(c, i) {
  try {
    const s = sat.json2satrec({
      NORAD_CAT_ID: c.satcat_id[i], EPOCH: c.epoch[i], MEAN_MOTION: c.mean_motion[i], ECCENTRICITY: c.eccentricity[i],
      INCLINATION: c.inclination[i], RA_OF_ASC_NODE: c.ra_of_asc_node[i], ARG_OF_PERICENTER: c.arg_of_pericenter[i],
      MEAN_ANOMALY: c.mean_anomaly[i], BSTAR: c.bstar[i], MEAN_MOTION_DOT: 0, MEAN_MOTION_DDOT: 0,
    });
    return s && !s.error ? s : null;
  } catch (e) { return null; }
}

// Each satellite's place on its orbit at `ms`, as two vectors in Earth radii, inertial (TEME): p, where it is, and q, at
// right angles to p in the plane of the orbit, the way it is going, as long as p; w, how fast the angle grows
// (radians a second), and k, how fast its distance grows (a share a second: orbits are not quite circles). The page places it at (p cos(wt) + q sin(wt))(1 + kt) for the seconds since, and draws its path from the
// same two vectors, so a dot is always on its line. Exact at `ms` (SGP4); refreshed every 20 seconds (home_stories.js).
const RE = 6378.137;
function states(ms) {
  const date = new Date(ms), n = satrecs.length, out = new Float32Array(8 * n).fill(NaN);
  for (let i = 0; i < n; i++) {
    if (!satrecs[i]) continue;
    let pv = null;
    try { pv = sat.propagate(satrecs[i], date); } catch (e) { continue; }
    const p = pv && pv.position, v = pv && pv.velocity;
    if (!p || !v || !Number.isFinite(p.x + p.y + p.z + v.x + v.y + v.z)) continue;
    const r2 = p.x * p.x + p.y * p.y + p.z * p.z, r = Math.sqrt(r2), k = (p.x * v.x + p.y * v.y + p.z * v.z) / r2;
    const x = v.x - k * p.x, y = v.y - k * p.y, z = v.z - k * p.z, across = Math.hypot(x, y, z), s = r / across / RE;
    out.set([p.x / RE, p.y / RE, p.z / RE, x * s, y * s, z * s, across / r, k], 8 * i);
  }
  return out;
}

// One satellite's places from `from` to `to`, Earth-fixed, in Earth radii: over the ground as the Earth turns under it
// (turning), or its path in space as it lies round the Earth at `from`. For orbits too stretched for the page's own two vectors.
function track({ id, key, from, to, steps, turning }) {
  const rec = satrecs[rows.indexOf(id)], out = new Float32Array(3 * (steps + 1)).fill(NaN), g0 = sat.gstime(new Date(from));
  for (let i = 0; rec && i <= steps; i++) {
    const at = new Date(from + (to - from) * i / steps), pv = sat.propagate(rec, at), p = pv && pv.position;
    if (!p) continue;
    const g = turning ? sat.gstime(at) : g0, c = Math.cos(g), s = Math.sin(g);
    out.set([(p.x * c + p.y * s) / RE, (p.y * c - p.x * s) / RE, p.z / RE], 3 * i);
  }
  self.postMessage({ type: "track", id, key, points: out }, [out.buffer]);
}

async function init({ satellite, data, later, when }) {
  // Only the modules SGP4 needs (no WebAssembly, so no 'wasm-unsafe-eval' in the CSP)
  const fetchIt = () => fetch(data).then((r) => {
    if (!r.ok) throw new Error(`${data}: HTTP ${r.status}`);
    return r.arrayBuffer();
  });
  const [io, prop, bytes] = await Promise.all([
    import(`${satellite}dist/io.js`), import(`${satellite}dist/propagation.js`),
    later ? bodyArrives.then((b) => b || fetchIt()) : fetchIt(),   // the page's fetch failed (null): fetch it here
  ]);
  sat = { json2satrec: io.json2satrec, propagate: prop.propagate, gstime: prop.gstime };
  const doc = JSON.parse(new TextDecoder().decode(bytes));
  if (doc.dataset !== "home_globe" || !doc.columns) throw new Error("not the home globe dataset");
  const c = doc.columns, n = doc.count;
  const ids = new Int32Array(n);
  satrecs = new Array(n);
  let failed = 0;
  for (let i = 0; i < n; i++) {
    ids[i] = Number(c.satcat_id[i]);
    satrecs[i] = satrecFor(c, i);
    if (!satrecs[i]) failed++;
  }
  rows = Array.from(ids);   // ids itself goes to the page
  const at = states(when), pick = (name) => Uint8Array.from(c[name] || new Array(n).fill(0));
  const flags = Object.fromEntries(Object.keys(c).filter((k) => k.startsWith("flag_")).map((k) => [k.slice(5), pick(k)]));
  const years = Uint16Array.from(c.launch_year, (y) => y || 0);
  self.postMessage({ type: "ready", count: n, ids, failed, flags, years, when, states: at, gmst: sat.gstime(new Date(when)) },
                   [ids.buffer, at.buffer]);
}

self.postMessage({ type: "up" });   // the module and its imports are in

self.onmessage = async ({ data: msg }) => {
  try {
    if (msg.type === "body") { gotBody(msg.body); return; }
    if (msg.type === "init") { await init(msg); return; }
    if (msg.type === "track") { if (satrecs) track(msg); return; }
    if (msg.type === "compute") {
      if (!satrecs) throw new Error("compute before init");
      const at = states(msg.when);
      self.postMessage({ type: "states", when: msg.when, states: at, gmst: sat.gstime(new Date(msg.when)) }, [at.buffer]);
      return;
    }
  } catch (e) {
    self.postMessage({ type: "error", error: String((e && e.stack) || e) });
  }
};
