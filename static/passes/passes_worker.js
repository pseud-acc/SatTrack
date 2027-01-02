// SatTrack pass predictor: the Web Worker (roadmap 7.1, D-081). Loads the same objects dataset the tracker's worker
// loads (/data/objects.json), builds a satellite.js record only for the satellites asked about, and works out passes
// with passes_core.js. The visitor's place arrives in a message from the page and goes nowhere else: this file makes
// one request, for the dataset, and it carries nothing about the visitor.
//
// Messages in:  {type: "init", data, satellite, core, filterSpec, rules}   the dataset, satellite.js and passes_core.js
//                 URLs, and the tracker's filter-spec implementation and rules (a pool helper gets data: null)
//               {type: "passes", id, satcatId, lat, lon, fromMs, days, minAngle}   days: null means "tonight"
//               {type: "tonight", id, lat, lon, nowMs, minAngle, days}   the space stations' passes, tonight (days
//                 null) or in the next `days` days; every pass, visible or not
//               {type: "sat", satcatId}                             the object's name and element-set time
//               {type: "track", id, satcatId, lat, lon, fromMs, toMs, stepMs}   one pass's path, for Look now (D-083)
//               {type: "select", id, sel, lat, lon, nowMs, minAngle, countOnly}   which satellites a long search covers (D-085); sel: {which:
//                 "best" | "all" | "chosen" | "filter", ids, spec, stations}: spec is the tracker's filter spec (null:
//                 nothing); stations: the space stations group only
//               {type: "scan", id, chunk, items, lat, lon, fromMs, toMs, minAngle, visibleOnly, best}   passes of a
//                 chunk of the selection; any worker of the pool, with or without the dataset
//               {type: "pass", id, satcatId, lat, lon, rise, set}   one pass described again with its path (a long
//                 list keeps its passes without one)
// Messages out: {type: "ready", count, generatedAt, stations: [{satcat_id, name}], quick, magnitudes}   quick: the
//                 Filter screen's quick picks; magnitudes: whether the dataset has brightness estimates (D-084)
//               {type: "helper-ready"}                            a pool worker started without the dataset
//               {type: "selected", id, chosen, reach, items, window}   chosen: how many satellites the selection
//                 holds; items (reach of them): those whose orbit can bring them above the angle here, with what a scan
//                 needs; window: tonight for the place
//               {type: "scanned", id, chunk, passes, count}
//               {type: "pass", id, pass}
//               {type: "passes", id, sat, passes, always, look, window}   sat: null when the dataset has no such
//                 object; window: tonight for the place (passes_core.js tonight())
//               {type: "tonight", id, window, passes, stations}   passes carry {satcat_id, name, together}
//               {type: "sat", satcatId, sat}                      sat: null when the dataset has no such object
//               {type: "track", id, track, sun}                   track: passes_core.js track(); sun: its bearing and
//                 angle at the start (null track when the object can't be propagated)
//               {type: "error", id, error}

let core = null, eng = null, lib = null, records = null, satrecs = new Map(), specLib = null, specRules = null;
const UNNAMED = "TBA - TO BE ASSIGNED";
// The brightness estimate (D-084, objects.json schema 5): missing or null means unknown, as in schema 4's data
const MAG = "estimated_standard_magnitude";

// The record's field names are the warehouse's; satellite.js takes the CCSDS OMM keywords (as static/viewer/worker.js)
const toOmm = (r) => ({
  OBJECT_NAME: r.object_name, OBJECT_ID: r.object_id, NORAD_CAT_ID: r.satcat_id, EPOCH: r.epoch,
  MEAN_MOTION: r.mean_motion, ECCENTRICITY: r.eccentricity, INCLINATION: r.inclination,
  RA_OF_ASC_NODE: r.ra_of_asc_node, ARG_OF_PERICENTER: r.arg_of_pericenter, MEAN_ANOMALY: r.mean_anomaly,
  EPHEMERIS_TYPE: r.ephemeris_type, CLASSIFICATION_TYPE: r.classification_type, ELEMENT_SET_NO: r.element_set_no,
  REV_AT_EPOCH: r.rev_at_epoch, BSTAR: r.bstar, MEAN_MOTION_DOT: r.mean_motion_dot,
  MEAN_MOTION_DDOT: r.mean_motion_ddot,
});

