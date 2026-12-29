// SatTrack viewer: propagation Web Worker (roadmap 3.2, 3.3a; decisions D-015, D-029; docs/cesium-architecture.md).
//
// Loads /data/objects.json itself (D-009: the browser builds its records on load, in a worker), builds one
// satellite.js record per object from the OMM fields, and answers compute requests with Earth-fixed positions in km.
// The engine sits behind compute(dates) -> positions so the WASM BulkPropagator (roadmap 3.11) can replace the
// JavaScript propagate() without touching the main thread. Failed objects are NaN, never (0, 0, 0).
//
// Filtering (roadmap 3.3a): the worker keeps each object's filterable fields (D-033) and turns the page's filter spec
// into a mask with static/viewer/filter_spec.js (the browser's implementation, held to the shared conformance cases,
// D-034). Only masked-in objects are propagated. A new spec never reloads the data or recreates the worker.
//
// Messages in:  {type: "init", data, satellite, filterSpec, rules, spec, first: {dates}}
//                 data URL, satellite.js base URL and filter_spec.js URL (same origin), the spec rules, the page's
//                 starting spec (null: nothing shown), the first samples to compute
//               {type: "filter", id, spec}                        a new spec: returns the mask and the counts
//               {type: "compute", id, dates: [ms...], all}         all: true propagates every object (parity test)
//               {type: "pin", id, index}       the selected object (roadmap 3.4): always propagated, even when the
//                                              filters hide it (a shared link or a search pick); null unpins
//               {type: "state", id, index, ms} the selected object's live state: latitude, longitude, height, speed
//               {type: "track", id, index, ms, kind}  "orbit": one period of inertial positions centred on ms, drawn
//                                              in the Earth-fixed frame of ms (a closed ellipse); "ground": the
//                                              sub-satellite points from half a period before ms to one after
//               {type: "detail", id, satcatId} the object's object_detail record (D-054): the file is fetched once,
//                                              on the first request, and kept; null when it has no record
//               {type: "slow", id, ms}         for the browser tests of the keep-up guard (D-065): every compute pass
//                                              from now on takes ms longer
//               {type: "group", id, field, value}  how many objects (and how many Active) share a constellation or
//                                              primary system
// Messages out: {type: "meta", count, ids, types, active, cats, generatedAt}  as soon as the data is parsed; cats:
//                 the "Colour by" fields (roadmap 3.13) as {field: {codes: Uint16Array, names}}, 65535 = missing
//               {type: "ready", failed, engine, built, mask, counts, first: {dates, positions, ms}}
//                 records of the masked-in types built (built: how many, for the start-up check, D-042)
//               {type: "records", failed}                         every record built (all failures)
//               {type: "filtered", id, mask, counts}              (mask transferred)
//               {type: "positions", id, dates, positions: [Float64Array...], ms}  (buffers transferred)
//               {type: "info", id, record}                        one record's fields (hover label, panel)
//               {type: "state", id, lat, lon, heightKm, speedKms}   degrees, km, km/s (null when it fails)
//               {type: "track", id, positions: Float64Array}      km, Earth-fixed (orbit) or degrees lon/lat (ground)
//               {type: "detail", id, record, available}           available: false when the file can't be had
//               {type: "group", id, total, active}
//               {type: "names", id, names}                        display names for {type: "names", indices}
//               {type: "error", id, error}

const TYPES = ["PAYLOAD", "ROCKET BODY", "DEBRIS", "UNKNOWN"];
const FIELDS = ["satcat_id", "object_name", "object_id", "object_type", "operational_status", "orbit_class", "flag_highly_elliptical", "owner_country",
                "operator_group_name",   // "Colour by" operator (D-073); missing in files before schema 4: null
                // today's operator group, the Operator filter's field (D-120 as built); files before schema 6 lack it
                "current_operator_group_name",
                "launch_vehicle_brand", "mission_category_labels", "launch_year",
                // the selection panel's headline (roadmap 3.4)
                "epoch", "orbital_period", "inclination", "eccentricity", "satellite_constellation_name",
                "primary_satellite_system_name", "flag_space_station",
                // the constellation and system filters (roadmap 3.14)
                "satellite_system_names"];
