// SatTrack Cesium viewer (roadmap 3.2; docs/cesium-architecture.md; decisions D-013 to D-029).
//
// Loaded only on the tracker page, and only when the viewer flag is on: the Dash clientside bridge
// (app/callbacks/callback_viewer.py) injects this module and calls mount() with the viewer-config store. It mounts
// Cesium into the empty div#globe, which no Dash callback ever writes to (D-013).
//
// - Positions come from static/viewer/worker.js, which propagates every shown object on a grid of simulation time;
//   this thread only interpolates linearly between the two samples around the current time (D-015). The grid step
//   adapts between 0.25 and 10 s of simulation time to the worker's speed, the frame rate and the play speed.
// - One PointPrimitiveCollection for every object, coloured by status (Active soft red, Inactive grey, from the design
//   tokens; no outline: owner, 24 Nov 2026) unless the panel's "Colour by" picks type, orbit, owner or constellation
//   (roadmap 3.13, D-072; setColourBy below), with a colour key on the globe and in the panel. What is shown follows the page's filter spec (roadmap 3.3a): the panel's
//   controls, type switches included, write it to the filter-spec store, the Dash bridge hands it to mount(), and the
//   worker re-masks its records. Nothing is reloaded. UNKNOWN is never shown (D-011, D-016).
// - Natural Earth II from the self-hosted Cesium, no Cesium ion (D-014, D-022). SatTrack's credits replace
//   Cesium's credit display. Every data string is written with textContent.
// - The clock is corrected by the offset between this device and the server's Date header.
// - Selecting one object (roadmap 3.4): static/viewer/selection.js, loaded alongside Cesium. A click or tap on a dot,
//   a search pick or a shared link (#v=1&sat=25544, D-024) selects it; the selected object is always propagated, even
//   when the filters hide it ("pinned").
// - Full screen (owner, 28 Nov 2026): a button on the globe makes the tracker fill the window (and the screen, where
//   the browser allows it), with the filter panel as a drawer opened from a "Filters" button; the button or Esc
//   leaves it. The page's layout is changed only by a class on <body>; nothing is moved in the DOM.
// - Orbit on hover (roadmap 3.16): resting the pointer on a dot draws its orbit as a thin line (hoverOrbit below).
// - Time (roadmap 3.15 and 3.5's time controls; D-065): Cesium's clock is the one clock everything reads
//   (simTime()). It starts "live" (on the wall clock, at 1x) and stays there unless the visitor uses the time bar
//   (static/viewer/timebar.js, loaded alongside Cesium): pause and play, play speeds up to 1000x, a jump to any time
//   within a day either side of now, and back to live (setPlaying, setRate, seek, goLive below). A play speed the
//   worker cannot keep up with is lowered to one it can (the keep-up guard in adapt()), so dots never hold and jump.
//   The bar has its own strip under the globe: the canvas ends above it (owner, 29 Nov 2026).
// - window.sattrackViewer exposes state and timings for the browser tests (parity and the D-027 budget).

const TYPES = ["PAYLOAD", "ROCKET BODY", "DEBRIS", "UNKNOWN"];
const TYPE_LABEL = { "PAYLOAD": "Payload", "ROCKET BODY": "Rocket body", "DEBRIS": "Debris" };
// Status colours come from the design tokens (assets/03_tokens.css), read when the points are made; the fallbacks are
// the same values, for a page without the app's stylesheet. "Colour by" (roadmap 3.13) adds the other palettes.
const STATUS_TOKENS = { active: ["--st-active", "#e8564a"], inactive: ["--st-inactive", "#7d8aa0"] };
// "Colour by" (roadmap 3.13, D-072): what the dots' colours mean. Status stays the default (D-050). Type and orbit have
// a colour per value; owner and constellation colour the six largest among the objects shown now (recounted at every
// filter change) and grey the rest. Colours from the design tokens (Okabe-Ito based, kept clear of the teal accent).
const CAT = [["--st-cat-1", "#56b4e9"], ["--st-cat-2", "#f0e442"], ["--st-cat-3", "#e69f00"], ["--st-cat-4", "#e8564a"],
             ["--st-cat-5", "#b8f2a0"], ["--st-cat-6", "#cc79a7"]];
const CAT_OTHER = ["--st-cat-other", "#5b6b85"];
const RANKED = 6;
const COLOUR_BY = {
  status: { title: "status" },
  type: { title: "type", values: [["PAYLOAD", "Payloads", ["--st-payload", "#56b4e9"]],
                                  ["ROCKET BODY", "Rocket bodies", ["--st-rocket", "#e69f00"]],
                                  ["DEBRIS", "Debris", ["--st-debris", "#a78bfa"]]] },
  orbit: { title: "orbit", field: "orbit_class", values: [["LEO", "LEO", CAT[0]], ["MEO", "MEO", CAT[1]],
           ["GSO", "GSO", CAT[5]], ["GEO", "GEO", CAT[2]], ["VHEO", "VHEO", CAT[4]]], missing: "No orbit class" },
  owner: { title: "owner", field: "owner_country", ranked: true, other: "Other owners",
           source: "Source: GCAT (J. McDowell)", short: "Source: GCAT" },
  // D-073: the grouped operator (D-061), e.g. SpaceX for every Starlink; hidden by the panel until the data has it
  operator: { title: "operator", field: "operator_group_name", ranked: true, other: "Other operators",
              source: "Source: GCAT (J. McDowell)", short: "Source: GCAT" },
  // CelesTrak's groups are credited wherever shown (D-026, D-047), as on the details card
  constellation: { title: "constellation", field: "satellite_constellation_name", ranked: true,
                   other: "Other or none", source: "Source: CelesTrak groups (Dr T.S. Kelso), completed from GCAT",
                   short: "Source: CelesTrak" },
  // D-073: the system the object was built for (D-047), e.g. GPS; the same groups and credit as constellations
  system: { title: "system", field: "primary_satellite_system_name", ranked: true,
            other: "Other or none", source: "Source: CelesTrak groups (Dr T.S. Kelso), completed from GCAT",
            short: "Source: CelesTrak" },
};
const token2 = (name, fallback) => (getComputedStyle(document.documentElement).getPropertyValue(name) || "").trim() || fallback;
const token = ([name, fallback]) =>
  (getComputedStyle(document.documentElement).getPropertyValue(name) || "").trim() || fallback;
const STEPS = [0.25, 0.5, 1, 2, 5, 10];     // seconds of simulation time between worker samples (D-015)
// D-052 (owner, 27 Nov 2026: laggy on a phone, first 30 s especially; filters slow; globe too light; dots too big):
// - The globe draws only when something changes: the camera moves, a filter applies, a label shows, or simulation
//   time moves on by RENDER_STEP_S (Cesium's request-render mode). At 1x that is 4 draws a second when nobody
//   touches it, instead of 30-60, which frees the page for the panel, taps and filters; moving or zooming draws
//   every frame as before. At whole-globe zoom a satellite moves well under a pixel between draws.
// - Darker Earth: the imagery dimmed (shade 2, chosen by the owner on a phone), no atmosphere glow, a navy base
//   colour so the globe isn't blank before its imagery arrives.
// - Dots 3 px, a little larger when zoomed in and smaller when zoomed out (scaleByDistance).
const RENDER_STEP_S = 0.25;
// Time (D-065). Above 1x the worker samples further apart, up to 300 s. Between samples more than CURVED_MS apart
// the dots don't ride the straight line (which cuts inside a round orbit: 14 km at 120 s, 87 km at 300 s for a
// typical object): the point on the line is moved out to the distance from the Earth's centre interpolated between
// the two samples, which leaves 7 km at 300 s for a typical object and 12 km for 99 in 100 (measured on the full
// catalogue, D-065), under a pixel at whole-globe zoom. Paused, the samples are a second apart again: exact.
const FAST_STEPS = [20, 30, 60, 120, 240, 300];   // extra sample spacings (s), used only at play speeds above 1x
const MAX_STEP_S = 300;
const CURVED_MS = 10000;
const TIME_RATES = [1, 10, 100, 1000];       // the play speeds offered
const SPEED_LADDER = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000];   // what a speed is lowered to when it can't be kept
const KEEP_UP = 2;                           // a worker pass may take at most 1/KEEP_UP of the wall time a spacing lasts
const RAISE_MARGIN = 1.25;                   // a lowered speed goes back up only with this much room to spare
const STARVED_SHARE = 0.25;                  // share of frames drawn past the newest sample that lowers the speed again
const TIME_RANGE_MS = 86400000;              // the slider's reach either side of now (D-020)
const EARTH_RAD_PER_S = 7.292115855e-5;      // the Earth's rotation (sidereal), for lines drawn in the frame of one moment
const EARTH_LOOK = { brightness: 0.55, contrast: 1.2, saturation: 0.8, gamma: 1.1 };
const GLOBE_BASE = ["--st-globe-base", "#0b1324"];
// Day and night, and the sky (look refresh, 2026). The globe is lit from the Sun's place at the time shown: Cesium
// works that out from the widget's clock, which is also SatTrack's only clock (simTime, setClock), so the day/night
// line follows the time bar with nothing to keep in step. NIGHT_SHADE is how much of Cesium's night darkening is
// applied (1: its full darkening, the night side at 30% of the day side; 0: none). The owner asked for a slightly
// darker night (12 Dec 2026): 0.9 puts the night side at about 37% of the day side, on the globe and the flat map.
const NIGHT_SHADE = 0.9;
const nightLevel = (shade) => 1 - 0.7 * shade;   // the night side's brightness as a share of the day side's
// The sky behind the globe: NASA's Deep Star Maps 2020 as the six faces of Cesium's sky box (vendor/sky_faces.py
// builds them), a set of 2048 px faces and, for screens under 768 px wide, a 1024 px set (a quarter of the download).
const SKY_URL = "/static/sky/";
const narrowScreen = () => Math.min(window.innerWidth || Infinity, (window.screen && window.screen.width) || Infinity) < 768;
// City lights on the night side (owner, 13 Dec 2026: on, with no switch): NASA's Black Marble 2016 with everything but
// the lights made clear (vendor/night_lights.py), drawn only where the globe is in night. The globe's night shading darkens
// every layer, this one included, so it is brightened by as much as the night side is dimmed.
const LIGHTS_URL = "/static/lights/black-marble-2016-";
// brightness 2.1 was set against a night shade of 0.75; it is scaled to keep that strength (applyLook)
const LIGHTS_LOOK = { brightness: 2.1, contrast: 1, saturation: 1, gamma: 1, hue: 0, alpha: 1 };
const SKY_CREDIT = ["Sky: ", "NASA/Goddard Space Flight Center Scientific Visualization Studio, Deep Star Maps 2020",
                    "https://svs.gsfc.nasa.gov/4851", " (Hipparcos-2, Tycho-2 and Gaia DR2 stars)."];
const LIGHTS_CREDIT = ["City lights: ", "NASA Earth Observatory, Black Marble 2016", "https://science.nasa.gov/earth/earth-observatory/",
                       " (Suomi NPP VIIRS data; the lights only, recoloured)."];