const displayName = (r) => (r.object_name === UNNAMED ? `Not yet named${r.object_id ? ` (${r.object_id})` : ""}`
                                                      : (r.object_name || "(no name)"));

function satrec(r) {
  if (!satrecs.has(r.satcat_id)) {
    let s = null;
    try { s = lib.json2satrec(toOmm(r)); if (!s || s.error) s = null; } catch (e) { s = null; }
    satrecs.set(r.satcat_id, s);
  }
  return satrecs.get(r.satcat_id);
}

const summary = (r) => ({ satcat_id: r.satcat_id, ...core.naming(r, displayName(r)), object_id: r.object_id || null,
                          object_type: r.object_type, epoch: r.epoch || null, orbital_period: r.orbital_period || null,
                          flag_space_station: r.flag_space_station === 1 ? 1 : 0 });

const magOf = (r) => (Number.isFinite(r[MAG]) ? r[MAG] : null);
// The estimate at a visible pass's highest point (D-084), to one decimal; null when it isn't visible or has no estimate
function magnitude(rec, obs, p, standard) {
  const m = p.visible && standard !== null ? eng.apparentMagnitude(rec, obs, p.vis.peak.t, standard) : null;
  return m === null ? null : Math.round(m * 10) / 10;
}

async function init({ data, satellite, core: coreUrl, filterSpec, rules }) {
  const [io, prop, tf, sun, shadow, coreModule, response] = await Promise.all([
    import(`${satellite}dist/io.js`), import(`${satellite}dist/propagation.js`), import(`${satellite}dist/transforms.js`),
    import(`${satellite}dist/sun.js`), import(`${satellite}dist/shadow.js`), import(coreUrl), data ? fetch(data) : null,
  ]);
  lib = { json2satrec: io.json2satrec };
  // the tracker's filter spec, applied by the browser implementation the tracker's own worker uses (D-085)
  if (data && filterSpec) { specLib = await import(filterSpec); specRules = rules; }
  core = coreModule;
  eng = core.engine({ sgp4: prop.sgp4, gstime: prop.gstime, eciToEcf: tf.eciToEcf,
                      ecfToLookAngles: tf.ecfToLookAngles, geodeticToEcf: tf.geodeticToEcf, sunPos: sun.sunPos,
                      shadowFraction: shadow.shadowFraction });
  if (!data) { self.postMessage({ type: "helper-ready" }); return; }   // a pool helper: scans only
  if (!response.ok) throw new Error(`${data}: HTTP ${response.status}`);
  const dataset = await response.json();
  records = new Map();
  for (const r of Array.isArray(dataset.records) ? dataset.records : []) records.set(Number(r.satcat_id), r);
  self.postMessage({ type: "ready", count: records.size,
                     generatedAt: typeof dataset.generated_at === "string" ? dataset.generated_at : null,
                     stations: stations().map(summary), quick: quickPicks(),
                     magnitudes: [...records.values()].some((r) => Number.isFinite(r[MAG])) });
}

// The Filter screen's quick picks (owner, 7 Dec 2026), from the data and nothing else: the space stations group, and
// the QUICK largest constellations (satellite_constellation_name) and satellite systems (the system each object was
// built for, primary_satellite_system_name), by how many objects carry each. CelesTrak's groups (D-043, D-047).
const QUICK = 4;
function quickPicks() {
  const top = (key) => {
    const n = new Map();
    for (const r of records.values()) if (typeof r[key] === "string" && r[key]) n.set(r[key], (n.get(r[key]) || 0) + 1);
    return [...n.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, QUICK);   // [name, objects]
  };
  return { stations: stations().length, constellations: top("satellite_constellation_name"), systems: top("primary_satellite_system_name") };
}