const TRACK_POINTS = 180;
// "Colour by" (roadmap 3.13): the fields the main thread colours points by, besides type and status
const CAT_FIELDS = ["orbit_class", "owner_country", "current_operator_group_name", "satellite_constellation_name",
                    "primary_satellite_system_name"];
const MISSING = 0xffff;

// One field as a code per object and the list of names the codes index (first seen first); missing is MISSING.
function encode(field) {
  const names = [], index = new Map(), codes = new Uint16Array(rows.length);
  rows.forEach((r, i) => {
    const v = r[field];
    if (v === null || v === undefined || v === "") { codes[i] = MISSING; return; }
    let k = index.get(v);
    if (k === undefined) { k = names.length; names.push(String(v)); index.set(v, k); }
    codes[i] = k;
  });
  return { codes, names };
}
let engine = null, spec = null, rows = null, types = null, mask = null, pinned = null, sat = null, satrecs = null;
let detailUrl = null, details = null, slowMs = 0;

// The record's field names are the warehouse's (D-009, D-010); satellite.js takes the CCSDS OMM keywords, which are
// the same names upper-cased.
const toOmm = (r) => ({
  OBJECT_NAME: r.object_name, OBJECT_ID: r.object_id, NORAD_CAT_ID: r.satcat_id, EPOCH: r.epoch,
  MEAN_MOTION: r.mean_motion, ECCENTRICITY: r.eccentricity, INCLINATION: r.inclination,
  RA_OF_ASC_NODE: r.ra_of_asc_node, ARG_OF_PERICENTER: r.arg_of_pericenter, MEAN_ANOMALY: r.mean_anomaly,
  EPHEMERIS_TYPE: r.ephemeris_type, CLASSIFICATION_TYPE: r.classification_type, ELEMENT_SET_NO: r.element_set_no,
  REV_AT_EPOCH: r.rev_at_epoch, BSTAR: r.bstar, MEAN_MOTION_DOT: r.mean_motion_dot,
  MEAN_MOTION_DDOT: r.mean_motion_ddot,
});

// The mask for a spec (1 = shown) and the matched count per type. A null spec, or one the rules reject, shows
// nothing; a rejected spec is also reported, since the server validated it first (D-031) and it should never happen.
function buildMask(next) {
  const m = new Uint8Array(rows.length), counts = Object.fromEntries(TYPES.map((t) => [t, 0]));
  if (next) {
    const test = spec.compile(next, spec.rules);
    for (let i = 0; i < rows.length; i++) {
      if (types[i] !== 3 && test(rows[i])) { m[i] = 1; counts[TYPES[types[i]]]++; }   // UNKNOWN never shown (D-011)
    }
  }
  return { mask: m, counts };
}

