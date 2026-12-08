// SatTrack pass predictor: the Web Worker (roadmap 7.1, D-081). Loads the same objects dataset the tracker's worker
// loads (/data/objects.json), builds a satellite.js record only for the satellites asked about, and works out passes
// with passes_core.js. The visitor's place arrives in a message from the page and goes nowhere else: this file makes
// one request, for the dataset, and it carries nothing about the visitor.
//
// Messages in:  {type: "init", data, satellite, core}       dataset URL, satellite.js base URL, passes_core.js URL
//               {type: "passes", id, satcatId, lat, lon, fromMs, days, minAngle}   days: null means "tonight"
//               {type: "tonight", id, lat, lon, nowMs, minAngle, days}   the space stations' passes, tonight (days
//                 null) or in the next `days` days; every pass, visible or not
//               {type: "sat", satcatId}                             the object's name and element-set time
//               {type: "track", id, satcatId, lat, lon, fromMs, toMs, stepMs}   one pass's path, for Look now (D-083)
// Messages out: {type: "ready", count, generatedAt, stations: [{satcat_id, name}]}
//               {type: "passes", id, sat, passes, always, look, window}   sat: null when the dataset has no such
//                 object; window: tonight for the place (passes_core.js tonight())
//               {type: "tonight", id, window, passes, stations}   passes carry {satcat_id, name, together}
//               {type: "sat", satcatId, sat}                      sat: null when the dataset has no such object
//               {type: "track", id, track, sun}                   track: passes_core.js track(); sun: its bearing and
//                 angle at the start (null track when the object can't be propagated)
//               {type: "error", id, error}

let core = null, eng = null, lib = null, records = null, satrecs = new Map();
const UNNAMED = "TBA - TO BE ASSIGNED";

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

const summary = (r) => ({ satcat_id: r.satcat_id, name: displayName(r), object_id: r.object_id || null,
                          object_type: r.object_type, epoch: r.epoch || null, orbital_period: r.orbital_period || null,
                          flag_space_station: r.flag_space_station === 1 ? 1 : 0 });

async function init({ data, satellite, core: coreUrl }) {
  const [io, prop, tf, sun, shadow, coreModule, response] = await Promise.all([
    import(`${satellite}dist/io.js`), import(`${satellite}dist/propagation.js`), import(`${satellite}dist/transforms.js`),
    import(`${satellite}dist/sun.js`), import(`${satellite}dist/shadow.js`), import(coreUrl), fetch(data),
  ]);
  lib = { json2satrec: io.json2satrec };
  core = coreModule;
  eng = core.engine({ propagate: prop.propagate, gstime: prop.gstime, eciToEcf: tf.eciToEcf,
                      ecfToLookAngles: tf.ecfToLookAngles, sunPos: sun.sunPos, shadowFraction: shadow.shadowFraction });
  if (!response.ok) throw new Error(`${data}: HTTP ${response.status}`);
  const dataset = await response.json();
  records = new Map();
  for (const r of Array.isArray(dataset.records) ? dataset.records : []) records.set(Number(r.satcat_id), r);
  self.postMessage({ type: "ready", count: records.size,
                     generatedAt: typeof dataset.generated_at === "string" ? dataset.generated_at : null,
                     stations: stations().map(summary) });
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
  return { sat, passes: found.passes.map((p) => ({ ...p, satcat_id: sat.satcat_id, name: sat.name })),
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
      all.push({ ...p, satcat_id: sat.satcat_id, name: sat.name });
    }
  }
  return { window, passes: core.mergeFlyingTogether(all), stations: group.length };
}

self.onmessage = async ({ data: msg }) => {
  try {
    if (msg.type === "init") { await init(msg); return; }
    if (!eng) throw new Error(`${msg.type} before init`);
    if (msg.type === "passes") self.postMessage({ type: "passes", id: msg.id, ...passesFor(msg) });
    else if (msg.type === "tonight") self.postMessage({ type: "tonight", id: msg.id, ...tonight(msg) });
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