// The well-known objects for "Worth looking up for tonight": CelesTrak's space stations group, which the pipeline
// publishes as flag_space_station (D-043). No list is kept here.
function stations() {
  const out = [];
  for (const r of records.values()) if (r.flag_space_station === 1) out.push(r);
  return out.sort((a, b) => a.satcat_id - b.satcat_id);
}

function passesFor(msg) {
  const r = records.get(Number(msg.satcatId));
  const obs = eng.observer(msg.lat, msg.lon), window = eng.tonight(obs, msg.fromMs);
  if (!r) return { sat: null, passes: [], always: false, look: null, window };
  const rec = satrec(r), sat = summary(r);
  if (!rec) return { sat, passes: [], always: false, look: null, failed: true, window };
  const toMs = msg.days ? msg.fromMs + msg.days * 86400000 : window.end;
  const found = eng.findPasses(rec, obs, msg.fromMs, toMs, msg.minAngle, r.orbital_period);
  const now = eng.look(rec, obs, msg.fromMs);
  return { sat, passes: found.passes.map((p) => core.rated({ ...p, satcat_id: sat.satcat_id, ...core.naming(r, displayName(r)), mag: magnitude(rec, obs, p, magOf(r)), station: sat.flag_space_station })),
           always: found.always, look: now ? { az: now.az, el: now.el } : null, window };
}

function tonight(msg) {
  // tonight, or the next `days` days (owner, 7 Dec 2026: the span choice in every mode); every pass is kept, and the
  // page shows the visible ones unless "All passes" is chosen
  const obs = eng.observer(msg.lat, msg.lon), window = eng.tonight(obs, msg.nowMs);
  const toMs = msg.days ? msg.nowMs + msg.days * 86400000 : window.end;
  const group = stations(), all = [];
  for (const r of group) {
    const rec = satrec(r);
    if (!rec) continue;
    const sat = summary(r);
    for (const p of eng.findPasses(rec, obs, msg.nowMs, toMs, msg.minAngle, r.orbital_period).passes) {
      all.push({ ...p, satcat_id: sat.satcat_id, ...core.naming(r, displayName(r)) });
    }
  }
  return { window, passes: core.mergeFlyingTogether(all), stations: group.length };
}

// ---- searches over many satellites (D-085) -------------------------------------------------------------------------
//
// The page keeps a pool of these workers. The first holds the dataset: "select" picks the satellites a search covers
// and drops those whose orbit never brings them above the angle from the observer's latitude; the page hands them out
// in small chunks ("scan") to every worker of the pool, this one included, and gathers the passes as they come back.
// The place is in the messages and nowhere else, as for every other message.

// What a scan needs of an object, and its brightness estimate when the dataset has one (D-084)
const item = (r) => ({ ...toOmm(r), satcat_id: r.satcat_id, ...core.naming(r, displayName(r)), orbital_period: r.orbital_period || null,
                       flag_space_station: r.flag_space_station === 1 ? 1 : 0, mag: magOf(r) });

function matches(sel) {
  if (sel.which === "chosen") { const ids = new Set((sel.ids || []).map(Number)); return (r) => ids.has(r.satcat_id); }
  if (sel.which === "filter") {   // the tracker's spec (null: nothing), and the space stations only when asked
    const test = sel.spec && specLib ? specLib.compile(sel.spec, specRules) : () => false;
    return sel.stations ? (r) => r.flag_space_station === 1 && test(r) : test;
  }
  if (sel.which === "best") {
    return (r) => {
      // a station's estimate is too faint (one module's size), but every module and visiting craft still clears the
      // best case below; a small satellite released from a station, in the same group, never does (D-084)
      if (r.flag_space_station === 1 && !Number.isFinite(r[MAG])) return true;
      const f = core.orbitFactsOf(r.mean_motion, r.eccentricity, r.inclination);
      if (!f) return false;
      const a = (f.apogee - 50) / (1 + r.eccentricity);   // the semi-major axis, km
      return core.couldBeWorthLookingUp(r[MAG], a * (1 - r.eccentricity) - 6378.137);
    };
  }
  return () => true;
}