// The JavaScript engine (D-029): satellite.js propagate() per object, rotated to Earth-fixed with GMST. Objects
// outside the current mask are skipped (NaN), unless `all` is asked for.
function jsEngine(sat, satrecs) {
  return {
    name: "js",
    compute(dates, all) {
      return dates.map((ms) => {
        const date = new Date(ms), gmst = sat.gstime(date), out = new Float64Array(3 * satrecs.length).fill(NaN);
        for (let i = 0; i < satrecs.length; i++) {
          const s = satrecs[i];
          if (!s || (!all && !mask[i] && i !== pinned)) continue;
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
    },
  };
}

async function init({ data, detail, satellite, filterSpec, rules, spec: startSpec, first }) {
  detailUrl = detail || null;
  // Only the modules the JavaScript engine needs (no WebAssembly, so no 'wasm-unsafe-eval' in the CSP).
  const [io, prop, tf, fs, response] = await Promise.all([
    import(`${satellite}dist/io.js`), import(`${satellite}dist/propagation.js`), import(`${satellite}dist/transforms.js`),
    import(filterSpec), fetch(data),
  ]);
  sat = { json2satrec: io.json2satrec, propagate: prop.propagate, gstime: prop.gstime, eciToEcf: tf.eciToEcf,
          eciToGeodetic: tf.eciToGeodetic };
  spec = { compile: fs.compile, rules };
  if (!response.ok) throw new Error(`${data}: HTTP ${response.status}`);
  const dataset = await response.json();
  const records = Array.isArray(dataset.records) ? dataset.records : [];
  const ids = new Int32Array(records.length), active = new Uint8Array(records.length);
  satrecs = new Array(records.length);
  types = new Uint8Array(records.length);
  rows = new Array(records.length);
  records.forEach((r, i) => {
    ids[i] = Number(r.satcat_id);
    const code = TYPES.indexOf(r.object_type);
    types[i] = code < 0 ? TYPES.indexOf("UNKNOWN") : code;
    active[i] = r.operational_status === "Active" ? 1 : 0;
    const row = {};
    for (const f of FIELDS) row[f] = r[f] === undefined ? null : r[f];
    // before schema 6, today's operator was not published: the operator at launch, as the app counted then
    if (r.current_operator_group_name === undefined) row.current_operator_group_name = row.operator_group_name;
    rows[i] = row;
  });
  const cats = Object.fromEntries(CAT_FIELDS.map((f) => [f, encode(f)]));
  let filtered = { mask: new Uint8Array(records.length), counts: {} };
  let specError = null;
  try { filtered = buildMask(startSpec); } catch (e) { specError = String(e); }
  mask = filtered.mask;
  // The main thread creates its points from this while the records are built.
  self.postMessage({ type: "meta", count: records.length, ids: ids.slice(), types: types.slice(), active, cats,
                     generatedAt: typeof dataset.generated_at === "string" ? dataset.generated_at : null });
  const failed = [];
  let built = 0;
  const build = (keep) => records.forEach((r, i) => {
    if (satrecs[i] !== undefined || !keep(i)) return;
    built++;
    let s = null;
    try {
      s = sat.json2satrec(toOmm(r));
      if (!s || s.error) s = null;
    } catch (e) { s = null; }
    if (!s) failed.push(ids[i]);
    satrecs[i] = s;
  });
  // Records of the types the spec shows first, then the first samples (sent with "ready", saving a round trip), then
  // the other types' records, so hidden debris doesn't delay the first positions (D-042: with the default spec,
  // records built before the first positions == the payload count). Compute requests wait until done.
  const shownTypes = new Set();
  for (let i = 0; i < mask.length; i++) if (mask[i]) shownTypes.add(types[i]);
  build((i) => shownTypes.has(types[i]));
  engine = jsEngine(sat, satrecs);
  const t0 = performance.now();
  const positions = engine.compute(first.dates, false);
  const sentMask = mask.slice();
  self.postMessage({ type: "ready", engine: engine.name, failed: failed.slice(), built, mask: sentMask,
                     counts: filtered.counts, specError,
                     first: { dates: first.dates, positions, ms: performance.now() - t0 } },
                   [...positions.map((p) => p.buffer), sentMask.buffer]);
  build(() => true);
  self.postMessage({ type: "records", failed });
}

// The selected object at one time: position and velocity (km, km/s, inertial), or null when it fails.
function pv(i, ms) {
  const s = satrecs[i];
  if (!s) return null;
  try {
    const r = sat.propagate(s, new Date(ms));
    return r && r.position && r.velocity && Number.isFinite(r.position.x) ? r : null;
  } catch (e) { return null; }
}

function liveState(i, ms) {
  const r = pv(i, ms);
  if (!r) return { lat: null, lon: null, heightKm: null, speedKms: null };
  const g = sat.eciToGeodetic(r.position, sat.gstime(new Date(ms)));
  const v = r.velocity;
  const deg = 180 / Math.PI;
  return { lat: g.latitude * deg, lon: ((g.longitude * deg + 540) % 360) - 180, heightKm: g.height,
           speedKms: Math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z) };
}

function track(i, ms, kind) {
  const periodMs = (rows[i].orbital_period || 0) * 60000;
  if (!(periodMs > 0)) return new Float64Array(0);
  const from = ms - periodMs / 2, span = kind === "ground" ? 1.5 * periodMs : periodMs;
  const out = [], gmstNow = sat.gstime(new Date(ms)), deg = 180 / Math.PI;
  for (let k = 0; k <= TRACK_POINTS; k++) {
    const t = from + (span * k) / TRACK_POINTS, r = pv(i, t);
    if (!r) continue;
    if (kind === "ground") {
      const g = sat.eciToGeodetic(r.position, sat.gstime(new Date(t)));
      out.push(((g.longitude * deg + 540) % 360) - 180, g.latitude * deg);
    } else {
      const p = sat.eciToEcf(r.position, gmstNow);   // the inertial orbit, seen from the Earth at ms
      out.push(p.x, p.y, p.z);
    }
  }
  return Float64Array.from(out);
}

// object_detail (D-054): one fetch, on the first selection, then a lookup by satcat_id. A missing or broken file
// leaves the panel with the objects dataset's fields only; it is retried on the next selection.
async function detailFor(satcatId) {
  if (!details) {
    if (!detailUrl) return { record: null, available: false };
    try {
      const r = await fetch(detailUrl);
      if (!r.ok) return { record: null, available: false };
      const doc = await r.json();
      const map = new Map();
      for (const rec of Array.isArray(doc.records) ? doc.records : []) map.set(Number(rec.satcat_id), rec);
      details = { map };
    } catch (e) { return { record: null, available: false }; }
  }
  return { record: details.map.get(Number(satcatId)) || null, available: true };
}

function group(field, value) {
  let total = 0, act = 0;
  if (value === null || value === undefined || value === "") return { total, active: act };
  for (const r of rows) if (r[field] === value) { total++; if (r.operational_status === "Active") act++; }
  return { total, active: act };
}

self.onmessage = async ({ data: msg }) => {
  try {
    if (msg.type === "init") {
      await init(msg);
      return;
    }
    if (!engine) throw new Error(`${msg.type} before init`);
    if (msg.type === "filter") {
      const next = buildMask(msg.spec);   // throws InvalidSpec for a bad spec: reported, the old mask stays
      mask = next.mask;
      const sent = mask.slice();
      self.postMessage({ type: "filtered", id: msg.id, mask: sent, counts: next.counts }, [sent.buffer]);
      return;
    }
    if (msg.type === "info") {   // one record's details, for a hover label (D-052)
      const r = rows[msg.index];
      if (!r) throw new Error(`no record ${msg.index}`);
      self.postMessage({ type: "info", id: msg.id, record: r });
      return;
    }
    if (msg.type === "pin") {
      pinned = Number.isInteger(msg.index) ? msg.index : null;
      self.postMessage({ type: "pinned", id: msg.id, index: pinned });
      return;
    }
    if (msg.type === "state") {
      self.postMessage({ type: "state", id: msg.id, ...liveState(msg.index, msg.ms) });
      return;
    }
    if (msg.type === "track") {
      const positions = track(msg.index, msg.ms, msg.kind);
      self.postMessage({ type: "track", id: msg.id, positions }, [positions.buffer]);
      return;
    }
    if (msg.type === "detail") {
      self.postMessage({ type: "detail", id: msg.id, ...(await detailFor(msg.satcatId)) });
      return;
    }
    if (msg.type === "group") {
      self.postMessage({ type: "group", id: msg.id, ...group(msg.field, msg.value) });
      return;
    }
    if (msg.type === "names") {   // labels for the objects nearest the camera (D-023)
      const names = (msg.indices || []).map((i) => {
        const r = rows[i];
        if (!r) return "";
        return r.object_name === "TBA - TO BE ASSIGNED" ? `Not yet named${r.object_id ? ` (${r.object_id})` : ""}`
                                                       : (r.object_name || "");
      });
      self.postMessage({ type: "names", id: msg.id, names });
      return;
    }
    if (msg.type === "slow") {
      slowMs = Math.max(0, Number(msg.ms) || 0);
      self.postMessage({ type: "slowed", id: msg.id, ms: slowMs });
      return;
    }
    if (msg.type === "compute") {
      const t0 = performance.now();
      const positions = engine.compute(msg.dates, !!msg.all);
      if (slowMs) { const until = performance.now() + slowMs * msg.dates.length; while (performance.now() < until); }
      self.postMessage({ type: "positions", id: msg.id, dates: msg.dates, positions, ms: performance.now() - t0 },
                       positions.map((p) => p.buffer));
    }
  } catch (e) {
    self.postMessage({ type: "error", id: msg && msg.id, error: String((e && e.stack) || e) });
  }
};