// The opening view faces the visitor's part of the world: static/viewer/home_place.js
// The blue rim of air round the Earth (owner, 12 Dec 2026: Cesium's shell "looks a bit pixilated - can it be made
// smoother and softer?"). Cesium's own atmosphere shell, seen from this far out, is a bright line one pixel wide with
// stepped edges. The rim is drawn here instead, as one pass over the finished picture: for each pixel,
// how far its line of sight passes above the Earth's edge, and a blue glow that falls off smoothly with that height
// (never thinner than about three screen pixels, so it cannot step), a little of it over the Earth's edge too, as
// haze. Brightest on the sunlit side, faint on the night side. Globe only: the flat map has no edge.
const RIM_SHADER = `
uniform sampler2D colorTexture;
uniform float strength;
uniform float metresPerPixel;
in vec2 v_textureCoordinates;
void main() {
  vec4 base = texture(colorTexture, v_textureCoordinates);
  out_FragColor = base;
  if (strength <= 0.0) { return; }
  vec4 eye = czm_inverseProjection * vec4(v_textureCoordinates * 2.0 - 1.0, -1.0, 1.0);
  vec3 dir = normalize(eye.xyz / eye.w);
  vec3 centre = (czm_view * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
  float along = dot(dir, centre);
  if (along <= 0.0) { return; }
  vec3 nearest = dir * along - centre;                    // from the Earth's centre to the line of sight
  float height = length(nearest) - 6371000.0;
  float outer = max(60000.0, 3.0 * metresPerPixel);
  float inner = max(15000.0, 1.25 * metresPerPixel);
  float glow = height >= 0.0 ? exp(-height / outer) : exp(height / inner);
  float lit = smoothstep(-0.25, 0.35, dot(normalize(nearest), czm_sunDirectionEC));
  // added only where the picture is dark, so a satellite's dot on the rim keeps its own colour
  float room = 1.0 - max(base.r, max(base.g, base.b));
  out_FragColor = vec4(base.rgb + vec3(0.30, 0.56, 1.0) * (strength * glow * room * mix(0.10, 0.55, lit)), base.a);
}`;
// The share of each side of the canvas drawn when WebGL is drawn in software (S.softwareDrawing): 0.74 of each side is
// 0.55 of the pixels, which brings the look refresh's edge-to-edge canvas (1366 x 852 at the tests' 1366 x 900 window)
// back to the pixel count of the canvas before it (1000 x 630, beside the old filter panel): sqrt(630000 / 1163832) =
// 0.736. A fixed number rather than one worked out from the window, so every window size is scaled alike and nothing
// has to be recomputed on a resize (D-090, note of 15 Dec 2026).
const SOFTWARE_RESOLUTION_SCALE = 0.74;
const DOT_PX = 3;
const HOVER_ORBIT_MS = 300;                  // rest the pointer this long on a dot and its orbit is drawn (3.16)
const BUSY_FRAME_MS = 200;                   // frames closer than this are continuous drawing (a gesture or fast play)
const LOAD_STEPS = ["Loading the globe…", "Downloading satellites…", "Placing satellites…", ""];
// The map tools' icons (D-079: icon buttons in the view tabs' row, each with its name as a tooltip and label): path
// data drawn with DOM calls, never parsed from a string (test_viewer_writes_data_strings_with_text_content_only)
const ICON = {
  plus: { d: ["M12 5v14M5 12h14"], w: 2 },
  minus: { d: ["M5 12h14"], w: 2 },
  home: { d: ["M4 11l8-7 8 7", "M6 10v10h12V10"] },
  full: { d: ["M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"], cls: "sattrack-ico-full" },
  exit: { d: ["M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"], cls: "sattrack-ico-exit" },
  filter: { d: ["M4 5h16l-6 8v5l-4 2v-7z"] },
  info: { d: ["M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18z", "M12 11v6"] , dot: true },
  close: { d: ["M6 6l12 12M18 6L6 18"] },
};
const SVG_NS = "http://www.w3.org/2000/svg";
function drawIcon({ d, w = 1.8, cls, dot }) {
  const s = document.createElementNS(SVG_NS, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", width: "18", height: "18", fill: "none",
    stroke: "currentColor", "stroke-width": String(w), "stroke-linecap": "round", "stroke-linejoin": "round",
    "aria-hidden": "true" })) s.setAttribute(k, v);
  if (cls) s.setAttribute("class", cls);
  for (const path of d) { const e = document.createElementNS(SVG_NS, "path"); e.setAttribute("d", path); s.append(e); }
  if (dot) { const c = document.createElementNS(SVG_NS, "circle"); for (const [k, v] of [["cx", "12"], ["cy", "7.6"], ["r", "1.2"], ["fill", "currentColor"], ["stroke", "none"]]) c.setAttribute(k, v); s.append(c); }
  return s;
}
const KEEP = 600;                            // timings kept per series
const CREDITS = [
  ["Orbital data: ", "USSPACECOM via Space-Track.org", "https://www.space-track.org/",
   ". Public element sets must not be used for conjunction (collision) assessment."],
  ["Launch and owner details: ", "GCAT (J. McDowell, planet4589.org)", "https://planet4589.org/space/gcat/", ", CC-BY."],
  ["Globe: ", "CesiumJS", "https://cesium.com/platform/cesiumjs/", " (Apache-2.0). "],
  ["Positions: ", "satellite.js", "https://github.com/shashwatak/satellite-js", " (MIT). "],
  ["Imagery: ", "Natural Earth", "https://www.naturalearthdata.com/", " (public domain)."],
];

const S = window.sattrackViewer = window.sattrackViewer || {};
Object.assign(S, {
  version: 1, ready: false, error: null, engine: null, step: 1, clockOffsetMs: 0, count: 0, failed: [],
  shownCount: 0, hiddenFailed: 0, typeCounts: {}, matchCounts: {}, filters: null, filterChanges: 0,
  marks: {}, frameMs: [], busyFrameMs: [], applyMs: [], workerMs: [], hint: null, label: null, selection: null,
  // Per applied filter change (roadmap 3.3b budget test): when it was applied (performance.now()), the time from the
  // spec reaching the viewer to the points updated, and the main-thread part of that (showing/hiding and resampling).
  filterReceivedAt: 0, filterAppliedAt: 0, filterMs: [], filterMainMs: [],
});
const push = (arr, v) => { arr.push(v); if (arr.length > KEEP) arr.shift(); };
const avg = (a) => (a.length ? a.reduce((s, v) => s + v, 0) / a.length : 0);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text; return e; };

let current = null;   // the mounted instance

// Whether this browser can draw the map at all (D-080). The globe and the flat map both need WebGL; without it (an old
// device, a blocklisted graphics driver, WebGL switched off) the viewer area says so instead of loading.
function hasWebGL() {
  try {
    const c = document.createElement("canvas");
    return !!(window.WebGLRenderingContext && (c.getContext("webgl2") || c.getContext("webgl")));
  } catch (e) { return false; }
}
// What the viewer area says when the map can't be shown (D-080): plain words, and where to go instead
const FAIL_TEXT = {
  webgl: "This browser can't draw the map: it needs WebGL, which is switched off or not supported on this device. " +
    "The List tab shows the same objects, and the filters work as usual.",
  other: "The map could not load. Reloading the page may help; the List tab shows the same objects.",
};

function loadOnce(id, make) {
  const found = document.getElementById(id);
  if (found) return found._loaded;
  const node = make();
  node.id = id;
  node._loaded = new Promise((resolve, reject) => {
    node.addEventListener("load", resolve);
    node.addEventListener("error", () => reject(new Error(`could not load ${node.src || node.href}`)));
  });
  document.head.appendChild(node);
  return node._loaded;
}

// Cesium's ES module build (index.js: 4.8 MB against Cesium.js's 6.1 MB, and no global). It compiles small WebAssembly
// modules (meshoptimizer) at load, which the policy allows ('wasm-unsafe-eval'); its one (0,eval)("this") (bundled
// Knockout) is patched to globalThis at vendoring, so the policy never needs 'unsafe-eval' (D-041).
async function loadCesium(config) {
  window.CESIUM_BASE_URL = config.cesium;   // where Cesium finds its workers and assets
  const [Cesium] = await Promise.all([
    import(`${config.cesium}index.js`),
    loadOnce("sattrack-cesium-css", () => Object.assign(document.createElement("link"),
      { rel: "stylesheet", href: `${config.cesium}Widgets/CesiumWidget/CesiumWidget.css` })),
    loadOnce("sattrack-viewer-css", () => Object.assign(document.createElement("link"),
      { rel: "stylesheet", href: config.css })),
  ]);
  if (!Cesium || !Cesium.CesiumWidget) throw new Error("Cesium did not load");
  return Cesium;
}

// Offset (ms) to add to this device's clock: the server's Date header (whole seconds, so +500 ms centres it) against
// the middle of the request. Only applied beyond 2 s, so a correct device clock isn't jittered by the rounding.
export function clockOffset(header, sentMs, receivedMs) {
  const server = Date.parse(header || "");
  if (!Number.isFinite(server)) return 0;
  const offset = server + 500 - (sentMs + receivedMs) / 2;
  return Math.abs(offset) > 2000 ? Math.round(offset) : 0;
}

// Browsers that draw WebGL on the processor instead of a graphics card (D-090, note of 15 Dec 2026): Chrome's
// SwiftShader (GitHub's runners, and Chrome on a device whose graphics driver is blocklisted), Windows' WARP ("Microsoft
// Basic Render Driver", a PC without a working graphics driver) and Mesa's llvmpipe and softpipe (Linux without one).
// Read from the unmasked renderer string (WEBGL_debug_renderer_info, else RENDERER); anything else, or no string at
// all, counts as a graphics card, so a visitor with one keeps the full look.
const SOFTWARE_RENDERER = /swiftshader|microsoft basic render driver|\bwarp\b|llvmpipe|softpipe/i;
export function softwareRenderer(renderer) {
  return typeof renderer === "string" && SOFTWARE_RENDERER.test(renderer);
}

// The server's clock, from the Date header of a HEAD request for the data file (no body), timed on this thread.
async function serverClock(url) {
  try {
    const sentMs = Date.now();
    const r = await fetch(url, { method: "HEAD", cache: "no-store" });
    return clockOffset(r.headers.get("Date"), sentMs, Date.now());
  } catch (e) { return 0; }
}

// Each object's distance from the Earth's centre (km) in a sample, worked out once per sample
function radii(sample) {
  if (!sample.r) {
    const p = sample.pos, r = sample.r = new Float64Array(p.length / 3);
    for (let i = 0, j = 0; i < r.length; i++, j += 3) r[i] = Math.sqrt(p[j] * p[j] + p[j + 1] * p[j + 1] + p[j + 2] * p[j + 2]);
  }
  return sample.r;
}

class Viewer {
  constructor(container, config) {
    this.container = container;
    this.config = config;
    this.worker = null;
    this.widget = null;
    this.nextId = 0;
    this.pending = new Map();
    this.destroyed = false;
    this.gen = 0;
    this.loadStep = 0;
    this.timeRates = TIME_RATES; this.timeRangeMs = TIME_RANGE_MS;   // for static/viewer/timebar.js
    this.live = true;        // the clock is on the wall clock at 1x, until the time bar's controls move it
    this.playing = true;     // whether time runs (the clock follows: see retime())
    this.rateWanted = 1;     // the play speed asked for
    this.speed = 1;          // the play speed kept: rateWanted, or what the keep-up guard lowered it to
    this.capSteps = 0;       // extra steps down the speed ladder, from frames seen drawn past the newest sample
    this.frames = 0; this.starved = 0;
  }

  // The loading bar (D-052): the page renders it inside div#globe (viz_globe.py) so it shows before any script runs;
  // each start-up step fills one more bar, and the last hides it.
  stage(n) {
    if (n <= this.loadStep) return;
    this.loadStep = n;
    const box = this.container.querySelector(".sattrack-loading");
    if (!box) return;
    box.querySelectorAll(".sattrack-loading-bar").forEach((b, i) => b.classList.toggle("is-done", i < n));
    const text = box.querySelector(".sattrack-loading-text");
    if (text) text.textContent = LOAD_STEPS[Math.min(n, LOAD_STEPS.length - 1)];
    if (n >= LOAD_STEPS.length) box.classList.add("is-done");
  }

  call(msg) {
    return new Promise((resolve, reject) => {
      const id = this.nextId++;
      this.pending.set(id, { resolve, reject });
      this.worker.postMessage({ ...msg, id });
    });
  }

  onWorker({ data }) {
    if (data.type === "meta") { this.metaResolve(data); return; }
    if (data.type === "ready") { S.marks.ready = performance.now(); this.readyResolve(data); return; }
    if (data.type === "records") { S.failed = data.failed; S.recordsBuilt = true; return; }
    if (data.type === "error" && data.id === undefined) {
      const err = new Error(data.error);
      this.metaReject(err); this.readyReject(err);
      return;
    }
    const p = this.pending.get(data.id);
    if (!p) return;
    this.pending.delete(data.id);
    if (data.type === "error") p.reject(new Error(data.error)); else p.resolve(data);
  }