// countOnly: just the numbers and the SATCAT numbers chosen (the Filter screen's "N satellites match"). window: tonight
// for the place.
function select(msg) {
  const test = matches(msg.sel), items = [], ids = [];
  let chosen = 0, reach = 0;
  for (const r of records.values()) {
    if (!test(r)) continue;
    chosen++;
    const f = core.orbitFactsOf(r.mean_motion, r.eccentricity, r.inclination);
    if (!f || !core.canRise(f, msg.lat, msg.minAngle)) continue;
    reach++;
    if (msg.countOnly) ids.push(r.satcat_id); else items.push(item(r));
  }
  items.sort((a, b) => a.satcat_id - b.satcat_id);
  const window = msg.countOnly ? null : eng.tonight(eng.observer(msg.lat, msg.lon), msg.nowMs);
  return { chosen, reach, items, window, ids };
}

let tabKey = null, tab = null;
function scan(msg) {
  const obs = eng.observer(msg.lat, msg.lon), passes = [];
  if (msg.visibleOnly) {
    const key = `${msg.lat},${msg.lon},${msg.fromMs},${msg.toMs}`;
    if (key !== tabKey) { tab = eng.sky(obs, msg.fromMs, msg.toMs); tabKey = key; }
  }
  for (const it of msg.items) {
    let rec = null;
    try { rec = lib.json2satrec(it); if (!rec || rec.error) rec = null; } catch (e) { rec = null; }
    if (!rec) continue;
    const found = msg.visibleOnly
      ? eng.findVisiblePasses(rec, obs, msg.fromMs, msg.toMs, msg.minAngle, it.orbital_period, tab, false)
      : eng.findPasses(rec, obs, msg.fromMs, msg.toMs, msg.minAngle, it.orbital_period).passes;
    for (const p of found) {
      const mag = magnitude(rec, obs, p, it.mag);
      if (msg.best && !it.flag_space_station && !(mag !== null && mag <= core.WORTH_LOOKING_UP_MAGNITUDE)) continue;
      passes.push(core.rated({ ...p, satcat_id: it.satcat_id, name: it.name, catalogue: it.catalogue, rocket: it.rocket, launched: it.launched, mag, station: it.flag_space_station }));
    }
  }
  return { passes, count: msg.items.length };
}

// One pass again, with its path (for the sky chart of a pass from a long list)
function passAgain(msg) {
  const r = records.get(Number(msg.satcatId)), rec = r ? satrec(r) : null;
  if (!rec) return null;
  const p = eng.describe(rec, eng.observer(msg.lat, msg.lon), msg.rise, msg.set, true);
  return { ...p, satcat_id: r.satcat_id, ...core.naming(r, displayName(r)) };
}

self.onmessage = async ({ data: msg }) => {
  try {
    if (msg.type === "init") { await init(msg); return; }
    if (!eng) throw new Error(`${msg.type} before init`);
    if (msg.type === "passes") self.postMessage({ type: "passes", id: msg.id, ...passesFor(msg) });
    else if (msg.type === "tonight") self.postMessage({ type: "tonight", id: msg.id, ...tonight(msg) });
    else if (msg.type === "scan") self.postMessage({ type: "scanned", id: msg.id, chunk: msg.chunk, ...scan(msg) });
    else if (msg.type === "select") self.postMessage({ type: "selected", id: msg.id, ...select(msg) });
    else if (msg.type === "pass") self.postMessage({ type: "pass", id: msg.id, pass: passAgain(msg) });
    else if (msg.type === "track") {
      const r = records.get(Number(msg.satcatId)), rec = r ? satrec(r) : null, obs = eng.observer(msg.lat, msg.lon);
      self.postMessage({ type: "track", id: msg.id, track: rec ? eng.track(rec, obs, msg.fromMs, msg.toMs, msg.stepMs) : null,
                         sun: eng.sunLook(obs, msg.fromMs) });
    } else if (msg.type === "sat") {
      const r = records.get(Number(msg.satcatId));
      self.postMessage({ type: "sat", satcatId: Number(msg.satcatId), sat: r ? summary(r) : null });
    }
  } catch (e) {
    self.postMessage({ type: "error", id: msg && msg.id, error: String((e && e.stack) || e) });
  }
};
