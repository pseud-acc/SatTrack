// The home globe's worker (front-page refresh, D-103 note, 20 Dec 2026). It propagates the satellites of the home
// globe's own dataset (/data/home_globe.json, app/core/home_globe_data.py: only the satellites the home globe shows,
// one array per field), with satellite.js's SGP4 as the tracker's worker does (static/viewer/worker.js, D-029), so each
// satellite is placed exactly where the tracker places it. The tracker's worker parses the whole objects dataset
// (32.9 MB of JSON); this one parses ~1.7 MB.
//
// in:  {type: "init", satellite, data, later?: true, first: {dates}}
//        later: the page is fetching the dataset itself (assets/14_home.js starts it as the page loads) and sends its
//        bytes in a "body" message; meanwhile the worker loads satellite.js. Without it the worker fetches `data`.
//      {type: "body", body: ArrayBuffer}   (transferred)
//      {type: "compute", id, dates}
// out: {type: "up"}                                                 the worker has started
//      {type: "ready", count, ids: Int32Array, failed, first: {dates, positions: [Float64Array], ms}}
//      {type: "positions", id, dates, positions: [Float64Array]}      km, Earth-fixed; NaN where propagation failed
//      {type: "error", id, error}

let sat = null, satrecs = null, gotBody = null;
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

function compute(dates) {
  return dates.map((ms) => {
    const date = new Date(ms), gmst = sat.gstime(date), out = new Float64Array(3 * satrecs.length).fill(NaN);
    for (let i = 0; i < satrecs.length; i++) {
      const s = satrecs[i];
      if (!s) continue;
      let p = null;
      try {
        const pv = sat.propagate(s, date);
        p = pv && pv.position ? sat.eciToEcf(pv.position, gmst) : null;
      } catch (e) { p = null; }
      if (p && Number.isFinite(p.x) && Number.isFinite(p.y) && Number.isFinite(p.z)) {
        out[3 * i] = p.x; out[3 * i + 1] = p.y; out[3 * i + 2] = p.z;
      }
    }
    return out;
  });
}

async function init({ satellite, data, later, first }) {
  // Only the modules SGP4 needs (no WebAssembly, so no 'wasm-unsafe-eval' in the CSP)
  const fetchIt = () => fetch(data).then((r) => {
    if (!r.ok) throw new Error(`${data}: HTTP ${r.status}`);
    return r.arrayBuffer();
  });
  const [io, prop, tf, bytes] = await Promise.all([
    import(`${satellite}dist/io.js`), import(`${satellite}dist/propagation.js`), import(`${satellite}dist/transforms.js`),
    later ? bodyArrives.then((b) => b || fetchIt()) : fetchIt(),   // the page's fetch failed (null): fetch it here
  ]);
  sat = { json2satrec: io.json2satrec, propagate: prop.propagate, gstime: prop.gstime, eciToEcf: tf.eciToEcf };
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
  const t0 = performance.now();
  const positions = compute(first.dates);
  self.postMessage({ type: "ready", count: n, ids, failed,
                     first: { dates: first.dates, positions, ms: performance.now() - t0 } },
                   [ids.buffer, ...positions.map((p) => p.buffer)]);
}

self.postMessage({ type: "up" });   // the page waits for this before starting Cesium (static/viewer/home_globe.js)

self.onmessage = async ({ data: msg }) => {
  try {
    if (msg.type === "body") { gotBody(msg.body); return; }
    if (msg.type === "init") { await init(msg); return; }
    if (msg.type === "compute") {
      if (!satrecs) throw new Error("compute before init");
      const positions = compute(msg.dates);
      self.postMessage({ type: "positions", id: msg.id, dates: msg.dates, positions }, positions.map((p) => p.buffer));
      return;
    }
  } catch (e) {
    self.postMessage({ type: "error", id: msg && msg.id, error: String((e && e.stack) || e) });
  }
};