  async start() {
    S.marks.start = performance.now();
    // No WebGL, no map (D-080): say so at once, before the worker downloads the data or Cesium starts
    if (!hasWebGL()) throw Object.assign(new Error("WebGL is not available"), { noWebGL: true });
    // The worker fetches and parses the data while this thread loads Cesium.
    this.worker = new Worker(this.config.worker, { type: "module" });
    const meta = new Promise((res, rej) => { this.metaResolve = res; this.metaReject = rej; });
    const ready = new Promise((res, rej) => { this.readyResolve = res; this.readyReject = rej; });
    meta.catch(() => {}); ready.catch(() => {});   // handled where awaited
    this.worker.onmessage = (e) => this.onWorker(e);
    this.worker.onerror = (e) => {
      const err = new Error(`worker: ${e.message || "failed to load"}`);
      this.metaReject(err); this.readyReject(err);
    };
    // The first two samples (on this device's clock; a large server offset resamples on the first frame) come back
    // with the worker's "ready", so the first positions need no extra round trip.
    this.step = S.step = 1;
    const t0 = Math.floor(Date.now() / 1000) * 1000;
    this.spec = S.filters;   // the page's starting spec, rendered into the store: masked before the first samples
    // The selection module loads with Cesium, so selecting adds no wait once the globe is up
    this.selectionModule = this.config.selection ? import(this.config.selection) : Promise.resolve(null);
    this.selectionModule.catch(() => {});
    // The time bar (D-065) loads with them too; its strip is kept free under the canvas from the start, so the globe
    // doesn't change size when the bar arrives
    this.timebarModule = this.config.timebar ? import(this.config.timebar) : Promise.resolve(null);
    this.timebarModule.catch(() => {});
    if (this.config.timebar) this.container.classList.add("has-timebar");
    this.worker.postMessage({ type: "init", data: this.config.data, detail: this.config.detail,
                              satellite: this.config.satellite,
                              filterSpec: this.config.filterSpec, rules: this.config.specRules, spec: this.spec,
                              first: { dates: [t0, t0 + 1000] } });
    const clock = serverClock(this.config.data);

    this.stage(1);
    const Cesium = await loadCesium(this.config);
    S.marks.cesium = performance.now();
    this.stage(2);
    if (this.destroyed) return;
    this.Cesium = Cesium;
    // SatTrack's credits replace Cesium's: its credit display goes into a detached element that is never shown.
    this.widget = new Cesium.CesiumWidget(this.container, {
      baseLayer: Cesium.ImageryLayer.fromProviderAsync(
        Cesium.TileMapServiceImageryProvider.fromUrl(Cesium.buildModuleUrl("Assets/Textures/NaturalEarthII"))),
      skyBox: false, creditContainer: document.createElement("div"), shouldAnimate: true,
      showRenderLoopErrors: false, msaaSamples: 1,
    });
    if (window.matchMedia && window.matchMedia("(pointer: coarse)").matches) this.widget.targetFrameRate = 30;  // D-027
    const scene = this.widget.scene;
    scene.requestRenderMode = true;
    scene.maximumRenderTimeChange = RENDER_STEP_S;
    scene.globe.baseColor = Cesium.Color.fromCssColorString(token(GLOBE_BASE));
    scene.globe.showGroundAtmosphere = false;
    if (scene.skyAtmosphere) scene.skyAtmosphere.show = false;
    const darken = (layer) => Object.assign(layer, EARTH_LOOK);
    for (let i = 0; i < scene.imageryLayers.length; i++) darken(scene.imageryLayers.get(i));
    scene.imageryLayers.layerAdded.addEventListener(darken);
    this.skies = {};   // the sky boxes made so far, by choice (applyLook)
    try { scene.sun = new Cesium.Sun(); } catch (e) { /* no Sun is not an error: the globe still works */ }
    S.webgl = (() => { try { const gl = this.widget.scene.context._gl, ext = gl.getExtension("WEBGL_debug_renderer_info");
      return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER); } catch (e) { return null; } })();
    // Drawn in software (softwareRenderer), the edge-to-edge canvas and the Sun's bloom take the processor the satellite
    // worker needs: draw fewer pixels and no bloom. With a graphics card neither setting is touched.
    S.softwareDrawing = softwareRenderer(S.webgl);
    if (S.softwareDrawing) {
      this.widget.resolutionScale = SOFTWARE_RESOLUTION_SCALE;
      scene.sunBloom = false;
    }
    this.applyLook(false);   // day and night and the rim now; the pictures once the first positions are drawn
    S.marks.viewer = performance.now();
    this.widget.resize();
    // The visitor's place if this browser already has one, without asking (static/viewer/home_place.js)
    {
      try {
        const places = await import(new URL("./home_place.js", import.meta.url).href);
        this.homePlace = places.placeNow();
        scene.canvas.addEventListener("pointerdown", () => { this.cameraTouched = true; });
        scene.canvas.addEventListener("wheel", () => { this.cameraTouched = true; }, { passive: true });
        if (!this.homePlace || this.homePlace.source !== "saved") {
          places.grantedPlace().then((place) => {
            if (!place || this.destroyed) return;
            this.homePlace = place;   // Reset view uses it from now on
            // the opening view is turned to it only if the visitor has not moved the globe or opened a satellite
            if (!this.cameraTouched && !S.viewResets && !(this.selection && this.selection.index !== null)
                && !/[#&]sat=/.test(location.hash)) this.homeView(0);
            else S.homePlace = { ...place };
          });
        }
      } catch (e) { S.homePlaceError = String(e); }
    }
    if (this.destroyed) return;
    this.homeView(0);   // the opening view fitted to this view's shape (portrait: homeFactor)

    const m = await meta;
    S.marks.data = performance.now();
    this.stage(3);
    if (this.destroyed) return;
    S.count = m.count;
    S.sceneMode = "3d";   // every mount opens on the globe
    S.generatedAt = m.generatedAt;
    S.clockOffsetMs = await clock;
    this.ids = m.ids;
    this.typeCodes = m.types;
    this.activeCodes = m.active;
    this.cats = m.cats || {};
    S.typeCounts = Object.fromEntries(TYPES.map((t) => [t, 0]));
    for (const c of this.typeCodes) S.typeCounts[TYPES[c]]++;
    this.widget.clock.currentTime = Cesium.JulianDate.fromDate(new Date(Date.now() + S.clockOffsetMs));

    this.points = this.widget.scene.primitives.add(new Cesium.PointPrimitiveCollection());
    const colours = [token(STATUS_TOKENS.inactive), token(STATUS_TOKENS.active)].map((c) => Cesium.Color.fromCssColorString(c));
    S.colours = { active: token(STATUS_TOKENS.active), inactive: token(STATUS_TOKENS.inactive) };
    const bySize = new Cesium.NearFarScalar(1.0e7, 1.2, 6.0e7, 0.7);   // metres from the camera -> size factor
    this.handles = Array.from(m.active, (a, i) => this.points.add({
      position: Cesium.Cartesian3.ZERO, show: false, pixelSize: DOT_PX, color: colours[a], outlineWidth: 0,
      scaleByDistance: bySize, id: i,   // id: the record index, for hover labels
    }));
    this.mask = new Uint8Array(this.typeCodes.length);
    this.colourIdx = new Uint8Array(this.typeCodes.length);   // the palette slot each point is drawn with
    this.buildPanel();
    try {
      const mod = await this.timebarModule;
      if (mod && !this.destroyed) this.timebar = new mod.TimeBar(this, S);
    } catch (e) { console.warn("SatTrack viewer: time bar not available:", String(e)); }
    if (!this.timebar) this.container.classList.remove("has-timebar");   // the status line keeps the time instead
    if (this.destroyed) return;

    // First positions: the two samples computed with "ready", then one sample ahead always in flight.
    const init = await ready;
    if (this.destroyed) return;
    S.engine = `worker-${init.engine}`;
    S.builtBeforeReady = init.built;   // records built before the first positions (D-042)
    S.failed = init.failed;
    this.mask = init.mask;
    S.matchCounts = init.counts;
    if (init.specError) console.warn("SatTrack viewer: filter spec rejected:", init.specError);
    this.workerReady = true;
    // A spec that changed while the worker was starting (the page's filters moved during load)
    if (JSON.stringify(S.filters) !== JSON.stringify(this.spec)) this.setFilters(S.filters);
    push(S.workerMs, init.first.ms / 2);
    [this.a, this.b] = init.first.dates.map((t, i) => ({ t, pos: init.first.positions[i] }));
    this.c = null;
    this.requestNext();
    this.recolour();
    this.apply(this.simTime());
    scene.requestRender();
    S.marks.firstPositions = performance.now();
    // The sky, the city lights and the Moon are pictures (about 0.2 to 3.4 MB): fetched only now, so they never hold
    // up the first positions or count against the start-up budget (D-042; tests/e2e/test_viewer.py)
    this.applyLook(true);
    this.stage(4);
    try {
      const mod = await this.selectionModule;
      if (mod && !this.destroyed) this.selection = new mod.Selection(this, S);
    } catch (e) { console.warn("SatTrack viewer: selection not available:", String(e)); }
    this.labels();
    if (this.live && this.playing) this.syncSpeed(); else this.retime("start");   // the time bar was used while the globe was loading
    S.firstPositionsMs = S.marks.firstPositions - S.marks.start;
    this.lastFrame = performance.now();
    this.widget.scene.preRender.addEventListener(() => this.frame());
    this.widget.scene.preRender.addEventListener(() => this.keepFlatOnMap());   // after frame(): Follow moves first
    this.controller = setInterval(() => { if (this.adapt(true)) this.retime("guard", undefined, false); }, 2000);
    this.statusTimer = setInterval(() => this.updateStatus(), 1000);
    S.ready = true;
    this.updateStatus();
    if (S.wantMode === "2d") this.setMode("2d");   // the Flat map tab was opened while the globe was loading
    if (this.selection) this.selection.fromHash();   // a shared link selects its object
    window.dispatchEvent(new Event("sattrack-filtered"));
  }

  simTime() { return this.Cesium.JulianDate.toDate(this.widget.clock.currentTime).getTime(); }

  // Day and night and the rim of air (pictures false: when the globe starts), then the sky, the city lights and the
  // Moon (pictures true: once the first positions are drawn)
  applyLook(pictures = true) {
    if (!this.widget || this.widget.isDestroyed()) return;
    const scene = this.widget.scene, globe = scene.globe, Cesium = this.Cesium;
    globe.enableLighting = true;
    // Cesium fades its night shading in with the camera's distance; these two make that fade the constant NIGHT_SHADE
    S.nightShade = NIGHT_SHADE;
    globe.lightingFadeOutDistance = -NIGHT_SHADE * 1e13;
    globe.lightingFadeInDistance = (1 - NIGHT_SHADE) * 1e13;
    if (pictures) try {
      if (!scene.skyBox || !this.skyFolder) {
        this.skyFolder = narrowScreen() ? "nasa-1k" : "nasa-2k";
        const face = (f) => `${SKY_URL}${this.skyFolder}/${f}.jpg`;
        scene.skyBox = new Cesium.SkyBox({ sources: {
          positiveX: face("px"), negativeX: face("mx"), positiveY: face("py"), negativeY: face("my"),
          positiveZ: face("pz"), negativeZ: face("mz") } });
        scene.skyBox.show = true;
      }
    } catch (e) { scene.skyBox = undefined; S.skyError = String(e); }
    S.skyShown = scene.skyBox ? "nasa" : "off";
    S.skyFolder = scene.skyBox ? this.skyFolder : null;
    // City lights: a layer seen on the night side only
    if (pictures) try {
      if (!this.lightsLayer) {
        const small = narrowScreen() || Cesium.ContextLimits.maximumTextureSize < 5400;
        S.lightsFile = LIGHTS_URL + (small ? "phone" : "wide") + ".png";
        this.lightsLayer = Cesium.ImageryLayer.fromProviderAsync(
          Cesium.SingleTileImageryProvider.fromUrl(S.lightsFile, { rectangle: Cesium.Rectangle.MAX_VALUE }),
          { dayAlpha: 0, nightAlpha: 1 });
        this.lightsLayer.errorEvent.addEventListener((e) => { S.lightsError = String(e); });
        this.lightsLayer.readyEvent.addEventListener(() => { S.lightsReady = true; scene.requestRender(); });
        scene.imageryLayers.add(this.lightsLayer);
        Object.assign(this.lightsLayer, LIGHTS_LOOK);   // after the add: every added layer is given the Earth's look
        // as bright on the darker night side as they were at a night shade of 0.75 (brightened by as much as it dimmed)
        this.lightsLayer.brightness = LIGHTS_LOOK.brightness * nightLevel(0.75) / nightLevel(NIGHT_SHADE);
      }
      S.lightsShown = true;
    } catch (e) { S.lightsError = String(e); }
    if (scene.sun) scene.sun.show = true;
    // The Moon in its true place (Cesium's own), drawn three times its true size so it can be seen (owner, 12 Dec 2026:
    // "x3 is better"); the unlit part glows faintly, so the disc can be found near new Moon
    try {
      if (pictures && !scene.moon) {
        const r = Cesium.Ellipsoid.MOON.radii;
        scene.moon = new Cesium.Moon({ textureUrl: SKY_URL + "moon.jpg", onlySunLighting: true,
                                       ellipsoid: new Cesium.Ellipsoid(r.x * 3, r.y * 3, r.z * 3) });
        try {
          scene.moon._ellipsoidPrimitive.material = new Cesium.Material({ fabric: {
            uniforms: { image: SKY_URL + "moon.jpg" },
            source: "czm_material czm_getMaterial(czm_materialInput materialInput) {\n" +
                    "  czm_material material = czm_getDefaultMaterial(materialInput);\n" +
                    "  vec3 c = texture(image, materialInput.st).rgb;\n" +
                    "  material.diffuse = c; material.emission = c * 0.22; material.alpha = 1.0;\n" +
                    "  return material;\n}" } });
        } catch (e) { S.moonError = String(e); }
      }
      if (scene.moon) scene.moon.show = true;
      // the soft rim (RIM_SHADER), on the globe only
      if (!this.rimStage) {
        this.rimStage = scene.postProcessStages.add(new Cesium.PostProcessStage({ name: "sattrack_rim", fragmentShader: RIM_SHADER,
          uniforms: {
            strength: () => (scene.mode === Cesium.SceneMode.SCENE3D ? 1 : 0),
            metresPerPixel: () => {
              const f = scene.camera.frustum, h = scene.canvas.clientHeight || 1;
              return f.fovy ? 2 * Cesium.Cartesian3.magnitude(scene.camera.positionWC) * Math.tan(f.fovy / 2) / h : 1e9;
            } } }));
      }
      if (scene.skyAtmosphere) scene.skyAtmosphere.show = false;
      S.rimStyle = "soft";
    } catch (e) { S.rimError = String(e); /* neither is needed for the globe to work */ }
    // The sky pictures arrive after this call: draw again a few times so they appear without a nudge
    [300, 1000, 2500, 5000].forEach((ms) => setTimeout(() => { if (this.widget && !this.widget.isDestroyed()) this.widget.scene.requestRender(); }, ms));
    scene.requestRender();
  }

  // "Colour by" (roadmap 3.13, D-072): a new choice from the panel recolours every point and redraws the key.
  setColourBy(mode) {
    S.colourBy = COLOUR_BY[mode] ? mode : "status";
    if (!this.handles || !this.workerReady) return;   // applied when the first positions arrive
    this.recolour();
    this.widget.scene.requestRender();
  }

  // The palette for the current choice: [{label, colour}] plus each object's slot in it (slot 255: never shown).
  // Counts are of the objects the filters show now; the pinned selection is drawn in its slot but not counted.
  palette() {
    const mode = COLOUR_BY[S.colourBy] ? S.colourBy : "status", def = COLOUR_BY[mode], n = this.typeCodes.length;
    const slotOf = new Uint8Array(n), mask = this.mask;
    let entries;
    if (mode === "status") {
      entries = [{ label: "Active", colour: token(STATUS_TOKENS.active) },
                 { label: "Inactive", colour: token(STATUS_TOKENS.inactive) }];
      for (let i = 0; i < n; i++) slotOf[i] = this.activeCodes[i] ? 0 : 1;
    } else if (mode === "type") {
      entries = def.values.map(([, label, t]) => ({ label, colour: token(t) }));
      const at = def.values.map(([v]) => TYPES.indexOf(v));
      for (let i = 0; i < n; i++) { const k = at.indexOf(this.typeCodes[i]); slotOf[i] = k < 0 ? 255 : k; }
    } else {
      const cat = this.cats[def.field] || { codes: new Uint16Array(n).fill(0xffff), names: [] };
      const byCode = new Map();   // name code -> slot
      if (def.ranked) {
        const counts = new Map();
        for (let i = 0; i < n; i++) {
          const c = cat.codes[i];
          if (mask[i] && c !== 0xffff) counts.set(c, (counts.get(c) || 0) + 1);
        }
        const top = [...counts.entries()].sort((x, y) => y[1] - x[1] || cat.names[x[0]].localeCompare(cat.names[y[0]]))
          .slice(0, RANKED);
        entries = top.map(([c], k) => { byCode.set(c, k); return { label: cat.names[c], colour: token(CAT[k]) }; });
        entries.push({ label: def.other, colour: token(CAT_OTHER) });
      } else {
        entries = def.values.map(([v, label, t], k) => {
          const c = cat.names.indexOf(v);
          if (c >= 0) byCode.set(c, k);
          return { label, colour: token(t) };
        });
        entries.push({ label: def.missing, colour: token(CAT_OTHER) });
      }
      const rest = entries.length - 1;
      for (let i = 0; i < n; i++) { const k = byCode.get(cat.codes[i]); slotOf[i] = k === undefined ? rest : k; }
    }
    const counts = new Array(entries.length).fill(0);
    for (let i = 0; i < n; i++) if (mask[i] && slotOf[i] !== 255) counts[slotOf[i]]++;
    entries.forEach((e, k) => { e.count = counts[k]; });
    return { mode, entries, slotOf };
  }

  recolour() {
    const C = this.Cesium, { mode, entries, slotOf } = this.palette();
    const colours = entries.map((e) => C.Color.fromCssColorString(e.colour));
    const fresh = this.colourMode !== mode || JSON.stringify(this.colourList) !== JSON.stringify(entries.map((e) => e.colour + e.label));
    for (let i = 0; i < this.handles.length; i++) {
      const k = slotOf[i];
      if (k === 255) continue;
      if (fresh || this.colourIdx[i] !== k) { this.handles[i].color = colours[k]; this.colourIdx[i] = k; }
    }
    this.colourMode = mode;
    this.colourList = entries.map((e) => e.colour + e.label);
    S.legend = { mode, entries: entries.map(({ label, colour, count }) => ({ label, colour, count })) };
    this.drawKey(mode, entries);
  }

  // The colour key (owner, 4 Dec 2026: on the globe and in the panel's Colour tab). Rows with no objects shown are
  // left out, except the first so the key is never empty. Text by textContent only.
  drawKey(mode, entries) {
    const rows = entries.filter((e, k) => e.count > 0 || k === 0);
    const fill = (box, heading) => {
      if (!box) return;
      box.replaceChildren();
      if (heading) {
        const title = el("button", "st-key-title");
        title.type = "button"; title.id = "sattrack-key-toggle"; title.title = "Show or hide the colour key";
        const words = el("span");
        words.append(el("span", "st-key-by", "Coloured by "), document.createTextNode(COLOUR_BY[mode].title));
        title.append(words);
        box.append(title);
      }
      for (const e of rows) {
        const row = el("div", "st-key-row"), sw = el("span", "st-key-swatch");
        sw.style.background = e.colour;
        row.append(sw, el("span", "st-key-label", e.label), el("span", "st-key-count", e.count.toLocaleString("en-GB")));
        box.append(row);
      }
    };
    const { source, short } = COLOUR_BY[mode];
    for (const [box, heading] of [[this.keyEl, true], [document.getElementById("colour-key"), false]]) {
      fill(box, heading);
      if (box && source) box.append(el("div", "st-key-source", source));
      // phones show the globe's key compact (owner, 5 Dec 2026: option A), with the source in a few words
      if (box && short && heading) box.append(el("div", "st-key-source-short", short));
    }
    if (this.keyEl) {
      const phone = window.matchMedia && window.matchMedia("(max-width: 767.98px)").matches;
      const folded = this.keyFolded === undefined || this.keyMode !== mode ? phone && rows.length > 1 : this.keyFolded;
      this.keyEl.classList.toggle("is-single", rows.length === 1);
      this.keyFolded = folded; this.keyMode = mode;
      this.keyEl.classList.toggle("is-folded", folded);
      const t = this.keyEl.querySelector(".st-key-title");
      if (t) t.setAttribute("aria-expanded", String(!folded));
      S.keyFolded = folded;
    }
  }

  async sample(ms) {
    const r = await this.call({ type: "compute", dates: [ms] });
    push(S.workerMs, r.ms);
    return { t: ms, pos: r.positions[0] };
  }

  requestNext() {
    const nt = this.b.t + this.step * 1000, gen = this.gen;
    this.sample(nt).then((r) => { if (gen === this.gen) this.c = r; }).catch((e) => this.fail(e));
  }

  frame() {
    const now = performance.now();
    push(S.frameMs, now - this.lastFrame);
    if (now - this.lastFrame < BUSY_FRAME_MS) push(S.busyFrameMs, now - this.lastFrame);
    this.lastFrame = now;
    let t = this.simTime();
    this.frames++;
    // Playing forward stops at the end of the time bar's range (never reached at 1x on the wall clock)
    if (!this.live && this.playing && t - this.wallNow() > TIME_RANGE_MS) {
      this.playing = false; this.atEnd = true;
      this.retime("end", t = this.wallNow() + TIME_RANGE_MS);
    }
    while (t >= this.b.t && this.c) { this.a = this.b; this.b = this.c; this.c = null; this.requestNext(); }
    // A time jump outside the samples (e.g. the tab was hidden): resample around the new time.
    if (!this.resyncing && (t < this.a.t || t > this.b.t + 2 * this.step * 1000)) this.resync(t);
    // Drawn past the newest sample: the dots are held there until the worker catches up (the keep-up guard's signal)
    if (t > this.b.t) { this.starved++; S.starvedFrames = (S.starvedFrames || 0) + 1; }
    const t1 = performance.now();
    this.apply(t);
    if (this.selection) this.selection.frame(t);
    if (this.hoverLines && this.hoverLines.length && !this.hoverFlat) this.earthTurn(t - this.hoverT0, this.hoverLines.modelMatrix);
    push(S.applyMs, performance.now() - t1);
  }

  async resync(t) {
    this.resyncing = true;
    const gen = ++this.gen;   // samples requested before this belong to the old window
    S.resyncs = (S.resyncs || 0) + 1;
    try {
      const t0 = Math.floor(t / 1000) * 1000;
      const [a, b] = await Promise.all([this.sample(t0), this.sample(t0 + this.step * 1000)]);
      if (gen !== this.gen) return;
      this.a = a; this.b = b; this.c = null; this.requestNext();
    } catch (e) { this.fail(e); } finally { if (gen === this.gen) this.resyncing = false; }
  }

  // ---- time (D-065) ----------------------------------------------------------------------------------------------
  // Cesium's clock stays the one clock everything reads (simTime()). "Live" means it is on the wall clock (this
  // device's, corrected by the server's Date header) at 1x; pausing, a play speed or a jump leaves live, and only
  // goLive() returns to it.
  wallNow() { return Date.now() + S.clockOffsetMs; }

  setClock(ms) { this.widget.clock.currentTime = this.Cesium.JulianDate.fromDate(new Date(ms)); }

  // rate: the play speed kept; wanted: the speed asked for (higher when the keep-up guard has lowered it)
  timeState() {
    const ms = this.simTime();
    return { ms, offsetMs: ms - this.wallNow(), rate: this.speed, wanted: this.rateWanted, playing: this.playing,
             live: this.live, settled: !this.fetching && !this.resyncing && !this.retiming };
  }

  // A line drawn in the Earth-fixed frame of one moment (an orbit: an ellipse fixed among the stars) is turned by the
  // Earth's rotation since then, so it stays under its satellite between redraws at any play speed. Writes the
  // rotation for dtMs into a Matrix4 (a PolylineCollection's modelMatrix).
  earthTurn(dtMs, result) {
    const C = this.Cesium, m3 = this.turnScratch || (this.turnScratch = new C.Matrix3());
    C.Matrix3.fromRotationZ(-EARTH_RAD_PER_S * dtMs / 1000, m3);
    return C.Matrix4.fromRotationTranslation(m3, C.Cartesian3.ZERO, result);
  }

  // What follows the clock's speed: how often the card's live values refresh, and Follow (selection.js)
  syncSpeed() {
    if (!this.selection) return;
    this.selection.setTickMs(this.playing && this.speed > 1 ? 250 : 1000);
    this.selection.speedChanged(this.speed);
  }

  // Every change of time, play state or speed ends here. The sample spacing follows the speed (adapt()), so the
  // samples are fetched again around the time shown, at the new spacing:
  // - slower, paused or moved: the clock changes at once and the dots are exact again as soon as the samples arrive
  //   (paused or at 1x they are a second apart, not the two minutes of 1000x);
  // - faster, or starting to play fast: the clock takes the new speed only once the wider-spaced samples are in, so
  //   the dots never run past the last sample and hold there.
  // ms: a new time to show. readapt: false when adapt() has just run (the guard's own change).
  retime(why, ms, readapt = true) {
    if (!this.widget) return;
    if (readapt) this.adapt(false);
    const clock = this.widget.clock, token = this.retimeToken = {};
    const run = this.playing, speed = this.speed;
    const faster = run && speed > 1 && (speed > clock.multiplier || !clock.shouldAnimate);
    if (!faster) { clock.shouldAnimate = run; clock.multiplier = speed; }
    if (ms !== undefined) this.setClock(ms);
    this.skipFeedback = true;   // frames drawn while fresh samples arrive are not the guard's signal
    this.syncSpeed();
    if (this.selection) this.selection.tick();
    this.widget.scene.requestRender();
    window.dispatchEvent(new CustomEvent("sattrack-time", { detail: why }));
    this.retiming = true;
    this.refetch().then(() => {
      if (this.retimeToken !== token || this.destroyed) return;
      this.retiming = false;
      if (faster) { clock.shouldAnimate = run; clock.multiplier = speed; }
      this.widget.scene.requestRender();
    });
  }

  goLive() {
    this.clearHoverOrbit();
    this.rateWanted = 1; this.capSteps = 0;
    this.playing = true; this.live = true; this.atEnd = false;
    this.retime("live", this.wallNow());
  }

  setPlaying(on) {
    // Play at the end of the range has nowhere to go: start again from now
    if (on && this.atEnd) { this.goLive(); return; }
    this.playing = !!on;
    this.live = false;
    this.retime(on ? "play" : "pause");
  }

  setRate(rate) {
    if (!TIME_RATES.includes(rate)) return;
    this.rateWanted = rate; this.capSteps = 0;   // adapt() makes it the speed kept, or lowers it to what can be kept
    if (rate !== 1) this.live = false;
    this.retime("rate");
  }

  // Show another time, kept inside the range around now. Leaves live.
  seek(ms) {
    const now = this.wallNow();
    this.live = false; this.atEnd = false;
    this.clearHoverOrbit();
    this.retime("seek", Math.min(now + TIME_RANGE_MS, Math.max(now - TIME_RANGE_MS, ms)));
  }

  // Fetch samples around the time shown, at the current spacing, and draw. Requests that arrive while one is being
  // fetched (dragging the slider) collapse into one more fetch at the latest time; the globe is drawn even while
  // paused. Resolves when the samples for the latest request are in.
  refetch() {
    this.fetchWanted = true;
    if (!this.a) return Promise.resolve();   // before the first positions: start() fetches around the clock's time
    if (!this.fetching) {
      this.fetching = (async () => {
        try {
          while (this.fetchWanted && !this.destroyed) {
            this.fetchWanted = false;
            await this.resync(this.simTime());
            if (this.destroyed) return;
            this.apply(this.simTime());
            if (this.selection) this.selection.frame(this.simTime());
            this.widget.scene.requestRender();
          }
        } finally { this.fetching = null; }
      })();
    }
    return this.fetching;
  }

  // A pinned object the filters hide has no positions in the current samples: fetch a fresh pair so it shows at once.
  async resyncIfHidden(index) {
    if (this.mask[index] || !this.a) return;
    await this.resync(this.simTime());
    this.apply(this.simTime());
    this.widget.scene.requestRender();
  }

  // Interpolate between samples a and b and move the points (metres). Objects outside the filter mask (except the
  // pinned selection), and failed objects (NaN in either sample), are hidden.
  apply(t) {
    const { a, b, handles, mask } = this, pinned = this.pinned;
    const f = b.t > a.t ? Math.min(1, Math.max(0, (t - a.t) / (b.t - a.t))) : 0;
    const scratch = this.scratch || (this.scratch = new this.Cesium.Cartesian3());
    // Samples far apart (fast play, D-065): keep each dot at its interpolated distance from the Earth's centre
    const curved = b.t - a.t > CURVED_MS, ra = curved ? radii(a) : null, rb = curved ? radii(b) : null;
    let shown = 0, bad = 0;
    for (let i = 0; i < handles.length; i++) {
      const h = handles[i];
      if ((!mask[i] || this.solo) && i !== pinned) { if (h.show) h.show = false; continue; }   // solo: the card's "Only this" (D-079)
      const j = 3 * i;
      let x = a.pos[j] + (b.pos[j] - a.pos[j]) * f, y = a.pos[j + 1] + (b.pos[j + 1] - a.pos[j + 1]) * f,
          z = a.pos[j + 2] + (b.pos[j + 2] - a.pos[j + 2]) * f;
      if (!(Number.isFinite(x) && Number.isFinite(y) && Number.isFinite(z))) { if (h.show) h.show = false; bad++; continue; }
      if (curved) {
        const n = Math.sqrt(x * x + y * y + z * z), k = n > 0 ? (ra[i] + (rb[i] - ra[i]) * f) / n : 1;
        x *= k; y *= k; z *= k;
      }
      scratch.x = x * 1000; scratch.y = y * 1000; scratch.z = z * 1000;
      h.position = scratch;   // the setter copies
      if (!h.show) h.show = true;
      shown++;
    }
    S.shownCount = shown;
    S.hiddenFailed = bad;
  }

  // Step controller (D-015): one worker pass may use at most a quarter of the wall time between samples, never more
  // often than once a wall second at 1x; slow frames (below 20 fps) double the interval. Snapped up to STEPS.
  // Runs every 2 s (fromTimer) and at every change of time or speed.
  adapt(fromTimer) {
    // Frame times only from continuous drawing (a gesture or fast play): between draws the globe idles (D-052)
    const w = avg(S.workerMs.slice(-5)), frame = avg(S.busyFrameMs.slice(-60));
    // Keep-up guard (D-065): the dots move smoothly only while a worker pass takes less wall time than one sample
    // spacing lasts. The longest spacing is MAX_STEP_S, so the fastest speed this device can keep is
    // MAX_STEP_S / (KEEP_UP x the pass time); a speed asked for above that is lowered to the next one down the
    // ladder, and lowered again if frames are still being drawn past the newest sample. It goes back up when there
    // is room to spare, and at once when a speed is chosen again. Returns true when the speed kept changed.
    const before = this.speed;
    if (fromTimer) {
      const frames = this.frames, starved = this.starved;
      this.frames = this.starved = 0;
      if (this.skipFeedback) this.skipFeedback = false;
      else if (this.playing && before > 1 && frames >= 10 && starved / frames > STARVED_SHARE
               && this.capSteps < SPEED_LADDER.length) this.capSteps++;
    }
    const sustainable = w > 0 ? (MAX_STEP_S * 1000) / (KEEP_UP * w) : Infinity;
    const rung = (limit) => Math.max(0, SPEED_LADDER.filter((r) => r <= limit).length - 1 - this.capSteps);
    let speed = SPEED_LADDER[rung(Math.min(this.rateWanted, sustainable))];
    if (fromTimer && speed > before && before < this.rateWanted) {   // going back up on its own: only with room
      speed = Math.max(before, SPEED_LADDER[rung(Math.min(this.rateWanted, sustainable / RAISE_MARGIN))]);
    }
    this.speed = speed;
    S.speedLimited = speed < this.rateWanted ? { wanted: this.rateWanted, actual: speed } : null;
    // Above 1x: up to four passes a wall second, and the longer spacings. Paused, the spacing is 1x's: exact dots.
    const running = this.playing ? speed : 1, fast = running > 1;
    let wallS = Math.max(fast ? 0.25 : 1, (4 * w) / 1000);
    if (frame > 50) wallS *= 2;
    const want = running * wallS;
    const steps = fast ? STEPS.concat(FAST_STEPS) : STEPS;
    const step = steps.find((s) => s >= want) || steps[steps.length - 1];
    if (step !== this.step) { this.step = S.step = step; }
    // D-027: suggest switching debris off when junk mode runs below 20 fps for 5 s; never do it automatically.
    const slow = (S.matchCounts.DEBRIS || 0) > 0 && S.busyFrameMs.length > 60 && avg(S.busyFrameMs.slice(-150)) > 50;
    this.showHints(slow);
    return speed !== before;
  }

  // The status box's notes: a slow device, a play speed lowered by the keep-up guard, Follow released at high speed
  showHints(slow) {
    if (slow !== undefined) this.slowHint = slow;
    const L = S.speedLimited, notes = [];
    if (this.slowHint) notes.push("Running slowly: switching debris off makes the globe smoother.");
    if (L) notes.push(`Playing at ${L.actual}×, not ${L.wanted}×: the fastest this device can keep smooth.`);
    if (this.selection && this.selection.followNote) notes.push(this.selection.followNote);
    S.hint = notes.length ? notes.join(" ") : null;
    if (this.hintEl) this.hintEl.textContent = S.hint || "";
  }

  // A new filter spec from the page (roadmap 3.3a): the worker re-masks its records (no reload, same worker), then
  // the points are resampled at once so newly shown objects don't wait a step.
  async setFilters(spec) {
    S.filters = spec;
    if (!this.workerReady) return;   // the spec is picked up when the worker is ready
    this.capSteps = 0;   // a different number of objects: the keep-up guard starts again from the pass time
    const gen = this.filterGen = (this.filterGen || 0) + 1;
    const t0 = S.filterReceivedAt = performance.now();
    try {
      const r = await this.call({ type: "filter", spec });
      if (gen !== this.filterGen || this.destroyed) return;   // a newer spec is on its way
      const t1 = performance.now();
      this.spec = spec;
      this.mask = r.mask;
      S.matchCounts = r.counts;
      this.recolour();   // the key's counts, and the six largest owners or constellations, follow the filters
      this.apply(this.simTime());
      const main = performance.now() - t1;
      // Newly shown objects get positions from a fresh pair of samples; the change counts as applied once they have them.
      if (this.a) await this.resync(this.simTime());
      if (gen !== this.filterGen || this.destroyed) return;
      this.apply(this.simTime());   // show them now rather than on the next frame
      this.widget.scene.requestRender();
      const t2 = performance.now();
      push(S.filterMs, t2 - t0);
      push(S.filterMainMs, main);
      S.filterAppliedAt = t2;
      S.filterChanges++;
      window.dispatchEvent(new Event("sattrack-filtered"));   // the search list follows the filters (3.4, option 3)
    } catch (e) { console.warn("SatTrack viewer: filter not applied:", String(e)); }
  }

  // Hover labels (D-052, pulled forward from roadmap 3.4's first tier): pointing at a dot shows its name, SATCAT
  // number, type, status, orbit class and launch year; on a touch screen a tap shows it and a tap elsewhere hides it.
  // Picking is throttled (one pick per 100 ms) and skipped while dragging; the label hides when the camera moves.
  // The details come from the worker's records; every string goes in with textContent.
  labels() {
    const Cesium = this.Cesium, scene = this.widget.scene;
    const label = this.labelEl = el("div", "sattrack-viewer-label");
    label.hidden = true;
    label.setAttribute("role", "status");
    this.container.append(label);
    const handler = this.handler = new Cesium.ScreenSpaceEventHandler(scene.canvas);
    let pending = null, timer = null, dragging = false, shownIndex = null;
    const hide = () => { label.hidden = true; shownIndex = null; S.label = null; this.clearHoverOrbit(); };
    const show = async (pos) => {
      const picked = scene.pick(pos);
      const i = picked && picked.collection === this.points && Number.isInteger(picked.id) ? picked.id : null;
      if (i === null || !(this.mask[i] || i === this.pinned)) { hide(); return; }
      if (i === shownIndex) { place(pos); return; }
      shownIndex = i;
      const info = await this.call({ type: "info", index: i });
      if (shownIndex !== i || this.destroyed) return;
      const r = info.record;
      label.textContent = "";
      const name = r.object_name === "TBA - TO BE ASSIGNED"   // Space-Track's "not yet named"
        ? `Not yet named${r.object_id ? ` (${r.object_id})` : ""}` : (r.object_name || "(no name)");
      label.append(el("strong", null, name),
                   el("div", null, [`SATCAT ${r.satcat_id}`, TYPE_LABEL[r.object_type] || "Unknown type",
                                    r.operational_status].filter(Boolean).join(" · ")),
                   el("div", null, [r.orbit_class, r.launch_year ? `launched ${r.launch_year}` : null,
                                    r.owner_country].filter(Boolean).join(" · ")));
      label.hidden = false;
      place(pos);
      S.label = { satcat_id: r.satcat_id, object_name: r.object_name };
      this.hoverOrbit(i, r.satcat_id);
    };
    // The label stays inside the globe's own canvas: never over the time bar or the credits beneath it
    const place = (pos) => {
      const w = this.container.clientWidth, h = scene.canvas.clientHeight;
      label.style.left = `${Math.min(pos.x + 12, w - 220)}px`;
      label.style.top = `${Math.max(Math.min(pos.y - 12, h - (label.offsetHeight || 64) - 4), 4)}px`;
    };
    // Leaving the globe (for the time bar, the card, or off the page) ends the hover: no label or hover orbit lingers
    scene.canvas.addEventListener("pointerleave", () => { pending = null; hide(); });
    handler.setInputAction(() => { dragging = true; hide(); }, Cesium.ScreenSpaceEventType.LEFT_DOWN);
    handler.setInputAction(() => { dragging = false; }, Cesium.ScreenSpaceEventType.LEFT_UP);
    handler.setInputAction((m) => {
      if (dragging) return;
      pending = m.endPosition;
      if (timer) return;
      timer = setTimeout(() => { timer = null; if (pending) show(pending).catch(hide); }, 100);
    }, Cesium.ScreenSpaceEventType.MOUSE_MOVE);
    // A click or tap on a dot selects it (roadmap 3.4); the panel then shows what the label would
    handler.setInputAction((c) => {
      const picked = scene.pick(c.position);
      const i = picked && picked.collection === this.points && Number.isInteger(picked.id) ? picked.id : null;
      hide();
      if (i !== null && (this.mask[i] || i === this.pinned) && this.selection) this.selection.select(i);
    }, Cesium.ScreenSpaceEventType.LEFT_CLICK);
    scene.camera.moveStart.addEventListener(hide);
    // For the browser tests: point at a canvas position; where an object is on the canvas (null if not shown)
    S.pointAt = (x, y) => show(new Cesium.Cartesian2(x, y));
    S.screenOf = (satcatId) => {
      const i = Array.prototype.indexOf.call(this.ids, satcatId);
      if (i < 0 || !this.mask[i] || !this.handles[i].show) return null;
      const w = Cesium.SceneTransforms.worldToWindowCoordinates(scene, this.handles[i].position);
      return w ? { x: w.x, y: w.y } : null;
    };
  }

  // Orbit on hover (roadmap 3.16; owner, 28 Nov 2026): resting the pointer on a dot for HOVER_ORBIT_MS draws its
  // orbit (one period, as the selection's Orbit toggle draws it) as a thin muted line, until the pointer leaves
  // or the camera moves. Only where there is a pointer that can hover: on touch screens a tap selects, and
  // the card's Orbit toggle draws it. Not drawn for the selected object while its own orbit is on.
  hoverOrbit(index, satcatId) {
    this.clearHoverOrbit();
    if (window.matchMedia && window.matchMedia("(hover: none)").matches) return;
    const sel = this.selection;
    if (sel && sel.index === index && sel.toggles.orbit) return;
    const token = this.hoverToken = {};
    this.hoverTimer = setTimeout(async () => {
      try {
        const t0 = this.simTime();
        // D-079: on the flat map the line is the ground track (the path over the map), not the orbit's ellipse
        const flat = S.sceneMode === "2d";
        const r = await this.call({ type: "track", index, ms: t0, kind: flat ? "ground" : "orbit" });
        if (this.hoverToken !== token || this.destroyed) return;   // the pointer moved on meanwhile
        const C = this.Cesium, pos = r.positions, pts = [];
        if (flat) for (let k = 0; k + 1 < pos.length; k += 2) pts.push(C.Cartesian3.fromDegrees(pos[k], pos[k + 1], 10000));
        else for (let k = 0; k + 2 < pos.length; k += 3) pts.push(new C.Cartesian3(pos[k] * 1000, pos[k + 1] * 1000, pos[k + 2] * 1000));
        if (pts.length < 2) return;
        if (!this.hoverLines) this.hoverLines = this.widget.scene.primitives.add(new C.PolylineCollection());
        const colour = C.Color.fromCssColorString(token2("--st-fg", "#dfe7f2")).withAlpha(0.55);
        this.hoverLines.add({ positions: pts, width: 1, material: C.Material.fromType("Color", { color: colour }) });
        // drawn in the Earth-fixed frame of t0; frame() turns it with the Earth while time runs (D-065)
        this.hoverT0 = t0;
        this.hoverFlat = flat;
        if (flat) C.Matrix4.clone(C.Matrix4.IDENTITY, this.hoverLines.modelMatrix);
        else this.earthTurn(this.simTime() - t0, this.hoverLines.modelMatrix);
        S.hoverOrbit = { satcat_id: satcatId, points: pts.length, kind: flat ? "ground" : "orbit" };
        this.widget.scene.requestRender();
      } catch (e) { /* no orbit for this object */ }
    }, HOVER_ORBIT_MS);
  }

  clearHoverOrbit() {
    clearTimeout(this.hoverTimer);
    this.hoverToken = null;
    if (this.hoverLines && this.hoverLines.length) { this.hoverLines.removeAll(); this.widget.scene.requestRender(); }
    S.hoverOrbit = null;
  }

  // The overlay keeps the status line, the slow-device hint and the credits; the type switches are in the page's
  // filter panel since roadmap 3.3a.
  buildPanel() {
    const panel = el("div", "sattrack-viewer-panel");
    panel.setAttribute("aria-label", "Globe status");
    this.statusEl = el("div", "sattrack-viewer-status", "Loading…");
    this.hintEl = el("div", "sattrack-viewer-hint");
    // Sources (owner's pick, round 12, 13 Dec 2026: option B): an (i) button in the view strip, beside Reset view and
    // Full screen, opens the credits; a sheet from the bottom on phones, a popover under the strip on a laptop. The
    // Space-Track citation and the conjunction caution come first; the page under the globe repeats them.
    const credits = this.buildSources();
    // The status line shows only when it has something to say (a slow device, a failed load); the count is in the
    // page header and the colour key (owner, 6 Dec 2026, D-079)
    panel.append(this.statusEl, this.hintEl);
    // The map tools (owner, 6 Dec 2026, D-079: as little as possible on the map itself): zoom (owner, 28 Nov 2026),
    // Reset view (back to the opening view; stops Follow, keeps the selection), Full screen and, while in it, the
    // filter drawer. They sit at the end of the view tabs' row, Globe | Flat map | List, which full screen keeps.
    const tabTools = this.tabToolsEl = el("li", "nav-item sattrack-tabtools");
    tabTools.setAttribute("role", "group"); tabTools.setAttribute("aria-label", "Map tools");
    const tool = (id, icons, label, onClick, extra = "") => {
      const b = el("button", `sattrack-tabtool ${extra}`.trim());
      b.type = "button"; b.id = id; b.title = label; b.setAttribute("aria-label", label);
      for (const icon of icons) b.append(drawIcon(icon));
      b.addEventListener("click", onClick);
      tabTools.append(b);
      return b;
    };
    const filters = this.filtersEl = tool("sattrack-filters-drawer", [ICON.filter], "Filters",
      () => this.setFilterDrawer(!document.body.classList.contains("st-filters-open")), "sattrack-viewer-filters");
    filters.append(el("span", "sattrack-tabtool-text", "Filters"));
    filters.setAttribute("aria-expanded", "false");
    tool("sattrack-zoom-in", [ICON.plus], "Zoom in", () => this.zoom(1));
    tool("sattrack-zoom-out", [ICON.minus], "Zoom out", () => this.zoom(-1));
    tabTools.append(el("span", "sattrack-tabtools-sep"));
    tool("sattrack-reset-view", [ICON.home], "Reset view", () => this.resetView());
    const full = this.fullEl = tool("sattrack-fullscreen", [ICON.full, ICON.exit], "Full screen",
      () => this.setFullWindow(!document.body.classList.contains("st-fullwindow")));
    full.setAttribute("aria-pressed", "false");
    const info = this.sourcesBtn = tool("sattrack-sources-btn", [ICON.info], "Sources and credits",
      () => this.setSources(this.sourcesEl.hidden));
    info.setAttribute("aria-haspopup", "dialog"); info.setAttribute("aria-expanded", "false");
    info.setAttribute("aria-controls", "sattrack-sources");
    this.attachTabTools();
    // The colour key (roadmap 3.13): bottom left, above the time bar
    this.keyEl = el("div", "sattrack-viewer-key st-key");
    this.keyEl.id = "sattrack-key";
    this.keyEl.setAttribute("aria-label", "Colour key");
    // The key's title folds it to one line and opens it again (look refresh). Folded to start with on a phone when
    // it has more than one row (drawKey), so a long key never takes the view.
    this.keyEl.addEventListener("click", (e) => {
      if (!e.target.closest(".st-key-title")) return;
      this.keyFolded = !this.keyEl.classList.contains("is-folded");
      this.keyEl.classList.toggle("is-folded", this.keyFolded);
      const t = this.keyEl.querySelector(".st-key-title");
      if (t) t.setAttribute("aria-expanded", String(!this.keyFolded));
      S.keyFolded = this.keyFolded;
    });
    // One column down the left edge (status box, zoom, key at the foot): they stack, never overlap (viewer.css)
    const corner = el("div", "sattrack-viewer-corner");
    corner.append(panel, this.keyEl);
    this.container.append(corner, ...credits);
    this.onKey = (e) => {
      if (e.key !== "Escape" || !document.body.classList.contains("st-fullwindow")) return;
      if (document.body.classList.contains("st-filters-open")) this.setFilterDrawer(false);
      else this.setFullWindow(false);
    };
    document.addEventListener("keydown", this.onKey);
    // Leaving the browser's full screen (Esc, F11, the browser's own control) leaves the full window too
    this.onFullscreen = () => {
      const inFull = document.body.classList.contains("st-fullwindow");
      // Our own exit reports late: if the visitor has gone back in by then, it must not undo that
      if (!document.fullscreenElement && this.leavingFullscreen) { this.leavingFullscreen = false; return; }
      if (!document.fullscreenElement && this.usedFullscreen && inFull) this.setFullWindow(false);
      // the browser finished entering after the visitor had already left: leave its full screen too
      else if (document.fullscreenElement && !inFull) document.exitFullscreen().catch(() => {});
    };
    document.addEventListener("fullscreenchange", this.onFullscreen);
  }

  // The Sources sheet (phones) or popover (laptop): the credit lines grouped Data / Globe, sky and software / Note
  buildSources() {
    const line = ([before, name, href, after], id) => {
      const p = el("p");
      if (id) p.id = id;
      p.append(document.createTextNode(before));
      if (name) {
        const a = el("a", null, name);
        a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer";
        p.append(a, document.createTextNode(after));
      }
      return p;
    };
    const group = (title, lines) => {
      const g = el("div", "sattrack-sources-group");
      g.append(el("h3", null, title), ...lines);
      return g;
    };
    const box = this.sourcesEl = el("div", "sattrack-sources");
    box.id = "sattrack-sources"; box.hidden = true;
    box.setAttribute("role", "dialog"); box.setAttribute("aria-labelledby", "sattrack-sources-title");
    const head = el("div", "sattrack-sources-head");
    const title = el("h2", null, "Sources");
    title.id = "sattrack-sources-title"; title.tabIndex = -1;
    const close = el("button", "st-icon-btn st-icon-btn-close");
    close.type = "button"; close.id = "sattrack-sources-close"; close.title = "Close"; close.setAttribute("aria-label", "Close Sources");
    close.addEventListener("click", () => this.setSources(false));
    head.append(el("span", "sattrack-sources-grab"), title, close);
    const lights = this.lightsNoteEl = line(LIGHTS_CREDIT, "sattrack-lights-credit");
    const body = el("div", "sattrack-sources-body");
    body.append(
      group("Data", [line(CREDITS[0]), line(CREDITS[1])]),
      group("Globe, sky and software", [line(CREDITS[2]), line(CREDITS[3]), line(CREDITS[4]),
        line(SKY_CREDIT, "sattrack-sky-credit"), lights]),
      group("Note", [line(["The Moon is drawn three times its true size so it can be seen.", null, null, ""], "sattrack-moon-note")]));
    const more = el("p", "sattrack-sources-more", "Every source with its licence and dates: ");
    const page = el("a", null, "the Sources page");
    page.href = "/sources";
    more.append(page, document.createTextNode("."));
    body.append(more);
    box.append(head, body);
    this.sourcesScrim = el("div", "sattrack-sources-scrim");
    this.sourcesScrim.hidden = true;
    this.sourcesScrim.addEventListener("click", () => this.setSources(false));
    // Esc closes it first (before full screen's own Esc); a press anywhere outside closes it
    this.onSourcesKey = (e) => {
      if (e.key !== "Escape" || box.hidden) return;
      e.stopImmediatePropagation(); e.preventDefault();
      this.setSources(false, true);
    };
    document.addEventListener("keydown", this.onSourcesKey, true);
    this.onSourcesDown = (e) => {
      if (box.hidden || box.contains(e.target) || (this.sourcesBtn && this.sourcesBtn.contains(e.target))) return;
      this.setSources(false);
    };
    document.addEventListener("pointerdown", this.onSourcesDown, true);
    return [this.sourcesScrim, box];
  }

  setSources(open, refocus = !open) {
    const box = this.sourcesEl;
    if (!box || open === !box.hidden) return;
    box.hidden = !open; this.sourcesScrim.hidden = !open;
    if (this.sourcesBtn) this.sourcesBtn.setAttribute("aria-expanded", String(open));
    S.sourcesOpen = open;
    if (open) box.querySelector("h2").focus({ preventScroll: true });
    else if (refocus && this.sourcesBtn && this.sourcesBtn.offsetParent) this.sourcesBtn.focus({ preventScroll: true });
  }

  // One press moves the camera 40% of its height in or out, so a step feels the same near and far
  zoom(dir) {
    if (!this.widget) return;
    const camera = this.widget.scene.camera;
    const flat = S.sceneMode === "2d";   // a flat map zooms by its width, not a height
    const h = Math.max(flat ? camera.getMagnitude() : camera.positionCartographic.height, 1000);
    if (dir > 0) camera.zoomIn(h * 0.4); else camera.zoomOut(h * 0.4 / 0.6);
    this.widget.scene.requestRender();
  }

  // The tools go at the end of the view tabs' row (D-079). Dash re-renders that row when a tab changes, so this is
  // checked again every second (updateStatus); without the row (never on the tracker) they sit on the map's corner.
  attachTabTools() {
    const el2 = this.tabToolsEl;
    if (!el2) return;
    const tabs = document.getElementById("sat-viz-tabs");
    const row = tabs && (tabs.classList.contains("nav") ? tabs : tabs.querySelector(".nav"));
    if (row) { if (el2.parentNode !== row || el2 !== row.lastElementChild) row.append(el2); }
    else if (!el2.isConnected) this.container.append(el2);
  }

  // Morph between the globe and the flat map (D-079). Follow differs between the two, so it goes off first; the
  // scene draws every frame while it morphs, then on demand again.
  setMode(mode) {
    if (!this.widget || mode === (S.sceneMode || "3d")) return;
    const scene = this.widget.scene;
    if (this.selection && this.selection.toggles.follow) this.selection.toggle("follow");
    scene.camera.lookAtTransform(this.Cesium.Matrix4.IDENTITY);
    scene.requestRenderMode = false;
    const done = scene.morphComplete.addEventListener(() => {
      done();
      this.homeView(0);
      scene.requestRenderMode = true;
      S.morphing = false;
      scene.requestRender();
    });
    if (mode === "2d") scene.morphTo2D(1); else scene.morphTo3D(1);
    S.sceneMode = mode;
    S.morphing = true;
    this.container.dataset.mode = mode;
    this.clearHoverOrbit();
    if (this.selection) this.selection.modeChanged(mode);
  }

  // The flat map opens filling the viewer from top to bottom (owner, 6 Dec 2026: no black band past the poles on a
  // phone) and can be zoomed out until the whole world is in view ("you cant zoom out in 2d view", same day). While it
  // is taller than the viewer it can't slide past the top or bottom edge; once shorter, it stays centred. Sideways it
  // scrolls round the world without end.
  // When the viewer changes size (full screen in or out, a phone turned round) the flat map is fitted again to fill
  // the height, as when it first opens, staying on the same longitude (owner, 13 Dec 2026: black bands after going
  // full screen). Zooming out to the whole world afterwards still works (6 Dec).
  keepFlatOnMap() {
    if (S.sceneMode !== "2d" || S.morphing) { this.flatSize = null; return; }
    const C = this.Cesium, scene = this.widget.scene, cam = scene.camera, f = cam.frustum;
    if (!(f.top > f.bottom) || !(f.right > f.left)) return;
    const proj = scene.mapProjection;
    const size = `${scene.canvas.clientWidth}x${scene.canvas.clientHeight}`;
    if (this.flatSize && this.flatSize !== size) {
      const fill = proj.project(new C.Cartographic(0, Math.PI / 2)).y, k = fill / ((f.top - f.bottom) / 2);
      f.left *= k; f.right *= k; f.top *= k; f.bottom *= k;
      cam.position.y = 0;
      S.flatRefits = (S.flatRefits || 0) + 1;
    }
    this.flatSize = size;
    const maxY = this.flatMaxY || (this.flatMaxY = proj.project(new C.Cartographic(0, Math.PI / 2)).y);
    const maxX = this.flatMaxX || (this.flatMaxX = proj.project(new C.Cartographic(Math.PI, 0)).x);
    let half = (f.top - f.bottom) / 2;
    const aspect = (f.right - f.left) / (f.top - f.bottom);
    const widest = Math.max(maxY, maxX / aspect);   // the half-height at which the whole world fits both ways
    if (half > widest * 1.0001) {
      const k = widest / half;
      f.left *= k; f.right *= k; f.top *= k; f.bottom *= k;
      half = widest;
    }
    if (half >= maxY) cam.position.y = 0;
    else {
      const lim = maxY - half;
      if (cam.position.y > lim) cam.position.y = lim;
      else if (cam.position.y < -lim) cam.position.y = -lim;
    }
    S.flatEdges = { top: cam.position.y + half, bottom: cam.position.y - half, maxY, maxX, widest };
  }

  // The flat map's opening view: the world's height filling the viewer (keepFlatOnMap keeps it within the map)
  flatHome() {
    const C = this.Cesium, scene = this.widget.scene, cam = scene.camera, f = cam.frustum;
    if (!(f.top > f.bottom) || !(f.right > f.left)) return false;
    const maxY = scene.mapProjection.project(new C.Cartographic(0, Math.PI / 2)).y;
    const k = maxY / ((f.top - f.bottom) / 2);
    f.left *= k; f.right *= k; f.top *= k; f.bottom *= k;
    const lon = this.homeLongitude();   // preview round 4: the visitor's longitude in the middle; else 0
    cam.position.x = lon === null ? 0 : scene.mapProjection.project(C.Cartographic.fromDegrees(lon, 0)).x;
    cam.position.y = 0;
    scene.requestRender();
    return true;
  }

  // Portrait views (phones; look refresh, 11 Dec 2026): Cesium's opening view fits the Earth to the view's longer
  // side, so on a tall, narrow globe the Earth's sides ran off the screen once the globe filled the page. There the
  // camera stands further back, so the whole disc fits the width with room either side (radius 46% of the width, as
  // it was in the boxed layout). Wider views keep Cesium's own distance (factor 0.5).
  homeFactor() {
    const C = this.Cesium, scene = this.widget.scene, w = scene.canvas.clientWidth, h = scene.canvas.clientHeight;
    if (!(h > w) || !w) return 0.5;
    const tanA = ((0.46 * w) / (h / 2)) * Math.tan(Math.PI / 6);   // the 60 degree field of view is across the height
    const distance = 6378137 / Math.sin(Math.atan(tanA));
    const usual = C.Cartesian3.magnitude(scene.camera.getRectangleCameraCoordinates(C.Camera.DEFAULT_VIEW_RECTANGLE));
    return Math.max(distance / usual - 1, 0.5);
  }

  // The longitude the opening view is centred on (owner, 12 Dec 2026): a place the browser already has for the visitor
  // (this.homePlace, set in start()), else the device's time zone; null when neither gives one (the opening view is
  // then Cesium's own, the Americas)
  homeLongitude() {
    const place = this.homePlace || null;
    S.homePlace = place ? { ...place } : null;
    S.homeLongitude = place ? place.lon : null;
    return S.homeLongitude;
  }

  // The opening view of each mode; the flat map opens on the whole world (filling the height: keepFlatOnMap)
  homeView(seconds) {
    const C = this.Cesium, camera = this.widget.scene.camera;
    const lon = this.homeLongitude();
    if (!this.cesiumHome) this.cesiumHome = C.Rectangle.clone(C.Camera.DEFAULT_VIEW_RECTANGLE);
    const lat = lon !== null && this.homePlace && Number.isFinite(this.homePlace.lat) ? this.homePlace.lat : null;
    if (lat !== null && S.sceneMode !== "2d") {
      // round 5: a known place (saved, or a location already allowed): the camera stands over that longitude and
      // latitude, as far out as the opening view always is, looking straight down with north up
      C.Camera.DEFAULT_VIEW_FACTOR = this.homeFactor();
      const far = C.Cartesian3.magnitude(camera.getRectangleCameraCoordinates(this.cesiumHome)) * (1 + C.Camera.DEFAULT_VIEW_FACTOR);
      const over = C.Cartesian3.normalize(C.Cartesian3.fromDegrees(lon, lat), new C.Cartesian3());
      camera.cancelFlight();
      camera.flyTo({ destination: C.Cartesian3.multiplyByScalar(over, far, over), duration: seconds });
      return;
    }
    if (lon !== null) {   // Cesium's own opening rectangle (25 degrees wide, 20 S to 90 N), moved to the visitor's longitude
      const wrap = (d) => ((d + 540) % 360) - 180;
      C.Camera.DEFAULT_VIEW_RECTANGLE = C.Rectangle.fromDegrees(wrap(lon - 12.5), -20, wrap(lon + 12.5), 90);
    }
    if (S.sceneMode === "2d") {
      if (!this.flatHome()) camera.flyTo({ destination: C.Rectangle.fromDegrees(-180, -90, 180, 90), duration: seconds });
    } else {
      C.Camera.DEFAULT_VIEW_FACTOR = this.homeFactor();
      camera.flyHome(seconds);
    }
  }

  resetView() {
    if (!this.widget) return;
    if (this.selection && this.selection.toggles.follow) this.selection.toggle("follow");
    const camera = this.widget.scene.camera;
    camera.lookAtTransform(this.Cesium.Matrix4.IDENTITY);
    this.homeView(1);
    S.viewResets = (S.viewResets || 0) + 1;
  }

  setFullWindow(on) {
    const body = document.body;
    body.classList.toggle("st-fullwindow", on);
    if (!on) this.setFilterDrawer(false);
    const label = on ? "Exit full screen" : "Full screen";
    this.fullEl.title = label; this.fullEl.setAttribute("aria-label", label);
    this.fullEl.setAttribute("aria-pressed", String(on));
    S.fullWindow = on;
    // The browser's own full screen where it's allowed (not on iPhones); the full window works without it
    try {
      if (on && document.documentElement.requestFullscreen && !document.fullscreenElement) {
        this.usedFullscreen = true;
        document.documentElement.requestFullscreen().catch(() => { this.usedFullscreen = false; });
      } else if (!on && document.fullscreenElement) {
        this.usedFullscreen = false;
        this.leavingFullscreen = true;
        document.exitFullscreen().catch(() => { this.leavingFullscreen = false; });
      }
    } catch (e) { this.usedFullscreen = false; }
    // Cesium resizes its canvas on its next frame; ask for one once the layout has settled
    setTimeout(() => { if (this.widget && !this.widget.isDestroyed()) this.widget.scene.requestRender(); }, 60);
  }

  // The drawer opens below the globe's status box (so its buttons stay reachable), unfolded: on phones the panel's
  // own fold (#toggle-filters) and on wider screens its strip (#panel-strip-toggle) are opened for it.
  setFilterDrawer(open) {
    if (open) {
      const box = this.tabToolsEl && this.tabToolsEl.isConnected ? this.tabToolsEl : this.container;   // under the tools row
      const top = Math.round(box.getBoundingClientRect().bottom + 8);
      document.body.style.setProperty("--st-drawer-top", `${top}px`);
    }
    document.body.classList.toggle("st-filters-open", open);
    if (open) {
      const collapse = document.getElementById("filter-collapse"), fold = document.getElementById("toggle-filters");
      if (collapse && collapse.offsetHeight === 0 && fold && fold.offsetParent !== null) fold.click();
      const row = document.querySelector(".st-tracker-row.st-panel-folded"), strip = document.getElementById("panel-strip-toggle");
      if (row && strip) strip.click();
    }
    if (this.filtersEl) this.filtersEl.setAttribute("aria-expanded", String(open));
    S.filterDrawer = open;
  }

  updateStatus() {
    this.attachTabTools();
    if (!this.statusEl) return;
    if (this.timebar) {   // the time bar carries the time (D-065)
      this.statusEl.textContent = `${S.shownCount.toLocaleString()} ${S.shownCount === 1 ? "object" : "objects"} shown`;
      return;
    }
    const when = new Date(this.simTime()).toISOString().replace("T", " ").slice(0, 19);
    this.statusEl.textContent = `${S.shownCount.toLocaleString()} ${S.shownCount === 1 ? "object" : "objects"} shown · ${when} UTC`;
  }

  // A failure is always shown (D-080). Before the globe is up (no WebGL, Cesium or the data not loading, which is
  // when a device without WebGL fails) the loading box turns into the message, so the area is never a blank box or a
  // bar that never fills; after, the status line says it, as before.
  fail(e) {
    S.error = String((e && e.stack) || e);
    S.failure = e && e.noWebGL ? "webgl" : "other";
    const text = FAIL_TEXT[S.failure];
    const box = this.container.querySelector(".sattrack-loading");
    if (box && !S.ready) {
      box.classList.remove("is-done");
      box.classList.add("is-error");
      box.setAttribute("role", "alert");
      box.replaceChildren(el("div", "sattrack-loading-text", text));
    } else if (this.statusEl) {
      this.statusEl.textContent = "The globe could not load its data.";
      this.statusEl.parentElement.classList.add("is-error");   // shown (viewer.css)
    }
    console.warn("SatTrack viewer:", S.error);
  }

  destroy() {
    this.destroyed = true;
    clearInterval(this.controller); clearInterval(this.statusTimer); clearTimeout(this.hoverTimer);
    if (this.selection) this.selection.destroy();
    if (this.timebar) this.timebar.destroy();
    document.removeEventListener("keydown", this.onKey);
    document.removeEventListener("keydown", this.onSourcesKey, true);
    document.removeEventListener("pointerdown", this.onSourcesDown, true);
    document.removeEventListener("fullscreenchange", this.onFullscreen);
    document.body.classList.remove("st-fullwindow", "st-filters-open");
    if (this.tabToolsEl) this.tabToolsEl.remove();
    if (this.handler && !this.handler.isDestroyed()) this.handler.destroy();
    if (this.worker) this.worker.terminate();
    if (this.widget && !this.widget.isDestroyed()) this.widget.destroy();
    S.ready = false;
  }
}

// Positions (km, Earth-fixed) of every object at one time, straight from the worker with no interpolation, for the
// parity test: [[satcat_id, x, y, z], ...]; NaN (null in JSON) for objects that fail.
S.snapshot = async (iso) => {
  if (!current || !current.ids) throw new Error("viewer not ready");
  const r = await current.call({ type: "compute", dates: [Date.parse(iso)], all: true });
  const p = r.positions[0];
  return Array.from(current.ids, (id, i) => [id, p[3 * i], p[3 * i + 1], p[3 * i + 2]]);
};
// The satcat_ids shown now (in the mask and placed), for the browser tests' exact-id checks.
// The satcat_ids the filters match (the worker's mask), as a Set: the search list browses these (roadmap 3.4,
// owner's option 3, 28 Nov 2026). Null until the globe has its first mask.
S.matchedIds = () => {
  if (!current || !current.mask || !current.ids || !current.workerReady) return null;
  const out = new Set();
  for (let i = 0; i < current.mask.length; i++) if (current.mask[i]) out.add(current.ids[i]);
  return out;
};
// The camera's height above the ellipsoid (m), for the browser tests (Reset view)
S.cameraHeight = () => (current && current.widget ? current.widget.scene.camera.positionCartographic.height : null);
// The scene itself, for the browser checks
Object.defineProperty(S, "scene", { configurable: true, get: () => (current && current.widget ? current.widget.scene : null) });
// Where the camera is over the Earth ({lon, lat} in degrees), for the browser checks of the opening view
S.cameraLonLat = () => {
  if (!current || !current.widget) return null;
  const c = current.widget.scene.camera.positionCartographic, deg = 180 / Math.PI;
  return { lon: c.longitude * deg, lat: c.latitude * deg };
};
S.shownIds = () => {
  if (!current || !current.handles) return [];
  // the pinned selection counts as shown when it's drawn, though the filters hide it (roadmap 3.4)
  return Array.from(current.ids).filter((id, i) => (current.mask[i] || i === current.pinned) && current.handles[i].show);
};
// Selection (roadmap 3.4): select by SATCAT number ({fly}), clear, and the worker's live state of an object at a time
// (for the parity test against Python sgp4).
S.selectSatcat = (satcatId, opts) => !!(current && current.selection && current.selection.selectSatcat(satcatId, opts));
S.clearSelection = () => { if (current && current.selection) current.selection.clear(); };
S.stateAt = async (satcatId, iso) => {
  if (!current || !current.ids) throw new Error("viewer not ready");
  const i = Array.prototype.indexOf.call(current.ids, Number(satcatId));
  if (i < 0) return null;
  const r = await current.call({ type: "state", index: i, ms: Date.parse(iso) });
  return { lat: r.lat, lon: r.lon, heightKm: r.heightKm, speedKms: r.speedKms };
};
// The clock's state (D-065), for the browser tests; slowWorker makes every worker pass take ms longer, to try the
// keep-up guard; orbitGap is how far (km) the selected object's dot is from its orbit line as both are drawn now
S.timeState = () => (current && current.widget ? current.timeState() : null);
S.seek = (ms) => { if (current && current.widget) current.seek(ms); };   // for the browser checks
// Where the Sun is overhead at the time shown ({lat, lon} in degrees), and the drawing time of the last frames
S.subsolar = () => {
  if (!current || !current.widget) return null;
  const C = current.Cesium, t = current.widget.clock.currentTime;
  const m = C.Transforms.computeIcrfToFixedMatrix(t) || C.Transforms.computeTemeToPseudoFixedMatrix(t);
  const sun = C.Matrix3.multiplyByVector(m, C.Simon1994PlanetaryPositions.computeSunPositionInEarthInertialFrame(t), new C.Cartesian3());
  const c = C.Cartographic.fromCartesian(sun);
  return { lat: C.Math.toDegrees(c.latitude), lon: C.Math.toDegrees(c.longitude) };
};
// Where the Sun and Moon are on screen (pixels; null when behind the camera) and what is switched on: browser checks
S.skyMarks = () => {
  if (!current || !current.widget) return null;
  const C = current.Cesium, scene = current.widget.scene, t = current.widget.clock.currentTime;
  const m = C.Transforms.computeIcrfToFixedMatrix(t) || C.Transforms.computeTemeToPseudoFixedMatrix(t);
  const at = (inertial) => {
    const w = C.SceneTransforms.worldToWindowCoordinates(scene, C.Matrix3.multiplyByVector(m, inertial, new C.Cartesian3()));
    return w ? { x: Math.round(w.x), y: Math.round(w.y) } : null;
  };
  return { sun: at(C.Simon1994PlanetaryPositions.computeSunPositionInEarthInertialFrame(t)),
           moon: at(C.Simon1994PlanetaryPositions.computeMoonPositionInEarthInertialFrame(t)),
           sunShown: !!(scene.sun && scene.sun.show), moonShown: !!(scene.moon && scene.moon.show),
           rimShown: !!(scene.skyAtmosphere && scene.skyAtmosphere.show) || !!(current.rimStage && current.rimStage.enabled), sky: S.skyShown };
};
// Turns the globe so the Moon sits beside the Earth (for the browser checks and to find it in the preview)
S.faceMoon = () => {
  if (!current || !current.widget) return false;
  const C = current.Cesium, t = current.widget.clock.currentTime;
  const m = C.Transforms.computeIcrfToFixedMatrix(t) || C.Transforms.computeTemeToPseudoFixedMatrix(t);
  const moon = C.Cartesian3.normalize(C.Matrix3.multiplyByVector(
    m, C.Simon1994PlanetaryPositions.computeMoonPositionInEarthInertialFrame(t), new C.Cartesian3()), new C.Cartesian3());
  const side = C.Cartesian3.normalize(C.Cartesian3.cross(moon, C.Cartesian3.UNIT_Z, new C.Cartesian3()), new C.Cartesian3());
  const a = C.Math.toRadians(20), from = new C.Cartesian3();
  C.Cartesian3.add(C.Cartesian3.multiplyByScalar(moon, -Math.cos(a), new C.Cartesian3()),
                   C.Cartesian3.multiplyByScalar(side, Math.sin(a), new C.Cartesian3()), from);
  C.Cartesian3.multiplyByScalar(from, 4.5e7, from);
  current.widget.scene.camera.setView({ destination: from,
    orientation: { direction: C.Cartesian3.negate(C.Cartesian3.normalize(from, new C.Cartesian3()), new C.Cartesian3()), up: C.Cartesian3.UNIT_Z } });
  current.widget.scene.requestRender();
  return true;
};
S.drawMs = async (frames) => {
  const scene = current.widget.scene, times = [], px = new Uint8Array(4);
  for (let i = 0; i < (frames || 60); i++) {
    const t = performance.now();
    scene.requestRender();   // request-render mode skips a frame nobody asked for
    scene.render(current.widget.clock.currentTime);
    scene.context._gl.readPixels(0, 0, 1, 1, 6408, 5121, px);   // waits until the frame is really drawn
    times.push(performance.now() - t);
    await new Promise((r) => setTimeout(r, 0));
  }
  times.sort((a, b) => a - b);
  return { median: times[times.length >> 1], p90: times[Math.floor(times.length * 0.9)], frames: times.length };
};
// How the globe is being drawn: the renderer string, whether it counts as software, and the two settings that depend
// on it (the canvas's drawn share of each side and the Sun's bloom), with the canvas's drawn size
S.drawing = () => {
  if (!current || !current.widget || current.widget.isDestroyed()) return null;
  const w = current.widget, c = w.scene.canvas;
  return { renderer: S.webgl, software: S.softwareDrawing, resolutionScale: w.resolutionScale,
           sunBloom: w.scene.sunBloom, canvas: [c.width, c.height], css: [c.clientWidth, c.clientHeight] };
};
S.slowWorker = (ms) => current.call({ type: "slow", ms });
S.orbitGap = () => (current && current.selection ? current.selection.orbitGap() : null);
S.groundPoints = () => (current && current.selection ? current.selection.groundPoints() : []);
// The positions the dots are drawn at (km, Earth-fixed, after interpolation): [[satcat_id, x, y, z], ...] for the
// shown objects, for the parity test of a time the visitor moved to.
S.drawnPositions = () => {
  if (!current || !current.handles) return [];
  const out = [];
  current.handles.forEach((h, i) => { if (h.show) out.push([current.ids[i], h.position.x / 1000, h.position.y / 1000, h.position.z / 1000]); });
  return out;
};
S.metrics = () => ({
  ready: S.ready, engine: S.engine, step: S.step, count: S.count, shown: S.shownCount, hiddenFailed: S.hiddenFailed,
  firstPositionsMs: S.firstPositionsMs, mainMsPerFrame: avg(S.applyMs), frameMs: avg(S.frameMs),
  workerMsPerPass: avg(S.workerMs), frames: S.frameMs.length, clockOffsetMs: S.clockOffsetMs,
  starvedFrames: S.starvedFrames || 0, resyncs: S.resyncs || 0,
});

// Called by the Dash bridge whenever the tracker page (re)renders its stores. A page re-render replaces div#globe,
// so a viewer whose container has left the document is destroyed and a new one mounted.
// "Colour by" from the panel (app/callbacks/callback_filters.py, roadmap 3.13): remembered until the globe is ready
S.setColourBy = (mode) => {
  S.colourBy = COLOUR_BY[mode] ? mode : "status";
  if (current) current.setColourBy(S.colourBy);
  return S.colourBy;
};
// A point's drawn colour as #rrggbb, for the browser tests of "Colour by" (null: no such object)
S.pointColour = (satcatId) => {
  if (!current || !current.handles) return null;
  const i = Array.prototype.indexOf.call(current.ids, Number(satcatId));
  return i < 0 ? null : current.handles[i].color.toCssHexString().slice(0, 7);
};
// The view tabs (D-079): "3d" (Globe) or "2d" (Flat map), from the Dash bridge (app/callbacks/callback_viewer.py);
// remembered until the globe is ready
S.setMode = (mode) => {
  S.wantMode = mode === "2d" ? "2d" : "3d";
  if (current && S.ready) current.setMode(S.wantMode);
  return S.wantMode;
};
S.mount = (config, filters) => {
  const container = document.getElementById("globe");
  if (!container || !config) { S.filters = filters; return "no-container"; }
  if (current && current.container === container) {
    if (JSON.stringify(filters) !== JSON.stringify(S.filters)) current.setFilters(filters);
    return "mounted";
  }
  S.filters = filters;
  if (current) current.destroy();
  current = new Viewer(container, config);
  current.start().catch((e) => current && current.fail(e));
  return "mounting";
};

const bridge = window.sattrackViewerBridge;
if (bridge && bridge.colourBy) S.colourBy = bridge.colourBy;
if (bridge && bridge.mode) S.wantMode = bridge.mode;
if (bridge && bridge.config) S.mount(bridge.config, bridge.filters);
